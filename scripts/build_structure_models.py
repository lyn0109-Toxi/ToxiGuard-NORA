"""Offline build of auditable local weights from curated FDA label/identity facts.

No network or untrusted pickle is used. Structure mapping must be performed and
audited separately. Scaffold-separated splits remain internal benchmark splits.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import io
from importlib.metadata import version
import json
from pathlib import Path
import platform
import sys

import numpy as np
import pandas as pd
from rdkit import Chem, rdBase
from rdkit.Chem.Scaffolds import MurckoScaffold
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import GridSearchCV, StratifiedGroupKFold

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nora.classification_validation import evaluate_binary_predictions
from nora.structure_prediction import ENGINE_VERSION, FINGERPRINT_SPEC, GROUPING_VERSION, MODEL_SCHEMA, MODEL_MAX_HEAVY_ATOMS, MODEL_MAX_MW, STANDARDIZATION_VERSION, _sigmoid, _similarities, calibration_logit, fingerprint_bits, fingerprint_hex, grouping_identity, parse_structure, raw_model_probability


SOURCES = {"liver": ("DILIrank 2.0", "간 · 임상 DILI concern", "Most + Less concern = 1; No concern = 0; ambiguous excluded"),
           "cardiac": ("DICTrank 2023", "심장 · 임상 DIC concern", "Most + Less concern = 1; No concern = 0; ambiguous excluded"),
           "kidney": ("DIRIL 2024", "신장 · 임상 nephrotoxicity concern", "Final My Findings (Toxicity): Nephrotoxic = 1; Non-Nephrotoxic = 0")}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def json_bytes(value) -> bytes:
    return (json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, indent=2) + "\n").encode("utf-8")


def prepare_rows(frame: pd.DataFrame, endpoint: str) -> tuple[list[dict], list[dict]]:
    included, excluded = [], []
    for _, row in frame.loc[frame.endpoint == endpoint].iterrows():
        identity = {"name": str(row.compound_name), "raw_record_id": str(row.get("raw_record_id", "")), "endpoint": endpoint}
        try:
            if row.label not in (0, 1):
                raise ValueError("No explicit binary source label.")
            structure = parse_structure(smiles=str(row.canonical_smiles))
            if structure["properties"]["unsupported_elements"] or structure["properties"]["radical_electrons"] or not structure["properties"]["carbon_atoms"]:
                raise ValueError("Outside supported organic small-molecule chemistry.")
            if structure["properties"]["molecular_weight"] > MODEL_MAX_MW or structure["properties"]["heavy_atoms"] > MODEL_MAX_HEAVY_ATOMS:
                raise ValueError("Outside small-molecule model scope (MW 1200 / 150 heavy atoms).")
            family = grouping_identity(structure["canonical_smiles"])
            mol = Chem.MolFromSmiles(family["family_smiles"])
            scaffold = MurckoScaffold.MurckoScaffoldSmiles(mol=mol, includeChirality=False) or "ACYCLIC"
            included.append({**identity, "label": int(row.label), "canonical_smiles": structure["canonical_smiles"],
                             "input_canonical_smiles": structure["input_canonical_smiles"], "scaffold": scaffold,
                             **family,
                             "source_id": str(row.source_id), "source_url": str(row.source_url),
                             "source_label": str(row.source_label), "raw_category": str(row.get("raw_category", row.source_label)),
                             "raw_file_sha256": str(row.get("raw_file_sha256", "")), "properties": structure["properties"],
                             "warnings": structure["warnings"], "pubchem_cid": str(row.get("pubchem_cid", ""))})
        except (ValueError, RuntimeError) as exc:
            excluded.append({**identity, "reason": str(exc)})
    groups = {}
    for row in included:
        groups.setdefault(row["canonical_smiles"], []).append(row)
    unique = []
    for canonical in sorted(groups):
        members = groups[canonical]
        if len({row["label"] for row in members}) != 1:
            excluded.extend({"name": row["name"], "raw_record_id": row["raw_record_id"], "endpoint": endpoint,
                             "reason": "conflicting_labels_after_parent_standardization"} for row in members)
            continue
        first = members[0]
        unique.append({**first, "name": " / ".join(sorted({row["name"] for row in members})),
                       "input_canonical_smiles": sorted({row["input_canonical_smiles"] for row in members}),
                       "source_record_ids": sorted({row["raw_record_id"] for row in members}),
                       "source_labels": sorted({row["source_label"] for row in members}),
                       "source_names": sorted({row["name"] for row in members}), "duplicate_source_rows": len(members)})
    family_labels = {}
    for row in unique:
        family_labels.setdefault(row["family_sha256"], set()).add(row["label"])
    conflicting_families = {family for family, labels in family_labels.items() if len(labels) > 1}
    retained = []
    for row in unique:
        if row["family_sha256"] in conflicting_families:
            excluded.append({"name": row["name"], "raw_record_id": row["raw_record_id"], "endpoint": endpoint,
                             "reason": "conflicting_labels_in_charge_tautomer_parent_family"})
        else:
            retained.append(row)
    return retained, excluded


def _splits(rows: list[dict], seed: int):
    y = np.asarray([row["label"] for row in rows], dtype=int)
    groups = np.asarray([row["scaffold"] for row in rows])
    if set(y) != {0, 1} or any(len(set(groups[y == label])) < 5 for label in (0, 1)):
        raise ValueError("Five-way scaffold splitting requires both classes in at least five distinct scaffold groups.")
    folds = list(StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=seed).split(np.zeros((len(rows), 1)), y, groups))
    test = folds[0][1]
    calibration = folds[1][1]
    train = np.asarray(sorted(set(range(len(rows))) - set(test) - set(calibration)), dtype=int)
    for label, indices in (("train", train), ("calibration", calibration), ("test", test)):
        if set(y[indices]) != {0, 1}:
            raise ValueError(f"The prespecified {label} scaffold partition does not contain both classes.")
    group_sets = [set(groups[indices]) for indices in (train, calibration, test)]
    if any(group_sets[i] & group_sets[j] for i, j in ((0, 1), (0, 2), (1, 2))):
        raise ValueError("Scaffold leakage across model partitions.")
    family_sets = [{rows[int(index)]["family_sha256"] for index in indices} for indices in (train, calibration, test)]
    if any(family_sets[i] & family_sets[j] for i, j in ((0, 1), (0, 2), (1, 2))):
        raise ValueError("Charge/tautomer family leakage across model partitions.")
    return train, calibration, test, y, groups


def build_model(rows: list[dict], endpoint: str, seed: int, data_hash: str, source_manifest: dict, source_manifest_hash: str) -> tuple[dict, dict]:
    train, calibration, test, y, groups = _splits(rows, seed)
    x = np.asarray([fingerprint_bits(row["canonical_smiles"]) for row in rows], dtype=np.uint8)
    inner = list(StratifiedGroupKFold(n_splits=3, shuffle=True, random_state=seed).split(x[train], y[train], groups[train]))
    for fitting, validating in inner:
        if set(y[train][fitting]) != {0, 1} or set(y[train][validating]) != {0, 1}:
            raise ValueError("Both classes are required in every development-only inner scaffold fold.")
        if set(groups[train][fitting]) & set(groups[train][validating]):
            raise ValueError("Inner scaffold groups overlap.")
    candidates = [("logistic", LogisticRegression(solver="lbfgs", max_iter=2000, random_state=seed), {"C": [.1, 1., 10.]}),
                  ("random_forest", RandomForestClassifier(n_estimators=200, max_depth=None, n_jobs=1, random_state=seed), {"min_samples_leaf": [1, 3]})]
    searches, selection_scores = [], []
    for model_type, estimator, grid in candidates:
        search = GridSearchCV(estimator, grid, scoring="average_precision", cv=inner, refit=True, n_jobs=1, error_score="raise")
        search.fit(x[train], y[train])
        searches.append((model_type, search))
        selection_scores.extend({"model_type": model_type, "parameters": parameters,
                                 "mean_ap": float(mean), "std_ap_not_ci": float(std)} for parameters, mean, std in zip(search.cv_results_["params"], search.cv_results_["mean_test_score"], search.cv_results_["std_test_score"]))
    model_type, search = max(searches, key=lambda item: item[1].best_score_)
    model = search.best_estimator_
    # Fixed sigmoid calibrator uses only the separate calibration partition.
    calibration_logits = np.asarray([calibration_logit(float(p)) for p in model.predict_proba(x[calibration])[:, 1]]).reshape(-1, 1)
    calibrator = LogisticRegression(C=1., solver="lbfgs", max_iter=1000, random_state=seed)
    raw_prediction = model.predict_proba(x[test])[:, 1]
    test_logit = np.asarray([calibration_logit(float(p)) for p in raw_prediction])
    calibrator.fit(calibration_logits, y[calibration])
    prediction = calibrator.predict_proba(test_logit.reshape(-1, 1))[:, 1]
    holdout = evaluate_binary_predictions(y[test].tolist(), prediction.tolist(), groups[test].tolist(), bootstrap_resamples=500, seed=seed)
    raw_holdout = evaluate_binary_predictions(y[test].tolist(), raw_prediction.tolist(), groups[test].tolist(), bootstrap_resamples=500, seed=seed)
    prevalence_probability = float(y[train].mean())
    baseline_holdout = evaluate_binary_predictions(y[test].tolist(), [prevalence_probability] * len(test), groups[test].tolist(), bootstrap_resamples=500, seed=seed)
    weights = {"kind": model_type, "calibrator": {"coefficient": float(calibrator.coef_[0, 0]), "intercept": float(calibrator.intercept_[0])},
               "calibration_input": "clipped_probability_logit", "calibration_epsilon": 1e-6}
    if model_type == "logistic":
        weights.update(coefficients=model.coef_[0].tolist(), intercept=float(model.intercept_[0]))
    else:
        trees = []
        for estimator in model.estimators_:
            tree = estimator.tree_
            counts = tree.value[:, 0, :]
            probabilities = counts[:, 1] / counts.sum(axis=1)
            trees.append({"left": tree.children_left.tolist(), "right": tree.children_right.tolist(),
                          "feature": tree.feature.tolist(), "threshold": tree.threshold.tolist(),
                          "positive_probability": probabilities.tolist()})
        weights["trees"] = trees
    manual_raw = np.asarray([raw_model_probability(value, weights) for value in x[test]])
    manual_calibrated = np.asarray([_sigmoid(weights["calibrator"]["coefficient"] * float(value) + weights["calibrator"]["intercept"]) for value in test_logit])
    parity = {"raw_max_absolute_error": float(np.max(np.abs(manual_raw - raw_prediction))),
              "calibrated_max_absolute_error": float(np.max(np.abs(manual_calibrated - prediction)))}
    if max(parity.values()) > 1e-12:
        raise ValueError("Portable model-weight parity check failed.")
    training_references = [{"name": rows[index]["name"], "canonical_smiles": rows[index]["canonical_smiles"],
                            "label": int(y[index]), "fingerprint_hex": fingerprint_hex(x[index])} for index in train]
    cal_similarities = [float(np.max(_similarities(x[index], training_references))) for index in calibration]
    similarity_threshold = max(.35, float(np.quantile(cal_similarities, .1, method="lower")))
    descriptor_names = ("molecular_weight", "logp", "tpsa", "heavy_atoms")
    descriptor_ranges = {name: {"min": float(min(rows[index]["properties"][name] for index in train)),
                                "max": float(max(rows[index]["properties"][name] for index in train))} for name in descriptor_names}
    partitions = {int(index): name for name, indices in (("train", train), ("calibration", calibration), ("test", test)) for index in indices}
    references = [{"name": row["name"], "canonical_smiles": row["canonical_smiles"], "input_canonical_smiles": row["input_canonical_smiles"],
                   "partition": partitions[index], "label": row["label"], "scaffold": row["scaffold"], "source_record_ids": row["source_record_ids"]}
                  for index, row in enumerate(rows)]
    for reference, row in zip(references, rows):
        reference.update(family_smiles=row["family_smiles"], family_sha256=row["family_sha256"], remaining_charged_atoms=row["remaining_charged_atoms"])
    normalized_hash = sha(json_bytes(references))
    training_code_hash = sha(Path(__file__).read_bytes() + (ROOT / "nora/structure_prediction.py").read_bytes())
    version_hash = sha(json_bytes({"data": normalized_hash, "code": training_code_hash, "seed": seed, "rdkit": rdBase.rdkitVersion}))[:12]
    counts = {name: {"n": int(len(indices)), "positive": int(y[indices].sum()), "negative": int(len(indices) - y[indices].sum()),
                     "scaffold_groups": len(set(groups[indices]))} for name, indices in (("train", train), ("calibration", calibration), ("test", test))}
    limitations = ["clinical_label_concern_not_measured_organ_toxicity_or_incidence", "no_concern_label_not_proof_of_safety",
                   "scaffold_holdout_is_internal_not_independent_institutional_external_validation", "mapped_approved_drug_dataset_not_unrestricted_novel_chemistry",
                   "similarity_threshold_is_engineering_diagnostic_not_regulatory_applicability_qualification", "sigmoid_fit_does_not_establish_individual_probability_calibration",
                   "individual_prediction_confidence_not_quantified", "threshold_0_5_is_prespecified_screening_choice", "no_noael_ld50_human_dose_or_evidence_role_inference"]
    if source_manifest.get("phase") != "complete":
        limitations.append("identity_mapping_incomplete_training_subset")
    if any(counts["test"][label] < 20 for label in ("positive", "negative")):
        limitations.append("small_heldout_class_support")
    if any(counts["calibration"][label] < 20 for label in ("positive", "negative")):
        limitations.append("small_calibration_class_support")
    metrics, baseline_metrics = holdout["metrics"], baseline_holdout["metrics"]
    auc = metrics["roc_auc"]
    if auc["ci_low"] is None or auc["ci_low"] <= .5:
        limitations.append("heldout_discrimination_not_demonstrated")
    if metrics["specificity"]["value"] == 0 or metrics["sensitivity"]["value"] == 0 or metrics["balanced_accuracy"]["value"] <= .5:
        limitations.append("limited_screening_discrimination")
    # Product diagnostic only: not an FDA acceptance criterion or a reason to
    # retune the prespecified decision threshold using this test partition.
    if metrics["specificity"]["value"] < .5:
        limitations.append("high_heldout_false_positive_rate_at_prespecified_threshold")
    if metrics["average_precision"]["value"] <= baseline_metrics["average_precision"]["value"]:
        limitations.append("heldout_point_estimate_not_above_prevalence_baseline")
    if metrics["brier_score"]["value"] >= baseline_metrics["brier_score"]["value"]:
        limitations.append("heldout_brier_not_better_than_prevalence_baseline")
    if weights["calibrator"]["coefficient"] < 0:
        limitations.append("calibration_reverses_score_order")
    summary = {"normalized_unique_structures": len(rows), "label_counts": {"positive": int(y.sum()), "negative": int(len(y) - y.sum())},
               "partition_counts": counts, "scaffold_overlap": 0, "parent_family_overlap": 0,
               "scaffold_policy": "Grouping-only ChargeParent + bounded canonical tautomer + no stereochemistry, then Bemis-Murcko; all acyclic structures share ACYCLIC. Remaining/permanent charges are preserved. Original charged/stereochemical features remain unchanged.",
               "selection": {"method": "development_only_3fold_scaffold_average_precision", "model_type": model_type, "parameters": search.best_params_, "candidate_scores": selection_scores,
                             "mean_ap": float(search.best_score_), "std_ap_not_ci": float(search.cv_results_["std_test_score"][search.best_index_])},
               "parity": parity}
    artifact = {"schema_version": MODEL_SCHEMA, "engine_version": ENGINE_VERSION, "model_id": f"nora-{endpoint}-fda-concern-ecfp-{model_type}",
                "model_version": "1.0.0+" + version_hash, "endpoint": endpoint, "endpoint_label": SOURCES[endpoint][1],
                "rdkit_version": rdBase.rdkitVersion, "standardization_version": STANDARDIZATION_VERSION, "grouping_version": GROUPING_VERSION, "fingerprint_spec": FINGERPRINT_SPEC,
                "weights": weights, "parameters": model.get_params(deep=False), "calibration_parameters": calibrator.get_params(deep=False),
                "training_references": training_references, "reference_identities": references,
                "holdout_metrics": holdout, "raw_holdout_metrics": raw_holdout, "baseline_holdout_metrics": baseline_holdout,
                "baseline_probability": prevalence_probability,
                "model_validation_status": "limited_internal_benchmark" if any(code in limitations for code in ("heldout_discrimination_not_demonstrated", "limited_screening_discrimination", "high_heldout_false_positive_rate_at_prespecified_threshold")) else "internal_benchmark_only",
                "scope": {"max_molecular_weight": MODEL_MAX_MW, "max_heavy_atoms": MODEL_MAX_HEAVY_ATOMS, "chemistry": "supported_single_organic_parent"},
                "applicability": {"similarity_threshold": similarity_threshold, "policy": "max_0.35_and_calibration_nearest_training_10th_percentile",
                                  "calibration_similarity_n": len(cal_similarities), "descriptor_ranges": descriptor_ranges},
                "source": {"dataset": SOURCES[endpoint][0], "label_policy": SOURCES[endpoint][2],
                           "source_ids": sorted({row["source_id"] for row in rows}), "urls": sorted({row["source_url"] for row in rows}),
                           "raw_file_sha256": sorted({row["raw_file_sha256"] for row in rows}), "curated_data_sha256": data_hash,
                           "normalized_data_sha256": normalized_hash, "data_manifest_sha256": source_manifest_hash,
                           "mapping_phase": source_manifest.get("phase"), "included_source_rows": len(rows),
                           "full_source_rows": source_manifest.get("source_rows", {}).get(endpoint),
                           "dictrank_source_discrepancy": source_manifest.get("dictrank_source_discrepancy") if endpoint == "cardiac" else None},
                "training_summary": summary, "training_code_sha256": training_code_hash, "seed": seed, "limitations": limitations,
                "software_versions": {"python": platform.python_version(), "rdkit": rdBase.rdkitVersion,
                                      **{name: version(name) for name in ("numpy", "pandas", "scipy", "scikit-learn")}}}
    audit = {"endpoint": endpoint, "summary": summary, "standardized_structures": references,
             "source_labels": [{"name": row["name"], "source_labels": row["source_labels"], "input_canonical_smiles": row["input_canonical_smiles"],
                                "standardization_warnings": row["warnings"], "duplicate_source_rows": row["duplicate_source_rows"]} for row in rows]}
    json.dumps(artifact, allow_nan=False)
    return artifact, audit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--data-manifest", type=Path)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "assets/structure_models")
    parser.add_argument("--seed", type=int, default=20261214)
    parser.add_argument("--endpoints", nargs="+", choices=tuple(SOURCES), default=list(SOURCES))
    parser.add_argument("--allow-partial", action="store_true", help="Development-only build; incomplete mapping is prominently recorded.")
    args = parser.parse_args()
    manifest_path = args.data_manifest or args.input.parent.parent / "data_manifest.json"
    input_bytes, manifest_bytes = args.input.read_bytes(), manifest_path.read_bytes()
    source_manifest = json.loads(manifest_bytes)
    if source_manifest.get("curated_sha256") != sha(input_bytes):
        parser.error("Curated CSV checksum does not match the source manifest. Use one frozen, consistent source snapshot.")
    if source_manifest.get("phase") != "complete" and not args.allow_partial:
        parser.error("Identity mapping is incomplete. Finish source mapping, or use --allow-partial only for a development artifact.")
    frame = pd.read_csv(io.BytesIO(input_bytes), keep_default_na=False)
    required = {"endpoint", "source_id", "compound_name", "canonical_smiles", "label", "source_label", "source_url"}
    if required - set(frame.columns):
        parser.error("Curated input is missing required provenance / structure / label fields.")
    if isinstance(args.seed, bool) or not 0 <= args.seed < 2**32:
        parser.error("Seed must be between 0 and 4294967295.")
    output, audits, model_manifest = {}, {}, {}
    for endpoint in args.endpoints:
        rows, excluded = prepare_rows(frame, endpoint)
        artifact, audit = build_model(rows, endpoint, args.seed, sha(input_bytes), source_manifest, sha(manifest_bytes))
        audit["excluded"] = excluded
        output[endpoint] = (json.dumps(artifact, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
        audits[endpoint] = audit
        model_manifest[endpoint] = {"file": f"{endpoint}.json", "sha256": sha(output[endpoint]), "model_version": artifact["model_version"],
                                    "dataset": artifact["source"]["dataset"], "summary": artifact["training_summary"]}
        metrics = artifact["holdout_metrics"]["metrics"]
        print(json.dumps({"endpoint": endpoint, "structures": len(rows), "excluded": len(excluded),
                          "split": artifact["training_summary"]["partition_counts"], "auroc": metrics["roc_auc"], "ap": metrics["average_precision"]}, ensure_ascii=False), flush=True)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for endpoint, data in output.items():
        (args.output_dir / f"{endpoint}.json").write_bytes(data)
    audit_bytes = json_bytes(audits)
    (args.output_dir / "data_processing_audit.json").write_bytes(audit_bytes)
    (args.output_dir / "source_data_manifest.json").write_bytes(manifest_bytes)
    fact_columns = [name for name in ("endpoint", "source_id", "compound_name", "raw_record_id", "source_row", "source_sheet", "source_label", "raw_category", "label", "source_name", "source_version", "source_url", "raw_file_sha256", "pubchem_cid", "canonical_smiles", "pubchem_inchikey", "identity_match", "identity_source_record", "identity_query_url", "structure_source") if name in frame.columns]
    source_records = json_bytes({"scope": "FDA label and chemical-identity facts only; no DrugBank descriptions or product prose", "curated_data_sha256": sha(input_bytes), "records": frame[fact_columns].to_dict("records")})
    (args.output_dir / "source_records.json").write_bytes(source_records)
    packaged_manifest = {"schema_version": "nora-structure-model-manifest-1", "engine_version": ENGINE_VERSION,
                         "built_at_utc": datetime.now(timezone.utc).isoformat(), "rdkit_version": rdBase.rdkitVersion,
                         "data_sha256": sha(input_bytes), "source_data_manifest_sha256": sha(manifest_bytes),
                         "data_processing_audit_sha256": sha(audit_bytes), "mapping_phase": source_manifest.get("phase"), "models": model_manifest}
    packaged_manifest["source_records_sha256"] = sha(source_records)
    (args.output_dir / "manifest.json").write_bytes(json_bytes(packaged_manifest))


if __name__ == "__main__":
    main()
