"""Normalize eight pinned public BioAssays offline. No remote calls or clinical labels."""
from collections import Counter, defaultdict
import csv
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import sys

from rdkit import rdBase

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from nora import nam_fusion as nam, organ_nams as organ
from scripts.build_nam_fusion import canonical

PINS = {
    1224879:"fa4e69648ab5505f28f96175c1b236adb241b253d5eb9a521b70a3d8450290b7",
    1224871:"b8662a4beb3939bb0269b857f182c42701d4c0afd85523c60229ea6011f7fd9b",
    588834:"a051aa1dcb33a160895bf70133beea6f51de9562be5f0ef156780e27fded7707",
    1347398:"bfe993a4ccf4c5b062a149200b15c7d124bff0d547bc7f4c21575ef3b39e9180",
    433:"019a6438d9966e7df52796cd52d0d50f0507a99a6694a7be5af1e1ba4a41ca47",
    427:"6e9d852a5b4843df73892cf41684c11d614092ebb350890593d986625d9a5483",
    376:"af056d2875f944b4fafe95f8d3c5bbe232cbd431625ed1a5dbdfab7b9f3c19e1",
    1347395:"0b5eec05be65ae4885208b3a3a5ca2a005854d1a3d59b0ea8d5ee15ddbddc86c",
}


def call(aid,row):
    out = row["PUBCHEM_ACTIVITY_OUTCOME"]
    if aid in (427,433):
        return {("Active","decreasing"):1,("Inactive","inactive"):0}.get((out,row["Activity Direction"]))
    if aid==376:
        return {("Active","hit","closer"):1,("Inactive","miss",""):0}.get(
            (out,row["Hit/Miss"],row["Opener/Closer"]))
    phenotypes = {v for k,v in row.items() if k.startswith("Phenotype") and v}
    desired = "Activator" if aid in (1224879,1224871) else "Inhibitor"
    if out=="Active" and phenotypes=={desired}:
        return 1
    if out=="Inactive" and phenotypes=={"Inactive"}:
        return 0
    return None


@lru_cache(None)
def identity(raw):
    if not raw or "." in raw:
        return None
    try:
        s = canonical(raw)
        if s and organ.supported(s):
            return nam.external.identity(s)
    except (ValueError,RuntimeError):
        pass
    return None


def prepare(folder,target,receipt):
    by_s,groups,blocked,audit = defaultdict(dict),{},set(),{}
    with rdBase.BlockLogs():
        for aid,digest in PINS.items():
            file = folder/f"{aid}.csv"
            if sha256(file.read_bytes()).hexdigest()!=digest:
                raise ValueError(f"Unexpected source AID {aid}")
            counts,observed = Counter(),defaultdict(list)
            with file.open(encoding="utf-8-sig") as stream:
                for row in csv.DictReader(stream):
                    if not row["PUBCHEM_RESULT_TAG"].isdigit():
                        continue
                    counts["input"] += 1
                    keys = identity(row["PUBCHEM_EXT_DATASOURCE_SMILES"])
                    if not keys:
                        counts["unusable_structure"] += 1
                        continue
                    s,family,scaf = keys
                    if aid in (427,433,376):
                        blocked.add(scaf)
                    if groups.setdefault(family,scaf)!=scaf:
                        raise ValueError("Family crosses scaffold split")
                    y = call(aid,row)
                    if y is None:
                        counts["unresolved"] += 1
                        continue
                    sid = row["PUBCHEM_SID"]
                    if not sid.isdigit():
                        raise ValueError("Invalid SID")
                    observed[s].append((y,sid))
            for s,records in observed.items():
                if len({y for y,_ in records})!=1:
                    counts["conflicting_rows"] += len(records)
                    continue
                y = records[0][0]
                by_s[s][aid] = str(y)+":"+"|".join(sid for _,sid in records)
                counts["positive" if y else "negative"] += 1
                counts["duplicate_rows"] += len(records)-1
            assert counts["input"]==sum(counts.values())-counts["input"]
            print(aid,dict(counts),flush=True)
            audit[aid] = counts
        with target.open("w",newline="") as out:
            w = csv.writer(out,delimiter="\t",lineterminator="\n")
            w.writerow(["smiles","scaffold","split",*PINS])
            for s,calls in sorted(by_s.items()):
                canon,fam,g = identity(s)
                if canon!=s or groups[fam]!=g:
                    raise ValueError("Unstable normalization")
                split = "external" if g in blocked else "reserved" if int(sha256(g.encode()).hexdigest(),16)%5==0 else "train"
                w.writerow([s,g,split,*[calls.get(a,"") for a in PINS]])
    meta = dict(version="graph-nams-1",source=PINS,audit=audit,rdkit=rdBase.rdkitVersion,
                blocked_scaffolds=len(blocked),table=sha256(target.read_bytes()).hexdigest(),structures=len(by_s))
    receipt.write_text(json.dumps(meta,indent=2)+"\n")
    print(len(by_s),meta["table"])


if __name__=="__main__":
    prepare(*map(Path,sys.argv[1:]))
