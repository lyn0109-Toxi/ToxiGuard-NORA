"""Exercise the actual search-first UI without requiring a live public service."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from streamlit.testing.v1 import AppTest


def fixture(query: str, *, status: str = "ok", cid: int = 1983, changed: bool = False) -> dict:
    identity = {"cid": cid, "title": "Acetaminophen" if cid == 1983 else "Selected compound", "molecular_formula": "C8H9NO2", "inchikey": "RZVAJINKPMORJF-UHFFFAOYSA-N", "iupac_name": "N-(4-hydroxyphenyl)acetamide"}
    finding = {"finding_id": "FINDING-1", "endpoint_keys": ["liver", "kidney"], "heading": "Toxicity > Organ findings", "text": "Original renal and liver reference." if not changed else "Updated original renal and liver reference.", "source_name": "Public test reference", "source_url": "https://pubchem.ncbi.nlm.nih.gov/compound/1983", "pubchem_url": "https://pubchem.ncbi.nlm.nih.gov/compound/1983#section=Toxicity", "reference_number": 1}
    unclassified = {**finding, "finding_id": "FINDING-2", "endpoint_keys": [], "text": "An unclassified public reference must remain visible."}
    result = {"query": query, "status": status, "identity": identity if status in {"ok", "partial"} else None, "candidates": [identity], "findings": [finding, unclassified] if status in {"ok", "partial"} else [], "warnings": [], "retrieved_at_utc": "2026-12-10T00:00:00+00:00", "provider": "Mock PubChem", "query_url": "https://pubchem.ncbi.nlm.nih.gov/"}
    if status == "ambiguous":
        result["candidates"].append({**identity, "cid": 2244, "title": "Another matched compound"})
    if status == "unavailable":
        result["warnings"] = ["Test provider temporarily unavailable"]
    return result


def no_exceptions(app) -> None:
    assert not app.exception, [item.message for item in app.exception]


def assert_contextual_draft(value: str, *, updated: bool = False) -> None:
    excerpt = "Updated original renal and liver reference." if updated else "Original renal and liver reference."
    assert excerpt in value, value
    assert "Toxicity > Organ findings" in value, value
    assert "Public test reference" in value, value
    assert "https://pubchem.ncbi.nlm.nih.gov/compound/1983" in value, value


def button(app, label: str):
    return next(item for item in app.button if item.label == label)


def summary_widget(app, project_id: str, endpoint_key: str):
    return next(item for item in app.text_area if item.key and item.key.startswith(f"{project_id}_lookup_summary_{endpoint_key}_"))


def run_flow() -> None:
    # Refresh NORA modules before patching the exact generation used by AppTest.
    probe = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60).run()
    no_exceptions(probe)
    from nora.compound_lookup_service import endpoint_lookup_summary

    calls = []
    next_status = ["ok"]
    changed = [False]

    def search(query, *, selected_cid=None):
        calls.append((query, selected_cid))
        return fixture(query, status=next_status[0], cid=selected_cid or 1983, changed=changed[0])

    with patch("nora.compound_lookup.lookup_compound", side_effect=search):
        app = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60)
        app.session_state["nora_language"] = "English"
        app.session_state["nav_page"] = "overview"
        app.run()
        no_exceptions(app)
        initial = app.session_state["nora_project"]
        app.text_input(key=f"{initial.project_id}_compound_name").input("acetaminophen")
        button(app, "Find toxicity references").click().run()
        no_exceptions(app)
        current = app.session_state["nora_project"]
        identifier = current.project_id
        assert calls == [("acetaminophen", None)], (calls, current.compound_lookup)
        assert current.compound_name == current.assessment_input.product.active_substance == "acetaminophen"
        assert current.compound_lookup["result"]["identity"]["cid"] == 1983
        assert len(current.documents) == 1 and current.documents[0].source_kind == "external_reference"
        assert not current.assertions and not current.assessment_input.ai_model.use_ai
        assert any("unclassified public reference" in item.value for item in app.text)
        app.selectbox(key=f"{identifier}_lookup_domain").set_value("kidney").run()
        no_exceptions(app)
        assert_contextual_draft(summary_widget(app, identifier, "kidney").value)
        tab_labels = [item.label for item in app.tabs]
        assert tab_labels.index("Edit review") < tab_labels.index("Source excerpts (1)")
        edit_tab = next(item for item in app.tabs if item.label == "Edit review")
        assert any(item.key and item.key.startswith(f"{identifier}_lookup_summary_kidney_") for item in edit_tab.text_area)
        summary_widget(app, identifier, "kidney").input("User corrected renal review with limitations.")
        button(app, "Save review edits").click().run()
        no_exceptions(app)
        assert endpoint_lookup_summary(current, "kidney") == "User corrected renal review with limitations."
        app.run()
        assert len(calls) == 1

        # Existing structured inputs remain editable beneath the public notes.
        button(app, "Edit study and product inputs").click().run()
        no_exceptions(app)
        assert app.session_state["nav_page"] == "assessment"
        app.checkbox(key=f"{identifier}_liver_show_lookup").check().run()
        assert_contextual_draft(summary_widget(app, identifier, "liver").value)
        app.text_area(key=f"{identifier}_liver_cou_question").input("Editable compound-specific development question")
        button(app, "Save Assessment Input").click().run()
        no_exceptions(app)
        assert current.assessment_input.context_of_use.question_of_interest == "Editable compound-specific development question"
        app.radio(key="nav_page").set_value("results").run()
        app.button(key=f"run_assessment_{identifier}").click().run()
        no_exceptions(app)
        assert app.session_state["assessment_result"].evidence_role == 0

        # Failed refreshes preserve the original references and manually edited review.
        app.radio(key="nav_page").set_value("overview").run()
        next_status[0] = "unavailable"
        app.button(key=f"{identifier}_lookup_retry").click().run()
        no_exceptions(app)
        assert len(calls) == 2
        assert current.compound_lookup["last_attempt"]["status"] == "unavailable"
        assert current.compound_lookup["result"]["status"] == "ok"
        assert endpoint_lookup_summary(current, "kidney") == "User corrected renal review with limitations."
        assert any("unavailable" in item.value for item in app.warning)
        next_status[0] = "ok"
        changed[0] = True
        app.button(key=f"{identifier}_lookup_retry").click().run()
        no_exceptions(app)
        assert endpoint_lookup_summary(current, "kidney") == "User corrected renal review with limitations."
        assert_contextual_draft(current.compound_lookup["generated_summaries"]["kidney"], updated=True)
        assert_contextual_draft(summary_widget(app, identifier, "liver").value, updated=True)

        # Public search sources cannot be reclassified as measured customer evidence.
        app.radio(key="nav_page").set_value("documents").run()
        no_exceptions(app)
        public_sources = [item for item in app.selectbox if item.key and item.key.startswith("source_kind_LOOKUP-")]
        assert len(public_sources) == 1 and public_sources[0].disabled
        assert next(item for item in app.button if item.key and item.key.startswith("save_source_kind_LOOKUP-")).disabled

        # A changed CID under the same entered name gets a clean, separate review.
        app.radio(key="nav_page").set_value("overview").run()
        next_status[0] = "ambiguous"
        button(app, "Find toxicity references").click().run()
        no_exceptions(app)
        assert app.session_state["nora_project"].project_id == identifier
        app.selectbox(key=f"{identifier}_lookup_candidate").set_value(2244).run()
        next_status[0] = "ok"
        app.button(key=f"{identifier}_lookup_select").click().run()
        no_exceptions(app)
        separate = app.session_state["nora_project"]
        assert separate.project_id != identifier and separate.compound_name == "acetaminophen"
        assert separate.compound_lookup["result"]["identity"]["cid"] == 2244
        assert not separate.compound_lookup.get("notes")
        assert separate.assessment_input.context_of_use.question_of_interest == ""
        assert not separate.assertions and not separate.endpoint_workspaces
        picker = next(item for item in app.selectbox if item.key and item.key.startswith("compound_saved_"))
        picker.set_value(identifier).run()
        no_exceptions(app)
        preserved = app.session_state["nora_project"]
        assert preserved.compound_lookup["result"]["identity"]["cid"] == 1983
        assert preserved.assessment_input.context_of_use.question_of_interest == "Editable compound-specific development question"
        assert endpoint_lookup_summary(preserved, "kidney") == "User corrected renal review with limitations."

        # Ambiguous names require an explicit identity choice and create a new review.
        app.radio(key="nav_page").set_value("overview").run()
        next_status[0] = "ambiguous"
        app.text_input(key=f"{identifier}_compound_name").input("ambiguous substance")
        button(app, "Find toxicity references").click().run()
        no_exceptions(app)
        ambiguous = app.session_state["nora_project"]
        assert ambiguous.project_id != identifier and not ambiguous.documents
        assert not ambiguous.compound_lookup.get("notes")
        app.selectbox(key=f"{ambiguous.project_id}_lookup_candidate").set_value(2244).run()
        next_status[0] = "ok"
        app.button(key=f"{ambiguous.project_id}_lookup_select").click().run()
        no_exceptions(app)
        assert calls[-1] == ("ambiguous substance", 2244)
        assert ambiguous.compound_name == ambiguous.assessment_input.product.active_substance == "ambiguous substance"
        assert ambiguous.compound_lookup["result"]["identity"]["cid"] == 2244

        # A compound with no public match remains a usable manual review.
        next_status[0] = "not_found"
        app.text_input(key=f"{ambiguous.project_id}_compound_name").input("unpublished candidate")
        button(app, "Find toxicity references").click().run()
        no_exceptions(app)
        missing = app.session_state["nora_project"]
        assert not missing.documents and not missing.assertions
        assert any("PubChem CID identification is unresolved" in item.value and "Some biologics" in item.value
                   and "Document Evidence" in item.value and "does not mean evidence is absent" in item.value for item in app.warning)
        app.session_state["nora_language"] = "한국어"
        app.run()
        no_exceptions(app)
        assert any("PubChem CID" in item.value and "바이오의약품" in item.value
                   and "문서 근거" in item.value and "부재를 뜻하지" in item.value for item in app.warning)
        app.session_state["nora_language"] = "English"
        app.run()
        assert any("No references for this domain" in item.value for item in app.info)
        summary_widget(app, missing.project_id, "liver").input("Manually entered review pending original study data.")
        button(app, "Save review edits").click().run()
        assert endpoint_lookup_summary(missing, "liver") == "Manually entered review pending original study data."
        count = len(calls)
        picker = next(item for item in app.selectbox if item.key and item.key.startswith("compound_saved_"))
        picker.set_value(identifier).run()
        no_exceptions(app)
        restored = app.session_state["nora_project"]
        assert restored.project_id == identifier
        assert endpoint_lookup_summary(restored, "kidney") == "User corrected renal review with limitations."
        assert len(calls) == count
        print("PASS: name search, explicit identity selection, editable notes and structured inputs, source locks, failure fallback and isolated saved restoration")


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="ntr-lookup-ui-") as data_dir:
        os.environ["NORA_DATA_DIR"] = data_dir
        run_flow()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
