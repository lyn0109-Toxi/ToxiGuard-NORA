"""Local, source-audited small-molecule screening from bounded structures.

Only packaged JSON weights are used. A model score is a benchmark concern-class
estimate, not a measured toxicity, human probability of injury, or safety claim.
"""
from __future__ import annotations

import hashlib
import io
import json
import math
from functools import lru_cache
from pathlib import Path
import re

import numpy as np
from PIL import Image, PngImagePlugin
from rdkit import Chem, rdBase
from rdkit.Chem import Crippen, Descriptors, Lipinski, rdDepictor, rdFingerprintGenerator, rdMolDescriptors
from rdkit.Chem.Draw import rdMolDraw2D
from rdkit.Chem.MolStandardize import rdMolStandardize

from .endpoint_profiles import PROFILE_BY_KEY


ENGINE_VERSION = "nora-local-structure-1.0"
STANDARDIZATION_VERSION = "rdkit-cleanup-fragment-parent-1.0"
GROUPING_VERSION = "charge-parent-tautomer-family-1.0"
MODEL_SCHEMA = "nora-structure-model-1"
MODEL_DIR = Path(__file__).resolve().parents[1] / "assets" / "structure_models"
MAX_SDF_BYTES, MAX_SDF_RECORDS, MAX_SMILES_LENGTH = 1_000_000, 20, 12_000
MAX_ATOMS, MAX_BONDS = 512, 1024
MODEL_MAX_MW, MODEL_MAX_HEAVY_ATOMS = 1200., 150
FINGERPRINT_SPEC = {"type": "Morgan", "radius": 2, "n_bits": 2048, "include_chirality": True, "bit_order": "little"}
SUPPORTED_ELEMENTS = {1, 5, 6, 7, 8, 9, 14, 15, 16, 17, 34, 35, 53}
SIMPLE_COUNTERIONS = {"Cl", "[Cl-]", "Br", "[Br-]", "I", "[I-]", "[Na+]", "[K+]", "[Li+]", "[Ca+2]", "[Mg+2]", "O",
                      "O=S(=O)([O-])[O-]", "O=S(=O)(O)O", "O=P([O-])([O-])[O-]", "O=P(O)(O)O"}
_GENERATOR = rdFingerprintGenerator.GetMorganGenerator(radius=2, fpSize=2048, includeChirality=True)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sdf_blocks(data: bytes) -> list[bytes]:
    if not isinstance(data, bytes) or not data or len(data) > MAX_SDF_BYTES or b"\x00" in data:
        raise ValueError("Provide a nonempty SDF of at most 1 MB without NUL bytes.")
    blocks = [block for block in re.split(br"(?m)^\$\$\$\$[ \t]*\r?(?:\n|$)", data) if block.strip()]
    if not 1 <= len(blocks) <= MAX_SDF_RECORDS:
        raise ValueError("An SDF may contain at most 20 records; select a record explicitly.")
    return blocks


def inspect_sdf_records(sdf_bytes: bytes) -> list[dict]:
    """List bounded record names without trusting or executing SDF properties."""
    records = []
    for index, block in enumerate(_sdf_blocks(sdf_bytes)):
        # Preserve the actual first line; an SDF title may legitimately be empty.
        lines = block.splitlines()
        name = (lines[0].decode("utf-8", errors="replace") if lines else "").strip()
        records.append({"index": index, "name": name[:120] or f"Record {index + 1}"})
    return records


def _validate_molecule(mol: Chem.Mol | None) -> Chem.Mol:
    if mol is None or not mol.GetNumAtoms() or mol.GetNumAtoms() > MAX_ATOMS or mol.GetNumBonds() > MAX_BONDS:
        raise ValueError("The structure is invalid or exceeds 512 atoms / 1024 bonds.")
    if any(atom.GetAtomicNum() == 0 or atom.HasQuery() for atom in mol.GetAtoms()) or any(bond.HasQuery() for bond in mol.GetBonds()):
        raise ValueError("Query structures, wildcards and unspecified atoms are not supported.")
    try:
        Chem.SanitizeMol(mol)
        mol = Chem.RemoveHs(mol)
    except (RuntimeError, ValueError) as exc:
        raise ValueError("The structure failed chemical valence/aromaticity checks.") from exc
    for atom in mol.GetAtoms():
        atom.SetAtomMapNum(0)
    return mol


