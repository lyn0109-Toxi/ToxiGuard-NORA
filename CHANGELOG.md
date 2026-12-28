# Changelog

All notable changes to ToxiGuard NORA are documented here.

## [0.36.0] - 2026-12-28

- Screened 98 acute renal failure controls, retained 31 for comparison and separated six with no cross-organ overlap.
- Compared review ranking at equal workloads. Added a source notice for exact positive controls that lacked a baseline alert.
- Added 216 cell viability table entries with ceiling flags and eight verified exact structure links. No automatic decision changes.

## [0.35.0] - 2026-12-27

- Completed English rule translations and localized assessment presets. Retain searches, saved project selection and case filters across languages.
- Refresh the displayed choice and radio check mark on language changes, including non-default filters.
- Added a renal graph and three distinct reference scaffolds per query with bilingual visual exports.
- Retained existing decisions after more missed positives in scaffold validation.

## [0.34.0] - 2026-12-27

- Linked rat proximal tubule viability and human OCT2 measurements to exact structures.
- Compared additional renal reviews with and without the renal panel in three cohorts. No automatic alert changes.
- Added Korean and English evidence cards and a review of the 25 new misses from the previous experiment.

## [0.33.0] - 2026-12-27

- Added 24 h cell viability, sodium and calcium channel data and a separate 110-drug human liver microtissue comparison.
- Evaluated paired false alarms and missed positives under a calibration constraint. Existing alerts and R0–R5 are unchanged.
- Added bilingual, structure-specific meeting PDFs and local, confirmation-bound assay inputs.

## [0.32.0] - 2026-12-27

- Added paired error comparisons with fold-specific calibration, asymmetric loss and an exploratory specificity floor.
- Audited the direction of signed hERG measurements against the authors' blocker lists and assessed 3,348 distinct structures on held-out scaffolds.
- Added bilingual per-structure NAM review priorities and exports. Existing alerts and R0–R5 remain unchanged.

## [0.31.0] - 2026-12-27

- Link eight public BioAssays by structure, retaining assay and substance identifiers. Compare independent scaffold groups and alternate readouts for membranes, hERG and AChE.
- Compare a two-layer molecular graph network with fingerprint and ensemble models. Keep FDA concern-class validation separate from assay responses.
- Flag conflicts between measured calls and predictions. Withhold scores for training scaffolds and keep the existing alerts and R0–R5.

## [0.30.0] - 2026-12-26

- Compare Random Forest, XGBoost and MLP on held-out scaffolds, including a paired analysis of assay inputs.
- Show class-conditional prediction sets, missed positives, false alerts and deferrals for liver and kidney.
- Add local fragment maps and follow-up assay suggestions. Group existing reviews by structure without suppressing any organ flags or changing R0–R5.

## [0.29.0] - 2026-12-26

- Retain either liver or renal model's positive flag in research comparisons, defer uncertain interpretations and report all additional false positives.
- Audit a separate renal drug table against reference chemistry and PubChem identity. Add HPTC-B and HK-2 comparisons on common held-out scaffolds.
- Show review status for public or manually entered assays, without changing scores, project evidence or R0–R5.

## [0.28.0] - 2026-12-26

- Link HepG2, HEK293 viability, BSEP inhibition and optional human free Cmax to the liver and renal research models.
- Compare paired held-out predictions, error transitions and calibration. Preserve the original alerts and R0–R5.
- Add a bilingual dashboard, session-only assay entry, reproducible source audit and PNG, CSV and JSON exports.

## [0.27.0] - 2026-12-26

- Fit cardiac proxies with structure, hERG binding and optional exposure. Audit 255 QT labeling records separately from development.
- Display four model comparisons, individual misses, paired uncertainty and source links. Keep candidate scores outside decisions and R0-R5.
- Allow confirmed binding data without human Cmax. Withhold exposure-dependent scores when Cmax is absent.

## [0.26.0] - 2026-12-26

- Compare a frozen cardiac structure classifier to two external references, with scaffold exclusions, uncertainty and matched exposure analyses.
- Link exact structures to SPD binding and human exposure data and to DILImap hepatocyte measurements. Withhold ratios for bounds and conflicting identities.
- Add bilingual figures, source rows and case audits. Preserve existing decisions and prevent manual comparisons across analytes.

## [0.25.0] - 2026-12-26

- Added cardiomyocyte and human proximal tubule assay comparisons with scaffold exclusion, plus an hERG flux analysis against DICTrank.
- Included per-structure measurement review, input checks and paired exports. Original alerts remain unchanged.

## [0.24.0] - 2026-12-25

- Added local assay matching, measured NAM contributions to SMILES predictions, four paired evaluation arms, a separate additional review cohort and per-structure visual exports.
- Preserved original decisions after mixed holdout performance. No automatic R0–R5 changes.

## [0.23.0] - 2026-12-25

