# ToxiGuard NTR

[![NTR Validation](https://github.com/lyn0109-Toxi/ToxiGuard-NORA/actions/workflows/ci.yml/badge.svg)](https://github.com/lyn0109-Toxi/ToxiGuard-NORA/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.11%E2%80%933.14-3776AB)
![Streamlit](https://img.shields.io/badge/Streamlit-1.68%2B-FF4B4B)
![Ontology](https://img.shields.io/badge/Ontology-TG--PTO--ET-138A82)
![License](https://img.shields.io/badge/License-Proprietary-10243F)

**Held-out drug validation → Renal external checks** compares equal review workloads on 31 OMOP controls. Inspect 72-hour cell viability values separately. Baseline alerts and R0–R5 are unchanged. [Results and limitations in Korean](docs/AKI_KR.md)

Switch languages while keeping case filters and review selections. Under **Held-out drug validation → Renal analogues**, inspect three public structures and paired errors. The graph model missed more positives and leaves alerts unchanged. [Methods and results in Korean](docs/ANALOGUES_KR.md)

**NTR** stands for **Nonclinical Toxicity Review**.

Open **Renal misses** to compare extra reviews with and without renal measurements. **Renal evidence and reasons for holding** shows available assay values after structure prediction. [Methods and limitations (KO)](docs/RENAL_KR.md)

Open **Exposure and false alarms** to compare assay and exposure models against paired baseline errors. After structure prediction, open **Exposure review and meeting brief** for an offline PDF, concentrations and hold reasons. [Methods and limitations (KO)](docs/MARGIN_KR.md)

In **Sensitivity and false alarms**, compare held-out drug classifications and a separate 3,348-structure hERG patch-clamp sample. Use **Prioritize NAM evidence** after local structure prediction. Experimental cutoffs do not modify alerts or R0–R5. [Design and results (KO)](docs/SENSITIVE_KR.md)

**Validate on known drugs → Graph and assay evaluation** compares four molecular graph outputs with eight public assays. A separate FDA comparison keeps the existing alerts in place. Open **Graph model and eight public assays** after a structure prediction to check actual measurements and mismatches. [Method and results](docs/GRAPH_NAMS_KR.md)

**Held-out drug validation → Ensemble and uncertainty** compares three models and their average with and without measured assays. Inspect prediction sets, group reviews by structure and open fragment maps after structure prediction. The existing alert rules remain in use. [Protocol and results](docs/ORGAN_ENSEMBLE_KR.md)

**Held-out drug validation → Misses and deferrals** compares missed reference positives with the cost of additional review flags. It also includes a separately screened renal drug table and two additional proximal tubule panels. [Protocol and results](docs/ORGAN_REVIEW_KR.md)

**Held-out drug validation → Liver & kidney calibration** compares structure, measured NAMs, optional human free Cmax and calibration. Fixed holdout accuracy decreased in both organs. This comparison leaves alerts and R0–R5 unchanged. [Methods and limitations](docs/ORGAN_CALIBRATION_KR.md)

**Exposure and external data → QT fusion ML** compares structure, hERG binding and human free Cmax against a separate QT concern dataset. The research view shows new misses, corrected errors and excluded rows. Free Cmax is optional for manual binding records. [Methods, data and limitations](docs/QT_EXPOSURE_ML_KR.md)

**Validate on known drugs → Exposure and external data** links public binding and hepatocyte measurements with human exposure. It separately audits a frozen structure comparator against two external references. Published ratios are descriptive and leave R0–R5 unchanged. [Sources and protocol](docs/EXPOSURE_VALIDATION_KR.md)

**Validate on known drugs → Heart and kidney assays** compares small, separate TdP and proximal tubular injury models and adds hERG flux to the existing cardiac screen. Structure runs support public and manual measurements. [Study definitions, data attribution and limitations](docs/ORGAN_NAMS_KR.md)

**Validate on known drugs → NAM fusion ML** compares 987 paired organ predictions with Tox21 and DILImap measurements. Structure runs can compare local public profiles or a documented manual panel. Misses increased on the fixed holdout. The comparison preserves original alerts and R0–R5. [Protocol and limitations](docs/NAM_FUSION_PROTOCOL_KR.md)

**External liver comparison** in the known-drug validation view compares 43 non-overlapping LiverTox structures to both frozen models. Select **Metabolite and NAM cases** for the separate Simvastatin and Celecoxib walkthroughs. Structure runs include an optional session-only review for target, metabolite, NAM response and human exposure. [Protocol](docs/LIVERTOX_PROTOCOL_KR.md) · [Results and limitations](docs/LINKED_REVIEW_KR.md)

**Validate on known drugs** compares structure-only predictions against three FDA public concern datasets. Scaffold-disjoint cross-validation and the historical holdout are reported separately. The descriptor stack is a secondary comparison with no automatic change to the original decision. [Methods and results](docs/NME_REPLAY_KR.md)

**Existing substance review** accepts names, synonyms, CAS numbers and explicit PubChem identifiers such as `CID:2244`. Five [source-linked examples](README_KR.md#기존-물질-독성-검토) also open without a network search. Each opens a separate review. Public references remain distinct from reviewer notes, measured NAM inputs and evidence approvals.

ToxiGuard NTR is the nonclinical toxicity review app; **NORA** remains the broader strategy and evidence-integration workspace. The repository name and technical identifiers remain unchanged.

ToxiGuard NTR is an ontology-driven evidence-assurance workspace for evaluating whether AI- and New Approach Methodology (NAM) toxicity evidence is:

- technically credible,
- applicable to the candidate product,
- biologically relevant to humans,
- relevant to the intended exposure,
- concordant with independent evidence, and
- sufficient for a defined early drug-development decision.

> **AI predicts toxicity. NTR determines how far the evidence can be trusted.**

NTR does not certify product safety, grant animal-test waivers, predict regulatory approval, or replace expert toxicology judgment.

## v0.20 simulation and verification

Open **LY-03 simulation meeting** on the overview for seven clearly fictional scenes with play/pause controls, reduced motion and PNG/PDF/JSON/CSV exports from one immutable snapshot. **Evidence meaning evaluation** compares the current source router and numeric extraction with a bounded reference corpus or separately adjudicated labels. The packaged examples are synthetic software regressions, not expert or biological validation. Structure screening now leads with model diagnostics and a separate protocol-bound external-evaluation preparation flow. [Usage and verification scope](docs/PRIORITY_IMPROVEMENTS_KR.md).

## v0.19 evidence-case workflow

The customer workspace connects source-linked observations, unresolved questions, conditional study plans and organ-first four-page reports through one case snapshot. PNG, PDF, JSON and CSV exports share values, qualifiers and provenance; a changed case invalidates the prepared PDF. Eligibility criteria, study plans, pharmacology and reported safety observations are separated conservatively rather than treating every organ keyword or IC50 as toxicity evidence.

Open the versioned CKD-508 public case, use the existing PubChem lookup or explicitly search ClinicalTrials.gov registrations, and add or edit structured references. Registry metadata is not an imported safety-results table or proof of test-article identity. Input-readiness checks and the separate unbound-concentration comparison explain missing conditions without changing R0–R5 or inventing NOAEL, safe doses or universal safety margins.

The public demo remains a demo with session-separated workspaces. An optional private OIDC mode fails closed without the required authentication configuration; a real identity provider, controlled deployment and operational data policies must be set up separately. See the [evidence-case workflow, scientific limits and deployment modes](docs/EVIDENCE_CASE_WORKFLOW_KR.md) and [requirements with v0.19 implementation status](docs/NTR_REQUIREMENTS_AND_IMPROVEMENTS_KR.md#9-v019-실제-앱-반영-상태).

## NTR 0.13 integration

The validation update adds strict numeric input checks, stable snapshots for unchanged form saves, safer project transitions, and consistent liver-readout/AI-output gates. [Validation findings and scope](docs/validation/VALIDATION_AND_IMPROVEMENTS_KR.md) · [Synthetic case-study results](docs/validation/CASE_STUDY_RESULTS_KR.md).

Start by entering the compound or active-ingredient name on the overview. Each compound has an independent project with its own documents, reviewed assertions, twelve endpoint workspaces and result history. Starting another compound saves the current review and opens clean inputs; selecting a saved review restores that compound. Names identify the subject and do not create toxicity predictions.

For an unlabeled small-molecule candidate, use **Assessment Input → Structure-based toxicity screening** with SMILES or SDF. Local packaged models provide organ-specific concern-class scores, structural-similarity diagnostics and documented internal scaffold holdout performance. Reference matches and model inference are shown separately. Supported screening models do not cover every review domain and never promote R0–R5 automatically. See the [structure screening guide](docs/STRUCTURE_PREDICTION_KR.md).

**Explore domain** opens that compound's assessment input immediately. The selected domain and compound remain visible while entering evidence and reading results.

Version 0.16 opens a single selected toxicology story, with a finite animated PNG explanation, stop control and static reduced-motion fallback. Search a compound, choose among twelve domains, and inspect source-specific values and context; full text and maps remain optional. Tacrolimus includes dated official table references and explicitly separated clinical-label warnings. Missing values do not mean missing toxicity evidence, and related substance forms remain flagged. Editable notes never become measurements. [Visual toxicology workflow and limits](docs/TOXICOLOGY_VISUAL_DATA_KR.md).

The visual workspace includes 12 transparent PNG domain illustrations, grouped browsing, individual/all-PNG downloads, and an evidence-use result track. [Asset catalogue and prompts](assets/preclinical/README.md). Each domain has its own input, reviewed assertions, expert snapshot and R0–R5 result. Cached roles are recalculated from the evidence snapshot and become stale when source information changes.

Run the reproducible scenario matrix with `python scripts/run_case_studies.py`. It writes JSON and Korean Markdown under `validation_reports/case_studies` and exits unsuccessfully if an expected internal-policy outcome fails. These are synthetic software cases, not measured predictive accuracy or qualified NAM studies.

The Streamlit assessment now uses the source-verified project pipeline: local NTR RDF/SHACL validation, reviewed source assertions, scientific evidence groups, versioned hard gates, and an expert review bound to the current evidence and COU snapshot. R0–R5, the technical ceiling, rule trace, validation issues, and exported RDF share the same result.

See [integration and scientific review](docs/NTR_INTEGRATION_KR.md). The sidebar Golden Case panel includes an entirely synthetic source-linked R4 example. Existing source-free cases remain diagnostic fixtures; loading their inputs into the strict app does not certify their provenance.

## Why NTR

Most AI toxicity tools stop at a prediction. NTR evaluates the evidence around that prediction:

```text
Question of Interest
→ Context of Use
→ Product & Exposure Context
→ AI / NAM Method
→ Method Execution
→ Evidence Assertion & Provenance
→ Credibility / Applicability / Human Relevance
→ Residual Uncertainty & Data Gaps
→ Evidence Role R0–R5
→ Next Evidence & Expert Decision
```

## Current scientific scope

The internal evidence-use calculation covers liver, kidney, cardiovascular, neural, respiratory, immune, genetic, reproductive/developmental, carcinogenicity, local-tolerance, general/repeat-dose and PK/TK domains. [Domain policy and source basis](docs/ENDPOINT_POLICY_KR.md). These are review profiles, not validated predictions or regulatory acceptance criteria. PK/TK evaluates exposure evidence without inferring toxicity absence; its quantitative-AI path is capped at R2 until an appropriate regression-validation schema is available.

Product context includes:

- small-molecule NMEs,
- oligonucleotides and siRNA,
- nanomedicines,
- biologics, and
- gene-therapy candidates.

Supported evidence types include AI/QSAR outputs, 2D human hepatocytes, cocultures, spheroids, organoids, liver-on-chip/MPS, PK/TK, biodistribution, mechanistic evidence, in vivo evidence, and human/class evidence.

## Toxicity guideline references

Assessment and results screens show compact numbered references selected from the saved product and endpoint. Click a number to view the guideline title, review topic, official source link and verification status. Document and evidence-review screens link to the reporting reference; the Project Overview and Rules & Ontology screens contain the complete searchable catalog.

The catalog includes 33 ICH/FDA reading references: 31 historical entries with verification metadata from 2026-10-09, plus two entries appended in v0.19 with official metadata checked on 2026-12-14. The additions record E14/S7B Q&A(R1), October2026 Final, and the general NAMs guidance, March2026 Draft / Not for implementation. Verification covers source metadata and selected sections, not a complete scientific-text, revision-index or related-document review. Historical entries retain their original dates and are not all revalidated by adding the new entries. Reference selection does not determine regulatory applicability or change assessment rules. Numbers are stable catalog identifiers; append new entries without renumbering existing ones. Maintain the bilingual details and verification metadata in `data/toxicity_guideline_references.json`.

## Evidence Role

| Role | Meaning |
|---|---|
| R0 | Not assessable |
| R1 | Hypothesis generating |
| R2 | Screening use |
| R3 | Supportive evidence |
| R4 | Reduction-supporting evidence |
| R5 | Candidate for replacement of a defined endpoint |

`R5` does **not** mean regulatory acceptance, full animal replacement, or product safety certification.

## Quick start

```bash
git clone https://github.com/lyn0109-Toxi/ToxiGuard-NORA.git
cd ToxiGuard-NORA
python -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run streamlit_app.py
```

Then open `http://localhost:8501`.

## Validation

```bash
python scripts/validate.py
python scripts/generate_samples.py  # Rebuild deterministic golden-case artifacts
```

The release gate covers deterministic role classification, evidence extraction, reviewed-assertion application, project persistence, Korean report generation, JSON-LD/Turtle output, and OWL/SHACL parsing.

## Repository map

```text
streamlit_app.py                 Korean Streamlit application
nora/models.py                   Typed assessment objects
nora/engine.py                   Deterministic rule engine
nora/evidence.py                 Document extraction and provenance
nora/assertions.py               Assertion proposal, review, and application
nora/projects.py                 JSON/SQLite project persistence and audit
nora/ontology.py                 JSON-LD and Turtle serialization
nora/reports.py                  Korean Markdown/PDF/CSV reporting
ontology/                        TG-PTO-ET OWL/RDF and SHACL
samples/                         Synthetic golden cases and outputs
tests/                           Scientific and software regression tests
docs/                            Architecture, governance, and deployment
```

## Governance principle

```text
Documents
→ AI proposes evidence assertions
→ Human accepts, corrects, or rejects
→ SHACL validates required structure
→ Deterministic rules assign Data Gaps and Evidence Role
→ LLM may draft an explanation
→ Expert approves high-impact conclusions
```

Only reviewed assertions should influence high-impact decisions.

## Korean documentation

See [README_KR.md](README_KR.md), [GOVERNANCE.md](GOVERNANCE.md), and the files in [`docs/`](docs/).

## License and use

This repository is publicly visible for authorized demonstration and review but is **not open source**. See [LICENSE.md](LICENSE.md), [SECURITY.md](SECURITY.md), and [CONTRIBUTING.md](CONTRIBUTING.md).

물질명을 입력해 PubChem 공개 독성 자료를 찾고, 항목별 검토 초안을 수정할 수 있습니다. [물질명 검색·수정 안내](docs/COMPOUND_LOOKUP_KR.md)를 참고하세요.

SMILES·SDF로 정답이 없는 신약 후보를 로컬에서 스크리닝하고, 장기별 모델 점수·구조 유사범위·내부 시험집합 성능을 PNG·JSON·CSV로 확인할 수 있습니다. [구조 기반 예측 안내](docs/STRUCTURE_PREDICTION_KR.md)를 참고하세요. 예측은 실측 근거나 R0–R5 승인으로 자동 반영되지 않습니다.
