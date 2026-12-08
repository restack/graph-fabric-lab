# Status

| Phase | State | Output |
| --- | --- | --- |
| 0. Source cross-check and survey | done 2026-12-07; operator decided D1 (one-sided F.3 gate) and D6 (S1-S6 defaults, S2/S3 flags) | `phase0/README.md` |
| 1. Reproduction | done 2026-12-08, 107/113 gates PASS; operator approved Phase 2 | `phase1/README.md` |
| 2. Failures and expansion | done 2026-12-08, 133/149 gates PASS overall; operator approved Phase 3 | `phase2/README.md` |
| 3. AI fabric | running from 2026-12-08: 1:1 cost and collective LP/ECMP, uet-htsim transport; deadlock and slicing later | `phase3/PLAN.md` |

## Publishing

The repo stays private until every phase is done. Then review for a public release: remove third-party copies in `sources/` from history (paper PDF, press text, talk captions and frames) and check the rest. Decided by the operator on 2026-12-07.
