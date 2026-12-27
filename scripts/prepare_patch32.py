"""Rebuild the external sample from unmodified supplementary files and PubChem responses."""
from collections import Counter
import csv
from hashlib import sha256
import json
import math
from pathlib import Path
import sys
import time

import openpyxl
from rdkit import rdBase

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nora import graph_nams as graph, nam_fusion as nam
from scripts.build_nam_fusion import canonical

CHECKSUMS = (
    "b84ad05be1ada99757d2a3c0dda2a41fc6781d2d41d2c794d9419e89639aad69",
    "9c3514c962b9890bdbbb9cf1854a5da515108570c88a814b41b72b5afa303e3d",
    "2ceb56aad707071b8e5f2e6ee27f87d0e2ab7c8586f1c96842dd88ab6eddcf48",
)


def sheets(folder, n):
    path = folder / f"s{n}.xlsx"
    if sha256(path.read_bytes()).hexdigest() != CHECKSUMS[n-1]:
        raise ValueError("Changed supplement")
    book = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        return [list(sh.values)[1:] for sh in book]
    finally:
        book.close()


def sample(folder):
    positives = {sid for sheet in sheets(folder, 1) for sid, in sheet}
    records, = sheets(folder, 2)
    identifiers, = sheets(folder, 3)
    ids = [r[0] for r in records]
    if len(set(ids)) != len(ids) or ids != [r[0] for r in identifiers]:
        raise ValueError("SID mismatch")
    # Signed response in S2. Do not assume unlisted S1 structures are negative.
    blocked = {sid for sid, _, raw in records if raw < -50}
    if len(positives) != 8723 or not positives.issubset(blocked):
        raise ValueError("Unconfirmed direction of inhibition")
    rows = sorted(records, key=lambda r: sha256(f"NTR32:{r[0]}".encode()).digest())
    print("S2 rows / S1 concordant blockers / S2 below -50", len(ids), len(positives), len(blocked))
    return rows[:4000]


def fetch(rows, path):
    """Optional online rebuild, sending only public IDs. Store snapshot for offline reuse."""
    import requests

    def get(kind, ids, prop):
        time.sleep(.5)
        url = "https://pubchem.ncbi.nlm.nih.gov/rest/pug/"+kind+",".join(map(str, ids))+"/"+prop+"/JSON"
        result = requests.get(url, timeout=45)
        result.raise_for_status()
        return result.json()

    entries = {}
    for i in range(0, len(rows), 100):
        batch = [sid for sid, *_ in rows[i:i+100]]
        links = get("substance/sid/", batch, "cids")["InformationList"]["Information"]
        cids = {r["SID"]: r["CID"][0] for r in links if len(r.get("CID", [])) == 1}
        mols = get("compound/cid/", sorted(set(cids.values())), "property/SMILES,InChIKey")
        structures = {r["CID"]: r["SMILES"] for r in mols["PropertyTable"]["Properties"]}
        for sid in batch:
            cid = cids.get(sid)
            entries[str(sid)] = [cid, structures.get(cid)]
    path.write_text(json.dumps(entries))


def prepare(folder, output):
    rows = sample(folder)
    path = folder/"identities.json"
    if not path.exists():
        fetch(rows, path)
    mapping = json.loads(path.read_text())
    known = {r["scaffold"] for r in graph.release()[2].values()} | nam.external.known()[2]
    seen, counts = set(), Counter()
    with output.open("w", newline="") as f, rdBase.BlockLogs():
        writer = csv.writer(f, delimiter="\t", lineterminator="\n")
        writer.writerow(("sid","cid","raw_1um","raw_10um","pubchem_smiles","smiles","scaffold","status"))
        for sid, one, ten in rows:
            cid, raw = mapping[str(sid)]
            s, scaffold = "", ""
            if not cid or not raw:
                reason = "unresolved"
            elif not math.isfinite(ten) or ten == -50:
                reason = "ambiguous"
            elif "." in raw:
                reason = "multicomponent"
            elif not (s := canonical(raw)) or not graph.organ.supported(s):
                reason = "unsupported"
            else:
                try:
                    _, family, scaffold = nam.external.identity(s)
                except ValueError:
                    reason = "family_unresolved"
                else:
                    reason = ("overlap" if scaffold in known else "duplicate" if family in seen else "included")
                    seen.add(family)
            writer.writerow((sid, cid, one, ten, raw, s, scaffold, reason))
            counts[reason] += 1
    print(counts, sha256(output.read_bytes()).hexdigest())


if __name__ == "__main__":
    prepare(Path(sys.argv[1]), Path(sys.argv[2]))
