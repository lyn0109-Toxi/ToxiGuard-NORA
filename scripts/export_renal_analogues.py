"""Package the same public records and bilingual charts as the app. No project data."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
from zipfile import ZipFile, ZIP_DEFLATED

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nora import renal_analogues as a, analogue_visuals as v, __version__


def export(folder):
    folder.mkdir(parents=True, exist_ok=True)
    files = {"README_KR.md": (ROOT/"docs/ANALOGUES_KR.md").read_bytes()}
    for mode in a.renal.MODES:
        records = a.cases(mode)
        report = a.report(mode)
        files[mode+"/cases.csv"] = a.export(records)
        files[mode+"/metrics.json"] = json.dumps(report, allow_nan=False, indent=2).encode()
        for lang in ("ko", "en"):
            chart = v.chart(mode, "all", lang)
            with Image.open(BytesIO(chart)) as pic:
                assert json.loads(pic.info["ntr_evaluation"]) == report
                pic.verify()
            files[mode+"/comparison_"+lang+".png"] = chart
            for row in records:
                if row["additional"]:
                    files[f"{mode}/{row['source_ids']}_{lang}.png"] = v.card(row, lang)
    receipt = {k: sha256(raw).hexdigest() for k, raw in files.items()}
    files["sha256.json"] = json.dumps(receipt, indent=2).encode()
    path = folder/f"NTR_{__version__}_renal_analogues.zip"
    with ZipFile(path, "w", compression=ZIP_DEFLATED) as archive:
        for k, data in files.items():
            archive.writestr(k, data)
    with ZipFile(path) as archive:
        assert not archive.testzip()
        assert all(sha256(archive.read(k)).hexdigest() == value for k, value in receipt.items())
    for k in ("oof/comparison_ko.png", "oof/comparison_en.png", "frozen/comparison_ko.png"):
        (folder/k.replace("/", "_")).write_bytes(files[k])
    print(path, len(files), sha256(path.read_bytes()).hexdigest())


if __name__ == "__main__":
    export(Path(sys.argv[1]))
