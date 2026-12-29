#!/usr/bin/env python3
"""
Main entry point: take a base resume + JD + visa status, produce a tailored
ATS-friendly LaTeX resume, cover letter, Q&A bank, and match report.

Usage:
    python tailor_resume.py \
        --resume /path/to/resume.md \
        --jd     /path/to/jd.txt \
        --visa   h1b \
        --company "Anthropic" \
        --role   "Senior ML Engineer" \
        --template jake \
        --mode aggressive \
        --output-dir ~/Downloads/job-applications

Outputs into  <output-dir>/<Company>_<Role>/  :
    <LastName>_resume.tex
    <LastName>_resume.pdf   (if pdflatex available)
    <LastName>_cover_letter.md
    application_qa.md
    match_report.md
    README.txt
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

# Make sibling scripts importable
sys.path.insert(0, str(Path(__file__).parent))
import extract_keywords as EK
import parse_resume as PR

SKILL_ROOT = Path(__file__).parent.parent
REFERENCES = SKILL_ROOT / "references"


# ---------------------------------------------------------------------------
# LaTeX escaping
# ---------------------------------------------------------------------------

LATEX_ESCAPES = {
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "{": r"\{",
    "}": r"\}",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
    "\\": r"\textbackslash{}",
}


def tex_escape(s: str) -> str:
    if not s:
        return ""
    # Strip Unicode bullet chars
    s = s.replace("•", "").replace("•", "")
    out = []
    for ch in s:
        out.append(LATEX_ESCAPES.get(ch, ch))
    return "".join(out)


# ---------------------------------------------------------------------------
# Tailoring logic
# ---------------------------------------------------------------------------


def tailor(parsed: dict, kw: dict, mode: str) -> tuple:
    """
    Returns (tailored_resume_dict, match_report_dict).
    mode in {honest, balanced, aggressive}
    """
    tailored = deepcopy(parsed)
    report = {
        "company": "",
        "role": "",
        "mode": mode,
        "total_jd_keywords": 0,
        "matched": [],
        "unmatched": [],
        "changes": [],
    }
    jd_terms = {d["term"].lower() for d in kw["required"]} | {
        d["term"].lower() for d in kw["preferred"]
    }
    report["total_jd_keywords"] = len(jd_terms)

    evidence = parsed.get("raw_text", "").casefold()

    def present(term, text):
        return bool(re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", text.casefold()))

    for term in sorted(jd_terms):
        report["matched" if present(term, evidence) else "unmatched"].append(term)

    def relevance(text):
        return sum(present(term, text) for term in jd_terms)

    for category, items in tailored["skills"].items():
        ordered = sorted(items, key=relevance, reverse=True)
        if ordered != items:
            report["changes"].append(f"Reordered skills under {category}")
        tailored["skills"][category] = ordered
    if mode in {"balanced", "aggressive"}:
        for role in tailored.get("experience", []):
            original = role.get("bullets", [])
            ordered = sorted(original, key=relevance, reverse=True)
            if ordered != original:
                report["changes"].append("Reordered existing experience bullets")
            role["bullets"] = ordered
    if mode == "aggressive":
        skills = tailored["skills"]
        tailored["skills"] = dict(
            sorted(
                skills.items(),
                key=lambda pair: relevance(" ".join(pair[1])),
                reverse=True,
            )
        )
        if list(skills) != list(tailored["skills"]):
            report["changes"].append("Prioritized relevant skill groups")
    return tailored, report


# ---------------------------------------------------------------------------
# LaTeX rendering
# ---------------------------------------------------------------------------


def render_jake(tailored: dict) -> str:
    tpl = (REFERENCES / "jake_resume_template.tex").read_text(encoding="utf-8")
    contact = tailored["contact"]
    repl = {
        "FULL_NAME": tex_escape(contact.get("name") or "Your Name"),
        "PHONE": tex_escape(contact.get("phone") or ""),
        "EMAIL": tex_escape(contact.get("email") or ""),
        "LINKEDIN_URL": contact.get("linkedin") or "https://linkedin.com",
        "LINKEDIN_DISPLAY": tex_escape(
            (contact.get("linkedin") or "").replace("https://", "").replace("http://", "")
        ),
        "LOCATION": tex_escape(contact.get("location") or ""),
        "SUMMARY": tex_escape(tailored.get("summary") or ""),
        "SKILLS_BLOCK": _render_skills_block(
            tailored.get("skills", {}), tailored.get("_keywords_extra")
        ),
        "EXPERIENCE_BLOCK": _render_experience_block(tailored.get("experience", [])),
        "EDUCATION_BLOCK": _render_education_block(tailored.get("education", [])),
        "PROJECTS_SECTION": _render_projects_section(tailored.get("projects", [])),
        "AWARDS_SECTION": _render_awards_section(tailored.get("awards", [])),
        "CERTIFICATIONS_SECTION": _render_certifications_section(
            tailored.get("certifications", [])
        ),
    }
    for k, v in repl.items():
        tpl = tpl.replace("{{" + k + "}}", v)
    items = tailored.get("leadership", [])
    if items:
        section = r"\section{Leadership}" + "\n" + r"\begin{itemize}" + "\n"
        section += "\n".join(r"\item " + tex_escape(item) for item in items)
        section += "\n" + r"\end{itemize}" + "\n"
        tpl = tpl.replace(r"\end{document}", section + r"\end{document}")
    return tpl


def render_minimal(tailored: dict) -> str:
    tpl = (REFERENCES / "minimal_template.tex").read_text(encoding="utf-8")
    contact = tailored["contact"]
    repl = {
        "FULL_NAME": tex_escape(contact.get("name") or "Your Name"),
        "PHONE": tex_escape(contact.get("phone") or ""),
        "EMAIL": tex_escape(contact.get("email") or ""),
        "LINKEDIN_URL": contact.get("linkedin") or "https://linkedin.com",
        "LINKEDIN_DISPLAY": tex_escape(
            (contact.get("linkedin") or "").replace("https://", "").replace("http://", "")
        ),
        "LOCATION": tex_escape(contact.get("location") or ""),
        "SUMMARY": tex_escape(tailored.get("summary") or ""),
        "SKILLS_BLOCK_FLAT": _render_skills_flat(
            tailored.get("skills", {}), tailored.get("_keywords_extra")
        ),
        "EXPERIENCE_BLOCK_FLAT": _render_experience_flat(tailored.get("experience", [])),
        "EDUCATION_BLOCK_FLAT": _render_education_flat(tailored.get("education", [])),
        "PROJECTS_SECTION_FLAT": _render_projects_flat(tailored.get("projects", [])),
        "AWARDS_SECTION_FLAT": _render_awards_flat(tailored.get("awards", [])),
        "CERTIFICATIONS_SECTION_FLAT": _render_certifications_flat(
            tailored.get("certifications", [])
        ),
    }
    for k, v in repl.items():
        tpl = tpl.replace("{{" + k + "}}", v)
    items = tailored.get("leadership", [])
    if items:
        section = r"\section{Leadership}" + "\n" + r"\begin{itemize}" + "\n"
        section += "\n".join(r"\item " + tex_escape(item) for item in items)
        section += "\n" + r"\end{itemize}" + "\n"
        tpl = tpl.replace(r"\end{document}", section + r"\end{document}")
    return tpl


# --- Jake template fragment renderers ---


def _render_skills_block(skills: dict, extra: list = None) -> str:
    lines = []
    for category, items in skills.items():
        if not items:
            continue
        cat = tex_escape(category)
        joined = ", ".join(tex_escape(i) for i in items)
        lines.append(rf"     \textbf{{{cat}}}{{: {joined}}} \\")
    if extra:
        lines.append(rf"     \textbf{{Technical Keywords}}{{: {tex_escape(', '.join(extra))}}} \\")
    return "\n".join(lines)


def _render_experience_block(experience: list) -> str:
    lines = []
    for role in experience:
        title = tex_escape(role.get("title", ""))
        company = tex_escape(role.get("company", ""))
        location = tex_escape(role.get("location", ""))
        dates = tex_escape(role.get("dates", ""))
        lines.append(r"    \resumeSubheading")
        lines.append(rf"      {{{company}}}{{{dates}}}")
        lines.append(rf"      {{{title}}}{{{location}}}")
        if role.get("bullets"):
            lines.append(r"      \resumeItemListStart")
            for b in role["bullets"]:
                lines.append(rf"        \resumeItem{{{tex_escape(b)}}}")
            lines.append(r"      \resumeItemListEnd")
    return "\n".join(lines)


def _render_education_block(education: list) -> str:
    lines = []
    for ed in education:
        degree = tex_escape(ed.get("degree", ""))
        school = tex_escape(ed.get("school", ""))
        dates = tex_escape(ed.get("dates", ""))
        details = tex_escape(ed.get("details", ""))
        lines.append(r"    \resumeSubheading")
        lines.append(rf"      {{{school or 'School'}}}{{{dates}}}")
        lines.append(rf"      {{{degree}}}{{{details}}}")
    return "\n".join(lines)


def _render_projects_section(projects: list) -> str:
    if not projects:
        return ""
    lines = [r"\section{Projects}", r"    \resumeSubHeadingListStart"]
    for p in projects:
        name = tex_escape(p.get("name", ""))
        tech = tex_escape(p.get("tech", ""))
        lines.append(r"      \resumeProjectHeading")
        lines.append(rf"          {{\textbf{{{name}}} $|$ \emph{{{tech}}}}}{{}}")
        if p.get("bullets"):
            lines.append(r"          \resumeItemListStart")
            for b in p["bullets"]:
                lines.append(rf"            \resumeItem{{{tex_escape(b)}}}")
            lines.append(r"          \resumeItemListEnd")
    lines.append(r"    \resumeSubHeadingListEnd")
    return "\n".join(lines)


def _render_awards_section(awards: list) -> str:
    if not awards:
        return ""
    lines = [
        r"\section{Awards \& Publications}",
        r" \begin{itemize}[leftmargin=0.15in, label={$\bullet$}]",
    ]
    for a in awards:
        lines.append(rf"    \small{{\item{{{tex_escape(a)}}}}}")
    lines.append(r" \end{itemize}")
    return "\n".join(lines)


def _render_certifications_section(certs: list) -> str:
    if not certs:
        return ""
    lines = [
        r"\section{Certifications}",
        r" \begin{itemize}[leftmargin=0.15in, label={$\bullet$}]",
    ]
    for c in certs:
        lines.append(rf"    \small{{\item{{{tex_escape(c)}}}}}")
    lines.append(r" \end{itemize}")
    return "\n".join(lines)


# --- Minimal template fragment renderers ---


def _render_skills_flat(skills: dict, extra: list = None) -> str:
    lines = []
    for category, items in skills.items():
        if not items:
            continue
        lines.append(rf"\textbf{{{tex_escape(category)}:}} {tex_escape(', '.join(items))}\\")
    if extra:
        lines.append(rf"\textbf{{Technical Keywords:}} {tex_escape(', '.join(extra))}\\")
    return "\n".join(lines)


def _render_experience_flat(experience: list) -> str:
    out = []
    for role in experience:
        out.append(
            rf"\role{{{tex_escape(role.get('title', ''))}}}{{{tex_escape(role.get('dates', ''))}}}{{{tex_escape(role.get('company', ''))}}}{{{tex_escape(role.get('location', ''))}}}"
        )
        if role.get("bullets"):
            out.append(r"\begin{itemize}")
            for b in role["bullets"]:
                out.append(rf"  \item {tex_escape(b)}")
            out.append(r"\end{itemize}")
        out.append("")
    return "\n".join(out)


def _render_education_flat(education: list) -> str:
    out = []
    for ed in education:
        out.append(
            rf"\textbf{{{tex_escape(ed.get('degree', ''))}}}, {tex_escape(ed.get('school', ''))} \hfill {tex_escape(ed.get('dates', ''))}\\"
        )
        if ed.get("details"):
            out.append(rf"\textit{{{tex_escape(ed['details'])}}}\\")
        out.append("")
    return "\n".join(out)


def _render_projects_flat(projects: list) -> str:
    if not projects:
        return ""
    out = [r"\sectionhead{Projects}"]
    for p in projects:
        out.append(rf"\textbf{{{tex_escape(p.get('name', ''))}}}\\")
        if p.get("bullets"):
            out.append(r"\begin{itemize}")
            for b in p["bullets"]:
                out.append(rf"  \item {tex_escape(b)}")
            out.append(r"\end{itemize}")
        out.append("")
    return "\n".join(out)


def _render_awards_flat(awards: list) -> str:
    if not awards:
        return ""
    out = [r"\sectionhead{Awards \& Publications}", r"\begin{itemize}"]
    for a in awards:
        out.append(rf"  \item {tex_escape(a)}")
    out.append(r"\end{itemize}")
    return "\n".join(out)


def _render_certifications_flat(certs: list) -> str:
    if not certs:
        return ""
    out = [r"\sectionhead{Certifications}", r"\begin{itemize}"]
    for c in certs:
        out.append(rf"  \item {tex_escape(c)}")
    out.append(r"\end{itemize}")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Compile to PDF
# ---------------------------------------------------------------------------


def compile_pdf(tex_path: Path, record: dict) -> tuple[Path, str]:
    target = tex_path.with_suffix(".pdf")
    target.unlink(missing_ok=True)
    if shutil.which("pdflatex"):
        try:
            completed = subprocess.run(
                [
                    "pdflatex",
                    "-no-shell-escape",
                    "-interaction=nonstopmode",
                    "-halt-on-error",
                    tex_path.name,
                ],
                cwd=tex_path.parent,
                capture_output=True,
                timeout=45,
                check=False,
            )
            if completed.returncode == 0 and target.is_file() and target.stat().st_size > 0:
                return target, "pdflatex"
        except (OSError, subprocess.TimeoutExpired):
            pass
        finally:
            for ext in (".aux", ".log", ".out"):
                tex_path.with_suffix(ext).unlink(missing_ok=True)
    from render_pdf import render

    render(target, record)
    return target, "reportlab"


def build_cover_letter(tailored: dict, kw: dict, company: str, role: str, why_us: str = "") -> str:
    name = tailored["contact"].get("name") or "Applicant"
    bullets = [b for job in tailored["experience"] for b in job.get("bullets", [])][:2]
    paragraphs = [
        f"Dear {company} hiring team,",
        f"I'm applying for the {role} position.",
        why_us,
        tailored.get("summary", ""),
        *bullets,
        "Thank you for considering my application.",
        f"Best,\n{name}",
    ]
    return "\n\n".join(p for p in paragraphs if p.strip())


def build_qa_bank(tailored: dict, visa: str, company: str, role: str) -> str:
    return (
        f"# Review before applying to {company}\n\nRole requested — {role}\n\n"
        f"Applicant-supplied category — {visa}\n\n"
        "- Confirm current work authorization for this specific position.\n"
        "- Confirm any current or future sponsorship needs.\n"
        "- Check location, start date and salary expectations personally.\n"
        "- Review all claims against the source résumé before submission.\n"
    )


def build_match_report(report: dict, kw: dict) -> str:
    matched_pct = 100 * len(report["matched"]) / max(1, report["total_jd_keywords"])
    changes = "\n".join(f"- {c}" for c in report["changes"]) or "_(original order retained)_"
    unmatched = (
        "\n".join(f"- `{t}`" for t in report["unmatched"]) or "_(none — every JD keyword present)_"
    )
    matched = ", ".join(f"`{t}`" for t in report["matched"]) or "_(none)_"
    return f"""# Match Report — {report.get("company", "?")} / {report.get("role", "?")}

