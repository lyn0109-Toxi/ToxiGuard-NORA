"""Export ensemble comparisons, review worklists and public structure maps."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from nora import organ_ensemble as ens
from nora.compound_review import create_compound_project
from nora.ensemble_visuals import validation_png,candidate_png
from nora.structure_prediction_service import save_structure_prediction


def encode(data):
    return json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False).encode()


def export(out):
    docs = ["ORGAN_ENSEMBLE_KR","ORGAN_REVIEW_KR","ORGAN_CALIBRATION_KR"]
    files = {k+".md":(ROOT/("docs/"+k+".md")).read_bytes() for k in docs}
    files["sources.json"] = encode(ens.report("external")["sources"])
    for mode in ens.rev.MODES:
        for method in ("measured","structure"):
            for level in ens.LEVELS:
                prefix = f"NTR_ensemble_{mode}_{method}_{level}"
                rows = ens.assessed(mode,method,level)
                files[prefix+".csv"] = ens.export(rows)
                files[prefix+"_queue.csv"] = ens.export(ens.review_queue(rows))
                files[prefix+".json"] = encode(ens.report(mode,method,level))
                for lang in ("ko","en"):
                    files[prefix+"_"+lang+".png"] = validation_png(mode,method,level,lang)
    engine = ens.nam.engine
    for name in ("Acetaminophen","Ibuprofen","Tacrolimus"):
        s = next(r["smiles"] for r in ens.rev.cases() if r["name"].lower()==name.lower())
        p = engine.parse_structure(smiles=s)
        run = save_structure_prediction(create_compound_project(name),p,engine.predict_structure(p),candidate_label=name)
        result = ens.screen(run)
        if not result["results"]:
            raise ValueError("No prediction for "+name)
        result.pop("run_id")
        files[name+".json"] = encode(dict(result,name=name,smiles=s))
        for lang in ("ko","en"):
            files[name+"_"+lang+".png"] = candidate_png(s,result,lang)
    files["SHA256SUMS.txt"] = "".join(f"{sha256(v).hexdigest()}  {k}\n" for k,v in files.items()).encode()
    out.mkdir(parents=True,exist_ok=True)
    target = out/"NTR_organ_ensemble_v0.30.0.zip"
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
