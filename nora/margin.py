"""Exposure-aware, paired error review. Keeps development, study and live inputs separate."""
from functools import lru_cache
import math
import numpy as np

from . import exposure_validation as ev, organ_calibration as oc, nam_fusion as nam

ASSAY_SHA = "7c6bcfb7a77fcde43cf4c8cbc9fce80090fc87a585ddd773a55baab6af12aa10"
SHA = "913516d6abc6100e2d1818efc2c982866c31e99917924aec7658b781a42a6b28"
PARENTS = [ASSAY_SHA, ev.SHA, oc.SHA, nam.replay.DIGEST]
CANDIDATES = ("structure","assay","exposure")
ARMS = ("baseline","adjusted",*CANDIDATES,"fixed")
SCOPES = ("all","paired","inside")
CUTS = (10,25,50,100)
SOURCES = {**oc.LINKS,**dict(nam.replay.SOURCES.values()),
           "HepG2 24h":"https://pubchem.ncbi.nlm.nih.gov/bioassay/1224867",
           "HEK293 24h":"https://pubchem.ncbi.nlm.nih.gov/bioassay/1224886",
           "DILImap":ev.SOURCES["liver"],"Proctor":"https://doi.org/10.1007/s00204-017-2002-1"}


@lru_cache(maxsize=1)
def panels():
    a = nam.replay._checked(nam.ROOT/"margin_assays.json",ASSAY_SHA)
    if (a["rdkit"] != nam.engine.rdBase.rdkitVersion or a["replay"] != nam.replay.DIGEST
            or len(a["study"])!=110 or len(a["profiles"])!=a["audit"]["structures"]):
        raise ValueError("Changed assay panel")
    return a


@lru_cache(maxsize=1)
def release():
    data = nam.replay._checked(nam.ROOT/"margin.json",SHA)
    if data["parents"]!=PARENTS or data["rdkit"]!=nam.engine.rdBase.rdkitVersion:
        raise ValueError("Incompatible study")
    panels()
    return data["models"]


def measurements(s, organ):
    """The independent microtissue panel and its DILI labels never enter this function."""
    raw = panels()["profiles"].get(s,{})
    prior = oc.release()[1].get(s,{})
    profile = ev.profiles().get(s,{})
    out = {"free_cmax":prior.get("free"),"free_row":prior.get("free_row")}
    if organ in ("liver","kidney"):
        name = "hepg2" if organ=="liver" else "hek293"
        call, value, sids = raw.get(organ,[None,None,None])
        out.update(call24=call,ac50=value,sids24=sids,call40=prior.get(name),sids40=prior.get(name+"_sid"))
        if organ=="liver":
            m = profile.get("liver",{})
            out.update(ic10=m.get("ic10_uM"),total_cmax=m.get("total_cmax_median_uM"),
                       phh_row=m.get("assay_row"),total_row=m.get("exposure_row"),
                       bsep=prior.get("bsep"),bsep_q=prior.get("qualifier"),bsep_row=prior.get("bsep_row"))
    elif organ=="cardiac":
        h = profile.get("cardiac",{})
        if "free_cmax_uM" in h and (h["exposure_row"]!=out["free_row"] or
                not math.isclose(h["free_cmax_uM"],out["free_cmax"],rel_tol=1e-5)):
            raise ValueError("Inconsistent exposure")
        out.update(herg=h.get("ic50_uM"),herg_q=h.get("qualifier"),herg_row=h.get("assay_row"),
                   reported_ratio=h.get("published_ratio"))
        for aid,key in (("3187","nav"),("3188","cav")):
            q,v,free,_,i = raw.get(aid,[None]*5)
            if free is not None and free!=out["free_cmax"]:
                raise ValueError("Inconsistent channel exposure")
            out.update({key:v,key+"_q":q,key+"_row":i})
    else:
        raise ValueError("Unsupported organ")
    return out


def _log(value):
    if value is None:
        return np.nan
    if type(value) not in (int,float) or not math.isfinite(value) or value<=0:
        raise ValueError("A finite positive concentration is required")
    return math.log10(value)


def potency(m, key, limit=100):
    # A lower bound above the cap has a known zero contribution. Other bounds are unknown.
    value, q = m[key], m[key+"_q"]
    if value is not None and (q=="=" or (q==">" and value>=limit)):
        return max(0.,math.log10(limit)-_log(value))
    return np.nan


def inputs(m, organ):
    exposure = [_log(m["free_cmax"])]
    if organ=="cardiac":
        assay = [potency(m,key,10) for key in ("herg","nav","cav")]
        exposure.append(-_log(m["reported_ratio"]))
    else:
        assay = [m["call24"],m["call40"],-_log(m["ac50"])]
        if organ=="liver":
            assay += [-_log(m["ic10"]),potency(m,"bsep")]
            exposure.append(_log(m["total_cmax"]))
    return np.asarray(assay,float), np.asarray(exposure,float)


def transform(params, x, bits):
    n = len(params["mean"])
    centered = nam.centered(x[..., :n],params["mean"])/params["scale"]
    return np.concatenate((centered,bits[...,params["bits"]]),axis=-1)


