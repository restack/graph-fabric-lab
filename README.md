# graph-fabric-lab

[**Current paper (PDF)**](paper/main.pdf) · [v1.4.0 release](https://github.com/restack/graph-fabric-lab/releases/tag/v1.4.0) · [Slides (52)](https://restack.github.io/graph-fabric-lab/slides/) · [Reproduce a result](#reproduce-a-result) · [Experiments](docs/experiments/README.md) · [한국어 가이드](docs/README.md)

**Can a random graph save switches without slowing down AI training?** We rebuilt [AWS’s RNG](https://arxiv.org/abs/2604.15261), a flat network of rack switches, from public sources and simulated ring all-reduce and mixture-of-experts (MoE) all-to-all.

At **20,480 and 81,920 GPUs**, the simulated RNG used **27.6% fewer switches** than the [wired Clos](docs/topologies/rail-fat-tree.md). With recycled entropy packet spraying (REPS) on both fabrics, the RNG took **31–63% longer**. Only an oracle that knew each job’s traffic matrix kept the mean completion time within 15% of Clos on both collectives at both sizes.

<p align="center">
  <img src="phase3/figures/p3u21-completion.svg" width="100%" alt="Four-lane RNG completion time divided by Clos time. Across four workload and size combinations, three-seed means ranged from 0.95 to 0.99 with oracle weights, 1.31 to 1.63 with REPS and 1.47 to 1.76 with even spray.">
</p>

We simulated **one of eight rails at 400 Gb/s per NIC**. Each dot averages three paired time ratios. The REPS comparison uses REPS on both fabrics. The other two compare against even-spray Clos. Only the RNG received job-specific weights. Timings exclude computing and installing them, so the comparison cannot isolate topology.

**Four-lane wiring · [§5.4](paper/sections/05-cost.tex) and [Table 14](paper/sections/14-wiring.tex).** With [four 100G lanes per 400G fabric port](phase3/notes/u20h.md), optimized fluid splits carried all 135 sampled wiring and demand pairs. Even splitting overloaded a link in every case. [Bundling four full-rate links](phase3/notes/u20.md) produced counterexamples at both sizes. Hardware support for 184 or 368 fabric lanes per switch remains unverified.

**Stress test · [§6.7](paper/sections/06-capacity.tex) and [Table 15](paper/sections/14-wiring.tex).** Each spray policy exceeded 100 Gb/s on all 38,400 inter-rack transfers in six separate stress permutations. No fixed-path transfer exceeded one lane’s rate. Even with oracle weights, these jobs took 17.4% longer on average than even-spray Clos at 20,480 GPUs and 16.5% longer at 81,920.

[Figure 7](paper/figures/fig7-breakout.pdf) · [All 126 runs](phase3/notes/u21.md) · [Per-seed data](phase3/notes/u21-data.md) · [20,480 GPUs](docs/experiments/p3u21-packets-20480.md) · [81,920 GPUs](docs/experiments/p3u21-packets-81920.md) · [Slide 34](https://restack.github.io/graph-fabric-lab/slides/#/33)

<details>
<summary><strong>Compare the earlier 100G logical graphs</strong> · NIC reference, 16 means and hardware counts</summary>

<p align="center">
  <img src="docs/readme/rail-nic-bound.svg" width="100%" alt="Mean completion times as multiples of the 100G NIC reference time. RNG oracle took 1.01–1.13×, Clos REPS 1.17–1.39×, Clos even spray 1.18–1.45× and RNG even spray 1.71–1.77×. Lower is faster.">
</p>

**1×** is the 100 Gb/s reference time for the busiest network interface (NIC), counting each packet at the full MTU. A [short final packet](phase3/notes/u21.md) uses slightly less wire time. Each line spans four averages, one per workload and cluster size, with three runs per average.

For the 81,920-GPU MoE job, the NIC reference time was **2.28 ms**. RNG averaged **2.31 ms** with oracle weights and 4.00 ms with even spray. Clos averaged **3.16 ms** with recycled entropy packet spraying (REPS) and 3.30 ms with even spray.

We simulated **one of eight independent rails**. The oracle knew the exact traffic matrix in advance. Timings exclude computing and installing its weights. In the 100G NIC comparison, only Clos ran REPS at these sizes, and REPS used fewer path identifiers than even spray. These results cannot isolate the effect of topology.

We divided each run’s completion time by its own NIC reference time before averaging. The RNG oracle finished ahead of Clos REPS in all 12 paired runs. [Figure 5](paper/figures/fig5-rail-packets.pdf) shows the spread across seeds.

| GPUs · job | RNG oracle | Clos REPS | Clos even | RNG even |
| --- | ---: | ---: | ---: | ---: |
| 20,480 Ring | 1.130 | 1.167 | 1.175 | 1.722 |
| 20,480 MoE | 1.012 | 1.252 | 1.327 | 1.713 |
| 81,920 Ring | 1.133 | 1.200 | 1.181 | 1.772 |
| 81,920 MoE | 1.012 | 1.386 | 1.448 | 1.753 |

The table covers all eight rails and counts logical links between switches. The [physical wiring comparison](phase3/notes/u20h.md) counts 100G fiber pairs separately.

| Measurement | 20,480 GPUs | 81,920 GPUs |
| --- | ---: | ---: |
| RNG switches | 1,176 | 2,328 |
| Clos switches | 1,624 | 3,216 |
| RNG links | 27,048 | 107,088 |
| Clos links | 40,960 | 163,840 |
| Fewer links on RNG | 34.0% | 34.6% |
| Packet data | [Base](results/p3u11-packets-20480/20261215T071917Z-ce21b6b/result.json) · [REPS](results/p3u17-clos-reps-20480/20261216T124910Z-de95006/result.json) | [Base](results/p3u11-packets-81920/20261215T095631Z-62a2b3a/result.json) · [REPS](results/p3u17-clos-reps-81920/20261216T140556Z-1d17607/result.json) |

[Packet measurements](phase3/notes/u11.md) · [Clos REPS comparison](phase3/notes/u17.md) · [Paired ratios against even-spray Clos](docs/readme/rail-packet-times.svg) · [Evidence by claim](paper/CLAIMS.md)

</details>

## How much control does Spraypoint need?

On the four-lane wiring, [optimizing only the first hop](phase3/notes/u22.md) still overloaded a link on all 135 sampled permutations when downstream switches split evenly. At 81,920 GPUs, [three stress permutations](phase3/notes/u22d.md) illustrate two ways to limit the first hop. We averaged paired completion-time ratios against the full LP on the same wiring, excluding weight computation and installation.

- With **up to 128 weighted neighbors**, transfers took **0.56% longer** on average and 17.17% longer than even-spray Clos. We scaled weights by 2¹⁶ at both stages. Reproducing these [exact ratios](phase3/notes/u22-hardware.md#42-중간-행을-줄이면-저장-항목도-그만큼-줄어드는가) with equal slots would take over 65,000 slots in the widest rows.
- With **128 equal-probability slots**, we kept the first 128 paths in neighbor order. This particular allocation took **23.73% longer** on average. Other allocations could give different times.

Using the same set of up to 128 neighbors per source, we found a second allocation with **32.24% fewer** downstream rows that override even splitting on average. Counting individual lane entries across both stages gives a smaller reduction of **5.29%**. All 291 switches still had changes. With weights already installed, transfers took an average of 1.75% longer than the full LP and 18.55% longer than even-spray Clos. Hardware support for these tables remains unverified.

[Figure 8](paper/figures/fig8-forwarding.pdf) · [Proof and Tables 16–17](paper/sections/15-forwarding.tex) · [Paired times](phase3/figures/p3u22d-packets.svg) · [Reducing downstream changes](phase3/notes/u22g.md) · [Port and table requirements](phase3/notes/u22-hardware.md)

## Reproduce a result

With [uv](https://docs.astral.sh/uv/) installed, clone the repository with its Git history. Recompute the ratios in [Figure 7](paper/figures/fig7-breakout.pdf) from archived sender times and verify the earlier Clos REPS comparisons. Both checks run without the packet simulator.

```sh
git clone --branch v1.4.0 https://github.com/restack/graph-fabric-lab
cd graph-fabric-lab
uv run --frozen python scripts/p3u21_verify.py
uv run --frozen pytest -q \
  tests/test_p3u17_clos_reps.py
```

For [Figure 8](paper/figures/fig8-forwarding.pdf) and Table 17, check the stored completion times against the same full-weight RNG and even-spray Clos controls. These checks require the full Git history. See the [hardware analysis](phase3/notes/u22-hardware.md) for the separate LP replay.

```sh
uv run --frozen python scripts/p3u22d_report.py --check
uv run --frozen python scripts/p3u22d_report.py --sparse --check
uv run --frozen python scripts/p3u22d_report.py --joint --check
```

The following experiment reconstructs the switch savings in [Figure 14 of the AWS paper](docs/experiments/u5-figure14.md).

```sh
uv run --frozen rnglab run \
  experiments/u5-figure14.yaml
```

Open the [generated figure](phase1/figures/u5-figure14.svg) or inspect `config.yaml`, `run.log` and `result.json` in the directory the command prints.

<details>
<summary><strong>More experiments, research gates and the paper build</strong></summary>

Choose a YAML file from the [experiment index](docs/experiments/README.md). For packet simulations, run [the uet-htsim build script](third_party/uet-htsim/build.sh) first. For mixed-rate packet runs in P3-U21 and P3-U22, also [build the mixed-rate simulator](third_party/uet-htsim/breakout/README.md) with `scripts/p3u21_build.sh`. Capacity tests use HiGHS. The `tier_crossover` and `adversarial_audit` experiments accept `--resume-from <run-directory>` to reuse linear programming checkpoints.

```sh
uv run --frozen pytest
uv run --frozen python scripts/gates.py
```

With local checkpoints, [verification at `af5cda2`](docs/research-gates-analysis.md) passed 2,524 software tests and 387 of 412 gates. All nine checks for the new studies passed. **The gate command exits with status 1.** The 25 unmet checks match v1.3.0 in name, measurement and target, including the 1 ps simulator timing difference. A fresh checkout can skip checks that require local artifacts.

To build the paper from the [LaTeX sources](paper/), run `cd paper && tectonic -X compile main.tex`.

[Reproduction gaps](phase1/README.md) · [Decisions](decisions.tsv) · [Audit logs](.audit/) · [Development-to-release commit map](docs/commit-map.tsv)

</details>

## What changed in v1.4.0

[Section 6.8](paper/sections/06-capacity.tex) and [Appendix E](paper/sections/15-forwarding.tex) cover the eight new forwarding experiments. On all 135 sampled rack permutations, first-hop weights alone could not carry full demand. With a variable number of equal-probability slots per group, the minimum cap was **72 at 20,480 GPUs** and **144 at 81,920 GPUs**. The packet study reused six of those inputs.

[Compare v1.3.0 and v1.4.0](https://github.com/restack/graph-fabric-lab/compare/v1.3.0...v1.4.0) · [101 experiment settings](docs/experiments/README.md) · [Claims and evidence](paper/CLAIMS.md)

[Slides 36–39](https://restack.github.io/graph-fabric-lab/slides/#/35) compare forwarding policies on the same four-lane RNG and show how the number of weighted rows affects the number of lane entries. The [52-slide talk](slides/README.md) includes speaker notes. The research tag predates this update, so use the editable slides archive for this edition.

[Paper PDF](https://github.com/restack/graph-fabric-lab/releases/download/v1.4.0/graph-fabric-lab-v1.4.0.pdf) · [Slides PDF](https://github.com/restack/graph-fabric-lab/releases/download/v1.4.0/graph-fabric-lab-v1.4.0-slides.pdf) · [Editable slides](https://github.com/restack/graph-fabric-lab/releases/download/v1.4.0/graph-fabric-lab-v1.4.0-slides.tar.gz) · [LaTeX sources](https://github.com/restack/graph-fabric-lab/releases/download/v1.4.0/graph-fabric-lab-v1.4.0-tex.tar.gz) · [SHA-256 checksums](https://github.com/restack/graph-fabric-lab/releases/download/v1.4.0/SHA256SUMS)

<details>
<summary><strong>Earlier results from v1.2.0</strong> · Routing, GPU reservations and simulator calibration</summary>

The [six follow-up studies](phase3/README.md) added the 100G Clos REPS comparison and addressed three more questions.

- **Can a job reuse path weights after moving?** At 4,096 GPUs, [reusing another placement’s weights](phase3/notes/u15.md) took 1.58× as long as even spray on ring all-reduce and 1.56× on MoE. [Rounding the current placement’s weights](phase3/notes/u16.md) at scales of 64 or 128 increased mean paired time by at most 1.25% versus a scale of 65,536.
- **Can GPU racks reserve full bandwidth?** On five 128-rack graphs, [splitting each demand evenly across eight reserved routes](phase3/notes/u14.md) guaranteed 1:1 bandwidth within a 16-rack GPU group in the fluid model. Spraypoint overloaded links in 25 background cases. [Allowing all paths](phase3/notes/u18.md) resolved all 25, leaving no spare capacity on external relays.
- **How closely does the simulator match upstream?** In [four comparable fat-tree settings](phase3/notes/u19.md), the mean time for the last flow to finish differed by less than 1% from upstream uet-htsim. A separate round-trip time check missed by 1 ps.

[Compare v1.1.0 and v1.2.0](https://github.com/restack/graph-fabric-lab/compare/v1.1.0...v1.2.0) · [4,096-GPU comparison](docs/readme/ring-all-reduce.svg) · [Transport results](phase3/figures/p3u5-completion.svg)

</details>

<details>
<summary><strong>Earlier results from v1.1.0</strong> · Switch counts, worst-case capacity and priority flow control</summary>

- **Switch counts.** Up to **4P² GPUs**, a separate Clos per rail used the fewest switches among the designs tested for rail-local traffic, where *P* is the port count per switch. Above that boundary, adversarial traffic overloaded both initial RNG designs. The [enlarged designs](docs/experiments/p3u8-crossover-audit.md) passed those samples and retained the 27.6% savings shown above.
- **Capacity at 131,072 GPUs.** One RNG spanning all rails used 4,176 switches against an ideal Clos count of 5,120. All seven [random-sample linear programs](docs/experiments/p3u8-resume-131072.md) reached optimality. Seven of nine [adversarial permutations](phase3/notes/u12.md) passed. Two solver results were inconclusive, so worst-case capacity remains open. The [262,144-GPU test](docs/experiments/p3u8-resume-262144.md) hit its one-hour limit.
- **Priority flow control.** At 1,024 GPUs, seven RNG channels blocked one another for a full millisecond on one seed. An exploratory window found a six-channel cycle on another seed. The [queue traces](phase3/notes/u13.md) show how the stalls persisted during those windows. They cannot establish permanent deadlock.

[Design map](paper/sections/08-design-map.tex) · [Switch-count crossover](phase3/notes/u8.md) · [Link failures](phase3/notes/u10.md) · [Changes since v1.0.1](https://github.com/restack/graph-fabric-lab/compare/v1.0.1...v1.1.0)

</details>

**Technical guides** · [Topology diagrams](docs/topologies/README.md) · [Spraypoint](docs/routing/spraypoint.md) · [Shortest paths](docs/routing/shortest-path.md) · [Weights](docs/routing/splits.md) · [Packet simulation](docs/routing/htsim.md)

**Phase reports** (mostly in Korean) · [Study plan](phase0/README.md) · [RNG reproduction](phase1/README.md) · [Failures and expansion](phase2/README.md) · [AI training fabrics](phase3/README.md)

## Paper and citation

*From Path Diversity to Usable Capacity: Evaluating Random-Graph Fabrics for AI Training*

Yeongpil Yoon · [Current manuscript](paper/main.pdf) · 26 pages · 8 figures · 17 tables · [LaTeX sources](paper/)

The citation below covers the paper, rnglab and results through P3-U22g. [v1.3.0](https://github.com/restack/graph-fabric-lab/releases/tag/v1.3.0) preserves the 23-page edition through P3-U21. [v1.2.0](https://github.com/restack/graph-fabric-lab/releases/tag/v1.2.0) preserves the 20-page edition through P3-U19. [v1.1.0](https://github.com/restack/graph-fabric-lab/releases/tag/v1.1.0) preserves the 17-page edition through P3-U13.

[Tagged PDF](https://github.com/restack/graph-fabric-lab/blob/v1.4.0/paper/main.pdf) · [Tagged sources](https://github.com/restack/graph-fabric-lab/tree/v1.4.0/paper) · [CITATION.cff](CITATION.cff)

```bibtex
@misc{yoon2026graphfabric,
  author        = {Yeongpil Yoon},
  title         = {From Path Diversity to Usable Capacity: Evaluating Random-Graph Fabrics for {AI} Training},
  year          = {2026},
  note          = {Version 1.4.0},
  url           = {https://github.com/restack/graph-fabric-lab/tree/v1.4.0}
}
```

Claude Code helped implement the software, run experiments, and draft the paper. Codex helped revise the code and manuscript and run follow-up experiments. Yeongpil Yoon reviewed the methods, results, and claims. [Acknowledgements](paper/sections/12-availability.tex)

## License

Code uses [Apache-2.0](LICENSE). Documentation, the paper, figures and result data use [CC BY 4.0](LICENSES/CC-BY-4.0.txt). See the [third-party notices](NOTICE) for other components.
