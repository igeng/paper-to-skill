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

The runtime layer needs one OpenAI-compatible chat endpoint. **Never commit a real
key**: pass the config path from outside the repository (the repo's `.gitignore`
blocks `eval-api*.json`, `.env`, and eval report files).

```json
{
  "base_url": "https://api.deepseek.com",
  "api_key": "<YOUR_API_KEY>",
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

## Baseline results (2026-12-10, 5 runs per paper)

Five papers (four English + one Chinese), 20 golden questions each, **5 independent
runs per paper**, `deepseek-flash` as both executor and judge. Skill artifacts are
generated outside this repository and are not committed. Values are mean [95% CI]
(t=2.776, n=5); accuracy CIs are capped at 1.0 for display.

| Paper | no-context | full-text | skill | skill − no-context | skill − full-text | skill/full-text tokens |
|---|---:|---:|---:|---:|---:|---:|
| Attention | 0.65 [0.58, 0.72] | 0.96 [0.91, 1.00] | **1.00 [1.00, 1.00]** | **+35pp [28, 42]** | +4pp [−1, 9] | 0.59 |
| TinyLlama | 0.22 [0.16, 0.28] | 0.88 [0.85, 0.91] | **0.98 [0.92, 1.00]** | **+76pp [67, 85]** | **+10pp [6, 14]** | 0.66 |
| LoRA | 0.18 [0.09, 0.28] | 0.88 [0.82, 0.93] | **0.91 [0.85, 0.96]** | **+73pp [62, 83]** | +3pp [−7, 13] | 0.27 |
| The New Calculator? (qualitative) | 0.00 [0.00, 0.00] | 0.68 [0.57, 0.79] | **0.85 [0.81, 0.89]** | **+85pp [81, 89]** | **+17pp [6, 28]** | 0.29 |
| 人体姿态估计（中文） | 0.00 [0.00, 0.00] | 0.63 [0.57, 0.69] | **0.90 [0.86, 0.94]** | **+90pp [86, 94]** | **+27pp [20, 34]** | 0.26 |

Static checks: four English skills had 0 validator errors, 100% section coverage,
100% golden-question mention coverage, 100% required-term coverage, trigger-proxy
F1 of 0.88 (Attention, after trimming its 03 section), 0.80 (TinyLlama), 1.00
(LoRA), 0.82 (The New Calculator?). The Chinese skill had 0 validator errors, 100%
golden-question mention coverage, required-term coverage 11/12 (92%), trigger-proxy
F1 1.00; section coverage was not computed because the converter's layout extraction
detected 0 headings on this two-column Chinese PDF (see limitations).

**Independent judge check** (run 1 only, `deepseek-v4-pro` instead of flash, three
technical English papers):

| Paper | skill − no-context | skill − full-text |
|---|---:|---:|
| Attention | +31.6pp | +5.0pp |
| TinyLlama | +75.0pp | +5.0pp |
| LoRA | +63.1pp | +15.8pp |

The independent judge reproduces the direction and rough magnitude of the flash
judge, so the main conclusions are not an artifact of same-model grading.

Observations:

- **Skill beats no-context on every paper, with CIs excluding 0.** Gains are
  largest on less-memorized papers and the Chinese paper (+85 to +90pp, where
  no-context is near zero).
- **Skill vs full-text is mixed but never worse**: significant gains on TinyLlama
  (+10pp), The New Calculator? (+17pp), and the Chinese paper (+27pp); not
  significant on Attention (+4pp) and LoRA (+3pp). The conservative claim is
  “**no worse than full text, much cheaper**”, with extra benefit on long,
  text-heavy, or non-English papers.
- **The Chinese paper is the strongest cross-language case**: full text (12 pages)
  reaches 63%, while the on-demand skill reaches 90% at 26% of the tokens.
- **CJK extraction/tokenization (fixed during this round)**: the converter now
  (a) selects `pdftotext -raw` reading order when significant CJK content is
  detected (layout mode interleaves CJK columns), (b) normalizes spaced CJK
  headings such as `0  引   言` and detects `结语`/`实验`, and (c) writes
  `metadata.json` as UTF-8. `estimate_tokens` now counts CJK characters (~1
  token/char) instead of whitespace words, which previously under-counted Chinese
  skills by ~4×. The baseline runs above already used reading-order text for the
  Chinese paper; a regression extraction now reports sections 0–4 (plus a few
  prose keyword false positives in the section list).
- **Token ratio depends on paper length/type**: 0.26–0.29 for the long papers and
  the Chinese paper, but 0.59–0.66 for the shorter English technical papers. The
  ≤0.50 target is met for long/CJK papers only; either trim oversized sections
  further or redefine the efficiency target as per-query context load.
- **Judge reliability**: reasoning-model judges sometimes consumed the output
  budget before emitting JSON, causing fallback to numeric grading. The tool now
  uses a 2,048-token budget with a 4,096-token retry.
- Remaining caveats: 5 runs/paper, five papers, no human review, lexical trigger
  proxy only, Chinese coverage limited to one paper.

## Limitations / honesty notes

- `must_contain` coverage checks that the skill **mentions** the expected terms;
  it does not prove the answer is correct. Correctness is L2.
- Token counts are `words / 0.75` estimates, not a tokenizer count.
- The trigger check is lexical and only a regression proxy; real triggering is
  decided by the host agent (DSH, Claude Code, ...).
- Three technical papers are not a benchmark: add other domains/languages, 5+ runs,
  and human review before treating these numbers as generalizable.

## Related approaches

- [Agent Skills: Evaluating skills](https://agentskills.io/skill-creation/evaluating-skills) —
  eval cases, with/without baselines, assertions, pass rates, human review.
- [SkillsBench](https://arxiv.org/abs/2602.12670) — paired no-Skill vs Skill
  evaluation with deterministic verifiers; compact skills outperform exhaustive ones.
- [dsh-skill-eval](https://github.com/carlslin/dsh-skill-eval) — DSH runtime
  scoring (static/reliability/effectiveness/efficiency) with confidence intervals.
- [OpenSkillEval](https://aclanthology.org/2026.findings-emnlp.1554/) — dynamic
  task generation; skill availability does not guarantee effective use.
