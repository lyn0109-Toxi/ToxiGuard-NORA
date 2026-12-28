# Third-Party Notices

NORA currently depends on the following open-source Python packages, each governed by its own license:

- Streamlit
- pandas
- pypdf
- python-docx
- openpyxl
- ReportLab
- RDFLib

The repository does not redistribute regulatory guideline text. Regulatory documents, pharmacopoeial content, scientific publications, datasets, and model outputs remain subject to their original terms, licenses, and access controls.

## Renal validation data in version 0.36.0

- OHDSI MethodEvaluation 2.4.2, [commit d730591](https://github.com/OHDSI/MethodEvaluation/tree/d7305910f6c6a390a9e423ffc1685a97c017183e), under [Apache License 2.0](docs/APACHE-2.0.txt). NTR extracted the acute renal failure rows from OMOP and EU-ADR, linked public structures, added exclusion codes and recalculated comparisons. Credit to the OHDSI MethodEvaluation authors and the OMOP and EU-ADR investigators.
- Sakolish et al., [Comparative Analysis of Proximal Tubule Cell Sources for In Vitro Studies of Renal Proximal Tubule Toxicity](https://doi.org/10.3390/biomedicines13030563), Biomedicines 2025. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). NTR reformatted numerical values from Tables S1 and S3, flagged ceiling values and mapped eligible structures.
- Structure and identifier lookups used [NCBI PubChem](https://pubchem.ncbi.nlm.nih.gov/). The control definitions and cell viability readouts remain distinct.
