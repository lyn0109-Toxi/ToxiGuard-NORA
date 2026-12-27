"""Train the comparison policies once. Test structures and Shi labels never select cutoffs."""
import json
from hashlib import sha256
from pathlib import Path
import sys

import numpy as np
from threadpoolctl import threadpool_limits

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.build_margin import FOLDS,base_predictions,development,fit,split,sklearn_version
from nora import renal as r


def cutoff(scores,baseline):
    scores,baseline=map(np.asarray,(scores,baseline))
    if (scores.ndim!=1 or scores.shape!=baseline.shape or not np.all((baseline>=0)&(baseline<=1))
            or not np.all((scores>=0)&(scores<=1))):
        raise ValueError("Invalid calibration data")
    # Fixed policy, without choosing a threshold against test errors.
    sub=scores[baseline<.5]
    return float(np.quantile(sub,.8,method="higher")) if len(sub)>=5 else 1.


def training_inputs(x,train):
    v=x[train]
    ignored=[j for j,z in enumerate(v.T)
             if int(np.isfinite(z).sum())<5 or len(np.unique(z[np.isfinite(z)]))<2]
    x=x.copy()
    x[:,ignored]=np.nan
    return x,ignored


def build(dest):
    model,rows,bits,y=development("kidney")
    x=np.stack([r.features(a["smiles"],r.evidence(a["smiles"])) for a in rows])
    groups=np.array([a["scaffold"] for a in rows])
    models={}
    for fold in FOLDS:
        train,cal,test=split(rows,fold,model["reference_identities"])
        old=base_predictions(bits,y,groups,train,cal,test,model["weights"] if fold=="frozen" else None)
        expected=([a for a in r.m.nam.replay.records()["frozen"] if a["organ"]=="kidney"]
                  if fold=="frozen" else [rows[i] for i in test])
        np.testing.assert_allclose(old[len(cal):],[a["baseline_score"] for a in expected],atol=1e-10,rtol=0)
        policies={}
        for arm,inputs in (("control",x[:,:-len(r.EXTRA)]),("review",x)):
            data,ignored=training_inputs(inputs,train)
            params,scores=fit(data,bits,y,train,cal)
            cut=cutoff(scores,old[:len(cal)])
            policies[arm]=dict(weights=params,ignored=ignored,cut=cut,
                               calibration_negatives=int((old[:len(cal)]<.5).sum()),
                               calibration_additions=int(((old[:len(cal)]<.5)&(np.array(scores)>cut)).sum()))
        models[str(fold)]=policies
        print(fold,len(train),len(cal),len(test),policies["review"]["ignored"],flush=True)
    obj=dict(models=models,fields=r.EXTRA,parents=r.PARENTS,sklearn=sklearn_version)
    dest.write_text(json.dumps(obj,separators=(",",":"),allow_nan=False)+"\n")
    print(sha256(dest.read_bytes()).hexdigest())


if __name__=="__main__":
    with threadpool_limits(limits=1):
        build(Path(sys.argv[1]))
