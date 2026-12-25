"""Structure-linked evidence for review. Never train on a case or edit an assessment."""
from __future__ import annotations

import json

from . import structure_prediction as engine
from .exposure_comparison import compare_exposure_concentrations
from .nme_validation import ORGANS, records, DIGEST
from .structure_prediction_service import validate_structure_runs


DILIMAP = "https://dilimap.s3.amazonaws.com/public/data/"
STUDY = "https://doi.org/10.1038/s41467-025-65690-3"
DAILYMED = "https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid="
SOURCE_HASH = {
    "compound_Cmax_values.csv":"2423f7dfe293f6d63f56a5dfd7e45c0ca4b9b899ea0cd433b2c2b59777a5c40d",
    "compound_cell_viability_IC10.csv":"b882f6661d04c164ac86ffdc33c0379705bef49a65e5f097e24bd752ac350275",
    "compound_DILI_labels.csv":"1a62b46207bc48d538c0f7b9b565b75926b6d3993ef81070f8a51addb4a9ca08",
}
CASES = {
    "Simvastatin": {
        "name":"Simvastatin acid", "cid":64718, "inchikey":"XWLXKKNPFMNSFA-HGQWONQESA-N",
        "smiles":"CCC(C)(C)C(=O)O[C@H]1C[C@@H](C)C=C2C=C[C@H](C)[C@H](CC[C@@H](O)C[C@@H](O)CC(=O)O)[C@H]21",
        "parent":"CCC(C)(C)C(=O)O[C@H]1C[C@@H](C)C=C2C=C[C@H](C)[C@H](CC[C@@H]3C[C@@H](O)CC(=O)O3)[C@H]21",
        "target":"HMG-CoA reductase", "target_analyte":"metabolite",
        "source":DAILYMED+"d053fee4-b797-4a82-8865-0b4d08b14990",
        "cmax":0.023890867, "exposure_row":243, "ic10":2.93, "ic20":7.21, "assay_row":245,
    },
    "Celecoxib": {
        "name":"4′-Hydroxycelecoxib", "cid":9908776, "inchikey":"ICRSYPPLGADZKA-UHFFFAOYSA-N",
        "smiles":"NS(=O)(=O)c1ccc(-n2nc(C(F)(F)F)cc2-c2ccc(CO)cc2)cc1",
        "parent":"Cc1ccc(-c2cc(C(F)(F)F)nn2-c2ccc(S(N)(=O)=O)cc2)cc1",
        "target":"COX-2", "target_analyte":"parent",
        "source":DAILYMED+"0e8484a8-04a6-4be3-8c5c-1883b0490d53",
        "target_source":DAILYMED+"59f495e8-3cea-9d98-e063-6394a90a89d4",
        "cmax":2.5, "exposure_row":45, "ic10":262.68, "ic20":312.24, "assay_row":45,
    },
}


def encode(report):
    return json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2).encode()


def _prediction(parsed, name):
    """Do not substitute a memorized score when a compound is known."""
    report = engine.predict_structure(parsed)
    rows = []
    for row in report["endpoints"]:
        k = row["key"]
        if k not in ORGANS:
            continue
        status, score, domain, ref = "not_assessed", None, None, None
        if row["status"] == "predicted":
            match = row["reference_match"]
            if match["matched"]:
                r = next(x for x in records()["oof"] if x["smiles"] == parsed["canonical_smiles"] and x["organ"] == k)
                status, score, domain, ref = "OOF-"+str(r["fold"]), r["baseline_score"], r["inside"], r["reference"]
            elif match["family_matched"]:
                status = "related_reference"
            else:
                status, score = "frozen", row["score"]
                domain = row["applicability"]["status"] == "inside"
        rows.append({"organ":k, "score":score, "method":status, "inside":domain, "reference":ref,
                     "model_sha256":row.get("model_artifact_sha256")})
    return {"name":name,"smiles":parsed["canonical_smiles"],"structure_sha256":parsed["structure_sha256"],
            "inchikey":parsed["inchikey"],"warnings":parsed["warnings"],"predictions":rows}


def _required(value, limit=500):
    if not isinstance(value,str) or not value.strip() or len(value)>limit:
        raise ValueError("Missing or invalid evidence metadata")
    return value.strip()


