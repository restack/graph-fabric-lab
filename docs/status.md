# Status

| Phase | State | Output |
| --- | --- | --- |
| 0. Source cross-check and survey | done 2026-12-07; operator decided D1 (one-sided F.3 gate) and D6 (S1-S6 defaults, S2/S3 flags) | `phase0/README.md` |
| 1. Reproduction | done 2026-12-08, 107/113 gates PASS; operator approved Phase 2 | `phase1/README.md` |
| 2. Failures and expansion | done 2026-12-08, 133/149 gates PASS overall; operator approved Phase 3 | `phase2/README.md` |
| 3. AI fabric | done 2026-12-08 for the chosen scope (1:1 cost, collectives, transport); H4 deadlock and RQ5 slicing deferred; waiting for operator | `phase3/README.md` |

## Publishing

The repo stays private until every phase is done. Then review for a public release: remove third-party copies in `sources/` from history (paper PDF, press text, talk captions and frames) and check the rest. Decided by the operator on 2026-12-07.

## Resume note (updated 2026-12-08 evening)

- All Phase 3 units (P3-U0 to U4) are merged on main; `phase3/README.md` is the report. No worktree or run is in flight.
- Next, waiting for the operator: the paper (main topic: RNG needs load-aware weighted multipath to reach its LP capacity), H4 deadlock analysis, a weighted-split experiment on GraphSwitch, RQ5 slicing, public release review.
- Gotchas: run `third_party/uet-htsim/build.sh` once per checkout; commit only after pytest and `scripts/docs_experiments.py --check` pass; when resolving merges, list all unmerged files (`git diff --name-only --diff-filter=U`), never a truncated `git status`.
