"""Secondary, measurement-dependent screen. No network, patient data or project writes."""
from __future__ import annotations

from functools import lru_cache
from hashlib import sha256
import json
import math
from pathlib import Path

import numpy as np
from rdkit import Chem, DataStructs
from rdkit.Chem import rdFingerprintGenerator

from . import structure_prediction as engine
from . import nme_validation as replay
from . import livertox_challenge as external
from .nme_screen import ORGANS, descriptors

ROOT = Path(__file__).resolve().parents[1] / "data"
SHA = "0504b6e534c17e4df07b258800c600348d70c573fea7bde90307d4f22f4936ed"
ASSAYS = ("NR-AR", "NR-AR-LBD", "NR-AhR", "NR-Aromatase", "NR-ER", "NR-ER-LBD",
          "NR-PPAR-gamma", "SR-ARE", "SR-ATAD5", "SR-HSE", "SR-MMP", "SR-p53")
EMPTY = "?" * len(ASSAYS)
TOX_URL = "https://deepchemdata.s3-us-west-1.amazonaws.com/datasets/tox21.csv.gz"
TOX_SHA = "45d09792492ce049039dd24aa27b07fc79ce20c573187d4d90bcd178c0c0d360"
FP = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=2048, includeChirality=True)


def measurement(panel=EMPTY, ic10=None, ids="", rows=""):
    if not isinstance(panel, str) or len(panel) != 12 or set(panel) - set("?01"):
        raise ValueError("Expected 12 activity calls using 0, 1 or ?")
    if ic10 is not None and (isinstance(ic10, bool) or not math.isfinite(ic10) or ic10 <= 0):
        raise ValueError("Invalid IC10 (µM)")
    return dict(panel=panel, measured=12-panel.count("?"), ic10=ic10, tox21_ids=ids, ic10_rows=rows)


def eligible(m, organ):
    return m["measured"] >= 8 or (organ == "liver" and m["ic10"] is not None)


def values(m, organ):
    x = [float(v) if v != "?" else np.nan for v in m["panel"]]
    if organ == "liver":
        x.append(-math.log10(m["ic10"]) if m["ic10"] is not None else np.nan)
    return np.array(x)


def centered(x, means):
    return np.where(np.isfinite(x), x - np.asarray(means), 0.)


def score(base, m, organ, params):
    if not eligible(m, organ):
        return None
    change = float(centered(values(m, organ), params["mean"]) @ np.asarray(params["beta"]))
    if not math.isfinite(change) or not 0 <= base <= 1:
        raise ValueError("Invalid prediction")
    return engine._sigmoid(engine.calibration_logit(base) + change)


@lru_cache(maxsize=1)
def release():
    meta = replay._checked(ROOT / "nam_fusion.json", SHA)
    raw = (ROOT / "nam_profiles.tsv").read_bytes()
    if (sha256(raw).hexdigest() != meta["profile_sha256"] or meta["replay"] != replay.DIGEST
            or meta["external"] != external.SHA or meta["assays"] != list(ASSAYS)
            or meta["sources"]["tox21.csv.gz"] != TOX_SHA):
        raise ValueError("Measurement release mismatch.")
    profiles = {}
    for line in raw.decode("utf8").splitlines()[1:]:
        key, panel, ids, ic10, rows = line.split("\t")
        profiles[key] = measurement(panel, float(ic10) if ic10 else None, ids, "" if rows == "-" else rows)
    if len(profiles) != meta["audit"]["profiles"]:
        raise ValueError("Incomplete panel")
    return meta, profiles


def training(row, fold):
    return row["original_partition"] == "train" if fold == "frozen" else row["fold"] not in (fold, fold % 5+1)


def fingerprint(smiles):
    return FP.GetFingerprint(Chem.MolFromSmiles(smiles))


@lru_cache(maxsize=18)
def neighbors(organ, fold):
    profiles = release()[1]
    refs = [r for r in replay.records()["oof"] if r["organ"] == organ and training(r, fold)
            and profiles.get(r["smiles"], {}).get("measured", 0) >= 8]
    return ([fingerprint(r["smiles"]) for r in refs], [r["scaffold"] for r in refs],
            [profiles[r["smiles"]]["panel"] for r in refs])


def support(smiles, m, organ, fold, params):
    if m["measured"] < 10:
        return 0
    d = descriptors(smiles)[:4]
    if (d < params["low"]).any() or (d > params["high"]).any():
        return 0
    fp, groups, panels = neighbors(organ, fold)
    hits = set()
    for s, group, panel in zip(DataStructs.BulkTanimotoSimilarity(fingerprint(smiles), fp), groups, panels):
        if s < .20 or group in hits:
            continue
        shared = [a == b for a, b in zip(m["panel"], panel) if "?" not in (a,b)]
        if len(shared) >= 8 and sum(shared) >= .875*len(shared):
            hits.add(group)
    return len(hits)


