# graph-fabric-lab

[**Paper · PDF**](paper/main.pdf) · [v1.2.0 release](https://github.com/restack/graph-fabric-lab/releases/tag/v1.2.0) · [Slides](https://restack.github.io/graph-fabric-lab/slides/) · [Experiments](docs/experiments/README.md) · [Evidence by claim](paper/CLAIMS.md) · [한국어 가이드](docs/README.md)

Can a random graph carry AI training traffic with fewer switches than a Clos network? We rebuilt [AWS’s RNG](https://arxiv.org/abs/2604.15261), a flat network of rack switches, from public sources and tested it on simulated training jobs.

At **20,480 and 81,920 GPUs**, both RNG designs used **27.6% fewer switches** than the [wired Clos layouts](docs/topologies/rail-fat-tree.md). They also used 34.0% and 34.6% fewer inter-switch links, respectively. With even packet spraying, RNG finished last on both workloads. It finished first when an oracle computed path weights from the exact traffic matrix in advance.

## How close did each network get to the NIC limit?

We ran ring all-reduce and mixture-of-experts (MoE) all-to-all on one of eight independent rails. Each entry is the three-seed mean of completion time divided by the minimum time the busiest network interface needs to transfer its data. **Lower is faster.**

| GPUs · job | RNG oracle | Clos REPS | Clos even | RNG even |
| --- | ---: | ---: | ---: | ---: |
| 20,480 Ring | 1.130 | 1.167 | 1.175 | 1.722 |
| 20,480 MoE | 1.012 | 1.252 | 1.327 | 1.713 |
| 81,920 Ring | 1.133 | 1.200 | 1.181 | 1.772 |
| 81,920 MoE | 1.012 | 1.386 | 1.448 | 1.753 |

The RNG oracle finished ahead of Clos with recycled entropy packet spraying (REPS) in all 12 paired runs. The oracle timings exclude computing and installing weights. We tested REPS only on Clos at these sizes, and REPS and even spray used different numbers of path identifiers. These measurements cannot isolate the effect of topology.

[Figure 5](paper/figures/fig5-rail-packets.pdf) · [Packet measurements](phase3/notes/u11.md) · [Clos REPS comparison](phase3/notes/u17.md) · [Paired ratios against even-spray Clos](docs/readme/rail-packet-times.svg)

## What changed in v1.2.0

The [six follow-up studies](phase3/README.md) add the Clos REPS comparison above and test three further questions. [Full comparison with v1.1.0](https://github.com/restack/graph-fabric-lab/compare/v1.1.0...v1.2.0)

- **Can a job reuse path weights after moving?** At 4,096 GPUs, [reusing weights from another placement](phase3/notes/u15.md) took 1.58× as long as even spray on ring all-reduce and 1.56× on MoE all-to-all. [Rounding the current placement’s weights](phase3/notes/u16.md) at scales of 64 or 128 increased mean paired time by at most 1.25% versus a scale of 65,536.
- **Can GPU racks reserve full bandwidth?** On five 128-rack graphs, [splitting each demand evenly across eight reserved routes](phase3/notes/u14.md) guaranteed 1:1 bandwidth for traffic within a 16-rack GPU group in the fluid model. Spraypoint overloaded links in 25 background cases. [Allowing all paths](phase3/notes/u18.md) resolved all 25, with no spare capacity on the external relays.
- **How closely does the simulator match upstream?** In [four comparable fat-tree settings](phase3/notes/u19.md), mean completion time of the last flow differed by less than 1% from upstream uet-htsim. A separate round-trip time check missed by 1 ps. This check covers the simulated fat tree only.

## Earlier results from v1.1.0

- **Switch counts.** Up to **4P² GPUs**, a separate Clos per rail used the fewest switches among the designs tested for rail-local traffic, where *P* is the port count per switch. Above that boundary, adversarial traffic overloaded both initial RNG designs. The [enlarged designs](docs/experiments/p3u8-crossover-audit.md) passed those samples and retained the 27.6% savings shown above.
- **Capacity at 131,072 GPUs.** One RNG spanning all rails used 4,176 switches against an ideal Clos count of 5,120. All seven [random-sample linear programs](docs/experiments/p3u8-resume-131072.md) reached optimality. Seven of nine [adversarial permutations](phase3/notes/u12.md) passed. Two solver results were inconclusive, so worst-case capacity remains open. The [262,144-GPU test](docs/experiments/p3u8-resume-262144.md) hit its one-hour limit.
- **Priority flow control.** At 1,024 GPUs, seven RNG channels blocked one another for a full millisecond on one seed. A later exploratory window found a six-channel cycle on another seed. The [queue traces](phase3/notes/u13.md) show how the stalls persisted during those windows. They cannot establish permanent deadlock.

[Design map](paper/sections/08-design-map.tex) · [Switch-count crossover](phase3/notes/u8.md) · [Link failures](phase3/notes/u10.md) · [Changes since v1.0.1](https://github.com/restack/graph-fabric-lab/compare/v1.0.1...v1.1.0)

## Reproduce a result

With [uv](https://docs.astral.sh/uv/) installed, run this from the repository root to reconstruct the switch counts in Figure 14 of the AWS paper.

```sh
uv run --frozen rnglab run \
  experiments/u5-figure14.yaml
```

Open the [generated figure](phase1/figures/u5-figure14.svg) or inspect the printed run directory for `config.yaml`, `run.log` and `result.json`. Choose another YAML file from the [experiment index](docs/experiments/README.md) to run a different study.

Capacity tests use HiGHS. `tier_crossover` and `adversarial_audit` can reuse saved LP checkpoints with `--resume-from <run-directory>`. For packet simulations, run [the uet-htsim build script](third_party/uet-htsim/build.sh) first.

| Command | Purpose |
| --- | --- |
| `uv run --frozen pytest -q tests/test_p3u17_clos_reps.py` | Check the two stored Clos REPS comparisons with full Git history. |
| `uv run --frozen pytest` | Run the software tests. |
| `uv run --frozen python scripts/gates.py` | Check recorded results against the study’s decision rules. |
| `cd paper && tectonic -X compile main.tex` | Build the paper from the tracked sources. |

The [follow-up verification](docs/research-gates-analysis.md) passed all 1,362 software tests and 348 of 373 gates with local checkpoints. The gate command exits with status 1. The 24 unmet checks from v1.1.0 remain, and the 1 ps discrepancy adds one. A fresh checkout can skip checks that require local artifacts.

[Reproduction gaps](phase1/README.md) · [Decisions](decisions.tsv) · [Audit logs](.audit/) · [Development-to-release commit map](docs/commit-map.tsv)

**Figures** · [4,096-GPU comparison](docs/readme/ring-all-reduce.svg) · [Transport results](phase3/figures/p3u5-completion.svg)

**Technical guides** · [Topology diagrams](docs/topologies/README.md) · [Spraypoint](docs/routing/spraypoint.md) · [Shortest paths](docs/routing/shortest-path.md) · [Weights](docs/routing/splits.md) · [Packet simulation](docs/routing/htsim.md)

**Phase reports** (mostly in Korean) · [Study plan](phase0/README.md) · [RNG reproduction](phase1/README.md) · [Failures and expansion](phase2/README.md) · [AI training fabrics](phase3/README.md)

## Paper and citation

*From Path Diversity to Usable Capacity: Evaluating Random-Graph Fabrics for AI Training*

Yeongpil Yoon · [v1.2.0](https://github.com/restack/graph-fabric-lab/releases/tag/v1.2.0) · 20 pages · 6 figures · 13 tables · [LaTeX sources](paper/)

The citation below covers the paper, code and results through P3-U19. The [v1.1.0 release](https://github.com/restack/graph-fabric-lab/releases/tag/v1.1.0) preserves the 17-page edition through P3-U13.

[Released PDF](https://github.com/restack/graph-fabric-lab/releases/download/v1.2.0/graph-fabric-lab-v1.2.0.pdf) · [LaTeX archive](https://github.com/restack/graph-fabric-lab/releases/download/v1.2.0/graph-fabric-lab-v1.2.0-tex.tar.gz) · [SHA-256 checksums](https://github.com/restack/graph-fabric-lab/releases/download/v1.2.0/SHA256SUMS) · [CITATION.cff](CITATION.cff)

```bibtex
@misc{yoon2026graphfabric,
  author        = {Yeongpil Yoon},
  title         = {From Path Diversity to Usable Capacity: Evaluating Random-Graph Fabrics for {AI} Training},
  year          = {2026},
  note          = {Version 1.2.0},
  url           = {https://github.com/restack/graph-fabric-lab/releases/tag/v1.2.0}
}
```

Claude Code helped implement the software, run experiments, and draft the paper. Codex helped revise the code and manuscript and run follow-up experiments. Yeongpil Yoon reviewed the methods, results, and claims. [Acknowledgements](paper/sections/12-availability.tex)

## License

Code uses Apache-2.0. Documentation, the paper, figures, and result data use CC BY 4.0. [Code license](LICENSE) · [Content license](LICENSES/CC-BY-4.0.txt) · [Third-party notices](NOTICE)
