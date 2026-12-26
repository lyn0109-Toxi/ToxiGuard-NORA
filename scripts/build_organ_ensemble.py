"""One offline fit. Exports numeric trees and weights, no pickle or runtime XGBoost."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np
from rdkit import rdBase
from sklearn import __version__ as sklearn_version
from sklearn.ensemble import RandomForestClassifier
from sklearn.neural_network import MLPClassifier
from threadpoolctl import threadpool_limits
import xgboost as xgb

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from nora import organ_ensemble as model
from scripts.build_nme_replay import audit_split
from nora.nme_screen import DESCRIPTORS, descriptors

SEED = 20261226
nam = model.nam


def rf_node(t,i=0):
    if t.children_left[i]<0:
        a = t.value[i][0]
        return float(a[1]/a.sum())
    return [int(t.feature[i]),float(t.threshold[i]),rf_node(t,t.children_left[i]),rf_node(t,t.children_right[i])]


def xgb_node(t):
    if "leaf" in t:
        return t["leaf"]
    children = {a["nodeid"]:a for a in t["children"]}
    return [int(t["split"][1:]),t["split_condition"],xgb_node(children[t["yes"]]),xgb_node(children[t["no"]])]


def fit(rows,d,bits,assays,train,cal,test):
    counts = Counter(key for i in train for key in bits[i])
    ids = sorted(counts,key=lambda k:(-counts[k],k))[:64]
    xx = np.stack([np.r_[d[i],[float(k in bits[i]) for k in ids],assays[i]] for i in train])
    observed = np.isfinite(xx)
    n = np.maximum(observed.sum(0),1)
    mean = np.nansum(xx,axis=0)/n
    scale = np.sqrt((nam.centered(xx,mean)**2).sum(0)/n)
    scale[scale<1e-10] = 1.
    params = dict(bits=ids,mean=mean.tolist(),scale=scale.tolist(),
                  train_n=len(train),cal_n=len(cal),test_n=len(test),
                  observed=observed.sum(0).tolist())
    x = np.stack([model.vector(a,b,c,params) for a,b,c in zip(d,bits,assays)])
    z = x.copy()
    z[:,-len(assays[0]):] = 0.
    y = np.array([r["reference"] for r in rows])
    rf = RandomForestClassifier(n_estimators=48,max_depth=4,min_samples_leaf=4,
                                random_state=SEED,n_jobs=1).fit(x[train],y[train])
    boost = xgb.XGBClassifier(n_estimators=40,learning_rate=.06,max_depth=3,min_child_weight=3,
                              tree_method="hist",base_score=.5,random_state=SEED,n_jobs=1).fit(x[train],y[train])
    neural = MLPClassifier(hidden_layer_sizes=(12,),activation="tanh",solver="lbfgs",max_iter=1000,
                           alpha=8.,random_state=SEED).fit(x[train],y[train])
    params.update(rf=[rf_node(t.tree_) for t in rf.estimators_],
                  xgb=[xgb_node(json.loads(t)) for t in boost.get_booster().get_dump(dump_format="json")],
                  mlp=[neural.coefs_[0].tolist(),neural.intercepts_[0].tolist(),
                       neural.coefs_[1][:,0].tolist(),float(neural.intercepts_[1][0])])
    params["cal"] = {}
    for name,features in (("measured",x),("structure",z)):
        ref = np.column_stack([m.predict_proba(features)[:,1] for m in (rf,boost,neural)])
        estimates = [model.scores(row,params) for row in features]
        replay = np.array([[r[k] for k in ("rf","xgb","mlp")] for r in estimates])
        if not np.allclose(replay,ref,atol=2e-6,rtol=0):
            raise ValueError(("Portable inference mismatch",np.max(abs(replay-ref),axis=0)))
        use = [i for i in cal if name=="structure" or np.isfinite(assays[i]).any()]
        params["cal"][name] = model.calibrate((int(y[i]),rows[i]["scaffold"],estimates[i]["ensemble"]) for i in use)
        params["cal"][name+"_n"] = len(use)
    return params


def train_organ(k):
    rows = [r for r in nam.replay.records()["oof"] if r["organ"]==k]
    refs = nam.engine._load_model(k)[0]["reference_identities"]
    if [r["canonical_smiles"] for r in refs]!=[r["smiles"] for r in rows]:
        raise ValueError("Order changed")
    smiles = [r["smiles"] for r in rows]
    d = [descriptors(s) for s in smiles]
    bits = [model.fragments(s) for s in smiles]
    assays = [model.measured(k,nam.release()[1].get(s,nam.measurement()),model.oc.release()[1].get(s,{}))
              for s in smiles]
    result = {}
    for fold in (1,2,3,4,5,"frozen"):
        tr = [i for i,r in enumerate(rows) if nam.training(r,fold)]
        test = [i for i,r in enumerate(rows) if
                (r["original_partition"]=="test" if fold=="frozen" else r["fold"]==fold)]
        cal = sorted(set(range(len(rows)))-set(tr)-set(test))
        audit_split(refs,tr,cal,test)
        params = fit(rows,d,bits,assays,tr,cal,test)
        result[str(fold)] = params
        print(k,fold,len(tr),len(cal),len(test),[len(v) for v in params["cal"]["measured"]],flush=True)
    return result


def build(path):
    model.rev.release()
    with threadpool_limits(1),rdBase.BlockLogs():
        models = {k:train_organ(k) for k in model.oc.ORGANS}
    obj = dict(parent=model.rev.SHA,levels=model.LEVELS,seed=SEED,models=models,
               rdkit=rdBase.rdkitVersion,sklearn=sklearn_version,xgboost=xgb.__version__,descriptors=DESCRIPTORS)
    raw = (json.dumps(obj,allow_nan=False,separators=(",",":"))+"\n").encode()
    path.write_bytes(raw)
    print(len(raw),sha256(raw).hexdigest())


if __name__=="__main__":
    build(Path(sys.argv[1]))
