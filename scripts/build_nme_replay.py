"""Reproduce the grouped, structure-only benchmark described in docs/NME_REPLAY_KR.md."""
from __future__ import annotations

import argparse
from collections import Counter
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np
from rdkit import Chem
from rdkit.Chem.Scaffolds import MurckoScaffold
from sklearn import __version__ as sklearn_version
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GridSearchCV, GroupKFold, StratifiedGroupKFold
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nora import structure_prediction as engine
from nora.nme_screen import DESCRIPTORS, ORGANS, comparison_score, descriptors

SEED = 20261214


def verify_sources(directory):
    """Optional workbook verification. Files must be supplied locally, never fetched here."""
    from scripts import prepare_structure_data as prep
    prep.RAW = Path(directory)
    prep.prepare_raw(False)
    raw = {(r["endpoint"], r["raw_record_id"]): r for r in prep.source_rows()}
    facts = json.loads((engine.MODEL_DIR / "source_records.json").read_bytes())["records"]
    for row in facts:
        ref = raw[row["endpoint"], row["raw_record_id"]]
        for key in ("compound_name", "source_row", "source_sheet", "label", "source_label", "raw_file_sha256"):
            if str(ref[key]).strip() != str(row[key]).strip():
                raise ValueError("FDA workbook mismatch at " + row["raw_record_id"])
    print("FDA row matches", len(facts), "of", len(raw), flush=True)


def assign_folds(records):
    # Assign structures across all endpoints without passing labels to the splitter.
    family_groups, by_structure = {}, {}
    for row in records:
        scaffold = row["scaffold"]
        if family_groups.setdefault(row["family_sha256"], scaffold) != scaffold:
            raise ValueError("A chemical family spans scaffolds.")
        if by_structure.setdefault(row["canonical_smiles"], scaffold) != scaffold:
            raise ValueError("Inconsistent grouping for a structure.")
    names = sorted(by_structure)
    groups = [by_structure[s] for s in names]
    folds = {}
    for fold, (_, held) in enumerate(GroupKFold(n_splits=5).split(names, groups=groups)):
        for i in held:
            folds[names[i]] = fold
    return folds


def audit_split(records, train, cal, test):
    sets = [set(indices) for indices in (train, cal, test)]
    if set.union(*sets) != set(range(len(records))) or sum(map(len, sets)) != len(records):
        raise ValueError("Missing or overlapping split rows.")
    for key in ("canonical_smiles", "scaffold", "family_sha256"):
        groups = [{records[i][key] for i in indices} for indices in sets]
        if sum(map(len, groups)) != len(set.union(*groups)):
            raise ValueError("Split leakage: " + key)


@lru_cache(maxsize=None)
def features(smiles):
    parsed = engine.parse_structure(smiles=smiles)
    if parsed["canonical_smiles"] != smiles:
        raise ValueError("Parent changed on replay.")
    family = engine.grouping_identity(smiles)
    scaffold = MurckoScaffold.MurckoScaffoldSmiles(mol=Chem.MolFromSmiles(family["family_smiles"]),
                                                  includeChirality=False) or "ACYCLIC"
    return engine.fingerprint_bits(smiles), descriptors(smiles), family["family_sha256"], scaffold


def train_base(x, labels, groups):
    """Repeat selection *inside* each outer training partition."""
    splits = list(StratifiedGroupKFold(3, shuffle=True, random_state=SEED).split(x, labels, groups))
    for a, b in splits:
        if set(groups[a]) & set(groups[b]) or any(len(set(labels[i])) != 2 for i in (a,b)):
            raise ValueError("Invalid inner split.")
    choices = [
        (LogisticRegression(max_iter=2000, random_state=SEED), {"C": [.1, 1., 10.]}),
        (RandomForestClassifier(n_estimators=200, random_state=SEED, n_jobs=1), {"min_samples_leaf": [1, 3]})]
    trials = [GridSearchCV(m, grid, cv=splits, scoring="average_precision", n_jobs=1,
                           error_score="raise").fit(x, labels) for m, grid in choices]
    return max(trials, key=lambda r: r.best_score_)


def similarity(x, reference):
    overlap = x.astype(float) @ reference.T
    return np.max(overlap / (x.sum(1)[:, None] + reference.sum(1) - overlap), axis=1)


