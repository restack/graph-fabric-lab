"""P2-U1 limiter check: what bounds each failure state's LP r, without solving an LP.

Rebuilds every state of the newest results/p2u1-link-failures run (same failure draws, same
routing builder) and computes lower bounds on r that no routing can beat:
  fat tree: the pod cut on the failed graph, the largest of (demand leaving or entering a pod)
            / (its surviving aggregation-spine links) and (a ToR's demand) / (its surviving uplinks);
  RNG:      the node cut, a ToR's own demand over its surviving links, and the path bound,
            sum(demand x fewest Spraypoint hops) / (2 x surviving links), the r at which the
            shortest paths the routing allows fill every link.
It writes result.json beside this file (print output goes to run.log by hand) and prints, per panel, fabric and x, the mean of
LP r / bound over trials: 1 means that bound sets r.

    uv run python results/p2u1-limiter/limiter.py [result.json]
"""

import json
import sys
from pathlib import Path

import numpy as np

from rnglab import traffic
from rnglab.experiments.link_failures import _fabric, failed_links
from rnglab.failures import fail
from rnglab.verify import pointing_depths

HERE = Path(__file__).resolve().parent
RUNS = HERE.parent / "p2u1-link-failures"


def pod_cut(topo, tr) -> float:
    m = topo.meta["base"] if topo.meta["generator"] == "fail" else topo.meta
    tors, per_pod, aggs = m["tor"], m["tors_per_pod"], m["aggregation"]
    want = traffic.demand(tr, topo.capacity)
    pod_of = np.full(topo.n, -1)
    pod_of[:tors] = np.arange(tors) // per_pod
    pod_of[tors:tors + aggs] = np.arange(aggs) // m["aggregation_per_pod"]
    up = (topo.arc_src >= tors) & (topo.arc_src < tors + aggs) & (topo.nbr >= tors + aggs)
    pod_links = np.bincount(pod_of[topo.arc_src[up]], weights=topo.arc_capacity[up], minlength=tors // per_pod)
    cross = pod_of[tr.src] != pod_of[tr.dst]
    out = np.bincount(pod_of[tr.src[cross]], weights=want[cross], minlength=pod_links.size) / pod_links
    into = np.bincount(pod_of[tr.dst[cross]], weights=want[cross], minlength=pod_links.size) / pod_links
    links = topo.link_degree[:tors]
    tor = max((np.bincount(tr.src, weights=want, minlength=tors) / links).max(),
              (np.bincount(tr.dst, weights=want, minlength=tors) / links).max())
    return {"pod": float(max(out.max(), into.max())), "tor": float(tor)}


def rng_bounds(topo, routing, tr) -> dict:
    want = traffic.demand(tr, topo.capacity)
    shortest, _, acyclic = pointing_depths(routing)
    assert acyclic
    rows = routing.dst_index[tr.dst]
    hops = np.empty(tr.src.size)
    for i, (s, row) in enumerate(zip(tr.src, rows)):
        hops[i] = 1 + shortest[row, topo.neighbors(s)].min()
    deg = topo.link_degree
    node = max((np.bincount(tr.src, weights=want, minlength=topo.n) / deg).max(),
               (np.bincount(tr.dst, weights=want, minlength=topo.n) / deg).max())
    return {"node": float(node), "path": float((want * hops).sum() / topo.arc_capacity.sum()),
            "mean_hops": float((want * hops).sum() / want.sum()), "min_degree": int(deg.min())}


def main() -> int:
    run = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else sorted(RUNS.glob("*/result.json"))[-1]
    record = json.loads(run.read_text())
    config, res = record["config"], record["result"]
    seed = config["seeds"][0]
    out = []
    for s in res["states"]:
        panel = config["panels"][s["panel"]]
        base, route = _fabric(panel[s["fabric"]], seed)
        lost = failed_links(base, seed, panel["pattern"], s["fabric"], s["x"], s["trial"]) if s["x"] else []
        topo = fail(base, links=lost) if s["x"] else base
        tr = traffic.PATTERNS[panel["pattern"]](np.flatnonzero(base.endpoint), panel["f"], tuple(s["traffic_seed"]))
        bounds = pod_cut(topo, tr) if s["fabric"] == "fat_tree" else rng_bounds(topo, route(topo), tr)
        out.append({k: s[k] for k in ("panel", "fabric", "x", "trial")} | {"lp_r": s["lp"]["r"], **bounds})
        print(out[-1], flush=True)
    if len(sys.argv) == 1:
        (HERE / "result.json").write_text(json.dumps({"run": str(run.relative_to(HERE.parents[1])), "states": out},
                                                      indent=1) + "\n")
    print("\npanel fabric x: mean LP r / bound over trials (min degree for RNG)")
    for panel in config["panels"]:
        for fabric in ("fat_tree", "rng"):
            keys = ("pod", "tor") if fabric == "fat_tree" else ("node", "path", "mean_hops", "min_degree")
            for x in config["fractions"]:
                here = [o for o in out if o["panel"] == panel and o["fabric"] == fabric and o["x"] == x]
                cells = [f"{k} {np.mean([o['lp_r'] / o[k] for o in here]):.4f}" for k in keys[:2]]
                cells += [f"{k} {np.mean([o[k] for o in here]):.3f}" for k in keys[2:]]
                print(panel, fabric, x, ", ".join(cells))
    return 0


if __name__ == "__main__":
    sys.exit(main())
