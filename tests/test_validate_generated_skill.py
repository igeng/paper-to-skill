"""Tests for tools/validate_generated_skill.py."""
import subprocess
import sys
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "tools" / "validate_generated_skill.py"

SECTION_BODY = """# Section {number}: Section Title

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


def make_skill(tmp_path: Path, sections: int = 2) -> Path:
    root = tmp_path / "demo-skill"
    (root / "sections").mkdir(parents=True)
    links = "\n".join(
        f"| [sec{number:02d}](sections/{number:02d}-section-{number}.md) | Title {number} |"
        for number in range(1, sections + 1)
    )
    (root / "SKILL.md").write_text(
        "---\n"
        "name: demo-skill\n"
        'description: "Demo skill."\n'
        "---\n\n"
        "# Demo\n\n"
        "## Section Index\n\n"
        "| # | Title |\n|---|---|\n"
        f"{links}\n\n"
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
    for number in range(1, sections + 1):
        (root / "sections" / f"{number:02d}-section-{number}.md").write_text(
            SECTION_BODY.format(number=number), encoding="utf-8"
        )
    return root


def run_tool(skill_dir: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(TOOL), str(skill_dir)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def test_valid_skill_passes(tmp_path):
    result = run_tool(make_skill(tmp_path))
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.startswith("OK:")


def test_missing_supporting_file_fails(tmp_path):
    root = make_skill(tmp_path)
    (root / "glossary.md").unlink()
    result = run_tool(root)
    assert result.returncode == 1
    assert "missing required file: glossary.md" in result.stdout


def test_broken_section_link_fails(tmp_path):
    root = make_skill(tmp_path)
    skill_md = root / "SKILL.md"
    skill_md.write_text(
        skill_md.read_text(encoding="utf-8") + "\n[sec99](sections/99-missing.md)\n",
        encoding="utf-8",
    )
    result = run_tool(root)
    assert result.returncode == 1
    assert "section index link missing file" in result.stdout
