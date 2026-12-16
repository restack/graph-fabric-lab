# graph-fabric-lab

[**Paper · PDF**](https://github.com/restack/graph-fabric-lab/releases/download/v1.1.0/graph-fabric-lab-v1.1.0.pdf) · [v1.1.0 release](https://github.com/restack/graph-fabric-lab/releases/tag/v1.1.0) · [Slides](https://restack.github.io/graph-fabric-lab/slides/) · [Experiments](docs/experiments/README.md) · [Evidence by claim](paper/CLAIMS.md) · [한국어 가이드](docs/README.md)

Can a random graph carry AI training traffic with fewer switches than a Clos network? We rebuilt [AWS’s RNG](https://arxiv.org/abs/2604.15261), a flat network of rack switches, from public sources and tested it on simulated training jobs.

At **20,480 and 81,920 GPUs**, the two RNG designs used **27.6% fewer switches** than the balanced Clos layouts. On one simulated rail, the RNG took **0.70–0.96×** as long as Clos when it weighted paths for each job and **1.21–1.50×** as long when it spread traffic evenly.

<img src="docs/readme/rail-packet-times.svg" width="100%" alt="Mean RNG time divided by Clos time. At 20,480 GPUs, job-specific weights versus even spray gave 0.961 versus 1.464 for ring all-reduce and 0.764 versus 1.293 for MoE all-to-all. At 81,920 GPUs the ratios were 0.959 versus 1.500 and 0.699 versus 1.211.">

Each point averages three paired time ratios on one of eight independent network planes. Clos used even spray throughout these runs. The weighted RNG needed the job’s traffic matrix in advance. Timings exclude computing and installing the weights.

[Packet measurements](phase3/notes/u11.md) · [4,096-GPU comparison](docs/readme/ring-all-reduce.svg) · [Transport results](phase3/figures/p3u5-completion.svg)

## What changed in v1.1.0

- **Switch counts.** Up to **4P² GPUs**, a separate Clos per rail used the fewest switches among the designs tested for rail-local traffic, where *P* is the port count per switch. Above that boundary, adversarial traffic overloaded both initial RNG designs. The [enlarged designs](docs/experiments/p3u8-crossover-audit.md) passed those samples and retained the 27.6% savings shown above.
- **Capacity at 131,072 GPUs.** One RNG spanning all rails used 4,176 switches against an ideal Clos count of 5,120. All seven [random-sample linear programs](docs/experiments/p3u8-resume-131072.md) reached optimality. Seven of nine [adversarial permutations](phase3/notes/u12.md) passed. Two solver results were inconclusive, so worst-case capacity remains open. The [262,144-GPU test](docs/experiments/p3u8-resume-262144.md) hit its one-hour limit.
- **Priority flow control.** At 1,024 GPUs, seven RNG channels blocked one another for a full millisecond on one seed. A later exploratory window found a six-channel cycle on another seed. The [queue traces](phase3/notes/u13.md) show how the stalls persisted during those windows. They cannot establish permanent deadlock.

[Design map](paper/sections/08-design-map.tex) · [Switch-count crossover](phase3/notes/u8.md) · [Link failures](phase3/notes/u10.md) · [Changes since v1.0.1](https://github.com/restack/graph-fabric-lab/compare/v1.0.1...v1.1.0)

## Reproduce a result

With [uv](https://docs.astral.sh/uv/) installed, run this from the repository root to reconstruct the switch counts in Figure 14 of the AWS paper.

```sh
uv run rnglab run experiments/u5-figure14.yaml
```

Open the [generated figure](phase1/figures/u5-figure14.svg) or inspect the printed run directory for `config.yaml`, `run.log` and `result.json`. Choose another YAML file from the [experiment index](docs/experiments/README.md) to run a different study.

Capacity tests use HiGHS. In v1.1.0, `tier_crossover` and `adversarial_audit` can reuse saved LP checkpoints with `--resume-from <run-directory>`. For packet simulations, run [the uet-htsim build script](third_party/uet-htsim/build.sh) first.

| Command | Purpose |
| --- | --- |
| `uv run pytest` | Run the software tests. |
| `uv run python scripts/gates.py` | Check recorded results against the study’s decision rules. |
| `cd paper && tectonic -X compile main.tex` | Build the paper from the tracked sources. |

At **v1.1.0**, all 723 software tests passed and 266 of 290 research and software checks passed. The gate command exits with status 1 for the 24 unmet checks. [Gate analysis](docs/research-gates-analysis.md) · [Reproduction gaps](phase1/README.md) · [Decisions](decisions.tsv) · [Audit logs](.audit/) · [Development-to-release commit map](docs/commit-map.tsv)

**Technical guides** · [Topology diagrams](docs/topologies/README.md) · [Spraypoint routing](docs/routing/spraypoint.md) · [Shortest-path routing](docs/routing/shortest-path.md)

**Phase reports** (mostly in Korean) · [Study plan](phase0/README.md) · [RNG reproduction](phase1/README.md) · [Failures and expansion](phase2/README.md) · [AI training fabrics](phase3/README.md)

## Paper and citation

*From Path Diversity to Usable Capacity: Evaluating Random-Graph Fabrics for AI Training*

Yeongpil Yoon · v1.1.0 · 17 pages · 6 figures · 10 tables

[PDF](paper/main.pdf) · [LaTeX archive](https://github.com/restack/graph-fabric-lab/releases/download/v1.1.0/graph-fabric-lab-v1.1.0-tex.tar.gz) · [Source tree](paper/) · [SHA-256 checksums](https://github.com/restack/graph-fabric-lab/releases/download/v1.1.0/SHA256SUMS) · [CITATION.cff](CITATION.cff)

```bibtex
@misc{yoon2026graphfabric,
  author        = {Yeongpil Yoon},
  title         = {From Path Diversity to Usable Capacity: Evaluating Random-Graph Fabrics for {AI} Training},
  year          = {2026},
  note          = {Version 1.1.0},
  url           = {https://github.com/restack/graph-fabric-lab/releases/tag/v1.1.0}
}
```

Claude Code helped implement the software, run experiments, and draft the paper. Codex helped revise the code and manuscript and run follow-up experiments. Yeongpil Yoon reviewed the methods, results, and claims. [Acknowledgements](paper/sections/12-availability.tex)

## License

Code uses Apache-2.0. Documentation, the paper, figures, and result data use CC BY 4.0. [Code license](LICENSE) · [Content license](LICENSES/CC-BY-4.0.txt) · [Third-party notices](NOTICE)
