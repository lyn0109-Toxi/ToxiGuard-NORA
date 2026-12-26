"""Rebuild paired charts and audit files from the shipping NTR data."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from nora import organ_calibration as oc
from nora.calibration_visuals import validation_png, scores_png


def export(out):
    files = {"protocol.md":(ROOT/"docs/ORGAN_CALIBRATION_KR.md").read_bytes(),
             "model.json":(ROOT/"data/organ_calibration.json").read_bytes()}
    for mode in (*oc.MODES,"external"):
        files[mode+"_audit.csv"] = oc.nam.export(oc.cases(mode))
        for scope in oc.SCOPES:
            name = f"NTR_calibration_{mode}_{scope}"
            files[name+".json"] = json.dumps(oc.report(mode,scope),allow_nan=False,indent=2).encode()
            files[name+".csv"] = oc.nam.export(oc.selected(mode,scope))
            for lang in ("ko","en"):
                files[name+"_"+lang+".png"] = validation_png(mode,scope,lang)
    misses = [r for r in oc.selected("frozen","matched") if r["reference"]==r["baseline"]==1 and not r["calibrated"]]
    files["new_misses.csv"] = oc.nam.export(misses)
    for i,row in enumerate(misses,1):
        result = dict(public=True,holdout=True,results=[{k:row[k] for k in (*oc.ARMS.values(),"organ","fold","inside","exposure")}])
        files[f"miss_{i:02d}_"+row["name"].replace(" ","_")+".png"] = scores_png(result)
    files["SHA256SUMS.txt"] = "".join(f"{sha256(v).hexdigest()}  {k}\n" for k,v in files.items()).encode()
    out.mkdir(parents=True,exist_ok=True)
    target = out/"NTR_organ_calibration_v0.28.0.zip"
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
