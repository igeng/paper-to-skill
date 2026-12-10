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
import time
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
CONTEXT_LOAD_TARGET = 0.5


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
    paper_tokens = (metadata or {}).get("estimated_tokens")
    query_load_ratio = (
        round(query_load / paper_tokens, 3) if paper_tokens else None
    )
    if query_load_ratio is not None and query_load_ratio > CONTEXT_LOAD_TARGET:
        eval_warnings.append(
            f"per-query context load ratio {query_load_ratio:.2f} > "
            f"{CONTEXT_LOAD_TARGET:.2f}"
        )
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
            "paper_tokens": paper_tokens,
            "query_load_ratio": query_load_ratio,
        },
        "thresholds": {
            "section_coverage": COVERAGE_TARGET,
            "required_terms": TERM_TARGET,
            "artifact_coverage": ARTIFACT_TARGET,
            "trigger_f1": TRIGGER_F1_TARGET,
            "context_load": CONTEXT_LOAD_TARGET,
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
    if tokens.get("query_load_ratio") is not None:
        print(
            f"context load ratio: {tokens['query_load_ratio']:.2f} "
            f"(paper ~{tokens['paper_tokens']} tokens; target ≤{CONTEXT_LOAD_TARGET:.2f})"
        )
    for warning in report["warnings"]:
        print(f"  WARN  {warning}")
    for error in validators["errors"]:
        print(f"  ERROR {error}")
    print(f"status: {report['status']}")


# ── Runtime (L2) evaluation ─────────────────────────────────────────────────
DEFAULT_CONDITIONS = ("no_context", "full_text", "skill")
EXECUTOR_MAX_TOKENS = 4096
JUDGE_MAX_TOKENS = 2048
MAX_CONTEXT_CHARS = 100000
BASE_INSTRUCTIONS = (
    "You are answering a question about a research paper. Be precise; include "
    "exact numbers and formulas when relevant; if the provided material is "
    "insufficient, say so instead of guessing."
)


def load_api_config(path) -> dict:
    config = load_json(Path(path))
    for field in ("base_url", "api_key", "model"):
        value = config.get(field)
        if not isinstance(value, str) or not value or value.startswith("PUT-"):
            raise ValueError(f"api config '{field}' is missing or still a placeholder")
    judge_model = config.get("judge_model")
    config["judge"] = None
    if judge_model:
        config["judge"] = {
            "base_url": config.get("judge_base_url", config["base_url"]),
            "api_key": config.get("judge_api_key", config["api_key"]),
            "model": judge_model,
        }
    return config


def _post_chat(config: dict, messages: list[dict], max_tokens: int) -> dict:
    import requests

    base = str(config["base_url"]).rstrip("/")
    endpoints = [base + "/chat/completions"]
    if not base.endswith("/v1"):
        endpoints.append(base + "/v1/chat/completions")
    payload = {
        "model": config["model"],
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": 0,
    }
    headers = {
        "Authorization": f"Bearer {config['api_key']}",
        "Content-Type": "application/json",
    }
    last_error = None
    for endpoint in endpoints:
        for attempt in range(3):
            started = time.time()
            try:
                response = requests.post(endpoint, headers=headers, json=payload, timeout=180)
            except Exception as exc:  # noqa: BLE001 - retried below
                last_error = f"{type(exc).__name__}: {exc}"
                time.sleep(2**attempt)
                continue
            latency = round(time.time() - started, 3)
            if response.status_code == 404:
                last_error = f"HTTP 404 at {endpoint}"
                break
            if response.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                time.sleep(2**attempt)
                continue
            if response.status_code != 200:
                raise RuntimeError(
                    f"API error HTTP {response.status_code}: {response.text[:300]}"
                )
            data = response.json()
            choice = (data.get("choices") or [{}])[0]
            content = (choice.get("message") or {}).get("content") or ""
            return {
                "content": content.strip(),
                "usage": data.get("usage") or {},
                "latency": latency,
                "model": data.get("model", config["model"]),
            }
    raise RuntimeError(f"API call failed: {last_error}")


def load_full_text(metadata_path, explicit_path=None) -> str:
    if explicit_path:
        path = Path(explicit_path)
    else:
        metadata = load_json(Path(metadata_path))
        output_text = metadata.get("output_text")
        path = Path(output_text) if output_text else Path(metadata_path).parent / "full_text.txt"
    if not path.is_file():
        raise ValueError(f"full text not found: {path}")
    return path.read_text(encoding="utf-8")


def build_skill_context(skill_dir, evidence: str) -> str:
    """Simulate on-demand loading: SKILL.md body + the section file for the evidence id."""
    root = Path(skill_dir)
    frontmatter, body = vgs.parse_frontmatter((root / "SKILL.md").read_text(encoding="utf-8"))
    parts = [body.strip()]
    match = re.match(r"sec(\d+)", evidence or "")
    if match:
        prefix = f"{int(match.group(1)):02d}-"
        for path in sorted((root / "sections").glob("*.md")):
            if path.name.startswith(prefix):
                parts.append(path.read_text(encoding="utf-8").strip())
                break
    return "\n\n---\n\n".join(part for part in parts if part)


def build_condition_messages(
    condition: str, question: dict, full_text: str, skill_context: str
) -> list[dict]:
    question_text = question["question"]
    if condition == "no_context":
        system = BASE_INSTRUCTIONS + " Answer from your own knowledge only."
        user = f"Question: {question_text}\n\nAnswer concisely."
    elif condition == "full_text":
        system = BASE_INSTRUCTIONS + " Use only the paper text below."
        user = (
            f"Paper text:\n\n{full_text}\n\nQuestion: {question_text}\n\n"
            "Answer concisely with exact figures/formulas when relevant."
        )
    elif condition == "skill":
        system = BASE_INSTRUCTIONS + " Use only the paper skill below."
        user = (
            f"Paper skill:\n\n{skill_context}\n\nQuestion: {question_text}\n\n"
            "Answer concisely with exact figures/formulas when relevant."
        )
    else:
        raise ValueError(f"unknown condition: {condition}")
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


_NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)?")


