# Claims ledger

Paths are relative to the repository root. U0 through U22g refer to the numbered files in `phase3/notes/` (for example, U7:63–68 means lines 63–68 of `phase3/notes/u7.md`). P1, P2 and P3 refer to the respective phase README files. `s2r` is `phase0/section2-revised.md`, `rw` is `phase0/related-work.md`, and `sp` is `docs/routing/spraypoint.md`. Result paths below are fields of the stored `result.json`. Table rows cite the source for every cell, including denominators and reference fabrics.

## Abstract, introduction and conclusion

| Claim | Evidence |
|---|---|
| Amazon deployment, direct ToR graph, passive shuffle, distributed routing, 9–45% reported saving and training as future work | RNG abstract, §§1, 2, 5, 9.4; s2r:35–38,59,84–86,128–129,245. Priority at hyperscale is the author's qualified literature assessment, rw:72–80. |
| More than a decade of expander research | Jellyfish (2012), Xpander (2016), Kassing (2017), Namyar (2021); bibliography and §10 below. |
| Even split serves intact connected Clos planes. An all-rail RNG connects different rails. Routing must approach an optimized split to obtain the measured performance | U0:36–55; U2:13–18; U7:29–48; U5:131–151; U9:68–105,115–124. A conclusion about the tested routes and matrices. Finite hashes can collide (U4:157–159). |
| Per-rail crossover intervals, 15–30% savings against the ideal Clos, five overloaded designs and two enlarged designs | §5 rows below, U7:63–68,98–106; U8:15–19,132–159. The original cost sweep uses the ideal per-rail Clos. Table 10 and U8 §10 give the two post-hoc comparisons against wired layouts. |
| 4,096 GPUs, oblivious 1.95/1.75, oracle 1.14/1.01, controller requirements | U5:74–85,95–117,153–160; the packet reference is the all-rail tree. |
| 4,096 GPUs, ring and MoE times of 1.57–4.84 times the NIC reference with even spray, REPS or local weights, 1.14/1.01 with job-specific weights | U5:74–85 (oblivious 1.95/1.75, REPS 1.60/1.62, oracle 1.14/1.01) and U9 Part A (shortest 4.84/2.68, hose 1.82/1.57). |
| At 4,096 GPUs the tested weights that match the all-rail tree on both collectives derive from the target LP | §6 Table 5 and U15–U16 below. The separate, larger comparisons in Figure 5 use one plane of each fabric and include only even and oracle spray on the RNG. |
| §6.4 and design map, logical regular graphs at 100 Gb/s on one rail | U11 §§3–5. Group the 36 stored records by fabric, mode, workload and scale. Average completion.t_s / completion.t_nic_s across three seeds per group. The four mean values per mode span 1.0120–1.1325 for oracle RNG, 1.1755–1.4477 for even Clos and 1.7129–1.7719 for even RNG. The four Clos REPS means span 1.1671–1.3861 (U17 §§3–4). Figure 5 uses the common NIC reference. The text also averages same-seed RNG/Clos ratios, giving 0.70–0.96 and 1.21–1.50 (21–50% longer). Those two ranges use the even-spray Clos. Controller costs and the slowest of eight rails are excluded. |
| §6.3, design map and conclusion, weights for the job and for another placement | U15 §§12–18, U16 results §§3–8, §6.3 and Appendix C below. Compare mean paired times to even spray and to the present matrix's oracle separately. Statements about precision concern the two collective workloads at 4,096 GPUs. |
| §5.3, inconclusive test at 131,072 GPUs | U12 §§4, 9.1–9.3 and §5 below. This tests the single graph spanning all rails, independently of the two per-rail packet experiments. |
| Abstract, introduction and conclusion, a seven-channel wait over 1 ms at 1,024 GPUs | U13 §§1, 4–5 and §6.5 below. The sparse RNG permutation had LP r of 0.914–0.921 on seeds 1–3 (rounded, U4 records for roce-pfc, phases[0].lp_r). The cycle is from the first seed. The conclusion concerns one simulated clock interval. |
| 134/788 active RNG points (1,038 total), tree 0/314 active; exact fluid realization; worst modeled 1.11 versus 5.33 at 10% failed links, 232 RNG switches versus 192 in the per-rail Clos | U2:17; U5:30–35; U10:26–30,78–105. These failure results assume routing has converged. |
| Abstract, introduction, §8, §9 and conclusion, breakout and job-specific weights | Appendix D below, U20 H §§4–7 and U21 §§7–11. The 27.6% switch count is conditional on a finite fluid sample with 4×100 Gb/s ports. The 400 Gb/s packet results apply to one simulated rail. |
| Abstract, introduction, design map and conclusion, first-hop control and exact group widths | See §6.8 and Appendix E below. U21 §9 supplies the collective comparison. U22 covers the same 135 permutations as Appendix D. Proposition E.1 allows variable-length groups, equal slot probabilities and uniform splitting among parallel lanes. |
| Scope, release contents and decision history | §3 and Appendices A, C, D and E below. `experiments/*.yaml`, `results/`, `.audit/`, `decisions.tsv`. The original four axes and mixed-traffic question come from `phase3/PLAN.md` §8. U13 adds lossless transport and U14 adds bandwidth reservations. U15–U19 extend the tests of routing, reservation costs and simulator fidelity. |

## 2. Background

| Claim | Evidence |
|---|---|
| ToRs, ShuffleBox, panels and trunks; Figure 1 connectivity | s2r:35,84–86; `docs/topologies/rng-shufflebox.md`:14–18. Schematic uses one waypoint level and p=2. |
| Waypoint and ring membership, fanout p and h, first hop versus subsequent hops, shared tables, two forwarding instances | sp:15–36; s2r:120–129. The four-hop path follows sp:36 for an inner-ring first hop. |
| Maximum concurrent flow, reciprocal r, extreme permutation of a doubly stochastic matrix, Model 7.3, §7.4 | s2r:144–151; U0:60–64. Freedom to optimize the split is an inference from s2r:148–150 and RNG Appendix G. |
| Eight rails, NIC attachment, two/three-tier counts, all-rail threshold P²/2; rail alignment via PXN | `docs/topologies/rail-fat-tree.md`:13–17,25–34,64; U0:19–32; U2:37–44; rw:155–157. |
| Per-rail count and restricted permutation guarantee; eightfold threshold shift | U7:29–48; U8:23–44. U8:147–150 and `tier_crossover.clos` distinguish a one-switch rail from the explicit two-tier reference. |
| Flow hashing, QP scaling, flowlets, entropy, REPS, NSCC | rw:155,159; U3:155–161; U4:54–63; U5:43–48; UEC specification §3.6.13, Ultra Ethernet overview §3.3.1, REPS paper. |
| WCMP weights, SMORE controller and Meta deployment | WCMP and SMORE publisher records below; Meta §4.2–4.4.3 (see §10). |

## 3. Method

