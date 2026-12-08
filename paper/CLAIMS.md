# Claims ledger

Every `refs.bib` entry was checked against its publisher, arXiv or project page on 2026-12-09. The sources are listed under "Bibliography" at the end of this file.

Every number and factual claim in `main.tex` and `sections/*.tex`, with its source. Paths are relative to the repository root. A line number points into the file as of main `16b6311`. A result key reads `results/<experiment>/<run>/result.json` → `result.<key path>`, with `[...]` selecting a list entry by its fields. Claims tagged "inference" are written as inferences in the text.

Abbreviations: `s2r` = `phase0/section2-revised.md`, `rw` = `phase0/related-work.md`, `P1` = `phase1/README.md`, `P2` = `phase2/README.md`, `P3` = `phase3/README.md`, `u0`–`u5` = `phase3/notes/u0.md`–`u5.md`, `sp` = `docs/routing/spraypoint.md`, `rft` = `docs/topologies/rail-fat-tree.md`.

## Abstract

The abstract repeats claims from sections 1, 2, 4, 5, 6, 7 and 8. Their sources are listed there. Wording that limits a claim:

| # | Claim | Source |
|---|---|---|
| A.1 | "the smallest RNG our search found that an LP judges non-blocking on six sampled permutations" | 5.1, 5.16 |
| A.2 | Saves only where the tree needs three tiers, more than P²/2 GPUs with P-port switches | 2.21, 5.3 |
| A.3 | "We infer that RNG's capacity figures assume the LP's split" (inference) | 1.6, 2.12, 4.20 |
| A.4 | Weights from the job's own matrix: 1.14 and 1.01 on the two collectives, at or below the tree; permutation 1.40; REPS 1.60, 1.62; one agnostic weighting tried, worse than even spray | 8.10, 8.11, 8.15, 8.18, 8.19 |

## 1 Introduction

| # | Claim | Source |
|---|---|---|
| 1.1 | RNG "is now the default datacenter network for most workloads at Amazon" | s2r:38 (paper abstract p.1) |
| 1.2 | RNG reports 9–45% fewer switches than a three-tier fat tree at equal oversubscription | s2r:59 (paper §1 p.2, §9.4 p.12) |
| 1.3 | The paper leaves large AI training to future work and says it may need rail-optimized fat trees | s2r:245 (paper §2 p.3) |
| 1.4 | The paper cites Meta's RoCE fabric and Alibaba HPN as evidence of oversubscription risk | s2r:257 (paper §1 p.1, §7.4 p.8) |
| 1.5 | Published AI fabrics attach NICs to rail switches or a two-tier fabric | rw:155 (R13 Meta, 2-stage Clos), rw:157 (R15 HPN, 2-tier dual-plane), rw:156 (R14 rail-only) |
| 1.6 | The LP chooses the split across Spraypoint paths (inference) | s2r:148–150 |
| 1.11 | Contribution 1 and abstract: matches RNG Figs 11 and 14, parts of Figs 7 and 12, Fig 13 only in direction | 4.22, 4.25 |
| 1.7 | Contribution numbers (27.5%, 41%, 134 of 1,038, 1.14, 1.01, 1.60, 1.62) | see 5.x, 6.x, 8.x below |
| 1.9 | RNG is the first random-graph fabric we know of in production at hyperscale (hedged; the survey found no other production deployment) | s2r:38; rw:72–80 |
| 1.8 | Every experiment reruns from a config with explicit seeds; decision rules committed before the full run | CLAUDE.md "Code rules"; u1:26, u2:55, u4:16, u5:17 |
| 1.10 | Code, configurations, seeds, result files and decision logs at github.com/restack/graph-fabric-lab | CLAUDE.md "Remote" (origin); decisions.tsv 2026-12-08T18:57:08Z (operator: prepare the repo for public release) |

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
| 2.8 | Two VRFs (virtual routing and forwarding instances), LPM (longest-prefix-match) and ECMP group tables, link-state protocol | s2r:129 |
| 2.9 | r = 1/λ, maximum concurrent flow | s2r:146–147 |
| 2.10 | Worst case over doubly stochastic matrices is a permutation (Namyar Thm 2.1, cited by RNG) | s2r:151 |
| 2.11 | LP takes hours per instance; Model 7.3; §7.4 design procedure | s2r:146; phase0/README.md:15; u0:62 |
| 2.12 | The paper does not say the LP chooses the split; even split needs no LP; Lemma G.2 assumes optimal flow (inference) | s2r:148–150 |
| 2.13 | Rail group P/2 servers on 8 leaves; P/2 down, P/2 up; 2 tiers when leaves ≤ P | rft:13–15 |
| 2.14 | 3G/P (2 tiers), 5G/P (3 tiers) switches | rft:17; u0:30 |
| 2.21 | Two tiers hold up to P²/2 GPUs: 2G/P leaves (8 per P/2 servers) ≤ P. 2,048 GPUs at 64 ports, 8,192 at 128; matches the tier column of Table 3 (derivation) | rft:13–15; u1:42–53 |
| 2.15 | Every switch permutation has LP r = ECMP r = 1 on the rail fat tree (measured) | rft:16; u0:50 |
| 2.16 | Rail-only removes the spine | rft:13 (R14); rw:156 |
| 2.17 | Meta: rack switches under a two-stage Clos; QP scaling and E-ECMP | rft:13 (R13 §3 p.5); rw:155 |
| 2.18 | UEC sprays by changing per-packet entropy | rw:159 (R17) |
| 2.19 | REPS (recycled entropy packet spraying, the reps2026 title) reuses entropies whose feedback showed little congestion | u4:63; u5:134; `paper/refs.bib` reps2026 |
| 2.20 | All packet runs use NSCC (network signal-based congestion control) | u4:56; u5:158; ue2025overview §3.3 (expansion) |

