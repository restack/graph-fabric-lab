# Status

| Phase | State | Output |
| --- | --- | --- |
| 0. Source cross-check and survey | done 2026-12-07; operator decided D1 (one-sided F.3 gate) and D6 (S1-S6 defaults, S2/S3 flags) | `phase0/README.md` |
| 1. Reproduction | done 2026-12-08, 107/113 gates PASS; operator approved Phase 2 | `phase1/README.md` |
| 2. Failures and expansion | done 2026-12-08, 133/149 gates PASS overall; operator approved Phase 3 | `phase2/README.md` |
| 3. AI fabric | done 2026-12-08 for the chosen scope (1:1 cost, collectives, transport); H4 deadlock and RQ5 slicing deferred; waiting for operator | `phase3/README.md` |

## Publishing

The repo stays private until every phase is done. Then review for a public release: remove third-party copies in `sources/` from history (paper PDF, press text, talk captions and frames) and check the rest. Decided by the operator on 2026-12-07.

## Resume note (updated 2026-12-09)

- Paper: draft on main (`paper/`, title to become "From Path Diversity to Usable Capacity: Evaluating Random-Graph Fabrics for AI Training", author Yeongpil Yoon). External review in `paper/paper-review.md`; its M2 (per-rail 2-tier Clos is cheaper for rail-aligned traffic) moved the paper's axis from cost to usable capacity. Direction and units: `phase3/PLAN.md` section 8.
- P3-U7 merged on main (per-rail Clos cheapest at 3-tier sizes; '1:1' fails a counting adversary by 3-7%).
- Paused 2026-12-09 15:30 KST: agents stopped at the account's monthly spend limit (raise at claude.ai settings, or wait for the weekly reset 2026-12-12 07:00 KST).
  - P3-U8 (`p3u8`): run `results/p3u8-large/` ended without result.json after one LP at 128 ports, 131K GPUs hit the 1 h limit. Run log shows LP-verified 1:1 RNG 2,176 vs per-rail 3-tier Clos 2,560 at 64 ports 32,768 GPUs, and 4,960 vs 5,120 at 65,536 GPUs (random permutations only). Notes `phase3/notes/u8.md` have placeholders ANSWER, LP_SECTION, CALLS_SECTION, MODEL_ONLY; uncommitted notes, results and audit rows. Resume the agent to finish or report the time-limit stop.
  - P3-U9 (`p3u9`): Part A committed (3dd2e8c); Part B sensitivity run `experiments/p3u9-sensitivity.yaml` still running at 15:30; uncommitted figure-kind edit and results.
  - P3-U10 (`p3u10`): just started; `.audit/p3u10.tsv` and `src/rnglab/experiments/rail_failures.py` uncommitted, no pre-registration committed, no failure results seen.

- Next after they land: P3-U10 failure impact on collectives (needs U7's per-rail builder), then rewrite the paper around the design map, review it, then public-release prep (strip `sources/` from history, license, README, tag) and arXiv submission (endorser needed). The RNG-authors email draft is `paper/outreach/rng-authors-email.md`.
- Public-release prep must also strip `paper/paper-review.md` from history: it was committed once (operator wants it local only) and holds personal details.
- Gotchas: build htsim with `third_party/uet-htsim/build.sh`; commit only after pytest and `scripts/docs_experiments.py --check`; list unmerged files with `git diff --name-only --diff-filter=U`.
