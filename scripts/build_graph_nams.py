"""Offline training. Stores graph weights and fold-specific reference predictions."""
from pathlib import Path
from hashlib import sha256
import csv
import json
import sys

import numpy as np
from rdkit import rdBase
from sklearn import __version__ as sklearn_version
from sklearn.linear_model import LogisticRegression
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from nora import nam_fusion as nam, graph_network as net

SEED,STEPS,WIDTH = 20261227,100,16
TASKS = ("liver","kidney","cardiac","neural")


def init(batch,n):
    rng = np.random.default_rng(SEED)
    def matrix(a,b):
        return rng.normal(size=(a,b))*np.sqrt(2/(a+b))
    return [matrix(batch[0].shape[1],WIDTH),matrix(WIDTH*2,WIDTH),np.zeros(WIDTH),
            matrix(WIDTH*2,n),np.zeros(n),np.zeros(n)]


def objective(batch,params,y,weight,assays=None):
    x,adj,pool,size = batch
    prob,(h1,hx,h2,z) = net.forward(batch,params,assays)
    loss = -np.sum(weight*np.log(np.maximum(np.where(y==1,prob,1-prob),1e-15)))
    delta = weight*(prob-y)
    dz = delta@params[3].T
    dh2 = (pool.T@(dz[:,:WIDTH]+size*dz[:,WIDTH:]))*(1-h2*h2)
    dhx = dh2@params[1].T
    dh1 = (dhx[:,:WIDTH]+adj.T@dhx[:,WIDTH:])*(1-h1*h1)
    grads = [x.T@dh1,hx.T@dh2,dh2.sum(0),z.T@delta,delta.sum(0),
             (delta*assays).sum(0) if assays is not None else np.zeros_like(params[5])]
    return loss,grads


def fit(batch,labels,assays=None):
    n = labels.shape[1]
    weight = np.zeros_like(labels)
    for j in range(n):
        for value in (0,1):
            mask = labels[:,j]==value
            if not mask.any():
                raise ValueError("Missing class")
            weight[mask,j] = 1/(2*n*mask.sum())
    y = np.nan_to_num(labels)
    params = init(batch,n)
    moment = [np.zeros_like(v) for v in params]
    square = [np.zeros_like(v) for v in params]
    for t in range(1,STEPS+1):
        loss,grads = objective(batch,params,y,weight,assays)
        if not np.isfinite(loss):
            raise ValueError("Nonfinite training loss")
        for i,(param,g) in enumerate(zip(params,grads)):
            moment[i] = .9*moment[i]+.1*g
            square[i] = .999*square[i]+.001*g*g
            param -= .015*((moment[i]/(1-.9**t))/(np.sqrt(square[i]/(1-.999**t))+1e-8)+.001*param)
    return [p.tolist() for p in params]


def logistic(bits,y):
    models = []
    for col in y.T:
        seen = np.isfinite(col)
        penalty = {"alpha":1/.3} if "alpha" in LogisticRegression().get_params() else {"C":.3}
        model = LogisticRegression(class_weight="balanced",solver="lbfgs",tol=1e-7,**penalty,
                                   max_iter=500,random_state=SEED).fit(bits[seen],col[seen])
        models.append(model)
    result = dict(weights=np.stack([m.coef_[0] for m in models],axis=1).tolist(),
                  intercept=[float(m.intercept_[0]) for m in models])
    assert np.allclose(net.logistic(bits,result),np.stack(
        [m.predict_proba(bits)[:,1] for m in models],axis=1),rtol=0,atol=1e-10)
    return result


def clinical(profiles,keys):
    data = nam.replay.records()["oof"]
    index = sorted({r["smiles"] for r in data})
    lookup = {(r["smiles"],r["organ"]):r for r in data}
    by_s = {r["smiles"]:r for r in data}
    def labels(s,k):
        return lookup.get((s,k),{}).get("reference",np.nan)
    results = []
    for fold in range(1,6):
        train = [s for s in index if nam.training(by_s[s],fold)]
        test = [s for s in index if by_s[s]["fold"]==fold]
        assert not {by_s[s]["scaffold"] for s in test}&{by_s[s]["scaffold"] for s in train}
        x,z = net.graphs(train),net.graphs(test)
        y = np.array([[labels(s,k) for k in TASKS[:3]] for s in train],dtype=float)
        def features(seq):
            return np.array([[float(profiles[s][a][0]) if s in profiles and profiles[s][a] else np.nan
                              for a in keys[:3]] for s in seq])
        obs = features(train)
        means = np.nanmean(np.where(np.isfinite(y),obs,np.nan),axis=0)
        observed = np.nan_to_num(obs-means)
        new = np.nan_to_num(features(test)-means)
        g = net.predict(z,fit(x,y))
        m = net.predict(z,fit(x,y,observed),new)
        for i,s in enumerate(test):
            for j,k in enumerate(TASKS[:3]):
                if (s,k) in lookup:
                    results.append([s,k,fold,float(g[i,j]),float(m[i,j])])
        print("FDA",fold,len(train),len(test),flush=True)
    return results


def build(target):
    data = ROOT/"data"
    receipt = (data/"graph_sources.json").read_bytes()
    meta = json.loads(receipt)
    file = (data/"graph_nams.tsv")
    if meta["table"]!=sha256(file.read_bytes()).hexdigest() or meta["rdkit"]!=rdBase.rdkitVersion:
        raise ValueError("Assay release mismatch")
    with file.open() as stream:
        rows = list(csv.DictReader(stream,delimiter="\t"))
    keys = list(meta["source"])
    if keys!=["1224879","1224871","588834","1347398","433","427","376","1347395"]:
        raise ValueError("Assay order changed")
    train = [r for r in rows if r["split"]=="train" and any(r[k] for k in keys[:4])]
    other = [r for r in rows if r["split"]!="train"]
    assert not {r["scaffold"] for r in train}&{r["scaffold"] for r in other}
    if any(r[k] for r in train for k in keys[4:7]):
        raise ValueError("External compound in development")
    s = [r["smiles"] for r in train]
    y = np.array([[float(r[k][0]) if r[k] else np.nan for k in keys[:4]] for r in train])
    print("Graph",len(train),len(other),np.isfinite(y).sum(0),np.nansum(y,axis=0),flush=True)
    params = fit(net.graphs(s),y)
    base = logistic(net.fingerprints(s),y)
    reps = clinical({r["smiles"]:r for r in rows},keys)
    out = dict(seed=SEED,steps=STEPS,width=WIDTH,rdkit=rdBase.rdkitVersion,sklearn=sklearn_version,
               tasks=TASKS,source=sha256(receipt).hexdigest(),parent=nam.replay.DIGEST,
               gnn=params,lr=base,clinical=reps)
    raw = (json.dumps(out,allow_nan=False,separators=(",",":"))+"\n").encode()
    target.write_bytes(raw)
    print(len(raw),sha256(raw).hexdigest())


if __name__=="__main__":
    with threadpool_limits(1),rdBase.BlockLogs():
        build(Path(sys.argv[1]))
