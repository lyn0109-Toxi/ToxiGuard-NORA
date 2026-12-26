"""Read-only liver and renal replay. The clinical outcome labels are evaluation targets only."""
from __future__ import annotations

import csv
from functools import lru_cache
from hashlib import sha256
import io
import math

import numpy as np

from . import nam_fusion as nam

SHA = "ebf4c33f7424b629b7f7024f4c904c5f08207b14d92070ab7c8911bcf8caaad8"
ORGANS = ("liver", "kidney")
MODES = ("oof","frozen")
SCOPES = ("matched","common","exposure","inside")
ARMS = {k:k+"_score" for k in ("baseline","previous","assay","raw","calibrated")}
LINKS = {
    "HepG2": "https://pubchem.ncbi.nlm.nih.gov/bioassay/1224870",
    "HEK293": "https://pubchem.ncbi.nlm.nih.gov/bioassay/1224874",
    "SPD": "https://doi.org/10.1038/s41467-023-40064-9",
    **dict(nam.replay.SOURCES[k] for k in ORGANS),
}


def features(organ, panel, data):
    if organ not in ORGANS:
        raise ValueError("Unsupported organ")
    extra = [data.get("hepg2" if organ=="liver" else "hek293", np.nan)]
    if organ=="liver":
        # A right-censored value can only be used when the whole interval maps to zero.
        value = data.get("bsep")
        extra.append(max(0.,2-math.log10(value)) if value is not None and (
            data["qualifier"]=="=" or (data["qualifier"]==">" and value>=100)) else np.nan)
    if not nam.eligible(panel,organ) and not np.isfinite(extra).any():
        return None
    free = data.get("free")
    return np.r_[nam.values(panel,organ),extra,math.log10(free) if free is not None else np.nan]


def logits(base, x, params):
    delta = nam.centered(x,params["mean"]) * params["beta"]
    assay = nam.engine.calibration_logit(base) + float(delta[:-1].sum())
    return assay, assay + float(delta[-1])


def scores(base, x, params):
    assay, raw = logits(base,x,params)
    calibrated = params["slope"]*raw + params["intercept"]
    return {arm:nam.engine._sigmoid(v) for arm,v in
            (("assay",assay),("raw",raw),("calibrated",calibrated))}


@lru_cache(maxsize=1)
def release():
    meta = nam.replay._checked(nam.ROOT/"organ_calibration.json",SHA)
    raw = (nam.ROOT/"organ_assays.tsv").read_bytes()
    if (meta["parent"]!=nam.SHA or meta["rdkit"]!=nam.engine.rdBase.rdkitVersion
            or meta["profiles_sha256"]!=sha256(raw).hexdigest()):
        raise ValueError("Incompatible assay release")
    profiles = {}
    for row in csv.DictReader(io.StringIO(raw.decode()),delimiter="\t"):
        s = row.pop("smiles")
        profiles[s] = {k:float(v) if k in ("bsep","free") else int(v) if k in (
            "hepg2","hek293","free_row","bsep_row") else v for k,v in row.items() if v}
    if len(profiles)!=meta["audit"]["profiles"]:
        raise ValueError("Incomplete profiles")
    return meta, profiles


def predict(organ, base, fold, panel, data):
    x = features(organ,panel,data)
    if x is None:
        return None
    params = release()[0]["models"][organ][str(fold)]
    old = nam.score(base,panel,organ,nam.release()[0]["models"][organ][str(fold)])
    estimates = scores(base,x,params)
    outside_bsep = bool(organ=="liver" and "bsep" in data and x[-2]>params["bsep_max_feature"])
    estimates.update(baseline=base, previous=base if old is None else old)
    return dict({ARMS[k]:estimates[k] for k in ARMS},
                **{k:int(estimates[k]>=.5) for k in ARMS}, common=old is not None,
                exposure="free" in data, bsep_extrapolation=outside_bsep,
                free_extrapolation=bool("free" in data and
                not params["free_log_range"][0]<=x[-1]<=params["free_log_range"][1]))