## 3 Method

| # | Claim | Source |
|---|---|---|
| 3.1 | Topology, Routing, Attachment data shapes | sp:57–67; rft:20–28; u0:85 |
| 3.2 | Generators: random regular (default), configuration model, ShuffleBox traces fiber paths | P1:92 (default graph decision); rng-shufflebox.md:30–40 |
| 3.3 | Open Spraypoint choices S1–S6 fixed as defaults with flags | sp:41–53; phase0/README.md:16 (D6) |
| 3.4 | Verifier checks levels and acyclic pointing graph | sp:70 |
| 3.5 | LP formulation: per-destination DAG flow, spray variables at the source only, conservation and capacity rows (arc capacity written u_a so that c stays the NIC count) | `src/rnglab/oversub.py`:1–15 |
| 3.6 | HiGHS; PDLP at tolerance 1e-5 for large LPs | P1:93 |
| 3.7 | r reported after scaling flow to capacity (r_feasible) | u1:25; oversub.py `LPResult.r_feasible` |
| 3.8 | ECMP split: 1/deg(s) per link at source, even over next-hop links; never below LP r | oversub.py:16–21 |
| 3.9 | GPU→switch rules: NVLink pairs removed, same-switch pairs count for NIC not fabric, busiest NIC at line rate | rft:30–34 |
| 3.10 | PXN (PCI × NVLink) assumption: inter-server traffic leaves on the receiver's rail | u2:40; rft:64 |
| 3.11 | per_rack and rail attachment definitions | rft:25–26 |
| 3.12 | 1:1 = some (p,h) with worst r ≤ 1+1e-4 over 3 graph seeds × 2 switch permutations; permutation among ToRs with equal NIC count | u1:24–25 |
| 3.13 | uet-htsim commit 65ea315, no upstream file changed | u3:18, u3:21 |
| 3.14 | GraphSwitch forwarding: host port → spray or next hop, fabric port → next hops; hash of flow id, entropy, salt | u3:41–51 |
| 3.15 | Weighted pick: first link whose cumulative weight exceeds hash mod total; weights × 2^16 | u5:39–41 |
| 3.16 | All-ones weights reproduce 74 earlier runs (42 validation, 32 transport) exactly, event counts included | u5:61 |
| 3.17 | Validation graph: RNG n=32, d=8, p=4, h=2; 8-port fat tree; ToR permutation | u3:80 |
| 3.18 | 0 forwarding violations in 42 runs; single-entropy connections use one path | u3:93–94 |
| 3.19 | RNG spray busiest link −0.7% to +1.1% of ECMP fluid | u3:95 |
| 3.20 | Fat tree +3.3% vs 3% tolerance (ties bias the max); RNG single-1 busiest-flow link 86% (−15% vs ±10%) | u3:96–97, u3:103–104 |
| 3.21 | 100 Gb/s, MTU 4,096, 1 µs per hop, queues of one bandwidth-delay product (BDP), NSCC | u4:56 |
| 3.30 | A QP here is one UEC connection with one entropy, standing for a RoCE queue pair | u4 §3.2 (single-N rows); u4 §3.1 (QP = connection) |
| 3.28 | UEC queues trim an overflowing packet to a 64-byte header | `third_party/uet-htsim/overlay/main_graph.cpp`:221–227 (`trim_size = 64`, COMPOSITE queue for `uec`; only the lossy RoCE branch sets `disable_trim`) |
| 3.29 | Trimming is optional in Ultra Ethernet (switches must support only ECMP and basic ECN) | ue2025overview §1 and §3 (arXiv 2508.08906 HTML, read 2026-12-09) |
| 3.22 | Modes: single-N, flowlet 10 µs, oblivious 32,768 entropies, REPS 256 | u4:58–63 |
| 3.23 | T / t_nic; permutation = 1 / slowest pair rate; seeds 1–3; LP, ECMP and path max-min references | u4:65–72, u4:88; u5:17 |
| 3.24 | Table 1 §6 designs: 64-port 1K (tree 48, 2 tiers; RNG 64 ToRs, 16 NICs, d 48, p 1, h 2), 64-port 4K (tree 320, 3 tiers; RNG 256, 16, d 48, p 4, h 2), 128-port 4K (tree 96, 2 tiers; RNG 128, 32, d 96, p 1, h 2); Figure 3 shows the 64-port 4K design | u2:27–29; `results/p3u2-collectives/20261208T052419Z-eb6b6ec/config.yaml` (`designs`, `rng.h: 2`, `figure_design: 64p-4096`) |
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
| 4.5 | Fig 11 default point (n=1000, d=64, p=4, h=2) LP 3.274 vs text 3.25 | P1:60; s2r:144 |
| 4.6 | Model curves d/p/h max error 0.004/0.008/0.014; n panel: §7.3 model off by up to 0.136, footnote 7 approximation within 0.008 (inference that the panel plots the footnote) | P1:61–62 |
| 4.7 | LP curves max deviation n/d/p/h 0.093/0.070/0.056/0.100; h panel misses ±0.1 by 0.0001; LP runs 0.05 below readings on average | P1:63, P1:35 |
| 4.8 | Fig 12 Spraypoint median 59 vs 58.6; 8-shortest 4/5/5 vs 4.4/4.9/5.5; 64-shortest 16/17/18.7 vs 33.0/34.4/35.9 | P1:65–67 |
| 4.9 | 64-shortest: Yen concentrates first hops on about 17; uniform ties give 35 but break 8-shortest | P1:32 |
| 4.10 | App. F.3: 12/12 cells reach table − 0.05 (one-sided criterion, because F.3 tabulates the RNG Lemma F.7 bound); on the default random regular graph 4 cells lie within ±0.05 and 8 lie higher by up to 0.42. P1:68 says 6 cells are more than 0.05 above; that count is the configuration-model column, recomputed from the u3 table | P1:68; `phase1/notes/u3.md`:42–55 (random_regular column); phase0/README.md:11 (D1 and the Lemma F.7 reason); decisions.tsv 2026-12-07T06:36:42Z |
| 4.11 | 8-shortest entries per router at n=10K: about 320K (paper), 315,712 (ours) | P1:69 |
| 4.12 | Fig 13 matchings crossing at 960 ToRs: about 0.39 vs 0.343, 24-ToR pods; 96-ToR pods never cross; chosen after a diagnostic run | P1:34, P1:47, P1:74 |
| 4.13 | Fig 13 clique/hubs at 192 ToRs: 0.171/0.123 vs 0.351/0.205, about twice as late | P1:71–72 |
| 4.14 | Fig 14: 30 bars within 0.13 points, model arithmetic | P1:76; phase0/README.md:15 |
| 4.15 | Four of six 1:1 design points outside Figure 11's n range | P1:81 |
| 4.16 | Talk slide, matchings, 30% failed links: RNG 1.06, tree mean 1.15 | s2r:234 (row 0.30, matchings columns) |
| 4.17 | Ours at 30%: RNG 1.067, tree 1.06 | P2:24 |
| 4.18 | Normalization (a)/(b) tied at 0.0958; rule order picked (a); clique flip seen in an exploratory run at the same time; under (b) RNG 0.06–0.07 below the slide | P2:28 |
| 4.19 | Tree r set by the worst pod's remaining uplinks in all 164 states; probability model fits within 0.009 at 8–9 ToRs per pod, not buildable at 960 ToRs, 128 ports, 3:1 (inference) | P2:31 |
| 4.20 | Default point ECMP r 11.68 = 3.57× LP; hottest link is a last hop, 3/4 of its load from adjacent pairs | P1:80 |
| 4.21 | Paper-scale matchings ECMP r 6.7–12.1× LP; fat tree LP = ECMP; every RNG advantage in the paper's simulations assumes the LP split (inference) | P1:25, P1:80; P1 "논문에 없는 발견" |
| 4.26 | RNG §8 production benchmark: multipath transport splits data over tens of flowlets, latency is one signal for picking a flowlet; 127 concurrent flows between random server pairs, throughput identical to a production fat tree with identical oversubscription; not tested here | phase0/paper-unknowns.md:350–351 (RNG §8, p.9–10) |
| 4.22 | Result column of Table 2: yes / part / dir. / no per row. Fig 7 p=16 is a recorded FAIL (0.013 off); Fig 11 LP h panel misses ±0.1 by 0.0001 (part); Fig 13 matchings at 960 ToRs uses a post-hoc pod size and tolerance (dir.); talk fat tree 1.06 vs 1.15 (no) | P1 "남은 차이" and 재현 표; P1 "결과를 본 뒤 정하거나 바꾼 기준"; P2:24 |
| 4.23 | Fig 13 matchings at 192 ToRs: no crossing (direction reversed) | P1:22, P1 재현 표 row "matchings 교차 f, 축소 규모" |
| 4.24 | RNG Fig 13 f = active fraction of ToRs in the pattern; fat tree lighter below the crossing | s2r:160–166; RNG §9.3 p.11 (`sources/rng-2604.15261v3.txt`:1215, 1277) |
| 4.25 | Summary: RNG Figs 11 and 14 match, Figs 7 and 12 in part, Fig 13 only in direction | Table 2 Result column (4.22) |

