"""Read-only renal study. Separate a review invitation from the original drug label."""
from functools import lru_cache
import numpy as np
from . import margin as m, organ_review as rv

ASSAY_SHA="b67b7b09e846a711c581f740235e87f64f5b269777c05b311852859dabafb384"
SHA="e12187921ca4161805f2dee925daf314d7382a1eb17ff7f4a4e45cb1fcee928a"
PARENTS=[ASSAY_SHA,m.SHA,rv.SHA,m.nam.replay.DIGEST]
SOURCES={"rat":"https://pubchem.ncbi.nlm.nih.gov/bioassay/545",
         "oct2":"https://doi.org/10.1371/journal.pone.0136451.s003",
         "ptc":rv.SU,"DIRIL":m.nam.replay.SOURCES["kidney"][1],"Shi":rv.SHI}
MODES=("oof","frozen","external")
ARMS=("baseline","exposure","fixed","control","review","guarded")
OCT=("mf20","mf200","mpp20","mpp200")
PTC=("a_count","b_gamma_h2ax","hk_gamma_h2ax")
EXTRA=("rat",*OCT,*PTC)


@lru_cache(maxsize=1)
def assays():
    raw=m.nam.replay._checked(m.nam.ROOT/"renal_assays.json",ASSAY_SHA)
    if raw["rdkit"]!=m.nam.engine.rdBase.rdkitVersion or len(raw["profiles"])!=raw["audit"]["unique"]:
        raise ValueError("Incompatible assay version")
    return raw


@lru_cache(maxsize=1)
def release():
    info=m.nam.replay._checked(m.nam.ROOT/"renal_review.json",SHA)
    m.release()
    rv.release()
    assays()
    if (info["parents"]!=PARENTS or info["fields"]!=list(EXTRA)
            or set(info["models"])!={"1","2","3","4","5","frozen"}):
        raise ValueError("Incompatible renal review")
    return info["models"]


def evidence(s):
    # Never join by name or copy study toxicity labels into the input vector.
    data=assays()["profiles"].get(s,{})
    r,o=data.get("rat",{}),data.get("oct2",{})
    a=rv.for_structure(s) or {}
    out=dict(rat=r.get("viability_loss"),rat_cid=r.get("cid"),rat_sids=r.get("sids"),
             oct_cid=o.get("cid"),cas=o.get("cas"),page=o.get("page"),
             ptc_cid=a.get("cid"),ptc_cas=a.get("cas"))
    for k in OCT:
        out[k],out[k+"_sem"]=o.get(k) or (None,None)
    out.update({k:a.get(k) for k in PTC})
    out["linked"]=any(out[k] is not None for k in EXTRA)
    return out


def features(s,obs):
    a,e=m.inputs(m.measurements(s,"kidney"),"kidney")
    return np.r_[m.nam.descriptors(s),a,e,np.array([obs[k] for k in EXTRA],float)]


def decision(base,value,cut):
    """The additional queue can only add reviews. It cannot erase an existing flag."""
    if any(type(x) not in (int,float) or not 0<=x<=1 for x in (base,value,cut)):
        raise ValueError("Invalid study score")
    return int(base>=.5 or value>cut)


def score(s,fold,base,obs):
    settings=release()[str(fold)]
    bits=m.nam.engine.fingerprint_bits(s)
    x=features(s,obs)
    out={}
    for arm in ("control","review"):
        policy=settings[arm]
        params=policy["weights"]
        values=x[:len(params["mean"])].copy()
        values[policy["ignored"]]=np.nan
        p=m.score(params,values,bits)
        out.update({arm:decision(base,p,policy["cut"]),arm+"_score":p,arm+"_cut":policy["cut"]})
        if arm=="review":
            z=m.nam.centered(values,params["mean"])/params["scale"]
            out.update(fixed=int(p>=.5),fixed_score=p,
                       contributes=bool(np.isfinite(values[-len(EXTRA):]).any()),
                       beyond=bool((np.abs(z)>3).any()))
    return out