def score(params,x,bits):
    z = float(transform(params,x,bits) @ params["beta"] + params["bias"])
    if not math.isfinite(z):
        raise ValueError("Invalid score")
    return round(nam.engine._sigmoid(z),10)


def interval_call(m, cut):
    """Conservative under censoring. Reported ratio is used only after the internal check."""
    if not m["consistent"] or m["q"]=="~":
        return None
    v, q = m["published"],m["q"]
    if q=="=":
        return int(v<cut)
    if q==">" and v>=cut:
        return 0
    if q=="<" and v<=cut:
        return 1
    return None


def study_rows(cut=10):
    if cut not in CUTS:
        raise ValueError("Unsupported study comparison")
    result = []
    for r in panels()["study"]:
        out = {k:r[k] for k in ("row","name","reference","cid")}
        for key in ("phh","tissue"):
            m = r[key]
            out.update({key+"_"+k:v for k,v in m.items()})
            out[key] = interval_call(m,cut)
        out.update(threshold=cut,paired=out["phh"] is not None and out["tissue"] is not None)
        result.append(out)
    return result


@lru_cache(maxsize=4)
def study(cut=10):
    all_rows = study_rows(cut)
    rows = [r for r in all_rows if r["paired"]]
    out = dict(source=SOURCES["Proctor"],cut=cut,total=len(all_rows),paired=len(rows),
               held_positives=sum(r["reference"] and not r["paired"] for r in all_rows),
               matched=sum(bool(r["cid"]) for r in all_rows),clinical_validation=False)
    for key in ("phh","tissue"):
        tp,tn,fp,fn = [sum(r[key]==p and r["reference"]==y for r in rows)
                       for p,y in ((1,1),(0,0),(1,0),(0,1))]
        out[key] = dict(tp=tp,tn=tn,fp=fp,fn=fn,unresolved=sum(r[key] is None for r in all_rows),
                        disagreement=sum(not r[key+"_consistent"] for r in all_rows),
                        sensitivity=tp/(tp+fn) if tp+fn else None,specificity=tn/(tn+fp) if tn+fp else None)
    return out


def predict(s,k,fold,base,inside,measurement):
    params = release()[k][str(fold)]
    a,e = inputs(measurement,k)
    paired = bool(np.isfinite(a).any() and np.isfinite(e).any())
    out = dict(baseline=int(base>=.5),baseline_score=base,paired=paired,
               assay_features=int(np.isfinite(a).sum()),exposure_features=int(np.isfinite(e).sum()))
    x = np.r_[nam.descriptors(s),a,e]
    bits = nam.engine.fingerprint_bits(s)
    for arm in ("adjusted",*CANDIDATES):
        settings = params[arm]["selection"]
        p = base if arm=="adjusted" else score(params[arm]["weights"],x,bits)
        if arm=="exposure":
            out.update(fixed=int(p>=.5),fixed_score=p)
        chosen = base if settings["keep"] else p
        cut = .5 if settings["keep"] else settings["cut"]
        out.update({arm+"_score":chosen,arm:int(chosen>=cut),arm+"_cut":cut,arm+"_fallback":settings["keep"]})
    reasons = []
    if not paired:
        reasons.append("missing")
    if not inside:
        reasons.append("outside")
    if out["baseline"]!=out["exposure"]:
        reasons.append("discordant")
    if abs(out["exposure_score"]-out["exposure_cut"])<=.05:
        reasons.append("border")
    out.update(hold=bool(reasons),reasons="|".join(reasons))
    return out


@lru_cache(maxsize=2)
def _all(mode):
    if mode not in ("oof","frozen","livertox"):
        raise ValueError("Unknown study mode")
    rows = []
    if mode=="livertox":
        source = [dict(r,organ="liver",fold="frozen",source="LiverTox",
                       source_ids=str(r["row"]),url=r["source_url"]) for r in nam.external.release()[1]]
    else:
        source = nam.replay.records()[mode]
    for r in source:
        s,k = r["smiles"],r["organ"]
        m = measurements(s,k)
        result = predict(s,k,r["fold"],r["baseline_score"],r["inside"],m)
        meta = {key:r[key] for key in ("name","smiles","organ","fold","reference","scaffold","inside",
                                        "nearest_similarity","source","source_ids","url")}
        rows.append(dict(mode=mode,**meta,**result,**m))
    return rows


def assessed(mode="oof",scope="all"):
    if scope not in SCOPES:
        raise ValueError("Unknown study scope")
    return [dict(r) for r in _all(mode) if scope=="all" or r[scope]]


def metrics(rows):
    fields = {arm:arm+"_score" for arm in ARMS}
    m = nam.replay.summarize(rows,policies=ARMS,score_fields=fields)
    m["paired"] = sum(r["paired"] for r in rows)
    m["hold"] = sum(r["hold"] for r in rows)
    for arm in ARMS:
        a,b = m["baseline"],m[arm]
        ci = b["balanced_accuracy_delta_ci"]
        b.update(new_misses=sum(r["reference"] and r["baseline"] and not r[arm] for r in rows),
                 recovered=sum(r["reference"] and not r["baseline"] and r[arm] for r in rows),
                 spared=sum(not r["reference"] and r["baseline"] and not r[arm] for r in rows),
                 added_fp=sum(not r["reference"] and not r["baseline"] and r[arm] for r in rows),
                 passes=bool(b["fp"]<a["fp"] and b["fn"]<=a["fn"] and ci and ci[0]>0))
    return m


