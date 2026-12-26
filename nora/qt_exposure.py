"""Read-only cardiac research comparator. No project writes, clinical decisions or fitting."""
from collections import Counter
from functools import lru_cache
from hashlib import sha256
import json
import math

import numpy as np
from scipy.stats import binomtest

from . import exposure_validation as ev, organ_nams as org, nam_fusion as nam, __version__

SHA = "a9d3683352026bbd2518461bae0d79e044d7e33c901d346d9294e498161dfabc"
DIQT = "b9856d9ccd808836c6fca00af861d3cf899cbaf5e78d920433af2511326d5d02"
SOURCES = {"cipa":org.SOURCES["cardiac"],"tdp":ev.SOURCES["tdp"],"spd":ev.SOURCES["cardiac"],
           "qt":"https://doi.org/10.3390/ijms25084516",
           "labels":"https://github.com/LiSH7450/MoLFormer-XL-CNN_model/blob/9e04ae720da01436c31969c00bf660b0a38e32f0/Datasets/DIQT.xlsx"}
MODES = ("category","point")
ARMS = ("baseline","structure","assay","combined")
LIMIT = 10.0
CUT = .5
REGULARIZATION = .1


def binding(record,mode,*,assay_only=False):
    """Only a conclusive category can be inferred from a lower bound."""
    if mode not in MODES:
        raise ValueError("Unknown analysis")
    q = record.get("qualifier")
    v = record.get("ic50_uM")
    c = record.get("free_cmax_uM")
    if (q not in ("=",">") or any(type(z) not in (int,float) or not math.isfinite(z) or z<=0
                                  for z in ((v,) if assay_only else (v,c)))
            or (q==">" and (v<LIMIT or mode=="point"))):
        raise ValueError("Unresolved measurement")
    values = [float(v<LIMIT) if mode=="category" else -math.log10(v)]
    return values if assay_only else values+[math.log10(c)]


def available(record,mode):
    if not record or record.get("status")=="identity_hold":
        return False
    if mode=="point" and record.get("status")!="verified":
        return False
    try:
        binding(record,mode)
        return True
    except ValueError:
        return False


def public(s):
    return ev.profiles().get(s,{}).get("cardiac")


@lru_cache(maxsize=1)
def blocked():
    # Reject both training panels and the entire set of prior exposure comparators.
    triples = list(ev.identities().values())
    triples.extend(nam.external.identity(r["smiles"]) for r in org.study("cardiac")["rows"])
    return tuple(frozenset(col) for col in zip(*triples))


def overlap(triple):
    return next((k for a,b,k in zip(triple,blocked(),("prior_structure","prior_family","prior_scaffold"))
                 if a in b),"")


def training(mode):
    result = []
    for source,rows in (("cipa",org.study("cardiac")["rows"]),("tdp",ev.eligible("tdp",False))):
        for r in rows:
            s = r["smiles"]
            m = public(s)
            if available(m,mode):
                result.append(dict(smiles=s,source=source,assay_row=m["assay_row"],reference=r["reference"]))
    return result


def features(smiles,record,mode):
    return np.r_[org.chemistry(smiles),binding(record,mode)]


def digest(obj):
    return sha256(json.dumps(obj,sort_keys=True,allow_nan=False,separators=(",",":")).encode()).hexdigest()


@lru_cache(maxsize=1)
def release():
    bundle = nam.replay._checked(nam.ROOT/"qt_exposure.json",SHA)
    if (bundle["upstream"]!=ev.SHA or bundle["input"]!=DIQT or bundle["cut"]!=CUT or
            bundle["limit"]!=LIMIT or bundle["c"]!=REGULARIZATION or
            bundle["model_sha256"]!=digest(bundle["models"]) or len(bundle["audit"])!=255):
        raise ValueError("Different cardiac model or evidence")
    ev.release()
    return bundle


def predict(s,m,mode,params,*,assay_only=False):
    x = np.r_[org.chemistry(s),binding(m,mode,assay_only=assay_only)]
    z = (x-np.array(params["mean"][:len(x)]))/np.array(params["scale"][:len(x)])
    if not np.isfinite(z).all():
        raise ValueError("Invalid feature vector")
    outside = np.flatnonzero((x<params["low"][:len(x)]) | (x>params["high"][:len(x)])).tolist()
    old,old_inside = ev.frozen_score(s)
    result = dict(baseline_score=old,baseline=int(old>=CUT),baseline_inside=old_inside,
                  outside=outside,inside=not outside)
    for arm,n in (("structure",4),("assay",5),("combined",6)):
        if n>len(x):
            continue
        model = params[arm]
        logit = float(z[:n] @ model["beta"] + model["bias"])
        if not math.isfinite(logit):
            raise ValueError("Invalid cardiac model")
        score = nam.engine._sigmoid(logit)
        result[arm+"_score"] = score
        result[arm] = int(score>=CUT)
    return result


@lru_cache(maxsize=2)
def audit(mode):
    data = release()
    params = data["models"][mode]
    spd = {m["cardiac"]["assay_row"]:s for s,m in ev.profiles().items()
           if m.get("cardiac",{}).get("assay_row")}
    out,seen = [],set()
    for item in data["audit"]:
        r = dict(item,mode=mode)
        out.append(r)
        if item["excluded"]:
            continue
        s = spd[item["assay_row"]]
        m = public(s)
        if not available(m,mode):
            r["excluded"] = "not_point" if mode=="point" else "unresolved"
            continue
        triple = nam.external.identity(s)
        if overlap(triple) or triple[1] in seen:
            raise ValueError("Leaked or repeated structure family")
        seen.add(triple[1])
        scores = predict(s,m,mode,params)
        r.update(scores,name=m["name"],smiles=s,scaffold=triple[2],family=triple[1],
                 qualifier=m["qualifier"],ic50_value_or_limit_uM=m["ic50_uM"],free_cmax_uM=m["free_cmax_uM"],
                 other_panel_overlap=any(v in pool for v,pool in zip(triple,ev.excluded_ids(True))),
                 binding_below_10=int(m["ic50_uM"]<LIMIT),exposure_row=m["exposure_row"])
    return out


