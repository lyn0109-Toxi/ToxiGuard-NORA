"""Offline assay preparation. Raw data are publicly archived by the study authors."""
from collections import Counter, defaultdict
import csv
from functools import lru_cache
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import median
import sys

import openpyxl
from rdkit import rdBase

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nora import nam_fusion as nam
from scripts.build_exposure_validation import rows, positive, exact, PINS
from scripts.build_organ_calibration import viability
from scripts.build_nam_fusion import canonical

PINS33 = {
    "1224867.csv":"e9ff00d7c7383de25a93c74102f33c94eb68d01654ee953fa17762995f69a43d",
    "1224886.csv":"2410048df3fc1bacca6dc8475d7277fb598b1d3cde0b61ee5472f733aae20968",
    "proctor.xlsx":"81f5aa60c96c842df4c75a49c9570886702d461bf66955f68184269f19ee1956",
    "spd4.xlsx":PINS["spd4.xlsx"],
}


def cells(folder, profiles, audit):
    normalize = lru_cache(None)(canonical)
    for aid,k in (("1224867","liver"), ("1224886","kidney")):
        hits, c = defaultdict(list), Counter()
        with (folder/(aid+".csv")).open(encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for r in reader:
                tag = r["PUBCHEM_RESULT_TAG"]
                if tag == "RESULT_UNIT" and r["Potency-Replicate_1"] != "MICROMOLAR":
                    raise ValueError("Unexpected assay unit")
                if not tag.isdigit():
                    continue
                c["records"] += 1
                raw = r["PUBCHEM_EXT_DATASOURCE_SMILES"]
                s = normalize(raw) if raw and "." not in raw else None
                call = viability(r)
                if not s or call is None:
                    c["unresolved"] += 1
                    continue
                # Preserve a negative call without inventing an AC50.
                values = [float(v) for field,v in r.items()
                          if field.startswith("Potency-Replicate_") and v and call and
                          r[field.replace("Potency","Phenotype")] == "Cytotoxic"]
                if not all(positive(v) for v in values):
                    raise ValueError("Invalid AC50")
                hits[s].append((call,r["PUBCHEM_SID"],values))
        for s, entries in hits.items():
            if len({v[0] for v in entries}) > 1:
                c["conflict"] += 1
                continue
            x = [a for _,_,vals in entries for a in vals]
            profiles[s][k] = [entries[0][0],median(x) if x else None,"|".join(v[1] for v in entries)]
            c["included"] += 1
            c["potency"] += bool(x)
        audit[aid] = dict(c)
        print(aid,c,flush=True)


def channels(path, profiles, audit):
    book = openpyxl.load_workbook(path,read_only=True,data_only=True)
    index = {}
    for i,h in rows(book,"S Data 2",4):
        if h[0] in index:
            raise ValueError("Duplicate identifier")
        if not h[2] and not h[16] and h[13]=="=" and positive(h[15]) and positive(h[11]) and h[15]<=h[11]:
            index[h[0]] = (i,h,exact(h[4],h[3]))
    counts = {3187:Counter(),3188:Counter()}
    for j,r in rows(book,"S Data 1",4):
        aid = r[4]
        if aid not in counts:
            continue
        c = counts[aid]
        c["rows"] += 1
        if r[0] not in index:
            continue
        i,h,s = index[r[0]]
        if not (s and r[2]=="exact" and r[3]==h[3] and r[27] is True and r[28]==r[0]
                and r[7] in ("=",">") and positive(r[8])
                and all(positive(r[a]) and math.isclose(r[a], h[b], rel_tol=1e-5)
                        for a,b in ((22,11),(23,15)))):
            continue
        if str(aid) in profiles[s]:
            raise ValueError("Ambiguous assay")
        profiles[s][str(aid)] = [r[7], r[8], h[15], i, j]
        c[r[7]] += 1
    book.close()
    audit.update({str(a):dict(c) for a,c in counts.items()})


def comparator(cell):
    for mark in "<>~":
        if cell.number_format.startswith('"'+mark+'"'):
            return mark
    if cell.number_format not in ("General","0.0","0.00"):
        raise ValueError("Unknown qualification")
    return "="


def microtissues(path):
    book = openpyxl.load_workbook(path,read_only=True,data_only=True)
    sheets = [list(book[tab].iter_rows(min_row=9,max_row=118))
              for tab in ("S2 PHH Data","S3 hLiMT data")]
    # Restrict optional name links to the single-component, exact-name PubChem release.
    ids = defaultdict(set)
    _, manifest = nam.replay.bundle()
    raw = nam.replay._checked(nam.engine.MODEL_DIR/"source_records.json",manifest["source_records_sha256"])
    for r in raw["records"]:
        if r["identity_match"].startswith("PubChem complete-name unique CID"):
            s = exact(r["canonical_smiles"], r["pubchem_inchikey"])
            if s:
                ids[r["compound_name"].strip().casefold()].add((s,r["pubchem_cid"]))
    output = []
    for i,(a,b) in enumerate(zip(*sheets,strict=True),9):
        if any(a[k].value!=b[k].value for k in (0,1,2)) or a[2].value not in ("P","N"):
            raise ValueError("Study mismatch")
        name = a[0].value.strip()
        options = ids.get(name.casefold(),set())
        s,cid = next(iter(options)) if len(options)==1 else (None,None)
        row = dict(row=i, name=name, smiles=s, cid=cid, reference=int(a[2].value=="P"))
        for key,entry in zip(("phh","tissue"),(a,b)):
            c,v,m = (float(entry[j].value) for j in (3,4,5))
            if not all(map(positive,(c,v,m))):
                raise ValueError("Nonpositive study value")
            q, mq = comparator(entry[4]),comparator(entry[5])
            row[key] = dict(cmax=c,ic50=v,q=q,published=m,margin_q=mq,
                            consistent=(math.isclose(v/c,m,rel_tol=.05) and
                                        (q==mq or (q=="~" and mq=="="))))
        output.append(row)
    book.close()
    if len(output)!=110 or len({r["name"] for r in output})!=110:
        raise ValueError("Expected complete panel")
    return output


def prepare(folder, spd, target):
    for f,h in PINS33.items():
        path = spd if f=="spd4.xlsx" else folder/f
        if sha256(path.read_bytes()).hexdigest()!=h:
            raise ValueError("Changed input "+f)
    audit, profiles = {}, defaultdict(dict)
    with rdBase.BlockLogs():
        cells(folder,profiles,audit)
        channels(spd,profiles,audit)
        study = microtissues(folder/"proctor.xlsx")
    audit.update(structures=len(profiles),linked=sum(bool(r["smiles"]) for r in study))
    data = dict(audit=audit,inputs=PINS33,rdkit=rdBase.rdkitVersion,
                replay=nam.replay.DIGEST,study=study,profiles=profiles)
    target.write_text(json.dumps(data,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n")
    print(audit,sha256(target.read_bytes()).hexdigest())


if __name__=="__main__":
    prepare(*map(Path,sys.argv[1:]))