@lru_cache(maxsize=9)
def report(mode="oof",scope="all"):
    if mode=="livertox" and scope!="all":
        raise ValueError("Insufficient support for subgroups")
    rows = assessed(mode,scope)
    results,selectors = {},{}
    for k in (("liver",) if mode=="livertox" else nam.ORGANS):
        sub = [r for r in rows if r["organ"]==k]
        results[k] = metrics(sub)
        selectors[k] = {f:{a:p["selection"] for a,p in choices.items()}
                        for f,choices in release()[k].items() if (f=="frozen")== (mode!="oof")}
    return dict(mode=mode,scope=scope,version=SHA,parents=PARENTS,metrics=results,calibration=selectors,
                total=len(rows),structures=len({r["smiles"] for r in rows}),audit=panels()["audit"],
                sources=dict(SOURCES,LiverTox=nam.external.BOOK),inputs=panels()["inputs"],
                external=nam.external.SHA if mode=="livertox" else None,
                automatic_decision=False,clinical_validation=False)


def manual_record(payload, structure_sha):
    """One confirmed panel replaces all public model inputs in that organ."""
    key = payload["organ"]
    if (key not in nam.ORGANS or payload.get("structure_sha256")!=structure_sha
            or payload.get("confirmed") is not True or not isinstance(payload.get("source"),str)
            or not 1<=len(payload["source"].strip())<=180 or payload.get("unit")!="uM"
            or payload.get("exposure")!="free"):
        raise ValueError("Unconfirmed measurement")
    c,v = payload["free_cmax"],payload["value"]
    if c is None or v is None:
        raise ValueError("Missing concentration")
    _log(c)
    _log(v)
    m = {field:None for field in measurements("",key)}
    m["free_cmax"] = c
    if key=="cardiac":
        if payload["method"]!="3081" or payload["qualifier"] not in ("=",">"):
            raise ValueError("Expected binding potency")
        m.update(herg=v,herg_q=payload["qualifier"])
        # No published ratio for submitted records. Never substitute a derived value.
    else:
        if payload["method"]!=("1224867" if key=="liver" else "1224886") or payload["qualifier"]!="=":
            raise ValueError("Expected 24 h AC50")
        m.update(ac50=v,call24=1)
    return m


def _one(s,k,clinical,measure):
    if not clinical or "weighted_score" not in clinical:
        return dict(hold=True,reasons=clinical["reasons"] if clinical else "unavailable")
    fold = clinical["fold"]
    p = predict(s,k,fold,clinical["baseline_score"],True,measure)
    params = release()[k][str(fold)]["exposure"]["weights"]
    x = np.r_[nam.descriptors(s),*inputs(measure,k)]
    outside = np.isfinite(x) & ((np.asarray(params["counts"])<5) |
                                (np.abs(nam.centered(x,params["mean"])/params["scale"])>3))
    reasons = list(filter(None,p["reasons"].split("|")))
    if outside.any():
        reasons.append("extrapolation")
    if p["exposure_fallback"]:
        reasons.append("unchanged")
    out = dict(hold=bool(reasons),reasons="|".join(reasons),fold=fold,baseline=p["baseline"])
    if not reasons:
        out.update(score=p["exposure_score"],cut=p["exposure_cut"],flag=p["exposure"])
    return out


def screen(run, manual=None):
    from . import sensitive as sc
    checked = sc.screen(run)
    release()
    s = run["structure"]["canonical_smiles"]
    entered = manual_record(manual,checked["structure_sha256"]) if manual is not None else None
    results = []
    for item in checked["plan"]:
        k = item["organ"]
        if k not in nam.ORGANS:
            continue
        own = entered is not None and k==manual["organ"]
        observed = entered if own else measurements(s,k)
        analysis = _one(s,k,item["clinical"],observed)
        # The priority is from the public assay view only. Do not rank a replacement as public.
        results.append(dict(organ=k,measurement=observed,manual=own,analysis=analysis,
                            actions=item["actions"] if not own else ["source_review"],
                            reason=item["reason"] if not own else "manual"))
    if entered is not None:
        results.sort(key=lambda r:not r["manual"])
    independent = next((r for r in panels()["study"] if r["smiles"]==s),None)
    extra = ({key:independent[key] for key in ("cid","row","phh","tissue")}
             if independent and not (manual and manual["organ"]=="liver") else None)
    return dict(version=SHA,assays=ASSAY_SHA,structure_sha256=checked["structure_sha256"],
                source=manual["source"].strip() if manual else None,unit="uM",
                results=results,study=extra,sources=SOURCES,automatic_decision=False,
                clinical_validation=False,priority_version=sc.SHA)
