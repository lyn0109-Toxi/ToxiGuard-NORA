"""Fit on prior public panels before opening the new DIQTA reference workbook."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json
import sys

import numpy as np
import openpyxl
from rdkit import rdBase
from sklearn import __version__ as sklearn_version
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from nora import qt_exposure as qt
from scripts.build_nam_fusion import canonical


def fit(mode):
    rows = qt.training(mode)
    x = np.stack([qt.features(r["smiles"],qt.public(r["smiles"]),mode) for r in rows])
    y = np.array([r["reference"] for r in rows])
    scaled = StandardScaler().fit(x)
    z = scaled.transform(x)
    params = dict(low=x.min(0).tolist(),high=x.max(0).tolist(),mean=scaled.mean_.tolist(),
                  scale=scaled.scale_.tolist(),counts=dict(n=len(y),positive=int(y.sum()),
                  sources=Counter(r["source"] for r in rows)),train_sha256=qt.digest(rows))
    for arm,n in (("structure",4),("assay",5),("combined",6)):
        penalty = ({"alpha":1/qt.REGULARIZATION} if "alpha" in LogisticRegression().get_params()
                   else {"C":qt.REGULARIZATION})
        model = LogisticRegression(**penalty,class_weight="balanced",solver="lbfgs",
                                   max_iter=2000,tol=1e-10).fit(z[:,:n],y)
        if model.n_iter_.max()>=2000:
            raise ValueError("Failed to converge")
        params[arm] = dict(beta=model.coef_[0].tolist(),bias=float(model.intercept_[0]))
    for arm,n in (("structure",4),("assay",5),("combined",6)):
        b = params[arm]
        expected = 1/(1+np.exp(-(z[:,:n]@b["beta"]+b["bias"])))
        for r,v in zip(rows,expected):
            s = r["smiles"]
            actual = qt.predict(s,qt.public(s),mode,params)[arm+"_score"]
            if abs(actual-v)>1e-10:
                raise ValueError("Score mismatch")
    return params


def identify(value):
    if not isinstance(value,str) or "." in value:
        return "multicomponent"
    try:
        s = canonical(value)
        if s and qt.org.supported(s):
            return qt.nam.external.identity(s)
    except (ValueError,RuntimeError):
        pass
    return "unsupported"


def audit(path):
    if sha256(path.read_bytes()).hexdigest()!=qt.DIQT:
        raise ValueError("Unexpected public data")
    book = openpyxl.load_workbook(path,read_only=True,data_only=True)
    records = list(book.worksheets[0].values)
    if records[0][0]!="SMILES" or records[0][3]!="label" or len(records)!=256:
        raise ValueError("Different schema")
    # The source's canonical_smiles column discards stereochemistry. Use column A.
    ids = [identify(r[0]) for r in records[1:]]
    freq = Counter(k[1] for k in ids if isinstance(k,tuple))
    out = []
    for i,k in enumerate(ids,2):
        r = dict(source_row=i,excluded="")
        if isinstance(k,str):
            r["excluded"] = k
        else:
            reason = qt.overlap(k)
            m = qt.public(k[0])
            if freq[k[1]]>1:
                r["excluded"] = "duplicate_family"
            elif reason:
                r["excluded"] = reason
            elif not m:
                r["excluded"] = "no_match"
            elif m["status"]=="identity_hold":
                r["excluded"] = "identity_hold"
            elif not qt.available(m,"category"):
                r["excluded"] = "unresolved"
            else:
                r["assay_row"] = m["assay_row"]
        out.append(r)
    # Retain row links, eligible labels and exclusion reasons only.
    for r in out:
        if not r["excluded"]:
            y = records[r["source_row"]-1][3]
            if type(y) is not int or y not in (0,1):
                raise ValueError("Invalid reference")
            r["reference"] = y
    return out


def main(path,dest):
    with threadpool_limits(limits=1),rdBase.BlockLogs():
        models = {k:fit(k) for k in qt.MODES}
        result = dict(models=models,model_sha256=qt.digest(models),upstream=qt.ev.SHA,
                      sklearn=sklearn_version,rdkit=rdBase.rdkitVersion,input=qt.DIQT,
                      cut=qt.CUT,limit=qt.LIMIT,c=qt.REGULARIZATION)
        result["audit"] = audit(path)
    raw = (json.dumps(result,allow_nan=False,indent=2,sort_keys=True)+"\n").encode()
    dest.write_bytes(raw)
    print(result["model_sha256"],sha256(raw).hexdigest())
    print(Counter(r["excluded"] for r in result["audit"]))


if __name__=="__main__":
    main(Path(sys.argv[1]),Path(sys.argv[2]))
