# graph-fabric-lab

Reproduce the core results of AWS RNG (quasi-random flat datacenter fabric) from public material, then test whether the design holds under AI training fabric conditions.

The full brief is `docs/research-brief.md`. Read it before any work. Its sections 7 (stop conditions) and 9 (out of scope) bind every phase.

## How work runs here

- Sessions run under `/pstack:poteto-mode`. Subagents are `pstack:poteto-agent`, model per `~/.claude/rules/pstack-models.md`.
- One decision log: `decisions.tsv`, append-only, written with the pstack `show-me-your-work` `log.sh` helper. One row per decision or checkpoint, evidence as a path or commit.
- Phase status lives in `docs/status.md`. Update it when a phase starts, stops at a gate, or ends.
- Remote: `origin` is the private repo `github.com/restack/graph-fabric-lab`. Push `main` after each reviewed merge or commit batch. Unit branches stay local until merged. `sources/` tracks only the RNG paper (CC BY 4.0). Press text, talk captions and frames stay local and untracked (`sources/README.md`). On 2026-12-09 the history was rewritten without them and `paper/paper-review.md`. The pre-cleanup history lives in the private `github.com/restack/graph-fabric-lab-archive` and the local bundle `../graph-fabric-lab-history-20261209.bundle`. Never push to the archive. Commit ids written before the rewrite are development ids, and `docs/commit-map.tsv` maps them to published commits.

## Layout

| Path | Contents |
| --- | --- |
| `docs/research-brief.md` | The brief as received. Do not edit. Corrections go in phase outputs. |
| `sources/` | Primary sources. Tracked: the arXiv v3 PDF and its text extraction (CC BY 4.0). Local only: talk transcripts, slide frames, press copies, related PDFs. `sources/README.md` lists every file with its original. |
| `phase0/` | Phase 0 outputs: source cross-check, unknowns, related work, talk slide notes. |
| `phase1/` and later | Code and results per phase, created when the phase starts. |
| `src/rnglab/`, `tests/`, `experiments/`, `scripts/` | Phase 1 onward: the `rnglab` package, its tests, experiment configs, and `scripts/gates.py`. `uv run rnglab run experiments/<x>.yaml` writes `results/<experiment>/<run>/`. |

## Source tags

Every claim in a phase output ends with one tag from brief section 0: `[논문]`, `[발표]`, `[블로그]`, `[기사]`, `[추론]`, `[미확인]`. A `[논문]` claim also names the section, figure, or appendix and the PDF page. Keep "searched and not found" apart from "not searched".

## Code rules (Phase 1 onward)

- Python, managed with `uv`. LP solver: HiGHS first. No paid solver or cloud spend without asking.
- Every experiment reruns with one command, from a config file with explicit seeds, and writes its log next to its output.
- Randomized results report mean, min and max over several seeds.

## Stop gates

Stop and report to the operator at each gate in brief section 7. Phase 0 ends at a gate. Do not start Phase 1 without the operator's go.

## Docs

`docs/experiments/` has one Korean settings page per `experiments/*.yaml`, plus an index. Phase reports link to these pages instead of repeating settings. Text above `<!-- generated:start -->` is hand-written. The block below it and `docs/experiments/README.md` come from `uv run python scripts/docs_experiments.py`. Run it after adding or changing a config or committing a new run, then fill the placeholder in any new page. `tests/test_docs_experiments.py` runs the script's `--check`, so pytest fails while a page is missing, unfinished or stale.
