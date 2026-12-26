"""Prepare read-only external comparators and exposure evidence. No training or HTTP."""
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
import math
from pathlib import Path
import sys

import openpyxl
from rdkit import rdBase

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nora import organ_nams as org
from nora.linked_evidence import SOURCE_HASH
from scripts.build_nam_fusion import canonical, MAP, IC

BASE = Path("validation_reports/exposure26/raw")
LIVER = Path("validation_reports/nme23/raw")
PINS = {
    "med_file.csv":"e7ae3476c4c3eaad5ec4b4fefbd2cd00e1f5e84897bbb31b229e0861f3ea8922",
    "mmc2.xlsx":"bcdbe03e221c959d2f9079acc82b3844dbb7c5e803ce0e49f0996837be295c40",
    "mmc3.xlsx":"f8affa1143097c77fe928ea8b96144c9aa2d3129c1be92bee866799992a5543e",
    "mmc4.xlsx":"d6e29d1e6f9a6551f1b77df6bc388ed5c8ea1406dee7635c09335254bb68f37b",
    "spd4.xlsx":"6b7681c4cc51670740ca8a20a6317927e47fe3672ae768b5ac4ab2512f06c640",
}
OMIT = {"arsenic", "quininesulfate", "diphenhydramin", "chlorphenamine",
        "maraviroc", "eltrombopag", "dolasetron"}
ALIASES = { "ajmaline":6100671, "chlorpheniramine":2725, "ibuprofen":3672, "s-oxybutynin":206530 }


def rows(book, tab=0, first=2):
    ws = book.worksheets[tab] if isinstance(tab,int) else book[tab]
    return enumerate(ws.iter_rows(min_row=first,values_only=True),first)


def excel(filename):
    return openpyxl.load_workbook(BASE/filename, read_only=True, data_only=True)


def positive(v):
    return type(v) in (int,float) and math.isfinite(v) and v > 0


def key(value):
    return value.strip().lower()


def identities(names):
    found = {}
    digest = sha256()
    for name in sorted(names-OMIT):
        raw = (BASE/(name+".json")).read_bytes()
        digest.update(name.encode()+b"\0"+raw)
        (hit,) = json.loads(raw)["PropertyTable"]["Properties"]
        if key(hit["Title"]) != name and hit["CID"] != ALIASES.get(name):
            raise ValueError(name)
        smiles = canonical(hit["SMILES"])
        if not smiles or "." in hit["SMILES"]:
            continue
        if org.nam.Chem.MolToInchiKey(org.nam.Chem.MolFromSmiles(smiles)) == hit["InChIKey"]:
            found[name] = [hit["CID"], smiles]
    if digest.hexdigest() != "1ded976e955f699e7b9c27a4bd3a3977c866a0738fea7416644f901fc1d70617":
        raise ValueError("Changed PubChem identity responses")
    return found, digest.hexdigest()


def references():
    with (BASE/"med_file.csv").open() as stream:
        classes = [[i,key(r["Medication"]),int(r["Class"])] for i,r in
                   enumerate(csv.DictReader(stream,delimiter=";"),2)]
    signals, numeric = [], {}
    for i,r in rows(excel("mmc2.xlsx"),first=4):
        name = key(r[0])
        if r[2] == "NA":
            label = None
        else:
            if not math.isfinite(r[2]) or r[2]<0:
                raise ValueError(name)
            label = numeric[name] = int(r[2]>2)
        signals.append([i,name,label])
    names = {r[1] for r in classes+signals}
    ids, digest = identities(names)
    return dict(tdp=classes,signal=signals), ids, digest, numeric


def published_check(signals):
    # Read only two study-level columns. Retain aggregate comparisons only.
    ratios = defaultdict(set)
    for _,r in rows(excel("mmc3.xlsx")):
        if r[7] and positive(r[12]):
            ratios[key(r[7])].add(r[12])
    out = Counter()
    for _,r in rows(excel("mmc4.xlsx")):
        if r[10] is None:
            continue
        name = key(r[1])
        name = {"cilostazole":"cilostazol","dl-sotalol":"sotalol"}.get(name,name)
        out["sources"] += 1
        if str(r[10]).endswith("*"):
            out["max_tested"] += 1
            continue
        if not positive(r[10]) or not positive(r[11]) or len(ratios[name]) != 1:
            out["unverified"] += 1
            continue
        value, = ratios[name]
        if not math.isclose(value,r[10]/r[11],rel_tol=.01):
            out["inconsistent"] += 1
            continue
        out["verified"] += 1
        if name in signals:
            out["below" if value<30 else "other"] += 1
            out["below_signal" if value<30 else "other_signal"] += signals[name]
    return out


