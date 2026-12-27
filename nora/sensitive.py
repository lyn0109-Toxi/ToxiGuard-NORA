"""Research-only screen. Keep the FDA replay and the patch-clamp target separate."""
from collections import Counter
import csv
from functools import lru_cache
from hashlib import sha256
import io

import numpy as np

from . import graph_nams as g, nam_fusion as nam

SHA = "9d3327657232f674e625036bec5bd0ddde069e53c6c3fd93283fef6353afb7f9"
PROTOCOL = "ntr-sensitive-1"
TARGETS = (90, 95, 98)
COST = 5
MODES = ("oof", "frozen", "patch", "bounded")
PAPER = "https://doi.org/10.1371/journal.pone.0118324"
SOURCES = {f"S{i}": PAPER+f".s00{i}" for i in (1, 2, 3)}
PATCH = nam.ROOT/"patch32.tsv"


def features(s, organ):
    vector = nam.descriptors(s)
    if organ == "herg":
        return vector
    panel = nam.release()[1].get(s, nam.measurement())
    r = g.release()[2].get(s, {})
    calls = [int(r[aid][0]) if r.get(aid) else np.nan for aid in g.AIDS[organ]]
    return np.r_[vector, nam.values(panel, organ), calls]


def transform(x, bits, model):
    z = nam.centered(x, model["mean"]) / model["scale"]
    return np.concatenate((z, bits[..., model["bits"]]), axis=-1)


def scores(x, bits, model):
    vector = transform(x, bits, model)
    result = {}
    for arm in ("equal", "weighted"):
        m = model[arm]
        val = float(vector @ m["beta"] + m["intercept"])
        if not np.isfinite(val):
            raise ValueError("Invalid logit")
        result[arm+"_score"] = nam.engine._sigmoid(val)
    return result


@lru_cache(maxsize=1)
def release():
    model = nam.replay._checked(nam.ROOT/"sensitive.json", SHA)
    raw = PATCH.read_bytes()
    if (model["protocol"] != PROTOCOL or model["cost"] != COST or tuple(model["targets"]) != TARGETS
            or model["parents"] != [g.SHA, nam.SHA, nam.replay.DIGEST]
            or model["rdkit"] != nam.engine.rdBase.rdkitVersion
            or model["table"] != sha256(raw).hexdigest()):
        raise ValueError("Incompatible study")
    rows = list(csv.DictReader(io.StringIO(raw.decode()), delimiter="\t"))
    known = {r["scaffold"] for r in g.release()[2].values()} | nam.external.known()[2]
    selected = [r for r in rows if r["status"] == "included"]
    if (len(rows) != 4000 or len({r["sid"] for r in rows}) != len(rows)
            or any(r["scaffold"] in known for r in selected)):
        raise ValueError("Unexpected overlap")
    return model["models"], selected, dict(Counter(r["status"] for r in rows)), model["supplements"]


def decide(base, value, cut, inside):
    original, flag = int(base >= .5), int(value >= cut)
    reasons = []
    if not inside:
        reasons.append("outside")
    if original != flag:
        reasons.append("disagreement")
    if abs(value-cut) <= .05:
        reasons.append("borderline")
    return dict(baseline=original, candidate=flag, retained=original | flag,
                deferred=bool(reasons), reasons="|".join(reasons), cutoff=cut)


@lru_cache(maxsize=2)
def _drug_predictions(mode):
    models = release()[0]
    rows = []
    for r in nam.replay.records()[mode]:
        organ, s = r["organ"], r["smiles"]
        x = features(s, organ)
        params = models[organ][str(r["fold"])]
        scores_ = scores(x, nam.engine.fingerprint_bits(s), params)
        row = {k:r[k] for k in ("name", "organ", "smiles", "scaffold", "reference", "fold", "inside",
                                 "nearest_similarity", "baseline_score", "source", "source_ids", "url")}
        rows.append(dict(row, **scores_, observed=int(np.isfinite(x[20:]).sum())))
    return rows


