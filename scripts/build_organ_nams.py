"""Build the v0.25 research comparison from pinned public sources (offline)."""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import csv
import json
import re
import sys

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn import __version__ as sklearn_version
from threadpoolctl import threadpool_limits

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from nora import nam_fusion as nam
from nora import organ_nams as org
from nora.nme_screen import descriptors
from scripts.build_nam_fusion import canonical

PANEL = "204_2015_1638_MOESM3_ESM.xls"
PIN = {PANEL:"fd3ac2b19a1d276f6f335742519bde006abb881c9388e641f8c1c45d3d1ce32e",
       "renal.pdf":"625468519e93afb4169e5fd95ac8465cf48a427e068d580e8729989a6f5f8b2c",
       "fig5.jpg":"9df19f9b316759503655dc33368c6425477bee5f5291fd82612794f27ed43a5f",
       "588834.csv":"a051aa1dcb33a160895bf70133beea6f51de9562be5f0ef156780e27fded7707"}
# Blinova et al. Fig. 5A. Counts in columns None, Type A, Other.
# Clinical risk groups are separate reference values. No color enters prediction.
HEART = [
    ("ranolazine",9,2,4),("metoprolol",10,3,2),("tamoxifen",15,0,0),("mexiletine",9,4,2),
    ("loratadine",15,0,0),("nifedipine",15,0,0),("nitrendipine",15,0,0),("diltiazem",15,0,0),
    ("verapamil",15,0,0),("domperidone",1,3,11),("ondansetron",2,4,9),("droperidol",1,4,10),
    ("pimozide",4,6,5),("clarithromycin",4,1,10),("astemizole",0,2,13),("cisapride",2,5,8),
    ("risperidone",12,2,1),("terfenadine",15,0,0),("clozapine",15,0,0),("chlorpromazine",14,0,1),
    ("sotalol",0,2,13),("ibutilide",2,1,12),("disopyramide",2,3,10),("azimilide",1,1,13),
    ("dofetilide",3,4,8),("quinidine",3,3,9),("vandetanib",4,2,9),("bepridil",13,1,1)]
# CIDs verified against names and Table S1 CAS numbers when building the release.
CIDS = {"cardiac": [56959,4171,2733526,4178,3957,4485,4507,39186,2520,3151,4595,3168,16362,
                    84029,2247,6917698,5073,5405,135398737,2726,5253,60753,3114,9571004,71329,441074,3081361,2351],
        "kidney": [3385,9811704,1983,2236,14888,14776,24947,5773,65536,6024,2764,5460033,54680783,
                   24014,5284373,5743,174,3440,3467,14796,750,27366,5754,3672,11025,6047,3000540,
                   727,433294,896,4091,442530,15938,4754,24502,439530,37542,135398735,445643,464205,
                   54675776,5920,135398742,14969]}


def cardiac():
    for i,(drug,none,a,b) in enumerate(HEART):
        if none+a+b!=15:
            raise ValueError("Incomplete hiPSC-CM response")
        yield dict(name=drug.title(),query=drug,event_a=a,event_other=b,event_none=none,
                   assay=[(a+b)/15],reference=int(i>=9),category=("low" if i<9 else "intermediate" if i<20 else "high"),
                   position=i+1)


def kidney(raw):
    import xlrd
    from pypdf import PdfReader
    sheet=xlrd.open_workbook(raw/PANEL).sheet_by_name("HPTC-A")
    indexes=(1,2,7)
    if [sheet.cell_value(i,0) for i in indexes]!=["area:mask:cell_region","area:mask:dna_region","number of cells"]:
        raise ValueError("Unexpected renal imaging variables")
    cols={s.strip().casefold():i for i,s in enumerate(sheet.row_values(0)) if i}
    page=PdfReader(raw/"renal.pdf").pages[6].extract_text()
    for name,cas,label in re.findall(r"^(.+?) (\d+-\d+-\d) ([01]) [01] [01] ",page,re.M):
        col=cols.pop(name.strip().casefold())
        assay=[float(sheet.cell_value(i,col)) for i in indexes]
        yield dict(name=name,query=cas,reference=int(label),assay=assay,position=col+1,
                   category="PTC+" if int(label) else "PTC-")
    if cols:
        raise ValueError("Missing renal identities")


def identities(raw,organ):
    rows=list(cardiac() if organ=="cardiac" else kidney(raw))
    known={r["scaffold"] for r in nam.replay.records()["oof"] if r["organ"]==organ}
    seen=set()
    for row,cid in zip(rows,CIDS[organ],strict=True):
        data=(raw/(row["query"]+".json")).read_bytes()
        entry,=json.loads(data)["PropertyTable"]["Properties"]
        if entry["CID"]!=cid or not np.isfinite(row["assay"]).all():
            raise ValueError("Source mismatch for "+row["name"])
        s=canonical(entry["SMILES"])
        row.update(cid=cid,organ=organ,identity_sha256=sha256(data).hexdigest(),excluded="",smiles=s)
        if cid in (3467,727):
            row.update(excluded="mixture_or_stereo",smiles=None)
        elif not s or not org.supported(s):
            row.update(excluded="unsupported")
        else:
            try:
                _,family,group=nam.external.identity(s)
            except ValueError:
                row.update(excluded="family_unresolved")
                continue
            if family in seen:
                raise ValueError("Duplicate chemical family")
            seen.add(family)
            row.update(family=family,scaffold=group,novel=group not in known)
    return rows


