"""Tests for tools/eval_skill.py (offline evaluation harness)."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
TOOL = REPO / "tools" / "eval_skill.py"
EVALS = REPO / "evals"

SECTION_BODY = """# Section {number}: {title}

## Core Idea
One idea.

## Research Context
- **Motivation**: why.

## Key Concepts
- **Term**: definition.

## Key Findings
1. Finding.

## Connects To
- **Section 2**: related.
"""


def make_skill(tmp_path: Path) -> Path:
    root = tmp_path / "demo-skill"
    (root / "sections").mkdir(parents=True)
    (root / "SKILL.md").write_text(
        "---\n"
        "name: demo-skill\n"
        'description: "Demo skill for tests."\n'
        "---\n\n"
        "# Demo\n\n"
        "## Section Index\n\n"
        "| # | Title |\n|---|---|\n"
        "| [sec01](sections/01-introduction.md) | Introduction |\n"
        "| [sec02](sections/02-methods.md) | Methods |\n\n"
        "## Topic Index\n\n- **Term** → sec01\n\n"
        "## Supporting Files\n\n"
        "- [glossary.md](glossary.md)\n"
        "- [methods.md](methods.md)\n"
        "- [cheatsheet.md](cheatsheet.md)\n",
        encoding="utf-8",
    )
    (root / "glossary.md").write_text("# Glossary\n\n**Term** — definition.\n", encoding="utf-8")
    (root / "methods.md").write_text("# Methods\n\n## Method\n**How**: x.\n", encoding="utf-8")
    (root / "cheatsheet.md").write_text("# Cheatsheet\n\n- Rule.\n", encoding="utf-8")
    for number, title in ((1, "Introduction"), (2, "Methods")):
        (root / "sections" / f"{number:02d}-{title.lower()}.md").write_text(
            SECTION_BODY.format(number=number, title=title), encoding="utf-8"
        )
    metadata = {
        "section_headings": [
            {"title": "Abstract", "line": 1},
            {"title": "1 Introduction", "line": 3},
            {"title": "2 Methods", "line": 5},
            {"title": "References", "line": 7},
        ]
    }
    (tmp_path / "metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
    return root


def run_tool(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(TOOL), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def test_validate_datasets_passes():
    result = run_tool("--validate-datasets", str(EVALS))
    assert result.returncode == 0, result.stdout + result.stderr
    assert "OK: eval datasets" in result.stdout


def test_validate_datasets_reports_broken_file(tmp_path):
    broken = tmp_path / "evals"
    shutil.copytree(EVALS, broken)
    questions = broken / "attention-is-all-you-need" / "questions.jsonl"
    questions.write_text("{\"id\": \"q01\"}\n", encoding="utf-8")
    result = run_tool("--validate-datasets", str(broken))
    assert result.returncode == 1
    assert "ERROR" in result.stdout


def test_static_eval_reports_json(tmp_path):
    root = make_skill(tmp_path)
    result = run_tool(
        "--static",
        "--paper",
        "attention-is-all-you-need",
        "--skill-dir",
        str(root),
        "--metadata",
        str(tmp_path / "metadata.json"),
        "--json",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    report = json.loads(result.stdout)
    assert report["paper"] == "attention-is-all-you-need"
    assert report["status"] in {"pass", "warn", "fail"}
    assert report["section_coverage"]["matched"] == 2
    assert 0.0 <= report["artifact_coverage"]["mean"] <= 1.0
    assert len(report["trigger_proxy"]["details"]) == 16
    assert "query_load_estimate" in report["tokens"]
    assert "query_load_ratio" in report["tokens"]


def test_static_eval_context_load_ratio_warns(tmp_path):
    root = make_skill(tmp_path)
    metadata_path = tmp_path / "metadata-small.json"
    metadata_path.write_text(json.dumps({"estimated_tokens": 100}), encoding="utf-8")
    result = run_tool(
        "--static",
        "--paper",
        "attention-is-all-you-need",
        "--skill-dir",
        str(root),
        "--metadata",
        str(metadata_path),
        "--json",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    report = json.loads(result.stdout)
    assert report["tokens"]["paper_tokens"] == 100
    assert report["tokens"]["query_load_ratio"] > 0.5
    assert any("context load ratio" in warning for warning in report["warnings"])


def test_static_eval_strict_fails_on_low_coverage(tmp_path):
    root = make_skill(tmp_path)
    metadata = {
        "section_headings": [
            {"title": "1 Introduction", "line": 1},
            {"title": "2 Methods", "line": 2},
            {"title": "3 Results", "line": 3},
            {"title": "4 Discussion", "line": 4},
            {"title": "5 Conclusion", "line": 5},
        ]
    }
    metadata_path = tmp_path / "metadata-strict.json"
    metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
    result = run_tool(
        "--static",
        "--paper",
        "attention-is-all-you-need",
        "--skill-dir",
        str(root),
        "--metadata",
        str(metadata_path),
        "--strict",
    )
    assert result.returncode == 1
    assert "status: warn" in result.stdout
