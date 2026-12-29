# ATS Resume Tailor

A local document-processing tool that ranks existing résumé content against a job description. It works through Python scripts and can also be invoked as a skill. Matching uses a vocabulary and text rules. No hosted model or trained hiring predictor is involved.

## Run a sample

Use Python 3.12 from the repository root.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest -q
python scripts/tailor_resume.py --resume examples/inputs/01_h1b_principal_resume.md --jd examples/inputs/01_h1b_principal_jd.txt --company Example --role "Software Engineer" --output-dir output
```

The output directory contains PDF and LaTeX versions, a draft cover letter, a personal review checklist and a match report. The command prints a JSON summary including the PDF engine. If pdfLaTeX is unavailable or fails, ReportLab produces a simpler layout. The fallback can have different page breaks.

## What changes

| Mode | Action |
| --- | --- |
| `honest` | Reorder existing skills within each group. This is the default. |
| `balanced` | Also reorder existing bullets within each job. |
| `aggressive` | Also reorder skill categories by relevance. |

All modes preserve the original claims. Coverage counts distinct required and preferred terms found in the original text, ignoring case. A name match cannot establish proficiency. Inspect unmatched terms and check every rendered section against the source. Multi-column PDFs, image-only files and unusual headings can lose content.

## Batch use

Supply a JSON array or CSV with `company`, `role` and `jd`. The JD can be text or a file path. Run `python scripts/batch_apply.py --resume resume.md --jobs jobs.json --output-dir output`. Duplicate output paths in a batch are flagged. The manifest records successful and skipped jobs, with nonzero exit on partial failure. Use a fresh output folder for each batch.

Run `make example` on Unix to generate three sample packets. The samples are test inputs with placeholder contacts. Use your own verified information for an application. No applications are submitted.
