"""Export the app's public evidence, review comparisons and auditable selection records."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
from zipfile import ZipFile, ZIP_DEFLATED

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nora import aki, aki_visuals as v, __version__


def encode(obj):
    return json.dumps(obj, allow_nan=False, ensure_ascii=False, indent=2).encode()


def export(dest):
    dest.mkdir(parents=True, exist_ok=True)
    items = {p: (ROOT/p).read_bytes() for p in ("docs/AKI_KR.md", "THIRD_PARTY_NOTICES.md", "docs/APACHE-2.0.txt")}
    items["controls_98.csv"] = aki.nam.export(aki.audit())
    items["viability_216.csv"] = aki.nam.export(aki.measurements())
    items["sources.json"] = encode(dict(sources=aki.SOURCES, digests=aki.release()["sha256"]))
    for mode in aki.MODES:
        for b in aki.BUDGETS:
            key = f"{mode}/{b}/"
            report = aki.report(mode, b)
            items[key+"metrics.json"] = encode(report)
            items[key+"cases.csv"] = aki.nam.export(aki.cases(mode, b))
            for lang in ("ko", "en"):
                png = v.comparison(mode, b, lang)
                with Image.open(BytesIO(png)) as im:
                    assert json.loads(im.info["ntr_evaluation"]) == report
                    im.verify()
                items[key+lang+".png"] = png
    for lang in ("ko", "en"):
        for endpoint in ("ic10", "ec50"):
            items[endpoint+"_"+lang+".png"] = v.heatmap(endpoint, lang)
        for mode in ("renal", "oof"):
            (dest/f"{mode}_20_{lang}.png").write_bytes(items[f"{mode}/20/{lang}.png"])
    for key in ("ec50_ko.png", "ic10_ko.png", "viability_216.csv", "controls_98.csv"):
        (dest/key).write_bytes(items[key])
    checksums = {k: sha256(v).hexdigest() for k, v in items.items()}
    items["sha256.json"] = encode(checksums)
    path = dest/f"NTR_{__version__}_renal_validation.zip"
    with ZipFile(path, "w", compression=ZIP_DEFLATED) as z:
        for key, value in items.items():
            z.writestr(key, value)
    with ZipFile(path) as z:
        assert z.testzip() is None
        assert all(sha256(z.read(k)).hexdigest() == digest for k, digest in checksums.items())
    print(path, len(items), sha256(path.read_bytes()).hexdigest())


if __name__ == "__main__":
    export(Path(sys.argv[1]))
