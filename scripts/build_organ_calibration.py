"""Offline rebuild of the liver/renal benchmark from pinned assay inputs."""
from collections import Counter, defaultdict
import csv
from functools import lru_cache
from hashlib import sha256
import json
import math
from pathlib import Path
import sys

import numpy as np
import openpyxl
from rdkit import rdBase
from scipy.optimize import minimize
from threadpoolctl import threadpool_limits

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nora import nam_fusion as nam
from scripts.build_nam_fusion import (canonical, descriptors, audit_split, fit,
                                      base_predictions, sklearn_version, SEED)
from scripts.build_exposure_validation import exact, positive, rows, PINS

INPUTS = {
    "1224870.csv": "0f71a1af3a1cde0d0c24bad80c8d99123161158ed88b517e419ffd9023846ef3",
    "1224874.csv": "ce516a2ced9a51a59f895a7801681c6383dea6f31c8ab0c1392473091dcb6618",
    "spd4.xlsx": PINS["spd4.xlsx"],
}


def viability(row):
    phenotypes = {v for k,v in row.items() if k.startswith("Phenotype-Replicate_") and v}
    outcome = row["PUBCHEM_ACTIVITY_OUTCOME"]
    if outcome == "Active" and phenotypes == {"Cytotoxic"}:
        return 1
    if outcome == "Inactive" and phenotypes == {"Inactive"}:
        return 0
    return None


def measurements(folder, workbook):
    for key, digest in INPUTS.items():
        if sha256((workbook if key.endswith(".xlsx") else folder/key).read_bytes()).hexdigest() != digest:
            raise ValueError("Input mismatch " + key)
    audit, profiles = {}, defaultdict(dict)
    normalize = lru_cache(None)(canonical)
    for aid, name in ((1224870,"hepg2"),(1224874,"hek293")):
        counts, data = Counter(), defaultdict(list)
        with (folder / f"{aid}.csv").open(encoding="utf-8-sig") as stream:
            for r in csv.DictReader(stream):
                if not r["PUBCHEM_RESULT_TAG"].isdigit():
                    continue
                counts["records"] += 1
                raw = r["PUBCHEM_EXT_DATASOURCE_SMILES"]
                s = normalize(raw) if raw and "." not in raw else None
                if not s:
                    counts["structure_excluded"] += 1
                    continue
                call = viability(r)
                if call is None:
                    counts["unresolved"] += 1
                    continue
                data[s].append((call, r["PUBCHEM_SID"]))
        for s, hits in data.items():
            if len({v for v,_ in hits}) > 1:
                counts["conflicting_structures"] += 1
                continue
            call = hits[0][0]
            counts["cytotoxic" if call else "inactive"] += 1
            profiles[s][name] = call
            profiles[s][name+"_sid"] = "|".join(sid for _,sid in hits)
        audit[name] = dict(counts)
        print(name,counts,flush=True)
    book = openpyxl.load_workbook(workbook,read_only=True,data_only=True)
    index, counts = {}, Counter()
    for i,h in rows(book,"S Data 2",4):
        if h[0] in index:
            raise ValueError("Duplicate DrugCentral key")
        s = None if h[2] or h[16] else exact(h[4],h[3])
        index[h[0]] = s,h[3]
        if s and h[13]=="=" and positive(h[15]) and positive(h[11]) and h[15]<=h[11]:
            if "free" in profiles[s]:
                raise ValueError("Ambiguous Cmax")
            profiles[s].update(free=h[15], free_row=i)
            counts["free"] += 1
    for i,r in rows(book,"S Data 1",4):
        if r[4]!=31149:
            continue
        counts["bsep_records"] += 1
        s,key = index[r[0]]
        if not (s and r[27] is True and r[2]=="exact" and r[3]==key and r[28]==r[0]
                and positive(r[8]) and (r[7]=="=" or (r[7]==">" and r[8]>=100))):
            continue
        if "bsep" in profiles[s]:
            raise ValueError("Ambiguous BSEP")
        profiles[s].update(bsep=r[8], qualifier=r[7], bsep_row=i)
        counts["bsep_"+r[7]] += 1
    book.close()
    audit["spd"] = dict(counts)
    audit["profiles"] = len(profiles)
    print(audit,flush=True)
    return profiles, audit


