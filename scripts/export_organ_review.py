"""Export research figures, all paired records, unassessed rows and audit trails."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from nora import organ_review as rev
from nora.review_visuals import review_png,tubule_png


def encode(data):
    return json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False).encode()


def export(out):
    files = {"protocol.md":(ROOT/"docs/ORGAN_REVIEW_KR.md").read_bytes(),
             "renal_565.csv":rev.renal_audit(),
             "tubule_25.csv":rev.oc.nam.export(rev.tubule()),
             "tubule.json":encode(rev.panel_report()),
             "tubule_42.json":encode(rev.measurements()),
             "sources.json":encode(rev.report("external")["sources"])}
    for lang in ("ko","en"):
        files["tubule_"+lang+".png"] = tubule_png(lang)
    for mode in rev.MODES:
        files[mode+"_audit.csv"] = rev.oc.nam.export(rev.cases(mode))
        for scope in (False,True):
            prefix = "NTR_review_"+mode+("_inside" if scope else "_all")
            rows = rev.selected(mode,scope)
            files[prefix+".csv"] = rev.oc.nam.export(rows)
            files[prefix+".json"] = encode(rev.report(mode,scope))
            for lang in ("ko","en"):
                files[prefix+"_"+lang+".png"] = review_png(mode,scope,lang)
    for name,rows in (
            ("misses_without_deferral",[r for r in rev.selected("oof") if r["state"]=="negative" and r["reference"]]),
            ("recovered_in_fixed",[r for r in rev.selected("frozen") if r["reference"] and not r["calibrated"] and r["flag"]]),
            ("extra_fp_in_fixed",[r for r in rev.selected("frozen") if not r["reference"] and not r["calibrated"] and r["flag"]])):
        files[name+".csv"] = rev.oc.nam.export(rows)
    files["SHA256SUMS.txt"] = "".join(f"{sha256(v).hexdigest()}  {k}\n" for k,v in files.items()).encode()
    out.mkdir(parents=True,exist_ok=True)
    target = out/"NTR_organ_review_v0.29.0.zip"
    with ZipFile(target,"w",compression=ZIP_DEFLATED) as archive:
        for k,v in files.items():
            (out/k).write_bytes(v)
            archive.writestr(k,v)
    with ZipFile(target) as archive:
        if archive.testzip() or any(archive.read(k)!=v for k,v in files.items()):
            raise ValueError("Archive verification failed")
    print(target,len(files),"verified")


if __name__=="__main__":
    export(Path(sys.argv[1]))
