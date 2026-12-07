"""U3: edge-disjoint paths as per-pair min cuts, Spraypoint against k-shortest paths
(paper §9.2 Figure 12, appendix F.3).

Each case and seed builds one graph. Every Spraypoint setting {p, h, pairs} gets a
Routing on it and the min cut of each pair in its pair set: "all" ordered pairs,
"adjacent" pairs (s a neighbour of t), or N ordered pairs drawn uniformly. A case may set
`destinations: N` to route only N sampled destinations, for graphs too large to route
them all; pairs then end at those. `k_shortest: {k: [...], pairs: N, ties: yen|uniform}`
runs k-shortest paths on N uniform ordered pairs (rnglab.paths.k_shortest; ties defaults
to yen). Settings come from the case or else from the config's top-level `spraypoint`.
`shortest_path: {pairs: ...}` adds ECMP shortest-path routing (rnglab.shortest) on the same graph
and pairs, the comparator Phase 2 adds to Figure 12.

Per seed the result keeps a histogram of min cut values for adjacent and non-adjacent
pairs; summaries give quantiles over pairs as mean, min and max over seeds.
"""

import dataclasses
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from rnglab import graphs
from rnglab.experiments import spread
from rnglab import shortest
from rnglab.paths import k_shortest, min_cut
from rnglab.routing import Routing
from rnglab.spraypoint import SpraypointConfig, build
from rnglab.verify import verify

_K_PAIRS, _SAMPLED_PAIRS, _DESTINATIONS = 1, 2, 3  # rng streams per seed
CLASSES = ("adjacent", "nonadjacent", "all")


def run(config: dict, log) -> dict:
    processes = config.get("processes", 1)
    with ProcessPoolExecutor(processes) as pool:
        cases = {case["name"]: _case(case, config, pool, processes, log) for case in config["cases"]}
    return {"cases": cases}