def _properties(mol: Chem.Mol) -> dict:
    return {"formula": rdMolDescriptors.CalcMolFormula(mol), "molecular_weight": float(Descriptors.MolWt(mol)),
            "logp": float(Crippen.MolLogP(mol)), "tpsa": float(rdMolDescriptors.CalcTPSA(mol)),
            "heavy_atoms": int(mol.GetNumHeavyAtoms()), "atoms": int(mol.GetNumAtoms()), "bonds": int(mol.GetNumBonds()),
            "h_bond_donors": int(Lipinski.NumHDonors(mol)), "h_bond_acceptors": int(Lipinski.NumHAcceptors(mol)),
            "rotatable_bonds": int(Lipinski.NumRotatableBonds(mol)), "formal_charge": int(Chem.GetFormalCharge(mol)),
            "fragment_count": len(Chem.GetMolFrags(mol)),
            "carbon_atoms": sum(atom.GetAtomicNum() == 6 for atom in mol.GetAtoms()),
            "radical_electrons": int(sum(atom.GetNumRadicalElectrons() for atom in mol.GetAtoms())),
            "unsupported_elements": sorted({atom.GetSymbol() for atom in mol.GetAtoms() if atom.GetAtomicNum() not in SUPPORTED_ELEMENTS})}


def parse_structure(*, smiles: str | None = None, sdf_bytes: bytes | None = None, record_index: int | None = None) -> dict:
    """Parse one explicit candidate and retain parent-standardization provenance.

    Parent extraction is disclosed; it does not establish safety of a salt,
    mixture, formulation or product. Unsupported chemistry can be pictured but
    receives no model inference.
    """
    if (smiles is None) == (sdf_bytes is None):
        raise ValueError("Provide either SMILES or SDF, not both.")
    input_name = ""
    if smiles is not None:
        if not isinstance(smiles, str) or not smiles.strip() or len(smiles) > MAX_SMILES_LENGTH or any(ord(char) < 32 for char in smiles.strip()):
            raise ValueError("Provide one SMILES string of at most 12000 characters without control characters.")
        if record_index not in (None, 0) or isinstance(record_index, bool):
            raise ValueError("A SMILES input has only record 0.")
        params = Chem.SmilesParserParams()
        params.sanitize, params.removeHs, params.parseName, params.allowCXSMILES = False, False, False, False
        with rdBase.BlockLogs():
            mol = Chem.MolFromSmiles(smiles.strip(), params)
        raw, input_format, count, selected_index = smiles.encode("utf-8"), "smiles", 1, 0
    else:
        blocks = _sdf_blocks(sdf_bytes)
        count = len(blocks)
        if record_index is None:
            if count != 1:
                raise ValueError("Select a record index explicitly for a multi-record SDF.")
            record_index = 0
        if isinstance(record_index, bool) or not isinstance(record_index, int) or not 0 <= record_index < count:
            raise ValueError("The selected SDF record index is out of range.")
        block = blocks[record_index]
        lines = block.splitlines()
        # A counts-line check bounds work before RDKit sanitizes a large graph.
        if len(lines) >= 4 and b"V2000" in lines[3]:
            try:
                if int(lines[3][:3]) > MAX_ATOMS or int(lines[3][3:6]) > MAX_BONDS:
                    raise ValueError("SDF counts exceed the supported atom/bond limit.")
            except (ValueError, TypeError) as exc:
                raise ValueError("Invalid or excessive SDF counts.") from exc
        v3000 = re.search(br"M  V30 COUNTS\s+(\d+)\s+(\d+)", block)
        if v3000 and (int(v3000[1]) > MAX_ATOMS or int(v3000[2]) > MAX_BONDS):
            raise ValueError("SDF counts exceed the supported atom/bond limit.")
        try:
            text = block.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("SDF text must use UTF-8 / ASCII encoding.") from exc
        with rdBase.BlockLogs():
            mol = Chem.MolFromMolBlock(text, sanitize=False, removeHs=False, strictParsing=True)
        raw, input_format, selected_index = sdf_bytes, "sdf", record_index
        input_name = inspect_sdf_records(sdf_bytes)[record_index]["name"]
    mol = _validate_molecule(mol)
    original = Chem.MolToSmiles(mol, canonical=True, isomericSmiles=True)
    input_properties = _properties(mol)
    notices = []
    fragments = Chem.GetMolFrags(mol, asMols=True, sanitizeFrags=True)
    organic = {Chem.MolToSmiles(fragment, canonical=True, isomericSmiles=True) for fragment in fragments if any(atom.GetAtomicNum() == 6 for atom in fragment.GetAtoms())}
    if len(organic) > 1:
        raise ValueError("Multiple distinct organic components are ambiguous; provide one active structure, not a mixture or organic salt.")
    if len(fragments) > 1:
        inorganic = [Chem.MolToSmiles(fragment, canonical=True, isomericSmiles=True) for fragment in fragments if not any(atom.GetAtomicNum() == 6 for atom in fragment.GetAtoms())]
        if not organic or any(fragment not in SIMPLE_COUNTERIONS for fragment in inorganic):
            raise ValueError("Only an organic parent with listed simple inorganic counterions is supported.")
    parent_has_unsupported = any(atom.GetAtomicNum() not in SUPPORTED_ELEMENTS for fragment in fragments if any(atom.GetAtomicNum() == 6 for atom in fragment.GetAtoms()) for atom in fragment.GetAtoms())
    if not parent_has_unsupported and not input_properties["radical_electrons"]:
        try:
            cleaned = rdMolStandardize.Cleanup(mol)
            mol = _validate_molecule(rdMolStandardize.FragmentParent(cleaned, skipStandardize=True))
        except (RuntimeError, ValueError) as exc:
            raise ValueError("The structure could not be standardized with the model policy.") from exc
    canonical = Chem.MolToSmiles(mol, canonical=True, isomericSmiles=True)
    if _properties(mol)["unsupported_elements"]:
        notices.append("unsupported_elements_no_model_inference")
    if input_properties["radical_electrons"]:
        notices.append("radical_structure_no_model_inference")
    if input_properties["fragment_count"] > 1:
        notices.append("multiple_fragments_parent_only_not_salt_or_mixture_prediction")
    if canonical != original:
        notices.append("standardization_changed_structure")
    if count > 1:
        notices.append("explicit_sdf_record_selected")
    if any(label == "?" for _, label in Chem.FindMolChiralCenters(mol, includeUnassigned=True, useLegacyImplementation=False)):
        notices.append("unassigned_stereochemistry")
    structure_hash = _sha(canonical.encode("utf-8"))
    with rdBase.BlockLogs():
        inchikey = Chem.MolToInchiKey(mol)
    result = {"canonical_smiles": canonical, "input_canonical_smiles": original, "input_format": input_format,
              "input_sha256": _sha(raw), "structure_sha256": structure_hash, "structure_id": "STR-" + structure_hash[:16],
              "isomeric_smiles": canonical, "inchikey": inchikey,
              "record_index": selected_index, "record_count": count, "input_name": input_name,
              "properties": _properties(mol), "input_properties": input_properties, "warnings": sorted(set(notices)),
              "parser": {"rdkit_version": rdBase.rdkitVersion, "standardization_version": STANDARDIZATION_VERSION,
                         "preserves_stereochemistry": True, "charge_parent_neutralization": False, "tautomer_canonicalization": False}}
    json.dumps(result, allow_nan=False)
    return result