def numeric_recall(expected: str, answer: str):
    """Fraction of numbers in the expected answer that also appear in the answer."""
    expected_numbers = {item.replace(",", "") for item in _NUMBER_RE.findall(expected)}
    if not expected_numbers:
        return None
    answer_numbers = answer.replace(",", "")
    hit = sum(1 for number in expected_numbers if number in answer_numbers)
    return round(hit / len(expected_numbers), 3)


def parse_judge_json(text: str):
    if not text:
        return None
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    correct = data.get("correct")
    if not isinstance(correct, bool):
        return None
    try:
        score = float(data.get("score", 1.0 if correct else 0.0))
    except (TypeError, ValueError):
        score = 1.0 if correct else 0.0
    return {
        "correct": correct,
        "score": round(score, 3),
        "reason": str(data.get("reason", ""))[:300],
    }


def judge_answer(judge_config: dict, question: dict, answer: str):
    messages = [
        {
            "role": "system",
            "content": (
                "You are a strict grader for research-paper question answering. "
                "Return JSON only."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Question: {question['question']}\n"
                f"Expected answer: {question['expected']}\n"
                f"Candidate answer: {answer}\n\n"
                "Is the candidate answer factually correct and complete enough? "
                "Minor wording differences are fine; missing required numbers or "
                "formulas is incorrect.\n"
                'Return JSON only: {"correct": true|false, "score": 0.0-1.0, '
                '"reason": "..."}'
            ),
        },
    ]
    response = _post_chat(judge_config, messages, JUDGE_MAX_TOKENS)
    parsed = parse_judge_json(response["content"])
    if parsed is None:
        # Reasoning models can spend the whole budget before emitting content.
        response = _post_chat(judge_config, messages, JUDGE_MAX_TOKENS * 2)
        parsed = parse_judge_json(response["content"])
    return parsed, response


