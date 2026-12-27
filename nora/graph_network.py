"""Deterministic inference for a two-layer graph network. Each graph is disjoint."""
from __future__ import annotations

import numpy as np
from rdkit import Chem
from scipy.sparse import csr_matrix, diags
from scipy.special import expit

from . import structure_prediction as engine


def atom_vector(a):
    elements = (6,7,8,9,15,16,17,35,53)
    number = a.GetAtomicNum()
    return [float(number==n) for n in elements]+[
        float(number not in elements),a.GetDegree()/4,a.GetTotalNumHs()/4,
        float(a.GetIsAromatic()),float(a.IsInRing()),a.GetFormalCharge()/2,
        float(a.GetHybridization()==Chem.HybridizationType.SP3),1.]


def graphs(smiles):
    """Row-normalized adjacency weighted by bond order, mean and size-aware pooling."""
    atoms,edges,owners = [],[],[]
    for i,s in enumerate(smiles):
        mol = Chem.MolFromSmiles(s)
        if mol is None or mol.GetNumAtoms()==0 or len(Chem.GetMolFrags(mol))!=1:
            raise ValueError("Expected one molecular graph")
        offset = len(atoms)
        for a in mol.GetAtoms():
            owners.append(i)
            atoms.append(atom_vector(a))
        for bond in mol.GetBonds():
            left,right = offset+bond.GetBeginAtomIdx(),offset+bond.GetEndAtomIdx()
            edges.append((left,right,bond.GetBondTypeAsDouble()))
    n = len(atoms)
    if not n:
        raise ValueError("Empty graph batch")
    adj = csr_matrix((n,n))
    if edges:
        u,v,w = zip(*edges)
        adj = csr_matrix((w,(u,v)),shape=(n,n))
        adj = adj+adj.T
    adj = diags(1./np.maximum(1.,np.asarray(adj.sum(1)).ravel()))@adj
    pool = csr_matrix((np.ones(n),(owners,np.arange(n))),shape=(len(smiles),n))
    size = np.asarray(pool.sum(1))
    pool = diags((1./size).ravel())@pool
    x = np.asarray(atoms)
    return np.hstack((x,adj@x)),adj,pool,np.sqrt(size/20.)


def forward(batch,params,assays=None):
    x,adj,pool,size = batch
    w,u,b,v,c,a = params
    h1 = np.tanh(x@w)
    hx = np.hstack((h1,adj@h1))
    h2 = np.tanh(hx@u+b)
    avg = pool@h2
    z = np.hstack((avg,avg*size))
    logits = z@v+c
    if assays is not None:
        if assays.shape!=logits.shape or not np.isfinite(assays).all():
            raise ValueError("Invalid assay inputs")
        logits += assays*a
    return expit(logits),(h1,hx,h2,z)


def predict(batch,model,assays=None):
    p = forward(batch,[np.asarray(v) for v in model],assays)[0]
    if not np.isfinite(p).all():
        raise ValueError("Invalid graph score")
    return p


def fingerprints(smiles):
    return csr_matrix(np.stack([engine.fingerprint_bits(s) for s in smiles]),dtype=float)


def logistic(bits,model):
    return expit(bits@np.asarray(model["weights"])+np.asarray(model["intercept"]))