def eligible(mode):
    return [r for r in audit(mode) if not r["excluded"]]


def transitions(rows,base="baseline"):
    counts = Counter()
    for r in rows:
        if r[base]!=r["combined"]:
            prefix = "resolved_" if r["combined"]==r["reference"] else "added_"
            counts[prefix+("fn" if r["reference"] else "fp")] += 1
    change = {k:counts[k] for k in ("resolved_fn","added_fn","resolved_fp","added_fp")}
    better = counts["resolved_fn"]+counts["resolved_fp"]
    return dict(change,mcnemar_p=float(binomtest(better,sum(counts.values())).pvalue) if counts else 1.0)


@lru_cache(maxsize=2)
def receipt(mode):
    data = release()
    rows = eligible(mode)
    fields = {a:a+"_score" for a in ARMS}
    results = nam.replay.summarize(rows,policies=ARMS,score_fields=fields)
    model = data["models"][mode]
    subset = [r for r in rows if not r["other_panel_overlap"]]
    secondary = nam.replay.summarize(subset,policies=ARMS,score_fields=fields)
    return dict(software=__version__,research_only=True,automatic_decision=False,
                training_endpoint="CiPA and Zenodo TdP proxy",test_endpoint="DIQTA QT label concern",
                sources=SOURCES,assay_release=ev.SHA,release_sha256=SHA,model_sha256=data["model_sha256"],
                test_sha256=DIQT,mode=mode,threshold=CUT,binding_boundary_uM=LIMIT,
                training=model["counts"],original_n=len(data["audit"]),
                excluded=dict(Counter(r["excluded"] for r in audit(mode) if r["excluded"])),
                metrics=results,other_panel_disjoint=secondary,transitions=transitions(rows),
                compared_with_assay=transitions(rows,"assay"),
                lower_bounds=sum(r["qualifier"]==">" for r in rows),
                improvement_both=all(results["combined"][k]<results["baseline"][k] for k in ("fp","fn")),
                limitation="QT labeling is distinct from TdP. Scores are not clinical probabilities. "
                           "An IC50 bound is never used as a point. No dose or R0-R5 change.")


def export(mode):
    return nam.export([dict(r,outside="|".join(map(str,r.get("outside",[])))) for r in audit(mode)])


@lru_cache(maxsize=1)
def development_groups():
    rows = list(org.study("cardiac")["rows"]) + ev.eligible("tdp",False)
    return tuple(frozenset(r[k] for r in rows) for k in ("smiles","family","scaffold"))


def manual_record(payload,structure_sha256):
    if (not isinstance(payload,dict) or payload.get("confirmed") is not True
            or payload.get("structure_sha256")!=structure_sha256 or payload.get("assay")!="SPD_3081"
            or payload.get("exposure") not in ("human_free_cmax","unavailable") or payload.get("unit")!="uM"):
        raise ValueError("Confirm matched structure, units, binding assay and free human exposure")
    partial = payload["exposure"]=="unavailable"
    if partial and (payload.get("free_cmax_uM") is not None or payload.get("exposure_source")):
        raise ValueError("Conflicting exposure status")
    sources = {}
    for key in (("assay_source",) if partial else ("assay_source","exposure_source")):
        v = payload.get(key)
        if not isinstance(v,str) or not v.strip() or len(v)>300:
            raise ValueError("Provide both source locations")
        sources[key] = v.strip()
    record = {k:payload.get(k) for k in ("ic50_uM","qualifier","free_cmax_uM")}
    binding(record,"category",assay_only=partial)
    return dict(record,**sources)


def screen(run,manual=None):
    # Recheck the complete persisted structure and current manifest before lookup.
    verified = nam.screen(run)
    s = verified["smiles"]
    structure_id = verified["structure_sha256"]
    info = dict(software=__version__,structure_sha256=structure_id,model_sha256=release()["model_sha256"],
                release_sha256=SHA,sources=SOURCES,manual=manual is not None,research_only=True,
                automatic_decision=False,threshold=CUT,mode="category",
                limitation="Uncalibrated TdP proxy, no change to R0-R5. Human free Cmax did not improve on binding alone.")
    if not org.supported(s):
        return dict(info,held="unsupported")
    triple = nam.external.identity(s)
    if any(k in group for k,group in zip(triple,development_groups())):
        return dict(info,held="development")
    m = manual_record(manual,structure_id) if manual is not None else public(s)
    partial = manual is not None and manual["exposure"]=="unavailable"
    if not partial and not available(m,"category"):
        return dict(info,held="measurement")
    params = release()["models"]["category"]
    scores = predict(s,m,"category",params,assay_only=partial)
    if not scores["inside"]:
        return dict(info,held="range",outside=scores["outside"])
    # No external reference outcome or metadata from an unrelated manual record.
    measurements = {k:v for k,v in m.items() if k!="published_ratio"}
    return dict(info,held="",measurements=measurements,scores=scores,exposure_used=not partial,
                binding_below_10=m["ic50_uM"]<LIMIT)
