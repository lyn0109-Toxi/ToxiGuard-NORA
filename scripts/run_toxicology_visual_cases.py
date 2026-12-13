"""Offline display cases from exact public passages; not biological validation."""
from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nora.compound_lookup import CompoundCandidate, LookupResult, ToxicityFinding, endpoint_tags
from nora.compound_lookup_service import apply_lookup_result
from nora.compound_review import create_compound_project
from nora.toxicology_review import build_toxicology_review
from nora.toxicology_visuals import render_endpoint_png, render_toxicity_overview_png

# Exact retrieved source passages checked on 2026-12-12, intentionally separate.
CASES = (
    ("acetaminophen", 1983, "LD50 Rat oral 2400 mg/kg", "HSDB", "https://pubchem.ncbi.nlm.nih.gov/source/hsdb/3001", "LD50", 2400),
    ("aspirin", 2244, "LD50 RABBIT ORAL 1800 MG/KG", "HSDB", "https://pubchem.ncbi.nlm.nih.gov/source/hsdb/652", "LD50", 1800),
    ("carbon tetrachloride", 5943, "LC50 (rat) =  8,000 ppm/4 hr", "Haz-Map", "https://pubchem.ncbi.nlm.nih.gov/compound/5943#section=Toxicity-Data", "LC50", 8000),
)


def main():
    destination = ROOT / "validation_reports" / "toxicology_visual_cases"
    destination.mkdir(parents=True, exist_ok=True)
    rows = []
    for name, cid, text, source, url, metric, expected in CASES:
        project = create_compound_project(name)
        apply_lookup_result(project, LookupResult(
            query=name, status="partial", identity=CompoundCandidate(cid, name),
            findings=[ToxicityFinding(f"public-{cid}", endpoint_tags("Toxicity Data", text),
                                     "Toxicity Data", text, source, url, f"https://pubchem.ncbi.nlm.nih.gov/compound/{cid}#section=Toxicity")],
            warnings=["Only this exact source passage is included in the display case; this is not an exhaustive evidence review."],
            retrieved_at_utc="2026-12-12T12:00:00+00:00"))
        review = build_toxicology_review(project)
        values = review["measurements"]
        assert any(m["metric"] == metric and m["value"] == expected for m in values), values
        assert not any(m["metric"] == "NOAEL" for m in values)
        assert not project.assertions and not project.assessment_input.nam_assay.use_nam
        key = name.replace(" ", "_")
        (destination / f"{key}_overview.png").write_bytes(render_toxicity_overview_png(name, review["findings"], values, cid=cid))
        (destination / f"{key}_general_toxicity.png").write_bytes(render_endpoint_png(name, "general_toxicity", review["findings"], values, review["study_plan"], cid=cid))
        rows.append({"compound": name, "cid": cid, "passage": text, "source_url": url,
                     "measurements": values, "NOAEL": "not identified in this passage", "result": "PASS"})
    (destination / "results.json").write_text(json.dumps({"scope": "Source preservation and display validation; not predictive or biological validation", "cases": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(rows)}/3 public-passage visual cases PASS; PNGs and source values: {destination}")


if __name__ == "__main__":
    main()
