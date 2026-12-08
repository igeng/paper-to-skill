#!/usr/bin/env python3
"""Validate a generated paper skill directory (paper-to-skill output).

Checks the structure the converter workflow promises: required files,
frontmatter, section headings, internal links, topic-index references, and
approximate token budgets. Structural problems are errors (non-zero exit);
budget overruns are warnings.

Usage: python tools/validate_generated_skill.py <skill-dir>
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REQUIRED_FILES = ("glossary.md", "methods.md", "cheatsheet.md")
REQUIRED_SECTION_HEADINGS = (
    "## Core Idea",
    "## Research Context",
    "## Key Concepts",
    "## Key Findings",
    "## Connects To",
)
FILE_BUDGETS = (
    ("glossary.md", 1500),
    ("methods.md", 2000),
    ("cheatsheet.md", 1200),
)
SKILL_BUDGET = 4000
SECTION_BUDGET = 3000
TOTAL_BUDGET = 25000
WORDS_PER_TOKEN = 0.75


def estimate_tokens(text: str) -> int:
    """Approximate tokens from whitespace-delimited words (same heuristic as the CLI)."""
    return int(len(text.split()) / WORDS_PER_TOKEN)


def parse_frontmatter(text: str):
    if not text.startswith("---"):
        return None, text
    end = text.find("\n---", 3)
    if end == -1:
        return None, text
    return text[3:end], text[end + 4:]


def get_scalar(frontmatter: str, key: str):
    match = re.search(rf"^{re.escape(key)}:\s*(.*)$", frontmatter, re.MULTILINE)
    return match.group(1).strip().strip('"').strip("'") if match else None


def validate(root: Path) -> tuple[list[str], list[str], dict]:
    errors: list[str] = []
    warnings: list[str] = []

    if not root.is_dir():
        return [f"not a directory: {root}"], warnings, {}

    skill_md = root / "SKILL.md"
    if not skill_md.is_file():
        return ["missing SKILL.md"], warnings, {}

    text = skill_md.read_text(encoding="utf-8")
    frontmatter, body = parse_frontmatter(text)
    info: dict = {"core_tokens": estimate_tokens(body), "total_tokens": 0}

    if frontmatter is None:
        errors.append("SKILL.md: missing YAML frontmatter")
    else:
        name = get_scalar(frontmatter, "name")
        description = get_scalar(frontmatter, "description")
        if not name:
            errors.append("frontmatter: missing name")
        elif not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name):
            errors.append(f"frontmatter: name '{name}' must be kebab-case")
        if not description:
            errors.append("frontmatter: missing description")
        elif len(description) > 1024:
            errors.append(f"frontmatter: description {len(description)} chars > 1024")

    for filename in REQUIRED_FILES:
        if not (root / filename).is_file():
            errors.append(f"missing required file: {filename}")

    sections_dir = root / "sections"
    section_files = sorted(sections_dir.glob("*.md")) if sections_dir.is_dir() else []
    if not section_files:
        errors.append("missing sections/*.md")

    for path in section_files:
        section_text = path.read_text(encoding="utf-8")
        missing = [heading for heading in REQUIRED_SECTION_HEADINGS if heading not in section_text]
        if missing:
            errors.append(f"{path.name}: missing headings {missing}")

    section_links = re.findall(r"\[sec\d+\]\(([^)]+)\)", body)
    if not section_links:
        warnings.append("SKILL.md: no section index links found")
    for target in section_links:
        if not (root / target).is_file():
            errors.append(f"section index link missing file: {target}")

    for filename in REQUIRED_FILES:
        if f"({filename})" in body and not (root / filename).is_file():
            errors.append(f"supporting link missing file: {filename}")

    if "## Topic Index" in body:
        topic_index = body.split("## Topic Index", 1)[1]
        for match in re.finditer(r"\bsec(\d+)\b", topic_index):
            number = int(match.group(1))
            if not 1 <= number <= len(section_files):
                warnings.append(
                    f"Topic Index references sec{number:02d} outside 1..{len(section_files)}"
                )

    total = info["core_tokens"]
    if info["core_tokens"] > SKILL_BUDGET:
        warnings.append(f"SKILL.md body ~{info['core_tokens']} tokens > {SKILL_BUDGET}")
    for filename, budget in FILE_BUDGETS:
        path = root / filename
        if path.is_file():
            tokens = estimate_tokens(path.read_text(encoding="utf-8"))
            total += tokens
            if tokens > budget:
                warnings.append(f"{filename} ~{tokens} tokens > {budget}")
    for path in section_files:
        tokens = estimate_tokens(path.read_text(encoding="utf-8"))
        total += tokens
        if tokens > SECTION_BUDGET:
            warnings.append(f"{path.name} ~{tokens} tokens > {SECTION_BUDGET}")
    if total > TOTAL_BUDGET:
        warnings.append(f"total skill ~{total} tokens > {TOTAL_BUDGET}")
    info["total_tokens"] = total
    return errors, warnings, info


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate a generated paper skill directory.")
    parser.add_argument("skill_dir", help="Path to the generated skill directory")
    args = parser.parse_args()

    root = Path(args.skill_dir)
    errors, warnings, info = validate(root)
    for warning in warnings:
        print(f"  WARN  {warning}")
    for error in errors:
        print(f"  ERROR {error}")
    status = "FAIL" if errors else "OK"
    print(
        f"{status}: {root} - {info.get('core_tokens', 0)} core tokens, "
        f"~{info.get('total_tokens', 0)} total tokens, "
        f"{len(errors)} error(s), {len(warnings)} warning(s)"
    )
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