def predict_split(train_x, train_d, labels, groups, cal_x, cal_d, truth, test_x, test_d, frozen=None):
    """The evaluation argument is two feature matrices. Never pass target labels or names."""
    if len(set(labels)) != 2 or len(set(truth)) != 2:
        raise ValueError("Insufficient training or calibration class support.")
    if frozen is None:
        tuned = train_base(train_x, labels, groups)
        model_name = type(tuned.best_estimator_).__name__
        raw_cal, raw_test = [tuned.predict_proba(matrix)[:, 1] for matrix in (cal_x, test_x)]
    else:
        model_name = frozen["kind"]
        raw_cal, raw_test = [np.array([engine.raw_model_probability(v, frozen) for v in matrix])
                             for matrix in (cal_x, test_x)]
    raw = [np.array([engine.calibration_logit(p) for p in v]) for v in (raw_cal, raw_test)]
    if frozen is None:
        sigmoid = LogisticRegression(max_iter=1000, random_state=SEED).fit(raw[0][:, None], truth)
        baseline = sigmoid.predict_proba(raw[1][:, None])[:, 1]
    else:
        c = frozen["calibrator"]
        baseline = np.array([engine._sigmoid(c["coefficient"] * p + c["intercept"]) for p in raw[1]])
    scaler = StandardScaler().fit(train_d)
    model = LogisticRegression(C=.1, max_iter=2000, random_state=SEED).fit(scaler.transform(train_d), labels)
    combined = [np.column_stack((logits, model.decision_function(scaler.transform(d))))
                for logits, d in zip(raw, (cal_d, test_d))]
    layer = LogisticRegression(C=1., max_iter=1000, random_state=SEED).fit(combined[0], truth)
    upgraded = layer.predict_proba(combined[1])[:, 1]
    params = {"mean": scaler.mean_.tolist(), "scale": scaler.scale_.tolist(),
              "beta": model.coef_[0].tolist(), "bias": float(model.intercept_[0]),
              "stack": layer.coef_[0].tolist(), "intercept": float(layer.intercept_[0])}
    replay = [comparison_score(p, d, params) for p, d in zip(raw_test, test_d)]
    if not np.allclose(replay, upgraded, rtol=0, atol=1e-11):
        raise ValueError("Stack replay mismatch.")
    # Same applicability diagnostic as the fingerprint benchmark, not a guarantee.
    sim_cut = max(.35, float(np.quantile(similarity(cal_x, train_x), .1, method="lower")))
    sim = similarity(test_x, train_x)
    within = ((test_d[:, :4] >= train_d[:, :4].min(0)) & (test_d[:, :4] <= train_d[:, :4].max(0))).all(1)
    data = [[float(p), float(q), round(float(s), 6), int(ad)]
            for p,q,s,ad in zip(baseline, upgraded, sim, within & (sim >= sim_cut))]
    meta = {"n_train": len(labels), "n_cal": len(truth), "n_test": len(test_x), "base": model_name,
            "threshold": float(truth.mean()), "similarity_cut": sim_cut, "majority": int(labels.mean() >= .5)}
    return data, meta, params


def run_organ(model, folds):
    rows = model["reference_identities"]
    vectors = [features(r["canonical_smiles"]) for r in rows]
    if any(v[2:] != (r["family_sha256"], r["scaffold"]) for v,r in zip(vectors, rows)):
        raise ValueError("Grouping does not match source structures.")
    x = np.stack([v[0] for v in vectors])
    d = np.stack([v[1] for v in vectors])
    groups = np.array([r["scaffold"] for r in rows])
    y = np.array([r["label"] for r in rows])
    ids = np.array([folds[r["canonical_smiles"]] for r in rows])
    oof, meta = [None] * len(rows), []
    for fold in range(6):
        fixed = fold == 5
        if fixed:
            train, cal, test = [np.array([i for i,r in enumerate(rows) if r["partition"] == part])
                                for part in ("train", "calibration", "test")]
        else:
            train, cal, test = [np.flatnonzero(mask) for mask in
                                (~np.isin(ids, [fold, (fold+1)%5]), ids == (fold+1)%5, ids == fold)]
        audit_split(rows, train, cal, test)
        data, stats, params = predict_split(x[train], d[train], y[train], groups[train], x[cal], d[cal],
                                           y[cal], x[test], d[test], model["weights"] if fixed else None)
        if fixed:
            frozen = [[int(i), *pred] for i, pred in zip(test, data)]
            counts = Counter(("t" if int(p >= .5) == y[i] else "f") + ("p" if p >= .5 else "n")
                             for i,p,*_ in frozen)
            if dict(counts) != model["holdout_metrics"]["confusion"]:
                raise ValueError("Frozen confusion mismatch.")
        else:
            for i, prediction in zip(test, data):
                if oof[i] is not None:
                    raise ValueError("Repeated out-of-fold prediction.")
                oof[i] = [fold, *prediction]
        meta.append(stats)
        print(model["endpoint"], fold, stats["base"], stats["n_test"], flush=True)
    if None in oof:
        raise ValueError("Missing out-of-fold predictions.")
    return {"oof": oof, "frozen": frozen, "splits": meta, "comparison_parameters": params}


def build():
    models = {k: engine._load_model(k)[0] for k in ORGANS}
    folds = assign_folds([r for model in models.values() for r in model["reference_identities"]])
    with threadpool_limits(limits=1):
        results = {k: run_organ(m, folds) for k,m in models.items()}
    return {"schema": "ntr-nme-1", "manifest_sha256": sha256((engine.MODEL_DIR/"manifest.json").read_bytes()).hexdigest(),
            "seed": SEED, "features": DESCRIPTORS, "sklearn": sklearn_version, "rdkit": engine.rdBase.rdkitVersion,
            "unique_structures": len(folds), "organs": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, help="Verify the three pinned FDA XLSX files before building")
    parser.add_argument("--output", type=Path, default=ROOT/"validation_reports"/"nme_review"/"replay.json")
    args = parser.parse_args()
    if args.raw:
        verify_sources(args.raw)
    replay = build()
    args.output.parent.mkdir(exist_ok=True, parents=True)
    payload = (json.dumps(replay, separators=(",", ":"), allow_nan=False)+"\n").encode()
    args.output.write_bytes(payload)
    print(args.output, sha256(payload).hexdigest())