def _condition_metrics(results: list[dict]) -> dict:
    metrics = {}
    for condition in DEFAULT_CONDITIONS:
        subset = [row for row in results if row["condition"] == condition]
        if not subset:
            continue
        graded = [row["correct"] for row in subset if row["correct"] is not None]
        numeric = [row["numeric_recall"] for row in subset if row["numeric_recall"] is not None]
        prompt_tokens = sum(row["usage"].get("prompt_tokens", 0) for row in subset)
        completion_tokens = sum(row["usage"].get("completion_tokens", 0) for row in subset)
        metrics[condition] = {
            "questions": len(subset),
            "accuracy": round(sum(1 for value in graded if value) / len(graded), 3)
            if graded
            else None,
            "graded": len(graded),
            "numeric_recall": round(statistics.mean(numeric), 3) if numeric else None,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
            "avg_prompt_tokens": round(prompt_tokens / len(subset), 1),
            "avg_latency_s": round(statistics.mean([row["latency_s"] for row in subset]), 2),
        }
    return metrics


def runtime_eval(
    skill_dir,
    evals_dir: Path,
    paper_id: str,
    metadata_path,
    api_config_path,
    conditions: list[str],
    limit: int | None,
    use_judge: bool,
    full_text_path=None,
    max_context_chars: int = MAX_CONTEXT_CHARS,
    judge_model_override: str | None = None,
) -> dict:
    config = load_api_config(api_config_path)
    if judge_model_override:
        judge_base = config.get("judge") or {
            "base_url": config["base_url"],
            "api_key": config["api_key"],
        }
        config["judge"] = {**judge_base, "model": judge_model_override}
    paper, questions, _, _ = load_paper(evals_dir, paper_id)
    if limit:
        questions = questions[:limit]
    full_text = ""
    if "full_text" in conditions:
        full_text = load_full_text(metadata_path, full_text_path)[:max_context_chars]

    skill_contexts: dict[str, str] = {}
    results: list[dict] = []
    judge_errors = 0
    for question in questions:
        evidence = question.get("evidence", "")
        if "skill" in conditions and evidence not in skill_contexts:
            skill_contexts[evidence] = build_skill_context(skill_dir, evidence)
        for condition in conditions:
            messages = build_condition_messages(
                condition,
                question,
                full_text,
                skill_contexts.get(evidence, ""),
            )
            response = _post_chat(config, messages, EXECUTOR_MAX_TOKENS)
            answer = response["content"]
            numeric = numeric_recall(question["expected"], answer)
            judge = None
            judge_error = None
            judge_usage = {}
            if use_judge and config.get("judge"):
                try:
                    judge, judge_response = judge_answer(config["judge"], question, answer)
                    judge_usage = judge_response.get("usage") or {}
                except Exception as exc:  # noqa: BLE001 - record and fall back
                    judge_error = f"{type(exc).__name__}: {exc}"
                    judge_errors += 1
            if judge is not None:
                correct = judge["correct"]
            elif numeric is not None:
                correct = numeric >= 0.8
            else:
                correct = None
            results.append(
                {
                    "question_id": question["id"],
                    "condition": condition,
                    "answer": answer,
                    "correct": correct,
                    "numeric_recall": numeric,
                    "judge": judge,
                    "judge_error": judge_error,
                    "judge_usage": judge_usage,
                    "usage": response["usage"],
                    "latency_s": response["latency"],
                }
            )
            print(
                f"[{condition:10}] {question['id']}: correct={correct} "
                f"numeric={numeric} tokens={response['usage'].get('total_tokens', '?')} "
                f"{response['latency']}s",
                file=sys.stderr,
            )

    metrics = _condition_metrics(results)
    deltas = {}
    if "skill" in metrics and "no_context" in metrics:
        deltas["skill_minus_no_context_accuracy"] = round(
            (metrics["skill"]["accuracy"] or 0) - (metrics["no_context"]["accuracy"] or 0), 3
        )
    if "skill" in metrics and "full_text" in metrics:
        deltas["skill_minus_full_text_accuracy"] = round(
            (metrics["skill"]["accuracy"] or 0) - (metrics["full_text"]["accuracy"] or 0), 3
        )
        if metrics["full_text"]["total_tokens"]:
            deltas["skill_vs_full_text_token_ratio"] = round(
                metrics["skill"]["total_tokens"] / metrics["full_text"]["total_tokens"], 3
            )
        if metrics["full_text"]["prompt_tokens"]:
            deltas["skill_vs_full_text_prompt_token_ratio"] = round(
                metrics["skill"]["prompt_tokens"] / metrics["full_text"]["prompt_tokens"], 3
            )
    return {
        "paper": paper_id,
        "paper_title": paper["title"],
        "skill_dir": str(skill_dir),
        "model": config["model"],
        "judge_model": (config.get("judge") or {}).get("model"),
        "conditions": conditions,
        "num_questions": len(questions),
        "metrics": metrics,
        "deltas": deltas,
        "judge_errors": judge_errors,
        "results": results,
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }


