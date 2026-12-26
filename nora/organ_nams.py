"""Assay-specific screens. Separate hypotheses, no effect on R0–R5 or primary alerts."""
from functools import lru_cache
from hashlib import sha256
import math

import numpy as np
from . import nam_fusion as nam
from . import __version__
from .nme_screen import descriptors

KEYS=("cardiac","kidney")
SHA="268543cf4a58f612fbbc30d3bc7e4186b9115349bf8408cd936b1164a63a1299"
SOURCES={"cardiac":"https://doi.org/10.1016/j.celrep.2018.08.079",
         "kidney":"https://doi.org/10.1007/s00204-015-1638-y",
         "herg":"https://pubchem.ncbi.nlm.nih.gov/bioassay/588834"}


def supported(s):
    p=nam.engine.parse_structure(smiles=s)["properties"]
    return (not p["unsupported_elements"] and not p["radical_electrons"] and
            p["molecular_weight"]<=nam.engine.MODEL_MAX_MW and p["heavy_atoms"]<=nam.engine.MODEL_MAX_HEAVY_ATOMS)


@lru_cache(maxsize=256)
def chemistry(smiles):
    return descriptors(smiles)[:4]


def vector(smiles,assay):
    return np.r_[chemistry(smiles),assay]


def predict(smiles,assay,params,arm):
    x=vector(smiles,assay)
    if len(x)!=len(params["mean"]) or not np.isfinite(x).all():
        raise ValueError("Invalid measurement vector")
    model=params[arm]
    z=(x-np.array(params["mean"]))/np.array(params["scale"])
    logit=float(z[:len(model["beta"])]@np.array(model["beta"])+model["bias"])
    if not math.isfinite(logit):
        raise ValueError("Invalid score")
    return nam.engine._sigmoid(logit)

@lru_cache(maxsize=1)
def release():
    data=nam.replay._checked(nam.ROOT/"organ_nams.json",SHA)
    raw=(nam.ROOT/"herg_calls.tsv").read_bytes()
    if (sha256(raw).hexdigest()!=data["table"] or data["upstream"]!=nam.SHA or
            data["rdkit"]!=nam.engine.rdBase.rdkitVersion):
        raise ValueError("Mismatched assay release")
    nam.release()
    calls={}
    for line in raw.decode().splitlines():
        s,call,ids=line.split("\t")
        calls[s]=(int(call),ids)
    return data,calls


def study(k):
    return release()[0]["studies"][k]


def paired(smiles,assay,params):
    x=vector(smiles,assay)
    within=bool(((x>=params["low"]) & (x<=params["high"])).all())
    out=dict(inside=within,train_n=params["n"])
    for arm in ("structure","combined"):
        p=predict(smiles,assay,params,arm)
        out[arm+"_score"]=p
        out[arm]=int(p>=.5)
    return out


@lru_cache(maxsize=4)
def specific(k,novel=False):
    data=study(k)
    results=[]
    for r in data["rows"]:
        if r["excluded"] or (novel and not r["novel"]):
            continue
        params=data["models"]["known_only"] if novel else data["models"]["by_scaffold"][r["scaffold"]]
        results.append(dict(r,**paired(r["smiles"],r["assay"],params)))
    return results


def adjust(old,call,fold):
    if type(call) is not int or call not in (0,1) or not 0<=old<=1:
        raise ValueError("Require a conclusive hERG inhibition result")
    p=release()[0]["channel"][str(fold)]
    return nam.engine._sigmoid(nam.engine.calibration_logit(old)+p["beta"]*(call-p["mean"]))


@lru_cache(maxsize=2)
def channel(frozen=False):
    calls=release()[1]
    out=[]
    for row in nam.cases("frozen" if frozen else "oof"):
        if row["organ"]!="cardiac" or row["smiles"] not in calls:
            continue
        call,sids=calls[row["smiles"]]
        previous=row.get("fusion_score",row["baseline_score"])
        new=adjust(previous,call,row["fold"])
        fields={k:row[k] for k in ("name","smiles","fold","inside","scaffold","reference","source_ids","matched")}
        out.append(dict(fields,herg=call,sids=sids,structure_score=row["baseline_score"],
                        structure=row["baseline"],previous_score=previous,previous=int(previous>=.5),
                        combined_score=new,combined=int(new>=.5)))
    return out


@lru_cache(maxsize=6)
def statistics(k,holdout=False):
    is_channel=k=="herg"
    rows=channel(holdout) if is_channel else specific(k,holdout)
    arm="previous" if is_channel else "structure"
    prepared=[dict(r,baseline=r[arm],baseline_score=r[arm+"_score"]) for r in rows]
    fields={"baseline":"baseline_score","combined":"combined_score"}
    if is_channel:
        fields["structure"]="structure_score"
    s=nam.replay.summarize(prepared,policies=fields,score_fields=fields)
    s.update(comparator=arm,changed=sum(r[arm]!=r["combined"] for r in rows),
             assay_fills_gap=sum(not r["matched"] for r in rows) if is_channel else None)
    return s


