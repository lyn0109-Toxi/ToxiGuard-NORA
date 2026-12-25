"""Export the checked external challenge and the two separate example reports."""
from __future__ import annotations

import argparse
import csv
from hashlib import sha256
from pathlib import Path
import sys
from zipfile import ZipFile, ZIP_DEFLATED

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from nora import __version__
from nora import livertox_challenge as study
from nora.linked_evidence import CASES, SOURCE_HASH, public_review, encode
from nora.linked_visuals import review_png, challenge_png
from nora.nme_validation import export_cases


def verify(raw):
    files={}
    for name,expected in SOURCE_HASH.items():
        path=raw/name
        if sha256(path.read_bytes()).hexdigest()!=expected:
            raise ValueError("Unexpected source version for "+name)
        with path.open(encoding="utf-8-sig") as stream:
            files[name]=list(csv.DictReader(stream))
    for drug,case in CASES.items():
        pk=files["compound_Cmax_values.csv"][case["exposure_row"]-2]
        assay=files["compound_cell_viability_IC10.csv"][case["assay_row"]-2]
        structures={row["smiles"] for row in files["compound_DILI_labels.csv"] if row["compound_name"]==drug}
        if not (pk["LIBRARY CMPDS"]==assay["Compound"]==drug and case["parent"] in structures
                and float(pk["Cmax_median"])==case["cmax"] and float(assay["IC10_uM"])==case["ic10"]
                and float(assay["IC20_uM"])==case["ic20"]):
            raise ValueError("Reference data mismatch")
    meta,rows=study.release()
    source=raw/"LiverTox.csv"
    if sha256(source.read_bytes()).hexdigest()!=meta["sources"]["LiverTox.csv"]:
        raise ValueError("Wrong LiverTox version")
    with source.open(encoding="utf-8-sig") as stream:
        source_rows=list(csv.DictReader(stream))
    for row in rows:
        ref=source_rows[row["row"]-2]
        if (ref["Ingredient"].strip()!=row["name"] or ref["Likelihood Score"].strip().upper()!=row["grade"]
                or ref["Year Approved"].strip()!=row["year"]):
            raise ValueError("Reference row mismatch")
    print("Verified source rows",len(rows),"and linked examples",len(CASES))


def export(directory):
    directory.mkdir(parents=True,exist_ok=True)
    meta,rows=study.release()
    files={name:(ROOT/"docs"/name).read_bytes() for name in ("LIVERTOX_PROTOCOL_KR.md","LINKED_REVIEW_KR.md")}
    files["LINKED_REVIEW_KR.md"]=(files["LINKED_REVIEW_KR.md"].decode()
        .replace("<!-- EXTERNAL_FIGURE -->","![간독성 외부 비교](livertox_all.png)")
        .replace("<!-- CASE_FIGURES -->","![심바스타틴](Simvastatin.png)\n\n![셀레콕시브](Celecoxib.png)").encode())
    report={k:v for k,v in meta.items() if k!="cases"}
    report.update(sha256=study.SHA,source=study.MIRROR,metrics={})
    for scope in ("all","inside","recent"):
        report["metrics"][scope]=study.performance(scope)
        files["livertox_"+scope+".png"]=challenge_png(scope,"ko")
        files["livertox_"+scope+".csv"]=export_cases(study.subset(rows,scope))
    files["metrics.json"]=encode(report)
    for name in CASES:
        review=public_review(name)
        files[name+".png"]=review_png(review,"ko")
        files[name+".json"]=encode(review)
    archive=directory/f"NTR_Evidence_v{__version__}.zip"
    with ZipFile(archive,"w",compression=ZIP_DEFLATED) as z:
        for file,payload in files.items():
            (directory/file).write_bytes(payload)
            z.writestr(file,payload)
    with ZipFile(archive) as z:
        if z.testzip() or any(z.read(k)!=v for k,v in files.items()):
            raise ValueError("Incomplete evidence archive")
    print(archive,len(files))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--raw",type=Path,help="Optional local source files for identity and measurement checks")
    parser.add_argument("--output",type=Path,default=ROOT/"validation_reports"/"linked_evidence")
    args=parser.parse_args()
    if args.raw:
        verify(args.raw)
    export(args.output)
