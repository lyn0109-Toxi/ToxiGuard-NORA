"""PNG-led navigation and evidence views. Illustrations never encode a verdict."""
from __future__ import annotations

import io
import zipfile
from dataclasses import dataclass, replace
from functools import lru_cache
from html import escape
from pathlib import Path
from typing import Callable

import streamlit as st

from .i18n import localize_result
from .models import AssessmentInput, AssessmentResult
from .endpoint_profiles import PROFILE_BY_KEY, profile_for_endpoint

ASSET_DIR = Path(__file__).resolve().parents[1] / "assets" / "preclinical"


@dataclass(frozen=True)
class PreclinicalDomain:
    key: str
    ko: str
    en: str
    group: str
    focus_ko: tuple[str, ...]
    focus_en: tuple[str, ...]
    references: tuple[str, ...]
    endpoint: str = ""
    automated: bool = False

    @property
    def image(self) -> Path:
        return ASSET_DIR / f"{self.key}.png"


DOMAINS = (
    PreclinicalDomain("liver", "간독성", "Liver", "organ", ("간세포 기능", "대사", "반복 노출"), ("Cell function", "Metabolism", "Repeat exposure"), ("ICH-M3-R2",), "초기 간독성", True),
    PreclinicalDomain("kidney", "신독성", "Kidney", "organ", ("세뇨관", "사구체", "조직 노출"), ("Tubules", "Glomeruli", "Tissue exposure"), ("ICH-M3-R2",), "신독성"),
    PreclinicalDomain("cardiac", "심장·혈관", "Cardiovascular", "organ", ("전기생리", "수축", "혈관 기능"), ("Electrophysiology", "Contractility", "Vascular function"), ("ICH-S7A", "ICH-S7B"), "심장독성"),
    PreclinicalDomain("neural", "신경계", "Nervous system", "organ", ("신경세포", "네트워크", "기능 변화"), ("Neurons", "Networks", "Functional change"), ("ICH-S7A",)),
    PreclinicalDomain("respiratory", "호흡기", "Respiratory", "organ", ("기도", "폐포", "호흡 기능"), ("Airways", "Alveoli", "Respiratory function"), ("ICH-S7A",)),
    PreclinicalDomain("immune", "면역독성", "Immunotoxicity", "organ", ("면역세포", "염증 신호", "면역 기능"), ("Immune cells", "Inflammatory signals", "Immune function"), ("ICH-S8",), "면역독성"),
    PreclinicalDomain("genetic", "유전독성", "Genotoxicity", "special", ("DNA", "염색체", "유전적 변화"), ("DNA", "Chromosomes", "Genetic change"), ("ICH-S2-R1",), "유전독성"),
    PreclinicalDomain("reproductive", "생식·발생", "Reproduction & development", "special", ("생식 기능", "배아·태아", "발생 단계"), ("Reproductive function", "Embryo & fetus", "Development"), ("ICH-S5-R3",)),
    PreclinicalDomain("carcinogenic", "발암·장기위험", "Carcinogenicity", "special", ("세포 증식", "기전", "장기 노출"), ("Cell proliferation", "Mechanisms", "Long-term exposure"), ("ICH-S1A", "ICH-S1B-R1")),
    PreclinicalDomain("local_tolerance", "국소내약성", "Local tolerance", "special", ("투여 부위", "피부·점막", "제형"), ("Administration site", "Skin & mucosa", "Formulation"), ("ICH-M3-R2", "FDA-REFORMULATION-ALTERNATE-ROUTE")),
    PreclinicalDomain("general_toxicity", "일반·반복투여 독성", "General & repeat-dose toxicity", "design", ("용량", "기간", "다장기 영향"), ("Dose", "Duration", "Multiple organs"), ("ICH-M3-R2", "ICH-S4")),
    PreclinicalDomain("exposure", "PK·TK / 노출 번역", "PK/TK & exposure", "design", ("농도·시간", "조직 분포", "사람 노출"), ("Concentration & time", "Distribution", "Human exposure"), ("ICH-S3A", "ICH-S3B")),
)
DOMAINS = tuple(replace(item, endpoint=PROFILE_BY_KEY[item.key].endpoint, automated=True) for item in DOMAINS)
DOMAIN_BY_KEY = {item.key: item for item in DOMAINS}
GROUPS = {"all": ("전체", "All"), "organ": ("장기·기능", "Organs & function"),
          "special": ("특수독성", "Special toxicity"), "design": ("노출·시험설계", "Exposure & study design")}


