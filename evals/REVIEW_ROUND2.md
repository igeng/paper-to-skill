# Second independent review (2026-12-10)

Scope: all 100 golden questions after the round-1 fixes. Five independent
reviewer agents re-read each paper, the current dataset, and the generated skill,
with explicit verification of every previously fixed question and a scan for
regressions.

Result: **95/100 dataset questions pass**; 5 new issues found (1 medium, 4 low),
all in skill/evidence consistency rather than factual answer errors. All 5 were
fixed; the affected papers' 5-run baselines were rerun. One extra skill-only
factual error (not used by any golden question) was also fixed.

| Paper | Pass | New issues | Fix |
|---|---:|---:|---|
| Attention | 20/20 | 0 dataset issues; 1 skill-only dropout error | corrected dropout text (big EN–FR uses 0.1, not 0.3) |
| TinyLlama | 20/20 | 0 | — |
| LoRA | 19/20 | q10 evidence section lacked Section 4.2 injection content | added injection paragraph to `sections/04-our-method.md` |
| The New Calculator? | 18/20 | q16/q20 stale skill summary lines contradicted the fixed expected answers | aligned `SKILL.md`, `sections/05-findings.md`, `sections/07-conclusion.md` |
| 人体姿态估计（中文） | 18/20 | q04 question still presupposed CAPose extension; q19 evidence pointed at sec03 without the numbers | rephrased q04, marked CAPose as inference in skill, moved q19 evidence to sec04 |

## Confirmed round-1 fixes

- Attention q03 (`h = 8`), q14 (accept 41.8/41.0), q15 (WMT-scoped).
- TinyLlama q13 (baseline-focused; no q19 overlap).
- LoRA q17 (explicit Table 6 values; GPT-2 addendum removed).
- New Calculator q15/q16/q20 (counts aligned with source; Contributions attributed
  to the Introduction).
- Chinese q01/q04/q08/q10/q11/q17/q20 (interpretation markers and
  paper-inconsistency caveats).

## Rerun status

- The New Calculator?, LoRA, and the Chinese paper were rerun 5 times after the
  skill/evidence fixes; updated baselines are in `README.md`.
- Attention's dropout correction changes no golden question; its baseline was not
  rerun for that skill-only line.
- TinyLlama needed no changes.

## Remaining

- Human expert review is still pending; use [HUMAN_REVIEW.md](HUMAN_REVIEW.md)
  and [human_review.csv](human_review.csv).
- A third independent review is optional; current open dataset issues: **0**.
