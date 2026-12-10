# Golden-question review (2026-12-10)

Scope: all **100 golden questions** (5 papers × 20). Each question was checked
against the source paper and the generated skill for clarity, factual consistency
of `expected`, salience of `must_contain`, and `evidence` mapping.

Method: five independent reviewer agents (one per paper) read the full text, the
skill artifact, and the dataset; findings were cross-checked against an earlier
10-answer spot-check. This is an AI-assisted review, not a human panel; a human
review pass is still recommended before treating the datasets as final.

Verdicts: **85 pass / 15 issues** (2 medium, 13 low). A pass means no issue was
found in any of the four dimensions above.

| Paper | Passed | Issues | Notes |
|---|---:|---:|---|
| Attention | 17/20 | 3 low | q03 fixed; q14, q15 documented |
| TinyLlama | 19/20 | 1 low | q13/q19 protocol overlap |
| LoRA | 19/20 | 1 low | q17 numeric range |
| The New Calculator? | 17/20 | 1 medium, 2 low | q16 count, q15/q20 wording |
| 人体姿态估计（中文） | 13/20 | 1 medium, 6 low | mostly paper inconsistencies/caveats |

## Issues

| ID | Severity | Category | Issue | Status |
|---|---|---|---|---|
| attention q03 | low | must_contain | bare `"8"` matched incidental numbers | **fixed** to `"h = 8"` |
| attention q14 | low | expected | paper prints big EN-FR BLEU 41.8 (Table 2/abstract) and 41.0 (prose); expected mixes them | open; already caveated, add explicit accept-either rule |
| attention q15 | low | question | asks "inference settings" but expected covers WMT only, not parsing | open; scope the question to WMT |
| tinyllama q13 | low | duplicate | q13's evaluation-suite subsection overlaps q19 | open; refocus q13 on baselines |
| lora q17 | low | expected | all-four WikiSQL min is 73.7 (not 73.9); GPT-2 E2E addendum not supported by `sec07` | open; state values explicitly / split question |
| new-calculator q16 | **medium** | expected | says 11/26 students and 5/11 educators saw GenAI as complementary; source has 12/26 complemented by teaching, 11/26 integration, and 5/11 educators complementary | open; fix expected + SKILL.md |
| new-calculator q15 | low | expected | educators' 5/11 is anticipation of students approaching ChatGPT, not relationship worry | open; align expected/skill |
| new-calculator q20 | low | expected | conclusion does not restate the three contributions | open; remove claim + sec07 line |
| chinese q20 | **medium** | expected | claims Table 6 input is 256×192; Table 6 does not state input size and its TokenPose row conflicts with Table 3 | open; add provenance caveat |
| chinese q01/q04 | low | expected | includes skill interpretation ("global attention dilutes", "CAPose extension") as paper claims | open; mark as interpretation |
| chinese q08/q10/q11 | low | expected | silently uses corrected formulas / assumes swapped Table 2 labels | open; add paper-inconsistency notes |
| chinese q17 | low | expected | MPII 26.4M vs COCO 26.8M discrepancy not flagged | open; note table numbers |

## Paper inconsistencies (not dataset errors)

Several Chinese-paper issues are inconsistencies in the paper itself, not dataset
mistakes: eqs. 5/10/12 typos, Table 2 "scaling/block size" labels apparently
swapped, Table 3 vs Table 6 TokenPose-L/D24 params/GFLOPs, and 26.4M/26.8M MMSF
params between tables. The skill already flags these; expected answers should
carry the same caveat.

## Actions

- Fixed: Attention q03 `must_contain` (static-only; runtime prompts unchanged).
- Pending fixes for the 2 medium issues and the 12 low ones; apply them together
  with a re-run of the affected papers so the baseline table stays consistent.
- Do not change baselines silently: after edits, rerun the affected paper's
  5 runs and update `evals/README.md`.