@lru_cache(maxsize=1)
def _patch_predictions():
    models, selected = release()[:2]
    model = models["herg"]["588834"]
    rows = []
    for i in range(0, len(selected), 256):
        batch = selected[i:i+256]
        predictions = g._predict([r["smiles"] for r in batch])[:, g.TASKS.index("cardiac"), :]
        for r, (fp, graph, ensemble) in zip(batch, predictions):
            s = r["smiles"]
            inhibition = -float(r["raw_10um"])
            if not np.isfinite(inhibition) or inhibition == 50:
                raise ValueError("Unresolved response")
            scores_ = scores(features(s, "herg"), nam.engine.fingerprint_bits(s), model)
            rows.append(dict(organ="herg", fold="588834", smiles=s, scaffold=r["scaffold"],
                             sid=r["sid"], cid=r["cid"], raw_1um=float(r["raw_1um"]), raw_10um=float(r["raw_10um"]),
                             inhibition_10um=inhibition, reference=int(inhibition > 50), url=SOURCES["S2"],
                             baseline_score=float(fp), graph_score=float(graph), ensemble_score=float(ensemble),
                             graph=int(graph >= .5), ensemble=int(ensemble >= .5), **scores_))
    return rows


def assessed(mode="oof", target=95):
    if mode not in MODES or target not in TARGETS:
        raise ValueError("Unknown comparison")
    patch = mode in ("patch", "bounded")
    source = _patch_predictions() if patch else _drug_predictions(mode)
    result = []
    for r in source:
        if mode == "bounded" and not 0 <= r["inhibition_10um"] <= 100:
            continue
        model = release()[0][r["organ"]][str(r["fold"])]
        cut = model["calibration"][str(target)]["cutoff"]
        floor = model["specificity"]["cutoff"]
        decision = decide(r["baseline_score"], r["weighted_score"], cut, r.get("inside", False))
        if patch:
            for key in ("retained", "deferred", "reasons"):
                decision.pop(key)
        result.append(dict(mode=mode, target=target, **r, **decision, restricted_cut=floor,
                           restricted=int(r["weighted_score"] >= floor),
                           equal=int(r["equal_score"] >= .5), weighted=int(r["weighted_score"] >= .5)))
    return result


def summarize(rows, patch):
    fields = {a:a+"_score" for a in ("baseline","equal","weighted")}
    if patch:
        fields.update(graph="graph_score", ensemble="ensemble_score")
    fields["candidate"] = "weighted_score"
    fields["restricted"] = "weighted_score"
    if not patch:
        fields["retained"] = "baseline_score"
    m = nam.replay.summarize([dict(r, inside=False) for r in rows] if patch else rows,
                             policies=fields, score_fields=fields)
    if patch:
        m.pop("inside")
    else:
        m.update(deferred=sum(r["deferred"] for r in rows), measured=sum(r["observed"] > 0 for r in rows),
                 review=sum(bool(r["deferred"] or r["retained"]) for r in rows),
                 unreviewed_misses=sum(r["reference"] and not (r["retained"] or r["deferred"]) for r in rows))
    for arm in fields:
        a, b = m["baseline"], m[arm]
        if arm == "retained":  # Union of alerts has no continuous score.
            for key in ("brier", "auroc", "average_precision"):
                b.pop(key)
        ci = b["balanced_accuracy_delta_ci"]
        b.update(recovered=sum(r["reference"] and not r["baseline"] and r[arm] for r in rows),
                 new_misses=sum(r["reference"] and r["baseline"] and not r[arm] for r in rows),
                 cost=COST*b["fn"] + b["fp"],
                 precision=b["tp"]/(b["tp"]+b["fp"]) if b["tp"]+b["fp"] else None,
                 improved=bool(b["fp"] < a["fp"] and b["fn"] < a["fn"] and ci and ci[0] > 0))
    return m


@lru_cache(maxsize=12)
def report(mode="oof", target=95):
    rows = assessed(mode, target)
    patch = mode in ("patch", "bounded")
    models, _, flow, checks = release()
    metrics, settings = {}, {}
    for k in ("herg",) if patch else nam.ORGANS:
        subset = [r for r in rows if r["organ"] == k]
        metrics[k] = summarize(subset, patch)
        settings[k] = {}
        for fold in sorted({str(r["fold"]) for r in subset}):
            p = models[k][fold]
            settings[k][fold] = dict(train=p["train"], specificity_exploratory=p["specificity"],
                                     **p["calibration"][str(target)])
    return dict(mode=mode, version=SHA, target=target, miss_cost=COST, n=len(rows),
                structures=len({r["smiles"] for r in rows}), automatic_decision=False, clinical_validation=False,
                metrics=metrics, calibration=settings, table_sha256=sha256(PATCH.read_bytes()).hexdigest() if patch else None,
                flow=flow if patch else None, checksums=checks if patch else None,
                sources=dict(SOURCES, training=g.URLS["588834"]) if patch else
                {**dict(nam.replay.SOURCES.values()), **g.URLS, "Tox21":nam.TOX_URL})


