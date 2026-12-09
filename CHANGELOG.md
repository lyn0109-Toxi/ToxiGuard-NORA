# Changelog

All notable changes to ToxiGuard NORA are documented here.

## [0.10.1] - 2026-12-09

- Added twelve original transparent PNG illustrations and a visual preclinical domain atlas with grouped navigation and PNG downloads.
- Made overview, assessment context and results lead with graphics; detailed interpretation and metrics remain available in expanders.
- Preserved visible toxicity direction and development concern alongside the R0–R5 evidence-use track.
- Kept domain exploration independent of saved inputs and scoped automated assessment to early liver toxicity.

## [0.10.0] - 2026-12-09

- Connected NTR ontology and local SHACL validation to the Streamlit assessment pipeline.
- Added a versioned R0–R5 hard-gate policy, technical ceiling, explicit rule trace and source-based high-impact conditions.
- Bound expert review to the current input, source, COU, ontology and policy snapshot.
- Added named assertion review records, prior review/result history, source-field coverage and original-data group deduplication.
- Excluded invalid NAM runs from diagnostic contributions and enabled a scoped NAM-only R5 evaluation path.
- Added a fully synthetic source-linked R4 example, import/type boundaries and JSON-LD/Turtle validation round-trip tests.
- Preserved the legacy `evaluate(input)` attestation API for existing diagnostic fixtures. The application uses `assess_project` for strict assessment.

## [0.4.0] - 2026-08-26

### Added

- dedicated GitHub repository layout
- repository governance, security, contribution, and roadmap documents
- scientific issue templates and pull-request checklist
- GitHub Actions CI for Python 3.11 and 3.12
- centralized app, ontology, rule-set, and project-schema versions
- GitHub publication helper scripts

### Carried forward from 0.3

- Korean Streamlit Evidence Assurance workspace
- document extraction and provenance
- reviewed Evidence Assertion workflow
- deterministic EarlyTox rule engine
- Evidence Role R0–R5
- Korean Markdown/PDF/CSV reporting
- JSON-LD and Turtle export
- SQLite and project JSON persistence
- TG-PTO-ET OWL/RDF and SHACL

## 0.4.1 - Bilingual language hotfix

- Added a top-right `한국어 | English` language switch.
- Preserved project, document, assertion, and assessment state during language changes.
- Added bilingual UI labels, Golden Cases, Markdown/PDF reports, and Data Gap CSV exports.
- Unified the footer regulatory notice with the same `nora_language` session-state key.
- Added bilingual regression tests and two-language Streamlit smoke coverage.
