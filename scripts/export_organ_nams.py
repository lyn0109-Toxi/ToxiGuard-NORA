"""Recreate the paired analysis and app charts. No patient or project data."""
from pathlib import Path
from hashlib import sha256
import json
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from nora import organ_nams as org
from nora.organ_visuals import validation_png


def export(out):
    files={"protocol.md":(ROOT/"docs/ORGAN_NAMS_KR.md").read_bytes(),
           "HPTC_all.csv":org.export("kidney",all_cases=True)}
    for hold in (False,True):
        stem="subset" if hold else "cv"
        files[f"metrics_{stem}.json"]=json.dumps(org.receipt(hold),indent=2,allow_nan=False).encode()
        for lang in ("ko","en"):
            files[f"organs_{stem}_{lang}.png"]=validation_png(hold,lang)
        for k in (*org.KEYS,"herg"):
            files[f"{k}_{stem}.csv"]=org.export(k,hold)
    files["SHA256SUMS.txt"]="".join(f"{sha256(v).hexdigest()}  {k}\n" for k,v in files.items()).encode()
    out.mkdir(parents=True,exist_ok=True)
    archive=out/"NTR_organ_NAMs_v0.25.0.zip"
    with zipfile.ZipFile(archive,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for k,v in files.items():
            (out/k).write_bytes(v)
            z.writestr(k,v)
    with zipfile.ZipFile(archive) as z:
        if z.testzip() or any(z.read(k)!=v for k,v in files.items()):
            raise ValueError("Archive verification failed")
    print(archive,len(files),"verified")


if __name__=="__main__":
    export(Path(sys.argv[1]))
