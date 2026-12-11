"""Build original sidebar PNG artwork from editable geometric drawing code.

Build-only dependency: Pillow (also provided by Streamlit's dependencies).
No downloaded artwork, fonts or model-generated image assets are used.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter


ROOT = Path(__file__).resolve().parents[1]
PAGES = ("overview", "consulting", "documents", "assertions", "assessment", "results", "rules")
SIZE = 128
SCALE = 4
INK = "#effff9"
MINT = "#82e7d8"
AMBER = "#f5ce87"
DEEP = "#155a68"


class Pen:
    """A small vector-like canvas using 128px design coordinates."""

    def __init__(self, image: Image.Image):
        self.image = image
        self.draw = ImageDraw.Draw(image)

    @staticmethod
    def box(values):
        return tuple(round(value * SCALE) for value in values)

    def rounded(self, bounds, radius, fill=None, outline=None, width=1):
        self.draw.rounded_rectangle(self.box(bounds), radius=round(radius * SCALE), fill=fill, outline=outline, width=round(width * SCALE))

    def line(self, points, fill=INK, width=5, *, caps=True):
        coords = [tuple(round(value * SCALE) for value in point) for point in points]
        self.draw.line(coords, fill=fill, width=round(width * SCALE), joint="curve")
        if caps:
            radius = width * SCALE / 2
            for x, y in (coords[0], coords[-1]):
                self.draw.ellipse((round(x-radius), round(y-radius), round(x+radius), round(y+radius)), fill=fill)

    def ellipse(self, bounds, fill=None, outline=None, width=1):
        self.draw.ellipse(self.box(bounds), fill=fill, outline=outline, width=round(width * SCALE))

    def polygon(self, points, fill, outline=None, width=1):
        coords = [tuple(round(value * SCALE) for value in point) for point in points]
        self.draw.polygon(coords, fill=fill)
        if outline:
            self.line([*points, points[0]], fill=outline, width=width)


def tile() -> Image.Image:
    side = SIZE * SCALE
    canvas = Image.new("RGBA", (side, side))
    shadow = Image.new("RGBA", canvas.size)
    ImageDraw.Draw(shadow).rounded_rectangle((12*SCALE, 15*SCALE, 116*SCALE, 121*SCALE), 27*SCALE, fill=(1, 21, 34, 80))
    canvas.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(3*SCALE)))

    gradient = Image.new("RGBA", (side, side))
    draw = ImageDraw.Draw(gradient)
    for y in range(side):
        ratio = max(0.0, min(1.0, (y / SCALE - 8) / 108))
        top, bottom = (34, 151, 151), (12, 65, 82)
        rgb = tuple(round(a + (b-a)*ratio) for a, b in zip(top, bottom))
        draw.line((0, y, side, y), fill=(*rgb, 255))
    mask = Image.new("L", canvas.size)
    ImageDraw.Draw(mask).rounded_rectangle((8*SCALE, 8*SCALE, 120*SCALE, 120*SCALE), 29*SCALE, fill=255)
    gradient.putalpha(mask)
    canvas.alpha_composite(gradient)
    pen = Pen(canvas)
    pen.rounded((8.5, 8.5, 119.5, 119.5), 28, outline=(174, 250, 232, 100), width=1.4)
    pen.line(((30, 15), (78, 15)), fill=(212, 255, 241, 90), width=1.3)
    return canvas


def artwork(key: str) -> Image.Image:
    image = tile()
    p = Pen(image)
    if key == "overview":
        p.rounded((32, 32, 57, 57), 6, fill=INK)
        p.rounded((70, 32, 95, 57), 6, outline=MINT, width=5)
        p.rounded((32, 70, 57, 95), 6, outline=MINT, width=5)
        p.rounded((70, 70, 95, 95), 6, fill=AMBER)
    elif key == "consulting":
        p.ellipse((30, 30, 98, 98), outline=INK, width=5)
        for a, b in (((64, 32), (64, 38)), ((90, 64), (96, 64)), ((64, 90), (64, 96)), ((32, 64), (38, 64))):
            p.line((a, b), fill=MINT, width=3)
        p.polygon(((79, 46), (69, 69), (46, 81), (56, 56)), fill=AMBER)
        p.polygon(((79, 46), (69, 69), (64, 64)), fill=INK)
        p.ellipse((60, 60, 68, 68), fill=DEEP)
    elif key == "documents":
        p.rounded((32, 39, 78, 100), 7, outline=MINT, width=4)
        p.rounded((43, 27, 96, 90), 7, fill=DEEP, outline=INK, width=4.5)
        p.polygon(((78, 28), (95, 45), (78, 45)), fill=AMBER)
        p.line(((55, 59), (82, 59)), width=4)
        p.line(((55, 72), (77, 72)), fill=MINT, width=4)
    elif key == "assertions":
        p.polygon(((64, 28), (94, 40), (92, 70), (82, 86), (64, 100), (46, 86), (36, 70), (34, 40)), fill=(20, 102, 111, 255), outline=INK, width=4.5)
        p.line(((48, 64), (60, 76), (81, 53)), fill=AMBER, width=6)
        p.line(((47, 39), (63, 33), (80, 39)), fill=MINT, width=2.5)
    elif key == "assessment":
        p.line(((50, 29), (78, 29)), width=5)
        p.line(((55, 30), (55, 52), (34, 90), (37, 98), (91, 98), (94, 90), (73, 52), (73, 30)), width=4.5)
        p.polygon(((47, 74), (81, 74), (91, 92), (37, 92)), fill=MINT)
        p.line(((46, 74), (82, 74)), fill=INK, width=3)
        p.ellipse((58, 81, 66, 89), fill=DEEP)
        p.ellipse((63, 59, 70, 66), fill=AMBER)
        p.ellipse((46, 46, 51, 51), fill=MINT)
    elif key == "results":
        p.rounded((31, 27, 97, 101), 8, outline=INK, width=4.5)
        p.line(((43, 40), (66, 40)), fill=MINT, width=3.5)
        p.rounded((43, 74, 51, 88), 2, fill=MINT)
        p.rounded((60, 63, 68, 88), 2, fill=INK)
        p.rounded((77, 51, 85, 88), 2, fill=AMBER)
        p.line(((44, 64), (61, 54), (79, 45)), fill=MINT, width=3)
        p.line(((72, 45), (80, 44), (80, 52)), fill=MINT, width=3)
    elif key == "rules":
        p.line(((64, 63), (39, 39)), fill=MINT, width=4)
        p.line(((64, 63), (91, 40)), fill=MINT, width=4)
        p.line(((64, 63), (36, 88)), fill=MINT, width=4)
        p.line(((64, 63), (93, 88)), fill=MINT, width=4)
        p.line(((64, 63), (64, 100)), fill=MINT, width=4)
        for bounds in ((29, 29, 48, 48), (82, 30, 101, 49), (26, 79, 45, 98), (84, 79, 103, 98)):
            p.ellipse(bounds, fill=INK)
        p.ellipse((56, 91, 72, 107), fill=MINT)
        p.ellipse((50, 49, 78, 77), fill=AMBER, outline=DEEP, width=3)
        p.ellipse((59, 58, 69, 68), fill=DEEP)
    else:
        raise ValueError(f"Unsupported navigation icon: {key}")
    return image.resize((SIZE, SIZE), Image.Resampling.LANCZOS)


def contact_sheet(icons: dict[str, Image.Image], output: Path) -> None:
    width, height = 1016, 350
    sheet = Image.new("RGB", (width, height), "#102d3d")
    draw = ImageDraw.Draw(sheet)
    draw.rectangle((0, 178, width, height), fill="#f6f8fb")
    for index, (name, image) in enumerate(icons.items()):
        x = 24 + index * 141
        sheet.paste(image, (x, 13), image)
        draw.text((x+18, 145), name, fill="#d6f3ec")
        for size, dx in ((48, 2), (32, 61), (28, 101)):
            small = image.resize((size, size), Image.Resampling.LANCZOS)
            sheet.paste(small, (x+dx, 217), small)
        draw.text((x+15, 284), "48px 32px 28px", fill="#315461")
    output.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(output, optimize=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "assets" / "navigation")
    parser.add_argument("--preview", type=Path, default=Path("/private/tmp/nora-navigation-icons-preview.png"))
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    icons = {key: artwork(key) for key in PAGES}
    manifest = {"version": 1, "size": [SIZE, SIZE], "mode": "RGBA", "source": "Original geometric artwork in scripts/build_navigation_icons.py", "icons": {}}
    for key, image in icons.items():
        path = args.output_dir / f"{key}.png"
        image.save(path, optimize=True, compress_level=9)
        manifest["icons"][key] = {"file": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "bytes": path.stat().st_size}
    (args.output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    contact_sheet(icons, args.preview)
    print(f"Built {len(icons)} transparent {SIZE}×{SIZE} PNG icons in {args.output_dir}")
    print(f"Contact sheet: {args.preview}")


if __name__ == "__main__":
    main()