def _label(ko: str, en: str, language: str) -> str:
    return en if language == "en" else ko


def domain_for_endpoint(endpoint: str) -> PreclinicalDomain | None:
    profile = profile_for_endpoint(endpoint)
    return DOMAIN_BY_KEY.get(profile.key) if profile else None


def domain_state(domain: PreclinicalDomain, inp: AssessmentInput, result: AssessmentResult | None,
                 states: dict[str, dict] | None = None) -> dict[str, str]:
    current = domain_for_endpoint(inp.context_of_use.target_endpoint)
    is_current = current is not None and current.key == domain.key
    # A role belongs to the endpoint named in the result, never to every card.
    result_key = result.audit.get("endpoint_profile", "liver") if result else None
    if is_current and result is not None and result_key == domain.key:
        return {"ko": f"현재 검토 · {result.evidence_role_code}", "en": f"Current review · {result.evidence_role_code}", "tone": "current"}
    saved = (states or {}).get(domain.key, {})
    role = saved.get("role")
    if saved.get("stale"):
        prefix = f"R{role} · " if type(role) is int and 0 <= role <= 5 else ""
        return {"ko": prefix + "재계산 필요", "en": prefix + "Recalculate", "tone": "stale"}
    if type(role) is int and 0 <= role <= 5:
        return {"ko": f"저장된 평가 · R{role}", "en": f"Saved assessment · R{role}", "tone": "available"}
    return {"ko": "현재 검토 · 미평가" if is_current else "미평가", "en": "Current review · not assessed" if is_current else "Not assessed", "tone": "current" if is_current else "unknown"}


def evidence_steps(result: AssessmentResult | None) -> list[dict[str, str]]:
    if result is None:
        return [{"ko": ko, "en": en, "value": "—", "tone": "unknown"} for ko, en in
                [("채택 근거", "Accepted evidence"), ("근거 그래프 형식", "Evidence graph format"), ("원자료 집단", "Source groups"), ("전문가 검토", "Expert review")]]
    audit = result.audit
    count = audit.get("accepted_assertion_ids")
    accepted = str(len(count)) if isinstance(count, list) else "—"
    conforms = result.ontology_validation.get("conforms")
    expert = audit.get("expert_review_valid")
    return [
        {"ko": "채택 근거", "en": "Accepted evidence", "value": accepted, "tone": "known" if isinstance(count, list) and count else "unknown"},
        {"ko": "근거 그래프 형식", "en": "Evidence graph format", "value": "PASS" if conforms is True else "GAP" if conforms is False else "—", "tone": "known" if conforms is True else "gap"},
        {"ko": "원자료 집단", "en": "Source groups", "value": str(result.evidence_stream_count) if audit.get("legacy_attestation_mode") is False else "—", "tone": "known" if audit.get("legacy_attestation_mode") is False and result.evidence_stream_count >= 2 else "unknown"},
        {"ko": "전문가 검토", "en": "Expert review", "value": "BOUND" if expert is True else "GAP" if expert is False else "—", "tone": "known" if expert is True else "gap"},
    ]


