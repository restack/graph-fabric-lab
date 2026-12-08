# Claims ledger

Every number and factual claim in `main.tex` and `sections/*.tex`, with its source. Paths are relative to the repository root. A line number points into the file as of main `16b6311`. A result key reads `results/<experiment>/<run>/result.json` → `result.<key path>`, with `[...]` selecting a list entry by its fields. Claims tagged "inference" are written as inferences in the text.

Abbreviations: `s2r` = `phase0/section2-revised.md`, `rw` = `phase0/related-work.md`, `P1` = `phase1/README.md`, `P2` = `phase2/README.md`, `P3` = `phase3/README.md`, `u0`–`u5` = `phase3/notes/u0.md`–`u5.md`, `sp` = `docs/routing/spraypoint.md`, `rft` = `docs/topologies/rail-fat-tree.md`.

## Abstract

The abstract repeats claims from sections 1, 4, 5, 6, 7 and 8. Their sources are listed there.

## 1 Introduction

| # | Claim | Source |
|---|---|---|
| 1.1 | RNG "is now the default datacenter network for most workloads at Amazon" | s2r:38 (paper abstract p.1) |
| 1.2 | RNG reports 9–45% fewer switches than a three-tier fat tree at equal oversubscription | s2r:59 (paper §1 p.2, §9.4 p.12) |
| 1.3 | The paper leaves large AI training to future work and says it may need rail-optimized fat trees | s2r:245 (paper §2 p.3) |
| 1.4 | The paper cites Meta's RoCE fabric and Alibaba HPN as evidence of oversubscription risk | s2r:257 (paper §1 p.1, §7.4 p.8) |
| 1.5 | Published AI fabrics attach NICs to rail switches or a two-tier fabric | rw:155 (R13 Meta, 2-stage Clos), rw:157 (R15 HPN, 2-tier dual-plane), rw:156 (R14 rail-only) |
| 1.6 | The LP chooses the split across Spraypoint paths (inference) | s2r:148–150 |
| 1.7 | Contribution numbers (27.5%, 41%, 134 of 1,038, 1.14, 1.01, 1.60, 1.62) | see 5.x, 6.x, 8.x below |
| 1.8 | Every experiment reruns from a config with explicit seeds; decision rules committed before the full run | CLAUDE.md "Code rules"; u1:26, u2:55, u4:16, u5:17 |

## 2 Background

| # | Claim | Source |
|---|---|---|
| 2.1 | ToRs connect logically to ToRs, physically through ShuffleBoxes in a room's panel, trunks between panels | s2r:35, s2r:84–86; `docs/topologies/rng-shufflebox.md`:14–18 |
| 2.2 | Randomness only in r-port assignment and trunk (c-port) wiring | s2r:86 |
| 2.3 | Adopted ShuffleBox: 32 r-ports of 4 fiber pairs, full bipartite shuffle | s2r:84 (d_r=32, f_r=4); rng-shufflebox.md:15 |
| 2.4 | Levels WP0, WP_l, IR, OR; ℓ = max(1, ⌈log_p(n/2d²)⌉); "ℓ=1 suffices for n=10K" | sp:15–25; s2r:104–111 |
| 2.5 | Pointing rules per level | sp:30–34; s2r:120–124 |
| 2.6 | Path length 1, i+2, ℓ+3, ℓ+4 by sprayed neighbor's level | sp:36 (paper App. E.2, Thm E.4 p.21) |
| 2.7 | Shared hash key, same tables on every node | s2r:128 |
| 2.8 | Two VRFs, LPM and ECMP group tables, link-state protocol | s2r:129 |
| 2.9 | r = 1/λ, maximum concurrent flow | s2r:146–147 |
| 2.10 | Worst case over doubly stochastic matrices is a permutation (Namyar Thm 2.1, cited by RNG) | s2r:151 |
| 2.11 | LP takes hours per instance; Model 7.3; §7.4 design procedure | s2r:146; phase0/README.md:15; u0:62 |
| 2.12 | The paper does not say the LP chooses the split; even split needs no LP; Lemma G.2 assumes optimal flow (inference) | s2r:148–150 |
| 2.13 | Rail group P/2 servers on 8 leaves; P/2 down, P/2 up; 2 tiers when leaves ≤ P | rft:13–15 |
| 2.14 | 3G/P (2 tiers), 5G/P (3 tiers) switches | rft:17; u0:30 |
| 2.15 | Every switch permutation has LP r = ECMP r = 1 on the rail fat tree (measured) | rft:16; u0:50 |
| 2.16 | Rail-only removes the spine | rft:13 (R14); rw:156 |
| 2.17 | Meta: rack switches under a two-stage Clos; QP scaling and E-ECMP | rft:13 (R13 §3 p.5); rw:155 |
| 2.18 | UEC sprays by changing per-packet entropy | rw:159 (R17) |
| 2.19 | REPS reuses entropies whose feedback showed little congestion | u4:63; u5:134 |
| 2.20 | All packet runs use NSCC | u4:56; u5:158 |

