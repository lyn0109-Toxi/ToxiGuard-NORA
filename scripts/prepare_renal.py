#!/usr/bin/env python3
"""Extract only source-verified measurements. No clinical annotations are used here."""
from collections import Counter,defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

from pypdf import PdfReader
from rdkit import Chem, rdBase

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.build_nam_fusion import canonical

PINS={"545.csv":"32a12943effa0dbb48b5ef5e0668671b5d14f4d532f068dedf5c25bcac655665",
      "oct.pdf":"d21134fc9f031293a2641a464f429d1e692bcde5763e2a715f78f6f9e5f37cc7",
      "pubchem":"05e9e2b119ba3c3ee86b5c4c8da7fbc59dcbe664edd7d17294b239dca1c24ab7"}
ALIASES={"acetylcysteine":"n-acetyl-l-cysteine","alendronate":"alendronic acid","asa":"aspirin",
         "cholecalciferol":"vitamin d3","ibuprofen":"ibuprofen, (+-)-","levothyroxine":"thyroxine",
         "mesalazine":"5-aminosalicylic acid","simvastatin lactone":"simvastatin"}


def rat(panel,folder):
    # Phenotype is the curated source call. Potency strings include extrapolations.
    grouped=defaultdict(list)
    reasons=Counter()
    with (folder/"545.csv").open() as stream:
        rows=[r for r in csv.DictReader(stream) if r["PUBCHEM_SID"].isdigit()]
    if len(rows)!=1408:
        raise ValueError("Assay schema changed")
    for r in rows:
        raw=r["PUBCHEM_EXT_DATASOURCE_SMILES"]
        s=canonical(raw) if raw and "." not in raw else None
        if not s or not r["PUBCHEM_CID"].isdigit():
            reasons["identity"]+=1
            continue
        key=(r["PUBCHEM_ACTIVITY_OUTCOME"],r["Phenotype"])
        call={("Inactive","Inactive"):0,("Active","Cytotoxic"):1,("Inconclusive","Inconclusive"):None}[key]
        grouped[s].append((call,int(r["PUBCHEM_SID"]),int(r["PUBCHEM_CID"])))
    for s,values in grouped.items():
        calls={v[0] for v in values}
        if len(calls)!=1 or None in calls or len({v[2] for v in values})!=1:
            reasons["conflict_or_uncertain"]+=len(values)
            continue
        panel[s]["rat"]=dict(viability_loss=values[0][0],cid=values[0][2],sids=[v[1] for v in values])
        reasons["included"]+=len(values)
    return dict(rows=len(rows),by_row=dict(reasons),structures=len(panel),
                active=sum(v["rat"]["viability_loss"] for v in panel.values()))


def table(path):
    data=[]
    for page,p in enumerate(PdfReader(path).pages,1):
        text=p.extract_text().replace("–","-").replace("Hydrochlorothiazi\nde","Hydrochlorothiazide")
        text=re.sub(r"\s+"," ",text)
        # The last ATC code precedes the CAS number. Numeric cells end at the next drug.
        pattern=r"([A-Za-z-]+(?: (?:dinitrate|lactone|acid|chloride))?) [A-Z]\d{2}[A-Z]{2}\d{2}[^±]*?(\d{2,7}-\d\d-\d) ((?:-?\d+\.\d+ ± \d+\.\d+\s*)+)"
        for name,cas,nums in re.findall(pattern,text):
            cells=[[float(a),float(b)] for a,b in re.findall(r"(-?\d+\.\d+) ± (\d+\.\d+)",nums)]
            if name=="Metformin" and len(cells)==2:
                cells=[None,None]+cells
            if len(cells)!=4:
                raise ValueError((name,cas,cells))
            data.append((page,name,cas,cells))
    if len(data)!=126 or len({r[2] for r in data})!=126:
        raise ValueError(("Incomplete S1",len(data)))
    return data


def transporter(panel,folder):
    digest=sha256()
    excluded={}
    values=table(folder/"oct.pdf")
    for page,name,cas,cells in sorted(values,key=lambda r:r[2]+".json"):
        path=folder/(cas+".json")
        raw=path.read_bytes()
        digest.update(path.name.encode()+b"\0"+raw)
        hits=json.loads(raw).get("PropertyTable",{}).get("Properties",[])
        if len(hits)!=1 or "." in hits[0]["SMILES"]:
            excluded[cas]="ambiguous_or_multiple_fragments"
            continue
        hit=hits[0]
        s=canonical(hit["SMILES"])
        if ALIASES.get(name.lower(),name.lower())!=hit["Title"].lower():
            excluded[cas]="name"
        elif not s or Chem.MolToInchiKey(Chem.MolFromSmiles(s))!=hit["InChIKey"]:
            excluded[cas]="inchi"
        elif "oct2" in panel[s]:
            raise ValueError("Duplicate OCT2 identity")
        else:
            panel[s]["oct2"]=dict(cas=cas,cid=hit["CID"],page=page,name=name,
                                   **dict(zip(("mf20","mf200","mpp20","mpp200"),cells,strict=True)))
    if digest.hexdigest()!=PINS["pubchem"]:
        raise ValueError("PubChem responses changed")
    return dict(rows=len(values),excluded=excluded,structures=len(values)-len(excluded))


def build(folder,dest):
    for k in ("545.csv","oct.pdf"):
        if sha256((folder/k).read_bytes()).hexdigest()!=PINS[k]:
            raise ValueError("Changed source file")
    panel=defaultdict(dict)
    audit={"rat":rat(panel,folder),"oct2":transporter(panel,folder),"unique":len(panel)}
    data=dict(profiles=panel,source_sha=PINS,rdkit=rdBase.rdkitVersion,audit=audit)
    dest.write_text(json.dumps(data,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n")
    print(sha256(dest.read_bytes()).hexdigest(),audit["rat"],audit["oct2"]["structures"],len(panel))


if __name__=="__main__":
    build(*map(Path,sys.argv[1:]))
