"""Frozen ensemble and scaffold-grouped prediction sets for research review."""
from __future__ import annotations

from functools import lru_cache
import math

import numpy as np
from rdkit import Chem
from rdkit.Chem import rdFingerprintGenerator as fp

from . import organ_review as rev
from .nme_screen import DESCRIPTORS, descriptors

oc = rev.oc
nam = oc.nam
SHA = "1fd79a3915c2e9a347dcfb5a02fd4df730a37101e050ff5a77b3d2338f58b76b"
LEVELS = (90,80,95)
ALGORITHMS = ("rf","xgb","mlp","ensemble")
ARMS = {k:k+"_score" for k in ("baseline",*ALGORITHMS)}
MORGAN = fp.GetMorganGenerator(radius=2,includeChirality=True)
LINKS = {"BSEP":"https://pubmed.ncbi.nlm.nih.gov/24799086/",
         "PHH":"https://pmc.ncbi.nlm.nih.gov/articles/PMC5974779/",
         "HPTC":rev.SU,"HO-1":"https://pmc.ncbi.nlm.nih.gov/articles/PMC4814182/"}


def fragments(smiles):
    mol = Chem.MolFromSmiles(smiles)
    if not mol:
        raise ValueError("Invalid chemical structure")
    mapping = fp.AdditionalOutput()
    mapping.AllocateBitInfoMap()
    MORGAN.GetSparseCountFingerprint(mol,additionalOutput=mapping)
    return {k:occ for k,occ in mapping.GetBitInfoMap().items() if all(rad in (1,2) for _,rad in occ)}


def measured(organ,panel,data):
    values = oc.features(organ,panel,data)
    if values is None:
        return np.full(15 if organ=="liver" else 13,np.nan)
    return values[:-1]  # Do not use the human exposure feature.


def vector(d,bits,values,params):
    x = np.r_[d,[float(k in bits) for k in params["bits"]],values]
    raw = nam.centered(x,params["mean"])/np.array(params["scale"])
    if not np.isfinite(raw).all():
        raise ValueError("Invalid model inputs")
    return np.clip(raw,-5.,5.)


def tree_value(x,node,strict):
    while isinstance(node,list):
        j,cut,left,right = node
        go_left = x[j]<np.float32(cut) if strict else float(x[j])<=cut
        node = left if go_left else right
    return node


def scores(x,params):
    v = x.astype(np.float32)
    rf = sum(tree_value(v,t,False) for t in params["rf"])/len(params["rf"])
    xgb = nam.engine._sigmoid(sum(tree_value(v,t,True) for t in params["xgb"]))
    w,b,out,bias = params["mlp"]
    mlp = nam.engine._sigmoid(float(np.tanh(x @ np.asarray(w)+b) @ np.asarray(out))+bias)
    if not all(0<=s<=1 for s in (rf,xgb,mlp)):
        raise ValueError("Invalid model prediction")
    return dict(rf=rf,xgb=xgb,mlp=mlp,ensemble=(rf+xgb+mlp)/3)


def calibrate(results):
    groups = [{},{}]
    for label,scaffold,p in results:
        if label not in (0,1) or not 0<=p<=1:
            raise ValueError("Invalid calibration record")
        error = (1-p) if label else p
        groups[label][scaffold] = max(error,groups[label].get(scaffold,0.))
    return [sorted(g.values()) for g in groups]


def quantile(values,level):
    if level not in LEVELS:
        raise ValueError("Unknown coverage target")
    rank = ((len(values)+1)*level+99)//100
    return 1. if rank>len(values) else values[rank-1]


def prediction_set(p,cal,level):
    if type(p) not in (int,float) or not 0<=p<=1 or len(cal)!=2:
        raise ValueError("Invalid conformal input")
    neg = p<=quantile(cal[0],level)
    pos = 1-p<=quantile(cal[1],level)
    return ("both" if pos else "negative") if neg else ("positive" if pos else "empty")


