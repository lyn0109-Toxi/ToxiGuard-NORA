"""Train one kidney graph per audited partition. Never read the Shi outcomes."""
from hashlib import sha256
import json
from pathlib import Path
import sys

from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.build_graph_nams import fit, net, nam, SEED, WIDTH, STEPS
from scripts.build_margin import development, split, FOLDS


def build():
    model, rows, _, y = development("kidney")
    weights = {}
    with threadpool_limits(limits=1):
        for fold in FOLDS:
            train, _, _ = split(rows, fold, model["reference_identities"])
            batch = net.graphs([rows[i]["smiles"] for i in train])
            weights[str(fold)] = dict(train=train.tolist(), params=fit(batch, y[train, None].astype(float)))
    info = dict(organ="kidney", parent=nam.replay.DIGEST, rdkit=nam.engine.rdBase.rdkitVersion,
                seed=SEED, width=WIDTH, steps=STEPS, weights=weights)
    data = (json.dumps(info, allow_nan=False, separators=(",", ":"))+"\n").encode()
    (nam.ROOT/"renal_graph.json").write_bytes(data)
    print(sha256(data).hexdigest(), len(data))


if __name__ == "__main__":
    build()