def print_runtime_report(report: dict) -> None:
    print(f"paper: {report['paper']} ({report['paper_title']})")
    print(f"skill: {report['skill_dir']}")
    print(
        f"model: {report['model']} | judge: {report['judge_model']} | "
        f"questions: {report['num_questions']}"
    )
    for condition, metrics in report["metrics"].items():
        print(
            f"{condition:11} accuracy={metrics['accuracy']} "
            f"numeric={metrics['numeric_recall']} "
            f"tokens={metrics['total_tokens']} "
            f"prompt={metrics.get('avg_prompt_tokens', '?')}/q "
            f"latency={metrics['avg_latency_s']}s"
        )
    if report["deltas"]:
        print("deltas:", json.dumps(report["deltas"], ensure_ascii=False))
    if report["judge_errors"]:
        print(f"judge errors: {report['judge_errors']}")


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    parser = argparse.ArgumentParser(
        description="Static and runtime evaluation for generated paper skills."
    )
    parser.add_argument(
        "--validate-datasets",
        nargs="?",
        const=str(DEFAULT_EVALS_DIR),
        metavar="EVALS_DIR",
        help="Validate evals/ dataset schemas and exit",
    )
    parser.add_argument("--static", action="store_true", help="Run static evaluation")
    parser.add_argument("--runtime", action="store_true", help="Run runtime (L2) evaluation")
    parser.add_argument("--api-config", help="JSON config for the OpenAI-compatible API")
    parser.add_argument("--skill-dir", help="Generated skill directory")
    parser.add_argument("--paper", default=DEFAULT_PAPER, help="Paper id from evals/papers.json")
    parser.add_argument("--metadata", help="metadata.json from paper-to-skill extraction")
    parser.add_argument("--full-text", help="Override full text path for runtime evaluation")
    parser.add_argument("--conditions", default=",".join(DEFAULT_CONDITIONS))
    parser.add_argument("--limit", type=int, help="Only evaluate the first N questions")
    parser.add_argument("--no-judge", action="store_true", help="Disable the LLM judge")
    parser.add_argument("--judge-model", help="Override the judge model id")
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
        print(
            f"{'FAIL' if errors else 'OK'}: eval datasets "
            f"({len(errors)} error(s), {len(warnings)} warning(s))"
        )
        return 1 if errors else 0

    if args.runtime:
        if not args.skill_dir or not args.api_config:
            parser.error("--runtime requires --skill-dir and --api-config")
        if not args.metadata and not args.full_text:
            parser.error("--runtime requires --metadata (or --full-text)")
        conditions = [item.strip() for item in args.conditions.split(",") if item.strip()]
        invalid = sorted(set(conditions) - set(DEFAULT_CONDITIONS))
        if invalid:
            parser.error(f"unknown condition(s): {', '.join(invalid)}")
        report = runtime_eval(
            Path(args.skill_dir),
            evals_dir,
            args.paper,
            Path(args.metadata) if args.metadata else None,
            args.api_config,
            conditions,
            args.limit,
            not args.no_judge,
            full_text_path=args.full_text,
            judge_model_override=args.judge_model,
        )
        if args.out:
            Path(args.out).write_text(
                json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
            )
        if args.json:
            print(json.dumps(report, indent=2, ensure_ascii=False))
        else:
            print_runtime_report(report)
        return 0

    if not args.static:
        parser.error("choose --validate-datasets, --static, or --runtime")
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