def fingerprint_bits(canonical_smiles: str) -> np.ndarray:
    """Fixed local features shared by the offline builder and inference."""
    mol = Chem.MolFromSmiles(canonical_smiles)
    if mol is None:
        raise ValueError("A valid canonical structure is required.")
    return np.asarray(_GENERATOR.GetFingerprintAsNumPy(mol), dtype=np.uint8)


def fingerprint_hex(bits: np.ndarray) -> str:
    return np.packbits(bits, bitorder="little").tobytes().hex()


@lru_cache(maxsize=4096)
def _family_values(canonical_smiles: str) -> tuple[str, str, int]:
    mol = _validate_molecule(Chem.MolFromSmiles(canonical_smiles))
    with rdBase.BlockLogs():
        parent = rdMolStandardize.ChargeParent(mol)
        Chem.RemoveStereochemistry(parent)
        enumerator = rdMolStandardize.TautomerEnumerator()
        enumerator.SetMaxTautomers(128)
        enumerator.SetMaxTransforms(256)
        tautomers = enumerator.Enumerate(parent)
        if tautomers.status != rdMolStandardize.TautomerEnumeratorStatus.Completed:
            raise ValueError("Bounded parent-family tautomer standardization did not complete.")
        family = enumerator.PickCanonical(tautomers)
    text = Chem.MolToSmiles(family, canonical=True, isomericSmiles=False)
    return text, _sha(text.encode("utf-8")), sum(atom.GetFormalCharge() != 0 for atom in family.GetAtoms())


