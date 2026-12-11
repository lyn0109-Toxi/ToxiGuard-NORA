# Sidebar navigation artwork

Seven original transparent 128 × 128 RGBA PNG icons for ToxiGuard NTR. Each icon uses a common rounded teal tile, ivory pictogram, mint details and an amber accent. The assets are designed to remain legible at 28–32 CSS pixels on the dark sidebar.

| Page | Pictogram |
| --- | --- |
| overview | Dashboard tiles |
| consulting | Advisory compass |
| documents | Source documents |
| assertions | Shield and review check |
| assessment | Laboratory flask |
| results | Report and chart |
| rules | Connected ontology nodes |

The editable geometric drawing source is [`scripts/build_navigation_icons.py`](../../scripts/build_navigation_icons.py). All artwork was created for this project; no external artwork, fonts or stock assets are embedded. The build script uses Pillow for supersampled antialiasing and PNG export. Runtime code consumes the bundled PNGs and does not need to generate them.

Rebuild from the repository root:

```bash
python scripts/build_navigation_icons.py
```

The script also writes a dark/light contact sheet to `/private/tmp/nora-navigation-icons-preview.png`. `manifest.json` records dimensions, filenames and SHA-256 hashes. PNGs preserve transparent corners and shadows; the tile interior is opaque for consistent contrast.
