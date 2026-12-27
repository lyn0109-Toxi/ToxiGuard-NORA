"""Separate public NAM responses from FDA concern classes. No project mutation."""
from __future__ import annotations

import csv
from functools import lru_cache
from hashlib import sha256
import io

import numpy as np
from rdkit import DataStructs, rdBase

from . import graph_network as net, nam_fusion as nam, organ_nams as organ

SHA = "047e2954aee8de941a191f2280e819f370fd4b97434394d55d3953e3e087ccaa"
TASKS = ("liver","kidney","cardiac","neural")
AIDS = {"liver":("1224879","433"),"kidney":("1224871","427"),
        "cardiac":("588834","376"),"neural":("1347398","1347395")}
URLS = {aid:"https://pubchem.ncbi.nlm.nih.gov/bioassay/"+aid for ids in AIDS.values() for aid in ids}
MODES = ("alternate","unseen","primary","fda","matched")
ARMS = ("baseline","graph","ensemble")
SIMILARITY = .35


@lru_cache(maxsize=1)
def release():
    model = nam.replay._checked(nam.ROOT/"graph_nams.json",SHA)
    meta = nam.replay._checked(nam.ROOT/"graph_sources.json",model["source"])
    data = (nam.ROOT/"graph_nams.tsv").read_bytes()
    if (meta["rdkit"]!=rdBase.rdkitVersion or model["rdkit"]!=rdBase.rdkitVersion or
            model["parent"]!=nam.replay.DIGEST or tuple(model["tasks"])!=TASKS or
            set(meta["source"])!=set(URLS) or sha256(data).hexdigest()!=meta["table"]):
        raise ValueError("Incompatible graph benchmark")
    profiles,groups = {},{}
    for r in csv.DictReader(io.StringIO(data.decode()),delimiter="\t"):
        s,g = r["smiles"],r["scaffold"]
        if s in profiles or groups.setdefault(g,r["split"])!=r["split"]:
            raise ValueError("Unexpected scaffold overlap")
        profiles[s] = r
    if len(profiles)!=meta["structures"]:
        raise ValueError("Incomplete assay table")
    return model,meta,profiles


def source(r,k,alt=False):
    aid = AIDS[k][int(alt)]
    value = r.get(aid)
    return dict(aid=aid,call=int(value[0]) if value else None,sids=value[2:] if value else "",url=URLS[aid])


def _predict(smiles):
    model = release()[0]
    fp = net.logistic(net.fingerprints(smiles),model["lr"])
    g = net.predict(net.graphs(smiles),model["gnn"])
    return np.stack((fp,g,(fp+g)/2),axis=2)


@lru_cache(maxsize=1)
def _holdout():
    items = [s for s,r in release()[2].items() if r["split"]!="train"]
    scores = {}
    for i in range(0,len(items),256):
        batch = items[i:i+256]
        scores.update(zip(batch,_predict(batch)))
    return scores


def _make_row(record,values):
    for arm,p in values.items():
        if not 0<=p<=1:
            raise ValueError("Invalid output")
        record[arm+"_score"] = float(p)
        record[arm] = int(p>=.5)
    return record


def is_fda(mode):
    return mode in ("fda","matched")


def _fda(mode,model,profiles):
    held = {(s,k,f):(p,q) for s,k,f,p,q in model["clinical"]}
    rows = nam.replay.records()["oof"]
    if len(rows)!=len(held):
        raise ValueError("Clinical replay count mismatch")
    for row in rows:
        s,k = row["smiles"],row["organ"]
        p,q = held[s,k,row["fold"]]
        obs = source(profiles.get(s,{}),k)
        if mode=="matched" and obs["call"] is None:
            continue
        base = row["baseline_score"]
        data = {key:row[key] for key in ("name","smiles","organ","reference","scaffold","fold","inside",
                                         "source","source_ids","url")}
        data.update(mode=mode,nam_aid=obs["aid"],nam_sids=obs["sids"],nam_call=obs["call"])
        yield _make_row(data,dict(baseline=base,graph=p,fused=q,ensemble=(base+q)/2))


