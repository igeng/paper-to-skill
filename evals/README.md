# Evaluation datasets and standards

This directory holds the **offline evaluation layer** for paper-to-skill. It
answers a narrower question than "does the project look healthy":

> Given one paper and one generated skill, is the skill **structurally valid**,
> **faithful enough**, and **useful for answering real questions** about the
> paper?

The current implementation is intentionally small and deterministic; runtime
effectiveness evaluation (L2) uses the same datasets but requires an agent +
model and is not part of CI yet.

## Layers

| Layer | What it checks | Where it runs | Status |
|---|---|---|---|
| **L0 artifact** | Frontmatter, required files, headings, links, token budgets | CI + local | ✅ `tools/validate_generated_skill.py` |
| **L1 content** | Section coverage, gold-question mention coverage, checklist terms, token load, trigger proxy | CI + local | ✅ `tools/eval_skill.py --static` |
| **L2 effectiveness** | Paired answering: no context vs full paper vs skill; accuracy, attribution, tokens, latency | Manual / nightly (needs API) | ✅ `tools/eval_skill.py --runtime` |
| **L3 runtime telemetry** | Load success, post-load tool errors, corrections, ignored loads | Optional DSH plugin | ⏳ optional |

## Layout

```
evals/
├── papers.json                          # paper registry
└── <paper-id>/
    ├── questions.jsonl                  # gold questions (runtime + artifact coverage)
    ├── checklist.json                   # required sections / terms (L1)
    └── trigger_prompts.jsonl            # should-trigger / should-not-trigger prompts
```

### `papers.json`

```json
{"papers": [{"id": "attention-is-all-you-need", "title": "...",
             "skill_name": "vaswani-attention", "dataset_dir": "attention-is-all-you-need"}]}
```

### `questions.jsonl`

One JSON object per line:

```json
{"id":"q01","question":"...","expected":"...",
 "must_contain":["softmax","√d_k"],"evidence":"sec03",
 "type":"formula","difficulty":"core"}
```

- `type`: `numeric | formula | method | concept`
- `difficulty`: `core | extended`
- `must_contain`: terms the generated skill should mention (static coverage proxy);
  runtime grading uses `expected` + `evidence`.

### `checklist.json`

`required_sections` (main paper headings) and `required_terms` (concepts that must
appear somewhere in the generated skill).

### `trigger_prompts.jsonl`

```json
{"prompt":"...","should_trigger":true}
```

Used by a **lexical proxy** in `eval_skill.py`; it is not a substitute for
host-level trigger evaluation (see limitations).

## Commands

```bash
# Validate dataset schemas (CI)
python tools/eval_skill.py --validate-datasets evals

# Static evaluation of a generated skill
python tools/eval_skill.py --static --paper attention-is-all-you-need \
  --skill-dir /path/to/skill \
  --metadata /path/to/paper_skill_work/metadata.json

# Machine-readable report
python tools/eval_skill.py --static ... --json --out eval-report.json

# Structural check only (with section coverage when metadata is supplied)
python tools/validate_generated_skill.py /path/to/skill --metadata metadata.json

# L2 runtime: paired evaluation (needs an OpenAI-compatible API config)
python tools/eval_skill.py --runtime --paper attention-is-all-you-need \
  --skill-dir /path/to/skill --metadata /path/to/paper_skill_work/metadata.json \
  --api-config /path/to/eval-api.json --out eval-runtime-report.json
```

### API config (for `--runtime`)

The runtime layer needs one OpenAI-compatible chat endpoint (no key is stored in
this repository):

```json
{
  "base_url": "https://api.deepseek.com",
  "api_key": "sk-...",
  "model": "deepseek-flash",
  "judge_model": "deepseek-flash"
}
```

`judge_model` is optional; without it only deterministic numeric grading is used.
The runtime command runs each golden question in three conditions
(`no_context`, `full_text`, `skill`), asks the judge to grade concept/formula
answers, and reports accuracy, numeric recall, tokens, latency, and paired deltas.

## Thresholds (initial, deliberately conservative)

| Check | Target |
|---|---|
| Validator errors | 0 |
| Section coverage (vs `metadata.section_headings`) | ≥ 90% |
| Required sections in checklist | ≥ 90% |
| Required terms in checklist | ≥ 90% |
| Gold-question `must_contain` mention coverage | ≥ 80% |
| Trigger proxy F1 (lexical, proxy only) | ≥ 0.80 |
| Token budgets | as in `tools/validate_generated_skill.py` |

