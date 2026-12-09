#!/usr/bin/env python3
"""Static evaluation harness for paper-to-skill generated skills.

This is the offline (L0/L1) layer: artifact validation, section coverage,
artifact mention coverage from golden questions, checklist coverage, and a
lexical trigger proxy. Runtime/effectiveness evaluation (L2) builds on the
same datasets but requires an agent + model; see evals/README.md.

Usage:
  python tools/eval_skill.py --validate-datasets evals
  python tools/eval_skill.py --static --paper attention-is-all-you-need \\
      --skill-dir /path/to/skill --metadata /path/to/metadata.json [--json]
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TOOLS_DIR.parent
sys.path.insert(0, str(TOOLS_DIR))

import validate_generated_skill as vgs  # noqa: E402

DEFAULT_EVALS_DIR = REPO_ROOT / "evals"
DEFAULT_PAPER = "attention-is-all-you-need"
SUPPORT_FILES = ("glossary.md", "methods.md", "cheatsheet.md")
QUESTION_TYPES = {"numeric", "formula", "method", "concept"}
DIFFICULTIES = {"core", "extended"}
STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "did", "do", "does",
    "for", "from", "how", "in", "is", "it", "of", "on", "or", "the", "to",
    "was", "were", "what", "when", "which", "who", "why", "with", "we", "you",
})
TOKEN_RE = re.compile(r"[a-z0-9]+|[\u4e00-\u9fff]{2,}")
COVERAGE_TARGET = 0.9
TERM_TARGET = 0.9
ARTIFACT_TARGET = 0.8
TRIGGER_F1_TARGET = 0.8


def estimate_tokens(text: str) -> int:
    return vgs.estimate_tokens(text)


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_jsonl(path: Path) -> list[dict]:
    records = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if line.strip():
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{line_number}: invalid JSON: {exc}") from exc
    return records


def _norm(text: str) -> str:
    text = text.replace("−", "-").replace("–", "-").replace("—", "-")
    return re.sub(r"\s+", " ", text).strip().casefold()


def _compact(text: str) -> str:
    return re.sub(r"[\s`*_^()\[\]{}<>/\\.,;:·•√]+", "", _norm(text))


def term_present(term: str, norm_text: str, compact_text: str) -> bool:
    return _norm(term) in norm_text or _compact(term) in compact_text


def content_tokens(text: str) -> set[str]:
    return {
        token
        for token in TOKEN_RE.findall(text.casefold())
        if len(token) > 1 and token not in STOPWORDS
    }


def load_paper(evals_dir: Path, paper_id: str):
    registry = load_json(evals_dir / "papers.json")
    papers = {paper["id"]: paper for paper in registry.get("papers", [])}
    if paper_id not in papers:
        raise ValueError(f"paper '{paper_id}' not found in {evals_dir / 'papers.json'}")
    paper = papers[paper_id]
    dataset_dir = evals_dir / paper["dataset_dir"]
    return (
        paper,
        load_jsonl(dataset_dir / "questions.jsonl"),
        load_json(dataset_dir / "checklist.json"),
        load_jsonl(dataset_dir / "trigger_prompts.jsonl"),
    )


def validate_datasets(evals_dir: Path) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    registry_path = evals_dir / "papers.json"
    if not registry_path.is_file():
        return [f"missing {registry_path}"], warnings
    try:
        registry = load_json(registry_path)
    except (OSError, ValueError) as exc:
        return [f"papers.json: {exc}"], warnings
    papers = registry.get("papers")
    if not isinstance(papers, list) or not papers:
        return ["papers.json: 'papers' must be a non-empty list"], warnings

    seen: set[str] = set()
    for index, paper in enumerate(papers):
        where = f"papers[{index}]"
        for field in ("id", "title", "skill_name", "dataset_dir"):
            if not isinstance(paper.get(field), str) or not paper.get(field):
                errors.append(f"{where}: missing/empty '{field}'")
        paper_id = paper.get("id")
        if paper_id in seen:
            errors.append(f"{where}: duplicate id '{paper_id}'")
        seen.add(paper_id)
        dataset_dir = evals_dir / str(paper.get("dataset_dir", ""))
        for filename in ("questions.jsonl", "checklist.json", "trigger_prompts.jsonl"):
            if not (dataset_dir / filename).is_file():
                errors.append(f"{where}: missing {dataset_dir / filename}")
        questions_path = dataset_dir / "questions.jsonl"
        if questions_path.is_file():
            try:
                questions = load_jsonl(questions_path)
            except ValueError as exc:
                errors.append(str(exc))
                questions = []
            if len(questions) < 10:
                warnings.append(f"{where}: only {len(questions)} golden questions (>=10 recommended)")
            question_ids: set[str] = set()
            for question in questions:
                qid = question.get("id")
                if not qid or qid in question_ids:
                    errors.append(f"{where}: question missing/duplicate id '{qid}'")
                question_ids.add(qid)
                for field in ("question", "expected", "evidence"):
                    if not isinstance(question.get(field), str) or not question.get(field):
                        errors.append(f"{where}: question {qid} missing '{field}'")
                if question.get("type") not in QUESTION_TYPES:
                    errors.append(f"{where}: question {qid} has invalid type")
                if question.get("difficulty") not in DIFFICULTIES:
                    errors.append(f"{where}: question {qid} has invalid difficulty")
                terms = question.get("must_contain")
                if not isinstance(terms, list) or not terms or not all(isinstance(t, str) for t in terms):
                    errors.append(f"{where}: question {qid} must_contain must be a non-empty string list")
        checklist_path = dataset_dir / "checklist.json"
        if checklist_path.is_file():
            try:
                checklist = load_json(checklist_path)
            except (OSError, ValueError) as exc:
                errors.append(f"{checklist_path}: {exc}")
            else:
                for field in ("required_sections", "required_terms"):
                    value = checklist.get(field)
                    if not isinstance(value, list) or not value or not all(
                        isinstance(item, str) and item for item in value
                    ):
                        errors.append(f"{checklist_path}: '{field}' must be a non-empty string list")
        trigger_path = dataset_dir / "trigger_prompts.jsonl"
        if trigger_path.is_file():
            try:
                triggers = load_jsonl(trigger_path)
            except ValueError as exc:
                errors.append(str(exc))
                triggers = []
            if len(triggers) < 8:
                warnings.append(f"{where}: only {len(triggers)} trigger prompts (>=8 recommended)")
            for item in triggers:
                if not isinstance(item.get("prompt"), str) or not item.get("prompt"):
                    errors.append(f"{trigger_path}: prompt missing")
                if not isinstance(item.get("should_trigger"), bool):
                    errors.append(f"{trigger_path}: should_trigger must be boolean")
    return errors, warnings


def skill_snapshot(root: Path) -> dict:
    parts: list[str] = []
    skill_md = root / "SKILL.md"
    frontmatter, body = vgs.parse_frontmatter(skill_md.read_text(encoding="utf-8"))
    parts.append(body)
    section_tokens: list[int] = []
    sections_dir = root / "sections"
    section_files = sorted(sections_dir.glob("*.md")) if sections_dir.is_dir() else []
    for path in section_files:
        text = path.read_text(encoding="utf-8")
        parts.append(text)
        section_tokens.append(estimate_tokens(text))
    for filename in SUPPORT_FILES:
        path = root / filename
        if path.is_file():
            parts.append(path.read_text(encoding="utf-8"))
    name = vgs.get_scalar(frontmatter, "name") if frontmatter else None
    description = vgs.get_scalar(frontmatter, "description") if frontmatter else None
    return {
        "text": "\n".join(parts),
        "name": name,
        "description": description or "",
        "section_tokens": section_tokens,
        "core_tokens": estimate_tokens(body),
    }


def artifact_coverage(questions: list[dict], skill_text: str) -> dict:
    norm_text, compact_text = _norm(skill_text), _compact(skill_text)
    per_question: dict[str, dict] = {}
    ratios: list[float] = []
    for question in questions:
        terms = question.get("must_contain", [])
        present = [term for term in terms if term_present(term, norm_text, compact_text)]
        ratio = len(present) / len(terms) if terms else 1.0
        ratios.append(ratio)
        per_question[question["id"]] = {
            "ratio": round(ratio, 3),
            "missing": [term for term in terms if term not in present],
        }
    return {
        "mean": round(sum(ratios) / len(ratios), 3) if ratios else 0.0,
        "questions": per_question,
        "below_target": [
            qid for qid, value in per_question.items() if value["ratio"] < ARTIFACT_TARGET
        ],
    }


def checklist_coverage(checklist: dict, skill_text: str) -> dict:
    norm_text, compact_text = _norm(skill_text), _compact(skill_text)
    terms = checklist.get("required_terms", [])
    present_terms = [term for term in terms if term_present(term, norm_text, compact_text)]
    sections = checklist.get("required_sections", [])
    present_sections = [section for section in sections if term_present(section, norm_text, compact_text)]
    return {
        "terms": {
            "matched": len(present_terms),
            "total": len(terms),
            "ratio": round(len(present_terms) / len(terms), 3) if terms else 1.0,
            "missing": [term for term in terms if term not in present_terms],
        },
        "sections": {
            "matched": len(present_sections),
            "total": len(sections),
            "ratio": round(len(present_sections) / len(sections), 3) if sections else 1.0,
            "missing": [section for section in sections if section not in present_sections],
        },
    }


def trigger_eval(name: str, description: str, prompts: list[dict], threshold: float) -> dict:
    catalog_tokens = content_tokens(f"{name} {description}")
    true_positive = false_positive = true_negative = false_negative = 0
    details = []
    for item in prompts:
        prompt_tokens = content_tokens(item["prompt"])
        overlap = len(prompt_tokens & catalog_tokens)
        score = overlap / len(prompt_tokens) if prompt_tokens else 0.0
        predicted = score >= threshold
        expected = item["should_trigger"]
        if predicted and expected:
            true_positive += 1
        elif predicted and not expected:
            false_positive += 1
        elif not predicted and expected:
            false_negative += 1
        else:
            true_negative += 1
        details.append(
            {
                "prompt": item["prompt"],
                "score": round(score, 3),
                "predicted": predicted,
                "expected": expected,
            }
        )
    total = len(prompts)
    precision = true_positive / (true_positive + false_positive) if true_positive + false_positive else 0.0
    recall = true_positive / (true_positive + false_negative) if true_positive + false_negative else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "threshold": threshold,
        "accuracy": round((true_positive + true_negative) / total, 3) if total else 0.0,
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "f1": round(f1, 3),
        "details": details,
    }


def static_eval(
    skill_dir: Path,
    evals_dir: Path,
    paper_id: str,
    metadata: dict | None,
    trigger_threshold: float,
) -> dict:
    paper, questions, checklist, trigger_prompts = load_paper(evals_dir, paper_id)
    errors, warnings, info = vgs.validate(skill_dir, metadata)
    snapshot = skill_snapshot(skill_dir)
    artifact = artifact_coverage(questions, snapshot["text"])
    checks = checklist_coverage(checklist, snapshot["text"])
    trigger = trigger_eval(
        snapshot["name"] or "", snapshot["description"], trigger_prompts, trigger_threshold
    )

    eval_warnings = list(warnings)
    coverage = info.get("section_coverage")
    if coverage and coverage["ratio"] < COVERAGE_TARGET:
        eval_warnings.append(
            f"section coverage {coverage['ratio']:.0%} < {COVERAGE_TARGET:.0%}"
        )
    if artifact["mean"] < ARTIFACT_TARGET:
        eval_warnings.append(f"artifact coverage {artifact['mean']:.0%} < {ARTIFACT_TARGET:.0%}")
    if checks["terms"]["ratio"] < TERM_TARGET:
        eval_warnings.append(f"required term coverage {checks['terms']['ratio']:.0%} < {TERM_TARGET:.0%}")
    if checks["sections"]["ratio"] < COVERAGE_TARGET:
        eval_warnings.append(f"required section coverage {checks['sections']['ratio']:.0%} < {COVERAGE_TARGET:.0%}")
    if trigger["f1"] < TRIGGER_F1_TARGET:
        eval_warnings.append(
            f"trigger proxy F1 {trigger['f1']:.2f} < {TRIGGER_F1_TARGET:.2f} (lexical proxy only)"
        )

    section_tokens = snapshot["section_tokens"] or [0]
    query_load = snapshot["core_tokens"] + int(statistics.median(section_tokens))
    status = "fail" if errors else ("warn" if eval_warnings else "pass")
    return {
        "paper": paper_id,
        "paper_title": paper["title"],
        "skill_dir": str(skill_dir),
        "status": status,
        "validators": {"errors": errors, "warnings": warnings, "info": info},
        "section_coverage": coverage,
        "artifact_coverage": artifact,
        "checklist_coverage": checks,
        "trigger_proxy": trigger,
        "tokens": {
            "core": snapshot["core_tokens"],
            "sections_total": sum(snapshot["section_tokens"]),
            "query_load_estimate": query_load,
        },
        "thresholds": {
            "section_coverage": COVERAGE_TARGET,
            "required_terms": TERM_TARGET,
            "artifact_coverage": ARTIFACT_TARGET,
            "trigger_f1": TRIGGER_F1_TARGET,
        },
        "warnings": eval_warnings,
    }


def print_report(report: dict) -> None:
    print(f"paper: {report['paper']} ({report['paper_title']})")
    print(f"skill: {report['skill_dir']}")
    validators = report["validators"]
    print(
        f"validators: {len(validators['errors'])} error(s), "
        f"{len(validators['warnings'])} warning(s)"
    )
    coverage = report.get("section_coverage")
    if coverage:
        print(
            f"section coverage: {coverage['matched']}/{coverage['total']} "
            f"({coverage['ratio']:.0%})"
        )
    artifact = report["artifact_coverage"]
    print(f"artifact coverage (golden questions): {artifact['mean']:.0%}")
    terms = report["checklist_coverage"]["terms"]
    print(f"required terms: {terms['matched']}/{terms['total']} ({terms['ratio']:.0%})")
    trigger = report["trigger_proxy"]
    print(
        f"trigger proxy: acc {trigger['accuracy']:.2f} | P {trigger['precision']:.2f} "
        f"| R {trigger['recall']:.2f} | F1 {trigger['f1']:.2f} (lexical, not host behavior)"
    )
    tokens = report["tokens"]
    print(
        f"tokens: core {tokens['core']} | sections {tokens['sections_total']} | "
        f"per-query load estimate {tokens['query_load_estimate']}"
    )
    for warning in report["warnings"]:
        print(f"  WARN  {warning}")
    for error in validators["errors"]:
        print(f"  ERROR {error}")
    print(f"status: {report['status']}")


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    parser = argparse.ArgumentParser(description="Static evaluation for generated paper skills.")
    parser.add_argument(
        "--validate-datasets",
        nargs="?",
        const=str(DEFAULT_EVALS_DIR),
        metavar="EVALS_DIR",
        help="Validate evals/ dataset schemas and exit",
    )
    parser.add_argument("--static", action="store_true", help="Run static evaluation")
    parser.add_argument("--skill-dir", help="Generated skill directory")
    parser.add_argument("--paper", default=DEFAULT_PAPER, help="Paper id from evals/papers.json")
    parser.add_argument("--metadata", help="metadata.json from paper-to-skill extraction")
    parser.add_argument("--evals-dir", default=str(DEFAULT_EVALS_DIR))
    parser.add_argument("--trigger-threshold", type=float, default=0.15)
    parser.add_argument("--json", action="store_true", help="Print report as JSON")
    parser.add_argument("--out", help="Write report JSON to this path")
    parser.add_argument("--strict", action="store_true", help="Exit non-zero unless status is pass")
    args = parser.parse_args()

    evals_dir = Path(args.evals_dir)
    if args.validate_datasets is not None:
        errors, warnings = validate_datasets(Path(args.validate_datasets))
        for warning in warnings:
            print(f"  WARN  {warning}")
        for error in errors:
            print(f"  ERROR {error}")
        print(f"{'FAIL' if errors else 'OK'}: eval datasets ({len(errors)} error(s), {len(warnings)} warning(s))")
        return 1 if errors else 0

    if not args.static:
        parser.error("choose --validate-datasets or --static")
    if not args.skill_dir:
        parser.error("--static requires --skill-dir")

    metadata = None
    if args.metadata:
        metadata = load_json(Path(args.metadata))
    report = static_eval(
        Path(args.skill_dir),
        evals_dir,
        args.paper,
        metadata,
        args.trigger_threshold,
    )
    if args.out:
        Path(args.out).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print_report(report)
    if args.strict and report["status"] != "pass":
        return 1
    return 1 if report["status"] == "fail" else 0


if __name__ == "__main__":
    sys.exit(main())
