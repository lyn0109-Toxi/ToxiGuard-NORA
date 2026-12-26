"""Offline input checks and frozen predictions. No threshold fitting on the external set."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

from docx import Document
from rdkit import Chem, rdBase
from threadpoolctl import threadpool_limits

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from nora import organ_calibration as oc, organ_nams as organ
from scripts.build_nam_fusion import canonical, sklearn_version
from scripts.build_organ_nams import PANEL, PIN, train

SHI = "34d4f4519a163d4f4b311361ef144135f5ca1d0f19987aca72b8c34994d458da"
IDENTITIES = "1613b80deccbebdc9b2b7089872fe94d8cdb1c00d6431b65dbb6822f3fdcc5d9"
NAM = oc.nam
FIELDS = ("number of cells","cv_intensity:DNA:dna_region","mean_intensity:gH2AX:dna_region")


def renal_challenge(source):
    if sha256(source.read_bytes()).hexdigest()!=SHI:
        raise ValueError("Unexpected Shi S1")
    table = Document(source).tables[0]
    header,*body = [[c.text.strip() for c in row.cells] for row in table.rows]
    if header!=["Name","Label","Dataset","SMILES"] or len(body)!=565:
        raise ValueError("Source schema")
    audit, candidates = {},[]
    for pos,(name,label,partition,raw) in enumerate(body,2):
        if "." in raw:
            audit[pos] = "multiple_fragments"
            continue
        s = canonical(raw)
        if not s or not organ.supported(s):
            audit[pos] = "unsupported"
            continue
        try:
            ids = NAM.external.identity(s)
        except (ValueError,RuntimeError):
            audit[pos] = "family_unresolved"
            continue
        reason = NAM.external.overlap(ids)
        if reason:
            audit[pos] = reason
            continue
        candidates.append((pos,s,ids[1],name,label,partition))
    counts = Counter(c[2] for c in candidates)
    valid, digest = [],sha256()
    for pos,s,family,name,label,partition in candidates:
        if counts[family]>1:
            audit[pos] = "duplicate_family"
            continue
        raw = (source.parent/f"{pos}.json").read_bytes()
        digest.update(str(pos).encode()+b"\0"+raw)
        hits = json.loads(raw).get("PropertyTable",{}).get("Properties",[])
        if len(hits)!=1 or not hits[0].get("SMILES") or not hits[0].get("InChIKey"):
            audit[pos] = "no_unique_identity"
            continue
        hit = hits[0]
        if ("." in hit["SMILES"] or canonical(hit["SMILES"])!=s or
                Chem.MolToInchiKey(Chem.MolFromSmiles(s))!=hit["InChIKey"]):
            audit[pos] = "identity_mismatch"
            continue
        parsed = NAM.engine.parse_structure(smiles=s)
        report = NAM.engine.predict_structure(parsed)
        r = next(r for r in report["endpoints"] if r["key"]=="kidney")
        if (report["models_manifest_sha256"]!=NAM.replay.bundle()[0]["manifest_sha256"]
            or r["model_artifact_sha256"]!=NAM.replay.bundle()[1]["models"]["kidney"]["sha256"]
            or r["status"]!="predicted" or r["reference_match"]["matched"]):
            raise ValueError(f"Unverified model or overlap on row {pos}")
        ref = {"nephrotoxic":1,"non-nephrotoxic":0}[label]
        valid.append([pos,name,partition,s,r["score"],r["applicability"]["status"]=="inside",ref,hit["CID"]])
    if digest.hexdigest()!=IDENTITIES:
        raise ValueError("Unexpected PubChem responses")
    print("Shi",len(valid),Counter(audit.values()),flush=True)
    return dict(valid=valid,excluded=audit,pubchem_digest=IDENTITIES)


def tubule(path):
    import xlrd
    if sha256(path.read_bytes()).hexdigest()!=PIN[PANEL]:
        raise ValueError("Unexpected cell panel")
    book = xlrd.open_workbook(path)
    by_name = {"".join(r["name"].lower().split()):r for r in organ.study("kidney")["rows"]}
    rows = {}
    for key in ("HPTC-B","HK-2"):
        sheet = book.sheet_by_name(key)
        columns = sheet.row_values(0)
        if [sheet.cell_value(i,0) for i in (7,16,22)]!=list(FIELDS):
            raise ValueError("Cell panel schema")
        for col,name in enumerate(columns[1:],1):
            r = by_name["".join(name.lower().split())]
            values = [float(sheet.cell_value(i,col)) for i in (7,16,22)]
            row = rows.setdefault(r["query"],{})
            if key in row:
                raise ValueError("Repeated measurement")
            row[key] = [col+1,*values]
    common = [r for r in by_name.values() if r["query"] in rows and not r["excluded"]]
    data = {}
    for stage in ("a","ab","abh"):
        samples = []
        for r in common:
            obs = rows[r["query"]]
            values = r["assay"][:]
            if stage!="a":
                values += obs["HPTC-B"][1:]
            if stage=="abh":
                values += obs["HK-2"][1:]
            samples.append(dict(r,assay=values))
        predictions = {}
        for group in sorted({r["scaffold"] for r in samples}):
            dev = [r for r in samples if r["scaffold"]!=group]
            params = train(dev)
            for r in samples:
                if r["scaffold"]==group:
                    scores = organ.paired(r["smiles"],r["assay"],params)
                    predictions[r["query"]] = [scores["structure_score"],scores["combined_score"],
                                               scores["inside"],len(dev)]
        data[stage] = predictions
    print("Tubule",len(rows),len(common),flush=True)
    return dict(measurements=rows,fields=FIELDS,models=data)


def build(source,panel,target):
    oc.release()
    with rdBase.BlockLogs(),threadpool_limits(1):
        data = dict(organ_sha=organ.SHA,calibration_sha=oc.SHA,shi_sha=SHI,panel_sha=PIN[PANEL],
                    sklearn=sklearn_version,renal=renal_challenge(source),tubule=tubule(panel))
    raw = (json.dumps(data,allow_nan=False,separators=(",",":"))+"\n").encode()
    target.write_bytes(raw)
    print(sha256(raw).hexdigest())


if __name__=="__main__":
    build(*map(Path,sys.argv[1:]))
