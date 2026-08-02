# Repository Guidelines

## Project Structure & Module Organization

This repository is a compact LaTeX report project. `main.tex` contains the complete manuscript, including tables, equations, and figure placeholders. `references.bib` is the BibLaTeX database cited by the report. `401-26su-proj.pdf` is a course-provided reference document; do not overwrite it. Generated files such as `main.pdf`, `.aux`, `.bbl`, `.bcf`, `.log`, and `.run.xml` are build artifacts and should not be edited by hand.

If the analysis grows, place reproducible code in `scripts/`, cleaned inputs in `data/`, and generated tables or figures in `generated/`. Keep generated results traceable to a script rather than manually transcribing them into LaTeX.

## Build, Test, and Development Commands

- `latexmk -pdf main.tex` builds the report and runs the required PDFLaTeX/Biber passes automatically.
- `latexmk -pdf -pvc main.tex` watches source files and rebuilds while editing.
- `latexmk -C main.tex` removes generated LaTeX artifacts.
- `chktex main.tex` performs a lightweight LaTeX style and syntax check.

The manual fallback is `pdflatex main`, `biber main`, then `pdflatex main` twice. A successful change must compile without errors and resolve all citations and cross-references.

## Coding Style & Naming Conventions

Use four-space indentation inside LaTeX environments and keep one sentence per source line when practical. Prefer semantic commands already defined in `main.tex` (for example, `\modelone` and `\TBD`) over repeated formatting. Use lowercase, descriptive kebab-case labels with a type prefix, such as `tab:worldcup-performance`, `fig:scoreline-heatmap`, and `eq:time-weight`. Add bibliography keys in the existing author/year or source/topic/year style.

## Testing Guidelines

Treat compilation as the primary test. Review `main.log` for undefined references, missing citations, overfull boxes, and package errors, then visually inspect `main.pdf`, especially tables and figures. Before replacing placeholders, follow the reproducibility checklist in the appendix and confirm that generated probabilities, scores, and manuscript claims agree.

## Commit & Pull Request Guidelines

No Git history is available in this checkout. Use concise imperative commits, optionally scoped, such as `docs: clarify validation protocol` or `data: add cleaned match records`. Pull requests should summarize the change, identify affected sections, report the build/check commands run, and include before/after screenshots for layout changes. Link the relevant issue or course requirement and disclose any data-source or methodology changes.