@lru_cache(maxsize=3)
def cases(mode="oof"):
    if mode not in (*MODES,"external"):
        raise ValueError("Unknown analysis")
    profiles, panels = release()[1], nam.release()[1]
    rows = nam.external.release()[1] if mode=="external" else nam.replay.records()[mode]
    out = []
    for r in rows:
        organ,fold,s = r.get("organ","liver"),r.get("fold","frozen"),r["smiles"]
        if organ not in ORGANS:
            continue
        data = profiles.get(s,{})
        panel = panels.get(s,nam.measurement())
        pred = predict(organ,r["baseline_score"],fold,panel,data)
        row = {k:r[k] for k in ("name","smiles","scaffold","reference","inside","baseline_score","baseline")}
        row.update(analysis=mode,organ=organ,fold=fold,matched=pred is not None,
                   source=r.get("source","LiverTox"),url=r.get("url",r.get("source_url")),
                   source_ids=r.get("source_ids",r.get("cid")), panel=panel["panel"],tox21_ids=panel["tox21_ids"],
                   ic10=panel["ic10"] if organ=="liver" else None,
                   ic10_rows=panel["ic10_rows"] if organ=="liver" else None)
        fields = (("hepg2","hepg2_sid","bsep","qualifier","bsep_row") if organ=="liver"
                  else ("hek293","hek293_sid"))
        row.update({k:data.get(k) for k in (*fields,"free","free_row")})
        row.update(pred or {})
        out.append(row)
    return out


def selected(mode,scope):
    if scope not in SCOPES:
        raise ValueError("Unknown population")
    return [r for r in cases(mode) if r["matched"] and r[scope]]


def reliability(y,score):
    if not len(y) or len(y)!=len(score) or not np.all((score>=0)&(score<=1)):
        raise ValueError("Invalid calibration sample")
    bins = []
    codes = np.minimum(4,(score*5).astype(int))
    for i in range(5):
        take = codes==i
        n = int(take.sum())
        bins.append(dict(low=i/5,high=(i+1)/5,n=n,positives=int(y[take].sum()),
                         predicted=float(score[take].mean()) if n else None,
                         observed=float(y[take].mean()) if n else None))
    ece = sum(b["n"]*abs(b["predicted"]-b["observed"]) for b in bins if b["n"])/len(y)
    return dict(bins=bins,ece=ece)


def summary(rows):
    stats = nam.replay.summarize(rows,policies=ARMS,score_fields=ARMS)
    if not rows:
        return stats
    y = np.array([r["reference"] for r in rows])
    groups,codes = np.unique([r["scaffold"] for r in rows],return_inverse=True)
    n = len(groups)
    draws = np.random.default_rng(20261221).multinomial(n,np.full(n,1/n),size=1000)
    totals = draws @ np.bincount(codes)
    for arm,field in ARMS.items():
        score = np.array([r[field] for r in rows])
        stats[arm].update(reliability(y,score))
        loss = draws @ np.bincount(codes,weights=(score-y)**2)/totals
        if arm=="baseline":
            control = loss
        if arm=="raw":
            raw = loss
        stats[arm]["brier_delta_ci"] = np.quantile(loss-control,[.025,.975]).tolist() if n>1 else None
    stats["calibration_brier_delta_ci"] = np.quantile(loss-raw,[.025,.975]).tolist() if n>1 else None
    stats["measurements"] = {k:sum(r.get(k) is not None for r in rows) for k in
                             ("free","ic10","bsep","hepg2","hek293")}
    stats["free_extrapolation"] = sum(bool(r["free_extrapolation"]) for r in rows)
    stats["bsep_extrapolation"] = sum(r["bsep_extrapolation"] for r in rows)
    stats["transitions"] = {k:sum(r["reference"]==ref and r["baseline"]==before and
                             r["calibrated"]!=before for r in rows)
                            for k,ref,before in (("added_fp",0,0),("added_fn",1,1),
                                                ("resolved_fp",0,1),("resolved_fn",1,0))}
    return stats


