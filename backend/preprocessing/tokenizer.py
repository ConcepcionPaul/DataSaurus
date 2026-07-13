import os,csv
from backend.core.utils import normalize
def load_stopwords():
    path=os.path.join(os.path.dirname(__file__),"..","data","stopwords.csv")
    s=set()
    if os.path.exists(path):
        with open(path, encoding='utf-8') as f:
            for line in f:
                w=line.strip().lower()
                if w: s.add(w)
    return s
def tokenize(text, stopwords=None):
    s=normalize(text); toks=s.split()
    sw = stopwords if stopwords is not None else load_stopwords()
    if sw: toks=[t for t in toks if t and t not in sw]
    return toks