- Added a LiverTox comparison of 43 structures across 42 non-overlapping scaffolds, with cohort filters, outcome files and source checks. Kept existing model decisions unchanged.
- Added two public examples and session-only linking of parent and metabolite screens, pharmacology and assay-to-exposure evidence. Mixed-analyte comparisons are blocked.

## [0.22.0] - 2026-12-21

- Added reproducible five-fold structure-only evaluation across 1,044 parent structures and 1,774 organ labels, with the original test partitions reported separately.
- Added an exploratory descriptor stack, paired scaffold intervals, case-level reference links, domain coverage, errors, and bilingual PNG/CSV/JSON exports. Retained the published baseline, R0–R5 rules and previous saved runs.

## [0.21.0] - 2026-12-21

- Added an existing-substance entry point, selected offline references for five exact compound identities, Korean aliases, CAS and CID input, and explicit live-search failure handling.
- Connected sourced label warnings, environmental hazards and study-specific developmental and repeat-dose values to the existing visual review, editing, and customer report workflow. No evidence approval, new predictive model or change to R0–R5 rules.

## [0.20.0] - 2026-12-21

- Added an isolated LY-03 fictional meeting with seven visual scenes, finite play/pause explanation, reduced-motion/static controls and snapshot-consistent PNG, seven-page PDF, JSON and CSV exports.
- Added source-meaning evaluation with bounded synthetic regression fixtures, independently declared/adjudicated label validation, development/evaluation separation, class/numeric/provenance metrics and transparent abstention/errors. Execution success is separate from evaluation quality and expert validation.
- Corrected explicit Korean future-study routing and reported English no-observed-toxicity interpretation while retaining source-scope limitations and no automatic safety/R-role conclusions.
- Added first-view model diagnostics and a frozen-protocol external-evaluation preparation flow with structure/parent-family benchmark overlap audits. No new external dataset, trained weights or claimed individual confidence was added.
- Centralized compound/endpoint display transitions and prepared-report invalidation. Explicit non-project JSON schemas, including simulation/report formats, are rejected by the project importer; supported legacy projects remain readable.
- Added structured software receipts, redacted JUnit, CI artifact retention, dependency-version manifests and integrated public-fixture UI checks. Software regression remains separate from toxicological and biological validation.
- Synchronized public-demo storage and Python compatibility documentation and added a domain glossary.

## [0.19.0] - 2026-12-14

- Separated source documents, passages and identified study IDs; distinguished eligibility criteria, protocols, missing data, pharmacology and observed source findings. Generic IC50 values remain unresolved unless their toxicological meaning is supported.
- Added bounded, compound-bound reference facts and a source-linked CKD-508/ACL-508 public case. Clinical registry discovery imports registration metadata only, without treating enrollment as a safety denominator.
- Connected shared case data to organ panels and generic four-page customer PDF, PNG, JSON and CSV outputs. Changed source facts invalidate prepared reports and previous expert-review snapshots without approving assertions or promoting R roles.
- Bundled licensed, integrity-checked Korean fonts and scientific-symbol fallback for portable PNG/PDF rendering and Unicode extraction on Linux; unsupported display characters produce a clear error while original data exports remain available.
- Added assessment preparation details and existing-study-first NAM planning. Public hERG, blood-pressure and telemetry observations request original reports and exposure coverage before proposing duplicate studies.
- Added a separate, source-context-bound concentration comparison workbench for assay response concentrations and unbound human Cmax. Missing/incompatible data, pharmacology values and dose-based NOAEL are blocked; a ratio is not a safety threshold or R-role decision.
- Isolated anonymous demo session stores and added a fail-closed, optional OIDC deployment boundary with issuer/subject/time checks and workspace-specific cache keys. Organization RBAC, storage encryption and operating retention policies remain separate deployment controls.
- Preserved IDs1-31 in the reading-reference catalog; added the FDA October2026 E14/S7B Q&A(R1) final guidance and March2026 NAM draft with explicit status and review scope. These references do not change internal R0-R5 policy.

## [0.18.0] - 2026-12-14

- Added local SMILES/SDF candidate screening with explicit multi-record selection, normalized structure identity and molecular PNGs. Candidate structures are not sent to external prediction services.
- Added organ-specific model scores, structural applicability diagnostics, source-label matches and documented internal scaffold holdout performance. Unsupported endpoints remain unassessed; scores are not patient adverse-event probabilities.
- Preserved candidate-specific prediction records and JSON/CSV/PNG exports independently of source references, measured assays and R0–R5 evidence roles.

## [0.17.1] - 2026-12-14

- Extended Python compatibility validation through 3.14 after observing that version in the deployed Streamlit environment; CI now covers Python 3.11–3.14.
- Explicitly initialized all three classifier choices when loading the fictional training example, including after a prior baseline-only selection.

## [0.17.0] - 2026-12-14

