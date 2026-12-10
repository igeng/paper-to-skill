# Golden-question review (2026-12-10)

Scope: all **100 golden questions** (5 papers × 20). Each question was checked
against the source paper and the generated skill for clarity, factual consistency
of `expected`, salience of `must_contain`, and `evidence` mapping.

Method: five independent reviewer agents (one per paper) read the full text, the
skill artifact, and the dataset; findings were cross-checked against an earlier
10-answer spot-check. This is an AI-assisted review, not a human panel; a human
review pass is still recommended before treating the datasets as final.

At review time: **85 pass / 15 issues** (2 medium, 13 low). After the review,
11 issues were fixed and the affected qualitative/Chinese papers were rerun
(5 runs each); **4 low-severity issues remain open**.

| Paper | Passed at review | Fixed after review | Open |
|---|---:|---:|---:|
| Attention | 17/20 | 1 (q03 must_contain) | 2 low |
| TinyLlama | 19/20 | 0 | 1 low |
| LoRA | 19/20 | 0 | 1 low |
| The New Calculator? | 17/20 | 3 (q15, q16, q20) | 0 |
| 人体姿态估计（中文） | 13/20 | 7 (q01/q04/q08/q10/q11/q17/q20) | 0 |

## Issues

| ID | Severity | Category | Issue | Status |
|---|---|---|---|---|
| attention q03 | low | must_contain | bare `"8"` matched incidental numbers | **fixed** to `"h = 8"` |
| attention q14 | low | expected | paper prints big EN-FR BLEU 41.8 (Table 2/abstract) and 41.0 (prose); expected mixes them | open; already caveated, add explicit accept-either rule |
| attention q15 | low | question | asks "inference settings" but expected covers WMT only, not parsing | open; scope the question to WMT |
| tinyllama q13 | low | duplicate | q13's evaluation-suite subsection overlaps q19 | open; refocus q13 on baselines |
| lora q17 | low | expected | all-four WikiSQL min is 73.7 (not 73.9); GPT-2 E2E addendum not supported by `sec07` | open; state values explicitly / split question |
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

- Fixed and rerun: Attention q03 `must_contain`; all New Calculator? issues
  (q15, q16, q20) and matching SKILL.md/sections; Chinese q01, q04, q08, q10,
  q11, q17, q20 expected-answer caveats. The qualitative and Chinese papers were
  rerun 5 times after these edits; their updated baselines are in
  `evals/README.md`.
- Still open (4 low): Attention q14 (BLEU inconsistency wording — already
  caveated), Attention q15 (WMT vs parsing inference scope), TinyLlama q13/q19
  protocol overlap, LoRA q17 (Table 6 range + out-of-scope GPT-2 addendum).
- A true human review pass is still recommended; this report is AI-assisted.
