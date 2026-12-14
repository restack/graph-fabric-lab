# Paper outline

- Target: arXiv, individual submission, primary cs.NI, cross-list cs.DC (see `docs/status.md`).
- Format: acmart `sigconf,nonacm`, about 8 pages plus references. Built with `tectonic paper/main.tex`.
- Author: Yeongpil Yoon, affiliation "Independent Researcher".
- Rule for every claim: it cites a phase report section, a unit note, or a result file. Inferences are written as such.

## Title

**Can a Flat Random-Graph Datacenter Fabric Carry AI Training Traffic?** (operator decision, 2026-12-08)

## Core claim

A cost-saving, non-blocking RNG (AWS's flat quasi-random fabric) can match a rail-optimized fat tree on AI collectives only when the split across its Spraypoint paths is weighted for the job's own traffic. Even spray, REPS and a traffic-agnostic weighting fall short. The static LP capacity is real; the transports in use today do not reach it.

## Contributions

1. An independent, open reimplementation of RNG (graph generator with ShuffleBox constraints, Spraypoint, oversubscription LP, closed-form model) checked against Figures 7, 11, 12, 13 and 14 with discrepancies and sensitivity to unspecified parameters reported per figure (Phase 1).
2. A 1:1 cost comparison against a rail-optimized fat tree at 1K-16K GPUs: savings of at most 27.5%, only where the tree needs three tiers, and a capacity bound that caps them near 41% (P3-U1). At the first two per-rail wins above the tier boundary, the enlarged RNGs save 27.6% against balanced Clos layouts on the expanded sample (P3-U8, Table 9).
3. Collective traffic analysis (ring all-reduce, MoE all-to-all, parameter server) under LP and ECMP: mean ECMP r exceeds 1 at 134 of 788 active RNG points (1,038 total) and 0 of 314 active tree points (519 total). NIC placement, not topology, decides small jobs (P3-U2).
4. Packet-level results on uet-htsim with a Spraypoint switch: single path hurts both fabrics alike; under spray the tree reaches its NIC bound while the sparse RNG stays near its ECMP even split (P3-U3, P3-U4).
5. A weighted-split experiment: LP weights solved for the job bring the RNG to the NIC bound on ring and all-to-all (1.14, 1.01), REPS stays at 1.6, traffic-agnostic weights are worse than even spray (P3-U5).

## Sections and sources

| Section | Content | Sources |
|---|---|---|
| 1 Introduction | RNG's deployment and claims, the AI-fabric question, contributions | phase0/README.md, brief section 1 |
| 2 Background | RNG, ShuffleBox, Spraypoint, oversubscription and its LP; rail-optimized fat tree; UEC spray and REPS | phase0/section2-revised.md, docs/routing/spraypoint.md, docs/topologies/rail-fat-tree.md |
| 3 Method | rnglab: Topology, Routing, Attachment; LP formulation; ECMP fluid; htsim GraphSwitch and its validation; designs; traffic; pre-registered decision rules | phase1/PLAN.md, phase2/PLAN.md, phase3/PLAN.md, phase3/notes/u0.md, u3.md |
| 4 Reproducing RNG | Table: paper vs ours for Figs 7, 11, 12, 13, 14; hidden parameters (mean degree 62, Fig 14 is model arithmetic, pod size and normalization decide the failure slide) | phase1/README.md, phase2/README.md |
| 5 Cost at 1:1 | Table and bound n >= 3E/(P+1); 2-tier vs 3-tier; the paper's 1:1 design points checked by LP | phase3/notes/u1.md |
| 6 Collectives under LP and ECMP | H1 result, NIC placement, the gap between the paper's patterns and real collectives | phase3/notes/u2.md |
| 7 Transport | Completion-time table, single path vs spray, max-min reference | phase3/notes/u4.md |
| 8 Weighted split | Oracle vs agnostic weights vs REPS; the control-plane implication | phase3/notes/u5.md |
| 9 Discussion and limits | LP and simulation only, one congestion control, permutation-sampled 1:1, the PFC stall observation, correlated failures (panel strands a room) | phase2/README.md, phase3/README.md |
| 10 Related work | Jellyfish, Xpander, Kassing et al. HYB, Namyar et al., TopoOpt, MoX, ACOS, MoSE, rail-optimized and rail-only fabrics, UEC | phase0/related-work.md |
| 11 Conclusion | | |

## Figures

| # | Figure | From |
|---|---|---|
| 1 | RNG and rail-optimized fat tree side by side, with Spraypoint levels | docs/topologies/figures, docs/routing/figures (render to PDF in Chromium) |
| 2 | Smallest 1:1 RNG vs rail fat tree, switches | phase3/figures/p3u1-switches.svg |
| 3 | Collective LP and ECMP r vs job share | phase3/figures/p3u2-collectives.svg (one row) |
| 4 | Transport completion times | phase3/figures/p3u4-completion.svg |
| 5 | Weighted split | phase3/figures/p3u5-completion.svg |

Tables: reproduction summary (section 4), 1:1 cost (section 5), transport (section 7), weighted split (section 8).

## Open before submission

- Endorser in cs.NI (operator).
- Public repository: the paper cites https://github.com/restack/graph-fabric-lab. History was cleaned on 2026-12-09 (press and talk copies and `paper/paper-review.md` removed; `docs/commit-map.tsv`). The RNG paper stays (CC BY 4.0, `sources/README.md`).
- A license for the code and the paper (the operator decides).
