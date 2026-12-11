"""Check native sidebar navigation after visual changes using real Streamlit.

Run after design assets are complete. Pixel layout, hover/focus and motion are
checked in a browser; this script protects navigation and compound data.
"""
from __future__ import annotations

import base64
import hashlib
import os
from pathlib import Path
import struct
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import streamlit as st
from streamlit.testing.v1 import AppTest


def no_exceptions(app: AppTest) -> None:
    assert not app.exception, [item.message for item in app.exception]


def verify_assets() -> None:
    from nora.i18n import PAGE_IDS
    from nora.sidebar_icons import NAV_ICON_KEYS, nav_icon_uri, sidebar_navigation_css

    assert tuple(NAV_ICON_KEYS) == tuple(PAGE_IDS)
    css = sidebar_navigation_css()
    assert ".st-key-nora_workspace_navigation" in css
    digests = set()
    for page in PAGE_IDS:
        uri = nav_icon_uri(page)
        assert uri.startswith("data:image/png;base64,"), page
        raw = base64.b64decode(uri.split(",", 1)[1], validate=True)
        assert raw == (ROOT / "assets" / "navigation" / f"{page}.png").read_bytes(), page
        assert raw[:8] == b"\x89PNG\r\n\x1a\n", page
        assert struct.unpack(">II", raw[16:24]) == (128, 128), page
        assert raw[25] == 6, f"{page}: expected RGBA PNG"
        assert uri in css, page
        digests.add(hashlib.sha256(raw).hexdigest())
    assert len(digests) == len(PAGE_IDS), "Each destination must have its own icon"
    print("PASS: all seven 128px RGBA PNG icons are bundled and mapped to scoped sidebar CSS")


def verify_navigation() -> None:
    # The initial run refreshes cached NORA modules before fixture imports.
    probe = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60).run()
    no_exceptions(probe)
    verify_assets()

    from nora.assessment_service import project_snapshot
    from nora.compound_lookup_service import endpoint_lookup_summary, save_lookup_summary
    from nora.compound_review import create_compound_project
    from nora.i18n import PAGE_IDS, page_label

    project = create_compound_project("SIDEBAR-DESIGN-SYNTHETIC")
    project.description = "Synthetic sidebar navigation verification."
    project.assessment_input.context_of_use.question_of_interest = "Retain the saved review during sidebar navigation."
    save_lookup_summary(project, "liver", "Synthetic saved review note; no biological conclusion.")
    original_description = project.description
    original_input = project.assessment_input.to_dict()
    original_snapshot = project_snapshot(project)
    original_note = endpoint_lookup_summary(project, "liver")

    app = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60)
    app.session_state["nora_project"] = project
    app.session_state["nora_language"] = "한국어"
    app.session_state["nav_page"] = "overview"

    with patch("nora.compound_lookup.lookup_compound", side_effect=AssertionError("Sidebar navigation must not trigger a public lookup")):
        app.run()
        no_exceptions(app)
        for language, locale in (("한국어", "ko"), ("English", "en")):
            app.radio(key="nora_language").set_value(language).run()
            no_exceptions(app)
            # AppTest serializes formatters on its main thread, outside the
            # script context. Keep that bare-mode language aligned with the
            # actual app language rather than serializing English options in Korean.
            st.session_state["nora_language"] = language
            for page in PAGE_IDS:
                navigation = app.radio(key="nav_page")
                assert navigation.options == [page_label(item, locale) for item in PAGE_IDS]
                navigation.set_value(page).run()
                no_exceptions(app)
                current = app.session_state["nora_project"]
                assert app.session_state["nav_page"] == page
                assert current.project_id == project.project_id
                assert current.compound_name == "SIDEBAR-DESIGN-SYNTHETIC"
                assert current.description == original_description
                assert current.assessment_input.to_dict() == original_input
                assert endpoint_lookup_summary(current, "liver") == original_note
                assert project_snapshot(current) == original_snapshot
            print(f"PASS: {language}: all seven sidebar targets preserve compound inputs, notes and snapshot")


def main() -> None:
    previous_dir = os.environ.get("NORA_DATA_DIR")
    try:
        with tempfile.TemporaryDirectory(prefix="ntr-sidebar-design-") as directory:
            os.environ["NORA_DATA_DIR"] = directory
            verify_navigation()
    finally:
        if previous_dir is None:
            os.environ.pop("NORA_DATA_DIR", None)
        else:
            os.environ["NORA_DATA_DIR"] = previous_dir


if __name__ == "__main__":
    main()
