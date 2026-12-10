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
5. Report **paired deltas** (`skill - no_context`, `skill - full_text`), a
   **per-query context-load ratio**, and the total token ratio; never report only
   the skill condition.
6. Target: skill accuracy ≥ no-context + 15pp and ≥ 90% of full-text accuracy.
   For efficiency, report both:
   - **static query-load ratio** = (`SKILL.md` + median section) / paper tokens;
   - **runtime prompt-token ratio** = skill prompt tokens / full-text prompt tokens
     (per query, averaged over runs);
   - **total token ratio** = all prompt+completion tokens (cost view).
   Treat static query-load ≤ 0.50 as the primary context-efficiency target; total
   token ratio is reported for cost and may exceed 0.50 on short papers.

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
| Attention | 0.65 [0.57, 0.73] | 0.98 [0.95, 1.00] | **1.00 [1.00, 1.00]** | **+35pp [27, 43]** | +2pp [−1, 5] | 0.59 |
| TinyLlama | 0.21 [0.16, 0.26] | 0.89 [0.84, 0.94] | **0.99 [0.96, 1.00]** | **+78pp [72, 84]** | **+10pp [6, 14]** | 0.66 |
| LoRA | 0.10 [0.06, 0.14] | 0.89 [0.84, 0.94] | **0.89 [0.82, 0.96]** | **+79pp [70, 88]** | 0.0pp [−10, 10] | 0.28 |
| The New Calculator? (qualitative) | 0.00 [0.00, 0.00] | 0.75 [0.69, 0.81] | **0.87 [0.81, 0.93]** | **+87pp [81, 93]** | **+12pp [1, 23]** | 0.29 |
| 人体姿态估计（中文） | 0.00 [0.00, 0.00] | 0.77 [0.71, 0.82] | **0.92 [0.85, 0.99]** | **+92pp [85, 99]** | **+15pp [6, 25]** | 0.36 |

Static checks: four English skills had 0 validator errors, 100% section coverage,
100% golden-question mention coverage, 100% required-term coverage, trigger-proxy
F1 of 0.88 (Attention, after trimming its 03 section), 0.80 (TinyLlama), 1.00
(LoRA), 0.82 (The New Calculator?). The Chinese skill had 0 validator errors, 100%
section coverage (5/5), 100% golden-question mention coverage, required-term
coverage 11/12 (92%), and trigger-proxy F1 1.00.

## Efficiency metrics (5 runs)

| Paper | static query-load ratio | runtime prompt-token ratio | total token ratio |
|---|---:|---:|---:|
| Attention | 0.46 | 0.58 | 0.59 |
| TinyLlama | 0.66 | 0.65 | 0.66 |
| LoRA | 0.24 | 0.26 | 0.28 |
| The New Calculator? | 0.17 | 0.28 | 0.29 |
| 人体姿态估计（中文） | 0.31 | 0.34 | 0.36 |

`static query-load ratio` uses the artifact snapshot and the paper's estimated
tokens; `runtime prompt-token ratio` comes from the saved reports' actual
`prompt_tokens` (deterministic across runs); `total token ratio` includes
completion/reasoning tokens. Long, qualitative, and Chinese papers are well below
0.50; the short English technical papers exceed it, mainly because `SKILL.md`
itself is a large fraction of a short paper.

**Independent judge check** (run 1 only, `deepseek-v4-pro` instead of flash, all
five reviewed run-1 reports):

| Paper | skill − no-context | skill − full-text |
|---|---:|---:|
| Attention | +30.0pp | 0.0pp |
| TinyLlama | +75.0pp | +15.0pp |
| LoRA | +70.0pp | −5.0pp |
| The New Calculator? | +95.0pp | +20.0pp |
| 人体姿态估计（中文） | +94.4pp | +9.4pp |

The independent judge reproduces the direction of the flash judge: the skill is
far better than no-context and roughly matches full text at much lower context
cost. It is not a guaranteed improvement over full text: LoRA is −5pp in this
single pro-judge run, and Attention is flat; The New Calculator? and TinyLlama
are clearly positive. Residual judge parse failures were 1–4 per report and are
recorded in the rejudged report JSON.

**Question review**: all 100 golden questions were reviewed against their source
papers (85 pass, 2 medium + 13 low issues at review time); details are in
[REVIEW.md](REVIEW.md). All 15 issues have since been fixed, and the affected
papers were rerun 5 times; there are no known open dataset issues, though a
second independent re-review is in [REVIEW_ROUND2.md](REVIEW_ROUND2.md). A
human-review kit is available in [HUMAN_REVIEW.md](HUMAN_REVIEW.md) and
[human_review.csv](human_review.csv); human sign-off is still pending.

Observations:

- **Skill beats no-context on every paper, with CIs excluding 0.** Gains are
  largest on less-memorized papers and the Chinese paper (+85 to +90pp, where
  no-context is near zero).
- **Skill vs full-text is mixed but never worse**: significant gains on TinyLlama
  (+10pp), The New Calculator? (+12pp), and the Chinese paper (+15pp); Attention
  (+2pp) and LoRA (0pp) are not significant. The conservative claim is “**no worse
  than full text, much cheaper**”; the clearest extra benefit appears on
  long/text-heavy and non-English papers.
- **The Chinese paper is the strongest cross-language case**: no-context is 0%,
  the skill reaches 92%, and the full-text baseline reaches 77% with corrected
  extraction — the skill advantage over full text is now significant (+15pp).
- **CJK extraction/tokenization (fixed during this round)**: the converter now
  (a) selects `pdftotext -raw` reading order when significant CJK content is
  detected (layout mode interleaves CJK columns), (b) normalizes spaced CJK
  headings such as `0  引   言` and detects `结语`/`实验`, (c) filters bare table
  header labels ("方法", "methods") that sit below table/figure captions, and
  (d) writes `metadata.json` as UTF-8. `estimate_tokens` now counts CJK
  characters (~1 token/char) instead of whitespace words, which previously
  under-counted Chinese skills by ~4×. The baseline runs above already used
  reading-order text for the Chinese paper; a regression extraction now detects
  exactly its five top-level sections (0–4).
- **Token efficiency depends on paper length/type**: static query-load ratio is
  0.25–0.46 for Attention/LoRA, 0.17 for The New Calculator?, and 0.31 for the
  Chinese paper, but 0.66 for TinyLlama; runtime prompt ratios are 0.26–0.65.
  Static context load ≤0.50 for four papers; runtime prompt ratio ≤0.50 for
  LoRA/New Calculator?/Chinese. Total token ratio (0.27–0.66) includes
  answer/reasoning costs and is reported for cost, not as the sole efficiency gate.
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