| Claim | Evidence |
|---|---|
| Software data structures, generators, default graph and verifier | sp:41–70; `docs/topologies/rng-shufflebox.md`:30–40; `docs/topologies/rail-fat-tree.md`:20–34; P1:92–93; U7:29–33. |
| LP objective, arc constraints, source-only spray, even-split maximum utilization and ordering | `src/rnglab/oversub.py` module equations, `lp`, `ecmp`; U5:30–35. Scaling a fixed feasible split gives the ECMP comparison. |
| Solver, 10⁻⁵ and 10⁻⁹ tolerances, twelve LPs, 1.9×10⁻⁷ solver difference and 10⁻⁴ bracket | P1:93; U1:24–25; U7:120–136; U7 gate C5. Capacity scaling alone does not certify conservation. |
| Demand normalization, attachment, exclusion of intrahost traffic, one job, synthetic ring aggregation, QPs, uniform packet MoE versus LP skew, 100/400 Gb/s | U2:37–49; U4:40–71,173–184; U9:126–149. Ring coupling check compares two fluid models. |
| Six-sample search, equal NIC classes, tolerance and larger crossover exception | U1:24–33; U7:50–69; U8:83–96,169–175. |
| Simulator pin, forwarding and entropy hash, weighted pick and validation | U3:13–21,39–51,80–104; U5:37–48,59–72. All 74 earlier runs match with unit weights. Of 42 validation runs none use a forbidden link. RNG spray error −0.7% to +1.1%. |
| Two missed checks at 2 ms and 12 follow-up runs at 8 ms | `results/p3u3-htsim-validation/20261215T025536Z-0cc585b/result.json` → result.records and result.followup. V3 uses peak_load/ecmp_r − 1, V4 uses hot_links[].ratio − 1 for every tied peak. Seeds 1–3 include +3.289% for fat-tree spray and −15.000% for single-path RNG (−12.767% at 8 ms). New seeds 4–6 have maximum absolute errors 1.68548% and 1.46194%. See `scripts/gate_units/p3u3.py` and `experiments/p3u3-htsim-validation.yaml`. |
| Packet parameters, 64-byte trim, optional trimming, 10 μs gap, 32,768/256 entropies, three seeds and time definitions | U4:54–72,86–89; U5:17,90–91; `third_party/uet-htsim/overlay/main_graph.cpp` (COMPOSITE queue and trim_size); Ultra Ethernet overview §§1,3. |
| Table 1, every design and parameter | U2:24–33 and `results/p3u2-collectives/20261208T052419Z-eb6b6ec/config.yaml` (three designs, h=2); U4:26–36 (dense/sparse); U5:74–85, U6:23–35 (weighted); U10:24–30 (failures). |
| RoCE replay with one lossless class and one path per connection | U13 §§1–2, U4 §5. The upstream uet-htsim commit 65ea315 uses a single class in `sim/eth_pause_packet.h`. See `third_party/uet-htsim/overlay/graph_topology.cpp` for virtual input accounting and `main_graph.cpp` for the window boundaries. |

### Upstream fat-tree comparison (§3.4)

