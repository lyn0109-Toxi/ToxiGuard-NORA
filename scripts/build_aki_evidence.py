"""Offline extraction of public kidney controls and cell viability endpoints.

The external control labels never enter fitting, scoring or queue selection.
Run with the source directory described in docs/AKI_KR.md.
"""
from collections import Counter
import csv
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile

from pypdf import PdfReader
from rdkit import Chem, rdBase

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nora import renal_analogues as a, organ_nams
from scripts.build_nam_fusion import canonical

PIN = {
    "omopReferenceSet.rda": "8d0964fce92c557d98cb751ec2aea7c1e3e1643696231a177128579a5662fa15",
    "euadrReferenceSet.rda": "5cea251e7ab03a232f871abfb448655b8474ffab325bb19b4fbae8d139203c32",
    "omopReferenceSet.csv": "2f885212d00c629a40729cf0b7f5a3b0734909ae37a67d126c996cf76d63a122",
    "euadrReferenceSet.csv": "344d4232cdfb47a58eb45af87db0902b783673858d32dd9d778d82e1a83dd778",
    "pc": "ae5ed8990bf6f665e0a10ac8580d1257ce1ac27b875aa021c199f883f4ec3199",
    "cas": "23bdf7eda3eb3669a024313b2f10435d918d2e341f9bbbe2d19e14a9c86def1f",
    "s1.zip": "e4c0e543882a37f86e9c2fdc7ea69353d35c4f9c05390eb3128647e84d2a0da5",
    "table_pdf": "ed10b55139c2d349f424106e01e81cc244c1eef8e4520836e77ee41988037ad3",
}
SKIP = {"amylases", "endopeptidases", "simethicone", "cosyntropin", "darbepoetin alfa",
        "infliximab", "lipase", "vitamin a", "capreomycin", "benzonatate", "tetrahydrocannabinol"}
ALIASES = {"chlorazepate": "clorazepate", "cyclosporine": "cyclosporin a", "ibuprofen": "ibuprofen, (+-)-",
           "mefenamate": "mefenamic acid", "methenamine": "hexamethylenetetramine",
           "sodium phosphate, monobasic": "monosodium phosphate"}
CELLS = ["ciPTEC-OAT1", "ciPTEC", "TERT1-OAT1", "TERT1", "HEK293-OAT1", "HEK293",
         "Lonza #340", "Lonza #405", "HepG2"]


def verify(folder):
    for key, pin in PIN.items():
        h = sha256()
        if key in ("pc", "cas"):
            for path in sorted((folder/key).glob("*.json")):
                h.update(path.name.encode()+b"\0"+path.read_bytes())
        elif key == "table_pdf":
            with ZipFile(folder/"s1.zip") as z:
                h.update(z.read("Sakolish et al Supplemental Tables and Figures.pdf"))
        else:
            h.update((folder/key).read_bytes())
        if h.hexdigest() != pin:
            raise ValueError(f"Unexpected release of {key}")


def lookup(folder, name, source="pc"):
    payload = json.loads((folder/source/(name.lower()+".json")).read_bytes())
    rows = payload["PropertyTable"]["Properties"]
    if len(rows) != 1:
        return None
    row, name = rows[0], name.lower()
    if source == "pc" and row["Title"].lower() != ALIASES.get(name, name):
        raise ValueError("Unexpected drug identity")
    if Chem.MolToInchiKey(Chem.MolFromSmiles(row["SMILES"])) != row["InChIKey"]:
        raise ValueError("PubChem connectivity mismatch")
    return row


