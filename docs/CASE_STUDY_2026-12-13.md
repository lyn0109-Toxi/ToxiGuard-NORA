# Multi-compound hands-on case study — 2026-12-13

The app was operated through its actual browser UI. Public compound searches used the production v0.16.2 app; state-changing feature checks used an isolated workspace running the same source tree (`66d139ccd615f39868e02f78a1c1a099c12fb631`). Supplemental synthetic AppTest checks are separate from these observations. This is software workflow validation, not biological, clinical or regulatory validation.

## Actual compound searches

| Substance | PubChem CID | Retrieved passages | Numeric source records | Observation |
|---|---:|---:|---:|---|
| Tacrolimus | 445643 | 89 | 8 | 4 NOAEL, 2 LOAEL, 2 LD50; CAS 104987-11-3 resolves to the same identity. |
| Acetaminophen | 1983 | 80 | 7 | LD50 records; liver workflow saved, calculated R0 and exported. |
| Doxorubicin | 31703 | 68 | 4 | Free base; cardiac workflow saved, calculated R0 and exported. Salt/liposomal products are separate contexts. |
| Methotrexate | 126941 | 80 | 4 | LD50 records and multi-domain reference tagging displayed. |
| Caffeine | 2519 | 80 | 6 | Five reported records and one human estimated LD50 range; estimates are not nonclinical measurements. |
| Adalimumab | Unresolved | — | — | Current CID lookup did not identify the biologic. Previous caffeine data did not carry over. |

There were six real substance-name queries, one fictional unresolved-name control and one repeated CAS check. The five resolved identities yielded 397 passages and 29 numeric records. These counts are not unique study counts, toxicity severity, search sensitivity or evidence completeness. Some queries are capped at 80 passages. Unresolved identity does not establish absence of a substance or toxicity evidence.

## Directly exercised features

- All 12 Tacrolimus visual domains, loaded PNG/APNG, animation stop/start, reduced-motion fallback, numerical source inspection and conditional study-plan table.
- All 12 Tacrolimus assessment workspaces with distinct QA questions, save, R0 calculation and separate Markdown reports; all 12 states verified in the exported project JSON. Public references alone were not promoted to NAM/AI evidence.
- Review-note edit/save with original 89 findings and eight measurements unchanged; project metadata, local SQLite save, new project and saved project load.
- Result gates, data gaps, evidence ledger and audit trail; Markdown, PDF, project JSON, JSON-LD, Turtle, SHACL JSON and CSV exports; Korean/English navigation and English reports.
- Direct-text synthetic document ingestion and duplicate prevention; invalid source excerpt and missing reviewer rejected; named synthetic approval applied only the reviewed value; external-reference reclassification blocked application.
- Review filters/search, rule catalogue filters, five ontology viewers/downloads, consulting search, unsupported expert-led case boundary and supported-case project creation.
- A clearly fictional Golden Case calculated R4. Changing its question invalidated the earlier expert snapshot and recalculated R3; a new fictional review restored R4. These are software fixtures, not actual expert or experimental validation.
- Legacy atlas filters (6 organ/function, 4 special, 2 exposure/design), cardiac “View domain” navigation and the 12-concept PNG ZIP.

Forty-seven actual downloaded files were preserved locally with file sizes and SHA-256 hashes. The data ZIP contains 13 PNGs plus source JSON; the concept ZIP contains 12 PNGs and 12 prompt text files. Five catalogue Turtle downloads parse successfully. Automated checks additionally cover input integrity, synthetic role boundaries, sidebar persistence and evidence-source gates.

## Improvements in v0.16.3

- Neutral source-value labels and explicit predicted/estimated labels prevent human estimates from being blanket-labelled nonclinical study measurements.
- Unresolved lookup messages specify the PubChem CID scope, biologic limitation and document-evidence path.
- Applying evidence requires at least one approved or modified claim. Empty application preserves existing inputs, results, audit and navigation.
- Explicit alphanumeric model versions such as `Model Version: QA-1.0` are extracted as source-linked proposals; dataset/protocol versions remain distinct.

The new version was rechecked directly in the browser: three proposed claims include QA-1.0, zero approvals disable Apply, caffeine retains 80/6 with estimate labels, and adalimumab displays the CID-scope guidance without inherited caffeine data. CI results belong to the corresponding release commit and are not inferred from this case study.

## Explicitly incomplete checks

Actual file uploads and project JSON import roundtrip were blocked by the Chrome extension's local-file URL permission; the IAB chooser also did not complete. No application upload failure was demonstrated. Supported-format uploads and permanent deletion were not manually passed. Detailed English ontology/policy explanations still contain Korean. Not every feature combination was tested for every substance.

## Source anchors

Compound identities: [Tacrolimus](https://pubchem.ncbi.nlm.nih.gov/compound/445643), [Acetaminophen](https://pubchem.ncbi.nlm.nih.gov/compound/1983), [Doxorubicin](https://pubchem.ncbi.nlm.nih.gov/compound/31703), [Methotrexate](https://pubchem.ncbi.nlm.nih.gov/compound/126941), [Caffeine](https://pubchem.ncbi.nlm.nih.gov/compound/2519). Tacrolimus numerical contexts are linked separately to the [Health Canada-hosted monograph, p.64](https://pdf.hres.ca/dpd_pm/00084007.PDF#page=64) and [ICH S5(R3) table, p.100](https://database.ich.org/sites/default/files/S5-R3_Step4_Guideline_2020_0218.pdf#page=100). Values retain species, route, duration, source form and original dose basis; LD50 is not used to invent NOAEL or a human safe dose.
