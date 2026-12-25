"""Retrospective comparison on non-overlapping scaffolds. No retraining or evidence writes."""
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path

from rdkit import Chem
from rdkit.Chem.Scaffolds import MurckoScaffold

from . import structure_prediction as engine
from .nme_screen import descriptors, comparison_score
from .nme_validation import DIGEST, bundle, records, summarize

FILE = Path(__file__).resolve().parents[1]/"data"/"livertox_challenge.json"
SHA = "f0da22165691dbfd948176d1c2725b9f3ae93119bbe19c716d6c1091cca8da6d"
BOOK = "https://www.ncbi.nlm.nih.gov/books/NBK571102/"
MIRROR = "https://dilimap.s3.amazonaws.com/public/data/LiverTox.csv"


def identity(canonical):
    family = engine.grouping_identity(canonical)
    mol = Chem.MolFromSmiles(family["family_smiles"])
    scaffold = MurckoScaffold.MurckoScaffoldSmiles(mol=mol, includeChirality=False) or "ACYCLIC"
    return canonical, family["family_sha256"], scaffold


@lru_cache(maxsize=1)
def known():
    source = records()["oof"]
    return tuple(frozenset(r[key] for r in source) for key in ("smiles","family","scaffold"))


def overlap(keys):
    for key, values, reason in zip(keys, known(), ("known_structure","known_family","known_scaffold")):
        if key in values:
            return reason
    return None


def screen(smiles):
    """Reproduce both frozen scores without receiving names, grades or approval years."""
    parsed = engine.parse_structure(smiles=smiles)
    if parsed["canonical_smiles"] != smiles:
        raise ValueError("Noncanonical structure")
    if overlap(identity(smiles)):
        raise ValueError("Overlap with at least one benchmark")
    report = engine.predict_structure(parsed)
    liver = next(x for x in report["endpoints"] if x["key"] == "liver")
    data, manifest = bundle()
    if liver["status"] != "predicted":
        if "liver_model_unavailable" in report.get("warnings", []):
            raise ValueError("Model unavailable")
        return None
    if (liver["model_artifact_sha256"] != manifest["models"]["liver"]["sha256"]
            or report["models_manifest_sha256"] != data["manifest_sha256"]):
        raise ValueError("Inconsistent model version")
    candidate = data["organs"]["liver"]
    p = comparison_score(liver["raw_score"], descriptors(smiles), candidate["comparison_parameters"])
    return dict(baseline_score=liver["score"], stack_score=p,
                inside=liver["applicability"]["status"] == "inside",
                nearest_similarity=liver["applicability"]["nearest_similarity"])


def label(grade):
    if grade not in ("A","B","C","E"):
        raise ValueError("Not a scoreable LiverTox category")
    return int(grade != "E")


def outcomes(row):
    ref = label(row["grade"])
    old, new = int(row["baseline_score"]>=.5), int(row["stack_score"]>=.5)
    def flag(value):
        return ("T" if value == ref else "F") + ("P" if value else "N")
    return dict(row, reference=ref, baseline=old, stack=new, baseline_outcome=flag(old),
                stack_outcome=flag(new), source_url=MIRROR,
                pubchem_url="https://pubchem.ncbi.nlm.nih.gov/compound/"+str(row["cid"]))


@lru_cache(maxsize=1)
def release():
    raw = FILE.read_bytes()
    if sha256(raw).hexdigest() != SHA:
        raise ValueError("Reference file changed")
    data = json.loads(raw)
    if (data["frozen_comparison"] != DIGEST or data["threshold"] != .5 or
            data["model"] != bundle()[1]["models"]["liver"]["sha256"]):
        raise ValueError("Model mismatch")
    seen = set()
    for r in data["cases"]:
        ids = identity(r["smiles"])
        if ids[1:] != (r["family"],r["scaffold"]) or overlap(ids) or ids[1] in seen:
            raise ValueError("Reference overlap")
        seen.add(ids[1])
    if len(seen)+sum(data["excluded"].values()) != data["source_rows"]:
        raise ValueError("Incomplete exclusions")
    return data, [outcomes(r) for r in data["cases"]]


def subset(rows, scope):
    if scope == "all":
        return rows
    if scope == "inside":
        return [r for r in rows if r["inside"]]
    if scope == "recent":
        return [r for r in rows if r["year"].isdigit() and int(r["year"]) >= 2022]
    raise ValueError("Unknown scope")


@lru_cache(maxsize=3)
def performance(scope="all"):
    rows = subset(release()[1], scope)
    prior = int(bundle()[0]["organs"]["liver"]["splits"][5]["majority"])
    return summarize([dict(r, training_majority=prior) for r in rows], policies=("baseline","stack"))
