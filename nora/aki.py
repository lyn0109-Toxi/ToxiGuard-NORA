"""Frozen renal audit and separately linked 72-hour viability measurements."""
from collections import Counter, defaultdict
from functools import lru_cache
import math

from . import renal_analogues as a
from . import nam_fusion as nam

SHA = "aea964e716167a5370db6dbf7bb013b50b6e41ea799c78a1ce4f5244214954fa"
SOURCES = {"OMOP": "https://ohdsi.github.io/MethodEvaluation/reference/omopReferenceSet.html",
           "EU-ADR": "https://ohdsi.github.io/MethodEvaluation/reference/euadrReferenceSet.html",
           "OHDSI": "https://github.com/OHDSI/MethodEvaluation/tree/d7305910f6c6a390a9e423ffc1685a97c017183e/data",
           "Sakolish": "https://doi.org/10.3390/biomedicines13030563",
           "S1": "https://pmc-oa-opendata.s3.amazonaws.com/PMC11940618.1/biomedicines-13-00563-s001.zip",
           "DIRIL": a.renal.SOURCES["DIRIL"]}
MODES = ("renal", "strict", "oof", "frozen")
BUDGETS = (20, 10, 30)
RANK = {"border": "baseline_score", "panel": "review_score", "blend": "blend_score"}
ARMS = ("baseline", *RANK)
LIMIT = 300
PURPOSE = dict(research_only=True, clinical_validation=False, automatic_decision=False,
               cell_measurements_used_as_labels=False, changes_baseline=False)


@lru_cache(maxsize=1)
def release():
    info = nam.replay._checked(nam.ROOT/"aki_evidence.json", SHA)
    if (info["parents"] != [a.SHA, *a.PARENTS] or info["rdkit"] != nam.engine.rdBase.rdkitVersion
            or info["release"] != 1 or len(info["controls"]) != 98
            or len(info["measurements"]) != 12 or len(info["cells"]) != 9):
        raise ValueError("Incompatible renal sources")
    for r in info["measurements"]:
        for key in ("ic10", "ec50"):
            if len(r[key]) != 9 or not all(0 < v <= LIMIT for v in r[key]):
                raise ValueError("Invalid cell measurement")
    return info


def audit():
    return [dict(r) for r in release()["controls"]]


def measurements():
    # Source values at the upper tested concentration are not exact effect estimates.
    return [dict(name=r["name"], cas=r["cas"], cid=r.get("cid"), status=r["status"],
                 cell=cell, comparison_cell=cell == "HepG2", endpoint=key.upper(), hours=72,
                 source_value_uM=value, at_ceiling=value == LIMIT, estimate_uM=value if value < LIMIT else None,
                 smiles=r.get("smiles"), source=SOURCES["Sakolish"], table="S1")
            for r in release()["measurements"] for key in ("ic10", "ec50")
            for cell, value in zip(release()["cells"], r[key], strict=True)]


def screen(run):
    checked = nam.screen(run)
    s = checked["smiles"]
    hit = next((x for x in release()["measurements"] if x.get("smiles") == s), None)
    # Public records only. Resolve after prediction and never use these labels as features.
    entry = next((r for r in audit() if r["status"] == "eligible" and r["smiles"] == s), None)
    control = None
    if entry:
        row = _score(s)
        control = {k: entry[k] for k in ("name", "source", "record", "source_ids", "reference", "cid")}
        control.update(url=SOURCES[entry["source"]], baseline=row["baseline"], inside=row["inside"])
    # No private project, candidate label, or raw query is included in downloads.
    return dict(PURPOSE, structure_sha256=checked["structure_sha256"], version=SHA,
                cells=release()["cells"], hours=72, unit="µM", ceiling=LIMIT, table="S1",
                source=SOURCES["Sakolish"], matched=bool(hit), control=control,
                public={k: hit[k] for k in ("name", "cid", "cas", "ic10", "ec50")} if hit else None)


def _score(s):
    parsed = nam.engine.parse_structure(smiles=s)
    prediction = nam.engine.predict_structure(parsed)
    row = next(r for r in prediction["endpoints"] if r["key"] == "kidney")
    if (parsed["canonical_smiles"] != s or row["status"] != "predicted"
            or row["reference_match"]["matched"] or row["reference_match"]["family_matched"]
            or row["model_artifact_sha256"] != nam.replay.bundle()[1]["models"]["kidney"]["sha256"]):
        raise ValueError("Ineligible kidney control")
    base = row["score"]
    evidence = a.renal.evidence(s)
    panel = a.renal.score(s, "frozen", base, evidence)
    return dict(fold="frozen", baseline=int(base >= .5), baseline_score=base,
                inside=row["applicability"]["status"] == "inside", linked=evidence["linked"],
                review_score=panel["review_score"], graph_score=a.compare(s, "frozen")["graph_score"])