def _inject_css() -> None:
    st.markdown("""<style>
    .nora-shell-header-compact{min-height:78px;padding:.8rem 1rem}
    .nora-shell-header-compact .nora-brand-mark{width:46px;height:46px;flex:0 0 46px;border-radius:14px}
    .nora-shell-header-compact .nora-brand-copy h1{font-size:1.5rem}
    .nora-shell-header-compact .nora-brand-copy p{font-size:.76rem}
    .nora-shell-header-compact .nora-brand-meta{display:none}
    div[data-testid="stColumn"]:has(.nora-language-anchor){min-height:78px;padding:.65rem 1rem}
    .nora-language-anchor strong{display:none}
    .nora-trust-line{padding:.4rem .7rem;margin:.3rem 0;font-size:.74rem}
    .pc-intro{display:flex;justify-content:space-between;align-items:center;gap:1rem;margin:.4rem 0 1rem}
    .pc-eyebrow{font:700 .72rem/1.4 sans-serif;letter-spacing:.13em;color:#148c85;text-transform:uppercase}
    .pc-intro h2{font-size:1.65rem;margin:.2rem 0;color:#142c40;letter-spacing:-.04em}
    .pc-intro p{font-size:.87rem;color:#627583;margin:0}
    .pc-count{border:1px solid #d5e6e3;border-radius:18px;padding:.7rem 1rem;color:#148c85;font-weight:800;white-space:nowrap}
    .pc-card-heading{display:flex;gap:.5rem;align-items:center;justify-content:space-between;margin:.2rem 0 .4rem;flex-wrap:wrap}
    .pc-card-heading strong{font-size:1.03rem;color:#142c40;letter-spacing:-.035em}
    .pc-pill{font-size:.65rem;font-weight:700;border-radius:20px;padding:.25rem .5rem;background:#edf2f4;color:#627583}
    .pc-pill.current,.pc-pill.available{background:#e2f2ee;color:#087a70}
    .pc-pill.stale{background:#fff1e7;color:#805131}
    .pc-keywords{color:#6b7e8a;font-size:.74rem;min-height:1.2rem;margin-bottom:.6rem}
    .pc-hero-title{font-size:1.9rem;letter-spacing:-.045em;color:#142c40;font-weight:850;margin:.4rem 0}
    .pc-source-row{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:.55rem;margin:1rem 0}
    .pc-step{border:1px solid #dde7eb;background:#f5f8fa;border-radius:14px;padding:.75rem .6rem;min-width:0}
    .pc-step small{display:block;color:#6c7f8b;font-size:.68rem;white-space:normal}
    .pc-step strong{display:block;font-size:1.2rem;color:#142c40;margin-top:.2rem}
    .pc-step.known{background:#ebf6f3;border-color:#badfd4}
    .pc-step.gap{background:#fff4ec;border-color:#efd5bf}
    .pc-role-track{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:.35rem;margin:.8rem 0}
    .pc-role{border:1px solid #dce5e9;border-radius:11px;padding:.55rem .3rem;color:#8a9aa5;text-align:center;background:#f7f9fa;min-width:0}
    .pc-role strong{display:block;font-size:1.15rem}.pc-role small{display:block;font-size:.6rem;line-height:1.4}
    .pc-role.active{background:#142c40;border-color:#142c40;color:white;box-shadow:0 5px 15px #142c4018}
    .pc-caption{color:#6d7e88;font-size:.72rem;line-height:1.6;margin:.4rem 0}
    .pc-signals{display:flex;flex-wrap:wrap;gap:.5rem;margin:.5rem 0}
    .pc-signal{border:1px solid #d3e0e7;border-radius:12px;padding:.5rem .65rem;color:#28485a;background:#eef4f7;font-size:.78rem}
    .pc-signal.attention{background:#fff1e7;color:#805131;border-color:#edc9ae}
    .pc-gap-list{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.5rem;margin:.7rem 0 1rem}
    .pc-gap{border:1px solid #ecd8c7;border-radius:13px;background:#fff8f2;padding:.7rem}
    .pc-gap span{font-size:.65rem;color:#996e4e}.pc-gap strong{display:block;color:#624b3a;font-size:.82rem;margin-top:.25rem}
    @media(max-width:700px){.pc-role-track{grid-template-columns:repeat(3,1fr)}.pc-source-row{grid-template-columns:repeat(2,1fr)}.pc-gap-list{grid-template-columns:1fr}.pc-intro h2{font-size:1.35rem}}
    </style>""", unsafe_allow_html=True)


