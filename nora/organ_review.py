"""Research-only comparison of review flags. Does not modify model scores or R0–R5."""
from __future__ import annotations

from collections import Counter
from functools import lru_cache
import math
from scipy.stats import binomtest

from . import organ_calibration as oc, organ_nams as organ

SHA = "438e798b2a9237a5c4c78373b983eba67ef422174e8c772608836c11451d768d"
SHI = "https://doi.org/10.3389/fphar.2021.793332"
SU = organ.SOURCES["kidney"]
MODES = ("oof","frozen","external")
ARMS = {"baseline":"baseline_score","calibrated":"calibrated_score","flag":"flag"}
PANELS = {k:k+"_score" for k in ("baseline","a","ab","abh")}
SHEETS = ("HPTC-B","HK-2")


def policy(row):
    """Use scores and applicability only. Independent of name, organ and reference label."""
    a,b = row["baseline_score"],row["calibrated_score"]
    if any(type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=1 for v in (a,b)):
        raise ValueError("Invalid review score")
    if type(row["inside"]) is not bool:
        raise ValueError("Unknown applicability")
    if any(type(row[k]) is not bool for k in ("free_extrapolation","bsep_extrapolation")):
        raise ValueError("Unknown measurement range")
    reasons = []
    if not row["inside"]:
        reasons.append("outside")
    if row["free_extrapolation"] or row["bsep_extrapolation"]:
        reasons.append("extrapolation")
    if (a>=.5)!=(b>=.5):
        reasons.append("disagree")
    if any(.45<=v<=.55 for v in (a,b)):
        reasons.append("border")
    flag = int(max(a,b)>=.5)
    return dict(flag=flag,hold=bool(reasons),reasons="|".join(reasons),
                state="hold" if reasons else ("positive" if flag else "negative"),
                review_needed=bool(flag or reasons))


@lru_cache(maxsize=1)
def release():
    meta = oc.nam.replay._checked(oc.nam.ROOT/"organ_review.json",SHA)
    if meta["organ_sha"]!=organ.SHA or meta["calibration_sha"]!=oc.SHA:
        raise ValueError("Incompatible review version")
    oc.release()
    organ.release()
    rc = meta["renal"]
    seen = {int(k) for k in rc["excluded"]}
    families = set()
    for idx,_,_,s,score,inside,ref,cid in rc["valid"]:
        ids = oc.nam.external.identity(s)
        if (idx in seen or oc.nam.external.overlap(ids) or ids[1] in families or not cid
                or ref not in (0,1) or not 0<=score<=1 or type(inside) is not bool):
            raise ValueError("Overlapping or invalid renal challenge")
        families.add(ids[1])
        seen.add(idx)
    if seen!=set(range(2,567)):
        raise ValueError("Incomplete source audit")
    return meta


@lru_cache(maxsize=1)
def challenge():
    profiles = oc.release()[1]
    panels = oc.nam.release()[1]
    rows = []
    for idx,name,partition,s,base,inside,ref,cid in release()["renal"]["valid"]:
        data = profiles.get(s,{})
        panel = panels.get(s,oc.nam.measurement())
        pred = oc.predict("kidney",base,"frozen",panel,data)
        rows.append(dict(name=name,smiles=s,organ="kidney",analysis="external",fold="frozen",
                         reference=ref,source="Shi S1",source_ids=idx,source_partition=partition,
                         url=SHI,cid=cid,scaffold=oc.nam.external.identity(s)[2],
                         baseline_score=base,baseline=int(base>=.5),inside=inside,
                         matched=pred is not None,panel=panel["panel"],tox21_ids=panel["tox21_ids"],
                         hek293=data.get("hek293"),hek293_sid=data.get("hek293_sid"),
                         free=data.get("free"),free_row=data.get("free_row")) | (pred or {}))
    return rows


def renal_audit():
    by_id = {r["source_ids"]:r for r in challenge()}
    excluded = release()["renal"]["excluded"]
    out = []
    for pos in range(2,567):
        if pos in by_id:
            r = by_id[pos]
            out.append(dict(row=pos,status="matched" if r["matched"] else "no_assay",**r))
        else:
            out.append(dict(row=pos,status=excluded[str(pos)]))
    return oc.nam.export(out)


@lru_cache(maxsize=3)
def cases(mode="oof"):
    if mode not in MODES:
        raise ValueError("Unknown cohort")
    release()
    rows = oc.cases(mode)
    if mode=="external":
        rows = rows+challenge()
    return [dict(r,**policy(r)) if r["matched"] else
            dict(r,state="unavailable",hold=True,reasons="insufficient",flag=None) for r in rows]


def selected(mode,inside_only=False):
    return [r for r in cases(mode) if r["matched"] and (r["inside"] or not inside_only)]


