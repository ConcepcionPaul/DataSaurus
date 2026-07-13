import math, pymongo
from collections import Counter
from backend.config import MONGO_URI, DB_NAME, DOC_COLLECTION, ALLOWED_KEYWORDS
class TfidfIndex:
    def __init__(self, doc_ids=None):
        self.client = pymongo.MongoClient(MONGO_URI)
        self.db = self.client[DB_NAME]
        self.coll = self.db[DOC_COLLECTION]
        self.doc_ids = list(doc_ids) if doc_ids else None
        self._build()
    def _build(self):
        query = {}
        if self.doc_ids:
            query = {'_id': {'$in': self.doc_ids}}
        projection = {'tfidf_vector': 1, 'tokens': 1, 'title': 1, 'url': 1, 'content': 1, 'image': 1}
        self.docs = list(self.coll.find(query, projection)); self.N = len(self.docs); self.df = {}; self.keyword_df = {}
        for d in self.docs:
            for t in set(d.get("tokens", [])): self.df[t]=self.df.get(t,0)+1
        if not self.doc_ids:
            try:
                for kw in (ALLOWED_KEYWORDS or []):
                    if not kw: continue
                    self.keyword_df[kw] = self.coll.count_documents({
                        '$or': [
                            {'title': {'$regex': kw, '$options': 'i'}},
                            {'content': {'$regex': kw, '$options': 'i'}},
                            {'url': {'$regex': kw, '$options': 'i'}},
                            {'tokens': kw}
                        ]
                    })
            except Exception:
                self.keyword_df = {}
    def tfidf_vec(self, terms):
        tf=Counter(terms); vec={}
        for t,f in tf.items():
            # If term is an allowed keyword, prefer its keyword-based DF
            df = self.keyword_df.get(t, self.df.get(t,0))
            idf = math.log((1+max(1,self.N))/(1+df)) + 1
            vec[t]=(1+math.log(f))*idf
        return vec
    def rank(self, query_terms, topk=10):
        qv=self.tfidf_vec(query_terms); res=[]
        for d in self.docs:
            dvec=d.get('tfidf_vector') or self.tfidf_vec(d.get('tokens',[]))
            num=sum(qv[k]*dvec.get(k,0.0) for k in qv)
            denom1=sum(v*v for v in qv.values())**0.5; denom2=sum(v*v for v in dvec.values())**0.5
            score = (num/(denom1*denom2)) if denom1 and denom2 else 0.0
            title=(d.get('title') or '').lower()
            if any(t in title for t in query_terms): score*=1.25
            url=(d.get('url') or '').lower()
            if any(t in url for t in query_terms): score*=1.05
            res.append({'doc':d,'score':score})
        res.sort(key=lambda x:x['score'], reverse=True); return res[:topk]
    def rebuild_and_store(self):
        docs=list(self.coll.find({})); N=len(docs); df={}; keyword_df={}
        for d in docs:
            for t in set(d.get('tokens', [])): df[t]=df.get(t,0)+1
        # Compute per-keyword DF from allowed keywords
        try:
            for kw in (ALLOWED_KEYWORDS or []):
                if not kw: continue
                keyword_df[kw] = self.coll.count_documents({
                    '$or': [
                        {'title': {'$regex': kw, '$options': 'i'}},
                        {'content': {'$regex': kw, '$options': 'i'}},
                        {'url': {'$regex': kw, '$options': 'i'}},
                        {'tokens': kw}
                    ]
                })
        except Exception:
            keyword_df = {}
        for d in docs:
            tf=Counter(d.get('tokens', [])); vec={}
            for t,f in tf.items():
                # Use keyword-based DF when term is an allowed keyword
                term_df = keyword_df.get(t, df.get(t,0))
                idf = math.log((1+max(1,N))/(1+term_df))+1
                vec[t]=(1+math.log(f))*idf
            self.coll.update_one({'_id':d['_id']},{'$set':{'tfidf_vector':vec}})
        self._build()