def train(rows):
    y=np.array([r["reference"] for r in rows])
    if len(set(y))!=2:
        raise ValueError("Both classes needed")
    x=np.stack([org.vector(r["smiles"],r["assay"]) for r in rows])
    scaler=StandardScaler().fit(x)
    z=scaler.transform(x)
    res=dict(mean=scaler.mean_.tolist(),scale=scaler.scale_.tolist(),low=x.min(0).tolist(),
             high=x.max(0).tolist(),n=len(rows),positive=int(y.sum()))
    for arm,subset in (("structure",z[:,:4]),("combined",z)):
        model=LogisticRegression(C=.25,class_weight="balanced",max_iter=2000).fit(subset,y)
        res[arm]=dict(beta=model.coef_[0].tolist(),bias=float(model.intercept_[0]))
        replay=[org.predict(r["smiles"],r["assay"],res,arm) for r in rows]
        if not np.allclose(replay,model.predict_proba(subset)[:,1],rtol=0,atol=1e-11):
            raise ValueError("Coefficient mismatch")
    return res


def fit_specific(rows):
    rows=[r for r in rows if not r["excluded"]]
    splits={}
    for scaffold in sorted({r["scaffold"] for r in rows}):
        splits[scaffold]=train([r for r in rows if r["scaffold"]!=scaffold])
    return dict(all_data=train(rows),by_scaffold=splits,known_only=train([r for r in rows if not r["novel"]]))


def channel_calls(raw):
    groups=defaultdict(list)
    audit=Counter()
    for r in csv.DictReader((raw/"588834.csv").open()):
        if not r["PUBCHEM_RESULT_TAG"].isdigit():
            continue
        audit["rows"]+=1
        result=r["PUBCHEM_ACTIVITY_OUTCOME"],r["Phenotype"]
        s=canonical(r["PUBCHEM_EXT_DATASOURCE_SMILES"]) if r["PUBCHEM_EXT_DATASOURCE_SMILES"] else None
        if not s:
            audit["unsupported"]+=1
            continue
        call={("Active","Inhibitor"):1,("Inactive","Inactive"):0}.get(result)
        groups[s].append((call,r["PUBCHEM_SID"]))
    out={}
    for s,rows in sorted(groups.items()):
        calls={v for v,_ in rows if v is not None}
        if len(calls)!=1:
            audit["conflicts" if calls else "no_definite_call"]+=1
            continue
        call,=calls
        out[s]=(call,"|".join(sid for v,sid in rows if v==call))
        audit["inhibitors" if call else "inactive"]+=1
    return out,dict(audit)


def channel_models(calls):
    rows=[r for r in nam.replay.records()["oof"] if r["organ"]=="cardiac" and r["smiles"] in calls]
    params={}
    for fold in (1,2,3,4,5,"frozen"):
        group=[r for r in rows if nam.training(r,fold)]
        d=np.stack([descriptors(r["smiles"]) for r in group])
        x=np.array([calls[r["smiles"]][0] for r in group],dtype=float)
        y=np.array([r["reference"] for r in group])
        if len(set(x))!=2 or len(set(y))!=2:
            raise ValueError("Insufficient training data")
        z=np.column_stack([StandardScaler().fit_transform(d),x-x.mean()])
        coef=LogisticRegression(C=.1,max_iter=2000).fit(z,y).coef_[0][-1]
        params[str(fold)]=dict(mean=float(x.mean()),beta=float(coef),n=len(group),active=int(x.sum()))
    return params


def build(raw,output):
    for file,expected in PIN.items():
        if sha256((raw/file).read_bytes()).hexdigest()!=expected:
            raise ValueError("Input digest mismatch "+file)
    with threadpool_limits(limits=1):
        studies={}
        for k in org.KEYS:
            rows=identities(raw,k)
            print(k,len(rows),Counter(x["excluded"] for x in rows),flush=True)
            studies[k]=dict(rows=rows,models=fit_specific(rows))
        calls,audit=channel_calls(raw)
        params=channel_models(calls)
    output.mkdir(parents=True,exist_ok=True)
    table="".join(f"{s}\t{v}\t{ids}\n" for s,(v,ids) in calls.items()).encode()
    result=dict(upstream=nam.SHA,sources=PIN,studies=studies,channel=params,audit=audit,
                rdkit=nam.engine.rdBase.rdkitVersion,sklearn=sklearn_version,table=sha256(table).hexdigest())
    content=(json.dumps(result,allow_nan=False,separators=(",",":"))+"\n").encode()
    (output/"herg_calls.tsv").write_bytes(table)
    (output/"organ_nams.json").write_bytes(content)
    print(audit,sha256(content).hexdigest())


if __name__=="__main__":
    build(Path(sys.argv[1]),Path(sys.argv[2]))
