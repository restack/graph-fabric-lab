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
- In flight (worktrees under `../graph-fabric-lab-wt/`): P3-U7 review checks (`p3u7`), P3-U8 scale crossover (`p3u8`), P3-U9 distance-aware spray and sensitivity (`p3u9`). Each commits per step; if a session ends, check each branch's commits and `.audit/p3u*.tsv`, then resume or restart from the last commit.
- Next after they land: P3-U10 failure impact on collectives (needs U7's per-rail builder), then rewrite the paper around the design map, review it, then public-release prep (strip `sources/` from history, license, README, tag) and arXiv submission (endorser needed). The RNG-authors email draft is `paper/outreach/rng-authors-email.md`.
- Public-release prep must also strip `paper/paper-review.md` from history: it was committed once (operator wants it local only) and holds personal details.
- Gotchas: build htsim with `third_party/uet-htsim/build.sh`; commit only after pytest and `scripts/docs_experiments.py --check`; list unmerged files with `git diff --name-only --diff-filter=U`.
