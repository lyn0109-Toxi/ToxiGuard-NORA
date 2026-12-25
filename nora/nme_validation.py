"""Join blinded predictions to pinned FDA classifications and summarize paired errors."""
from __future__ import annotations

import csv
from functools import lru_cache
from hashlib import sha256
import io
import json
from pathlib import Path

import numpy as np
from sklearn.metrics import average_precision_score, roc_auc_score

from . import structure_prediction as engine
from .nme_screen import DESCRIPTORS, ORGANS, comparison_score, descriptors

ARTIFACT = Path(__file__).resolve().parents[1] / "data" / "nme_replay.json"
DIGEST = "ad540fdf340c66fb0a313e0e644b5bf44ce9bf96775c63ea64bb19fc3660f52b"
POLICIES = ("baseline", "stack", "balanced")
SOURCES = {
    "liver": ("DILIrank 2.0", "https://www.fda.gov/science-research/liver-toxicity-knowledge-base-ltkb/drug-induced-liver-injury-rank-dilirank-20-dataset"),
    "cardiac": ("DICTrank", "https://www.fda.gov/science-research/bioinformatics-tools/drug-induced-cardiotoxicity-rank-dictrank-dataset"),
    "kidney": ("DIRIL", "https://www.fda.gov/science-research/bioinformatics-tools/drug-induced-renal-injury-list-diril-dataset"),
}


def _checked(path, digest):
    data = path.read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError("The structure benchmark and reference release do not match.")
    return json.loads(data)


@lru_cache(maxsize=1)
def bundle():
    data = _checked(ARTIFACT, DIGEST)
    manifest = _checked(engine.MODEL_DIR / "manifest.json", data["manifest_sha256"])
    if (data["schema"] != "ntr-nme-1" or tuple(data["features"]) != DESCRIPTORS
            or data["rdkit"] != engine.rdBase.rdkitVersion):
        raise ValueError("Incompatible NME benchmark.")
    return data, manifest


@lru_cache(maxsize=1)
def records():
    data, manifest = bundle()
    raw = _checked(engine.MODEL_DIR / "source_records.json", manifest["source_records_sha256"])
    lookup = {(r["endpoint"], r["raw_record_id"]): r for r in raw["records"]}
    rows = {"oof": [], "frozen": []}
    groups = {}
    for key in ORGANS:
        item = data["organs"][key]
        model = _checked(engine.MODEL_DIR / (key + ".json"), manifest["models"][key]["sha256"])
        refs = model["reference_identities"]
        if (len(item["oof"]) != len(refs) or [x[0] for x in item["frozen"]] !=
                [i for i,r in enumerate(refs) if r["partition"] == "test"]):
            raise ValueError("Incomplete replay.")
        for mode in rows:
            for pos, (idx, old, new, sim, inside) in enumerate(item[mode]):
                ref = refs[pos if mode == "oof" else idx]
                fold = idx if mode == "oof" else 5
                settings = item["splits"][fold]
                cut = settings["threshold"]
                source = [lookup[key, rid] for rid in ref["source_record_ids"]]
                if not source or any(int(s["label"]) != ref["label"] for s in source):
                    raise ValueError("Conflicting public labels.")
                if mode == "oof":
                    for field in ("canonical_smiles", "family_sha256", "scaffold"):
                        if groups.setdefault((field, ref[field]), idx) != idx:
                            raise ValueError("Related chemistry crossed folds.")
                def outcome(prediction):
                    return ("T" if prediction == ref["label"] else "F") + ("P" if prediction else "N")
                rows[mode].append({
                    "analysis": mode, "organ": key, "name": ref["name"], "smiles": ref["canonical_smiles"],
                    "fold": fold+1 if mode == "oof" else "frozen", "scaffold": ref["scaffold"],
                    "family": ref["family_sha256"], "original_partition": ref["partition"],
                    "base_algorithm": settings["base"], "baseline_score": old, "stack_score": new,
                    "balanced_cut": cut, "baseline": int(old >= .5), "stack": int(new >= .5),
                    "balanced": int(new >= cut), "training_majority": settings["majority"],
                    "baseline_outcome": outcome(old >= .5), "stack_outcome": outcome(new >= .5),
                    "balanced_outcome": outcome(new >= cut),
                    "review_reason": "outside_baseline_domain" if not inside else
                                     "model_disagreement" if (old >= .5) != (new >= .5) else "models_agree",
                    "inside": bool(inside), "nearest_similarity": sim, "similarity_cut": settings["similarity_cut"],
                    "reference": int(ref["label"]), "category": " / ".join(dict.fromkeys(str(s["source_label"]) for s in source)),
                    "source": SOURCES[key][0], "source_ids": " | ".join(ref["source_record_ids"]),
                    "sheet": source[0]["source_sheet"], "rows": " | ".join(str(s["source_row"]) for s in source),
                    "url": source[0]["source_url"], "file_sha256": source[0]["raw_file_sha256"],
                })
    return rows


