import math,json
from collections import Counter
class NaiveBayes:
    def __init__(self): self.class_priors={}; self.term_counts={}; self.class_totals={}; self.vocab=set()
    def fit(self, docs, labels):
        N=len(labels); counts=Counter(labels); self.class_priors={c:counts[c]/N for c in counts}; self.term_counts={c:Counter() for c in counts}; self.class_totals={c:0 for c in counts}
        for tokens,lab in zip(docs, labels):
            for t in tokens:
                self.term_counts[lab][t]+=1; self.vocab.add(t); self.class_totals[lab]+=1
    def predict(self, tokens):
        best=None; best_score=-1e9; V=len(self.vocab) or 1
        for c in self.class_priors:
            score = math.log(self.class_priors.get(c,1e-9))
            for t in tokens:
                cnt = self.term_counts[c].get(t,0)
                score += math.log((cnt+1)/(self.class_totals[c]+V))
            if score>best_score: best_score=score; best=c
        return best
    def save(self,path):
        payload={"class_priors":self.class_priors,"term_counts":{k:dict(v) for k,v in self.term_counts.items()},"class_totals":self.class_totals,"vocab":list(self.vocab)}
        with open(path,"w",encoding="utf-8") as f: json.dump(payload,f,indent=2)
    def load(self,path):
        with open(path,"r",encoding="utf-8") as f: payload=json.load(f)
        self.class_priors=payload["class_priors"]; self.term_counts={k:Counter(v) for k,v in payload["term_counts"].items()}; self.class_totals=payload["class_totals"]; self.vocab=set(payload.get("vocab",[]))