def _case(case: dict, config: dict, pool, processes: int, log) -> dict:
    n, d = case["n"], case["d"]
    settings = case.get("spraypoint", config.get("spraypoint", []))
    spray_runs = {_setting_name(s): [] for s in settings}
    k_runs: dict[int, list] = {}
    sp_runs = []
    degrees = []
    for seed in config["seeds"]:
        topo = graphs.make(case.get("graph", "random_regular"), n, d, seed)
        degrees.append(float(topo.degree.mean()))
        routed = _route_only(topo, case.get("destinations", "all"), seed)
        for setting in settings:
            name = _setting_name(setting)
            t0 = time.perf_counter()
            routing = build(routed, SpraypointConfig(p=setting["p"], h=setting["h"], seed=seed))
            t1 = time.perf_counter()
            report = verify(routed, routing)
            t2 = time.perf_counter()
            s, t = _pairs(routed, setting.get("pairs", "all"), np.random.default_rng([seed, _SAMPLED_PAIRS]))
            cuts = _cuts(pool, processes, topo, routing, s, t)
            t3 = time.perf_counter()
            run = {"seed": seed, "ell": routing.meta["ell"], "verify_ok": report.ok, "violations": report.violations,
                   "build_s": t1 - t0, "verify_s": t2 - t1, "min_cut_s": t3 - t2,
                   **_histograms(topo, d, s, t, cuts)}
            spray_runs[name].append(run)
            log.info("%s %s seed %d: %d pairs, median adjacent %s non-adjacent %s, verify %s, build %.1fs cut %.1fs",
                     case["name"], name, seed, s.size, _median(run["hist_adjacent"]),
                     _median(run["hist_nonadjacent"]), report.ok, t1 - t0, t3 - t2)
        if "shortest_path" in case:
            t0 = time.perf_counter()
            routing = shortest.build(routed)
            t1 = time.perf_counter()
            report = verify(routed, routing)
            t2 = time.perf_counter()
            s, t = _pairs(routed, case["shortest_path"].get("pairs", "all"),
                          np.random.default_rng([seed, _SAMPLED_PAIRS]))
            cuts = _cuts(pool, processes, topo, routing, s, t)
            t3 = time.perf_counter()
            run = {"seed": seed, "verify_ok": report.ok, "violations": report.violations, "build_s": t1 - t0,
                   "verify_s": t2 - t1, "min_cut_s": t3 - t2, "max_next_hops": int(routing.next_hop.shape[2]),
                   **_histograms(topo, d, s, t, cuts)}
            sp_runs.append(run)
            log.info("%s shortest path seed %d: %d pairs, median adjacent %s non-adjacent %s, verify %s, "
                     "build %.1fs cut %.1fs", case["name"], seed, s.size, _median(run["hist_adjacent"]),
                     _median(run["hist_nonadjacent"]), report.ok, t1 - t0, t3 - t2)
        if "k_shortest" in case:
            spec = case["k_shortest"]
            s, t = _pairs(topo, spec["pairs"], np.random.default_rng([seed, _K_PAIRS]))
            t0 = time.perf_counter()
            parts = _chunked(pool, processes, k_shortest, (topo,), s, t, (spec["k"], spec.get("ties", "yen"), seed))
            elapsed = time.perf_counter() - t0
            for k in spec["k"]:
                out = {key: np.concatenate([part[k][key] for part in parts]) for key in ("min_cut", "routers", "paths")}
                run = {"seed": seed, "elapsed_s": elapsed, "min_paths_found": int(out["paths"].min()),
                       "routers_per_path": float(out["routers"].sum() / out["paths"].sum()),
                       **_histograms(topo, d, s, t, out["min_cut"])}
                k_runs.setdefault(k, []).append(run)
                log.info("%s %d-shortest seed %d: %d pairs, median %s, %.1fs", case["name"], k, seed, s.size,
                         _median(np.add(run["hist_adjacent"], run["hist_nonadjacent"])), elapsed)
    result = {**case, "mean_degree": spread(degrees),
              "spraypoint": {name: {**setting, **_summarize(runs)} for setting, (name, runs)
                             in zip(settings, spray_runs.items())}}
    if sp_runs:
        result["shortest_path"] = {**case["shortest_path"], **_summarize(sp_runs)}
    if k_runs:
        spec = case["k_shortest"]
        result["k_shortest"] = {"ties": spec.get("ties", "yen"), "pairs": spec["pairs"],
                                **{str(k): _summarize(runs) for k, runs in k_runs.items()}}
    return result


def _setting_name(setting: dict) -> str:
    return f"p{setting['p']}-h{setting['h']}"


def _route_only(topo, destinations, seed: int):
    """The topology with endpoints cut to N sampled destinations, or unchanged for "all".
    Spraypoint builds one routing row per endpoint and rows do not depend on each other."""
    if destinations == "all":
        return topo
    rng = np.random.default_rng([seed, _DESTINATIONS])
    mask = np.zeros(topo.n, dtype=bool)
    mask[rng.choice(np.flatnonzero(topo.endpoint), size=destinations, replace=False)] = True
    return dataclasses.replace(topo, endpoint=mask)


def _pairs(topo, spec, rng) -> tuple[np.ndarray, np.ndarray]:
    """(sources, targets) ending at the topology's endpoints, grouped by target."""
    dsts = np.flatnonzero(topo.endpoint)
    if spec == "all":
        s = np.tile(np.arange(topo.n), dsts.size)
        t = np.repeat(dsts, topo.n)
        keep = s != t
        return s[keep], t[keep]
    if spec == "adjacent":
        return np.concatenate([topo.neighbors(x) for x in dsts]).astype(np.int64), np.repeat(dsts, topo.degree[dsts])
    t = rng.choice(dsts, size=spec)
    s = rng.integers(0, topo.n - 1, size=spec)
    s += s >= t  # uniform over the n - 1 nodes other than t
    order = np.argsort(t, kind="stable")
    return s[order], t[order]