def cardiac():
    """One representative curve summary per exact substance, no parent substitution."""
    book = excel("spd4.xlsx")
    index = {r[0]:(i,r) for i,r in rows(book,"S Data 2",4)}
    counts = Counter()
    entries = []
    mismatch = set()
    for i,r in rows(book,"S Data 1",4):
        if r[4] != 3081:
            continue
        counts["assay_rows"] += 1
        j,h = index[r[0]]
        if r[2] != "exact" or r[3] != h[3] or r[27] is not True:
            counts["not_exact_representative"] += 1
            mismatch.add(r[0])
            continue
        if (h[2] or h[16] or r[28]!=r[0] or h[13]!="=" or not positive(h[15])
                or not positive(h[11]) or h[15]>h[11]):
            counts["exposure_unconfirmed"] += 1
            continue
        if any(not positive(a) or not math.isclose(a,b,rel_tol=1e-5) for a,b in
               ((r[22],h[11]),(r[23],h[15]))):
            counts["inconsistent"] += 1
            continue
        s = exact(h[4],h[3])
        if not s:
            counts["structure_unconfirmed"] += 1
            continue
        if r[7] not in ("=",">") or not positive(r[8]):
            raise ValueError(i)
        ratio = None
        if r[7]=="=" and positive(r[25]) and math.isclose(r[25],r[8]/r[23],rel_tol=1e-5):
            ratio = r[25]
        entries.append([s,h[1],r[0],i,j,r[7],r[8],r[23],ratio])
    by_structure = Counter(x[0] for x in entries)
    counts["duplicate"] = sum(n for n in by_structure.values() if n>1)
    entries = [x for x in entries if by_structure[x[0]]==1]
    counts["verified"] = sum(x[-1] is not None for x in entries)
    counts["lower_bound"] = sum(x[5]==">" for x in entries)
    counts["ratio_unconfirmed"] = len(entries)-counts["verified"]-counts["lower_bound"]
    # No assay or exposure numbers for non-exact matches.
    blocked = {}
    for ident in sorted(mismatch):
        j,h = index[ident]
        s = exact(h[4],h[3])
        if s and s not in by_structure:
            blocked[s] = [h[1],ident,j]
    return entries, counts, blocked


def exact(smiles,inchikey):
    if not smiles or "." in smiles:
        return None
    s = canonical(smiles)
    if s and org.nam.Chem.MolToInchiKey(org.nam.Chem.MolFromSmiles(s)) == inchikey:
        return s
    return None


def liver():
    def read(filename):
        with (LIVER/filename).open(encoding="utf-8-sig") as stream:
            return list(enumerate(csv.DictReader(stream),2))
    names = defaultdict(list)
    for i,r in read(MAP):
        names[key(r["compound_name"])].append((i,r["smiles"]))
    ic = {key(r["Compound"]):(i,float(r["IC10_uM"])) for i,r in read(IC) if r["IC10_uM"]}
    entries = []
    for j,r in read("compound_Cmax_values.csv"):
        name = key(r["LIBRARY CMPDS"])
        if len(names[name])!=1 or not r["Cmax_median"]:
            continue
        (k,original), = names[name]
        s = canonical(original)
        if not s or "." in original:
            continue
        total = float(r["Cmax_median"])
        i,v = ic.get(name,(None,None))
        if not positive(total) or (v is not None and not positive(v)):
            continue
        entries.append([s,r["LIBRARY CMPDS"],k,i,j,v,total])
    unique = Counter(r[0] for r in entries)
    return [r for r in entries if unique[r[0]]==1]


def main():
    for root,pins in ((BASE,PINS),(LIVER,SOURCE_HASH)):
        for name,digest in pins.items():
            if sha256((root/name).read_bytes()).hexdigest()!=digest:
                raise ValueError(name)
    with rdBase.BlockLogs():
        labels,ids,digest,signals = references()
        entries,audit,blocked = cardiac()
        hepatic = liver()
        checks = published_check(signals)
    result = dict(upstream=org.SHA,inputs={**PINS,**SOURCE_HASH,"pubchem":digest},labels=labels,
                  ids=ids,cardiac=entries,liver=hepatic,blocked=blocked,assay_audit=audit,check=checks)
    raw = (json.dumps(result,sort_keys=True,ensure_ascii=False,allow_nan=False,indent=None,
                      separators=(",",":"))+"\n").encode()
    print(audit,checks,len(ids),len(hepatic),len(blocked),len(raw),sha256(raw).hexdigest())
    (org.nam.ROOT/"exposure_validation.json").write_bytes(raw)


if __name__=="__main__":
    main()