def assessed(mode="alternate"):
    if mode not in MODES:
        raise ValueError("Unknown study")
    model,_,profiles = release()
    if is_fda(mode):
        return list(_fda(mode,model,profiles))
    known = nam.external.known()[2]
    rows = []
    for s,scores in _holdout().items():
        r = profiles[s]
        overlap = r["scaffold"] in known
        if mode=="unseen" and overlap:
            continue
        for i,k in enumerate(TASKS):
            ref = source(r,k,mode!="primary")
            if ref["call"] is None:
                continue
            control = source(r,k)
            data = dict(mode=mode,organ=k,smiles=s,scaffold=r["scaffold"],split=r["split"],
                        fda_scaffold=overlap,reference=ref["call"],aid=ref["aid"],sids=ref["sids"],
                        url=ref["url"],primary_aid=control["aid"],primary_call=control["call"],
                        primary_sids=control["sids"])
            rows.append(_make_row(data,dict(zip(ARMS,scores[i]))))
    return rows


def metrics(rows,clinical):
    arms = ("baseline","graph","fused","ensemble") if clinical else ARMS
    sample = rows if clinical else [dict(r,inside=False) for r in rows]
    m = nam.replay.summarize(sample,policies=arms,score_fields={a:a+"_score" for a in arms})
    if not clinical:
        m.pop("inside")
        paired = [r for r in rows if r["primary_call"] is not None]
        m["paired"] = len(paired)
        m["concordant"] = sum(r["primary_call"]==r["reference"] for r in paired)
        m["overlap_fda"] = sum(r["fda_scaffold"] for r in rows)
    else:
        m["matched"] = sum(r["nam_call"] is not None for r in rows)
    for arm in arms:
        a,b = m["baseline"],m[arm]
        ci = b["balanced_accuracy_delta_ci"]
        b["improved"] = bool(b["fp"]<a["fp"] and b["fn"]<a["fn"] and ci and ci[0]>0)
        b["new_misses"] = sum(r["reference"] and r["baseline"] and not r[arm] for r in rows)
        b["recovered"] = sum(r["reference"] and not r["baseline"] and r[arm] for r in rows)
    return m


@lru_cache(maxsize=5)
def report(mode="alternate"):
    rows = assessed(mode)
    clinical = is_fda(mode)
    meta,profiles = release()[1:]
    pairs = {k:metrics([r for r in rows if r["organ"]==k],clinical) for k in (TASKS[:3] if clinical else TASKS)}
    train = [r for r in profiles.values() if r["split"]=="train" and any(r[a] for a,_ in AIDS.values())]
    return dict(mode=mode,version=SHA,reference="FDA" if clinical else "PubChem",
                cutoff=.5,automatic_decision=False,clinical_validation=False,
                n=len(rows),structures=len({r["smiles"] for r in rows}),metrics=pairs,
                nam_training_structures=len(train),
                nam_training={k:sum(bool(r[ids[0]]) for r in train) for k,ids in AIDS.items()},
                nam_sources=URLS,organ_sources={v[0]:v[1] for v in nam.replay.SOURCES.values()},
                assay_table=meta)


@lru_cache(maxsize=1)
def _domain():
    train = [r for r in release()[2].values() if r["split"]=="train" and any(r[a] for a,_ in AIDS.values())]
    bits = [(r,nam.fingerprint(r["smiles"])) for r in train]
    return {r["scaffold"] for r in train},{k:[fp for r,fp in bits if r[a]] for k,(a,_) in AIDS.items()}


def screen(run):
    checked = nam.screen(run)
    s = checked["smiles"]
    if not organ.supported(s):
        raise ValueError("Unsupported structure")
    group = nam.external.identity(s)[2]
    domains,refs = _domain()
    known = group in domains
    profile = release()[2].get(s,{})
    result = dict(version=SHA,run_id=checked["run_id"],structure_sha256=checked["structure_sha256"],
                  training_scaffold=known,similarity_floor=SIMILARITY,threshold=.5,
                  automatic_decision=False,clinical_validation=False,results=[])
    values = None if known else _predict([s])[0]
    bits = nam.fingerprint(s)
    for i,k in enumerate(TASKS):
        first,second = source(profile,k),source(profile,k,True)
        sim = max(DataStructs.BulkTanimotoSimilarity(bits,refs[k]))
        scores = {} if known else {a:float(v) for a,v in zip(ARMS,values[i])}
        discordant = (first["call"] is not None and second["call"] is not None and first["call"]!=second["call"])
        conflict = bool(scores and first["call"] is not None and int(scores["ensemble"]>=.5)!=first["call"])
        result["results"].append(dict(organ=k,primary=first,alternate=second,scores=scores,
                                      nearest=sim,discordant=discordant,prediction_conflict=conflict,
                                      deferred=bool(known or sim<SIMILARITY or discordant or conflict)))
    return result