def _picture(domain: PreclinicalDomain, language: str, width: int = 230) -> None:
    if domain.image.exists():
        st.image(str(domain.image), width=width, caption=domain.en if language == "en" else domain.ko)
    else:
        st.caption(_label("그래픽 준비 중", "Illustration pending", language))


@lru_cache(maxsize=1)
def png_archive() -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_STORED) as archive:
        for domain in DOMAINS:
            if domain.image.exists():
                archive.write(domain.image, f"preclinical/{domain.image.name}")
            prompt = ASSET_DIR / f"{domain.key}.prompt.txt"
            if prompt.exists():
                archive.write(prompt, f"preclinical/prompts/{prompt.name}")
    return output.getvalue()


def _choose_domain(domain_key: str, on_assess: Callable[[str], None] | None = None) -> None:
    # Run before the next full render, so no outgoing page widgets remain in a
    # partially rendered frame when the destination changes.
    st.session_state["preclinical_focus"] = domain_key
    if on_assess is not None:
        on_assess(domain_key)


def _render_domain_detail(selected: PreclinicalDomain, language: str, key: str,
                          on_assess: Callable[[str], None] | None = None, review: dict | None = None) -> None:
    with st.expander(_label("선택한 영역 · ", "Selected domain · ", language) + (selected.en if language == "en" else selected.ko), expanded=True):
        if review is not None:
            from .toxicology_dashboard import render_endpoint_data
            render_endpoint_data(review, selected.key, language, key)
        left, right = st.columns([1, 2])
        with left:
            _picture(selected, language, 250)
        with right:
            st.markdown(f'<div class="pc-hero-title">{escape(selected.en if language == "en" else selected.ko)}</div>', unsafe_allow_html=True)
            st.write(" · ".join(selected.focus_en if language == "en" else selected.focus_ko))
            st.caption(_label("각 영역은 해당 성분의 근거와 필수 조건으로 계산합니다. ‘영역 보기’에서 해당 영역의 검토 화면으로 바로 이동합니다." if on_assess else "선택한 그림의 검토 범위입니다. 그림 탐색은 저장된 평가 입력을 바꾸지 않습니다.",
                              "Each domain uses this compound's evidence and required conditions. Explore domain opens its review workspace directly." if on_assess else "Review scope for the selected illustration. Browsing does not change saved assessment inputs.", language))
            if on_assess:
                st.button(_label("이 영역 평가", "Assess this domain", language), type="primary", key=f"pc_assess_{key}_{selected.key}",
                          on_click=_choose_domain, args=(selected.key, on_assess))
            if selected.image.exists():
                st.download_button(_label("이 항목 PNG", "Download this PNG", language), selected.image.read_bytes(), file_name=selected.image.name,
                                   mime="image/png", key=f"pc_png_{key}_{selected.key}")
            st.caption(_label("연결된 가이드라인", "Linked guidance", language))
            from .guideline_references import load_guideline_references
            references = {item["id"]: item for item in load_guideline_references()}
            for identifier in selected.references:
                reference = references.get(identifier)
                if reference:
                    st.link_button(identifier, reference["url"])


