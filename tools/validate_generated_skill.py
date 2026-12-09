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
import json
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
COVERAGE_TARGET = 0.9
_SKIP_HEADING_WORDS = (
    "abstract",
    "reference",
    "bibliograph",
    "acknowledg",
    "appendix",
    "supplement",
    "visualization",
)


def estimate_tokens(text: str) -> int:
    """Approximate token count; CJK characters are ~1 token each."""
    cjk_chars = len(re.findall(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]", text))
    non_cjk = re.sub(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]", " ", text)
    words = len(non_cjk.split())
    return int(words / WORDS_PER_TOKEN + cjk_chars)


def _compact_text(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", text.casefold())


def _normalize_heading(title: str) -> str:
    title = re.sub(r"^\s*\d+(?:\.\d+)*[.)]?\s+", "", title)
    return re.sub(r"\s+", " ", title).strip().casefold()


def section_coverage(root: Path, metadata: dict) -> dict:
    """Check how many detected paper headings are represented in section files."""
    headings: list[str] = []
    for entry in metadata.get("section_headings") or []:
        title = entry.get("title", "") if isinstance(entry, dict) else str(entry)
        normalized = _normalize_heading(title)
        if not normalized or any(word in normalized for word in _SKIP_HEADING_WORDS):
            continue
        if normalized not in headings:
            headings.append(normalized)

    sections_dir = root / "sections"
    section_files = sorted(sections_dir.glob("*.md")) if sections_dir.is_dir() else []
    section_text = "\n".join(
        path.read_text(encoding="utf-8").casefold() for path in section_files
    )
    section_compact = _compact_text(section_text)
    unmatched = [
        heading
        for heading in headings
        if heading not in section_text and _compact_text(heading) not in section_compact
    ]
    matched = len(headings) - len(unmatched)
    ratio = matched / len(headings) if headings else 1.0
    return {
        "headings": headings,
        "matched": matched,
        "total": len(headings),
        "ratio": round(ratio, 3),
        "unmatched": unmatched,
    }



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


def validate(root: Path, metadata: dict | None = None) -> tuple[list[str], list[str], dict]:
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

    if metadata is not None:
        coverage = section_coverage(root, metadata)
        info["section_coverage"] = coverage
        if coverage["total"] and coverage["ratio"] < COVERAGE_TARGET:
            warnings.append(
                f"section coverage {coverage['matched']}/{coverage['total']} "
                f"({coverage['ratio']:.0%}) < {COVERAGE_TARGET:.0%}: "
                f"missing {coverage['unmatched']}"
            )

    section_links = re.findall(r"\[[^\]]+\]\((sections/[^)]+)\)", body)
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
    parser.add_argument(
        "--metadata",
        help="metadata.json from paper-to-skill extraction (enables section coverage check)",
    )
    args = parser.parse_args()

    metadata = None
    if args.metadata:
        metadata = json.loads(Path(args.metadata).read_text(encoding="utf-8"))

    root = Path(args.skill_dir)
    errors, warnings, info = validate(root, metadata)
    for warning in warnings:
        print(f"  WARN  {warning}")
    for error in errors:
        print(f"  ERROR {error}")
    status = "FAIL" if errors else "OK"
    coverage = info.get("section_coverage")
    coverage_text = ""
    if coverage:
        coverage_text = (
            f"section coverage {coverage['matched']}/{coverage['total']} "
            f"({coverage['ratio']:.0%}), "
        )
    print(
        f"{status}: {root} - {info.get('core_tokens', 0)} core tokens, "
        f"~{info.get('total_tokens', 0)} total tokens, {coverage_text}"
        f"{len(errors)} error(s), {len(warnings)} warning(s)"
    )
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