| Claim | Evidence |
|---|---|
| Ten recorded rows at two upstream commits | U19 §§1.2–1.5, 2.1–2.2. `experiments/p3u19-reps-calibration.yaml` pins the validation spec, matrix and [recorded output](https://github.com/ultraethernet/uet-htsim/blob/26582774401d2679e13a1141b3aad652dff34b63/htsim/sim/datacenter/validate_outputs/validate_load_balancing_snd.out). `results/p3u19-reps-calibration/20261216T172615Z-fee828e/result.json` contains the 181 runs. Compare layers L0 and L1 to printed precision and check sender counters. |
| Four overlay comparisons, dispersion, uncertainty and independent RTT discrepancy | U19 §§1.6–1.7, 2.3–2.4, 3–5. Group L1b and L2 by mode for seeds 1–20, excluding the repeat. Use the maximum FCT per run. Divide the Welch interval for the difference by the observed upstream mean. The interval treats that denominator as fixed. Exact RTT equality failed by 1 ps in S2. C1–C4 passed separately. Flow vectors reside in local checkpoints. No hardware or production benchmark was calibrated. |

## 4. Reproduction and Appendix B

| Paper and table claims | Evidence |
|---|---|
| Figure-by-figure reproduction results | P1:5,39–49,53–76. Table 2 gives the qualitative summary and Table 11 gives the measurements. Appendix A distinguishes tolerances informed by pilot data. |
| Figure 7, p=2 CDF and p=16 three-hop share; 62 distinct neighbors inferred; two wiring choices, 0.9253/0.9256 | P1:31,49,57–58, sp:15–25. `scripts/gates.py` tests all seed extrema against 0.920 ± 0.015. The later 0.925 pixel reading is diagnostic. |
| Figure 11 default, model and LP errors by panel, mean bias, h tolerance miss; interpretation of n panel | P1:35,60–64. Secondary model selection is an inference from the smaller error. |
| Figure 12 cuts, quartiles, 17 versus 35 first hops and tie sensitivity; routing entries at 10K | P1:32,65–69. |
| Appendix F.3: 12 above the one-sided threshold, 4 within ±0.05, 8 above by up to 0.42 | `phase1/notes/u3.md`:42–55, random_regular column; `phase0/README.md`:11. |
| Figure 13, active fraction, crossings at 192 and 960, 24-ToR pod selected after diagnostics | s2r:160–166; P1:34,47,71–74. |
| Figure 14, 30 model bars within 0.13 percentage points, four of six outside range; Figure 14 LP checks at 2,048/4,096/8,192 servers, degree parity, p/h, savings and inferred cause | P1:76,81; U1:65–74. The −1% to +12% LP/model range excludes the 8,192-server p=d case. |
| Talk normalized r at 30%, alternate normalization and 164 states | s2r:234; P2:24–31. |
| ECMP/LP at default and for matchings, last-hop load; interpretation of RNG §9.1, supported by the 3.274 versus 3.25 match and RNG Lemma G.2; separate production flowlet benchmark with 127 flows | P1:80; s2r:148–150; `phase0/paper-unknowns.md`:350–351 (RNG §8). |

## 5. Switch cost and tier crossover

| Claim | Evidence |
|---|---|
| Search space, 418 LPs, bisection, model pruning, attachment and search limits | U1:24–34,84–87; U7:108–118. |
| Table 3, all switch counts, tier counts and both ratios; 17–24% fewer switches and 13–19% fewer links at three sizes; 20.6–27.5% against the three-tier all-rail tree | U7:31–48, ratios formed from the smaller of the two RNG attachment columns. U8:147–150 gives the separate collapsed reference (8 switches at 128 ports/1,024 GPUs versus 24 in the built reference). |
| Within-rail reachability, ring/all-to-all r ≤ 1, cross-rail permutation reaches 7.8–13.3% of demand | U7:31–35; gate C1. |
| Both propositions and Hall lemma, direct-link relaxation and 40% cap (stated for an RNG 1:1 on a permutation with no adjacent pair, against a fully populated three-tier tree's 5G/P; with direct links the cap is 1 − 3P/(5(P+1)), 40.9% at P=64 and 40.5% at P=128, arithmetic from n ≥ 3G/(P+1)) | U7:77–94; `src/rnglab/experiments/capacity_bound.py` (counting_r, counting_permutation). Requires distinct endpoints, unit directed capacities, a simple graph and equal-NIC classes. The assignment maximizes required capacity at unit offered load. |
| 30 designs = 24+6, 24 admit nonadjacent permutations, 18 by lemma, closest 1.073; six dense exceptions | U7:85–94; gate C3. |
| 232-ToR p=4/46 samples, counts and range, pair cuts, average common neighbors, 10,672 arcs, LP versus counting bound | U7:50–75, gate C2. Maximum across ordinary and nonadjacent tests is 0.9962. Nine adversarial LPs per p reach 1.0741; routing-independent floor at least 1.064. |
| 464/1,016-ToR maxima and worst-case size scans: 248/1,024/488, 23/25/21% | U7:87–94,98–106. The sizes pass a necessary condition on the scanned graph seeds. Worst-case sufficiency remains untested. |
| p=1…45 for 216/224; best worst r 1.0773/1.0465; four h=8 probes for 224 | U7:108–118. |
| Figure 2, model lines and validity, lower bound, all/per-rail LP dots, two-/three-/four-tier steps and equivalent endpoint problems | U8:23–44,58–79,109–111,132–159; `results/p3u8-crossover/20261209T025926Z-81058d9/result.json` → result.curve; `results/p3u8-figure/20261209T063733Z-db25cb3/result.json` → result.lp_points, plus the clean 131,072-GPU check below. |
| 4P² boundary (size model of §2: eight rails, P-port leaf-spine planes, half of each leaf's ports up; P²/2 NICs per two-tier plane) and first per-rail LP wins (1,136/1,600 and 2,256/3,200); 15.0/22.5% at 262,144; all-rail 15.0/3.1/19.8/18.44%; model-only points | U8:15–19,83–109,132–159. Bound applies to designs admitting the specified permutation. For the 128-port all-rail RNG at 65,536 GPUs the loss is model-only. |
| 128-port all-rail follow-up, Figure 2 and design map | U8 §11.1 and `results/p3u8-resume-131072/20261215T050459Z-b7ae8d7/result.json` → result.checks[0].found.routing, result.lps and git. Seven distinct optima including six p=96 confirmation LPs. Worst feasible r 0.964598, ECMP 14.78906–15.53559. Savings (5,120 − 4,176)/5,120 = 18.4375% against the ideal per-rail Clos. The 4,048-switch screen failed in p3u8-large (U8 §5). |
| 131,072-GPU adversarial follow-up at the same p, h and graph seeds as the random run | U12 §§2–5, 9.1–9.3 and `results/p3u12-adversarial-131072/20261215T075051Z-49cab77/result.json` → result.matrices[].lp. Seven of nine pass at 1.0001 with Optimal status. Seed 3 draw 0 and seed 2 draw 1 are Unknown, with replayed loads 0.98284 and 0.98279. The largest r_split across all nine is 0.98331. See `scripts/gate_units/p3u12.py` for the separate status and capacity checks. |
| Five further permutations from the dual-price search | U12 §9.3, same result.search entries with LP records, excluding repeated proposals. Three Optimal and two Unknown. Maximum r_split 0.98580. Replay uses full demand and hop-by-hop proportions in `adversarial_audit.realized_load`. These runs are outside the registered nine. |
| Inconclusive all-rail check at 262,144 GPUs | U8 §11 and `results/p3u8-resume-262144/20261215T025842Z-0cc585b/result.json` → result.lps[0].status, r_feasible null. The per-rail result at this GPU count is a separate, smaller LP. |
| Search sample exception, discrete pruning, 1/(P+1) theoretical margin | U8:48–56,113–128,169–176. |
| Table 10 and §5.3, two five-pod layouts, full versus balanced ECMP, 60 LPs and per-hop replay | U8 §10, `results/p3u8-crossover-audit/20261214T023447Z-ae40bcb/result.json` → result.cases[].clos and designs[].records, stats, saving. Post-hoc check with the original p=3, h=4 and one 3% increase rounded up. Ideal denominators 1,600/3,200, wired 1,624/3,216. Passing counts 1,176/2,328, savings 26.5%/27.25% ideal and 27.59%/27.61% wired. |
| Logical fabric links, resized 64- and 128-port designs | U8 §10 and U11 §4. With 8 planes, 147 or 291 ToRs per plane and degree 46 or 92, count 8nd/2 links. The balanced three-tier Clos has G links per tier transition, confirmed by half the sum of directed arc capacities from aifabric.per_rail_clos. The totals are 27,048 / 40,960 and 107,088 / 163,840. Adding G NIC links to each side changes 34.0% and 34.6% savings to 22.6% and 23.1%. No optical cost estimate. |
| Effective hop bound 2.44–2.45, 2.76, 3.17 and illustrative savings of 31/25/17%. Oversubscription τ, 0.545/0.8 examples and ECMP 2.2–12.1 | U8:161–175, U1:79–82. For demand G and nd arcs, peak load r bounds the mean GL/(nd). Hence L ≤ rnd/G. If nd = nP − G, the difference between (4 − L_eff)/5 and 1 − nP/(5G) is exactly (1 − r)nd/(5G). The expression reuses n and does not independently predict it. |

## 6. Usable capacity

| Claim | Evidence |
|---|---|
| Figure 3, sampled design, three placements, job shares, group sizes and skew | U2:24–49,64–94; `p3u2-collectives` result.curves[64p-4096][ring][placement].single by attachment, load and seed statistic. |
| H1, 19/126 crossings, 15 shuffled after pilot, NIC-bound ties, 17/18, 134/788 active points (134/1,038 full), 109/438 per-rack and 25/350 rail, tree 0/314 (519 total), ECMP/LP range and median | U2:13–18,53–62. `scripts/gate_units/p3u2.py` recomputes `_summary(curves, config).overload` on single-job collectives by seed mean. Ratios use 2,364 runs with demand. The all-rail tree's maximum LP value is 1.00001. Inferences about NIC concentration use the eight-leaf attachment. |
| Original clique/hubs/matchings r at every f, comparison with uniform collective mean r | U2:19–20,114–121; s2r:160–166. |
| Transport design, traffic size, trigger, table 4 (all cells), single-QP collisions and H3 threshold/ranges | U4:26–71,86–171; `results/p3u4-transport/20261208T052445Z-c4f3b90/result.json` → result.summary[design,fabric,workload,mode].completion.t_over_nic.mean. |
| REPS closes 41% of sparse-ring gap; trimming inference; inverse slowest-pair rates, mean ring/max-min difference | U4:157–160,173–184,190–218. |
| 232 versus 320 versus 192 switches; exact DAG split, integer weights, fluid error, realized L1 errors; which Clos was simulated | U5:30–48,59–85,131–137; U7:31–43. The proportional split argument is a derivation. |
| Oracle/agnostic matrices, distance-only/hose construction, scope of source-link guarantee and n/(2d²)=0.055 | U5:50–55; U6:33–35; U9:29–42. Pointing traffic can still overload a link. |
| Table 5 and Figure 4, every baseline, bar, reference, error bar, mode and workload | U5:89–129; U9:62–105. `results/p3u5-weighted/20261208T130616Z-dcb2f25` and `results/p3u9-distributed/20261209T024450Z-b7d7dee`, result.summary[fabric,workload,mode].completion: t_over_nic (mean, min, max), split_over_nic, ecmp_over_nic and fluid_over_nic. |
| Verdicts, tree correction 1.10, 1.15/1.30 thresholds, times and headroom, slowest-pair rate 0.712 versus mean 0.898 | U5:17–24,95–105,119–149; U9:113–124. |
| Hops for the two collectives under spray/REPS, oracle and hose; relative load errors; seed-1 link decomposition, 1.27/5.0/20%, 0.83 and 0.75+0.87 | U9:46–56,68–105,107–111; U5:131–135. Causal interpretation of imbalance and transport residual is an inference. |
| Static weight checkpoint correction and 34 recomputed loads | U9 final section, `scripts/gate_units/p3u9.py` checks 27 distributed and 7 sensitivity loads against result.statics. Archived packet timings retained. |
| p=d model fallback, p=4 ratios, eight of 231 nodes, five single-seed changes, half-queue 1.99 to 1.58, invariant verdict versus mode-order flips | U6:23–37,95–109; U9:126–169. |
| §6.3, transfer to another placement at 4,096 GPUs | U15 §§2–4, 11–16. `results/p3u15-fluid/20261216T125558Z-b94d9e6/result.json` and `results/p3u15-placement-transfer/20261216T131003Z-946ae7c/result.json`, result.evaluations, replays and paired packet records. Source seeds 2/3/1 on target graphs 1/2/3. Divide each transfer time by its target even and oracle controls, then average by workload. Coverage weights common pairs by target traffic. The 3–8× volume increase is a post-hoc diagnosis from `scripts/p3u15_diagnose.py`. |
| §6.3, rounding and finite groups | U16 plan §§2–6 and results §§3–5, 8. `results/p3u16-weight-precision/20261216T130822Z-baf6367`, result.statics, records and slot_trigger. Compare scale7, scale6 and slots6 to q16 within each seed. Scale refers to an integer multiplier, not a field width. The peak comparison uses the full-precision fluid split. The exact-slot method uses largest remainders. Only 64 slots triggered the packet follow-up. |
| §6.4 and Figure 5, single-plane tests at 20,480 and 81,920 GPUs | U8 §10, U11 plan and §§2–4. `results/p3u11-packets-20480/20261215T071917Z-ce21b6b/result.json` and `results/p3u11-packets-81920/20261215T095631Z-62a2b3a/result.json` → config.design, result.records and result.statics. Each scale has 18 packet runs and 12 Optimal LPs. The checked planes have 2,560/10,240 NICs, 147/291 RNG switches (d=46/92, p=3, h=4) and 203/402 balanced Clos switches. |
| Per-rail workloads and time criterion | U11 plan in ce21b6b. `htsim_weighted._spec` preserves the full ring's per-edge bytes. `collectives.all_to_all` divides 16 MB into eight equal shares including self. `tests/test_p3u11_packets.py` compares rail 0 of the eight-rail schedules with both single-plane inputs. |
| Figure 5, NIC-normalized times, and §6.4, same-seed comparisons | U11 §§3–5 and U17 §§2–5. See the two U11 paths above and `results/p3u17-clos-reps-20480/20261216T124910Z-de95006/result.json` and `results/p3u17-clos-reps-81920/20261216T140556Z-1d17607/result.json`. In `paper/scripts/figures.py`, rail_packets checks both records, takes three U11 modes plus U17 Clos REPS and plots the mean, minimum and maximum of completion.t_over_nic. The three U17 control replays do not enter any mean. |
| Mean time ratios to the even-spray Clos | U11 §4, `scripts/gate_units/p3u11.py` → paired and judge. Divide completion.t_s by the same seed's fat_tree oblivious time before taking the mean and extremes. At 20,480 GPUs the oracle means for ring/MoE are 0.961/0.764 and even means 1.464/1.293. At 81,920 the pairs are 0.959/0.699 and 1.500/1.211. Threshold 1.15 applies to each workload. |
| Mean time ratios to Clos REPS | U17 §§2–5, `scripts/gate_units/p3u17.py` → judge. Pair completion.t_s within seed, then average. In ascending scale and ring/MoE order, oracle ratios are 0.968/0.809 and 0.944/0.734, even ratios 1.475/1.369 and 1.476/1.271. Each oracle ratio is below 1. The REPS/even Clos means are 0.993/0.945 and 1.016/0.957. Only the smaller MoE job met both improvement conditions. Ratios use the measured times directly. The full-MTU reference can exceed serialization time (U21 §6.1). |
| Larger MoE means of 2.31, 3.16 and 3.30 ms, NIC reference 2.28 ms and Clos time ratio 1.45 | U11 §§3, 5 and U17 §3, larger runs above → records for all_to_all, completion.t_s, t_nic_s, t_over_nic and phases[].ecmp_r. Interpreting the time gap as dependent on transport is an inference. |
| §6.5, registered sample, 1–2 ms | U13 §§1, 4–5. `results/p3u13-pfc-dependencies/20261215T173729Z-65f9ec3/result.json` → result.records, keyed by fabric and seed. Compare stalled, mean_rate and sim.events to `results/p3u4-transport/20261208T052445Z-c4f3b90/result.json` → result.records for mode roce-pfc. RNG stalled counts 215/48/4 of 1,024. All three Clos counts are zero. |
| Permitted cycles and the two-hop construction | U13 §4, `src/rnglab/experiments/pfc_dependencies.py` → turns and describe. The spray step admits every neighbor. A WP0 points to its destination. On all pairs the RNG's largest cyclic component contains all 3,072 channels. For permutation pairs plus replies the cyclic counts are 3,067/3,069/3,071. Both Clos counts are zero of 4,096 per seed. |
| Paused outputs and pruning | U13 §5. The registered observation.paused arrays have lengths 266/68/8 for the RNG and 0/0/0 for the Clos. The RNG's persistent.retained_channels lengths are 250/0/0. Cyclic counts are 7/0/0. The resume threshold in observation.low_bytes is 88,064 B = 86 KiB. The simulator resumes strictly below it. |
| Post-hoc 2–3 ms replay | U13 §§3, 5. `results/p3u13-pfc-later/20261215T174036Z-e073bfe/result.json` → result.records. The RNG graph and demand hashes match the original by seed. Seed 1 repeats the seven-link cycle and byte counts, seed 2 has six cyclic channels, and seed 3 has 32 slow pairs with no detected cycle. |
| Figure 6, switch IDs and all 13 labels | Both U13 records above → persistent.cycle. Each row contains the incoming and outgoing link IDs, three consecutive switch IDs and the bytes from the first link queued for the second throughout the window. Match against observation.held. For seed 1 in the registered replay and seed 2 in the post-hoc replay, `paper/scripts/figures.py` → pfc_cycles divides by 1,024 and rounds to whole KiB. The first turn on seed 1 held 116,480 B at switch 11. The minima were 108,800 B and 89,152 B. |

### 6.6. GPU rack reservations

| Claim | Evidence |
|---|---|
| All admissible GPU demands, including the introduction and conclusion | U14 §§1–2 and 6. Eight edge-disjoint stars carry D/8 each. Every directed arm carries part of one row or column. The static guarantee assumes per-path forwarding, with row and column sums at most eight and no traffic between the two groups. |
| Table 6, all cells, port bounds and the 16-rack comparison | U14 §§3–5 and `results/p3u14-gpu-slice/20261216T004522Z-5cf7f75/result.json`. Group result.cases by racks and policy. Count certified graphs, then graphs where all three rows pass. Average r_split ratios against the same full row by seed, rack count and draw. The mean reserved link counts at 16 are 220 and 252.2. The outside bound 8/(24−m) permits equality at 16 and excludes it at 20. Inside requires at least 26 ports at 20. |
| §6.6, unrestricted background routing at 16 GPU racks | U18 §§2–4, 8 and `results/p3u18-unrestricted-flow/20261216T150045Z-f903331/result.json`. Match (seed, draw, policy) to U14. Parse cases[].r_lo and r_up as rationals. All 45 pass at 1.0001, all gaps are below 1e−6. The outside upper bound peaks at 1.000000000196602 rounded up. The 25 paired changes comprise 15 outside and 10 inside. |
| Exact outside optimum, post hoc | U18 §§9–11 and `results/p3u18-relay-exact/20261216T154754Z-f178da5/result.json`. All 15 path certificates have exact_one. Each relay cut forces one, the construction attains it and cases[].rho_up bounds the load off the relays. No all-permutation background claim. |
| Coverage and limits | U14 §§4–7, `tests/test_p3u14_result.py` and `scripts/gate_units/p3u14.py`. Five 128-ToR graphs, 45 certificates, five inside port exclusions, 25 baseline cases and 210 LPs verified by re-solving. Sizes 13–15 and other placements were not tested. |

## 7. Failures

| Claim | Evidence |
|---|---|
| 960-ToR 3:1 comparison, correlated failure units, 0.2 and 20.6–382.6 percentage points relative to intact r, 96 live ToRs, 19.3% versus 4.9%, unmatched ECMP results | P2:11–17,24–37,55–76. A stalled multi-room job is an inference. |
| 4,096 GPUs, eight planes, roles, link counts, routing rebuild, role samples, nested link trials, workload differences and pxn1/pxn7 | U10:22–62. Rates are static after convergence; fluid checks use a separate max-min model. |
| Rule, baseline denominators, 1% decision margin, fluid exception and no triggered packet run | U10:64–76,107–125. |
| Table 7, every cell, including intact, single-link and backup treatments | U10:80–105,136–147; `results/p3u10-failures/20261209T063817Z-70b27af/result.json` → result.slowdowns. Maximum self or over_clos by fabric, model, loss fraction, method and treatment across seed, instance and workload. In particular max over_clos for RNG/tor/ecmp/pxn7 is 2.882022. |
| Slowdowns and absolute time for spray, oracle and Clos LP, headroom, 8/7 and 4/3, bundle loss, fixed-seed rebuilds, leaf and ToR NIC counts, 1.65 mean versus 2.07 worst | U10:80–105,127–147,159–166. `scripts/gate_units/p3u10.py` → `_seed_control` regenerates the seed-1 permutation for trial index 1. Changed next-hop rows 6.207%/28.218%, r 2.733696 → 2.988142/3.350455, intact seed-2 control 3.130435. No causal decomposition. |
| Resource disparity 21% more switches and 30% more inter-switch links; 64 spines, static solve delays, stale weights, sensitivity 1.206/1.857 | U10:26–30,120–125,159–166. Frequency scaling is a conditional inference. |

## 8. Design map

Each fit is an inference conditional on the stated traffic and routing. Sources cover the condition, fit and numerical evidence in each row.

| Row in Table 8 | Evidence |
|---|---|
| Rail-aligned collectives | U7:31–48 (within-rail LP/ECMP; three switch ratios); U8:15–19 (tier scope). |
| Cross-rail traffic without PXN | U7:31–48 (path availability and three-way counts); U8:27–42,175–176 (connectivity); `phase3/PLAN.md` §8 (mixed traffic deferred). |
| At/below tier boundary | U7:77–94 (conditional proof), U8:132–159 (sampled, proved and model-only losses). |
| Above tier boundary | U8:15–19,83–101,132–159,174 (ideal counts), U8 §10 and Table 10 (resized sample against balanced wiring), U11 §4, U17 §§3–4 and Figure 5 (NIC-normalized packet times), U8 §11.1 and U12 §9 (extent of all-rail testing). |
| Four-lane breakout | Appendix D below. Table 14 gives the fluid evidence. Figure 7 and Table 15 use the new 400 Gb/s controls. |
| Larger radix | U8:40–44,178–186; doubling P multiplies 4P² by four. At P = 256 the eight-rail boundary is 262,144 GPUs by substitution only. |
| ECMP or oblivious spray | U2:17; U5:95–117 (all-rail tree packet reference). |
| Load-aware or local weights | U9:68–92,113–124 (REPS, hose, shortest). |
| Known traffic matrix | U5:30–48,95–117,137–149,153–160; U10:159–163. |
| Reservation | U14 §§2–6 and Table 6 for Spraypoint, U18 §§8–9 for unrestricted background flows. Only GPU-to-GPU demand has an all-matrix guarantee on these graphs. |
| Lossless transport | U13 §§4–5 and Figure 6. The design preference is conditional on the up-down routing and single lossless class in the sparse 1,024-GPU experiment. |
| Random link failures | U10:26–30,80–105,159–166. The optimized Clos column bounds what reweighting could recover. |
| NIC-bearing switch failure | U10:83–105,136–147 and Table 7 result key. Static times tie only for the two trees and oracle. |
| Panel versus pod | P2:33–35,55–76. One panel isolates live demand. Removing a pod also removes servers. |

## 9. Discussion

| Claim | Evidence |
|---|---|
| 231 groups of 46 spray links and up to 231 groups of four next hops per ToR; 17–18 servers, shared weights, integer precision, 10–82 s per LP, centralized matrix and update requirements | U5:37–52,74–85,153–160; WCMP (group replication and finite table space). Group counts derive from n−1, d and h. Deployment and controller implications are inferences. |
| Two tested local rules, untested combined REPS and weights, residuals 14% and 40% versus tree's 10–17%, same-path max-min 1.00–1.08 | U5:95–129,131–137,153–160; U9:113–124,171–178. Attribution to transport is an inference. |
| Ring pattern predictable, MoE matrices may vary across iterations with token routing and expert load; synthetic workloads use fixed matrices; tens-of-seconds LP cannot follow per-iteration changes; random replacement tested, partial moves and time-varying demand untested | Tutel abstract (token routing determines expert workload at runtime, arXiv 2206.03382); U5:153–160 and U15 §§2, 18. The deployment consequence is an inference. |
| §9, placement error versus quantization, hash sensitivity and untested deployment costs | U15 §§14–18 and U16 results §§4–8. The baseline, workload, graph and pairing are common. The largest absolute change in the rehash control was about 1.1%. None of these runs measure device memory capacity or controller overhead. |
| PFC observation limits and DCQCN memory use | U3:155–159 (232/256 on the smaller validation RNG and 4 GB after 57 s in the upstream test), U13 §§1, 5 (finite windows and unexplained seed-3 stalls), Flattened Clos abstract and design (§10). |
| Fidelity, scales, one seed in sensitivity, single-plane scope of the per-rail packet comparisons, proxy-design limits, sample and counting limitations | U4:231–237; U5:153–160; U7:146–152; U8:169–176; U9:126–149, U10:120–125, U11 §§2, 6 (including maximum LP time of 449 s), U12 §9.6. |
| Out-of-scope costs, production benchmark and mixed loads | U8:169–176; `phase0/paper-unknowns.md`:350–351; `phase3/PLAN.md` §8. |

## 10 Related work

Singla et al. bound throughput from capacity and mean distance. Jyothi et al. construct difficult traffic by longest matching. Namyar et al., Theorem 2.2, maximize shortest switch distances by matching. Our matching in §5.1 charges for units that cannot use direct and two-hop links, within equal NIC-count classes. Dally and Seitz define the channel dependency graph. Hu et al. distinguish cyclic buffer dependence from deadlock. We test for sustained blocked bytes over finite windows in §6.5. The Dragonfly, Slim Fly, FatPaths, Tagger and Jupiter comparisons concern related methods. We did not measure those systems.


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
| 10.19 | Flattened Clos uses graph contraction and up/down virtual routing to avoid cyclic buffer dependencies. ForestColl constructs broadcast/aggregation spanning trees on a given fabric. | Respective USENIX abstracts under Bibliography. Combining scheduling with our routing is an inference. |
| 10.20 | WCMP adapts group weights to topology. SMORE adapts rates centrally on oblivious path sets. | Primary records under Bibliography. |

## Appendix A. Audit trail

The public IDs below resolve on the main branch. Sixteen of the original 22 IDs changed in the history cleanup. The correspondence is in `docs/commit-map.tsv`. Original result directory names and historical audit logs retain their development IDs.


| Table 9 row | Rule, verdict and recorded changes |
|---|---|
| Reproduction | P1:5,39–49. The six entries include settings as well as tolerances. |
| Phase 2 | P2:24–37,88–100 lists the four commits, normalization tie, sample reduction, added cut, omitted failure size, expansion tolerances and wiring choice. |
| Cost search | U1:12–16,22–34,65–75,77–82; `.audit/p3u1.tsv`, preregister and budget rows. |
| Collective LP | U2:13–20,53–62,123–128; `.audit/p3u2.tsv`, ed96c41. |
| Simulator validation | U3:87–111; validation config/gates commit 15d1960. Seven of nine checks pass; both failures and both measurement fixes are identified in the note. The 8 ms held-out checks in §3 count separately. |
| Transport | U4:14–24,162–171; `.audit/p3u4.tsv`, 4030e23. |
| Weighted splitting | U5:17–24,139–149,162–165; `.audit/p3u5.tsv`, 6eb47ad. |
| Smallest p | U6:15–35,95–116; `.audit/p3u6.tsv`, 49fb740. |
| Review checks | U7:4–27,87–94,108–136; `.audit/p3u7.tsv`, 4d726d1. |
| Tier crossover | U8:46–56,103–109,132–159; `.audit/p3u8.tsv` preregister/correction/rebuild rows (6fa0c23, a3c01d4, 998a691). Post-hoc review and result rows correspond to Table 10. Follow-up rows and U8 §11 document the two separate retries. |
| Switch-local and sensitivity | U9:13–25,115–124,151–169; `.audit/p3u9.tsv`, 570826b. |
| Failures | U10:10,64–76,107–125,127–134; `.audit/p3u10.tsv`, 22acafb and the correction to the post-run hash interpretation. |
| One rail | U11 plan and decisions.tsv at ce21b6b. U11 §7 documents the interrupted run, the change from three to one packet worker at 62a2b3a and the 12 LPs and six packet runs marked from_checkpoint. The original log is in `results/p3u11-packets-81920/20261215T072341Z-ce21b6b/`. |
| All-rail adversary | U12 §§1–8 in 49cab77. The pilot used seed 99. The five supplementary solves are distinct from the registered three graph seeds × three draws. U12 §9.8 records the rounding corrections and the additional integrity checks. |
| PFC | U13 §§1–2 in 65f9ec3 fixed the static H4 criterion after the original U4 flow rates were known. U13 §3 in e073bfe specified the additional window after the first six replays. The later runs are an exploratory check using the same RNG seeds. |
| GPU reservation | U14 §§1–3 at 5cf7f75. The post-run review tested every ordered pair on the stored stars and distinguished the outside cut from measured overload at 16 racks. |

## Appendix C. Follow-up comparisons

| Claim | Evidence |
|---|---|
| Table 12, all 36 values | U15 §§5–6, 14–16 (plan `8462b71`) and U16 results §§3–5 (plan `3ceff2a`). Group U15 result.cells by workload and divide t.transfer by t.oblivious or t.oracle before aggregation. Compute the gain retained per seed, then average. Group U16 result.records by workload and seed and divide each completion.t_s by q16. Report the mean, minimum and maximum of each set of three ratios. U16 plan §§4–6 specify the conditional slot test and the rehash control. |
| Table 13, all 36 values | U17 §§3–4 and the plan at `c223477`. Use the same U11 and U17 records as Figure 5. Divide REPS by even Clos within seed, and each RNG time by Clos REPS. Take the mean and range separately by scale and workload. U17 §2 documents the three control replays. |
| Background flow bounds and post-hoc construction | U18 §§3–4 at `0327bdd` and §§8–9. All directed links have unit capacity, each of 112 pairs sends eight units. The path-length dual and center cut bound the optimum from below. `f178da5` is the separate exact construction. |
| Simulator comparison rules and four normalized Welch intervals | U19 §§1.6–1.7 at `5b3e76f` and §§2.2–2.4. For 20 independent samples per implementation, use the per-run maximum flow time, unequal-variance standard error and Welch–Satterthwaite degrees of freedom. Divide the difference and interval endpoints by the upstream mean. The static equality test is independent of the four comparisons. |

## Appendix D. Wiring and breakout experiments

### §5.4, Table 14 and the wiring proof

| Claim | Evidence |
|---|---|
| Same port budget, different units | RNG §§4, 6–7 and [U20 H §§1–2, 7](../phase3/notes/u20h.md). Compare `experiments/p3u20-breakout.yaml` at `98bdd5f` with the full-rate bundle plan at `691e744`. One 400 Gb/s NIC demands four 100 Gb/s units. Breakout uses 46 or 92 fabric ports, hence 184 or 368 lanes, plus 17–18 or 35–36 NIC ports. The paper's example of at least 128 lanes establishes no particular device's limit. |
| Cost and active paths | [U20 H §7](../phase3/notes/u20h.md) and the [breakout result](../results/p3u20-breakout/20261219T040925Z-98bdd5f/result.json). For each size compute 1 − 147/203 or 1 − 291/402. Multiply each plant's active_links by eight and take the range over nine seeds. Loops and paths over seven connectors are inactive. Figure 2 and Table 10 retain logical link units. |
| Table 14, all four rows | Breakout plan `cbad79e` and U20 H §§3–5. For each result.batches entry combine blocks[].records and controls. Count flows, take max(upper.num / upper.den) as a rational number and min/max of ecmp_r. Historical seeds 1–3 give 33 and 30 distinct pairs, with 36 more per size on seeds 25–30. The 30 logical demands and nine full-rate controls are pinned by [the baseline record](../results/p3u20-baseline/20261219T032106Z-3825a90/result.json). |
| Short paths and competing uses of an arc | U20 H §6 and `scripts/p3u20_compare.py --pairs` give a post-hoc comparison of the 291-ToR plants at seeds 1–3, aggregating ordered pairs of distinct switches with the same NIC count. [U20 §§6, 9](../phase3/notes/u20.md) and `src/rnglab/experiments/shared_links.py` give the double-cover construction, the 75-candidate search and the 299-ToR witness. The weighted-length inequality holds by summing over paths, independently of the solver. |
| Alternative full-rate bundle, 147 and 291 ToRs and search over 1,095 points | [U20 A](../phase3/notes/u20a.md), [U20 B](../phase3/notes/u20b.md) and U20 §§7–8. The two scans cover 80–202 and 160–401 switches per rail over three seeds. Failure of a necessary test excludes a candidate. Passing it does not establish capacity. |
| 299–301 ToRs and 160-ToR cross-check | U20 §§7.3, 8–10 and `scripts/p3u20_report.py` pin the records for the adaptive sequence. At 300, seed 18 combines 37724424183853/37721470972620 with 8389429/8388608, rounded outward. At 160 combine 90 original, 18 reassigned and 36 reserved cases. At 301 count 105/108 on seeds 1–18 and 36/36 on 19–24. Only seed 3 of the three failures has an unrestricted certificate above one. `scripts/p3u20_verify_flows.py` reconstructs capacities and checks 608 LP records, including reruns. |

### §6.7, Figure 7 and Table 15

The fixed records are [20,480 GPUs](../results/p3u21-packets-20480/20261219T090041Z-7454bbc/result.json) and [81,920 GPUs](../results/p3u21-packets-81920/20261219T091838Z-bf45c02/result.json). From the repository root, `uv run --frozen python scripts/p3u21_verify.py --tsv` reconstructs 126 rows from the archived per-connection finish times. The [pilot](../results/p3u21-pilot/20261219T085700Z-d533734/result.json) is separate.

| Claim | Evidence |
|---|---|
| Method, timing and controls | [U21 §§1–6](../phase3/notes/u21.md), plan `47e1e68`, `src/rnglab/htsim_collectives.py` and [the mixed-rate simulator](../third_party/uet-htsim/breakout/README.md). For payload B and q = ceil(B/4032), compare 4096q with B + 64q. The largest full-run nic_ps/serial_ps is 1.00192145 rounded up. The two controls also use 400 Gb/s NICs. The original Figure 5 uses 100 Gb/s. |
| Figure 7 and 31–63% in the abstract | U21 §4 and §7, `CONTROLS` and `decisions` in [the U21 gate](../scripts/gate_units/p3u21.py), [per-seed table](../phase3/notes/u21-data.md) and `paper/scripts/figures.py` → breakout_packets. Divide t_ps by the same seed's Clos t_ps, using even spray for the oracle and even RNG, REPS for RNG REPS. Plot the mean and range over seeds 1–3 for each scale and workload. REPS means span 1.308488–1.634701 to six decimals. Apply the 1.15 test separately to ring and MoE at each size, before rounding. |
| Table 15, all measured cells and §6.7 controls | U21 §§7–8. Average payload_gbps by gpus, workload, fabric and mode. Each entry divides delivered job payload by NIC count and last sender time before averaging. For the same-policy oracle comparison use the mean of breakout/rng time ratios. Ring penalties are 5.38% and 4.90%, MoE 0.45% and 0.53%. Breakout oracle / REPS Clos means range from 0.9570 to 0.9638. Matching regular RNG REPS to Clos REPS gives 1.27674–1.61406. Averaging the `rounded` field for the breakout oracle gives peak loads of 0.68036/0.68722 (ring) and 0.54445/0.54860 (MoE). The Clos `even` field averages 1. |
| Fixed path and six stress diagnostics | U21 §8. For reassigned jobs use the original breakout permutation from U20 H and 16 MB per NIC. Sum remote_flows and above_100g separately per policy, then take the highest fixed-path remote_max. Pair each job with the same even Clos control. The smallest oracle ratio is 1.150502 rounded to six decimals. The 1.15 comparison on these six permutations is descriptive. No stress task enters Figure 7. |
| Post-hoc split analysis and packet trimming | U21 §§9–10, [18 first-hop replays](../phase3/notes/u21-hops.tsv) and `scripts/p3u21_hops.py`. Average hop fractions by workload and scale, excluding same-ToR demand. Contrast oracle_r and spray_only_r without fitting new weights. Trimming uses the mean of trimmed/packets for each seed group, excluding the final downlink queue. |
| Integrity checks, hardware limits and availability | U21 §§6.2–6.5, 10–11. Uniform pilot controls used the original binary, mixed-rate pilot checks used two readers. For the two MoE cases, the verification amendment `6ea30a9` preceded replay. The [two receipts](../results/p3u21-packets-81920/20261219T091838Z-bf45c02/ack-replay/) and `scripts/p3u21_verify.py --rts` identify the affected connections. The 478 s maximum is solver time. No hardware or deployment measurements enter the comparison. |

## §6.8 and Appendix E. Forwarding constraints

The inputs are the 135 pairs in Table 14. The six primary stress cases reuse the reassignments at wiring seeds 1–3 at each size. The extra six large reassignments use seeds 25–30 from the same study. All have already been seen. The first-hop question preceded that optimization. The width, mask, sparsity and encoding choices followed exploratory work, and the packet criteria preceded their respective full simulations.

| Claim | Evidence and calculation |
|---|---|
| First-hop optimum and Table 16 intervals | [U22 §§1–5](../phase3/notes/u22.md), plan `0953066`, [135 records](../results/p3u22-first-hop/20261220T021831Z-f6d730f/result.json) and [bounds by input](../phase3/notes/u22-data.md). Match the wiring and traffic identifiers before comparing splits. Every `full_upper` is at most one and every `lower` exceeds one. For `primary` rows round `lower` down and `upper` up to five decimals. The reciprocal interval gives 90.7–92.1% of demand across the six. |
| 128 distinct first-hop neighbors | [U22b §§2–5](../phase3/notes/u22b.md), plan `a0a6209` and [the nine fixed-mask LPs](../results/p3u22b-neighbor-cap/20261220T024950Z-fca1a54/result.json). Order each source's original integer flow by descending amount and ascending switch ID. The nine (wiring, demand) pairs are precisely the reassignments among the 66 large inputs. The mask applies only at injection. [Exact ratios](../phase3/notes/u22b-weights.tsv) include parallel lanes after rounding. |
| Proposition E.1, slot counts, group lengths and the example | [U22c §§1–6](../phase3/notes/u22c.md), plan `6d8426f`, [integer path assignments](../results/p3u22c-equal-slots/20261220T031646Z-d0bdf1c/result.json) and [independent checks](../phase3/notes/u22c-widths.tsv). For each first neighbor, sum the bottlenecks of all allowed continuations and cap that sum by the first arc's capacity. See `local_capacity` in [equal_slots.py](../src/rnglab/equal_slots.py) and `lower_at_rack` in [the verifier](../scripts/p3u22c_verify.py). Check every k through K for the witness source. Rebuild arc counts and slot ratios for 69 × 9 + 66 × 17 input–cap pairs. On 81,920 seed 1 the reassigned input has source 4 and histogram 149, 52, 3, 4. Slot probabilities assume uniform lanes within a neighbor. |
| Table 16, transit-row bounds | [U22e §§2–5](../phase3/notes/u22e.md), plan `c7e810e`, [uncapped](../results/p3u22e-pointing-rows/20261220T041617Z-23ef0a8/result.json) and [fixed candidates](../results/p3u22g-joint-pointing/20261220T044355Z-ee368ed/result.json) under the [U22g plan](../phase3/notes/u22g.md) at `b289459`. In the [uncapped](../phase3/notes/u22e-rows.tsv) and [capped](../phase3/notes/u22g-rows.tsv) checks take the strongest price lower bound and the fewest changed rows among feasible constructions for each seed. These are bounds on the minimum for that input. |
| Figure 8, Table 17, all measured times and controls | Plans `332006b`, `11f5151` and `b289459` with packet settings at `c040215`. The [slot](../results/p3u22d-slot-packets/20261220T033037Z-9c07331/result.json), [sparse](../results/p3u22f-sparse-packets/20261220T042955Z-427c9ef/result.json) and [joint](../results/p3u22g-joint-packets/20261220T053602Z-752e40d/result.json) series contain 23 + 14 + 4 runs including five repeats, 289,280 connections in all. See [U22d](../phase3/notes/u22d-times.tsv), [U22f](../phase3/notes/u22f-times.tsv) and [U22g](../phase3/notes/u22g-times.tsv). Divide `T_ps` by `H_LP_ps` and `Clos_ps` separately within seed, then take mean and extrema. Report file `point_rows` and `fluid_r` ranges. Figure 8 uses the first ratio and row scaling for the sparse variants. The 5% test is one-sided on each seed. The 23.73% timing belongs to one neighbor-ordered prefix. |
| Integer encoding and footprint | [U22f §§2–5](../phase3/notes/u22f.md), [U22g §§4–6](../phase3/notes/u22g.md), [unrestricted](../phase3/notes/u22f-weights.tsv) and [joint weights](../phase3/notes/u22g-weights.tsv). In [42 tables](../phase3/notes/u22-packet-members.tsv), average one minus each paired count ratio. The uncapped sparse files save 49.81% and 52.86% of pointing rows versus U21. At 81,920 the joint files save 41.43% versus U21 or 32.24% versus U22b. The 5.29% lane reduction uses the latter comparison over both stages. See [hardware §§3–4](../phase3/notes/u22-hardware.md) and [per-switch counts](../phase3/notes/u22-members.tsv) for the 65,564 equal-slot maximum and the MoE peak of 17,636 per-lane entries. No ASIC was measured. |
| Hash and finite-packet checks | [32-bit calculation](../phase3/notes/u22-modulo.md) and [all 36 peaks](../phase3/notes/u22-modulo.tsv). Use `switch_peak` for the uniform-word model that reuses the word at a revisited switch. The [joint packet counts](../phase3/notes/u22g-entropy.tsv) use the simulator's entropy sequence. Compare the means of four times peak packet count divided by 3,969 and 32,768. These are static counts. |

The report scripts check the runs named in [the archive index](../scripts/p3u22_archive.py). Use a checkout with Git history. The following checks read the capacity witnesses and packet records. The ordinary research gates also check the latest run.

```sh
uv run --frozen python scripts/p3u22_report.py --check
uv run --frozen python scripts/p3u22b_verify.py --check
uv run --frozen python scripts/p3u22c_verify.py --check
uv run --frozen python scripts/p3u22e_verify.py --check
uv run --frozen python scripts/p3u22e_verify.py --joint --check
uv run --frozen python scripts/p3u22f_verify.py --check
uv run --frozen python scripts/p3u22f_verify.py --joint --check
uv run --frozen python scripts/p3u22d_report.py --check
uv run --frozen python scripts/p3u22d_report.py --sparse --check
uv run --frozen python scripts/p3u22d_report.py --joint --check
uv run --frozen python scripts/p3u22_members.py --check
uv run --frozen python scripts/p3u22_modulo.py --check
```

## Front matter and artifact availability

Commit-map sentence: `docs/commit-map.tsv` (320 development commits; 319 map to published commits, and 68cd8d9 was pruned because it only added `paper/paper-review.md`). It was generated from git-filter-repo's commit map on 2026-12-09. All 123 commit ids cited in tracked files map to published commits (`decisions.tsv`, 2026-12-09 history-cleanup row).

The PFC artifacts retain link IDs and per-turn bytes in the two records listed under §6.5. The source copy and license for the RNG paper are documented in `sources/README.md`.

The dirty flags are in the cited crossover audit, simulator validation and retry records (git.dirty). The clean 131,072-GPU rerun is identified in U8 §11.1. See `src/rnglab/experiments/lp_checkpoint.py` for per-LP recovery and `scripts/gate_units/p3u8.py` for replay.

The title and author details follow the rewrite brief and the author's release decision (`decisions.tsv`, 2026-12-08T18:57:08Z). The release contents follow `src/rnglab/`, `tests/`, `third_party/uet-htsim/build.sh`, `experiments/`, the run-output rules in `.gitignore` and `docs/status.md`:12. The Claude acknowledgement follows the same release decision. The Codex acknowledgement describes this revision. The paper makes no hardware or end-to-end training measurement claim.

## Bibliography

Original bibliography checked on 2026-12-09. "Crossref" is `api.crossref.org/works/<doi>`, which returns the publisher's record. "arXiv" is the arXiv API record (`export.arxiv.org/api/query?id_list=<id>`). "USENIX" is the paper's page on usenix.org, its `citation_*` meta tags and author line. DBLP's search API returned HTTP 202 with no body, so the original entries do not rely on DBLP. The following additions were checked on 2026-12-16 using the linked papers, proceedings, Crossref and DBLP records.

Publisher and address were added on 2026-12-10 so that ACM-Reference-Format prints complete proceedings entries. The values are each venue's publisher of record: ACM venues (DOI 10.1145) Association for Computing Machinery, New York, NY, USA; USENIX NSDI USENIX Association, Berkeley, CA, USA; HOTI (DOI 10.1109) IEEE, Piscataway, NJ, USA; NeurIPS Curran Associates, Inc., Red Hook, NY, USA.

| Key | Verified fields | Source |
|---|---|---|
| singla2014 | NSDI 2014, 29–41, authors and throughput bound | [USENIX](https://www.usenix.org/conference/nsdi14/technical-sessions/presentation/singla) |
| jyothi2016 | SC 2016, 761–772, longest matching | [Paper](https://pbg.web.engr.illinois.edu/papers/jyothi16throughput.pdf), Crossref 10.1109/SC.2016.64 |
| dally1987 | IEEE Transactions on Computers C-36(5), 547–553, channel dependency graph | [Paper](https://comp.anu.edu.au/courses/comp4300/assets/lectures/refs/dallyDeadlockAvoid87.pdf), Crossref 10.1109/TC.1987.1676939 |
| hu2016 | HotNets 2016, 92–98, PFC buffer cycles | [Microsoft Research](https://www.microsoft.com/en-us/research/wp-content/uploads/2016/10/hotnets16-final67.pdf), DOI on first page |
| tagger2017 | CoNEXT 2017, 451–463, tagging expected lossless routes | [Microsoft Research](https://www.microsoft.com/en-us/research/publication/tagger-practical-pfc-deadlock-prevention-in-data-center-networks/), DBLP proceedings |
| dragonfly2008 | ISCA 2008, 77–88, local UGAL | [Paper](https://pages.cs.wisc.edu/~markhill/restricted/isca08_dragonfly.pdf), Crossref 10.1109/ISCA.2008.19 |
| slimfly2014 | SC 2014, 348–359, routing in diameter-two networks | [ETH Zürich](https://spcl.inf.ethz.ch/Research/Scalable_Networking/SlimFly/), Crossref 10.1109/SC.2014.34 |
| fatpaths2020 | SC 2020, 1–18, minimal and nonminimal paths | [ETH Zürich](https://spcl.inf.ethz.ch/Research/Scalable_Networking/FatPaths/), Crossref 10.1109/SC41405.2020.00031 |
| jupiter2022 | SIGCOMM 2022, 66–85, direct connections and traffic engineering | [Google Research](https://research.google/pubs/jupiter-evolving-transforming-googles-datacenter-network-via-optical-circuit-switches-and-software-defined-networking/), DBLP proceedings |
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
| tutel2022 (added) | 15 authors, title, cs.DC | arXiv 2206.03382, API record checked 2026-12-09 |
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
| wcmp2014 | Seven authors, title and subtitle, EuroSys 2014, article 5, pp. 1–14, DOI 10.1145/2592798.2592803. The ACM deposit separates “WCMP” from the subtitle. | [ACM DOI](https://doi.org/10.1145/2592798.2592803), [ACM metadata at Crossref](https://api.crossref.org/works/10.1145/2592798.2592803), [authors' publication record](https://research.google/pubs/wcmp-weighted-cost-multipathing-for-improved-fairness-in-data-centers-2/) |
| smore2018 | Eight authors in order, title, 15th NSDI, 2018, pp. 157–170. | [USENIX proceedings and BibTeX](https://www.usenix.org/conference/nsdi18/presentation/kumar) |
| flatclos2023 | Six authors in order, title, 20th NSDI, 2023, pp. 663–683. | [USENIX proceedings and BibTeX](https://www.usenix.org/conference/nsdi23/presentation/zhao-shizhen) |
| forestcoll2026 | Seven authors in order, title, 23rd NSDI, 2026, pp. 2067–2093. | [USENIX proceedings and BibTeX](https://www.usenix.org/conference/nsdi26/presentation/zhao-liangyu) |

The four entries added in 698ff29 were checked for this revision. The preceding rows record the earlier bibliography audit. Entries with only an arXiv record retain that venue information. Optional publisher/address fields without a checked value are omitted.