## 3 Method

| # | Claim | Source |
|---|---|---|
| 3.1 | Topology, Routing, Attachment data shapes | sp:57–67; rft:20–28; u0:85 |
| 3.2 | Generators: random regular (default), configuration model, ShuffleBox traces fiber paths | P1:92 (default graph decision); rng-shufflebox.md:30–40 |
| 3.3 | Open Spraypoint choices S1–S6 fixed as defaults with flags | sp:41–53; phase0/README.md:16 (D6) |
| 3.4 | Verifier checks levels and acyclic pointing graph | sp:70 |
| 3.5 | LP formulation: per-destination DAG flow, spray variables at the source only, conservation and capacity rows | `src/rnglab/oversub.py`:1–15 |
| 3.6 | HiGHS; PDLP at tolerance 1e-5 for large LPs | P1:93 |
| 3.7 | r reported after scaling flow to capacity (r_feasible) | u1:25; oversub.py `LPResult.r_feasible` |
| 3.8 | ECMP split: 1/deg(s) per link at source, even over next-hop links; never below LP r | oversub.py:16–21 |
| 3.9 | GPU→switch rules: NVLink pairs removed, same-switch pairs count for NIC not fabric, busiest NIC at line rate | rft:30–34 |
| 3.10 | PXN assumption: inter-server traffic leaves on the receiver's rail | u2:40; rft:64 |
| 3.11 | per_rack and rail attachment definitions | rft:25–26 |
| 3.12 | 1:1 = some (p,h) with worst r ≤ 1+1e-4 over 3 graph seeds × 2 switch permutations; permutation among ToRs with equal NIC count | u1:24–25 |
| 3.13 | uet-htsim commit 65ea315, no upstream file changed | u3:18, u3:21 |
| 3.14 | GraphSwitch forwarding: host port → spray or next hop, fabric port → next hops; hash of flow id, entropy, salt | u3:41–51 |
| 3.15 | Weighted pick: first link whose cumulative weight exceeds hash mod total; weights × 2^16 | u5:39–41 |
| 3.16 | All-ones weights reproduce 42 validation runs and 32 transport runs exactly, event counts included | u5:61 |
| 3.17 | Validation graph: RNG n=32, d=8, p=4, h=2; 8-port fat tree; ToR permutation | u3:80 |
| 3.18 | 0 forwarding violations in 42 runs; single-entropy connections use one path | u3:93–94 |
| 3.19 | RNG spray busiest link −0.7% to +1.1% of ECMP fluid | u3:95 |
| 3.20 | Fat tree +3.3% vs 3% tolerance (ties bias the max); RNG single-1 busiest-flow link 86% (−15% vs ±10%) | u3:96–97, u3:103–104 |
| 3.21 | 100 Gb/s, MTU 4,096, 1 µs per hop, 1-BDP queues, NSCC | u4:56 |
| 3.22 | Modes: single-N, flowlet 10 µs, oblivious 32,768 entropies, REPS 256 | u4:58–63 |
| 3.23 | T / t_nic; permutation = 1 / slowest pair rate; seeds 1–3; LP, ECMP and path max-min references | u4:65–72, u4:88; u5:17 |
| 3.24 | Table 1 designs: 64-port 4K RNG 256 ToRs, 16 NICs, d 48, p 4, h 2, tree 320 | u2:29; `results/p3u2-collectives/20261208T052419Z-eb6b6ec/config.yaml` (`rng.h: 2`) |
| 3.25 | Table 1 dense and sparse designs | u4:32–33 |
| 3.26 | Table 1 weighted design: 232 ToRs, 17–18 NICs, d 46, p 46, h 4, tree 320 | u5:76 |
| 3.27 | Decision rule committed to an audit log before each full run | u1:26 (`.audit/p3u1.tsv`), u2:55 (b9b05b3), u4:16 (ea6feed), u5:17 (9b522b2) |

