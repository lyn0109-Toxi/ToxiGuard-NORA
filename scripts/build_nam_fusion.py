"""Build the portable model and assay index from verified local data. No live fetching."""
from collections import Counter, defaultdict
import csv
import gzip
from hashlib import sha256
import io
import json
from pathlib import Path
import sys

import numpy as np
from rdkit import rdBase
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nora import nam_fusion as nam, structure_prediction as engine
from nora.linked_evidence import SOURCE_HASH
from nora.nme_screen import descriptors
from scripts.build_nme_replay import SEED, train_base, audit_split, sklearn_version

IC, MAP = "compound_cell_viability_IC10.csv", "compound_DILI_labels.csv"
SOURCES = {IC: SOURCE_HASH[IC], MAP: SOURCE_HASH[MAP], "tox21.csv.gz": nam.TOX_SHA}


def read(folder, filename):
    raw = (folder / filename).read_bytes()
    if sha256(raw).hexdigest() != SOURCES[filename]:
        raise ValueError("Changed input " + filename)
    if filename.endswith(".gz"):
        raw = gzip.decompress(raw)
    return csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))


def canonical(smiles):
    try:
        with rdBase.BlockLogs():
            p = engine.parse_structure(smiles=smiles)
        if not p["properties"]["unsupported_elements"] and not p["input_properties"]["radical_electrons"]:
            return p["canonical_smiles"]
    except (RuntimeError, ValueError):
        return None


def collapse(panels):
    columns = [set(col)-{"?"} for col in zip(*panels)]
    return "".join(next(iter(c)) if len(c) == 1 else "?" for c in columns), sum(len(c)>1 for c in columns)


def measurements(folder):
    audit, tox, names, phh = Counter(), defaultdict(list), defaultdict(set), defaultdict(list)
    for r in read(folder, "tox21.csv.gz"):
        audit["tox21_rows"] += 1
        panel = "".join(r[k] or "?" for k in nam.ASSAYS)
        nam.measurement(panel)
        for char, key in zip("01?", ("inactive","active","missing")):
            audit[key] += panel.count(char)
        s = canonical(r["smiles"])
        if s:
            tox[s].append((panel, r["mol_id"]))
        else:
            audit["tox21_rejected"] += 1
    # Read only the identity fields. No DILI classification is joined to the assay features.
    for r in read(folder, MAP):
        names[r["compound_name"].strip().casefold()].add(canonical(r["smiles"]))
    for i, r in enumerate(read(folder, IC), 2):
        if not r["IC10_uM"].strip():
            continue
        v = float(r["IC10_uM"])
        nam.measurement(ic10=v)
        audit["ic10_numeric"] += 1
        keys = names[r["Compound"].strip().casefold()]
        if len(keys) == 1 and None not in keys:
            phh[next(iter(keys))].append((v, i))
    profiles = {}
    for s in sorted(tox.keys() | phh.keys()):
        panel, n = collapse([row[0] for row in tox[s]]) if s in tox else (nam.EMPTY,0)
        audit["conflict_cells"] += n
        audit["merged_structures"] += int(len(tox[s])>1)
        vals = {row[0] for row in phh[s]}
        ic10 = next(iter(vals)) if len(vals)==1 else None
        if not ic10 and panel == nam.EMPTY:
            continue
        audit["ic10_linked"] += int(ic10 is not None)
        audit["tox21_8plus"] += int(panel.count("?") <= 4)
        profiles[s] = nam.measurement(panel, ic10, "|".join(x[1] for x in tox[s]),
                                      "|".join(str(x[1]) for x in phh[s]) if ic10 else "")
    audit["profiles"] = len(profiles)
    return profiles, dict(audit)


def cutoff(y, baseline, scores):
    if len(set(y)) < 2:
        return .5
    positive = y == 1
    target = (baseline[positive] >= .5).mean()-.05
    candidates = []
    for cut in np.unique(np.r_[scores,.5,1.]):
        pred = scores >= cut
        sens = pred[positive].mean()
        if sens >= target:
            candidates.append((int((~pred & ~positive).sum()), int(pred[positive].sum()), -abs(cut-.5), cut))
    return float(max(candidates)[-1])


def fit(d, assays, y):
    observed = np.isfinite(assays)
    means = np.nansum(assays,axis=0)/np.maximum(1,observed.sum(0))
    x = np.column_stack([StandardScaler().fit_transform(d), nam.centered(assays,means)])
    lr = LogisticRegression(C=.1, max_iter=2000, random_state=SEED).fit(x,y)
    return dict(mean=means.tolist(), beta=lr.coef_[0][-len(means):].tolist(),
                observed=observed.sum(0).tolist(), low=d[:,:4].min(0).tolist(), high=d[:,:4].max(0).tolist(),
                train_n=len(y), train_positive=int(y.sum()))