def describe(folder, name, kidney, prior):
    if name in SKIP:
        return dict(status="ambiguous_or_complex")
    hit = lookup(folder, name)
    if not hit:
        return dict(status="ambiguous_pubchem")
    fields = dict(cid=hit["CID"], inchikey=hit["InChIKey"], pubchem_title=hit["Title"])
    if "." in hit["SMILES"]:
        return dict(fields, status="mixture_or_salt")
    s = canonical(hit["SMILES"])
    if not s or not organ_nams.supported(s):
        return dict(fields, status="unsupported")
    try:
        ids = a.nam.external.identity(s)
    except ValueError:
        return dict(fields, status="family_unresolved")
    fields.update(smiles=s, family=ids[1], scaffold=ids[2])
    for cohort, keys in (("diril", kidney), ("shi", prior)):
        for key, value, seen in zip(("structure", "family", "scaffold"), ids, keys, strict=True):
            if value in seen:
                return dict(fields, status=cohort+"_"+key)
    return dict(fields, status="eligible", other_organ_overlap=a.nam.external.overlap(ids))


def controls(folder):
    def keys(rows):
        return [set(col) for col in zip(*(a.nam.external.identity(r["smiles"]) for r in rows), strict=True)]
    kidney = keys([r for r in a.nam.replay.records()["oof"] if r["organ"] == "kidney"])
    prior = keys(a.renal.cases("external"))
    rows = []
    for key, source, expected in (("omop", "OMOP", 88), ("euadr", "EU-ADR", 10)):
        with (folder/(key+"ReferenceSet.csv")).open(encoding="utf-8") as f:
            pairs = [(i, r) for i, r in enumerate(csv.DictReader(f), 1) if r["outcomeId"] == "500000401"]
        if len(pairs) != expected:
            raise ValueError("Source coverage changed")
        for i, r in pairs:
            name = r["exposureName"].strip()
            record = dict(source=source, record=i, name=name, source_ids=r["exposureId"],
                          reference={"1": 1, "0": 0}[r["groundTruth"]])
            record.update(describe(folder, name.lower(), kidney, prior))
            rows.append(record)
    counts = Counter(r["family"] for r in rows if r["status"] == "eligible")
    for r in rows:
        if r["status"] == "eligible" and counts[r["family"]] > 1:
            r["status"] = "duplicate_family"
    return rows


def measurements(folder):
    with ZipFile(folder/"s1.zip") as z:
        doc = PdfReader(BytesIO(z.read("Sakolish et al Supplemental Tables and Figures.pdf")))
    text = doc.pages[0].extract_text()
    cas = dict(re.findall(r"(?m)^([A-Za-z]+)\s+(\d+-\d\d-\d) ", doc.pages[2].extract_text()))
    if "72h" not in text or len(cas) != 12:
        raise ValueError("Sheet layout changed")
    rows = []
    for name, number in cas.items():
        lines = re.findall(r"(?m)^\*?"+name+r" ([\d .]+)$", text)
        values = [[float(x) for x in line.split()] for line in lines]
        if len(values) != 2 or any(len(row) != len(CELLS) for row in values):
            raise ValueError(f"Missing endpoints for {name}")
        entry = dict(name=name, cas=number, ic10=values[0], ec50=values[1])
        if name in ("Cisplatin", "Carboplatin", "Gentamicin"):
            entry.update(status="metal_or_mixture")
        else:
            hit, check = lookup(folder, name), lookup(folder, number, "cas")
            if not hit or not check or hit["CID"] != check["CID"] or hit["InChIKey"] != check["InChIKey"]:
                entry.update(status="identity_mismatch")
            else:
                s = canonical(hit["SMILES"])
                if not s or "." in hit["SMILES"]:
                    raise ValueError("Expected a single molecular structure")
                entry.update(status="matched", cid=hit["CID"], smiles=s, inchikey=hit["InChIKey"])
        rows.append(entry)
    return rows


def build(folder, dest):
    verify(folder)
    obj = dict(release=1, rdkit=rdBase.rdkitVersion, sha256=PIN, parents=[a.SHA, *a.PARENTS],
               controls=controls(folder), cells=CELLS, measurements=measurements(folder))
    raw = (json.dumps(obj, allow_nan=False, separators=(",", ":"))+"\n").encode()
    dest.write_bytes(raw)
    kept = [x for x in obj["controls"] if x["status"] == "eligible"]
    print(sha256(raw).hexdigest(), Counter(x["status"] for x in obj["controls"]))
    print("Eligible", len(kept), "Strict", sum(not x["other_organ_overlap"] for x in kept))


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]))