## 4 Reproducing RNG

| # | Claim | Source |
|---|---|---|
| 4.1 | 107 of 113 criteria passed | P1:5 |
| 4.2 | Fig 7 p=2: paper 0.00/0.06/0.19/1.00, ours 0.001/0.064/0.192/1.000 | P1:57 |
| 4.3 | Fig 7 p=16 within 3 hops: paper 0.925 (pixel read), ours 0.938; ShuffleBox 0.9253, configuration model 0.9256 | P1:58 |
| 4.4 | Share within 3 hops = (\|WP0\|+\|WP1\|)/(n−1), set by distinct neighbors; about 62 neighbors in the paper's graph (inference); ShuffleBox wiring chosen after measuring transpose 0.919 and xor 0.925 | P1:31, P1:49 |
| 4.5 | Fig 11 default point LP 3.274 vs text 3.25 | P1:60 |
| 4.6 | Model curves d/p/h max error 0.004/0.008/0.014; n panel: §7.3 model off by up to 0.136, footnote 7 approximation within 0.008 (inference that the panel plots the footnote) | P1:61–62 |
| 4.7 | LP curves max deviation n/d/p/h 0.093/0.070/0.056/0.100; h panel misses ±0.1 by 0.0001; LP runs 0.05 below readings on average | P1:63, P1:35 |
| 4.8 | Fig 12 Spraypoint median 59 vs 58.6; 8-shortest 4/5/5 vs 4.4/4.9/5.5; 64-shortest 16/17/18.7 vs 33.0/34.4/35.9 | P1:65–67 |
| 4.9 | 64-shortest: Yen concentrates first hops on about 17; uniform ties give 35 but break 8-shortest | P1:32 |
| 4.10 | App. F.3: 12/12 cells pass the one-sided criterion | P1:68 |
| 4.11 | 8-shortest entries per router at n=10K: about 320K (paper), 315,712 (ours) | P1:69 |
| 4.12 | Fig 13 matchings crossing at 960 ToRs: about 0.39 vs 0.343, 24-ToR pods; 96-ToR pods never cross; chosen after a diagnostic run | P1:34, P1:47, P1:74 |
| 4.13 | Fig 13 clique/hubs at 192 ToRs: 0.171/0.123 vs 0.351/0.205, about twice as late | P1:71–72 |
| 4.14 | Fig 14: 30 bars within 0.13 points, model arithmetic | P1:76; phase0/README.md:15 |
| 4.15 | Four of six 1:1 design points outside Figure 11's n range | P1:81 |
| 4.16 | Talk slide, matchings, 30% failed links: RNG 1.06, tree mean 1.15 | s2r:226–232 (table row 0.30) |
| 4.17 | Ours at 30%: RNG 1.067, tree 1.06 | P2:24 |
| 4.18 | Normalization (a)/(b) tied at 0.0958; rule order picked (a); clique flip seen in an exploratory run at the same time; under (b) RNG 0.06–0.07 below the slide | P2:28 |
| 4.19 | Tree r set by the worst pod's remaining uplinks in all 164 states; probability model fits within 0.009 at 8–9 ToRs per pod, not buildable at 960 ToRs, 128 ports, 3:1 (inference) | P2:31 |
| 4.20 | Default point ECMP r 11.68 = 3.57× LP; hottest link is a last hop, 3/4 of its load from adjacent pairs | P1:80 |
| 4.21 | Paper-scale matchings ECMP r 6.7–12.1× LP; fat tree LP = ECMP | P1:25, P1:80 |

