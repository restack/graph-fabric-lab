# Status

| Phase | State | Output |
| --- | --- | --- |
| 0. Source cross-check and survey | done 2026-12-07; operator decided D1 (one-sided F.3 gate) and D6 (S1-S6 defaults, S2/S3 flags) | `phase0/README.md` |
| 1. Reproduction | done 2026-12-08, 107/113 mixed software, structural and numerical checks passed; operator approved Phase 2 | `phase1/README.md` |
| 2. Failures and expansion | done 2026-12-08, 133/149 gates PASS overall; operator approved Phase 3 | `phase2/README.md` |
| 3. AI fabric | Original scope completed 2026-12-08 (1:1 cost, collectives, transport). H4 deadlock and RQ5 slicing were deferred then and are covered by P3-U13 and P3-U14 below. | `phase3/README.md` |
| 3. Follow-up · P3-U11 | done 2026-12-16 · registered rule applied at both resized crossovers (one isolated rail, seeds 1-3): RNG with oracle LP weights MEETS the 1.15 paired-time bar on ring and MoE all-to-all (20,480: 0.961 and 0.764; 81,920: 0.959 and 0.699). RNG with even spray FAILS (1.464 and 1.293; 1.500 and 1.211). 18/18 runs, 12/12 LPs Optimal, 0 unfinished, untraced or illegal at each scale. 81,920 resumed on one worker after an OOM; U8 LP verdicts unchanged | `phase3/notes/u11.md` |
| 3. Follow-up · P3-U12 | done 2026-12-15 · 131,072 GPUs, 128 ports, all-rail RNG. The registered verdict remains unresolved with 7 passes and 2 Unknown solver statuses. The largest replayed load was 0.98331 across the 9 registered permutations and 0.98580 across 5 additional search permutations. No worst-case guarantee. | `phase3/notes/u12.md` |
| 3. Follow-up · P3-U13 | done 2026-12-16 · H4 supported for the U4 sparse sample. Static cycles on all three RNGs and none on the Clos. Continuously paused queues held enough bytes to sustain a seven-channel cycle in RNG seed 1 during 1–2 ms. A separate 2–3 ms check repeated that cycle and found a six-channel cycle in seed 2. The low rates on seed 3 remain unexplained. | [phase3/notes/u13.md](../phase3/notes/u13.md) |
| 3. Follow-up · P3-U14 | done 2026-12-16 · RQ5 on five fixed 128-rack U4 sparse RNGs. With explicit routes and equal fluid splits, both policies certify 1:1 for all GPU demand matrices with row and column sums ≤ 8 at 4, 8, 12 and 16 GPU racks. Only outside does so at 20 (inside needs 26 ports, 24 available). At 4, 8 and 12 both policies passed all 15 sampled background permutations with mean paired r_split ratios of 1.03–1.14. At 16, 0/5 graphs passed with outside and 1/5 with inside under Spraypoint. The outside relay bound is r ≥ 1 at 16 and r ≥ 2 at 20. All 210 LPs were optimal and verified by re-solving. | [phase3/notes/u14.md](../phase3/notes/u14.md) |

## Publishing

The repo stays private until every phase is done (operator, 2026-12-07). On 2026-12-09 the press text, talk captions and slide frames were untracked. They stay local, and `sources/README.md` links their originals. The RNG paper stays tracked under its CC BY 4.0 license. Earlier commits still hold those copies and `paper/paper-review.md`, which holds personal details. Removing them from history rewrites 317 of 319 commits, and tracked files cite 123 commits, including 96 result directory names. The operator chose a filtered history in a new repository. On 2026-12-09 git-filter-repo removed those paths: 319 commits remain, and 68cd8d9, which only added the review, was pruned. The old repository became the private `restack/graph-fabric-lab-archive`. A new private `restack/graph-fabric-lab` holds the filtered history. `docs/commit-map.tsv` maps the development ids cited in files to published commits. Tagged v1.0.0 (09e26e5) and made public on 2026-12-09. The archive stays private. v1.0.1 (2026-12-10) brings docs/topologies and docs/routing up to date with Phase 3.

[v1.1.0](https://github.com/restack/graph-fabric-lab/releases/tag/v1.1.0) (2026-12-16) pairs the 17-page paper with the corrected Clos comparison, the 131,072-GPU LP results and the U11–U13 experiments on packet times, adversarial permutations and priority flow control.

## Resume note (updated 2026-12-16)

- Phase 3 units U7–U14 are merged. The tracked `paper/main.pdf` includes the follow-up results through d4eea5a (U13). U14 is not in the paper yet. README, LICENSE, NOTICE and CITATION.cff are in place.
- Next: submit to arXiv (cs.NI, endorser needed). The draft email to the RNG authors is `paper/outreach/rng-authors-email.md` and has not been sent. After submission, put the arXiv link and id in README.md and CITATION.cff.
- H4 results are in U13 and RQ5 results in U14. The U14 review verified all 45 certificates. Follow-up work includes checking unrestricted multicommodity flows at 16 GPU racks, testing 13–15 GPU racks and measuring mixed traffic between GPU and other racks.
- Gotchas: build htsim with `third_party/uet-htsim/build.sh`; commit only after pytest and `scripts/docs_experiments.py --check`; rebuild and commit `paper/main.pdf` with every paper change; list unmerged files with `git diff --name-only --diff-filter=U`.