def _metrics(y, predicted, scores):
    tp, tn = int(np.sum(y & predicted)), int(np.sum(~y & ~predicted))
    fn, fp = int(np.sum(y & ~predicted)), int(np.sum(~y & predicted))
    sensitivity = tp/(tp+fn) if tp+fn else None
    specificity = tn/(tn+fp) if tn+fp else None
    both = sensitivity is not None and specificity is not None
    return {"n": len(y), "tp": tp, "tn": tn, "fp": fp, "fn": fn, "accuracy": (tp+tn)/len(y),
            "sensitivity": sensitivity, "specificity": specificity,
            "balanced_accuracy": (sensitivity+specificity)/2 if both else None,
            "auroc": float(roc_auc_score(y, scores)) if both else None,
            "average_precision": float(average_precision_score(y, scores)) if both else None,
            "brier": float(np.mean((scores-y)**2))}


def summarize(rows, *, policies=POLICIES, score_fields=None):
    """Re-sample whole scaffolds, using identical weights in each arm."""
    if not rows:
        return {"n": 0}
    y = np.array([r["reference"] for r in rows], dtype=bool)
    groups, codes = np.unique([r["scaffold"] for r in rows], return_inverse=True)
    n = len(groups)
    counts = np.random.default_rng(20261221).multinomial(n, np.full(n, 1/n), size=1000)
    def resample(a):
        return counts @ np.bincount(codes, weights=a.astype(float), minlength=n)
    pos, neg = resample(y), resample(~y)
    good = (pos > 0) & (neg > 0)
    result = {"n": len(y), "positive": int(y.sum()), "n_scaffolds": n, "valid_resamples": int(good.sum()),
              "inside": sum(r["inside"] for r in rows)}
    if "training_majority" in rows[0]:
        result["majority_accuracy"] = float(np.mean(y == [r["training_majority"] for r in rows]))
    for policy in policies:
        p = np.array([r[policy] for r in rows], dtype=bool)
        field = score_fields[policy] if score_fields else ("baseline_score" if policy == "baseline" else "stack_score")
        score = np.array([r[field] for r in rows])
        metrics = _metrics(y, p, score)
        tp, tn = resample(y & p)[good], resample(~y & ~p)[good]
        estimates = {"accuracy": (tp+tn)/(pos[good]+neg[good]),
                     "balanced_accuracy": (tp/pos[good]+tn/neg[good])/2}
        if policy == "baseline":
            original = estimates
        for k, values in estimates.items():
            delta = values - original[k]
            metrics[k+"_ci"] = np.quantile(values, [.025,.975]).tolist() if good.sum() >= 900 and n>1 else None
            metrics[k+"_delta_ci"] = np.quantile(delta, [.025,.975]).tolist() if good.sum() >= 900 and n>1 else None
        result[policy] = metrics
    return result


@lru_cache(maxsize=4)
def summary(mode="oof", inside_only=False):
    return {key: summarize([r for r in records()[mode] if r["organ"] == key and (r["inside"] or not inside_only)])
            for key in ORGANS}


def export_cases(rows):
    stream = io.StringIO(newline="")
    if rows:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        for row in rows:
            writer.writerow({k: "'" + v if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@"))
                              else v for k, v in row.items()})
    return stream.getvalue().encode("utf-8-sig")


def companion(report):
    """Never present a training/calibration match as a prospective assessment."""
    data, manifest = bundle()
    if report.get("models_manifest_sha256") != data["manifest_sha256"]:
        return []
    features = descriptors(report["canonical_smiles"])
    output = []
    for row in report["endpoints"]:
        key = row["key"]
        if key not in ORGANS or row["status"] != "predicted":
            continue
        if row.get("model_artifact_sha256") != manifest["models"][key]["sha256"]:
            continue
        info = data["organs"][key]
        match = row["reference_match"]
        if match.get("matched"):
            held = next(r for r in records()["oof"] if r["organ"] == key and r["smiles"] == report["canonical_smiles"])
            output.append({k: held[k] for k in ("organ","fold","baseline_score","stack_score","balanced_cut","inside","reference")})
        elif not match.get("family_matched") and row["applicability"]["status"] == "inside":
            output.append({"organ": key, "fold": None, "inside": True, "reference": None,
                           "baseline_score": row["score"], "balanced_cut": info["splits"][5]["threshold"],
                           "stack_score": comparison_score(row["raw_score"], features, info["comparison_parameters"])})
    return output