def measurements():
    return release()["tubule"]["measurements"]


@lru_cache(maxsize=1)
def tubule():
    """Same held-out compounds in each arm, using the source PTC labels only."""
    data = release()["tubule"]
    models = data["models"]
    out = []
    for r in organ.study("kidney")["rows"]:
        cas = r["query"]
        if r["excluded"] or cas not in measurements():
            continue
        m = measurements()[cas]
        row = dict(name=r["name"],cas=cas,smiles=r["smiles"],scaffold=r["scaffold"],
                   reference=r["reference"],cid=r["cid"],source=SU,column_a=r["position"])
        for key,v in zip(("cell_area","nuclear_area","count"),r["assay"]):
            row["a_"+key] = v
        for code,sheet in zip(("b","hk"),SHEETS):
            row["column_"+code] = m[sheet][0]
            for key,v in zip(("count","dna_cv","gamma_h2ax"),m[sheet][1:]):
                row[code+"_"+key] = v
        for stage in ("a","ab","abh"):
            base,score,in_range,n = models[stage][cas]
            if base!=row.get("baseline_score",base) or not (0<=score<=1 and 0<=base<=1):
                raise ValueError("Tubule replay mismatch")
            row.update(baseline_score=base,baseline=int(base>=.5),inside=in_range,train_n=n)
            row[stage+"_score"],row[stage] = score,int(score>=.5)
        out.append(row)
    if any(r["train_n"]!=sum(s["scaffold"]!=r["scaffold"] for s in out) for r in out):
        raise ValueError("Incorrect scaffold holdout")
    return out


def stats(rows):
    m = oc.nam.replay.summarize(rows,policies=ARMS,score_fields=ARMS)
    if not rows:
        return m
    for field in ("auroc","average_precision","brier"):
        del m["flag"][field]
    m.update(held=sum(r["hold"] for r in rows),workload=sum(r["review_needed"] for r in rows),
             held_flagged=sum(r["hold"] and r["flag"] for r in rows),
             held_misses=sum(r["hold"] and not r["flag"] and r["reference"] for r in rows),
             unflagged_misses=sum(r["state"]=="negative" and r["reference"] for r in rows),
             reasons=dict(Counter(k for r in rows for k in r["reasons"].split("|") if k)))
    for arm in ARMS:
        a = m[arm]
        for field,x,y in (("sensitivity",a["tp"],a["fn"]),("specificity",a["tn"],a["fp"])):
            a[field+"_exact_ci"] = (list(binomtest(x,x+y).proportion_ci(method="exact"))
                                   if x+y else None)
    for arm in ("baseline","calibrated"):
        m[arm]["recovered"] = m[arm]["fn"]-m["flag"]["fn"]
        m[arm]["added_fp"] = m["flag"]["fp"]-m[arm]["fp"]
    return m


@lru_cache(maxsize=6)
def report(mode="oof",inside_only=False):
    subset = selected(mode,inside_only)
    meta = release()
    metrics = {}
    for k in oc.ORGANS:
        valid = [r for r in cases(mode) if r["organ"]==k]
        m = stats([r for r in subset if r["organ"]==k])
        m.update(total=len(valid),matched=sum(r["matched"] for r in valid),
                 structure_all=oc.nam.replay.summarize(valid,policies=("baseline",)))
        metrics[k] = m
    return dict(mode=mode,inside_only=inside_only,version=SHA,calibration_sha=oc.SHA,
                organ_sha=organ.SHA,source_sha=meta["shi_sha"],metrics=metrics,
                pubchem_sha=meta["renal"]["pubchem_digest"],
                renal_screening=dict(Counter(meta["renal"]["excluded"].values())) if mode=="external" else None,
                threshold=.5,review_band=[.45,.55],automatic_decision=False,
                rule="baseline >= 0.5 OR calibrated >= 0.5",units="uM",
                sources=dict(oc.LINKS,Shi=SHI,Su=SU,LiverTox=oc.nam.external.BOOK))


@lru_cache(maxsize=1)
def panel_report():
    rows = tubule()
    return dict(version=SHA,source=SU,source_sha=release()["panel_sha"],fields=release()["tubule"]["fields"],
                assay_pairs=len(measurements()),endpoint="PTC injury",independent_validation=False,
                metrics=oc.nam.replay.summarize(rows,policies=PANELS,score_fields=PANELS))


def for_structure(smiles):
    return next((r for r in tubule() if r["smiles"]==smiles),None)


def screen(run,manual=None):
    result = oc.screen(run,manual)
    release()
    result["review_version"] = SHA
    result["results"] = [dict(r,**policy(r)) for r in result["results"]]
    return result