## 5 Cost at 1:1

| # | Claim | Source |
|---|---|---|
| 5.1 | Search: servers spread evenly, d = min(P − max load, n − 1), h ∈ {2,4}, p ∈ {p_lo, d}, bisection, next smaller confirmed failing | u1:30–33, u1:55 |
| 5.2 | 418 LPs for the AI cases | u1:34 |
| 5.3 | Table 3 rows (tree switches, RNG ToRs, savings, bound) for 1,024, 4,096 and 16,384 GPUs; every cell is in the cited table | u1:42–53 |
| 5.4 | Three-tier sizes: switches 20.0–27.5%, links 16.3–23.3%, ports 19.5–28.0%; two-tier sizes use more of all three | u1:42–53 (switches), u1:13 (links, ports), P3:34 |
| 5.5 | Rail needs 8–24 fewer ToRs at three-tier sizes; per-NIC vs per-server balancing | u1:56 |
| 5.6 | h=4 adds 0–5 points of saving at three-tier sizes | u1:57 |
| 5.7 | Bound Σ(2c_i − a_i) ≤ nd ⇒ n ≥ 3G/(P+1); 41.8/40.9/40.5% vs three-tier; 1/(P+1) vs two-tier (inference, derivation) | u1:32, u1:79 |
| 5.8 | H2 rule registered before the run; holds at 27.5%; could not fail given the bound | u1:14, u1:26; P3:23 |
| 5.9 | r = G·L/(n·d); L_eff 2.57–3.02 at three-tier sizes; saving (4−L)/5, 28.4% at L=2.58 vs measured 27.5% (inference + measurement) | u1:80 |
| 5.10 | Ratio (τ+L)/(3τ+2) with cL/d = τ: 0.545 at τ=3 (45%), 0.8 at τ=1; tree oversubscribes above aggregation only (inference). Written τ so that t stays the destination | u1:82 |
| 5.11 | Fig 14 1:1 points by LP: 2,048 servers 1:1 (20.0%); 4,096 not 1:1 (r 1.036–1.143), 16.4% (h=4), 11.9% (h=2); 8,192 1:1 only at h=4, p=8 (8.4%), 2.8% at h=2; 20/11.9/2.8% at h=2 | u1:15, u1:67–69 |
| 5.12 | These points outside or at the edge of Figure 11's LP range; LP exceeds model by −1% to +12% | u1:72 |
| 5.13 | p = d = 25 at 8,192 servers: mean r 1.30, max 1.75; p = 8: 1.02; WP0 nodes take all neighbors into WP1 (inference) | u1:69, u1:73 |
| 5.14 | 131K servers at 128 ports: not 1:1 at h=2 (1.0135–1.0201); h=4 and larger points over the LP budget | u1:75 |
| 5.15 | ECMP r 3.2–9.7 at three-tier sizes | u1:59 |
| 5.16 | 1:1 judged on 6 sampled permutations; pairwise max-flow check stronger | u1:86 |
| 5.19 | Search tried p ∈ {smallest p Model 7.3 accepts, d} and h ∈ {2,4}; answers are the smallest the search found | u1:30–33 |
| 5.20 | Whether the RNG saves depends on GPU count relative to radix (three tiers above P²/2) | 2.21 |
| 5.17 | Worst matrix 8/7 = c/(c−1) at every p, h: adjacent pair with no common neighbor, other 23 neighbors in WP1; c = 8 single-NIC servers per ToR (32-port RNG Fig 14 setting) | u1:74 |
| 5.18 | Next smaller candidate missed by 0.0003–0.0019 in five cases | u1:87 |

