"""Refit each baseline inside its partition. No scores from other test folds enter selection."""
import json
from hashlib import sha256
from pathlib import Path
import sys

import numpy as np
from sklearn.linear_model import LogisticRegression
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nora import nam_fusion as nam
from scripts.build_nam_fusion import audit_split, base_predictions, sklearn_version


def split(rows, fold, refs):
    train = np.array([i for i,r in enumerate(rows) if nam.training(r,fold)])
    test = np.array([i for i,r in enumerate(rows) if
                     (r["original_partition"]=="test" if fold=="frozen" else r["fold"]==fold)])
    cal = np.setdiff1d(np.arange(len(rows)),np.r_[train,test])
    audit_split(refs,train,cal,test)
    return train,cal,test


def development(organ):
    model = nam.engine._load_model(organ)[0]
    rows = [r for r in nam.replay.records()["oof"] if r["organ"]==organ]
    if [r["smiles"] for r in rows] != [r["canonical_smiles"] for r in model["reference_identities"]]:
        raise ValueError("Reference order changed")
    bits = np.stack([nam.engine.fingerprint_bits(r["smiles"]) for r in rows])
    labels = np.array([r["reference"] for r in rows])
    return model,rows,bits,labels


FOLDS = (1,2,3,4,5,"frozen")


def reproduce():
    # Only training and calibration inputs are needed to recreate the reference cutoff.
    result = {}
    for organ in nam.ORGANS:
        model,rows,bits,labels = development(organ)
        groups = np.array([r["scaffold"] for r in rows])
        result[organ] = {}
        for fold in FOLDS:
            train,cal,test = split(rows,fold,model["reference_identities"])
            p = base_predictions(bits,labels,groups,train,cal,test,model["weights"] if fold=="frozen" else None)
            expected = ([r for r in nam.replay.records()["frozen"] if r["organ"]==organ]
                        if fold=="frozen" else [rows[i] for i in test])
            np.testing.assert_allclose(p[len(cal):],[r["baseline_score"] for r in expected],atol=1e-10,rtol=0)
            result[organ][str(fold)] = p[:len(cal)].tolist()
            print(organ,fold,len(cal),len(test),flush=True)
    return result


from nora import margin as m


def select(y, old, values):
    y, old, values = (np.asarray(a) for a in (y,old,values))
    if (set(y)!={0,1} or y.shape!=old.shape or y.shape!=values.shape or
            not all(np.all((a>=0)&(a<=1)) for a in (old,values))):
        raise ValueError("Invalid calibration input")
    positive = y==1
    def errors(pred):
        return int(np.sum(pred & ~positive)),int(np.sum(~pred & positive))
    fp,fn = errors(old>=.5)
    candidates = []
    for cut in np.unique(np.r_[.5,values]):
        a,b = errors(values>=cut)
        if b<=fn:
            candidates.append((a,b,abs(cut-.5),float(cut)))
    a,b,_,cut = min(candidates)
    return dict(n=len(y),positive=int(positive.sum()),old_fp=fp,old_fn=fn,fp=a,fn=b,cut=cut,keep=a>=fp)


def fit(x,bits,y,train,cal):
    obs = x[train]
    counts = np.isfinite(obs).sum(axis=0)
    mean = np.nansum(obs,axis=0)/np.maximum(counts,1)
    scale = np.sqrt((nam.centered(obs,mean)**2).sum(axis=0)/np.maximum(counts,1))
    scale[scale<1e-8] = 1
    chosen = np.argsort(-bits[train].sum(axis=0,dtype=int),kind="stable")[:128]
    params = dict(bits=chosen.tolist(),mean=mean.tolist(),scale=scale.tolist(),counts=counts.tolist())
    penalty = {"alpha":10.} if "alpha" in LogisticRegression().get_params() else {"C":.1}
    lr = LogisticRegression(**penalty,max_iter=2000,tol=1e-9)
    lr.fit(m.transform(params,x[train],bits[train]), y[train])
    if lr.n_iter_.max()>=lr.max_iter:
        raise ValueError("Convergence failure")
    params.update(beta=lr.coef_[0].round(5).tolist(),bias=round(float(lr.intercept_[0]),5))
    values = [m.score(params,x[i],bits[i]) for i in cal]
    np.testing.assert_allclose(lr.predict_proba(m.transform(params,x[cal],bits[cal]))[:,1],values,atol=1e-4)
    return params,values


def build(base,path):
    models = {}
    for organ in nam.ORGANS:
        model,rows,bits,y = development(organ)
        d = np.stack([nam.descriptors(r["smiles"]) for r in rows])
        assays,exposures = map(np.stack,zip(*(m.inputs(m.measurements(r["smiles"],organ),organ) for r in rows)))
        matrices = (d,np.c_[d,assays],np.c_[d,assays,exposures])
        models[organ] = {}
        for fold in FOLDS:
            train,cal,_ = split(rows,fold,model["reference_identities"])
            old = base[organ][str(fold)]
            splits = {"adjusted":dict(selection=select(y[cal],old,old))}
            for arm,x in zip(m.CANDIDATES,matrices):
                params,scores = fit(x,bits,y,train,cal)
                splits[arm]=dict(selection=select(y[cal],old,scores),weights=params)
            models[organ][str(fold)] = splits
    data = dict(parents=m.PARENTS,models=models,sklearn=sklearn_version,rdkit=nam.engine.rdBase.rdkitVersion)
    path.write_text(json.dumps(data,allow_nan=False,separators=(",",":"))+"\n")
    print(sha256(path.read_bytes()).hexdigest())


if __name__=="__main__":
    with threadpool_limits(limits=1):
        build(reproduce(),Path(sys.argv[1]))