def render_preclinical_explorer(inp: AssessmentInput, result: AssessmentResult | None, language: str = "ko", *,
                               key: str = "overview", states: dict[str, dict] | None = None,
                               on_assess: Callable[[str], None] | None = None, review: dict | None = None,
                               show_detail: bool = True) -> None:
    _inject_css()
    st.markdown(f"""<div class="pc-intro"><div><div class="pc-eyebrow">Preclinical evidence atlas</div>
      <h2>{_label('그림으로 보는 전임상 검토', 'Explore nonclinical evidence visually', language)}</h2>
      <p>{_label('항목을 골라 검토 범위와 근거를 확인하세요.', 'Choose a domain to inspect its scope and evidence.', language)}</p></div>
      <div class="pc-count">12 {_label('영역', 'domains', language)}</div></div>""", unsafe_allow_html=True)
    group = st.radio(_label("검토 영역", "Review domains", language), list(GROUPS), horizontal=True,
                     format_func=lambda value: GROUPS[value][1 if language == "en" else 0], key=f"pc_group_{key}")
    selected_key = st.session_state.get("preclinical_focus", "liver")
    domains = [item for item in DOMAINS if group == "all" or item.group == group]
    if selected_key not in {item.key for item in domains}:
        selected_key = domains[0].key
        st.session_state["preclinical_focus"] = selected_key
    if on_assess is None and show_detail:
        _render_domain_detail(DOMAIN_BY_KEY[selected_key], language, key, review=review)
    for start in range(0, len(domains), 3):
        columns = st.columns(3)
        for column, domain in zip(columns, domains[start:start + 3]):
            with column, st.container(border=True):
                _picture(domain, language)
                state = domain_state(domain, inp, result, states)
                name = domain.en if language == "en" else domain.ko
                words = domain.focus_en if language == "en" else domain.focus_ko
                st.markdown(f'<div class="pc-card-heading"><strong>{escape(name)}</strong><span class="pc-pill {state["tone"]}">{escape(state[language])}</span></div>'
                            f'<div class="pc-keywords">{escape(" · ".join(words))}</div>', unsafe_allow_html=True)
                if review is not None:
                    sources = [f for f in review["findings"] if domain.key in f.get("endpoint_keys", [])]
                    values = [m for m in review["measurements"] if domain.key in m.get("endpoint_keys", [])]
                    st.caption(_label(f"원문 {len(sources)}건 · 시험별 수치 {len(values)}건", f"{len(sources)} sources · {len(values)} study values", language))
                st.button(_label("영역 보기", "Explore domain", language),
                          key=f"pc_domain_{key}_{domain.key}", use_container_width=True,
                          on_click=_choose_domain, args=(domain.key, on_assess))
    if on_assess is not None and show_detail:
        _render_domain_detail(DOMAIN_BY_KEY.get(st.session_state.get("preclinical_focus", "liver"), DOMAINS[0]), language, key, on_assess, review)
    st.download_button(_label("12개 항목 PNG 세트 받기", "Download all 12 PNGs", language), png_archive(),
                       file_name="ToxiGuard_preclinical_PNGs.zip", mime="application/zip", key=f"pc_all_{key}")
    st.caption(_label("그림은 검토 항목을 설명하는 개념도입니다. 색이나 장기 모양은 독성 결과·위험도·시험 대체 가능성을 뜻하지 않습니다.",
                      "Conceptual illustrations identify review domains. Color and organ shape do not encode toxicity, risk or replacement eligibility.", language))


def render_current_domain(inp: AssessmentInput, language: str = "ko") -> None:
    _inject_css()
    domain = domain_for_endpoint(inp.context_of_use.target_endpoint)
    if domain is None:
        return
    left, right = st.columns([1, 3])
    with left:
        _picture(domain, language, 150)
    with right:
        st.markdown(f'<div class="pc-eyebrow">Current review domain</div><div class="pc-hero-title">{escape(domain.en if language == "en" else domain.ko)}</div>', unsafe_allow_html=True)
        st.caption(" · ".join(domain.focus_en if language == "en" else domain.focus_ko))
        st.caption(_label("이 영역의 원문·시험계·측정항목과 필수 조건으로 R0–R5를 계산합니다.", "R0–R5 is calculated from this domain's sources, test system, readouts and required conditions.", language))