# No project-level decisions. This order is a review aid, not a risk ranking.
PRIORITY = ("discordant", "active", "conflict", "signal", "gap", "limited", "review")


def _clinical(s, row, saved):
    organ = row["key"]
    if organ not in nam.ORGANS:
        return None
    artifact = nam.replay.bundle()[1]["models"][organ]["sha256"]
    if any(r.get("status") != "predicted" or r.get("model_artifact_sha256") != artifact
           for r in (row,saved)):
        return dict(deferred=True, reasons="unavailable")
    match = row["reference_match"]
    if match["matched"]:
        prior = next(r for r in nam.replay.records()["oof"] if r["organ"] == organ and r["smiles"] == s)
        base, inside, fold = prior["baseline_score"], prior["inside"], prior["fold"]
    elif match["family_matched"]:
        return dict(deferred=True, reasons="related")
    else:
        base, inside, fold = row["score"], row["applicability"]["status"] == "inside", "frozen"
    if not inside:
        return dict(deferred=True, reasons="outside", fold=fold)
    model = release()[0][organ][str(fold)]
    x = features(s, organ)
    value = scores(x, nam.engine.fingerprint_bits(s), model)["weighted_score"]
    return dict(fold=fold, weighted_score=value, baseline_score=base, observed=int(np.isfinite(x[20:]).sum()),
                **decide(base, value, model["calibration"]["95"]["cutoff"], inside))


def screen(run):
    from . import organ_review as review, organ_ensemble as ensemble
    # g.screen checks the saved run, single parent, structure hash and inference release.
    graph = g.screen(run)
    release()
    s = run["structure"]["canonical_smiles"]
    panel = nam.release()[1].get(s, nam.measurement())
    data = review.oc.release()[1].get(s, {})
    fresh = nam.engine.predict_structure(nam.engine.parse_structure(smiles=s))
    if fresh["canonical_smiles"] != s:
        raise ValueError("Changed parent")
    stored = {r["key"]:r for r in run["report"]["endpoints"]}
    drug = {r["key"]:_clinical(s,r,stored[r["key"]]) for r in fresh["endpoints"] if r["key"] in nam.ORGANS}
    plan = []
    for r in graph["results"]:
        k = r["organ"]
        tests = [r["primary"], r["alternate"]]
        calls = [x["call"] for x in tests]
        clinical = drug.get(k)
        if k in ("liver","kidney"):
            actions = ensemble.next_tests(k, panel, data, review.for_structure(s) is not None)
        elif k == "cardiac":
            actions = ["patch_review" if any(c is not None for c in calls) else "patch"]
        else:
            actions = ["ache_review" if any(c is not None for c in calls) else "ache"]
        # Do not prioritize from the highly non-specific experimental cut alone.
        if r["discordant"]:
            reason = "discordant"
        elif 1 in calls:
            reason = "active"
        elif r["prediction_conflict"]:
            reason = "conflict"
        elif clinical and clinical.get("baseline"):
            reason = "signal"
        elif None in calls:
            reason = "gap"
        elif r["deferred"] or (clinical and clinical["deferred"]):
            reason = "limited"
        else:
            reason = "review"
        plan.append(dict(organ=k, reason=reason, assays=tests, actions=actions, clinical=clinical,
                         graph_deferred=r["deferred"], graph_conflict=r["prediction_conflict"],
                         graph_similarity=r["nearest"], training_scaffold=graph["training_scaffold"]))
    plan.sort(key=lambda item: PRIORITY.index(item["reason"]))
    return dict(run_id=graph["run_id"], structure_sha256=graph["structure_sha256"], version=SHA,
                graph=g.SHA, assay_version=review.oc.SHA, tubule_version=review.SHA,
                automatic_decision=False, clinical_validation=False, target=95, plan=plan)