@lru_cache(maxsize=12)
def report(mode="oof", scope="matched"):
    meta = release()[0]
    subset = selected(mode,scope)
    metrics = {}
    for k in (("liver",) if mode=="external" else ORGANS):
        population = [r for r in cases(mode) if r["organ"]==k]
        m = summary([r for r in subset if r["organ"]==k])
        m.update(total=len(population),previous_n=sum(bool(r.get("common")) for r in population),
                 matched=sum(r["matched"] for r in population))
        metrics[k] = m
    return dict(mode=mode,scope=scope,model_sha256=SHA,metrics=metrics,automatic_decision=False,
                sources=dict(LINKS,LiverTox=nam.external.MIRROR),threshold=.5,previous_fallback="baseline",
                units="uM",hek293="general viability only",parent_inputs=nam.release()[0]["sources"],
                **{k:meta[k] for k in ("inputs","parent","profiles_sha256","audit","rdkit","sklearn")})


def _manual(run, record):
    if (record.get("structure_sha256")!=run["structure_sha256"] or record.get("confirmed") is not True
            or record.get("unit")!="uM" or record.get("protocol")!="AID1224870/1224874-SPD31149"
            or not isinstance(record.get("source"),str) or not 1<=len(record["source"].strip())<=300):
        raise ValueError("Unconfirmed measurements")
    data = {}
    for k in ("hepg2","hek293"):
        if record.get(k) is not None:
            if type(record[k]) is not int or record[k] not in (0,1):
                raise ValueError("Invalid viability result")
            data[k] = record[k]
    for k in ("bsep","free"):
        v = record.get(k)
        if v is not None:
            if type(v) not in (int,float) or not math.isfinite(v) or v<=0:
                raise ValueError("Invalid concentration")
            data[k] = v
    if "bsep" in data:
        if record.get("qualifier") not in ("=",">") or (record["qualifier"]==">" and data["bsep"]<100):
            raise ValueError("Indeterminate IC50 summary")
        data["qualifier"] = record["qualifier"]
    if not data.keys()-{"free"}:
        raise ValueError("Missing measured assay")
    if "free" in data and (record.get("exposure")!="human_free_cmax" or
            not isinstance(record.get("exposure_source"),str) or
            not 1<=len(record["exposure_source"].strip())<=300):
        raise ValueError("Missing exposure provenance")
    return data


def screen(run,manual=None):
    # Verify the saved run and assay releases, then use fresh scores, never stored scores.
    checked = nam.screen(run)
    s = checked["smiles"]
    meta,profiles = release()
    if manual is None:
        data,panel = profiles.get(s,{}),checked["measurement"]
    else:
        data,panel = _manual(run,manual),nam.measurement()
    out = dict(model_sha256=SHA,run_id=run["run_id"],structure_sha256=run["structure_sha256"],
               public=manual is None,assays=data,panel=panel,results=[],held={},units="uM",
               source="public" if manual is None else manual["source"],
               exposure_source=manual.get("exposure_source") if manual and "free" in data else None,
               inputs=meta["inputs"] if manual is None else {},automatic_decision=False,threshold=.5)
    fresh = nam.engine.predict_structure(nam.engine.parse_structure(smiles=s))
    for row in fresh["endpoints"]:
        k = row["key"]
        if k not in ORGANS:
            continue
        reason = checked["held"].get(k)
        if reason=="unavailable" or row["status"]!="predicted":
            out["held"][k]="unavailable"
            continue
        match = row["reference_match"]
        if match["matched"]:
            ref = next(r for r in nam.replay.records()["oof"] if r["smiles"]==s and r["organ"]==k)
            fold,inside,base = ref["fold"],ref["inside"],ref["baseline_score"]
        elif match["family_matched"] or row["applicability"]["status"]!="inside":
            out["held"][k]="related_or_outside"
            continue
        else:
            fold,inside,base = "frozen",True,row["score"]
        result = predict(k,base,fold,panel,data)
        if not result:
            out["held"][k]="insufficient"
        elif manual and result["free_extrapolation"]:
            out["held"][k]="exposure_outside_training"
        elif manual and result["bsep_extrapolation"]:
            out["held"][k]="bsep_outside_training"
        else:
            out["results"].append(dict(organ=k,inside=inside,fold=fold,**result))
    return out
