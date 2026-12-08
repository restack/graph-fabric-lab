# Status

| Phase | State | Output |
| --- | --- | --- |
| 0. Source cross-check and survey | done 2026-12-07; operator decided D1 (one-sided F.3 gate) and D6 (S1-S6 defaults, S2/S3 flags) | `phase0/README.md` |
| 1. Reproduction | done 2026-12-08, 107/113 gates PASS; operator approved Phase 2 | `phase1/README.md` |
| 2. Failures and expansion | done 2026-12-08, 133/149 gates PASS overall; operator approved Phase 3 | `phase2/README.md` |
| 3. AI fabric | running from 2026-12-08: 1:1 cost and collective LP/ECMP, uet-htsim transport; deadlock and slicing later | `phase3/PLAN.md` |

## Publishing

The repo stays private until every phase is done. Then review for a public release: remove third-party copies in `sources/` from history (paper PDF, press text, talk captions and frames) and check the rest. Decided by the operator on 2026-12-07.

## Resume note (2026-12-08, paused for credits)

- Done and merged on main: Phase 0-2, P3-U0 (designs), P3-U1 (1:1 cost, H2 holds, max saving 27.5%), P3-U3 (htsim GraphSwitch), P3-U4 (transport, H3 rejected by its rule; RNG's loss shows under multipath: spray lands near the ECMP even split, LP needs uneven split). Decision trail: `decisions.tsv` and `.audit/*.tsv`.
- In flight: P3-U2 (collective LP/ECMP, H1) in worktree `../graph-fabric-lab-wt/p3u2`, branch `phase3/u2`. Its run `uv run rnglab run experiments/p3u2-collectives.yaml` was still going (started about 14:24 KST, checkpoints in `results/p3u2-collectives/`). The branch has 3 commits plus an uncommitted `.audit/p3u2.tsv` and untracked results. The H1 rule is pre-registered in that tsv.
- First action on resume: check whether the U2 run finished (`ps`, newest `results/p3u2-collectives/*/result.json`). If it did, run `uv run python scripts/gates.py` in the worktree, write `phase3/notes/u2.md`, commit, then review and merge like the other units (check rule timestamp vs run start, render the figure, `scripts/docs_experiments.py`, pytest). If it died, rerun the same config; it resumes from checkpoints if the kind supports it, otherwise restart.
- Then: write `phase3/README.md` (RQ3/RQ4 answers on top, figures embedded, links to `docs/experiments/p3u*` and `docs/topologies/rail-fat-tree.md`), run a review agent on it as for Phase 1 and 2, and propose the paper outline (main topic: RNG needs load-aware weighted multipath to reach its LP capacity; second: reproduction report).
- Deferred by the operator: H4 deadlock analysis (RoCE over PFC already stalled up to 215/1024 RNG pairs in P3-U4), RQ5 slicing, the paper itself, public release review.
- Gotchas: run `third_party/uet-htsim/build.sh` once per checkout before htsim tests; commit only after pytest and `scripts/docs_experiments.py --check` pass; never truncate `git status` when resolving merges (`tests/test_no_conflict_markers.py` guards it).
