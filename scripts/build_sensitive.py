"""Fit on development data only. External outcomes are never used for fitting."""
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np
from sklearn import __version__ as sklearn_version
from sklearn.linear_model import LogisticRegression
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nora import sensitive as sc, nam_fusion as nam, graph_nams as g
from scripts.build_nme_replay import audit_split
from scripts.prepare_patch32 import CHECKSUMS


def threshold(y, values, target):
    y, values = np.asarray(y), np.asarray(values)
    if (target not in sc.TARGETS or set(y) != {0,1} or values.shape != y.shape
            or not np.all((values >= 0) & (values <= 1))):
        raise ValueError("Invalid calibration panel")
    positives = int(y.sum())
    options = []
    for cut in np.unique(np.r_[values,.5]):
        pred = values >= cut
        fn = int((~pred & (y == 1)).sum())
        if (positives-fn)*100 >= target*positives:
            fp = int((pred & (y == 0)).sum())
            options.append((sc.COST*fn+fp, fn, fp, abs(cut-.5), float(cut)))
    cost, fn, fp, _, cutoff = min(options)
    return dict(n=len(y), positive=positives, cutoff=cutoff, fn=fn, fp=fp, cost=cost,
                sensitivity=(positives-fn)/positives)


def specificity_cut(y, scores):
    """Exploratory specificity floor on calibration negatives only."""
    y, scores = np.asarray(y), np.asarray(scores)
    negative = int((y == 0).sum())
    if not negative or not np.isfinite(scores).all():
        raise ValueError("No negative calibration support")
    # Smallest boundary guaranteeing at least 80% specificity, including tied negatives.
    highest = np.sort(scores[y == 0])[::-1][negative//5]
    cutoff = float(np.nextafter(highest, np.inf))
    return dict(cutoff=cutoff, negative=negative, fp=int(((scores >= cutoff) & (y == 0)).sum()),
                fn=int(((scores < cutoff) & (y == 1)).sum()))


def fit(x, bits, y, train, cal):
    obs = x[train]
    n = np.maximum(np.isfinite(obs).sum(axis=0), 1)
    mean = np.nansum(obs, axis=0)/n
    scale = np.sqrt((nam.centered(obs, mean)**2).sum(axis=0)/n)
    indices = np.argsort(-bits[train].sum(axis=0, dtype=int), kind="stable")[:128]
    model = dict(train=len(train), mean=mean.tolist(), scale=np.where(scale < 1e-8,1,scale).tolist(),
                 bits=indices.tolist())
    mat = sc.transform(x[train], bits[train], model)
    for arm, weight in (("equal",1), ("weighted",sc.COST)):
        penalty = {"alpha":10.} if "alpha" in LogisticRegression().get_params() else {"C":.1}
        lr = LogisticRegression(**penalty, max_iter=2000, tol=1e-9, class_weight={0:1,1:weight})
        lr.fit(mat,y[train])
        if lr.n_iter_.max() >= lr.max_iter:
            raise ValueError("Convergence failure")
        model[arm] = dict(beta=lr.coef_[0].round(5).tolist(), intercept=round(float(lr.intercept_[0]),5))
    p = [sc.scores(x[i], bits[i], model)["weighted_score"] for i in cal]
    np.testing.assert_allclose(p, lr.predict_proba(sc.transform(x[cal], bits[cal], model))[:,1], atol=1e-4)
    model["calibration"] = {str(t):threshold(y[cal], p, t) for t in sc.TARGETS}
    model["specificity"] = specificity_cut(y[cal], p)
    return model


def drug_models(organ):
    refs = nam.engine._load_model(organ)[0]["reference_identities"]
    rows = [r for r in nam.replay.records()["oof"] if r["organ"] == organ]
    if [r["smiles"] for r in rows] != [r["canonical_smiles"] for r in refs]:
        raise ValueError("Index mismatch")
    x = np.stack([sc.features(r["smiles"], organ) for r in rows])
    bits = np.stack([nam.engine.fingerprint_bits(r["smiles"]) for r in rows])
    y = np.array([r["reference"] for r in rows])
    models = {}
    for fold in (1,2,3,4,5,"frozen"):
        train = [i for i,r in enumerate(rows) if nam.training(r, fold)]
        test = [i for i,r in enumerate(rows) if (r["original_partition"] == "test"
                                                 if fold == "frozen" else r["fold"] == fold)]
        cal = sorted(set(range(len(rows))) - set(train) - set(test))
        audit_split(refs, train, cal, test)
        models[str(fold)] = fit(x,bits,y,train,cal)
    return models


def patch_model():
    rows = [r for r in g.release()[2].values() if r["588834"]]
    train = [i for i,r in enumerate(rows) if r["split"] == "train"]
    cal = [i for i,r in enumerate(rows) if r["split"] != "train"]
    if {rows[i]["scaffold"] for i in train} & {rows[i]["scaffold"] for i in cal}:
        raise ValueError("Overlapping hERG scaffold")
    x = np.stack([sc.features(r["smiles"], "herg") for r in rows])
    bits = np.stack([nam.engine.fingerprint_bits(r["smiles"]) for r in rows])
    y = np.array([int(r["588834"][0]) for r in rows])
    return {"588834":fit(x,bits,y,train,cal)}


def build(path):
    with threadpool_limits(limits=1):
        models = {k:drug_models(k) for k in nam.ORGANS}
        models["herg"] = patch_model()
    artifact = dict(protocol=sc.PROTOCOL, models=models, cost=sc.COST, targets=sc.TARGETS,
                    parents=[g.SHA, nam.SHA, nam.replay.DIGEST], table=sha256(sc.PATCH.read_bytes()).hexdigest(),
                    supplements=dict(zip(sc.SOURCES, CHECKSUMS)), sklearn=sklearn_version,
                    rdkit=nam.engine.rdBase.rdkitVersion)
    path.write_text(json.dumps(artifact, allow_nan=False, separators=(",",":"))+"\n")
    print(sha256(path.read_bytes()).hexdigest())


if __name__ == "__main__":
    build(Path(sys.argv[1]))
