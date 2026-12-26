"""Export reproducible public examples, exclusion logs and paired analyses."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from nora import exposure_validation as ev
from nora.exposure_visuals import case_png,comparison_png,title


def encoded(obj):
    return json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False).encode()


def export(out):
    files = {"protocol.md":(ROOT/"docs/EXPOSURE_VALIDATION_KR.md").read_bytes()}
    for strict in (False,True):
        stem = "strict" if strict else "cardiac"
        files[stem+"_audit.csv"] = ev.nam.export([r for k in ev.ARMS for r in ev.audited(k,strict)])
        files[stem+"_metrics.json"] = encoded(ev.receipt(strict))
        for lang in ("ko","en"):
            files[stem+"_"+lang+".png"] = comparison_png(strict,lang)
    for s,p in ev.profiles().items():
        name = title(p)
        if name in ("Amiodarone","Simvastatin","Dofetilide","Tacrolimus"):
            report = ev.evidence(s)
            files[name+".json"] = encoded(report)
            files[name+".png"] = case_png(report)
    files["SHA256SUMS.txt"] = "".join(f"{sha256(v).hexdigest()}  {k}\n" for k,v in files.items()).encode()
    out.mkdir(parents=True,exist_ok=True)
    target = out/"NTR_exposure_v0.26.0.zip"
    with zipfile.ZipFile(target,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for k,v in files.items():
            (out/k).write_bytes(v)
            z.writestr(k,v)
    with zipfile.ZipFile(target) as z:
        if z.testzip() or any(z.read(k)!=v for k,v in files.items()):
            raise ValueError("Archive verification failed")
    print(target,len(files),"verified")


if __name__=="__main__":
    export(Path(sys.argv[1]))