def grouping_identity(canonical_smiles: str) -> dict:
    """Grouping-only identity; it never replaces the stereochemical features.

    ChargeParent does not force permanent ions into artificial neutral forms.
    Any remaining charges are retained and explicitly reported.
    """
    family, family_hash, charged_atoms = _family_values(canonical_smiles)
    return {"family_smiles": family, "family_sha256": family_hash, "grouping_version": GROUPING_VERSION,
            "remaining_charged_atoms": charged_atoms, "feature_structure_unchanged": True}


def _similarities(bits: np.ndarray, references: list[dict]) -> np.ndarray:
    rows = [np.unpackbits(np.frombuffer(bytes.fromhex(row["fingerprint_hex"]), dtype=np.uint8), bitorder="little") for row in references]
    if not rows:
        return np.empty(0, dtype=float)
    matrix = np.asarray(rows, dtype=np.uint8)
    common = np.sum(matrix & bits, axis=1)
    union = np.sum(matrix | bits, axis=1)
    return np.divide(common, union, out=np.zeros(len(rows), dtype=float), where=union != 0)


def _sigmoid(value: float) -> float:
    return 1. / (1. + math.exp(-value)) if value >= 0 else math.exp(value) / (1. + math.exp(value))


def raw_model_probability(bits: np.ndarray, weights: dict) -> float:
    """Replay bounded, packaged numeric weights without loading Python objects."""
    if weights.get("kind", "logistic") == "logistic":
        return _sigmoid(float(np.dot(bits.astype(float), np.asarray(weights["coefficients"], dtype=float)) + weights["intercept"]))
    total = 0.
    for tree in weights["trees"]:
        node = 0
        while tree["left"][node] != -1:
            node = tree["left"][node] if float(bits[tree["feature"][node]]) <= tree["threshold"][node] else tree["right"][node]
        total += tree["positive_probability"][node]
    return float(total / len(weights["trees"]))


def calibration_logit(probability: float, epsilon: float = 1e-6) -> float:
    bounded = min(1 - epsilon, max(epsilon, probability))
    return math.log(bounded / (1 - bounded))


def _validate_forest(trees):
    if not isinstance(trees, list) or not 1 <= len(trees) <= 200:
        raise ValueError("A packaged forest requires 1–200 bounded trees.")
    total_nodes = 0
    for tree in trees:
        if not isinstance(tree, dict):
            raise ValueError("Invalid packaged decision tree.")
        size = len(tree.get("left", []))
        total_nodes += size
        if not 1 <= size <= 8191 or total_nodes > 200_000 or any(not isinstance(tree.get(name), list) or len(tree[name]) != size for name in ("left", "right", "feature", "threshold", "positive_probability")):
            raise ValueError("Invalid packaged tree array sizes.")
        incoming = [0] * size
        for index in range(size):
            left, right, feature = tree["left"][index], tree["right"][index], tree["feature"][index]
            threshold, probability = tree["threshold"][index], tree["positive_probability"][index]
            if any(isinstance(value, bool) or not isinstance(value, int) for value in (left, right, feature)) or not isinstance(threshold, (float, int)) or not math.isfinite(threshold) or not isinstance(probability, (float, int)) or not math.isfinite(probability) or not 0 <= probability <= 1:
                raise ValueError("Invalid packaged tree node values.")
            if left == right == -1:
                continue
            if not index < left < size or not index < right < size or left == right or not 0 <= feature < 2048:
                raise ValueError("Packaged trees must have forward, bounded, acyclic child indices.")
            incoming[left] += 1
            incoming[right] += 1
        if incoming[0] != 0 or any(count != 1 for count in incoming[1:]):
            raise ValueError("Packaged trees must be connected with one parent per node.")