def base_predictions(x,y,groups,train,cal,test,fixed):
    # Do not use another fold's OOF scores for calibration: they could depend on this test fold.
    if fixed is None:
        model = train_base(x[train], y[train], groups[train])
        raw = model.predict_proba(x[np.r_[cal,test]])[:,1]
        logits = np.array([engine.calibration_logit(s) for s in raw])[:,None]
        reg = LogisticRegression(max_iter=1000, random_state=SEED).fit(logits[:len(cal)], y[cal])
        return reg.predict_proba(logits)[:,1]
    c = fixed["calibrator"]
    return np.array([engine._sigmoid(c["coefficient"]*engine.calibration_logit(
        engine.raw_model_probability(v, fixed))+c["intercept"]) for v in x[np.r_[cal,test]]])


def build_organ(organ, profiles):
    model = engine._load_model(organ)[0]
    refs = model["reference_identities"]
    rows = [r for r in nam.replay.records()["oof"] if r["organ"] == organ]
    fixed = [r for r in nam.replay.records()["frozen"] if r["organ"] == organ]
    if [r["canonical_smiles"] for r in refs] != [r["smiles"] for r in rows]:
        raise ValueError("Bad reference order")
    x = np.stack([engine.fingerprint_bits(r["smiles"]) for r in rows])
    d = np.stack([descriptors(r["smiles"]) for r in rows])
    groups = np.array([r["scaffold"] for r in rows])
    y = np.array([r["reference"] for r in rows])
    m = [profiles.get(r["smiles"],nam.measurement()) for r in rows]
    valid = np.array([nam.eligible(a,organ) for a in m])
    assays = np.stack([nam.values(a,organ) for a in m])
    results = {}
    for fold in (1,2,3,4,5,"frozen"):
        frozen = fold == "frozen"
        train = np.array([i for i,r in enumerate(rows) if nam.training(r,fold)])
        test = np.array([i for i,r in enumerate(rows) if
                         (r["original_partition"] == "test" if frozen else r["fold"] == fold)])
        cal = np.setdiff1d(np.arange(len(rows)), np.r_[train,test])
        audit_split(refs,train,cal,test)
        p = base_predictions(x,y,groups,train,cal,test,model["weights"] if frozen else None)
        check = fixed if frozen else [rows[i] for i in test]
        if not np.allclose(p[len(cal):], [r["baseline_score"] for r in check], atol=1e-10, rtol=0):
            raise ValueError("Different model replay")
        tr = train[valid[train]]
        model_params = fit(d[tr], assays[tr], y[tr])
        old = p[:len(cal)][valid[cal]]
        idx = cal[valid[cal]]
        new = np.array([nam.score(base, m[i], organ, model_params) for base,i in zip(old,idx)])
        model_params.update(cal_n=len(idx),cal_positive=int(y[idx].sum()),
                            cut=cutoff(y[idx],old,new),control_cut=cutoff(y[idx],old,old))
        results[str(fold)] = model_params
        print(organ, fold, len(tr), len(idx), "replayed", len(test), flush=True)
    return results


def build(folder, output):
    profiles, audit = measurements(folder)
    print(audit,flush=True)
    lines = ["smiles\tpanel\ttox21_ids\tic10_uM\tic10_rows"]
    for s,m in profiles.items():
        lines.append("\t".join((s,m["panel"],m["tox21_ids"],str(m["ic10"] or ""),m["ic10_rows"] or "-")))
    data = ("\n".join(lines)+"\n").encode()
    with threadpool_limits(1):
        models = {k:build_organ(k,profiles) for k in nam.ORGANS}
    meta = dict(assays=nam.ASSAYS, audit=audit, replay=nam.replay.DIGEST, external=nam.external.SHA,
                sources=SOURCES, profile_sha256=sha256(data).hexdigest(), models=models, seed=SEED,
                rdkit=rdBase.rdkitVersion, sklearn=sklearn_version)
    raw = (json.dumps(meta,indent=1,allow_nan=False)+"\n").encode()
    output.mkdir(exist_ok=True,parents=True)
    (output / "nam_profiles.tsv").write_bytes(data)
    (output / "nam_fusion.json").write_bytes(raw)
    print(sha256(raw).hexdigest())


if __name__ == "__main__":
    build(Path(sys.argv[1]),Path(sys.argv[2]))
