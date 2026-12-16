# graph-fabric-lab

Can a flat network of rack switches carry AI training traffic as efficiently as a Clos fabric? This lab rebuilds AWS’s RNG from public material, reproduces its published evaluation, and tests it on synthetic training collectives. RNG wires top-of-rack switches into a quasi-random graph. Its Spraypoint routing gives packets several ways to reach the same rack. [Original AWS paper](https://arxiv.org/abs/2604.15261) · [Reproduction results and remaining gaps](phase1/README.md)

On ring all-reduce and mixture-of-experts all-to-all, a fat tree (a Clos fabric) uses its capacity with an even split across paths. Among the splitting and transport schemes tested, only weights computed from the job’s own traffic matrix let the RNG match the fat tree on both collectives. The packet simulation compares a 232-switch RNG with a 320-switch three-tier fat tree spanning all rails. The dashed line marks the fastest time the network interfaces could sustain. [Packet simulation results](phase3/figures/p3u5-completion.svg)

<img src="docs/readme/ring-all-reduce.svg" width="100%" alt="Ring all-reduce on 4,096 GPUs. With an even split, a three-tier fat tree spanning all rails takes 1.17 times the network interface time bound and RNG takes 1.95 times. Job-specific weights bring RNG down to 1.14 times the bound.">

## When each fabric fits

With **eight rails** (independent network planes) and **P ports per switch**, the choice depends on whether each rail fits in two switch tiers.

| For traffic that stays within each rail | What the experiments found |
| --- | --- |
| Up to **4P² GPUs** | A separate Clos per rail has the lowest switch count among the designs tested and carries the collectives with an even split. |
| Above **4P² GPUs** | A separate RNG per rail uses **15–30% fewer switches** than the ideal three-tier per-rail Clos on sampled random permutations under linear-program (LP) splitting. Both first wins failed extra adversarial tests. [Enlarged designs](docs/experiments/p3u8-crossover-audit.md) passed those samples with **27.6% fewer switches** than each balanced Clos we wired in the model. |

Failures preserve that distinction. Job-specific reweighting helps the RNG tolerate random link loss, and reweighting the Clos narrows the gap. The design map also covers traffic that crosses rails. [Full design map](paper/sections/08-design-map.tex) · [Switch-count crossover](phase3/notes/u8.md) · [Failure results](phase3/notes/u10.md)

## Reproduce an experiment

From the repository root, use uv to run the Python package `rnglab`. This example reconstructs the switch-count comparison in the AWS paper from its design equations.

```sh
uv run rnglab run experiments/u5-figure14.yaml
```

The command prints a run directory containing the configuration, log, and `result.json`. Substitute another YAML file to run its experiment. Capacity experiments solve LPs with HiGHS. For packet simulations, first run `third_party/uet-htsim/build.sh` to build uet-htsim with the GraphSwitch overlay. [Experiment settings and run records](docs/experiments/README.md)

Run `uv run pytest` for the software tests and `uv run python scripts/gates.py` to check recorded results against the study’s decision rules. Each hypothesis has a rule registered before its full run. The logs record subsequent changes. Commit ids in run records, logs and the paper come from the development history, which was rewritten to remove third-party copies before release. The commit map gives the published commit for each. [Decisions](decisions.tsv) · [Audit logs](.audit/) · [Commit map](docs/commit-map.tsv)

**Technical guides** · [Topology diagrams](docs/topologies/README.md) · [Spraypoint routing](docs/routing/spraypoint.md) · [Shortest-path routing](docs/routing/shortest-path.md)

**Phase reports** (mostly in Korean) · [Study plan](phase0/README.md) · [RNG reproduction](phase1/README.md) · [Failures and expansion](phase2/README.md) · [AI training fabrics](phase3/README.md)

## Paper and citation

*From Path Diversity to Usable Capacity: Evaluating Random-Graph Fabrics for AI Training*, by Yeongpil Yoon. Build the paper with `cd paper && tectonic -X compile main.tex`. [PDF](paper/main.pdf) · [Slides](https://restack.github.io/graph-fabric-lab/slides/) · [LaTeX source](paper/) · [Claim-to-result index](paper/CLAIMS.md) · [CITATION.cff](CITATION.cff)

To cite the paper and its accompanying experiments, use [version 1.1.0](https://github.com/restack/graph-fabric-lab/releases/tag/v1.1.0).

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
