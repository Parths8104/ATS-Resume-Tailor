import json
import subprocess
import sys
from pathlib import Path

import pdfplumber
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import parse_resume as parse  # noqa: E402
import tailor_resume as tailor  # noqa: E402


@pytest.mark.parametrize("mode", ["honest", "balanced", "aggressive"])
def test_no_invented_skill(mode):
    source = parse.parse_resume("Casey Example\nSkills\nLanguages: JavaScript, Python, CI/CD")
    kw = {
        "required": [{"term": s} for s in ["Java", "Python", "Kubernetes"]],
        "preferred": [],
    }
    output, report = tailor.tailor(source, kw, mode)
    assert report["matched"] == ["python"]
    assert "Kubernetes" not in tailor.render_jake(output)
    assert "CI/CD" in tailor.render_minimal(output)


def test_batch(tmp_path):
    jobs = tmp_path / "jobs.json"
    jobs.write_text(
        json.dumps(
            [
                {
                    "company": "Demo",
                    "role": "Engineer",
                    "jd": "Required skills: Python, SQL",
                }
            ]
        )
    )
    src = next((ROOT / "examples/inputs").glob("01*resume.md"))
    out = subprocess.check_output(
        [
            sys.executable,
            str(ROOT / "scripts/batch_apply.py"),
            "--resume",
            str(src),
            "--jobs",
            str(jobs),
            "--output-dir",
            str(tmp_path),
        ],
        text=True,
    )
    assert json.loads(out)["succeeded"] == 1
    assert "Demo_Engineer" in (tmp_path / "manifest.md").read_text()
    with pdfplumber.open(next(tmp_path.rglob("*.pdf"))) as pdf:
        assert "Casey" in pdf.pages[0].extract_text()


def test_leadership_preserved_in_both_templates():
    record = parse.parse_resume("Casey Example\nLeadership\n- Mentored two engineers.")
    for render in (tailor.render_jake, tailor.render_minimal):
        assert "Mentored two engineers." in render(record)


def test_duplicate_packet_is_reported(tmp_path):
    path = tmp_path / "jobs.json"
    path.write_text(json.dumps([{"company": "Example", "role": "Engineer", "jd": "Python"}] * 2))
    source = next((ROOT / "examples/inputs").glob("02*resume.md"))
    run = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/batch_apply.py"),
            "--resume",
            str(source),
            "--jobs",
            str(path),
            "--output-dir",
            str(tmp_path),
        ],
        text=True,
        capture_output=True,
    )
    assert run.returncode == 1
    assert json.loads(run.stdout)["succeeded"] == 1
    assert "duplicate output path" in (tmp_path / "manifest.md").read_text()