## 6 Collectives under LP and ECMP

| # | Claim | Source |
|---|---|---|
| 6.1 | Paper patterns: clique, hubs, matchings over random active ToRs | s2r:160–166 |
| 6.2 | Collectives: ring one channel per rail; MoE all-to-all groups 8, 64, 256 consecutive ranks, uniform, plus Zipf 0.5 skew for groups 64 and 256; PS one shard server per 8 | u2:37–39; `results/p3u2-collectives/20261208T052419Z-eb6b6ec/config.yaml`:21–28 |
| 6.3 | f from 1/32 to 1; contiguous, random (host order), shuffled (random order) | u2:44–49 |
| 6.4 | Three designs where both fabrics are 1:1 and LPs fit the budget; RNG at Model 7.3 size; 64-port 4K RNG 20% fewer switches | u2:24–33 |
| 6.5 | H1 statement | docs/research-brief.md:133 |
| 6.6 | H1 rule: 0.95 margins at smallest f and f=1, non-overlapping seed ranges | u2:58 |
| 6.7 | H1 holds in 19 of 126 (LP), all per_rack; all 19 have both r ≤ 1 at f=1 | u2:4, u2:13–14; P3:44 |
| 6.8 | Rail fat tree r ≤ 1 for every collective (max 1.00001) | u2:14 |
| 6.9 | 15 of 19 shuffled; shuffled added after a pilot showed random = contiguous; a second exploration before registration showed H1 only under shuffled; not independent | P3:47; u2:45 |
| 6.10 | 64-port 1K was the pilot; the two 4K designs are the independent tests | u2:55 |
| 6.11 | per_rack: 8 NICs on one ToR with 48 links; tree spreads them over 8 leaves | u2:16 |
| 6.12 | Host order with PXN: tree r 0.00–0.03 at f=1, per_rack RNG 0.46–0.65 (64-port 4K) | u2:15 |
| 6.13 | Rail-attached RNG lighter at every f in 17 of 18 shuffled cases; exception differs by 0.001 | u2:16 |
| 6.14 | ECMP: RNG 1.6–6.2× LP (median 2.8), r > 1 at 134 of 1,038 points (109 per_rack, 25 rail); tree LP = ECMP ≤ 1; H1 0/126 | u2:17 |
| 6.15 | Filled fabric: 43 of 110 flip; shuffled 25/29, random 18/38 (17/32 per_rack + 1/6 rail), contiguous 0/43 | u2:19, u2:105–110 |
| 6.16 | Patterns give tree r = 1.000 at every f, RNG 0.33–0.92, no crossing | u2:20, u2:118–119 |
| 6.17 | Pattern minus collective for the tree: +0.50–0.68 for ring and uniform all-to-all under shuffled placement ("shuffled 균등"), +0.74–1.00 under contiguous or random ("호스트 순서"); shuffled ring and uniform all-to-all cross at 0.24–0.43 | u2:20, u2:120–121 |
| 6.18 | Patterns send all NIC traffic out of the leaf; collectives keep much inside | u2:118, u2:120 |

## 7 Transport

