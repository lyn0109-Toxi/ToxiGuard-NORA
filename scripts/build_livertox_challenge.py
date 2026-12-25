"""Rebuild the LiverTox reference challenge. Network access only for public ingredient names."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import prepare_structure_data as prep
from nora.public_https import public_ssl_context

HASHES = {
    "LiverTox.csv": "588ab8da6fd8849df11bca7fc965e4c24467cb1f696066257bc639ba87d17a32",
    "dilirank_2.xlsx": "1ca1352ff727af68e68e250eae2ed775bca8492335140ac0afd2233248694993",
}
PLAN_HASH = "4e575931391b4115dd31a31c1caa17ff16d00c30349b438a17f2a664782b401d"


def checked_source(directory):
    for file, expected in HASHES.items():
        if sha256((directory/file).read_bytes()).hexdigest() != expected:
            raise ValueError("Source release does not match the protocol: " + file)
    if sha256((ROOT/"docs/LIVERTOX_PROTOCOL_KR.md").read_bytes()).hexdigest() != PLAN_HASH:
        raise ValueError("Analysis plan changed")
    fda = pd.read_excel(directory/"dilirank_2.xlsx", sheet_name="version 2", header=1, nrows=1336)
    tokens = {s for name in fda.CompoundName for s in re.findall("[a-z-]+", prep.norm(name))}
    with (directory/"LiverTox.csv").open(encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    queries, exclusions = [], {}
    for i,r in enumerate(rows, 2):
        name = r["Ingredient"].strip()
        category = r["Likelihood Score"].strip().upper()
        if r["Drug"] != "1" or r["In LiverTox"] != "1":
            reason = "not_listed_drug"
        elif category not in ("A", "B", "C", "E"):
            reason = "uncertain_grade"
        elif not re.fullmatch("[A-Za-z-]+", name) or prep.name_exclusion(name) or r["Type of Agent "].strip() != "P":
            reason = "non_single_or_unsupported_name"
        elif prep.norm(name) in tokens:
            reason = "dilirank_name"
        else:
            queries.append({"name":name, "grade":category, "year":r["Year Approved"].strip(), "row":i})
            continue
        exclusions[i] = reason
    return queries, exclusions


def fetch(directory):
    rows, _ = checked_source(directory)
    cache = directory/"pubchem"
    cache.mkdir(exist_ok=True)
    prep.CACHE = cache
    original = prep.urlopen
    context = public_ssl_context()
    prep.urlopen = lambda request, timeout: original(request, timeout=timeout, context=context)
    try:
        with ThreadPoolExecutor(max_workers=3) as pool:
            for i,result in enumerate(pool.map(prep.exact_name_map, [r["name"] for r in rows]),1):
                print(i,len(rows),result["query"],result["status"],flush=True)
    finally:
        prep.urlopen = original


def build(directory):
    from nora import livertox_challenge as study
    from nora.nme_validation import engine, bundle, DIGEST
    rows, drops = checked_source(directory)
    prep.CACHE, prep.OFFLINE = directory/"pubchem", True
    candidates = defaultdict(list)
    audit = []
    for item in rows:
        i = item["row"]
        hit = prep.exact_name_map(item["name"])
        if hit["query_normalized"] != prep.norm(item["name"]):
            raise ValueError("Mismatched PubChem entry")
        if hit["status"] != "matched":
            if hit["status"].startswith("provider_") and hit["status"] != "provider_http_404":
                raise ValueError("Provider incomplete for "+item["name"])
            drops[i] = hit["status"]
            continue
        prop = hit["property"]
        issue = prep.structure_exclusion(prop)
        if issue:
            drops[i] = issue
            continue
        try:
            parsed = engine.parse_structure(smiles=prop["SMILES"])
            ids = study.identity(parsed["canonical_smiles"])
        except (ValueError, RuntimeError):
            drops[i] = "invalid_structure"
            continue
        reason = study.overlap(ids)
        if reason:
            drops[i] = reason
            continue
        candidates[ids[1]].append(dict(item, cid=prop["CID"], key=prop["InChIKey"],
                                      smiles=ids[0], family=ids[1], scaffold=ids[2]))
    cases = []
    for group in candidates.values():
        if len({study.label(r["grade"]) for r in group}) != 1:
            drops.update({r["row"]:"conflicting_family" for r in group})
            continue
        drops.update({r["row"]:"duplicate_family" for r in group[1:]})
        first = group[0]
        result = study.screen(first["smiles"])
        if result is None:
            drops[first["row"]] = "not_assessed"
            continue
        cases.append(dict(first, **result))
    for i in range(2,len(drops)+len(cases)+2):
        audit.append({"csv_row":i,"disposition":drops.get(i, "evaluated")})
    if {r["row"] for r in cases} != {r["csv_row"] for r in audit if r["disposition"]=="evaluated"}:
        raise ValueError("Unaccounted source records")
    (directory.parent/"audit.csv").write_bytes(study_export(audit))
    return dict(schema="ntr-livertox-1", protocol=PLAN_HASH, sources=HASHES, source_rows=len(audit),
                excluded=dict(Counter(drops.values())), threshold=.5, model=bundle()[1]["models"]["liver"]["sha256"],
                frozen_comparison=DIGEST, cases=cases, external_validation_complete=False)


def study_export(audit):
    from nora.nme_validation import export_cases
    return export_cases(audit)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw", type=Path, default=ROOT/"validation_reports"/"nme23"/"raw")
    parser.add_argument("--fetch-pubchem", action="store_true")
    args = parser.parse_args()
    if args.fetch_pubchem:
        fetch(args.raw)
    data = build(args.raw)
    payload = (json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)+"\n").encode()
    (args.raw.parent/"livertox_challenge.json").write_bytes(payload)
    print(len(data["cases"]),data["excluded"],sha256(payload).hexdigest())