@lru_cache(maxsize=3)
def _rows(mode):
    if mode not in MODES:
        raise ValueError("Unknown renal cohort")
    rows=[]
    source=rv.challenge() if mode=="external" else m.nam.replay.records()[mode]
    for r in source:
        if r["organ"]!="kidney":
            continue
        s,f,base=r["smiles"],r["fold"],r["baseline_score"]
        prior=m.predict(s,"kidney",f,base,r["inside"],m.measurements(s,"kidney"))
        obs=evidence(s)
        row={key:r[key] for key in ("name","source","source_ids","url","smiles","scaffold","fold",
                                    "reference","inside","baseline","baseline_score")}
        row.update(obs,mode=mode,exposure=prior["exposure"],exposure_score=prior["exposure_score"],
                   paired=prior["paired"],**score(s,f,base,obs))
        row.update(prior_miss=bool(r["reference"] and r["baseline"] and not row["exposure"]),
                   extra_review=bool(row["review"] and not r["baseline"]))
        row["guarded"]=int(row["baseline"] or (row["extra_review"] and row["inside"] and row["contributes"] and not row["beyond"]))
        rows.append(row)
    return rows


def cases(mode="oof",scope="all"):
    if scope not in ("all","linked","inside","outside"):
        raise ValueError("Unknown subset")
    return [dict(r) for r in _rows(mode) if scope=="all" or
            (not r["inside"] if scope=="outside" else r[scope])]


@lru_cache(maxsize=12)
def report(mode="oof",scope="all"):
    rows=cases(mode,scope)
    stats=m.nam.replay.summarize(rows,policies=ARMS,score_fields={a:("review_score" if a=="guarded" else a+"_score") for a in ARMS})
    for arm in ARMS if rows else ():
        a=stats[arm]
        if arm in ("review","control","guarded"):
            for metric in ("auroc","average_precision","brier"):
                del a[metric]
        a.update(new_misses=sum(r["reference"] and r["baseline"] and not r[arm] for r in rows),
                 recovered=sum(r["reference"] and not r["baseline"] and r[arm] for r in rows),
                 added_fp=sum(not r["reference"] and not r["baseline"] and r[arm] for r in rows))
    counts={k:sum(r[k] is not None for r in rows) for k in ("rat","oct_cid","ptc_cid")}
    counts.update({k:sum(r[k] for r in rows) for k in ("linked","contributes","prior_miss","extra_review")})
    counts.update(prior_miss_linked=sum(r["prior_miss"] and r["linked"] for r in rows),
                  linked_outside=sum(r["linked"] and not r["inside"] for r in rows),
                  linked_without_pair=sum(r["linked"] and not r["paired"] for r in rows))
    cuts={f:{a:p["cut"] for a,p in item.items()} for f,item in release().items()
          if (f=="frozen")==(mode!="oof")}
    return dict(mode=mode,scope=scope,metrics=stats,counts=counts,version=SHA,parents=PARENTS,
                audit=assays()["audit"],sources=SOURCES,source_sha=assays()["source_sha"],
                calibration_cuts=cuts,policy="original alert OR score above calibration negative 80th percentile",
                research_only=True,automatic_decision=False,clinical_validation=False)


def screen(run):
    # Revalidate the saved run before reading any evidence. Never use an in-sample prediction.
    checked=m.nam.screen(run)
    s=checked["smiles"]
    obs=evidence(s)
    engine=m.nam.engine
    fresh=engine.predict_structure(engine.parse_structure(smiles=s))
    row=next(r for r in fresh["endpoints"] if r["key"]=="kidney")
    saved=next(r for r in run["report"]["endpoints"] if r["key"]=="kidney")
    release()
    out=dict(structure_sha256=checked["structure_sha256"],measurements=obs,version=SHA,
             automatic_decision=False,clinical_validation=False,sources=SOURCES,held=True)
    artifact=m.nam.replay.bundle()[1]["models"]["kidney"]["sha256"]
    if any(r.get("status")!="predicted" or r.get("model_artifact_sha256")!=artifact for r in (row,saved)):
        return dict(out,reason="unsupported")
    match=row["reference_match"]
    if match["matched"]:
        ref=next(r for r in m.nam.replay.records()["oof"] if r["organ"]=="kidney" and r["smiles"]==s)
        base,fold,inside=ref["baseline_score"],ref["fold"],ref["inside"]
    elif match["family_matched"]:
        return dict(out,reason="related")
    else:
        base,fold,inside=row["score"],"frozen",row["applicability"]["status"]=="inside"
    out.update(fold=fold)
    if not inside:
        return dict(out,reason="outside")
    if not obs["linked"]:
        return dict(out,reason="no_data")
    calc=score(s,fold,base,obs)
    if not calc["contributes"] or calc["beyond"]:
        return dict(out,reason="support")
    return dict(out,reason="not_validated")
