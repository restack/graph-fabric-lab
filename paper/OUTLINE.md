# Paper outline

- Target: arXiv, individual submission, primary cs.NI, cross-list cs.DC (see `docs/status.md`).
- Format: acmart `sigconf,nonacm`, 26 pages including references and appendices, with 8 figures and 17 tables. Built with `tectonic paper/main.tex`.
- Author: Yeongpil Yoon, affiliation "Independent Researcher".
- Rule for every claim: it cites a phase report section, a unit note, or a result file. Inferences are written as such.

## Title

**From Path Diversity to Usable Capacity: Evaluating Random-Graph Fabrics for AI Training**

## Core claim

The enlarged per-rail designs use 27.6% fewer switches than the wired Clos. The 34–35% inter-switch link saving describes the logical graph. With four 100 Gb/s lanes per 400 Gb/s fabric port, all 135 sampled wiring–permutation pairs fit under demand-specific fluid splits and none with even downstream splits, even after optimizing the first hop. Full rate on these permutations requires a group cap of 72 or 144 equal-probability slots when each row can choose its own length. At 400 Gb/s per NIC, only the oracle met the collective time target, and it took more than 1.15 times the even Clos time on all six stress permutations. The two 100 Gb/s and 400 Gb/s comparisons simulate one rail each. They exclude installation costs, other jobs and synchronization across rails.

## Contributions

1. A public reimplementation of RNG, checked against the original paper’s Figures 7 and 11–14 (Phases 1–2).
2. Bounds and switch counts for all-rail and per-rail fabrics. A lower bound of 3G/P applies to nonadjacent permutations. The counting and shared-link tests expose limits of sizing from random traffic (U1, U7, U8, U12, U20).
3. The effect of splitting on usable capacity. We compare fluid and packet results, test placements and precision, check for PFC cycles and compare equal-rate and breakout packet runs (U2–U6, U9, U11, U13, U15–U17, U19, U21).
4. First-hop capacity certificates, exact group widths and the cost of restricting the number of weighted neighbors or nonuniform pointing rows (U22 through U22g).
5. Reservations that guarantee a subset of GPU racks full bandwidth. On 128-rack graphs with 16 GPU racks, unrestricted routing recovered all 25 background demands that overloaded Spraypoint (U14, U18).
6. Static and fluid failure comparisons, including the effect of recomputing weights (Phase 2 and U10).
7. A design map that distinguishes topology, traffic alignment, routing requirements and evidence from finite samples.

## Sections and sources

| Section | Content | Sources |
|---|---|---|
| 1 Introduction | RNG's deployment and claims, the AI-fabric question, contributions | phase0/README.md, brief section 1 |
| 2 Background | RNG, ShuffleBox, Spraypoint, oversubscription and its LP; rail-optimized fat tree; UEC spray and REPS | phase0/section2-revised.md, docs/routing/spraypoint.md, docs/topologies/rail-fat-tree.md |
| 3 Method | rnglab: Topology, Routing, Attachment; LP formulation; ECMP fluid; htsim GraphSwitch and its validation; designs; traffic; decision rules and post-hoc changes | phase1/PLAN.md, phase2/PLAN.md, phase3/PLAN.md, phase3/notes/u0.md, u3.md, u19.md, u21.md §6 |
| 4 Reproducing RNG | Table: paper vs ours for Figs 7, 11, 12, 13, 14; hidden parameters (mean degree 62, Fig 14 is model arithmetic, pod size and normalization decide the failure slide) | phase1/README.md, phase2/README.md |
| 5 Switch cost | Sampled 1:1, capacity bounds, crossover, wired Clos, adversarial tests, and breakout wiring | phase3/notes/u1.md, u7.md, u8.md, u12.md, u20.md, u20h.md |
| 6 Usable capacity | Collectives, transport modes, weighted splitting, packet tests on one rail, RoCE/PFC queue measurements, GPU reservations and forwarding constraints | phase3/notes/u2.md, u4.md, u5.md, u6.md, u9.md, u11.md, u13.md, u14.md, u15.md, u16.md, u17.md, u18.md, u21.md, u22.md through u22g.md |
| 7 Failures | Static and fluid completion times after failures | phase2/README.md, phase3/notes/u10.md |
| 8 Design map | Rail alignment, radix, routing, reservations, lossless transport and failures | paper/CLAIMS.md §8 |
| 9 Discussion and limits | LP and simulation only, NSCC completion times, permutation-sampled 1:1, finite PFC observation windows, correlated failures (panel strands a room) | phase2/README.md, phase3/README.md, phase3/notes/u13.md |
| 10 Related work | Jellyfish, Xpander, Kassing et al. HYB, throughput bounds, Dragonfly, Slim Fly, FatPaths, PFC, Jupiter, TopoOpt, MoX, ACOS, MoSE, rail-optimized and rail-only fabrics, UEC | phase0/related-work.md |
| 11 Conclusion | Switch cost, controller requirements, path restrictions and lossless operation | paper/CLAIMS.md, opening section |
| Appendix C | Follow-up decision rules, seed ranges and calibration intervals | phase3/notes/u15.md through u19.md |
| Appendix D | Shared-link proof and sizing tests, certified loads in Table 14, payload rates in Table 15, mixed-rate controls and sender replays | phase3/notes/u20.md, u20h.md, u21.md, u21-data.md, u21-hops.tsv |
| Appendix E | Price certificates, Proposition E.1 on equal slots, bounds on pointing rows in Table 16 and packet times and table sizes in Table 17 | phase3/notes/u22.md through u22g.md, u22-hardware.md, u22-modulo.md |

## Figures

| # | Figure | From |
|---|---|---|
| 1 | RNG and rail-optimized fat tree side by side, with Spraypoint levels | docs/topologies/figures, docs/routing/figures (render to PDF in Chromium) |
| 2 | Ideal switch counts, model curves and sampled LP designs | P3-U8 and the clean 131,072-GPU follow-up |
| 3 | Ring LP and ECMP load by job share | P3-U2 |
| 4 | Completion times by routing scheme at 4,096 GPUs | P3-U5 and P3-U9 |
| 5 | Times over the 100 Gb/s NIC reference for RNG oracle, RNG even, Clos even and Clos REPS on one rail | P3-U11 and P3-U17 |
| 6 | Paused channels and retained KiB in the initial and post-hoc RoCE windows | P3-U13 |
| 7 | Three paired policy comparisons on the four-lane RNG and wired Clos at 400 Gb/s per NIC | P3-U21 |
| 8 | Completion times on the six four-lane stress inputs relative to full LP weights on the same RNG | P3-U22d, U22f, U22g |

See `CLAIMS.md` for the source records of all figures and tables.

## Submission checklist

- Endorser in cs.NI (operator).
- Public repository: the paper cites https://github.com/restack/graph-fabric-lab. History was cleaned on 2026-12-09 (press and talk copies and `paper/paper-review.md` removed; `docs/commit-map.tsv`). The RNG paper stays (CC BY 4.0, `sources/README.md`).
- The code is Apache-2.0. The paper, figures and data are CC BY 4.0. Build the submission source with `paper/scripts/arxiv_package.sh` from the intended commit.