`--strict` makes the command exit non-zero unless all static checks pass. CI runs
dataset validation; the per-skill static evaluation runs on demand (generated
skills are not committed to this repository).

## L2 runtime protocol (implemented)

For each paper and each condition (`no_context`, `full_text`, `skill`):

1. Ask every gold question in a fresh request with the same model.
2. Grade numeric/formula answers with exact/pattern matching and concept answers
   with a rubric + judge model (fallback to numeric recall if the judge fails).
3. Record `accuracy`, `numeric_recall`, `tokens`, `duration_ms`.
4. Report **paired deltas** (`skill - no_context`, `skill - full_text`) and the
   token ratio; never report only the skill condition.
5. Target: skill accuracy ≥ no-context + 15pp and ≥ 90% of full-text accuracy at
   ≤ 50% of full-text tokens.

The `skill` condition loads only the on-demand view of the artifact: the
`SKILL.md` body plus the section file named by each question's `evidence` field
(e.g. `sec03` → `sections/03-*.md`). The `full_text` condition uses the extracted
`full_text.txt` from `metadata.output_text`.

## Baseline results (2026-12-09)

Three papers, 20 golden questions each, one run per paper, `deepseek-flash` as
both executor and judge. Skill artifacts are generated outside this repository
and are not committed.

| Paper | no-context acc | full-text acc | skill acc | skill − no-context | skill − full-text | skill/full-text tokens |
|---|---:|---:|---:|---:|---:|---:|
| Attention Is All You Need | 0.70 | 0.90 | **1.00** | **+30pp** | +10pp | 0.589 |
| TinyLlama | 0.15 | 0.90 | **1.00** | **+85pp** | +10pp | 0.664 |
| LoRA | 0.25 | 0.85 | **0.947** | **+69.7pp** | +9.7pp | 0.272 |

Static checks before the runtime runs: all three skills had 0 validator errors,
100% section coverage, 100% golden-question mention coverage, 100% required-term
coverage, and trigger-proxy F1 of 0.88 (Attention, after trimming its 03 section),
0.80 (TinyLlama), and 1.00 (LoRA).

Observations:

- The skill wins on all three papers; the less-memorized papers show the largest
  no-context → skill gains (TinyLlama +85pp, LoRA +70pp), confirming the Attention
  ceiling effect.
- Skill accuracy is consistently ~10pp above the full-text condition in this single
  run. Treat this as a hypothesis (structured/compact context may help), not a
  settled result: one run, same-model judge, no confidence intervals.
- Token ratio depends on paper length: 0.27 for the 26-page LoRA paper, but
  0.59–0.66 for the shorter papers, where `SKILL.md` + one section is a larger
  fraction of the raw text. The ≤0.50 target is met for long papers and missed for
  short ones; trim oversized sections or adjust the target/loading policy.
- Caveats unchanged: single run, same-model judge, lexical trigger proxy only, no
  human review. Add multiple runs and an independent judge before treating these
  as stable benchmarks.

## Limitations / honesty notes

- `must_contain` coverage checks that the skill **mentions** the expected terms;
  it does not prove the answer is correct. Correctness is L2.
- Token counts are `words / 0.75` estimates, not a tokenizer count.
- The trigger check is lexical and only a regression proxy; real triggering is
  decided by the host agent (DSH, Claude Code, ...).
- One paper is not a benchmark; add at least 3 papers across types/languages
  before drawing broad conclusions.

## Related approaches

- [Agent Skills: Evaluating skills](https://agentskills.io/skill-creation/evaluating-skills) —
  eval cases, with/without baselines, assertions, pass rates, human review.
- [SkillsBench](https://arxiv.org/abs/2602.12670) — paired no-Skill vs Skill
  evaluation with deterministic verifiers; compact skills outperform exhaustive ones.
- [dsh-skill-eval](https://github.com/carlslin/dsh-skill-eval) — DSH runtime
  scoring (static/reliability/effectiveness/efficiency) with confidence intervals.
- [OpenSkillEval](https://aclanthology.org/2026.findings-emnlp.1554/) — dynamic
  task generation; skill availability does not guarantee effective use.
