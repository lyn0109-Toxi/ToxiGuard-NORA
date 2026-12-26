"""Export both frozen comparisons, illustrative disagreements and public source links."""
from hashlib import sha256
from pathlib import Path
import json
import sys
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from nora import qt_exposure as qt
from nora.qt_visuals import validation_png,scores_png


def export(out):
    files = {"protocol.md":(ROOT/"docs/QT_EXPOSURE_ML_KR.md").read_bytes()}
    for mode in qt.MODES:
        prefix = "NTR_QT_"+mode
        files[prefix+".json"] = json.dumps(qt.receipt(mode),allow_nan=False,indent=2).encode()
        files[prefix+".csv"] = qt.export(mode)
        for lang in ("ko","en"):
            files[prefix+"_"+lang+".png"] = validation_png(mode,lang)
    for r in qt.eligible("category"):
        if r["baseline"]!=r["combined"]:
            files[r["name"]+".png"] = scores_png(r,r["name"].capitalize())
    files["SHA256SUMS.txt"] = "".join(f"{sha256(v).hexdigest()}  {k}\n" for k,v in files.items()).encode()
    out.mkdir(parents=True,exist_ok=True)
    target = out/"NTR_QT_exposure_v0.27.0.zip"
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
