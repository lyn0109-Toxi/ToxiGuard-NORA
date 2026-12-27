"""Retrospective renal read-across checks. No writes to assessments or alert thresholds."""
from functools import lru_cache
from rdkit import DataStructs

from . import graph_network as net, renal
from . import nam_fusion as nam

SHA = "f89c82f1d43f0744ca4455a68ac8466e9138545008a5ecbdacf5dc75841bba35"
PARENTS = [nam.replay.DIGEST, renal.SHA]
ARMS = ("baseline", "graph", "review", "combined")
THRESHOLD = 0.25
K = 3
SCOPES = ("all", "inside", "outside", "supported")
POLICY = dict(radius=2, bits=2048, chirality=True, distinct_scaffolds=K, min_tanimoto=THRESHOLD,
              graph_cut=0.5, min_positive=2, preserve_baseline=True, research_only=True,
              automatic_decision=False, clinical_validation=False)


@lru_cache(maxsize=1)
def release():
    data = nam.replay._checked(nam.ROOT/"renal_graph.json", SHA)
    if (data["parent"] != nam.replay.DIGEST or data["organ"] != "kidney"
            or data["rdkit"] != nam.engine.rdBase.rdkitVersion
            or set(data["weights"]) != {"1", "2", "3", "4", "5", "frozen"}):
        raise ValueError("Incompatible kidney graph")
    return data["weights"]


@lru_cache(maxsize=6)
def library(fold):
    records = [r for r in nam.replay.records()["oof"] if r["organ"] == "kidney"]
    indices = [i for i, r in enumerate(records) if nam.training(r, fold)]
    if indices != release()[str(fold)]["train"]:
        raise ValueError("Kidney reference order or partition changed")
    refs = [records[i] for i in indices]
    keys = tuple({r[k] for r in refs} for k in ("smiles", "family", "scaffold"))
    return refs, [nam.fingerprint(r["smiles"]) for r in refs], keys


def compare(s, fold):
    """No candidate names, assay results or target labels enter this calculation."""
    refs, fps, keys = library(fold)
    if any(key in group for key, group in zip(nam.external.identity(s), keys, strict=True)):
        raise ValueError("Training structure, family or scaffold")
    sims = DataStructs.BulkTanimotoSimilarity(nam.fingerprint(s), fps)
    nearest, seen = [], set()
    for i in sorted(range(len(refs)), key=lambda i: (-sims[i], refs[i]["smiles"])):
        row = refs[i]
        if row["scaffold"] in seen:
            continue
        seen.add(row["scaffold"])
        nearest.append(dict(name=row["name"], source_ids=row["source_ids"], category=row["category"],
                            reference=row["reference"], similarity=sims[i], smiles=row["smiles"]))
        if len(nearest) == K:
            break
    if len(nearest) != K:
        raise ValueError("Incomplete analogue library")
    score = float(net.predict(net.graphs([s]), release()[str(fold)]["params"])[0, 0])
    supported = nearest[-1]["similarity"] >= THRESHOLD
    votes = sum(r["reference"] for r in nearest) if supported else None
    return dict(neighbors=nearest, supported=supported, votes=votes, graph_score=score,
                graph=int(score >= POLICY["graph_cut"]))


@lru_cache(maxsize=3)
def _cases(mode):
    rows = []
    for record in renal.cases(mode):
        row = {k: record[k] for k in ("name", "source", "source_ids", "url", "smiles", "scaffold",
               "fold", "reference", "inside", "baseline", "baseline_score", "review", "review_score", "linked")}
        row.update(compare(row["smiles"], row["fold"]))
        add = row["supported"] and row["votes"] >= POLICY["min_positive"] and row["graph"] == 1
        row.update(mode=mode, combined=int(row["baseline"] or add),
                   additional=bool(add and not row["baseline"]))
        rows.append(row)
    return rows


def cases(mode="oof", scope="all"):
    if scope not in SCOPES:
        raise ValueError("Invalid analogue scope")
    return [dict(row, neighbors=[dict(n) for n in row["neighbors"]]) for row in _cases(mode)
            if scope == "all" or (not row["inside"] if scope == "outside" else row[scope])]


def export(rows):
    flat = []
    for r in rows:
        row = {k: v for k, v in r.items() if k != "neighbors"}
        for rank, ref in enumerate(r["neighbors"], 1):
            row.update({f"analogue_{rank}_{k}": v for k, v in ref.items()})
        flat.append(row)
    return nam.export(flat)


@lru_cache(maxsize=12)
def report(mode="oof", scope="all"):
    rows = cases(mode, scope)
    metrics = nam.replay.summarize(rows, policies=ARMS, score_fields={
        "baseline": "baseline_score", "graph": "graph_score", "review": "review_score", "combined": "combined"})
    for arm in ARMS if rows else ():
        m = metrics[arm]
        if arm in ("combined", "review"):
            for key in ("auroc", "average_precision", "brier"):
                del m[key]
        m.update(recovered=sum(r["reference"] and not r["baseline"] and r[arm] for r in rows),
                 added_fp=sum(not r["reference"] and not r["baseline"] and r[arm] for r in rows),
                 new_misses=sum(r["reference"] and r["baseline"] and not r[arm] for r in rows))
    counts = {key: sum(r[key] for r in rows) for key in ("supported", "additional", "linked")}
    counts["outside_supported"] = sum(r["supported"] and not r["inside"] for r in rows)
    return dict(mode=mode, scope=scope, metrics=metrics, counts=counts, policy=POLICY, model=SHA,
                parents=PARENTS, sources=renal.SOURCES, supported_is_validated_domain=False,
                fixed_is_subset=True, shi_has_different_labels=True)


def screen(run):
    """Retain only public neighbours and the candidate digest in the export."""
    check = renal.screen(run)
    data = dict(structure_sha256=check["structure_sha256"], model=SHA, policy=POLICY,
                source=renal.SOURCES["DIRIL"], held=True, neighbors=[], fold=check.get("fold"))
    if not data["fold"]:
        return dict(data, reason=check["reason"])
    s = run["structure"]["canonical_smiles"]
    _, _, groups = library(data["fold"])
    if any(k in group for k, group in zip(nam.external.identity(s), groups, strict=True)):
        return dict(data, reason="related")
    result = compare(s, data["fold"])
    data.update(neighbors=result["neighbors"], supported=result["supported"])
    if check["reason"] == "outside":
        return dict(data, reason="outside")
    if not result["supported"]:
        return dict(data, reason="weak")
    return dict(data, reason="research", graph_score=result["graph_score"], votes=result["votes"])