def decision(p,cal,level,inside,extrapolated):
    if type(inside) is not bool or type(extrapolated) is not bool:
        raise ValueError("Unknown applicability")
    labels = prediction_set(p,cal,level)
    hold = labels in ("both","empty") or not inside or extrapolated
    alert = int(labels!="negative")
    return dict(labels=labels,deferred=hold,alert=alert,review=bool(alert or hold),
                extrapolated=extrapolated,n_negative=len(cal[0]),n_positive=len(cal[1]),
                unrestricted=[label for label in (0,1) if ((len(cal[label])+1)*level+99)//100>len(cal[label])])


@lru_cache(maxsize=1)
def release():
    data = nam.replay._checked(nam.ROOT/"organ_ensemble.json",SHA)
    rev.release()
    if (data["parent"]!=rev.SHA or data["descriptors"]!=list(DESCRIPTORS)
            or data["rdkit"]!=nam.engine.rdBase.rdkitVersion or data["levels"]!=list(LEVELS)):
        raise ValueError("Incompatible model release")
    return data


def inputs(smiles,organ,fold,panel,data,method):
    params = release()["models"][organ][str(fold)]
    if method=="structure":
        panel,data = nam.measurement(),{}
    elif method!="measured":
        raise ValueError("Unknown input method")
    obs = measured(organ,panel,data)
    if method=="measured" and not np.isfinite(obs).any():
        raise ValueError("Measurements unavailable")
    bits = fragments(smiles)
    x = vector(descriptors(smiles),bits,obs,params)
    return x,bits,params


@lru_cache(maxsize=6)
def _scored(mode,method):
    if mode not in rev.MODES or method not in ("measured","structure"):
        raise ValueError("Unknown comparison")
    rows = rev.selected(mode) if method=="measured" else rev.cases(mode)
    profiles,panels = oc.release()[1],nam.release()[1]
    out = []
    for row in rows:
        k,s,fold = row["organ"],row["smiles"],row["fold"]
        x,_,params = inputs(s,k,fold,panels.get(s,nam.measurement()),profiles.get(s,{}),method)
        values = scores(x,params)
        r = {f:row[f] for f in ("name","smiles","scaffold","reference","inside","source","url",
                                "organ","fold","baseline","baseline_score")}
        r.update(analysis=mode,method=method,source_ids=row.get("source_ids"))
        if method=="measured":
            masked = x.copy()
            masked[len(DESCRIPTORS)+len(params["bits"]):] = 0.
            masked_score = scores(masked,params)["ensemble"]
            r.update(prior=row["flag"],prior_review=row["review_needed"],prior_hold=row["hold"],
                     prior_reasons=row["reasons"],masked_score=masked_score,masked=int(masked_score>=.5))
        else:
            r.update(prior=row["baseline"],prior_review=bool(row["baseline"] or not row["inside"]),
                     prior_hold=not row["inside"],prior_reasons="" if row["inside"] else "outside")
        for name,v in values.items():
            r[name+"_score"] = v
            r[name] = int(v>=.5)
        r["extrapolated"] = bool(method=="measured" and row.get("bsep_extrapolation"))
        out.append(r)
    return out


def assessed(mode="oof",method="measured",level=90):
    models = release()["models"]
    out = []
    for row in _scored(mode,method):
        cal = models[row["organ"]][str(row["fold"])]["cal"][method]
        v = decision(row["ensemble_score"],cal,level,row["inside"],row["extrapolated"])
        correct = v["labels"] in ("both","positive" if row["reference"] else "negative")
        out.append(dict(row,**v,level=level,covered=correct))
    return out


def _coverage(rows):
    groups = {}
    for r in rows:
        key = (r["organ"],r["scaffold"],r["reference"])
        groups[key] = groups.get(key,True) and r["covered"]
    return dict(n=len(rows),covered=sum(r["covered"] for r in rows),
                rate=sum(r["covered"] for r in rows)/len(rows) if rows else None,
                groups=len(groups),all_covered=sum(groups.values()),
                group_rate=sum(groups.values())/len(groups) if groups else None)


def metrics(rows):
    fields = dict(ARMS,prior="prior",alert="alert")
    m = nam.replay.summarize(rows,policies=fields,score_fields=fields)
    if not rows:
        return m
    if rows[0]["method"]=="measured":
        paired = [dict(r,baseline=r["masked"],baseline_score=r["masked_score"]) for r in rows]
        m["paired"] = nam.replay.summarize(paired,policies=("baseline","ensemble"),
                                            score_fields={"baseline":"baseline_score","ensemble":"ensemble_score"})
    for key in ("prior","alert"):
        for score in ("auroc","average_precision","brier"):
            del m[key][score]
    m["coverage"] = _coverage(rows)
    m["by_class"] = [_coverage([r for r in rows if r["reference"]==i]) for i in (0,1)]
    m["sets"] = {k:sum(r["labels"]==k for r in rows) for k in ("positive","negative","both","empty")}
    m["deferred"] = sum(r["deferred"] for r in rows)
    m["review"] = sum(r["review"] for r in rows)
    m["prior_review"] = sum(r["prior_review"] for r in rows)
    m["prior_deferred"] = sum(r["prior_hold"] for r in rows)
    m["miss_no_review"] = sum(not r["review"] and r["reference"] for r in rows)
    m["prior_miss_no_review"] = sum(not r["prior_review"] and r["reference"] for r in rows)
    m["new_misses"] = sum(r["prior"] and not r["alert"] and r["reference"] for r in rows)
    m["recovered"] = sum(not r["prior"] and r["alert"] and r["reference"] for r in rows)
    m["added_fp"] = sum(not r["prior"] and r["alert"] and not r["reference"] for r in rows)
    m["improved"] = (m["alert"]["fn"]<=m["prior"]["fn"] and m["alert"]["fp"]<=m["prior"]["fp"]
                     and m["review"]<m["prior_review"])
    return m


@lru_cache(maxsize=18)
def report(mode="oof",method="measured",level=90):
    rows = assessed(mode,method,level)
    results = {k:metrics([r for r in rows if r["organ"]==k]) for k in oc.ORGANS}
    queue = review_queue(rows)
    return dict(mode=mode,method=method,level=level,automatic_decision=False,version=SHA,parent=rev.SHA,
                grouped_structures=len(queue),prior_reviews=sum(r["prior_review"] for r in rows),
                prior="v0.29" if method=="measured" else "structure with domain check",
                models=ALGORITHMS,metrics=results,excludes_free_cmax=True,
                sources=dict(rev.report(mode)["sources"],**LINKS))


def atom_effects(smiles,x,bits,params,score):
    """Mask only selected fragment features. Preserve descriptors and observed assays."""
    mol = Chem.MolFromSmiles(smiles)
    atom_bits = [set() for _ in mol.GetAtoms()]
    for j,key in enumerate(params["bits"],start=len(DESCRIPTORS)):
        for center,radius in bits.get(key,()):
            atom_bits[center].add(j)
            for bond in Chem.FindAtomEnvironmentOfRadiusN(mol,radius,center):
                b = mol.GetBondWithIdx(bond)
                atom_bits[b.GetBeginAtomIdx()].add(j)
                atom_bits[b.GetEndAtomIdx()].add(j)
    cache = {():0.}
    results = []
    for indices in atom_bits:
        key = tuple(sorted(indices))
        if key not in cache:
            masked = x.copy()
            idx = list(key)
            masked[idx] = np.clip(-np.asarray(params["mean"])[idx]/np.asarray(params["scale"])[idx],-5.,5.)
            cache[key] = score-scores(masked,params)["ensemble"]
        results.append(cache[key])
    return results


def next_tests(organ,panel,data,ptc=False):
    """Unmet study questions, without inferring completed studies from model scores."""
    if organ=="liver":
        tasks = []
        if panel["ic10"] is None:
            tasks.append("PHH")
        if "bsep" not in data:
            tasks.append("BSEP")
        if panel["panel"][nam.ASSAYS.index("SR-MMP")]!="0":
            tasks.append("mitochondria")
        return tasks or ["liver_review"]
    if organ=="kidney":
        return (["tubule_review"] if ptc else ["HPTC"])+["HO-1"]
    raise ValueError("Unknown organ")


def screen(run,level=90,*,manual=None,blind=False):
    if level not in LEVELS or (manual is not None and blind):
        raise ValueError("Invalid request")
    result = rev.screen(run,manual)
    s = run["structure"]["canonical_smiles"]
    panel,data = (nam.measurement(),{}) if blind else (result["panel"],result["assays"])
    source = "structure" if blind else ("public" if manual is None else "manual")
    output = dict(version=SHA,run_id=result["run_id"],structure_sha256=result["structure_sha256"],
                  level=level,source=source,automatic_decision=False,results=[],held={},excludes_free_cmax=True)
    if manual is not None:
        output["assay_source"] = result["source"]
    stored = {r["organ"]:r for r in result["results"]}
    fresh = nam.engine.predict_structure(nam.engine.parse_structure(smiles=s))
    for row in fresh["endpoints"]:
        k = row["key"]
        if k not in oc.ORGANS:
            continue
        hold = result["held"].get(k)
        if hold and hold!="insufficient":
            output["held"][k] = hold
            continue
        ptc = k=="kidney" and source=="public" and rev.for_structure(s) is not None
        old = stored.get(k)
        if row["reference_match"]["matched"]:
            ref = next(r for r in nam.replay.records()["oof"] if r["organ"]==k and r["smiles"]==s)
            fold,inside = ref["fold"],ref["inside"]
        else:
            if row["reference_match"]["family_matched"] or row["applicability"]["status"]!="inside":
                output["held"][k] = "related_or_outside"
                continue
            fold,inside = "frozen",True
        method = "measured" if old and not blind else "structure"
        x,bits,params = inputs(s,k,fold,panel,data,method)
        values = scores(x,params)
        p = values["ensemble"]
        dec = decision(p,params["cal"][method],level,inside,
                       bool(method=="measured" and old["bsep_extrapolation"]))
        output["results"].append(dict(organ=k,fold=fold,inside=inside,method=method,scores=values,**dec,
                                      tests=next_tests(k,panel,data,ptc),
                                      effects=atom_effects(s,x,bits,params,p),
                                      active_fragments=len(set(params["bits"]).intersection(bits))))
    return output


def review_queue(rows):
    """Preserve every prior organ review. No labels or patient data in worklist."""
    groups = {}
    for r in rows:
        if not r["prior_review"]:
            continue
        s,k = r["smiles"],r["organ"]
        if r["method"]=="measured":
            panel,data = nam.release()[1].get(s,nam.measurement()),oc.release()[1].get(s,{})
            ptc = rev.for_structure(s) is not None
        else:
            panel,data,ptc = nam.measurement(),{},False
        item = groups.setdefault(s,dict(smiles=s,names=[],organs=[],tests=[]))
        if k in item["organs"]:
            raise ValueError("Repeated organ entry")
        item["organs"].append(k)
        if r["name"] not in item["names"]:
            item["names"].append(r["name"])
        item["tests"].extend(next_tests(k,panel,data,ptc))
        item.update({k+"_"+field:r[field] for field in
                     ("prior","prior_hold","prior_reasons","ensemble_score","labels","deferred","level","fold")})
    result = []
    for r in groups.values():
        result.append(dict(r,names=" / ".join(r["names"]),organs="|".join(r["organs"]),
                           tests="|".join(dict.fromkeys(r["tests"]))))
    return sorted(result,key=lambda r:(-len(r["organs"].split("|")),r["names"]))


def export(rows):
    return nam.export([{k:("|".join(map(str,v)) if isinstance(v,list) else v)
                        for k,v in r.items()} for r in rows])
