"""Frozen structure-only external comparisons and read-only exposure evidence."""
from collections import Counter
from functools import lru_cache
import math

import numpy as np
from sklearn.metrics import roc_auc_score

from . import organ_nams as org, nam_fusion as nam, __version__
from .linked_evidence import STUDY

SHA = "04313e6f305ae72f98d485637f51c12576d9f3cd86f1c633ec5513bdf727274d"
SOURCES = {"tdp":"https://zenodo.org/records/8058964",
           "signal":"https://doi.org/10.1016/j.xcrm.2020.100076",
           "cardiac":"https://doi.org/10.1038/s41467-023-40064-9", "liver":STUDY}
ARMS = ("tdp","signal")


@lru_cache(maxsize=1)
def release():
    data = nam.replay._checked(nam.ROOT/"exposure_validation.json",SHA)
    if data["upstream"] != org.SHA:
        raise ValueError("Different reference model")
    org.release()
    return data


@lru_cache(maxsize=1)
def profiles():
    data = release()
    results = {}
    for s,name,ident,i,j,q,v,c,m in data["cardiac"]:
        if m is not None and (q!="=" or not math.isclose(v/c,m,rel_tol=1e-5)):
            raise ValueError("Inconsistent publication ratio")
        results[s] = dict(cardiac=dict(name=name,drugcentral=ident,assay_row=i,exposure_row=j,
                                      qualifier=q,ic50_uM=v,free_cmax_uM=c,published_ratio=m,
                                      status="verified" if m else "bound" if q==">" else "unconfirmed"))
    for s,(name,ident,j) in data["blocked"].items():
        results[s] = dict(cardiac=dict(name=name,drugcentral=ident,exposure_row=j,status="identity_hold"))
    for s,name,k,i,j,v,c in data["liver"]:
        results.setdefault(s,{})["liver"] = dict(name=name,identity_row=k,assay_row=i,exposure_row=j,
                                                ic10_uM=v,total_cmax_median_uM=c,
                                                status="different_basis" if v else "no_ic10")
    return results


def evidence(smiles):
    m = profiles().get(smiles,{})
    flag = (m.get("cardiac",{}).get("free_cmax_uM",0) >
            m.get("liver",{}).get("total_cmax_median_uM",math.inf))
    return dict(software=__version__,release_sha256=SHA,sources=SOURCES,smiles=smiles,
                measurements=m,free_above_other_source_total=flag,research_only=True,automatic_decision=False,
                limitation="Binding inhibition is distinct from ion current. Assay free fraction unconfirmed. "
                           "Source ratios only. No safe dose, clinical probability or R0-R5 change.")


def screen(run):
    # Includes stale manifest, tamper, multicomponent and project checks.
    public = nam.screen(run)
    return dict(evidence(public["smiles"]),structure_sha256=public["structure_sha256"])


def frozen_score(smiles):
    params = org.study("cardiac")["models"]["all_data"]
    x = org.chemistry(smiles)
    inside = bool(((x>=params["low"][:4]) & (x<=params["high"][:4])).all())
    z = (x - np.asarray(params["mean"][:4])) / params["scale"][:4]
    m = params["structure"]
    logit = float(z @ m["beta"] + m["bias"])
    if not math.isfinite(logit):
        raise ValueError("Invalid score")
    return nam.engine._sigmoid(logit),inside


@lru_cache(maxsize=2)
def excluded_ids(strict):
    fields = ("smiles","family","scaffold")
    panel = list(org.study("cardiac")["rows"])
    if strict:
        panel += [r for r in org.study("kidney")["rows"] if not r["excluded"]]
        panel += nam.external.release()[0]["cases"]
    return tuple({r[k] for r in panel} | (nam.external.known()[i] if strict else set())
                 for i,k in enumerate(fields))


@lru_cache(maxsize=1)
def identities():
    valid = {}
    for name,(cid,s) in release()["ids"].items():
        try:
            if org.supported(s):
                valid[name] = nam.external.identity(s)
        except (ValueError,RuntimeError):
            continue
    return valid