| # | Claim | Source |
|---|---|---|
| 7.1 | 1,024 GPUs to keep cost down; 4K costs about 4× | u4:35 |
| 7.2 | Sparse RNG 128 vs tree 160; nics/d, d/n and permutation LP r (0.919) match the 64-port 4K RNG of P3-U0 | u4:33, u4:35 |
| 7.3 | Dense: short paths, RNG 64 vs tree 48 | u4:32, u4:35 |
| 7.4 | RNG per_rack, tree rail | u4:36 |
| 7.5 | Ring 100 MB, 25 MB per edge; all-to-all 16 MB per GPU; combine at GPU e starts when dispatch into e has been sent; long-lived permutation | u4:46–50 |
| 7.6 | All workloads LP r ≤ 1, LP predicts t_nic | u4:14, u4:69 |
| 7.7 | Table 4 values (every cell) | P3:62–68; `results/p3u4-transport/20261208T052445Z-c4f3b90/result.json` → `result.summary[design,fabric,workload,mode].completion.t_over_nic.mean` |
| 7.8 | QP 1: both 2–6× NIC bound; RNG/tree 1.12–1.21 | P3:70 |
| 7.9 | Ring: hash puts 5–6 connections on one link | u4:157 |
| 7.10 | Tree under spray 1.01–1.12 (abstract and contribution 4: "within 12% of its NIC bound"); RNG oblivious near ECMP (2.75 vs 2.92, 1.83 vs 1.76); ratio 1.22–2.45 under oblivious | u4:158 |
| 7.11 | Mechanism: even split vs uneven LP shares (inference) | P3:71 |
| 7.12 | Sparse ring max/mean link load: RNG oblivious 2.68, tree 1.25–1.28 | P3:71 |
| 7.13 | REPS 2.12 on sparse ring closes 41% toward LP; 1.08 on dense all-to-all | u4:159, u4:171 |
| 7.21 | Oblivious RNG below its ECMP even split in 3 of 4 Table 4 cells (sparse ring 2.75 < 2.92, dense ring 1.29 < 1.56, dense a2a 1.24 < 1.41; sparse a2a 1.83 > 1.76); heading "Adaptive modes go furthest below the even split" | u4 §4.2 tables; Table 4 (7.7) |
| 7.14 | Flowlet sparse all-to-all 1.54 vs tree 1.58; ring at single-path level, long connections rarely pause | u4:159 |
| 7.15 | QP 16 closes 76–84% (ring), 34–43% (all-to-all) of the single-path gap T(RNG, 1 QP) − B(RNG), B = best of flowlet, oblivious, REPS | u4:160; u4:19 (rule (c)) |
| 7.22 | Fig 4 also shows 4 QPs: between 1 and 16 QPs in every collective cell except tree dense all-to-all (1.54 vs 1.58) | u4 §4.2 tables (single-4 rows) |
| 7.23 | Permutation panels (1 / slowest rate): one QP 49–116 on both fabrics, slowest pair at most 11% of its max-min rate (single-1 slowest / max-min: 0.011/0.189, 0.021/0.200, 0.010/0.162, 0.009/0.178; NSCC starving multi-bottleneck flows, attribution); tree spray 1.13–1.16; sparse RNG oblivious 8.3, REPS 4.1, 16 QPs 1.70; fast QPs send more while slow ones stall (inference) | `results/p3u4-transport/20261208T052445Z-c4f3b90/result.json` → `result.summary[workload=permutation].completion.t_over_nic.mean`; u4 §4.6 |
| 7.24 | Fig 4 caption: dashed lines are each fabric's ECMP even-split bound; the tree's equals the LP bound 1 | u4 §4.2 (tree t_ecmp / t_nic = 1.00 in every cell) |
| 7.25 | Fig 5 y axis extends to 1.4 × the largest seed maximum (agnostic permutation 51.7), so the 51.4 bar and its range are inside the axes | `paper/scripts/figures.py` `weighted()`; u5 §6 permutation table |
| 7.16 | H3 statement and rule (a)(b)(c); REJECTED: (a) 1.21 and 1.14; sparse ring seed range 1.07–1.38; would be MIXED | u4:14–22, u4:164–171; P3:56 |
| 7.17 | Single path is UEC with one entropy, not RoCE/DCQCN | P3:56 |
| 7.18 | Ring within 1–2% (max 8%) of max-min; coupling changes nothing in 72 ring runs | u4:182 |
| 7.19 | NSCC adds 20–37% on all-to-all single/flowlet; spray 0.98–1.01 | u4:179–183 |
| 7.20 | RNG spray runs 5–19% faster than path bound; trimming makes oblivious spray partly load-adaptive and explains both this and 7.21 (inference) | u4:184; P3:71 |

## 8 Weighted splitting