**Mode:** {report["mode"]}
**Coverage:** {len(report["matched"])} / {report["total_jd_keywords"]} JD keywords found in source text ({matched_pct:.0f}%)

## Changes made by the tailorer
{changes}

## Matched keywords
{matched}

## Unmatched keywords (decide if you can honestly claim these)
{unmatched}

> **Honesty check:** if any unmatched term is something you can't claim from real experience,
> don't add it. The skill flags but doesn't fabricate.
"""


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def slugify(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-")


def last_name(full_name: str) -> str:
    parts = full_name.strip().split()
    return parts[-1] if parts else "Resume"


def main():
    ap = argparse.ArgumentParser(description="Tailor a resume to a JD.")
    ap.add_argument("--resume", required=True, help="Path to base resume (md/txt/docx/pdf/tex)")
    ap.add_argument("--jd", required=True, help="Path to job description (text)")
    ap.add_argument(
        "--visa",
        default="other",
        choices=["citizen", "gc", "h1b", "opt", "stem_opt", "other"],
    )
    ap.add_argument("--company", default="Company")
    ap.add_argument("--role", default="Target Role")
    ap.add_argument("--template", default="jake", choices=["jake", "minimal"])
    ap.add_argument("--mode", default="honest", choices=["honest", "balanced", "aggressive"])
    ap.add_argument("--output-dir", default=str(Path.home() / "Downloads" / "job-applications"))
    ap.add_argument(
        "--why-us",
        default="",
        help="One-sentence 'Why this company' to splice into the cover letter",
    )
    args = ap.parse_args()

    resume_text = PR.read_text(Path(args.resume))
    if not resume_text.strip():
        ap.error("Empty input. For a scanned resume, supply extracted text.")
    parsed = PR.parse_resume(resume_text)
    jd_text = Path(args.jd).read_text(encoding="utf-8", errors="replace")
    if not jd_text.strip():
        ap.error("Provide non-empty job description text")
    kw = EK.extract(jd_text)

    tailored, report = tailor(parsed, kw, args.mode)
    report["company"] = args.company
    report["role"] = args.role

    if args.template == "minimal":
        tex_src = render_minimal(tailored)
    else:
        tex_src = render_jake(tailored)

    # Output paths
    out_root = Path(args.output_dir).expanduser()
    out_dir = out_root / f"{slugify(args.company)}_{slugify(args.role)}"
    out_dir.mkdir(parents=True, exist_ok=True)
    last = slugify(last_name(tailored["contact"].get("name") or "Resume")) or "Resume"

    tex_path = out_dir / f"{last}_resume.tex"
    tex_path.write_text(tex_src, encoding="utf-8")

    pdf_path, renderer = compile_pdf(tex_path, tailored)

    (out_dir / f"{last}_cover_letter.md").write_text(
        build_cover_letter(tailored, kw, args.company, args.role, args.why_us),
        encoding="utf-8",
    )
    (out_dir / "application_qa.md").write_text(
        build_qa_bank(tailored, args.visa, args.company, args.role),
        encoding="utf-8",
    )
    (out_dir / "match_report.md").write_text(
        build_match_report(report, kw),
        encoding="utf-8",
    )
    (out_dir / "README.txt").write_text(
        f"Draft packet for review. PDF engine = {renderer}. Check the PDF against your original.\n"
        "The match report counts literal terms in the source. The Q&A is a personal review checklist.\n",
        encoding="utf-8",
    )

    # Print a summary the calling agent can show
    print(
        json.dumps(
            {
                "status": "ok",
                "renderer": renderer,
                "company": args.company,
                "role": args.role,
                "mode": args.mode,
                "visa": args.visa,
                "out_dir": str(out_dir),
                "tex": str(tex_path),
                "pdf": str(pdf_path) if pdf_path else None,
                "coverage": f"{len(report['matched'])}/{report['total_jd_keywords']}",
                "changes": len(report["changes"]),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
