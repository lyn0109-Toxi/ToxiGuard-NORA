"""Export the checked-in structure-only validation, without fetching live records."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nora import __version__
from nora.nme_validation import DIGEST, export_cases, records, summary
from nora.nme_visuals import graphic


def export(directory: Path):
    directory.mkdir(parents=True, exist_ok=True)
    files = {"NME_REPLAY_KR.md": (ROOT/"docs"/"NME_REPLAY_KR.md").read_bytes()}
    for mode, rows in records().items():
        files[f"{mode}.csv"] = export_cases(rows)
        stats = {"mode": mode, "release": __version__, "sha256": DIGEST,
                 "all": summary(mode), "inside_only": summary(mode, True)}
        files[f"{mode}.json"] = json.dumps(stats, indent=2, allow_nan=False).encode()
        for policy in ("stack", "balanced"):
            files[f"{mode}_{policy}.png"] = graphic(mode, policy, "ko")
        files[f"{mode}_stack_inside.png"] = graphic(mode, "stack", "ko", True)
    pool = records()["oof"]
    files["oof_both_missed.csv"] = export_cases(
        [r for r in pool if r["reference"] and not (r["baseline"] or r["stack"])])
    files["oof_disagreements.csv"] = export_cases([r for r in pool if r["baseline"] != r["stack"]])
    archive = directory/f"NTR_SMILES_v{__version__}.zip"
    with ZipFile(archive, "w", compression=ZIP_DEFLATED) as package:
        for name, payload in files.items():
            (directory/name).write_bytes(payload)
            package.writestr(name, payload)
    with ZipFile(archive) as package:
        if package.testzip() or any(package.read(k) != v for k, v in files.items()):
            raise ValueError("Incomplete NME export.")
    return archive


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT/"validation_reports"/f"nme_review_v{__version__}")
    print(export(parser.parse_args().output))