def write_profiles(folder, workbook, output):
    profiles, audit = measurements(folder, workbook)
    fields = ("hepg2","hepg2_sid","hek293","hek293_sid","bsep","qualifier","bsep_row","free","free_row","smiles")
    lines = ["\t".join(fields)]
    for s,m in sorted(profiles.items()):
        lines.append("\t".join([str(m.get(k,"")) for k in fields[:-1]]+[s]))
    raw = ("\n".join(lines)+"\n").encode()
    (output/"organ_assays.tsv").write_bytes(raw)
    return profiles, audit, sha256(raw).hexdigest()


def calibrate(z,y):
    """Penalised monotone logistic recalibration toward the identity."""
    if len(y)<20 or min(y.sum(),len(y)-y.sum())<5:
        return 1.,0.
    def loss(ab):
        a,b = ab
        logits = a*z+b
        return (np.logaddexp(0,logits)-y*logits).sum()+2.5*((a-1)**2+b*b)
    result = minimize(loss,[1.,0.],bounds=[(.25,4),(-4,4)],method="L-BFGS-B")
    if not result.success:
        raise ValueError(result.message)
    return result.x.tolist()


def train(organ, profiles):
    from nora import organ_calibration as oc
    model = nam.engine._load_model(organ)[0]
    refs = model["reference_identities"]
    records = [r for r in nam.replay.records()["oof"] if r["organ"]==organ]
    fixed = [r for r in nam.replay.records()["frozen"] if r["organ"]==organ]
    if [r["canonical_smiles"] for r in refs]!=[r["smiles"] for r in records]:
        raise ValueError("Reference order mismatch")
    x = np.stack([nam.engine.fingerprint_bits(r["smiles"]) for r in records])
    d = np.stack([descriptors(r["smiles"]) for r in records])
    groups = np.array([r["scaffold"] for r in records])
    y = np.array([r["reference"] for r in records])
    panels = nam.release()[1]
    assays = [oc.features(organ,panels.get(s,nam.measurement()),profiles.get(s,{}))
              for s in (r["smiles"] for r in records)]
    valid = np.array([item is not None for item in assays])
    results = {}
    for fold in (1,2,3,4,5,"frozen"):
        frozen = fold=="frozen"
        tr = np.array([i for i,r in enumerate(records) if nam.training(r,fold)])
        test = np.array([i for i,r in enumerate(records) if
                         (r["original_partition"]=="test" if frozen else r["fold"]==fold)])
        cal = np.setdiff1d(np.arange(len(records)),np.r_[tr,test])
        audit_split(refs,tr,cal,test)
        pred = base_predictions(x,y,groups,tr,cal,test,model["weights"] if frozen else None)
        check = fixed if frozen else [records[i] for i in test]
        if not np.allclose(pred[len(cal):],[r["baseline_score"] for r in check],atol=1e-10,rtol=0):
            raise ValueError("Different structure replay")
        idx = tr[valid[tr]]
        matrix = np.stack([assays[i] for i in idx])
        params = fit(d[idx],matrix,y[idx])
        use = cal[valid[cal]]
        z = np.array([oc.logits(base,assays[i],params)[1]
                      for base,i in zip(pred[:len(cal)][valid[cal]],use)])
        a,b = calibrate(z,y[use])
        if organ=="liver":
            params["bsep_max_feature"] = float(np.nanmax(matrix[:,-2]))
        params.update(slope=a,intercept=b,cal_n=len(use),cal_positive=int(y[use].sum()),
                      test_n=int(valid[test].sum()),free_log_range=[float(fn(matrix[:,-1]))
                      for fn in (np.nanmin,np.nanmax)])
        results[str(fold)] = params
        print(organ, fold, len(idx),len(use),params["test_n"],a,b,flush=True)
    return results


def build(folder, workbook, output):
    from nora.organ_calibration import ORGANS
    output.mkdir(exist_ok=True,parents=True)
    with rdBase.BlockLogs(), threadpool_limits(1):
        profiles,audit,digest = write_profiles(folder,workbook,output)
        models = {k:train(k,profiles) for k in ORGANS}
    payload = dict(parent=nam.SHA,inputs=INPUTS,profiles_sha256=digest,audit=audit,models=models,
                   rdkit=rdBase.rdkitVersion,sklearn=sklearn_version,seed=SEED)
    raw = (json.dumps(payload,indent=1,allow_nan=False)+"\n").encode()
    (output/"organ_calibration.json").write_bytes(raw)
    print(sha256(raw).hexdigest())


if __name__=="__main__":
    build(*map(Path,sys.argv[1:]))