def receipt(holdout=False):
    return dict(validation="unseen_scaffolds_and_fixed_herg" if holdout else "grouped_cross_validation",
                model_sha256=SHA,upstream=nam.SHA,sources=SOURCES,inputs=release()[0]["sources"],
                counts=release()[0]["audit"],research_only=True,automatic_adoption=False,
                endpoints={"cardiac":"TdP intermediate/high vs low","kidney":"PTC-toxic vs other",
                           "herg":"DICTrank concern"},
                metrics={k:statistics(k,holdout) for k in (*KEYS,"herg")})


def manual_observation(record):
    """Validate source and endpoint. Never combine edited calls with the two cell panels."""
    if not isinstance(record,dict) or record.get("confirmed") is not True:
        raise ValueError("Verify the analyte and source")
    source=record.get("source")
    if not isinstance(source,str) or not source.strip() or len(source)>300:
        raise ValueError("Missing source")
    key=record.get("key")
    values=record.get("values")
    if not isinstance(values,list) or not values or any(type(v) not in (int,float) or not math.isfinite(v) for v in values):
        raise ValueError("Missing measurements")
    if key=="cardiac" and len(values)==1 and type(values[0]) is int and 0<=values[0]<=15:
        return key,[values[0]/15],source.strip()
    if key=="kidney" and len(values)==3:
        return key,values,source.strip()
    if key=="herg" and len(values)==1 and type(values[0]) is int and values[0] in (0,1):
        return key,values,source.strip()
    raise ValueError("Unexpected assay definition")


def _heart_input(s,public):
    if "cardiac" in public["held"] and public["held"]["cardiac"]!="insufficient":
        return None
    existing=next((r for r in public["results"] if r["organ"]=="cardiac"),None)
    if existing:
        return existing["fusion_score"],existing["inside"],existing["fold"],"Tox21"
    row=next((r for r in nam.replay.records()["oof"] if r["organ"]=="cardiac" and r["smiles"]==s),None)
    if row:
        return row["baseline_score"],row["inside"],row["fold"],"SMILES"
    report=nam.engine.predict_structure(nam.engine.parse_structure(smiles=s))
    current=next(r for r in report["endpoints"] if r["key"]=="cardiac")
    if current["status"]!="predicted" or current["reference_match"]["family_matched"]:
        return None
    return current["score"],current["applicability"]["status"]=="inside","frozen","SMILES"


def screen(run,manual=None):
    public=nam.screen(run)
    s=public["smiles"]
    data,calls=release()
    results={}
    info=dict(structure_sha256=public["structure_sha256"],run_id=public["run_id"],smiles=s,
              software="NTR "+__version__,model_sha256=SHA,source_urls=SOURCES,manual=manual is not None,
              purpose="research_only",authorizes_decision=False,results=results)
    if not supported(s):
        raise ValueError("Unsupported structure")
    _,_,group=nam.external.identity(s)
    if manual is not None:
        target,values,source=manual_observation(manual)
        info["measurement_source"]=source
        keys=[target]
    else:
        keys=[*KEYS,"herg"]
    for k in keys:
        if k=="herg":
            if manual is None and s not in calls:
                continue
            call,sids=calls[s] if manual is None else (values[0],"")
            base=_heart_input(s,public)
            if base is None:
                info["channel_withheld"]=True
                continue
            previous,inside,fold,comparison=base
            new=adjust(previous,call,fold)
            results[k]=dict(assay=[call],sids=sids,previous_score=previous,combined_score=new,
                            inside=inside,fold=fold,comparator=comparison)
        else:
            item=data["studies"][k]
            row=next((r for r in item["rows"] if not r["excluded"] and r["smiles"]==s),None)
            if manual is None and not row:
                continue
            assay=values if manual is not None else row["assay"]
            split=item["models"]["by_scaffold"]
            model=split.get(group,item["models"]["all_data"])
            if manual is not None and any(v<a or v>b for v,a,b in zip(assay,model["low"][4:],model["high"][4:])):
                info["assay_out_of_range"]=True
                continue
            results[k]=dict(paired(s,assay,model),assay=assay,held_scaffold=group in split,
                            position=row["position"] if manual is None else None,
                            comparator="structure",known_structure=row is not None)
    return info


def export(k,holdout=False,all_cases=False):
    if k=="herg":
        return nam.export(channel(holdout))
    rows={r["smiles"]:r for r in specific(k,holdout)}
    values=[]
    for item in study(k)["rows"]:
        if not all_cases and (item["excluded"] or item["smiles"] not in rows):
            continue
        r=dict(rows.get(item["smiles"],item))
        keys=("event_fraction",) if k=="cardiac" else ("cell_area_delta_max","nucleus_area_delta_max","cell_count_delta_max")
        r.update(zip(keys,r.pop("assay"),strict=True))
        r.update(source=SOURCES[k],analysis="new_scaffold_subset" if holdout else "leave_scaffold_out")
        values.append(r)
    return nam.export(values)
