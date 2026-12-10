# Human review kit (100 golden questions)

Status: **human review pending**. The current checks are AI-assisted reviews and
runtime evaluations; they are not a substitute for a human expert sign-off.

## Why this exists

The evaluation suite has 5 papers × 20 golden questions. Two AI-assisted rounds
reviewed them against the source papers and the generated skills
([REVIEW.md](REVIEW.md) and [REVIEW_ROUND2.md](REVIEW_ROUND2.md)). Before the
numbers are published as a benchmark, a human should independently verify the
questions and expected answers.

## What to review

For each row in [human_review.csv](human_review.csv):

1. **Question clarity** — is the question unambiguous and answerable from the paper?
2. **Expected answer** — is it factually correct and consistent with the paper?
3. **`must_contain`** — are these necessary, salient terms (not incidental words)?
4. **Evidence** — does the `secNN` section actually support the expected answer?
5. **Duplication** — does any question substantially repeat another?
6. **Skill consistency** — if practical, check that the generated skill contains
   the material needed to answer it.

The review is about **dataset quality**, not about re-running the model evaluation.

## Papers and sources

| Paper | Source |
|---|---|
| Attention Is All You Need | [arXiv:1706.03762](https://arxiv.org/abs/1706.03762) |
| TinyLlama | [arXiv:2401.02385](https://arxiv.org/abs/2401.02385) |
| LoRA | [arXiv:2106.09685](https://arxiv.org/abs/2106.09685) |
| The New Calculator? | [arXiv:2501.08864](https://arxiv.org/abs/2501.08864) |
| 基于多尺度与多级语义融合 Transformer 的人体姿态估计 | [DOI:10.14188/j.1671-8836.2024.0094](https://doi.org/10.14188/j.1671-8836.2024.0094) |

## CSV columns

`paper, paper_title, source, qid, type, difficulty, evidence, question, expected,
must_contain, prior_issue_status, verdict, reviewer, notes`

Fill in:
- `verdict`: `pass`, `fix_question`, `fix_expected`, `fix_evidence`,
  `fix_must_contain`, `duplicate`, or `needs_discussion`;
- `reviewer`: your name/initials;
- `notes`: the problem and the suggested fix (quote the source line/section when
  possible).

## Known paper-internal inconsistencies (do not report these as dataset errors)

- **Attention**: big EN-FR BLEU is 41.8 in Table 2/abstract but 41.0 in §6.1
  prose; q14 accepts both and flags the inconsistency.
- **中文论文**:
  - eq. (5)/(10)/(12) have typos relative to the prose (`Q/K/V` sources; `v_q`;
    `attn⊗y`) — the skill notes the corrected prose version;
  - Table 2 “放缩尺寸/块尺寸” column labels appear swapped (4×4/8×8/16×16 look
    like block sizes; 4:3 like a scaling ratio);
  - TokenPose-L/D24 params/GFLOPs differ between Table 3 and Table 6;
  - MMSF params are 26.4M in Table 4 (MPII) but 26.8M in Table 3 (COCO).
- **LoRA**: q11 faithfully reports the paper's own “25% speedup” claim even though
  32.5→43.1 tokens/s implies ~33%; this is a source inconsistency, not a dataset
  bug.

## Previously fixed in AI review rounds

Confirm these are correct, and that the fixes did not introduce ambiguity:

- Attention q03 (`h = 8`), q14 (accept 41.8/41.0), q15 (WMT-scoped);
  skill-only dropout correction (big EN–FR uses 0.1, not 0.3).
- TinyLlama q13 (refocused on baselines; no q19 overlap).
- LoRA q10 (Section 4.2 injection paragraph added to `sec04`), q17 (explicit
  Table 6 values; GPT-2 addendum removed).
- New Calculator q15 (5/11 = anticipation, not relationship worry), q16
  (12/26 complemented by teaching; 11/26 integration; 5/11 educators), q20
  (contributions attributed to the Introduction, not the Conclusion).
- 中文 q01/q04 (interpretation marked; CAPose not claimed as direct base),
  q08/q10/q11 (paper-inconsistency notes), q17 (26.4M vs 26.8M note),
  q19 (evidence moved to sec04), q20 (Table 6 provenance).

## How to return results

1. Edit the CSV in place (or a copy) and fill `verdict`/`reviewer`/`notes`.
2. Add a short summary count at the top of your notes or in a PR description:
   `pass / fix_question / fix_expected / fix_evidence / fix_must_contain /
   duplicate / needs_discussion`.
3. Open an issue or PR with the CSV and a short list of the highest-severity
   problems.

Estimated time: 1–2 hours for all 100 questions.

## Current status

- AI-assisted review round 1: 85 pass / 15 issues, all 15 fixed.
- AI-assisted review round 2: 95/100 dataset questions pass; 5 new
  skill/evidence issues found, all fixed (see [REVIEW_ROUND2.md](REVIEW_ROUND2.md)).
- Human review: **not done**.
- Runtime baselines and independent-judge results: see [README.md](README.md).