def _load_model(key: str) -> tuple[dict, str] | None:
    manifest_path, model_path = MODEL_DIR / "manifest.json", MODEL_DIR / f"{key}.json"
    if not manifest_path.is_file() or not model_path.is_file():
        return None
    if manifest_path.stat().st_size > 200_000 or model_path.stat().st_size > 8_000_000:
        raise ValueError("Packaged model artifact exceeds the supported size.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict) or manifest.get("schema_version") != "nora-structure-model-manifest-1" or not isinstance(manifest.get("models"), dict):
        raise ValueError("Invalid packaged model manifest.")
    entry = manifest.get("models", {}).get(key)
    if not entry:
        return None
    if not isinstance(entry, dict):
        raise ValueError("Invalid packaged model manifest entry.")
    data = model_path.read_bytes()
    if entry.get("file") != f"{key}.json" or entry.get("sha256") != _sha(data):
        raise ValueError("The packaged model checksum does not match its manifest.")
    model = json.loads(data)
    if not isinstance(model, dict) or model.get("schema_version") != MODEL_SCHEMA or model.get("endpoint") != key or model.get("fingerprint_spec") != FINGERPRINT_SPEC:
        raise ValueError("Unsupported packaged model schema or feature specification.")
    if model.get("rdkit_version") != rdBase.rdkitVersion or model.get("standardization_version") != STANDARDIZATION_VERSION or model.get("grouping_version") != GROUPING_VERSION:
        raise ValueError("The packaged model requires its exact RDKit and standardization version.")
    weights = model.get("weights", {})
    if not isinstance(weights, dict):
        raise ValueError("Invalid packaged model weights.")
    if weights.get("kind", "logistic") == "logistic":
        coefficients = np.asarray(weights.get("coefficients", []), dtype=float)
        if coefficients.shape != (2048,) or not np.isfinite(coefficients).all() or np.any(np.abs(coefficients) > 1000) or isinstance(weights.get("intercept"), bool) or not isinstance(weights.get("intercept"), (int, float)) or not math.isfinite(weights["intercept"]) or abs(weights["intercept"]) > 1e6:
            raise ValueError("Invalid packaged logistic weights.")
    elif weights.get("kind") == "random_forest":
        _validate_forest(weights.get("trees"))
    else:
        raise ValueError("Unsupported packaged model type.")
    calibrator = weights.get("calibrator")
    if calibrator is not None and (not isinstance(calibrator, dict) or any(isinstance(calibrator.get(name), bool) or not isinstance(calibrator.get(name), (float, int)) or not math.isfinite(calibrator[name]) or abs(calibrator[name]) > 1e6 for name in ("coefficient", "intercept"))):
        raise ValueError("Invalid packaged calibration weights.")
    if calibrator is not None and (weights.get("calibration_input") != "clipped_probability_logit" or weights.get("calibration_epsilon") != 1e-6):
        raise ValueError("Unsupported packaged calibration input transform.")
    references = model.get("training_references", [])
    if not isinstance(references, list) or not 1 <= len(references) <= 5000:
        raise ValueError("A packaged model needs bounded training references.")
    for row in references:
        if not isinstance(row, dict) or not re.fullmatch(r"[0-9a-f]{512}", row.get("fingerprint_hex", "")) or isinstance(row.get("label"), bool) or row.get("label") not in (0, 1) or not isinstance(row.get("name"), str):
            raise ValueError("Invalid training fingerprint or reference label.")
    if any(not isinstance(model.get(name), str) or not model[name] or len(model[name]) > 300 for name in ("model_id", "model_version", "endpoint_label")):
        raise ValueError("Invalid packaged model identification.")
    if not isinstance(model.get("source"), dict) or not isinstance(model.get("holdout_metrics"), dict) or not isinstance(model.get("limitations"), list) or any(not isinstance(value, str) for value in model["limitations"]):
        raise ValueError("Invalid packaged model provenance / validation metadata.")
    domain = model.get("applicability")
    if not isinstance(domain, dict) or isinstance(domain.get("similarity_threshold"), bool) or not isinstance(domain.get("similarity_threshold"), (float, int)) or not 0 <= domain["similarity_threshold"] <= 1:
        raise ValueError("Invalid reference-similarity policy.")
    ranges = domain.get("descriptor_ranges", {})
    if not isinstance(ranges, dict):
        raise ValueError("Invalid model descriptor ranges.")
    for name, limits in ranges.items():
        if name not in {"molecular_weight", "logp", "tpsa", "heavy_atoms"} or not isinstance(limits, dict) or any(not isinstance(limits.get(bound), (float, int)) or not math.isfinite(limits[bound]) for bound in ("min", "max")) or limits["min"] > limits["max"]:
            raise ValueError("Invalid model descriptor ranges.")
    identities = model.get("reference_identities")
    if not isinstance(identities, list) or len(identities) > 5000:
        raise ValueError("Invalid packaged reference identities.")
    for row in identities:
        if not isinstance(row, dict) or not isinstance(row.get("canonical_smiles"), str) or not isinstance(row.get("name"), str) or row.get("partition") not in {"train", "calibration", "test"} or row.get("label") not in (0, 1) or not isinstance(row.get("input_canonical_smiles"), list):
            raise ValueError("Invalid packaged reference identity.")
    json.dumps(model, allow_nan=False)
    return model, _sha(data)


def predict_structure(structure: dict) -> dict:
    canonical = structure.get("canonical_smiles") if isinstance(structure, dict) else None
    if not isinstance(canonical, str) or not canonical or len(canonical) > MAX_SMILES_LENGTH or structure.get("structure_sha256") != _sha(canonical.encode("utf-8")):
        raise ValueError("A parsed canonical structure with a matching structure hash is required.")
    # Reparse chemistry rather than trusting caller-supplied property flags.
    verified = parse_structure(smiles=canonical)
    if verified["canonical_smiles"] != canonical:
        raise ValueError("The structure is not canonical under the packaged model policy.")
    supported = bool(verified["properties"]["carbon_atoms"]) and not verified["properties"]["unsupported_elements"] and not verified["properties"]["radical_electrons"]
    in_size_scope = verified["properties"]["molecular_weight"] <= MODEL_MAX_MW and verified["properties"]["heavy_atoms"] <= MODEL_MAX_HEAVY_ATOMS
    family, family_error = None, False
    if supported and in_size_scope:
        try:
            family = grouping_identity(canonical)
        except (ValueError, RuntimeError):
            family_error = True
    bits = fingerprint_bits(canonical) if supported else None
    endpoints, notices = [], ["research_screening_not_measured_toxicity", "no_evidence_role_promotion", "clinical_concern_label_not_individual_injury_probability"]
    for key, profile in PROFILE_BY_KEY.items():
        row = {"key": key, "endpoint_label": profile.ko, "status": "not_assessed", "model_id": None, "model_version": None,
               "score": None, "threshold": .5, "classification": "not_assessed", "score_type": None,
               "reference_match": {"matched": False, "partition": None, "reference_labels": [], "compound_names": []},
               "applicability": {"status": "unavailable", "nearest_similarity": None, "threshold": None, "nearest": [],
                                 "exact_training_match": False, "novel_to_training": None},
               "holdout_metrics": {}, "source": {}, "limitations": ["no_packaged_model_for_endpoint"],
               "uncertainty": {"individual_confidence": "not_quantified", "probability_interval": None}}
        if key not in {"liver", "cardiac", "kidney"}:
            endpoints.append(row)
            continue
        if not supported or not in_size_scope or family_error:
            row["limitations"] = ["unsupported_chemistry_no_model_inference" if not supported else "outside_small_molecule_model_scope" if not in_size_scope else "bounded_parent_family_normalization_incomplete"]
            endpoints.append(row)
            continue
        try:
            loaded = _load_model(key)
        except (ValueError, TypeError, KeyError, OSError):
            row["limitations"] = ["packaged_model_failed_integrity_or_version_checks"]
            notices.append(f"{key}_model_unavailable")
            endpoints.append(row)
            continue
        if loaded is None:
            row["limitations"] = ["model_data_unavailable_for_supported_endpoint"]
            endpoints.append(row)
            continue
        model, artifact_hash = loaded
        weights = model["weights"]
        raw_score = raw_model_probability(bits, weights)
        calibrator = weights.get("calibrator")
        score = _sigmoid(calibrator["coefficient"] * calibration_logit(raw_score) + calibrator["intercept"]) if calibrator else raw_score
        references = model["training_references"]
        similarities = _similarities(bits, references)
        order = np.argsort(-similarities, kind="stable")[:3]
        nearest = [{"name": references[int(index)]["name"], "similarity": float(similarities[index]), "reference_label": int(references[int(index)]["label"])} for index in order]
        exact = [item for item in model.get("reference_identities", []) if item.get("canonical_smiles") == canonical]
        training_match = any(item.get("partition") == "train" for item in exact)
        family_matches = [item for item in model.get("reference_identities", []) if item.get("family_sha256") == family["family_sha256"]]
        training_family_match = any(item.get("partition") == "train" for item in family_matches)
        threshold = float(model["applicability"]["similarity_threshold"])
        range_checks = model["applicability"].get("descriptor_ranges", {})
        outside_properties = [name for name, limits in range_checks.items() if verified["properties"][name] < limits["min"] or verified["properties"][name] > limits["max"]]
        inside = float(similarities[order[0]]) >= threshold and not outside_properties
        row.update(status="predicted", model_id=model["model_id"], model_version=model["model_version"],
                   endpoint_label=model["endpoint_label"], score=float(score), raw_score=float(raw_score),
                   classification="positive_model_class" if score >= .5 else "negative_model_class",
                   score_type="sigmoid_calibrated_benchmark_concern_class" if calibrator else "uncalibrated_benchmark_concern_class",
                   model_artifact_sha256=artifact_hash, model_rdkit_version=model["rdkit_version"],
                   model_type=weights.get("kind", "logistic"),
                   holdout_metrics=model["holdout_metrics"], source=model["source"], limitations=list(model["limitations"]))
        row["baseline_holdout_metrics"] = model.get("baseline_holdout_metrics", {})
        row["raw_holdout_metrics"] = model.get("raw_holdout_metrics", {})
        row["model_validation_status"] = model.get("model_validation_status", "not_characterized")
        row["reference_match"] = {"matched": bool(exact), "partition": exact[0]["partition"] if exact else None,
                                  "reference_labels": sorted({int(item["label"]) for item in exact}),
                                  "compound_names": sorted({item["name"] for item in exact}), "scope": "standardized_parent_structure",
                                  "family_matched": bool(family_matches), "family_training_match": training_family_match,
                                  "input_form_exact_match": any(structure.get("input_canonical_smiles") in item.get("input_canonical_smiles", []) for item in exact)}
        row["applicability"] = {"status": "inside" if inside else "outside", "nearest_similarity": float(similarities[order[0]]),
                                "threshold": threshold, "nearest": nearest, "exact_training_match": training_match, "novel_to_training": not (training_match or training_family_match),
                                "outside_descriptor_ranges": outside_properties, "method": "training_morgan_similarity_and_univariate_ranges",
                                "interpretation": "similarity_is_not_prediction_accuracy_or_complete_chemical_domain"}
        if not inside:
            row["limitations"].append("outside_similarity_or_descriptor_reference_domain")
        if exact:
            row["limitations"].append("known_benchmark_structure_not_a_novel_validation_case")
        elif family_matches:
            row["limitations"].append("known_charge_or_tautomer_family_not_an_independent_novel_case")
        endpoints.append(row)
    from . import __version__
    manifest_path = MODEL_DIR / "manifest.json"
    result = {"kind": "structure_prediction", "engine_version": ENGINE_VERSION, "structure_id": structure.get("structure_id", verified["structure_id"]),
              "structure_sha256": structure["structure_sha256"], "canonical_smiles": canonical,
              "endpoints": endpoints, "warnings": sorted(set(notices)), "parser": verified["parser"],
              "grouping_identity": family,
              "software_versions": {"toxiguard-nora": __version__, "rdkit": rdBase.rdkitVersion, "numpy": np.__version__},
              "analysis_code_sha256": _sha(Path(__file__).read_bytes()),
              "models_manifest_sha256": _sha(manifest_path.read_bytes()) if manifest_path.is_file() and manifest_path.stat().st_size <= 200_000 else None}
    json.dumps(result, allow_nan=False)
    return result


def draw_structure_png(structure: dict) -> bytes:
    canonical = structure.get("canonical_smiles") if isinstance(structure, dict) else None
    if not isinstance(canonical, str) or structure.get("structure_sha256") != _sha(canonical.encode("utf-8")):
        raise ValueError("A structure with a matching canonical hash is required.")
    mol = Chem.MolFromSmiles(canonical)
    if mol is None:
        raise ValueError("Invalid structure for drawing.")
    rdDepictor.Compute2DCoords(mol, canonOrient=True, clearConfs=True)
    drawer = rdMolDraw2D.MolDraw2DCairo(720, 440)
    drawer.drawOptions().includeMetadata = False
    rdMolDraw2D.PrepareAndDrawMolecule(drawer, mol)
    drawer.FinishDrawing()
    metadata = PngImagePlugin.PngInfo()
    metadata.add_text("nora_structure", json.dumps({"canonical_smiles": canonical, "structure_sha256": structure["structure_sha256"], "rdkit_version": rdBase.rdkitVersion}, allow_nan=False))
    with Image.open(io.BytesIO(drawer.GetDrawingText())) as image:
        out = io.BytesIO()
        image.save(out, format="PNG", pnginfo=metadata)
        return out.getvalue()