| # | Claim | Source |
|---|---|---|
| 8.1 | Design: 64-port, 4,096 GPUs, rail, 232 ToRs, d=46, p=46, h=4; 27.5% fewer than tree 320; full size, no stand-in | u5:76–78 |
| 8.2 | Spray and pointing weights from LP flows; single-sink DAG argument gives exact realization in the fluid model (inference) | u5:30–35 |
| 8.3 | Fluid check within relative 5e-16 | u5:35 |
| 8.4 | Small-graph realized L1 0.96–1.09%, same level as even spray vs ECMP | u5:67–72 |
| 8.5 | Oracle: LP of the simulated matrix; one matrix per workload in every phase | u5:52 |
| 8.6 | Agnostic: uniform switch all-to-all LP per graph seed | u5:53 |
| 8.7 | Weighted modes use per-packet spray, 32,768 entropies | u5:47 |
| 8.8 | Rule W/R/N, tree correction, verdict thresholds | u5:19–24 |
| 8.9 | Tree best spray 1.157, 1.105, 1.148 | u5:141 |
| 8.10 | Table 5 values (every cell) | P3:86–88; u5:99–129; `results/p3u5-weighted/20261208T130616Z-dcb2f25/result.json` → `result.summary[fabric,workload,mode].completion.t_over_nic.mean` (checked) |
| 8.11 | Verdict WEIGHTS NEEDED; oracle/tree 0.98, 0.92; REPS/tree 1.38, 1.47 | u5:143–149 |
| 8.12 | Oracle realized link loads within 1.0–1.1% of LP | u5:131 |
| 8.13 | RNG LP r 0.70, 0.68 (about 30% headroom); tree 0.97–1.00 | u5:137, u5:82–85 |
| 8.14 | Raw-time reading same verdict; ring oracle 1.14 [1.12, 1.15] at threshold | u5:149 |
| 8.15 | Permutation: oracle 1.40, REPS 3.77, tree 1.15–1.16; oracle max-min 1.03; mean pair 0.898, slowest 0.712; tree spray 1.06–1.14× max-min | u5:125–133, u5:147 |
| 8.16 | Spray hops 2.69–2.79; oracle 1.77–1.84 (collectives), 2.56 (permutation); ECMP r 2.1–2.8× LP | u5:132 |
| 8.17 | REPS path max-min below ECMP (1.38 vs 1.58 on ring); LP link difference 22–52% | u5:134 |
| 8.18 | Agnostic slower than oblivious everywhere; static fluid 4.84, 2.35, 18.0; demand 1/231 of a NIC; 18 NICs on a direct link | u5:55, u5:135 |
| 8.19 | Only one agnostic weighting tested | u5:156 |
| 8.20 | LP per matrix 10–82 s with PDLP | u5:155 |
| 8.21 | Ring and MoE all-to-all fix matrices at job start; changing matrices need new weights | u5:155 |
| 8.22 | Conflict with RNG's distributed routing, which the paper presents as a strength (inference) | P3:96; s2r:129 |
| 8.23 | The design has p = d because Model 7.3 accepted no smaller p at 232 ToRs (best model ratio 1.0166 > 1), so the search tried only p = d there; §5 found p = d worst at RNG Fig 14's 8,192-server point | `results/p3u1-ai-search/20261208T043159Z-55b1f9e/result.json` → `result.cases[ports=64,endpoints=4096,placement=rail,hs=[2,4]]` (`candidates[n=232].model_best`, `trail[step=screen,n=232].routings` all `p_rule: d`); u1:31 (p_lo falls back to d); 5.13 |
| 8.24 | P3-U6 (small-p weighted split) is a follow-up; its results are TODO markers in §8 and §9 | decisions.tsv 2026-12-08T18:57:08Z (operator: run the smallest-p design weighted-split simulation) |
| 8.25 | Weighted spray needs a group per destination: up to n − 1 = 231 spray groups of d = 46 links and 231 pointing groups of up to h = 4 next hops per ToR; plain Spraypoint sprays over one group of all neighbors (derivation) | u5 §2.2 (`spray` lines per (t, s), `point` lines per (t, u)); s2r:129 (VRF and ECMP groups); 3.1 (up to h next hops) |
| 8.26 | Weights stored as integers of 2^16 levels; coarser weights not tested | u5 §2.2 (ratio × 2^16); u5 §4.2 (integer weights fluid L1 ≈ 1e-5) |
| 8.27 | Spray weights per (source, destination ToR), pointing per (switch, destination ToR); rail ToR serves NICs of 17–18 servers; one job on the whole fabric | u5 §2.2; u5:76; 3.11 (rail: NIC i on switch i of a group of 8) |
| 8.28 | Tree correction (read RNG/tree ratios when the tree's better spray mode exceeds 1.10) registered with the rule before the run | u5:19–24; `.audit/p3u5.tsv`, commit 9b522b2 |
| 8.29 | Realized link loads within about 1% of LP in packet simulation | 8.12 |

## 9 Discussion and limitations

| # | Claim | Source |
|---|---|---|
| 9.1 | Packet runs at 1,024 and 4,096 GPUs, three seeds | u4:237; u5:160 |
| 9.2 | Sparse stand-in h=2, ECMP gap 2.86 on permutation vs cost-saving designs mostly h=4, ECMP 3.2–9.7; losses could be larger (inference) | P3:126 |
| 9.3 | NSCC only; DCQCN memory leak; upstream example 4 GB in 57 s, 13 of 128 flows | u3:159; P3:127 |
| 9.4 | Oracle residual 14% ring, 40% permutation; tree 10–17%; attributed to NSCC (inference) because max-min on each run's paths is 1.00–1.08 (oracle 1.00, 1.00, 1.03; tree spray 1.03–1.08) | u5:158; u5 §6 tables ("경로 max-min" column) |
| 9.5 | Untested: hose-model LP, measured-load weights, REPS over weights | u5:156–157 |
| 9.15 | One weighted design, p = d by the search rule; small-p follow-up pending (TODO) | 8.23, 8.24 |
| 9.14 | Untested: RNG §8's flowlet transport (tens of flowlets, latency as a signal; parity on 127 flows); our flowlet mode redraws entropy after a 10 µs idle gap | 4.26; u4 §3.2 table (flowlet row) |
| 9.6 | PFC: 232 of 256 flows (validation RNG); 215, 48, 4 of 1,024 pairs (sparse permutation); tree none; buffer-dependency cycle reading (inference) | u3:157; u4:224–229; P3:102 |
| 9.7 | ShuffleBox and trunk failures ≈ random links (+0.2 points at most); tree aggregation and spine +20.6–382.6 points | P2:33; P2 table rows 60–72 |
| 9.8 | Panel failure: 96 live ToRs lose all links, 19.3% of live demand isolated; fat-tree pod 4.9% | P2:35 |
| 9.9 | AI job across rooms could stop (inference) | P2:144 |
| 9.10 | ECMP: RNG 20.25 with no failures vs tree 13.19 at 30% | P2:37 |
| 9.11 | All-to-all 32 → 16 MB after two probes | u4:24; P3:121 |
| 9.12 | Tree LP check relative → absolute 1e-4 after failing at 1.4e-4 | u2:126 |
| 9.13 | Two measurement bugs fixed after first validation run, tolerances unchanged | u3:89, u3:106–111 |

## 10 Related work

| # | Claim | Source |
|---|---|---|
| 10.1 | Jellyfish: more servers than fat tree with same equipment; 55% of links on ≤ 2 paths under 8-way ECMP; k-shortest + MPTCP | rw:142; rw:37 |
| 10.2 | Xpander deterministic expanders | rw:143 |
| 10.3 | Kassing: full-bandwidth fat-tree performance at 2/3 cost; HYB = ECMP for first 100 KB then flowlet VLB | rw:144 |
| 10.4 | Harsh: gains only when oversubscribed | rw:145 |
| 10.5 | Spineless and Starfish: standard hardware and protocols | rw:146–147 |
| 10.6 | Namyar: uni-regular can't reach full throughput beyond some scale even with full bisection, at 10K–15K servers | rw:148 |
| 10.7 | TopoOpt: degree-4 expander of 128 servers, cheapest and slowest on six models, except ResNet50 at ≥ 100 Gb/s | rw:133 |
| 10.8 | ACOS, MoX: 16–64 GPU direct-connect random expanders, MoE all-to-all | rw:134–135 |
| 10.9 | MoX: min-hop 42–96% slower, MoX routing within 0.5–7%; MoX routing = token-level multicast trees plus offline-computed link weights, so the gain does not isolate the weights | rw:135 |
| 10.10 | MoSE: nodes are groups such as racks or GPU islands; 1,024 groups, OCS modes, flow-level, one shortest path | rw:136 |
| 10.11 | Zhao: collective schedules on degree-bounded direct-connect | rw:160 |
| 10.12 | Apart from MoSE (groups can be racks), none puts ToRs in a random graph; none compares to a rail fat tree at equal GPUs or varies transport, as far as the survey searched | rw:27–30, rw:72–74, rw:136 |
| 10.13 | Meta: path pinning replaced ECMP in the early years (§4.1); E-ECMP with QP scaling, AllReduce up to 40% faster (§4.2); centralized TE (§4.3); E-ECMP is primary for DC-scale deployments and TE for most ranking clusters (§4.4.3). rw:155 lists the four as a sequence ending in TE, which the paper does not state, so the text no longer orders TE after E-ECMP | rw:155; Meta paper §4.1–4.4 pp. 5–7, PDF engineering.fb.com/wp-content/uploads/2024/08/sigcomm24-final246.pdf (read 2026-12-09) |
| 10.14 | HPN: dual-plane to avoid hash polarization | rw:157 |
| 10.15 | Rail-only: 38–77% lower network cost | rw:156 |
| 10.16 | Cohen et al.: periodically globally optimized paths | rw:161 |
| 10.17 | UEC packet spraying | rw:159 |
| 10.18 | IETF draft JCT ratio vs roofline | rw:163 |

## 11 Conclusion

Restates claims 2.21, 5.4, 5.7, 5.16, 8.11 and 8.15. No new numbers.

## Front matter, availability and acknowledgements

| # | Claim | Source |
|---|---|---|
| F.1 | Title "Can a Flat Random-Graph Datacenter Fabric Carry AI Training Traffic?" | decisions.tsv 2026-12-08T18:57:08Z (operator) |
| F.2 | Contact email yngpil.yoon@gmail.com | operator decision ("personal Gmail"), decisions.tsv 2026-12-08T18:57:08Z |
| F.3 | Repository holds rnglab and tests, the uet-htsim overlay and `third_party/uet-htsim/build.sh` (fetches the pinned commit), one config per experiment with seeds | `src/rnglab/`, `tests/`, `third_party/uet-htsim/`, `experiments/*.yaml` |
| F.4 | Each run keeps config, log and result file; raw simulator traces not kept | `.gitignore` "Run outputs" block (keeps `config.yaml`, `run.log`, `result.json`, figures) |
| F.5 | Decision logs record each rule with its registering commit and each post-hoc change | `decisions.tsv`; `.audit/*.tsv` |
| F.6 | Third-party copies (RNG paper, press text, talk recording) not included in the public repository | docs/status.md:12 (operator, 2026-12-07: strip `sources/` from history before release); decisions.tsv 2026-12-08T18:57:08Z |
| F.7 | Acknowledgements: Claude via Claude Code helped implement, run and draft; the author designed, checked and is responsible | decisions.tsv 2026-12-08T18:57:08Z (operator: specific AI-assistance paragraph) |

## Bibliography

Checked on 2026-12-09. "Crossref" is `api.crossref.org/works/<doi>`, which returns the publisher's record. "arXiv" is the arXiv API record (`export.arxiv.org/api/query?id_list=<id>`). "USENIX" is the paper's page on usenix.org, its `citation_*` meta tags and author line. DBLP's search API returned HTTP 202 with no body, so no entry relies on DBLP.

| Key | Verified fields | Source |
|---|---|---|
| rng2026 | 11 authors, title, v3 of 21 May 2026, cs.NI | arXiv 2604.15261 |
| rngtalk2026 | title, speaker, NANOG channel, posted 30 Oct 2026 | YouTube page and oEmbed for `AVKZmklWsAQ`; "NANOG 98, Miami, Oct 2026" from the title slide (`phase0/talk-and-press.md`:21), since nanog.org returns 403 |
| rngblog2026 | authors, title, 28 May 2026 | amazon.science post, JSON-LD `author` and `datePublished`. Listed in `refs.bib` but cited nowhere, so it does not print |
| jellyfish2012 | authors, NSDI 12, pp. 225–238 | USENIX nsdi12/technical-sessions/presentation/singla |
| xpander2016 | authors, CoNEXT '16, pp. 205–219 | Crossref 10.1145/2999572.2999580 |
| kassing2017 | authors, SIGCOMM '17, pp. 281–294 | Crossref 10.1145/3098822.3098836 |
| harsh2018 | authors, cs.NI | arXiv 1811.00212. No venue found |
| spineless2020 | authors, HotNets '20, pp. 67–73 | Crossref 10.1145/3422604.3425945 |
| starfish2026 | five authors, NSDI 26, pp. 1571–1589 | USENIX nsdi26/presentation/zhou-starfish. The meta tags list four authors; the page's author line adds Brighten Godfrey, written as shown there |
| namyar2021 | authors, SIGCOMM '21, pp. 349–369 | Crossref 10.1145/3452296.3472913 |
| topoopt2023 | authors, NSDI 23, pp. 739–767 | USENIX nsdi23/presentation/wang-weiyang |
| acos2026 | authors, cs.NI | arXiv 2602.17449 |
| mox2026 | authors, cs.NI | arXiv 2607.20220 |
| mose2026 | authors, cs.NI | arXiv 2609.39138 |
| meta2024 | 14 authors, SIGCOMM '24, pp. 57–70 | Crossref 10.1145/3651890.3672233 |
| hpn2024 | 18 authors, SIGCOMM '24, pp. 691–706 | Crossref 10.1145/3651890.3672265 |
| railonly2024 | authors, HOTI 2024, pp. 1–10 | Crossref 10.1109/hoti63208.2024.00013 (also arXiv 2307.12169) |
| zhao2025 | authors, NSDI 25, pp. 705–737 | USENIX nsdi25/presentation/zhao-liangyu |
| cohen2025routing | authors | PDF of arXiv 2503.05324v1. The arXiv API merges two names ("Jose Yallouz Michael Schapira"); the PDF lists them separately |
| uec2025 | title, version 1.0, 11 June 2025, PDF URL | ultraethernet.org/specification-history ("1.0, June 11, 2025, Initial public release") and the PDF's title page. NSCC is §3.6.13 of this version |
| ue2025overview (added) | 16 authors, cs.NI; describes NSCC in §3.3.1 | arXiv 2508.08906 and its HTML full text |
| reps2026 (added) | 10 authors, EuroSys '26, pp. 225–246 | Crossref 10.1145/3767295.3769320; arXiv 2407.21625 journal_ref agrees |
| uethtsim | repository, commit 65ea315 dated 11 Feb 2026 | GitHub API `repos/ultraethernet/uet-htsim/commits/65ea315b…`. Its README names no paper for htsim itself, so htsim has no separate entry |
| highs2018 (added) | authors, Math. Prog. Comp. 10(1), pp. 119–142, 2018 | Crossref 10.1007/s12532-017-0130-5; HiGHS docs name this article as the one to cite. "Qi" from highs.dev ("developed by Qi Huangfu"); Hall stays "J. A. J.", as the publisher prints it |
| pdlp2021 (added) | 7 authors, NeurIPS 34, pp. 20243–20257 | proceedings.neurips.cc abstract page meta tags; arXiv 2106.04756 |
| cupdlpc2023 (added) | 9 authors, math.OC | arXiv 2312.14832. HiGHS docs (ergo-code.github.io/HiGHS/dev/solvers): option `solver = "pdlp"` runs cuPDLP-C, and the installed highspy 1.16.1 lists the same option values |
| ietfbench2026 | authors, -01 dated 21 April 2026 | IETF datatracker page and bibtex for -01, and the -01 text header. The draft has since been replaced by draft-calabria-bpm-ai-fabric-training-bench |

Not verified, so left out: the NANOG 98 talk date within October (nanog.org blocked); publisher addresses, which `ACM-Reference-Format` warns about for 13 proceedings entries; a venue for harsh2018, acos2026, mox2026, mose2026, cohen2025routing, ue2025overview and cupdlpc2023, which have arXiv records only.

## P3-U6 (smallest-p weighted split), added 2026-12-09

| Claim | Section | Source |
|---|---|---|
| Smallest 1:1 p is 4 (worst LP r 0.991); p = 3 fails at 1.007; same 232 ToRs, d = 46, h = 4 | §8 | phase3/notes/u6.md; scripts/gate_units/p3u6.py P0 |
| n/2d^2 = 0.055, one waypoint level; p changes pointing for about 8 of 231 nodes per destination | §8 | .audit/p3u6.tsv 2026-12-08T19:02:52Z explain row; phase3/notes/u6.md |
| Oracle/tree 0.99, 0.92, 1.23; REPS/tree 1.33, 1.46, 3.23 (p = d: 0.98, 0.92, 1.22; 1.38, 1.47, 3.28) | §8 | phase3/notes/u6.md result table |
| Permutation even spray 7.27 to 5.12, traced to the slowest pair; mean rate, max-min and split r unchanged | §8 | phase3/notes/u6.md |
| Verdict WEIGHTS NEEDED unchanged; ring REPS/tree 1.33 is the closest cell to 1.30; 13 of 15 RNG cells within 5%, exceptions permutation oblivious (0.704) and agnostic (58.7 vs 51.4) | §8, §9 | scripts/gate_units/p3u6.py rule rows |