def compare(smiles, m, organ, base, inside, fold):
    params = release()[0]["models"][organ][str(fold)]
    new = score(base, m, organ, params)
    if new is None:
        return None
    count = support(smiles, m, organ, fold, params) if not inside else None
    return dict(organ=organ, fold=fold, inside=inside, baseline_score=base, baseline=int(base >= .5),
                control=int(base >= params["control_cut"]), control_cut=params["control_cut"],
                fusion_score=new, fusion_half=int(new >= .5), fusion=int(new >= params["cut"]),
                fusion_cut=params["cut"], neighbors=count, expanded=not inside and count >= 3)


@lru_cache(maxsize=3)
def cases(mode="oof"):
    rows = external.release()[1] if mode == "external" else replay.records()[mode]
    profiles = release()[1]
    out = []
    for r in rows:
        m = profiles.get(r["smiles"], measurement())
        organ, fold = r.get("organ", "liver"), r.get("fold", "frozen")
        result = compare(r["smiles"], m, organ, r["baseline_score"], r["inside"], fold)
        row = {k:r.get(k) for k in ("name","smiles","scaffold","reference","inside","baseline_score","baseline")}
        row.update(m, organ=organ, fold=fold, analysis=mode, matched=result is not None,
                   ic10_used=result is not None and organ=="liver" and m["ic10"] is not None,
                   active_calls=m["panel"].count("1"),
                   source=r.get("source","LiverTox"), url=r.get("url",r.get("source_url")),
                   source_ids=r.get("source_ids",r.get("cid")), expanded=False)
        if result:
            row.update(result)
        out.append(row)
    return out

ARMS = {"baseline":"baseline_score", "control":"baseline_score",
        "fusion_half":"fusion_score", "fusion":"fusion_score"}
MODES = ("oof", "frozen", "external")
SCOPES = ("matched", "inside", "expanded")


def selected(rows, scope):
    if scope not in SCOPES:
        raise ValueError("Unknown scope")
    return [r for r in rows if r["matched"] and r[scope]]


@lru_cache(maxsize=9)
def metrics(mode="oof", scope="matched"):
    result = {}
    for key in (("liver",) if mode == "external" else ORGANS):
        rows = [r for r in cases(mode) if r["organ"] == key]
        s = replay.summarize(selected(rows, scope), policies=ARMS, score_fields=ARMS)
        s.update(total=len(rows), baseline_domain=sum(r["inside"] for r in rows),
                 measured=len(selected(rows,"matched")), extra=len(selected(rows,"expanded")))
        result[key] = s
    return result


def report(mode, scope):
    meta = release()[0]
    return dict(mode=mode,scope=scope,model_sha256=SHA,
                **{k:meta[k] for k in ("sources","audit","profile_sha256","replay","external","assays")},
                metrics=metrics(mode,scope))


def export(rows):
    keys = list(dict.fromkeys(k for r in rows for k in r))
    return replay.export_cases([{k:r.get(k) for k in keys} for r in rows])


def screen(run, *, manual=None):
    """Always recheck structure and model versions. Never use a stored train score."""
    from .structure_prediction_service import validate_structure_runs
    validate_structure_runs([run], run["project_id"])
    saved = run["structure"]
    parent = engine.parse_structure(smiles=saved["input_canonical_smiles"])
    s = parent["canonical_smiles"]
    if parent["structure_sha256"] != run["structure_sha256"] or parent["input_properties"]["fragment_count"] != 1:
        raise ValueError("Review the parent structure")
    expected, manifest = replay.bundle()
    fresh = engine.predict_structure(parent)
    if any(r.get("models_manifest_sha256") != expected["manifest_sha256"] for r in (fresh,run["report"])):
        raise ValueError("Stale models")
    meta, profiles = release()
    if manual is None:
        m, origin = profiles.get(s,measurement()), "public"
    else:
        origin = manual["source"].strip()
        if not origin or len(origin)>300 or manual.get("confirmed") is not True:
            raise ValueError("Confirm measured assay provenance")
        m = measurement(manual["panel"],manual.get("ic10"))
    out = dict(model_sha256=SHA, structure_sha256=run["structure_sha256"], run_id=run["run_id"],
               smiles=s, source=origin, user_supplied=manual is not None, measurement=m, assays=ASSAYS,
               source_hashes=meta["sources"] if manual is None else {}, results=[], held={},
               purpose="research_comparison_only", threshold=.5)
    stored = {r["key"]:r for r in run["report"]["endpoints"]}
    for row in fresh["endpoints"]:
        k = row["key"]
        if k not in ORGANS:
            continue
        if (row["status"] != "predicted" or stored[k]["status"] != "predicted"
                or any(r.get("model_artifact_sha256") != manifest["models"][k]["sha256"]
                       for r in (row,stored[k]))):
            out["held"][k] = "unavailable"
            continue
        if not eligible(m,k):
            out["held"][k] = "insufficient"
            continue
        match = row["reference_match"]
        if match["matched"]:
            held = next(r for r in replay.records()["oof"] if r["smiles"]==s and r["organ"]==k)
            base, inside, fold = held["baseline_score"], held["inside"], held["fold"]
        elif match["family_matched"]:
            out["held"][k] = "related_reference"
            continue
        else:
            base, inside, fold = row["score"], row["applicability"]["status"]=="inside", "frozen"
        out["results"].append(compare(s,m,k,base,inside,fold))
    return out