def render_visual_result(inp: AssessmentInput, result: AssessmentResult, language: str = "ko") -> None:
    _inject_css()
    domain = domain_for_endpoint(inp.context_of_use.target_endpoint)
    localized = localize_result(result, inp, language)
    left, right = st.columns([1, 2.4])
    with left:
        if domain:
            _picture(domain, language, 270)
    with right:
        st.markdown(f'<div class="pc-eyebrow">Evidence use · {_label("안전성 등급 아님", "not a safety rating", language)}</div>', unsafe_allow_html=True)
        domain_name = domain.en if domain and language == "en" else inp.context_of_use.target_endpoint
        st.markdown(f'<div class="pc-hero-title">{escape(domain_name)} · {escape(result.evidence_role_code)}</div>', unsafe_allow_html=True)
        profile = PROFILE_BY_KEY.get(domain.key) if domain else None
        roles_ko = ("평가 불가", "가설", "선별", "보조", "축소 지원", "대체 후보")
        roles_en = ("Unassessable", "Hypothesis", "Screening", "Supporting", "Reduction", "Replacement candidate")
        if profile and profile.is_exposure_only:
            roles_ko = ("평가 불가", "노출 가설", "노출 선별", "번역 보조", "노출시험 축소", "노출시험 대체 후보")
            roles_en = ("Unassessable", "Exposure hypothesis", "Exposure screening", "Translation support", "Exposure reduction", "Exposure replacement")
        track = "".join(f'<div class="pc-role {"active" if role == result.evidence_role else ""}"><strong>R{role}</strong><small>{escape((roles_en if language == "en" else roles_ko)[role])}</small></div>' for role in range(6))
        st.markdown(f'<div class="pc-role-track">{track}</div>', unsafe_allow_html=True)
        st.caption(_label(f"자료 상한 R{result.candidate_role} → 검토 후 사용범위 {result.evidence_role_code}", f"Evidence ceiling R{result.candidate_role} → assigned scope {result.evidence_role_code}", language))
        attention = result.toxicity_direction in {"일관된 양성 신호", "양성 신호", "상충 신호"}
        signal_label = _label("노출 해석", "Exposure interpretation", language) if profile and profile.is_exposure_only else _label("독성 신호", "Toxicity signal", language)
        st.markdown(f'<div class="pc-signals"><div class="pc-signal {"attention" if attention else ""}">{signal_label} · <strong>{escape(localized["toxicity_direction"])}</strong></div>'
                    f'<div class="pc-signal {"attention" if attention else ""}">{_label("개발 우려", "Development concern", language)} · <strong>{escape(localized["development_concern"])}</strong></div></div>', unsafe_allow_html=True)
        status_words = {"PASS": "확인", "GAP": "보완", "BOUND": "일치"}
        steps = "".join(f'<div class="pc-step {item["tone"]}"><small>{escape(item[language])}</small><strong>{escape(status_words.get(item["value"], item["value"]) if language == "ko" else item["value"])}</strong></div>' for item in evidence_steps(result))
        st.markdown(f'<div class="pc-source-row">{steps}</div>', unsafe_allow_html=True)
        st.caption(_label("근거 그래프 형식은 SHACL 구조 검사입니다. 통과는 화학 구조의 정확성, 과학적 타당성 또는 규제기관 수용을 뜻하지 않습니다.", "Evidence graph format refers to the SHACL structural check. A pass does not establish chemical structure accuracy, scientific validity or regulatory acceptance.", language))
        st.caption(_label("그림은 대상 장기, 아래 상태는 실제 프로젝트의 근거·검토 기록입니다.", "The illustration identifies the domain; the states below come from the project's evidence and review records.", language))
        if profile and profile.is_exposure_only:
            st.caption(_label("PK/TK 역할은 특정 노출시험 범위에 한정됩니다. 독성 방향이나 안전성을 판정하지 않습니다.", "PK/TK roles are limited to the specific exposure study. They do not determine toxicity direction or safety.", language))
    gaps = localized["data_gaps"][:3]
    if gaps:
        gap_html = "".join(f'<div class="pc-gap"><span>{escape(gap["rule_id"])}</span><strong>{escape(gap["title"])}</strong></div>' for gap in gaps)
        st.markdown(f'<div class="pc-gap-list">{gap_html}</div>', unsafe_allow_html=True)
    st.caption(_label("세부 과학적 해석과 원문은 아래 펼침 메뉴에서 확인합니다.", "Open the sections below for scientific interpretation and source evidence.", language))
