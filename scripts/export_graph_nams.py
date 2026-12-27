"""Reproduce read-only validation views and public compound illustrations."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from nora import graph_nams as g
from nora.compound_review import create_compound_project
from nora.graph_visuals import comparison_png,candidate_png
from nora.structure_prediction_service import save_structure_prediction


def encode(data):
    return json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False).encode()


def example(name):
    engine = g.nam.engine
    options = {r["smiles"] for r in g.nam.replay.records()["oof"] if r["name"].lower()==name.lower()}
    if len(options)!=1:
        raise ValueError("Ambiguous example "+name)
    s = next(iter(options))
    p = engine.parse_structure(smiles=s)
    run = save_structure_prediction(create_compound_project(name),p,engine.predict_structure(p),candidate_label=name)
    result = g.screen(run)
    result.pop("run_id")
    return dict(result,name=name,smiles=s)


def export(out):
    files = {p:(ROOT/"docs"/p).read_bytes() for p in ("GRAPH_NAMS_KR.md","NME_REPLAY_KR.md")}
    files.update({p:(ROOT/"data"/p).read_bytes() for p in ("graph_sources.json","graph_nams.tsv")})
    files["sources.json"] = encode(dict(g.URLS,**g.report("fda")["organ_sources"]))
    for mode in g.MODES:
        prefix = "NTR_graph_"+mode
        rows = g.assessed(mode)
        files[prefix+".csv"] = g.nam.export(rows)
        files[prefix+".json"] = encode(g.report(mode))
        for arm in (("graph","fused","ensemble") if g.is_fda(mode) else ("graph","ensemble")):
            for lang in ("ko","en"):
                files[f"{prefix}_{arm}_{lang}.png"] = comparison_png(mode,arm,lang)
        if mode in ("alternate","unseen"):
            files[prefix+"_discordant.csv"] = g.nam.export([
                r for r in rows if r["primary_call"] is not None and r["primary_call"]!=r["reference"]])
        if mode=="fda":
            files["fda_new_misses.csv"] = g.nam.export([
                r for r in rows if r["reference"] and r["baseline"] and not r["ensemble"]])
    for name in ("Acetaminophen","Tacrolimus","Fluoxetine","Digoxin","Ibuprofen","Disulfiram"):
        result = example(name)
        files[name+".json"] = encode(result)
        for lang in ("ko","en"):
            files[name+"_"+lang+".png"] = candidate_png(result,lang)
    files["SHA256SUMS.txt"] = "".join(f"{sha256(v).hexdigest()}  {k}\n" for k,v in files.items()).encode()
    out.mkdir(parents=True,exist_ok=True)
    target = out/"NTR_graph_nams_v0.31.0.zip"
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
