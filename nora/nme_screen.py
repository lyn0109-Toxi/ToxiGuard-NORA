"""Read-only, secondary structure-only screen. No label lookup or evidence edits."""
from __future__ import annotations

import math
import numpy as np
from rdkit import Chem
from rdkit.Chem import Crippen, Descriptors, Lipinski, rdMolDescriptors

from .structure_prediction import _sigmoid, calibration_logit

ORGANS = ("liver", "cardiac", "kidney")
DESCRIPTORS = ("MW", "logP", "TPSA", "heavy_atoms", "HBD", "HBA", "rotors", "charge",
               "rings", "aromatic_rings", "fraction_Csp3", "heteroatoms", "amide_bonds",
               "stereo_centers", "N", "O", "S", "halogens", "molar_refractivity", "labute_ASA")


def descriptors(smiles: str) -> np.ndarray:
    """Only the canonical parent SMILES contributes to the extra features."""
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        raise ValueError("Invalid canonical SMILES.")
    z = [atom.GetAtomicNum() for atom in mol.GetAtoms()]
    d = np.array([
        Descriptors.MolWt(mol), Crippen.MolLogP(mol), rdMolDescriptors.CalcTPSA(mol),
        mol.GetNumHeavyAtoms(), Lipinski.NumHDonors(mol), Lipinski.NumHAcceptors(mol),
        Lipinski.NumRotatableBonds(mol), Chem.GetFormalCharge(mol), Lipinski.RingCount(mol),
        Lipinski.NumAromaticRings(mol), rdMolDescriptors.CalcFractionCSP3(mol),
        Lipinski.NumHeteroatoms(mol), rdMolDescriptors.CalcNumAmideBonds(mol),
        rdMolDescriptors.CalcNumAtomStereoCenters(mol), z.count(7), z.count(8), z.count(16),
        sum(z.count(a) for a in (9, 17, 35, 53)), Crippen.MolMR(mol), rdMolDescriptors.CalcLabuteASA(mol)
    ], dtype=float)
    if len(d) != len(DESCRIPTORS) or not np.isfinite(d).all():
        raise ValueError("Unsupported descriptor vector.")
    return d


def comparison_score(raw_score, features, params):
    """Exactly reproduce the two-input logistic stack using portable numbers."""
    x = (features - np.array(params["mean"])) / np.array(params["scale"])
    logit = float(np.dot(x, params["beta"]) + params["bias"])
    a, b = params["stack"]
    value = a * calibration_logit(raw_score) + b * logit + params["intercept"]
    if not math.isfinite(value):
        raise ValueError("Invalid secondary score.")
    return _sigmoid(value)
