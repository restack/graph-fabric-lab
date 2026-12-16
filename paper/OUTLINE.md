# Paper outline

- Target: arXiv, individual submission, primary cs.NI, cross-list cs.DC (see `docs/status.md`).
- Format: acmart `sigconf,nonacm`, 20 pages including references and appendices. Built with `tectonic paper/main.tex`.
- Author: Yeongpil Yoon, affiliation "Independent Researcher".
- Rule for every claim: it cites a phase report section, a unit note, or a result file. Inferences are written as such.

## Title

**From Path Diversity to Usable Capacity: Evaluating Random-Graph Fabrics for AI Training**

## Core claim

The resized per-rail RNGs save 27.6% of switches and 34–35% of fabric links against the wired Clos. On one rail, even spray takes 1.71–1.77 times the NIC bound on the RNG and 1.18–1.45 on the Clos. The Clos takes 1.17–1.39 with REPS. With traffic-specific weights the RNG takes 1.01–1.13. At 4,096 GPUs, reusing weights after random placement changes hurts both workloads, while coarse rounding on the current placement meets the 3% criterion. With single-path RoCE and PFC at 1,024 GPUs, seven channels blocked one another for a millisecond on the first seed. These tests cover synthetic traffic and sampled permutations.

## Contributions

1. An independent, open reimplementation of RNG (graph generator with ShuffleBox constraints, Spraypoint, oversubscription LP, closed-form model) checked against Figures 7, 11, 12, 13 and 14 with discrepancies and sensitivity to unspecified parameters reported per figure (Phase 1).
2. A 1:1 cost comparison against a rail-optimized fat tree at 1K-16K GPUs: savings of at most 27.5%, only where the tree needs three tiers, and a capacity bound that caps them near 41% (P3-U1). At the first two per-rail wins above the tier boundary, the enlarged RNGs save 27.6% against balanced Clos layouts on the expanded sample (P3-U8, Table 10). At 131,072 GPUs the all-rail RNG saves 18.44% on random permutations. Seven adversarial permutations pass and two remain unresolved (P3-U12).
3. Collective traffic analysis (ring all-reduce, MoE all-to-all, parameter server) under LP and ECMP: mean ECMP r exceeds 1 at 134 of 788 active RNG points (1,038 total) and 0 of 314 active tree points (519 total). NIC placement, not topology, decides small jobs (P3-U2).
4. Packet-level results on uet-htsim with a Spraypoint switch: single path hurts both fabrics alike; under spray the tree reaches its NIC bound while the sparse RNG stays near its ECMP even split (P3-U3, P3-U4).
5. Job-specific weights bring the 4,096-GPU RNG close to the NIC bound on ring and MoE (P3-U5). We vary the placement used to compute the weights separately from their precision (P3-U15 and P3-U16, Table 12). At the two resized per-rail designs, only oracle weights meet the time target against both even and REPS Clos baselines (P3-U11 and P3-U17, Figure 5 and Table 13).
6. Bandwidth reservations for GPU racks in a mixed cluster. A path certificate covers all admissible GPU traffic. A separate LP experiment measures the cost to the remaining racks on paired permutations (P3-U14, Table 6). At 16 GPU racks, unrestricted flows recover all 25 background cases that overload Spraypoint paths. A separate construction attains the outside-center cut exactly (P3-U18).

## Sections and sources

| Section | Content | Sources |
|---|---|---|
| 1 Introduction | RNG's deployment and claims, the AI-fabric question, contributions | phase0/README.md, brief section 1 |
| 2 Background | RNG, ShuffleBox, Spraypoint, oversubscription and its LP; rail-optimized fat tree; UEC spray and REPS | phase0/section2-revised.md, docs/routing/spraypoint.md, docs/topologies/rail-fat-tree.md |
| 3 Method | rnglab: Topology, Routing, Attachment; LP formulation; ECMP fluid; htsim GraphSwitch and its validation; designs; traffic; decision rules and post-hoc changes | phase1/PLAN.md, phase2/PLAN.md, phase3/PLAN.md, phase3/notes/u0.md, u3.md, u19.md |
| 4 Reproducing RNG | Table: paper vs ours for Figs 7, 11, 12, 13, 14; hidden parameters (mean degree 62, Fig 14 is model arithmetic, pod size and normalization decide the failure slide) | phase1/README.md, phase2/README.md |
| 5 Switch cost | Sampled 1:1, capacity bounds, crossover, wired Clos layouts and adversarial tests | phase3/notes/u1.md, u7.md, u8.md, u12.md |
| 6 Usable capacity | Collectives, transport modes, weighted splitting, packet tests on one rail, RoCE/PFC queue measurements and GPU reservations | phase3/notes/u2.md, u4.md, u5.md, u6.md, u9.md, u11.md, u13.md, u14.md, u15.md, u16.md, u17.md, u18.md |
| 7 Failures | Static and fluid completion times after failures | phase2/README.md, phase3/notes/u10.md |
| 8 Design map | Rail alignment, radix, routing, reservations, lossless transport and failures | paper/CLAIMS.md §8 |
| 9 Discussion and limits | LP and simulation only, NSCC completion times, permutation-sampled 1:1, finite PFC observation windows, correlated failures (panel strands a room) | phase2/README.md, phase3/README.md, phase3/notes/u13.md |
| 10 Related work | Jellyfish, Xpander, Kassing et al. HYB, throughput bounds, Dragonfly, Slim Fly, FatPaths, PFC, Jupiter, TopoOpt, MoX, ACOS, MoSE, rail-optimized and rail-only fabrics, UEC | phase0/related-work.md |
| 11 Conclusion | Switch cost, controller requirements, path restrictions and lossless operation | paper/CLAIMS.md, opening section |
| Appendix C | Follow-up decision rules, seed ranges and calibration intervals | phase3/notes/u15.md through u19.md |

## Figures

| # | Figure | From |
|---|---|---|
| 1 | RNG and rail-optimized fat tree side by side, with Spraypoint levels | docs/topologies/figures, docs/routing/figures (render to PDF in Chromium) |
| 2 | Ideal switch counts, model curves and sampled LP designs | P3-U8 and the clean 131,072-GPU follow-up |
| 3 | Ring LP and ECMP load by job share | P3-U2 |
| 4 | Completion times by routing scheme at 4,096 GPUs | P3-U5 and P3-U9 |
| 5 | Times over the NIC bound for RNG oracle, RNG even, Clos even and Clos REPS on one rail | P3-U11 and P3-U17 |
| 6 | Paused channels and retained KiB in the initial and post-hoc RoCE windows | P3-U13 |

See `CLAIMS.md` for the source records of all figures and tables.

## Submission checklist

- Endorser in cs.NI (operator).
- Public repository: the paper cites https://github.com/restack/graph-fabric-lab. History was cleaned on 2026-12-09 (press and talk copies and `paper/paper-review.md` removed; `docs/commit-map.tsv`). The RNG paper stays (CC BY 4.0, `sources/README.md`).
- The code is Apache-2.0. The paper, figures and data are CC BY 4.0. Build the submission source with `paper/scripts/arxiv_package.sh` from the intended commit.
