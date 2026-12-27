"""Standalone fictional meeting view; deliberately accepts no real project."""
from __future__ import annotations

import streamlit as st

from .translated_widgets import translated_choice
from .simulation import (CASE_PATH, FICTION_LABEL, SCENE_IDS, build_simulation_csv,
                         build_simulation_json, load_simulation_snapshot)
from .simulation_visuals import (build_simulation_animation_html, build_simulation_pdf,
                                 build_simulation_png, scene_title)


def render_simulation_workbench(*, language: str = "ko", key: str = "ly03_simulation") -> dict | None:
    """Read-only canonical scenario. Session controls never enter ProjectBundle.

    Integration: call from any authenticated/public-demo page. The host retains
    responsibility for its existing workspace access checks and navigation.
    """
    language = "en" if language == "en" else "ko"
    l = lambda ko, en: en if language == "en" else ko
    try:
        data = load_simulation_snapshot()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        st.error(l("가상 시연 자료를 확인해 주세요: ", "Review the packaged simulation scenario: ") + str(exc))
        return None
    digest = data["snapshot_sha256"]
    st.markdown("### " + l("LY-03 가상 미팅", "LY-03 fictional meeting"))
    st.caption("SIMULATION · " + FICTION_LABEL + " · " + l("실제 프로젝트·승인·R역할에 반영되지 않습니다.", "Isolated from real projects, approvals and R roles."))
    # Streamlit keeps keyed widget identities while format_func labels change.
    # Explicitly resend the canonical choice on translation so the browser does
    # not retain the old formatted option string. Ordinary reruns keep user edits.
    presentation_language = key + "_widget_language"
    if st.session_state.get(presentation_language) != language:
        for suffix, choices in (("scene", SCENE_IDS), ("view", ("animation", "static"))):
            widget_key = key + "_" + suffix
            choice = st.session_state.get(widget_key)
            if choice in choices:
                st.session_state[widget_key] = choice
        reduced_key = key + "_reduced"
        if type(st.session_state.get(reduced_key)) is bool:
            st.session_state[reduced_key] = st.session_state[reduced_key]
    st.session_state[presentation_language] = language
    scene_column, view_column, motion_column = st.columns([2, 2, 1])
    scene = translated_choice(scene_column.selectbox, l("시연 장면", "Simulation scene"), SCENE_IDS,
                         format_func=lambda item: scene_title(item, language), key=key + "_scene")
    view = translated_choice(view_column.radio, l("표시 방식", "Display mode"), ["animation", "static"],
                         format_func=lambda item: l("애니메이션 설명", "Animated explanation") if item == "animation" else l("정적 보기", "Static view"),
                         horizontal=True, key=key + "_view")
    reduced = motion_column.checkbox(l("동작 줄이기", "Reduce motion"), key=key + "_reduced")
    try:
        png = build_simulation_png(data, scene=scene, language=language)
        if view == "static" or reduced:
            st.image(png, width="stretch")
        else:
            st.iframe(build_simulation_animation_html(data, scene=scene, language=language, show_view_controls=False),
                      height="content", alt=l("LY-03 가상 장기 관찰 애니메이션", "LY-03 fictional organ observation animation"))
    except (OSError, ValueError) as exc:
        st.error(l("시연 그림을 표시할 수 없습니다: ", "Cannot render simulation graphics: ") + str(exc))
        return None
    with st.expander(l("가상 원자료·시험 조건", "Fictional sources and study conditions")):
        st.caption(f"{CASE_PATH} · {data['scenario_version']}")
        st.caption("SHA256 " + digest)
        st.caption(l("모든 값은 검토된 시나리오의 고정 예시입니다. 실측 독성 근거로 채택하지 않습니다.",
                     "All values are fixed fictional scenario examples, never adopted as measured toxicity evidence."))
        if scene in {"liver", "kidney"}:
            row = data["case"]["liver_NAM" if scene == "liver" else "kidney_NAM"]
            rep = row["replication"]
            st.write(l(f"독립 donor n={rep['independent_n_for_summary']}; donor당 technical wells={rep['technical_wells_per_donor']}; 총 technical wells={rep['total_technical_wells_per_condition']}",
                       f"Independent donor n={rep['independent_n_for_summary']}; technical wells per donor={rep['technical_wells_per_donor']}; total technical wells={rep['total_technical_wells_per_condition']}"))
        relevant = {"liver": ["SIM-LY03-LIVER-01"], "cardiac": ["SIM-LY03-CARD-01"], "kidney": ["SIM-LY03-KID-01"],
                    "pharmacology": ["SIM-LY03-PHARM-01"], "rat": ["SIM-LY03-RAT28-01"],
                    "protocol": ["SIM-LY03-PROTO-01"], "exposure": ["SIM-LY03-PKGAP-01", "SIM-LY03-LIVER-01", "SIM-LY03-CARD-01"]}[scene]
        for source in data["case"]["sources"]:
            if source["source_id"] in relevant:
                st.write(source["source_id"] + " · " + source["title_ko"])
                st.caption(source["location"] + " · " + FICTION_LABEL)
        st.json(data["case"][{"liver": "liver_NAM", "cardiac": "cardiac_hERG", "kidney": "kidney_NAM",
                              "pharmacology": "pharmacology", "rat": "existing_rat_report",
                              "protocol": "clinical_protocol", "exposure": "exposure_gap"}[scene]], expanded=False)
    with st.expander(l("시연 PNG·PDF·JSON·CSV", "Simulation PNG, PDF, JSON and CSV")):
        stem = f"LY03_SYNTHETIC_DATA_{digest[:12]}"
        st.download_button(l("가상 시연 PNG", "Fictional simulation PNG"), png,
                           file_name=f"{stem}_{scene}_{language}.png", mime="image/png", key=key + "_png")
        st.download_button(l("가상 시연 JSON", "Fictional simulation JSON"), build_simulation_json(data),
                           file_name=f"{stem}.json", mime="application/json", key=key + "_json")
        st.download_button(l("가상 시연 CSV", "Fictional simulation CSV"), build_simulation_csv(data),
                           file_name=f"{stem}.csv", mime="text/csv", key=key + "_csv")
        if st.button(l("가상 시연 7쪽 PDF 준비", "Prepare fictional seven-page PDF"), key=key + "_prepare_pdf"):
            st.session_state[key + "_pdf_ready"] = (digest, language)
        if st.session_state.get(key + "_pdf_ready") == (digest, language):
            try:
                pdf = build_simulation_pdf(data, language=language)
            except (OSError, ValueError) as exc:
                st.error(l("시연 PDF를 생성할 수 없습니다: ", "Cannot create simulation PDF: ") + str(exc))
            else:
                st.download_button(l("가상 시연 7쪽 PDF", "Fictional seven-page PDF"), pdf,
                                   file_name=f"{stem}_{language}.pdf", mime="application/pdf", key=key + "_pdf")
        st.caption(l("가상 표시·원본 시나리오·버전·같은 SHA256을 보존합니다. PDF에는 동일 JSON도 첨부됩니다.",
                     "All exports retain fiction labels, scenario, version and the same SHA256. The PDF also attaches the exact JSON."))
    return {"mode": "simulation", "scene": scene, "view": "static" if reduced else view, "snapshot_sha256": digest}