## 5 Cost at 1:1

| # | Claim | Source |
|---|---|---|
| 5.1 | Search: servers spread evenly, d = min(P − max load, n − 1), h ∈ {2,4}, p ∈ {p_lo, d}, bisection, next smaller confirmed failing | u1:30–33, u1:55 |
| 5.2 | 418 LPs for the AI cases | u1:34 |
| 5.3 | Table 3 rows (tree switches, RNG ToRs, savings, bound) | u1:42–53 |
| 5.4 | Three-tier sizes: switches 20.0–27.5%, links 16.3–23.3%, ports 19.5–28.0%; two-tier sizes use more of all three | u1:42–53 (switches), u1:13 (links, ports), P3:34 |
| 5.5 | Rail needs 8–24 fewer ToRs at three-tier sizes; per-NIC vs per-server balancing | u1:56 |
| 5.6 | h=4 adds 0–5 points; h=2 only: 64-port 4K rail 248 ToRs (22.5%) | u1:57 |
| 5.7 | Bound Σ(2c_i − a_i) ≤ nd ⇒ n ≥ 3G/(P+1); 41.8/40.9/40.5% vs three-tier; 1/(P+1) vs two-tier (inference, derivation) | u1:32, u1:79 |
| 5.8 | H2 rule registered before the run; holds at 27.5%; could not fail given the bound | u1:14, u1:26; P3:23 |
| 5.9 | r = G·L/(n·d); L_eff 2.57–3.02 at three-tier sizes; saving (4−L)/5, 28.4% at L=2.58 vs measured 27.5% (inference + measurement) | u1:80 |
| 5.10 | Ratio (t+L)/(3t+2): 0.545 at t=3 (45%), 0.8 at t=1; tree oversubscribes above aggregation only (inference) | u1:82 |
| 5.11 | Fig 14 1:1 points by LP: 2,048 servers 1:1 (20.0%); 4,096 not 1:1 (r 1.036–1.143), 16.4% (h=4), 11.9% (h=2); 8,192 1:1 only at h=4, p=8 (8.4%), 2.8% at h=2; 20/11.9/2.8% at h=2 | u1:15, u1:67–69 |
| 5.12 | These points outside or at the edge of Figure 11's LP range; LP exceeds model by −1% to +12% | u1:72 |
| 5.13 | p = d = 25 at 8,192 servers: mean r 1.30, max 1.75; p = 8: 1.02; WP0 nodes take all neighbors into WP1 (inference) | u1:69, u1:73 |
| 5.14 | 131K servers at 128 ports: not 1:1 at h=2 (1.0135–1.0201); h=4 and larger points over budget | u1:75 |
| 5.15 | ECMP r 3.2–9.7 at three-tier sizes | u1:59 |
| 5.16 | 1:1 judged on 6 sampled permutations; pairwise max-flow check stronger | u1:86 |
| 5.17 | Worst matrix 8/7 = c/(c−1) at every p, h: adjacent pair with no common neighbor, other 23 neighbors in WP1 | u1:74 |
| 5.18 | Next smaller candidate missed by 0.0003–0.0019 in five cases | u1:87 |
