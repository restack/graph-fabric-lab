"""P3-U19 post-hoc checks, not registered before the run (phase3/notes/u19.md 2.5).

Reads only the committed result.json, so it needs no simulator or checkpoint:

    uv run python scripts/p3u19_posthoc.py [results/p3u19-reps-calibration/<run>/result.json]

For each calibrated experiment it compares htsim_graph (L2) and pinned htsim_uec (L1b) beyond
the registered means: the seed spread of the tail FCT (sd, Levene and two-sample KS p-values),
each run's p99 FCT, and the straggler gap (tail minus p99). It also reports the Spearman
correlation between upstream retransmissions and tail FCT, and the probability that one random
seed puts each sprayer ahead of oblivious. That probability shows how far one recorded seed can
be trusted to rank the sprayers.
"""

import json
import sys
from pathlib import Path

import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
NAME = "p3u19-reps-calibration"
EXPERIMENTS = ("oblivious", "bitmap", "reps", "mixed")


def column(runs: list[dict], layer: str, experiment: str, key: str) -> np.ndarray:
    rows = sorted((r for r in runs if r["layer"] == layer and r["experiment"] == experiment), key=lambda r: r["seed"])
    return np.array([r["stats"][key] for r in rows], dtype=float)


def posthoc(record: dict) -> dict:
    runs = record["result"]["runs"]
    out = {}
    for e in EXPERIMENTS:
        row = {}
        for layer, name in (("L1b", "upstream"), ("L2", "graph")):
            tail, p99 = column(runs, layer, e, "tail_us"), column(runs, layer, e, "p99_us")
            row[name] = {"tail_sd": float(tail.std(ddof=1)), "p99_mean": float(p99.mean()),
                         "p99_sd": float(p99.std(ddof=1)), "straggler_median": float(np.median(tail - p99)),
                         "straggler_max": float((tail - p99).max())}
        g, u = column(runs, "L2", e, "tail_us"), column(runs, "L1b", e, "tail_us")
        row["levene_p"] = float(stats.levene(g, u).pvalue)
        row["ks_p"] = float(stats.ks_2samp(g, u).pvalue)
        row["p99_diff_us"] = row["graph"]["p99_mean"] - row["upstream"]["p99_mean"]
        out[e] = row
    rtx = {}
    for e in ("oblivious", "reps"):
        rows = sorted((r for r in runs if r["layer"] == "L1b" and r["experiment"] == e), key=lambda r: r["seed"])
        rho, p = stats.spearmanr([r["stats"]["tail_us"] for r in rows], [r["summary"]["rtx"] for r in rows])
        rtx[e] = {"spearman": float(rho), "p": float(p)}
    ahead = {}
    for layer, name in (("L1b", "upstream"), ("L2", "graph")):
        base = column(runs, layer, "oblivious", "tail_us")
        ahead[name] = {e: float((column(runs, layer, e, "tail_us")[:, None] < base[None, :]).mean())
                       for e in EXPERIMENTS[1:]}
    return {"experiments": out, "rtx_vs_tail": rtx, "p_ahead_of_oblivious": ahead}


def main(argv: list[str]) -> int:
    path = Path(argv[1]) if len(argv) > 1 else max((ROOT / "results" / NAME).glob("*/result.json"))
    print(path)
    print(json.dumps(posthoc(json.loads(path.read_text())), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