@lru_cache(maxsize=1)
def _external():
    # Check against all kidney partitions, including calibration, holdout and previous Shi comparisons.
    old = [x for x in nam.replay.records()["oof"] if x["organ"] == "kidney"] + a.renal.cases("external")
    keys = [set(col) for col in zip(*(nam.external.identity(x["smiles"]) for x in old), strict=True)]
    seen, rows = set(), []
    for r in audit():
        if r["status"] != "eligible":
            continue
        s = r["smiles"]
        ids = nam.external.identity(s)
        if (any(k in group for k, group in zip(ids, keys, strict=True)) or ids[1] in seen
                or ids[1:] != (r["family"], r["scaffold"]) or r["reference"] not in (0, 1)
                or r["other_organ_overlap"] != nam.external.overlap(ids)):
            raise ValueError("Overlapping or stale external control")
        seen.add(ids[1])
        rows.append(dict(r, **_score(s)))
    return rows


def rank_reviews(inputs, budget):
    """Use only held-out scores, structure and partition. Keep the same workload per fold."""
    if type(budget) is not int or budget not in BUDGETS:
        raise ValueError("Unknown review budget")
    groups = defaultdict(list)
    selected = {k: set() for k in RANK}
    for s, fold, base, panel, graph in inputs:
        if not all(type(v) in (float, int) and math.isfinite(v) and 0 <= v <= 1 for v in (base, panel, graph)):
            raise ValueError("Invalid comparison score")
        if base < .5:
            groups[fold].append((s, base, panel, (panel + graph)/2))
    for group in groups.values():
        count = len(group)*budget//100
        for index, arm in enumerate(RANK, 1):
            # SMILES is a deterministic tie breaker independent of source row and outcome.
            top = sorted(group, key=lambda row: (-row[index], row[0]))[:count]
            selected[arm].update(row[0] for row in top)
    return selected


def cases(mode="renal", budget=20):
    if mode not in MODES:
        raise ValueError("Unknown AKI cohort")
    if mode in ("oof", "frozen"):
        rows = [{k: r[k] for k in ("name", "source", "source_ids", "smiles", "scaffold", "reference",
                 "fold", "baseline", "inside", "linked", "baseline_score", "review_score", "graph_score")}
                for r in a.cases(mode)]
    else:
        rows = [dict(r) for r in _external() if mode == "renal" or not r["other_organ_overlap"]]
    if len({r["smiles"] for r in rows}) != len(rows):
        raise ValueError("Duplicate comparison structure")
    picks = rank_reviews([(r["smiles"], r["fold"], r["baseline_score"], r["review_score"], r["graph_score"])
                          for r in rows], budget)
    for r in rows:
        r.update(mode=mode, budget_percent=budget, blend_score=(r["review_score"]+r["graph_score"])/2)
        for arm in RANK:
            r[arm] = int(r["baseline"] or r["smiles"] in picks[arm])
    return rows


@lru_cache(maxsize=12)
def report(mode="renal", budget=20):
    rows = cases(mode, budget)
    metrics = nam.replay.summarize(rows, policies=ARMS, score_fields={k: k for k in ARMS})
    for arm in ARMS:
        m = metrics[arm]
        for key in ("auroc", "average_precision", "brier"):
            del m[key]
        m["recovered"] = metrics["baseline"]["fn"]-m["fn"]
        m["added_fp"] = m["fp"]-metrics["baseline"]["fp"]
    count = sum(r["blend"]-r["baseline"] for r in rows)
    return dict(PURPOSE, version=SHA, parents=release()["parents"], sources=SOURCES, sha256=release()["sha256"],
                mode=mode, budget_percent=budget, metrics=metrics, additional_reviews=count,
                unflagged=sum(not r["baseline"] for r in rows),
                audit=dict(Counter(r["status"] for r in audit())),
                other_organ_overlap=sum(bool(r.get("other_organ_overlap")) for r in rows) if mode in ("renal","strict") else None,
                endpoint="acute renal failure controls" if mode in ("renal","strict") else "DIRIL",
                rule="Keep baseline. Floor per fold among scores below 0.50. Blend is mean of panel and graph.",
                limited_positive_count=metrics["positive"] < 10, held=True)
