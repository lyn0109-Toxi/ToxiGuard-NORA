# Changelog

All notable changes to ToxiGuard NORA are documented here.

## [0.13.1] - 2026-12-10

- Refreshed the complete NORA module generation when source fingerprints change during Streamlit hot reload, preventing an old cached module from hiding newly added APIs.
- Serialized refresh/import operations and kept unchanged reruns on the same module generation.
- Partitioned cached stores by captured source generation so in-flight old callers cannot repopulate a newer generation with an old class.
- Added cold-start, same-version stale-cache and changed-implementation regression checks. Internal policy 2.0.1 and scientific thresholds are unchanged.

## [0.13.0] - 2026-12-10

- Validated twelve domains with reproducible, explicitly synthetic case studies and documented before/after defects.
- Applied existing readout/functional relevance gates to liver NAMs; absent or unrelated readouts cannot retain R4/R5.
- Rejected missing/unrecognized AI outputs as a usable primary method and excluded them from independent source-group counts.
- Replaced numeric truncation, overflow and silent form clamping with exact parsing, finite/range checks and visible errors; malformed reviewed numeric claims block assessment.
- Compared equivalent numeric claims by value while preserving their source text, and canonicalized typed float snapshots so an unchanged form save retains its expert review.
- Preserved custom model modalities, disambiguated saved-project IDs, and saved current edits across project transitions.
- Rejected non-portable JSON values before storage/export and preserved the previous saved review on a failed save.
- Bumped the internal hard-gate policy to 2.0.1. Existing reviews are not automatically reauthorized under the changed policy.

## [0.12.0] - 2026-12-09

- Made domain-card actions open the assessment workspace immediately; selected details no longer remain below twelve cards without visible feedback.
- Added compound/ingredient input at the start, saved compound-review selection, and compound identity in assessment/result context.
- Isolated compound projects, sources, endpoint inputs, results and expert records; another compound starts with unmeasured methods and no inherited evidence.
- Added compound identity checks at assessment, workspace restore and cached-role boundaries. A conflicting name is R0 and requires source review.
- Added project schema 1.1 with backward-compatible compound metadata and source-backed synthetic examples.
- Set a consistent light theme and corrected form-label and submit-button contrast.

## [0.11.0] - 2026-12-09

- Connected all twelve preclinical domains to profile-specific R0–R5 assessment, with 33 source-verified domain conditions and explicit NAM endpoint identity.
- Added independent endpoint inputs, assertion reviews, results and histories to project JSON/SQLite. Domain switches retain prior work without copying liver assay evidence or expert approvals.
- Recalculate cached roles from their evidence snapshot; changed sources invalidate them, and imported result labels cannot override the engine.
- Separated assay-specific exposure conditions from systemic exposure rules; PK/TK evidence never produces a negative toxicity or product-safety conclusion.
- Added domain identity, declared conditions and source-verified conditions to RDF, with SHACL consistency checks and domain-aware synthetic regression cases.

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