def _chunked(pool, processes: int, fn, head: tuple, s: np.ndarray, t: np.ndarray, tail: tuple = ()):
    """fn(*head, s_chunk, t_chunk, *tail) over contiguous chunks in the pool. Arrays come
    back concatenated; anything else comes back as the list of chunk results."""
    chunks = [c for c in np.array_split(np.arange(s.size), 3 * processes) if c.size]
    parts = list(pool.map(fn, *zip(*[(*head, s[c], t[c], *tail) for c in chunks])))
    return np.concatenate(parts) if isinstance(parts[0], np.ndarray) else parts


def _cuts(pool, processes: int, topo, routing: Routing, s: np.ndarray, t: np.ndarray) -> np.ndarray:
    """min_cut over contiguous chunks, each worker sent only the routing rows of its chunk's targets."""
    chunks = [c for c in np.array_split(np.arange(s.size), 3 * processes) if c.size]
    jobs = []
    for c in chunks:
        rows = np.unique(routing.dst_index[t[c]])
        dst_index = np.full(topo.n, -1, dtype=np.int32)
        dst_index[routing.destinations[rows]] = np.arange(rows.size, dtype=np.int32)
        part = Routing(level=routing.level[rows], next_hop=routing.next_hop[rows], first_hop=routing.first_hop,
                       dst_index=dst_index, meta=routing.meta)
        jobs.append((topo, part, s[c], t[c]))
    return np.concatenate(list(pool.map(min_cut, *zip(*jobs))))


def _histograms(topo, d: int, s: np.ndarray, t: np.ndarray, cuts: np.ndarray) -> dict:
    arc_keys = topo.arc_src.astype(np.int64) * topo.n + topo.nbr
    keys = s * topo.n + t
    pos = np.minimum(np.searchsorted(arc_keys, keys), arc_keys.size - 1)
    adjacent = arc_keys[pos] == keys
    return {"pairs": int(s.size),
            "hist_adjacent": np.bincount(cuts[adjacent], minlength=d + 1).tolist(),
            "hist_nonadjacent": np.bincount(cuts[~adjacent], minlength=d + 1).tolist()}


def _summarize(runs: list[dict]) -> dict:
    out = {}
    for cls in CLASSES:
        hists = [np.add(r["hist_adjacent"], r["hist_nonadjacent"]) if cls == "all" else np.array(r[f"hist_{cls}"])
                 for r in runs]
        if not all(h.sum() for h in hists):
            continue
        values = [np.repeat(np.arange(h.size), h) for h in hists]
        quantiles = np.array([np.quantile(v, [0.25, 0.5, 0.75]) for v in values])
        cdfs = np.array([np.cumsum(h) / h.sum() for h in hists])
        out[cls] = {
            "pairs": spread([h.sum() for h in hists]),
            "mean": spread([v.mean() for v in values]),
            "q1": spread(quantiles[:, 0]),
            "median": spread(quantiles[:, 1]),
            "q3": spread(quantiles[:, 2]),
            "min": spread([v.min() for v in values]),
            "max": spread([v.max() for v in values]),
            "cdf": {str(x): spread(cdfs[:, x]) for x in range(cdfs.shape[1])},
        }
    keys = [k for k in runs[0] if not k.startswith("hist_") and k not in ("seed", "violations")]
    numeric = [k for k in keys if isinstance(runs[0][k], (int, float)) and not isinstance(runs[0][k], bool)]
    out |= {k: spread([r[k] for r in runs]) for k in numeric}
    if "verify_ok" in runs[0]:
        out["verify_ok_all"] = all(r["verify_ok"] for r in runs)
    out["per_seed"] = runs
    return out


def _median(hist) -> float:
    hist = np.asarray(hist)
    return float(np.median(np.repeat(np.arange(hist.size), hist))) if hist.sum() else float("nan")