- Added a source-table binary toxicity validation workbench with confusion matrices, false-negative metrics, 95% intervals, ROC/AP, Brier and calibration diagnostics, plus PNG/CSV/JSON exports.
- Added development-only grouped cross-validation for logistic regression, random forest, gradient boosting and a prevalence baseline. Preprocessing and tuning remain inside training folds; a declared holdout is excluded from model selection.
- Preserved endpoint/compound-scoped analysis records and reproducibility hashes in portable projects. Analysis artifacts do not change reviewed evidence, current-candidate predictions or R0–R5 roles.
- Added strict CSV validation, whole-group bootstrap for repeated rows, undefined/degenerate interval handling and numeric training-range diagnostics. Included fictional examples and FDA/OECD source-status documentation.

## [0.16.3] - 2026-12-13

- Clarified toxicity value labels for mixed reported and predicted/estimated source records and the PubChem CID lookup boundary for biologics.
- Disabled evidence application when no approved or modified claims are available, preserving existing inputs and results.
- Added extraction of explicit alphanumeric model version identifiers while retaining source-linked proposed review status.
- Recorded a hands-on multi-compound case study covering searches, all 12 domains, visual exports, evidence review, consulting cases and snapshot-bound expert review. Browser file upload remains an explicitly documented environment limitation.

## [0.16.2] - 2026-12-13

- Extended portable micro-prefix rendering to source excerpts and other wrapped PNG/APNG text. The display layer retains the prefix while original source strings, URLs and provenance remain unchanged. Regression coverage checks both static and animated rendering.

## [0.16.1] - 2026-12-13

- Kept micro-unit prefixes visible in generated PNG/APNG cards using portable ASCII `u` (`ug/kg`, `uM`). Some server Korean fonts omit the micro-sign glyph; stored units, original excerpts and numeric values remain unchanged.

## [0.16.0] - 2026-12-13

- Distinguished available toxicity references from missing quantitative values, and corrected tacrolimus hydrate annotations that were mistaken for unsupported dose denominators. Related-form values retain an explicit form/dose-basis warning.
- Added a bounded, exact-CID tacrolimus reference registry with three clinical-label paraphrases and six individually sourced ICH/Health Canada nonclinical table values. Existing saved reviews receive dated source supplementation once, preserving failed lookup attempts, manual notes, original retrieval time and source/snapshot history.
- Changed the compound overview to one selected visual story with finite four-step animation, stop control and reduced-motion fallback. Moved duplicate full maps, illustration grids, original text and project tools into optional sections; compacted search and branding after compound selection.
- Shortened figure highlights, distinguished clinical warnings from official table transcriptions, retained full originals in exports, removed empty numeric cards and reduced figure height when fewer values are present.
- Preserved literal gestational exposure windows and study-specific units. Clinical warnings do not become measured nonclinical values or authorize NAM/AI evidence.

## [0.15.0] - 2026-12-12

- Requires Streamlit 1.68 or later for the source-linked dashboard widget APIs.
- Added a compound-specific, source-linked twelve-domain toxicology data map, individual data PNGs, a PNG/source ZIP and an opt-in four-frame APNG explanation with reduced-motion static fallback.
- Extracted explicitly labelled NOAEL, LOAEL, LD50, LC50, IC50, EC50 and BMDL values from retained public passages and classified uploaded originals. Preserved comparisons, ranges, units, species, route, duration, predicted/source-reported distinction and provenance without pooling studies or deriving human doses.
- Preserved PubChem numeric Number/Unit values and same-Information context, prioritized explicit metric passages within the bounded retrieval cap and disclosed uncollected external ToxValDB tables.
- Added conditional study-design proposals for all twelve domains. Missing product/route/stage/duration stays visible; proposals do not establish regulatory requirements or NAM acceptance.
- Kept manual notes separate from numeric source data and left evidence approvals, R0–R5 policy, snapshots and scientific assay inputs unchanged by search.

## [0.14.1] - 2026-12-10

- Added seven original transparent PNG sidebar icons to the existing native, keyboard-accessible workspace navigation.
- Refined sidebar selection, contrast, spacing, main surfaces, forms, tabs and button hierarchy without changing review inputs or assessment policy.
- Added brief entry, hover and score transitions with a full reduced-motion fallback; retained visible keyboard focus and responsive sidebar sizing.
- Added a bilingual navigation verification that preserves compound inputs, saved notes and evidence snapshots across all seven destinations.

## [0.14.0] - 2026-12-10

- Changed compound intake to search public PubChem toxicity annotations by name, synonym or CAS number, with explicit selection when several CIDs match.
- Retained original excerpts, upstream attribution, source URLs, compound identifiers and retrieval time; grouped findings across twelve review domains without inferring a toxicity result.
- Added editable domain review drafts, preserved manual corrections across refreshes, and recorded original revisions and edit history in project schema 1.2 JSON/SQLite.
- Kept public originals classified as external references and prevented their relabeling from authorizing measured-study evidence. No NAM/AI measurements, approvals or R0–R5 thresholds are generated by a name search.
- Preserved saved results on failed refresh, reused identical reference documents, and invalidated expert snapshots when substantive public review content changes.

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
