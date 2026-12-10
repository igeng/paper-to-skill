# Golden-question review (2026-12-10)

Scope: all **100 golden questions** (5 papers × 20). Each question was checked
against the source paper and the generated skill for clarity, factual consistency
of `expected`, salience of `must_contain`, and `evidence` mapping.

Method: five independent reviewer agents (one per paper) read the full text, the
skill artifact, and the dataset; findings were cross-checked against an earlier
10-answer spot-check. This is an AI-assisted review, not a human panel; a human
review pass is still recommended before treating the datasets as final.

At review time: **85 pass / 15 issues** (2 medium, 13 low). All 15 issues have
since been fixed and the affected Attention/TinyLlama/LoRA/qualitative/Chinese
papers were rerun (5 runs each); **open issues: 0**. A second independent
re-review has not been performed.

| Paper | Passed at review | Fixed after review | Open |
|---|---:|---:|---:|
| Attention | 17/20 | 3 (q03, q14, q15) | 0 |
| TinyLlama | 19/20 | 1 (q13) | 0 |
| LoRA | 19/20 | 1 (q17) | 0 |
| The New Calculator? | 17/20 | 3 (q15, q16, q20) | 0 |
| 人体姿态估计（中文） | 13/20 | 7 (q01/q04/q08/q10/q11/q17/q20) | 0 |

## Issues

| ID | Severity | Category | Issue | Status |
|---|---|---|---|---|
| attention q03 | low | must_contain | bare `"8"` matched incidental numbers | **fixed** to `"h = 8"` |
| attention q14 | low | expected | paper prints big EN-FR BLEU 41.8 (Table 2/abstract) and 41.0 (prose); expected mixed them | **fixed**; accepts either value, notes inconsistency |
| attention q15 | low | question | asked "inference settings" but expected covered WMT only, not parsing | **fixed**; question scoped to WMT translation |
| tinyllama q13 | low | duplicate | q13's evaluation-suite subsection overlapped q19 | **fixed**; q13 refocused on baseline models |
| lora q17 | low | expected | all-four WikiSQL min is 73.7 (not 73.9); GPT-2 E2E addendum not supported by `sec07` | **fixed**; explicit values, GPT-2 addendum removed |
| new-calculator q16 | **medium** | expected | said 11/26 students and 5/11 educators saw GenAI as complementary; source has 12/26 complemented by teaching, 11/26 integration, 5/11 educators | **fixed**; expected + SKILL.md + sections aligned; 5 runs rerun |
| new-calculator q15 | low | expected | educators' 5/11 is anticipation of students approaching ChatGPT, not relationship worry | **fixed**; expected + SKILL.md aligned |
| new-calculator q20 | low | expected | conclusion does not restate the three contributions | **fixed**; expected + sec07 aligned |
| chinese q20 | **medium** | expected | claimed Table 6 input is 256×192; Table 6 does not state input size and its TokenPose row conflicts with Table 3 | **fixed**; provenance caveat added; 5 runs rerun |
| chinese q01/q04 | low | expected | included skill interpretation ("global attention dilutes", "CAPose extension") as paper claims | **fixed**; marked as interpretation |
| chinese q08/q10/q11 | low | expected | silently used corrected formulas / assumed swapped Table 2 labels | **fixed**; paper-inconsistency notes added |
| chinese q17 | low | expected | MPII 26.4M vs COCO 26.8M discrepancy not flagged | **fixed**; table provenance added |

## Paper inconsistencies (not dataset errors)

Several Chinese-paper issues are inconsistencies in the paper itself, not dataset
mistakes: eqs. 5/10/12 typos, Table 2 "scaling/block size" labels apparently
swapped, Table 3 vs Table 6 TokenPose-L/D24 params/GFLOPs, and 26.4M/26.8M MMSF
params between tables. The skill already flags these; expected answers now carry
the same caveat.

## Actions

- Fixed and rerun: all 15 issues. Attention q03/q14/q15, TinyLlama q13, LoRA
  q17, all New Calculator? issues (q15, q16, q20) and matching skill sections,
  and the Chinese q01/q04/q08/q10/q11/q17/q20 expected-answer caveats. The
  affected papers were rerun 5 times; updated baselines are in `evals/README.md`.
- Open issues: 0. A second independent review pass and a true human review are
  still recommended; this report is AI-assisted.