def review(parent, name, *, endpoint, metabolite=None, target=None, concentrations=None):
    if endpoint not in ORGANS:
        raise ValueError("Unsupported endpoint")
    species = {"parent":_prediction(parent, _required(name,2000))}
    if metabolite is not None:
        m = engine.parse_structure(smiles=_required(metabolite["smiles"],engine.MAX_SMILES_LENGTH))
        if ("multiple_fragments_parent_only_not_salt_or_mixture_prediction" in m["warnings"]
                or m["properties"]["unsupported_elements"] or m["properties"]["radical_electrons"]
                or engine.grouping_identity(m["canonical_smiles"])["family_sha256"] ==
                   engine.grouping_identity(parent["canonical_smiles"])["family_sha256"]):
            raise ValueError("Provide a distinct, supported single metabolite")
        species["metabolite"] = dict(_prediction(m, _required(metabolite["name"])),
                                     source=_required(metabolite["source"],2000))
    pharmacology = None
    if target is not None:
        if target["analyte"] not in species:
            raise ValueError("Target analyte not present")
        pharmacology = {"analyte":target["analyte"],"target":_required(target["target"]),
                        "source":_required(target["source"],2000),"role":"pharmacology_only"}
    comparison = None
    if concentrations is not None:
        if concentrations.get("endpoint_key") != endpoint:
            raise ValueError("Mismatched endpoint")
        keys = [concentrations[k].get("analyte") for k in ("assay","human")]
        if keys[0] != keys[1] or keys[0] not in species:
            raise ValueError("Analyte mismatch")
        binding = species[keys[0]]
        comparison = compare_exposure_concentrations(dict(concentrations, compound_name=binding["name"],
                                                       structure_sha256=binding["structure_sha256"]))
    flags=[]
    for owner, item in species.items():
        row=next(r for r in item["predictions"] if r["organ"]==endpoint)
        if row["inside"] is not True:
            flags.append({"analyte":owner,"reason":"domain"})
        if row["reference"] is not None and (row["score"]>=.5) != row["reference"]:
            flags.append({"analyte":owner,"reason":"reference_conflict"})
    linked=None
    if comparison and comparison["status"]=="calculated_conditional":
        linked=comparison["input_context"]["human"]["analyte"]
    for owner in species:
        if owner != linked:
            flags.append({"analyte":owner,"reason":"no_unbound_pair"})
    return {"schema":"ntr-linked-review-1","endpoint_key":endpoint, "structures":species,
            "review_flags":flags, "oof_release":DIGEST,
            "pharmacology":pharmacology,"comparison":comparison,"threshold":.5,
            "interpretation":"separate_structure_predictions_and_source_evidence",
            "individual_risk":None,"safety_decision":None,"noael":None,
            "assessment_inputs_changed":False,"evidence_role_changed":False}


def saved_review(run, **options):
    validate_structure_runs([run],run["project_id"])
    saved=run["structure"]
    parent=engine.parse_structure(smiles=saved["input_canonical_smiles"])
    if parent["structure_sha256"] != run["structure_sha256"] or parent["input_properties"]["fragment_count"]!=1:
        raise ValueError("Parent identity requires review")
    if options.get("concentrations") is not None:
        options["concentrations"]=dict(options["concentrations"],project_id=run["project_id"],run_id=run["run_id"])
    result=review(parent,run["candidate_label"],**options)
    result["source_run"]={k:run[k] for k in ("project_id","run_id","structure_sha256","report_sha256")}
    result["provenance"]="user_supplied_sources_unverified"
    return result


def public_review(name):
    item=CASES[name]
    data=review(engine.parse_structure(smiles=item["parent"]),name,endpoint="liver",metabolite=item,
                target={"target":item["target"],"analyte":item["target_analyte"],
                        "source":item.get("target_source",item["source"])})
    if data["structures"]["metabolite"]["inchikey"]!=item["inchikey"]:
        raise ValueError("Metabolite release mismatch")
    data["structures"]["metabolite"]["pubchem"]="https://pubchem.ncbi.nlm.nih.gov/compound/"+str(item["cid"])
    data["public_observations"]={
        "analyte":"parent","study":STUDY,"source_file_sha256":SOURCE_HASH,
        "exposure":{"metric":"Cmax_median","basis":"total","unit":"uM","value":item["cmax"],
                    "source":DILIMAP+"compound_Cmax_values.csv","row":item["exposure_row"]},
        "assay":{"system":"primary human hepatocytes","readout":"cell viability","unit":"uM",
                 "IC10":item["ic10"],"IC20":item["ic20"],"unbound_confirmed":False,
                 "source":DILIMAP+"compound_cell_viability_IC10.csv","row":item["assay_row"]},
        "ratio":None,"withheld":"no_matched_unbound_pair","metabolite_exposure":None}
    data["provenance"]="public_example_not_external_validation"
    return data
