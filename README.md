# ECE4010J World Cup Poisson Project

This repository contains the reproducible source for **“A Comparative Study of Poisson Models for Predicting Groups F and K of the 2026 FIFA World Cup.”** It compares four Poisson models using a frozen pre-tournament international-match dataset, rolling historical validation, and 50,000 group-stage simulations per model.

## Repository layout

- `main.tex` and `references.bib`: report source and bibliography.
- `scripts/run_analysis.py`: unified analysis, table, and figure pipeline.
- `scripts/test_analysis.py`: probability and FIFA tie-break tests.
- `data/raw/`: frozen upstream CSV snapshot.
- `data/processed/`: reviewed 90-minute scores and audit manifests.
- `generated/`: machine-generated CSV results, LaTeX fragments, and figures.
- `output/pdf/`: current searchable report PDF.
- `401-26su-proj.pdf`: course-provided project specification; do not overwrite.

## Reproduce the analysis

Use Python 3.12 or later from the repository root:

```powershell
python -m pip install -r requirements.txt
python scripts/run_analysis.py
python -m unittest scripts/test_analysis.py
```

The analysis uses the `martj42/international_results` snapshot at commit `65d212aac5deec5157071dcf6e9b05fce0223c84`. Training ends on 10 June 2026; World Cup outcomes are used only for final evaluation.

The upstream football dataset is published under the CC0 1.0 license. Source provenance and file checksums are recorded in `data/processed/data_manifest.json` and `generated/analysis_manifest.json`.

## Build the report

```powershell
latexmk -pdf main.tex
```

The report imports generated tables and figures directly. After a successful build, the submission copy is stored as `output/pdf/WorldCup_Poisson_TermProject.pdf`. Run `latexmk -C main.tex` to remove local LaTeX artifacts.

See `data/README.md` for data preparation details and `AGENTS.md` for contributor conventions.
