"""Reproduce read-only validation views and public compound illustrations."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from nora import sensitive as sc
from nora.compound_review import create_compound_project
from nora.sensitive_visuals import comparison_png,candidate_png
from nora.structure_prediction_service import save_structure_prediction


def encode(data):
    return json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False).encode()


def example(name):
    engine = sc.nam.engine
    options = {r["smiles"] for r in sc.nam.replay.records()["oof"] if r["name"].lower()==name.lower()}
    if len(options)!=1:
        raise ValueError("Ambiguous example "+name)
    s = next(iter(options))
    p = engine.parse_structure(smiles=s)
    run = save_structure_prediction(create_compound_project(name),p,engine.predict_structure(p),candidate_label=name)
    result = sc.screen(run)
    result.pop("run_id")
    return dict(result,name=name,smiles=s)



def export(out):
    files = {p:(ROOT/"docs"/p).read_bytes() for p in ("SENSITIVE_KR.md","GRAPH_NAMS_KR.md","NME_REPLAY_KR.md")}
    files.update({p:(ROOT/"data"/p).read_bytes() for p in ("patch32.tsv","sensitive.json")})
    for mode in sc.MODES:
        for target in sc.TARGETS:
            prefix = f"NTR_sensitive_{mode}_{target}"
            rows = sc.assessed(mode,target)
            files[prefix+".csv"] = sc.nam.export(rows)
            files[prefix+".json"] = encode(sc.report(mode,target))
            for lang in ("ko","en"):
                files[f"{prefix}_{lang}.png"] = comparison_png(mode,target,lang)
            if mode=="oof" and target==95:
                for key in ("recovered","new_misses"):
                    files[key+".csv"] = sc.nam.export([r for r in rows if r["reference"] and
                        r["candidate"]!=r["baseline"] and r["candidate"]==int(key=="recovered")])
    for name in ("Acetaminophen","Tacrolimus","Fluoxetine","Digoxin","Ibuprofen","Disulfiram"):
        result = example(name)
        files[name+".json"] = encode(result)
        for lang in ("ko","en"):
            files[name+"_"+lang+".png"] = candidate_png(result,lang)
    files["SHA256SUMS.txt"] = "".join(f"{sha256(v).hexdigest()}  {k}\n" for k,v in files.items()).encode()
    out.mkdir(parents=True,exist_ok=True)
    target = out/"NTR_sensitive_v0.32.0.zip"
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