@lru_cache(maxsize=4)
def audited(arm,strict=False):
    data = release()
    source = data["labels"][arm]
    ids = identities()
    repeats = Counter(ids[name][1] for _,name,_ in source if name in ids)
    out = []
    for i,name,value in source:
        y = (1 if value==1 else 0 if value==4 else None) if arm=="tdp" else value
        r = dict(source=arm,source_row=i,name=name,reference=y,
                 tdp_class=value if arm=="tdp" else None,strict=strict,
                 cid=data["ids"].get(name,[None])[0],excluded="")
        out.append(r)
        if y is None:
            r["excluded"] = "ambiguous_class" if arm=="tdp" else "missing_signal"
        elif name not in ids:
            r["excluded"] = "unsupported" if name in data["ids"] else "unconfirmed_identity"
        else:
            s,f,g = ids[name]
            r.update(smiles=s,family=f,scaffold=g)
            if repeats[f]>1:
                r["excluded"] = "duplicate_family"
            else:
                for v,known,reason in zip(ids[name],excluded_ids(strict),("structure","family","scaffold")):
                    if v in known:
                        r["excluded"] = "prior_"+reason
                        break
            if not r["excluded"]:
                score,inside = frozen_score(s)
                r.update(baseline_score=score,baseline=int(score>=.5),inside=inside)
                m = profiles().get(s,{}).get("cardiac",{})
                if m.get("status")=="verified":
                    r.update(ic50_uM=m["ic50_uM"],free_cmax_uM=m["free_cmax_uM"],
                             published_ratio=m["published_ratio"],assay_row=m["assay_row"])
    return out


def eligible(arm,strict):
    return [r for r in audited(arm,strict) if not r["excluded"]]


def _paired_intervals(subset):
    # AUC is the weighted fraction of concordant positive-negative pairs, ties count half.
    groups,idx = np.unique([r["scaffold"] for r in subset],return_inverse=True)
    if len(groups)<10:
        return {}
    y = np.array([r["reference"] for r in subset],dtype=bool)
    n = len(groups)
    w = np.random.default_rng(20261226).multinomial(n,np.full(n,1/n),size=1000)[:,idx]
    denom = w[:,y].sum(1)*w[:,~y].sum(1)
    good = denom>0
    if good.sum()<900:
        return {}
    def sample(key,sign):
        s = sign*np.array([r[key] for r in subset])
        delta = s[y,None]-s[None,~y]
        rank = (delta>0)+.5*(delta==0)
        return ((w[:,y] @ rank)*w[:,~y]).sum(1)[good]/denom[good]
    base = sample("baseline_score",1)
    ratio = sample("published_ratio",-1)
    return {k:np.quantile(v,[.025,.975]).tolist() for k,v in
            (("ratio",ratio),("ratio_minus_structure",ratio-base))}


def paired(rows):
    subset = [r for r in rows if "published_ratio" in r]
    y = [r["reference"] for r in subset]
    scores = {}
    for k,direction in (("baseline_score",1),("ic50_uM",-1),("published_ratio",-1)):
        scores[k] = float(roc_auc_score(y,[direction*r[k] for r in subset])) if len(set(y))==2 else None
    return dict(n=len(y),positive=sum(y),auroc=scores,ci95=_paired_intervals(subset))


@lru_cache(maxsize=2)
def receipt(strict=False):
    data = release()
    metrics = {}
    groups = []
    for arm in ARMS:
        rows = eligible(arm,strict)
        groups.append({r["family"] for r in rows})
        stats = nam.replay.summarize(rows,policies=("baseline",))
        if rows:
            for k in ("balanced_accuracy_delta_ci","accuracy_delta_ci"):
                stats["baseline"].pop(k)
        stats.update(source_n=len(data["labels"][arm]),paired=paired(rows),
                     exclusions=dict(Counter(r["excluded"] for r in audited(arm,strict) if r["excluded"])))
        metrics[arm] = stats
    return dict(software=__version__,model_sha256=org.SHA,data_sha256=SHA,inputs=data["inputs"],
                sources=SOURCES,threshold=.5,strict=strict,shared_families=len(groups[0]&groups[1]),
                metrics=metrics,assay_audit=data["assay_audit"],davies_check=data["check"],
                endpoints=dict(tdp="Known vs lack of evidence",signal="EB05 > 2 vs <= 2, TdP"),
                model="CiPA structure-only comparator, frozen v0.25",research_only=True,
                automatic_decision=False,pooled=False,
                notes="Exploratory concordance only. No clinical negatives inferred. "
                      "Paired AUROCs rank low binding IC50 and low published ratio higher.")
