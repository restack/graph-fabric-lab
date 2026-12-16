"""P3-U18 post-hoc: is r* exactly 1 at the outside relays with 16 GPU racks?

The registered run (unrestricted_flow) bracketed every outside case in 1 <= r* <= 1 + 2e-10. Its min-r
vertex saturates most links, so the float certificate cannot be rounded to exactly 1. This kind builds
a different flow on the same pinned P3-U14 inputs:

- each relay's own traffic takes exactly one unit on every residual relay link: a relay R sending to t
  puts 1 on each arc (R, v) and leaves a unit demand v -> t; traffic s -> R leaves s -> u for each arc
  (u, R); relay-to-relay traffic pairs R's out-neighbours with the target's in-neighbours by a
  min-hop assignment. A unit whose two ends coincide needs no further link.
- everything else, the unit demands included, routes on the residual graph without the relays: the
  rest LP min rho (rnglab.mcflow), with its own exact bracket.

Composing the two gives a flow on the original residual graph with load exactly 1 on relay links and
at most rho_up elsewhere. When rho_up < 1, its exact peak is 1, which with the relay cut proves r* = 1.
"""

from collections import defaultdict
from fractions import Fraction
from importlib.metadata import version

import numpy as np
from scipy.optimize import linear_sum_assignment
from scipy.sparse import csr_array
from scipy.sparse.csgraph import shortest_path

from rnglab import mcflow
from rnglab.experiments import unrestricted_flow


def split(net: mcflow.Network, relays: set[int]):
    """(rest network, units). A unit is (src, dst, demand, prefix, suffix): the rest network carries
    src -> dst and the original commodity's path is prefix + rest path + suffix. Units with src == dst
    are kept out of the rest network and use only relay links."""
    arcs = list(zip(net.tail.tolist(), net.head.tolist()))
    keep = [(u, v) for u, v in arcs if u not in relays and v not in relays]
    out_nbr = {r: sorted(v for u, v in arcs if u == r) for r in relays}
    in_nbr = {r: sorted(u for u, v in arcs if v == r) for r in relays}
    if relays & {v for r in relays for v in out_nbr[r] + in_nbr[r]}:
        raise ValueError("two relays share a link")
    tail, head = (np.array(x, dtype=np.int64) for x in zip(*keep))
    hops = shortest_path(csr_array((np.ones(len(keep)), (tail, head)), shape=(net.n, net.n)), unweighted=True)
    units = []
    for s, t, d in zip(net.src.tolist(), net.dst.tolist(), net.demand.tolist()):
        if s in relays and t in relays:
            a, b = out_nbr[s], in_nbr[t]
            if len(a) != d or len(b) != d:
                raise ValueError("relay-to-relay demand does not fill the relay links")
            rows, cols = linear_sum_assignment(hops[np.ix_(a, b)])
            units += [(a[i], b[j], 1, (s,), (t,)) for i, j in zip(rows, cols)]
        elif s in relays:
            if len(out_nbr[s]) != d:
                raise ValueError("relay demand does not fill its links")
            units += [(v, t, 1, (s,), ()) for v in out_nbr[s]]
        elif t in relays:
            if len(in_nbr[t]) != d:
                raise ValueError("relay demand does not fill its links")
            units += [(s, u, 1, (), (t,)) for u in in_nbr[t]]
        else:
            units.append((s, t, d, (), ()))
    routed = [u for u in units if u[0] != u[1]]
    src, dst, demand = (np.array(x, dtype=np.int64) for x in zip(*[(a, b, d) for a, b, d, _, _ in routed]))
    rest = mcflow.Network(net.n, tail, head, np.ones(len(keep), dtype=np.int64), src, dst, demand)
    return rest, units


def compose(net: mcflow.Network, units, rest_paths: list[str]) -> list[str]:
    """Encoded paths per original commodity: each rest commodity's weights scaled exactly to its demand
    and wrapped in its relay links."""
    routes = defaultdict(list)
    rest_iter = iter(rest_paths)
    for a, b, d, prefix, suffix in units:
        key = ((prefix or (a,))[0], (suffix or (b,))[-1])
        if a == b:
            routes[key].append((prefix + (a,) + suffix, Fraction(d)))
            continue
        decoded = mcflow.decode_paths(next(rest_iter))
        total = sum(w for _, w in decoded)
        routes[key] += [(prefix + path + suffix, w * d / total) for path, w in decoded]
    if next(rest_iter, None) is not None:
        raise ValueError("more rest commodities than routed units")
    return [mcflow.encode_paths([(p, str(w)) for p, w in routes[(s, t)]])
            for s, t in zip(net.src.tolist(), net.dst.tolist())]


def measure(net: mcflow.Network, relays: set[int], config: dict) -> dict:
    lp = config["lp"]
    rest, units = split(net, relays)
    sol = mcflow.solve(rest, solver=lp["solver"], crossover=lp["crossover"], tolerance=lp["tolerance"],
                       threads=lp["threads"], time_limit=min(float(lp["time_limit"]), 3600.0))
    row = {"status": sol.status, "rho_lp": sol.r, "size": sol.size, "stats": sol.stats,
           "units": len(units), "direct_units": sum(a == b for a, b, *_ in units)}
    if not np.isfinite(sol.r):
        return {**row, "exact_one": False}
    cert = mcflow.certify(rest, sol, **config["certificate"])
    row["rho_up"] = mcflow.primal(rest, cert["paths"])["r_up"]
    row["rho_lo"] = mcflow.dual(rest, cert["lengths"])
    paths = compose(net, units, cert["paths"])
    checked = mcflow.primal(net, paths)
    cut = mcflow.cut(net)
    row.update(r_up=checked["r_up"], r_lo_cut=cut, scaled_commodities=checked["scaled_commodities"],
               paths=checked["paths"], exact_one=checked["r_up"] == 1 and cut == 1,
               certificate={"paths": paths})
    return {k: str(v) if isinstance(v, Fraction) else v for k, v in row.items()}


def run(config: dict, log) -> dict:
    if config["policies"] != ["outside"]:
        raise ValueError("relays exist only in the outside policy")
    record = unrestricted_flow.load_source({**config, "policies": ["full", "outside", "inside"]})
    centers = {c["seed"]: set(c["plan"]["centers"]) for c in record["result"]["cases"]
               if c["racks"] == config["gpu_racks"] and c["policy"] == "outside"}
    cases = []
    for case, net, facts in unrestricted_flow.inputs(record, config):
        row = measure(net, centers[case["seed"]], config)
        rho = [float(Fraction(row[k])) if k in row else float("nan") for k in ("rho_lo", "rho_up")]
        log.info("seed %d draw %d: %s, rho %.9f..%.9f, composed r_up %s, exact %s, %.1f s, %.0f MB",
                 case["seed"], case["draw"], row["status"], *rho, row.get("r_up"), row["exact_one"],
                 row["stats"]["solve_s"], row["stats"]["peak_rss_mb"])
        cases.append({**case, "relays": sorted(centers[case["seed"]]), "inputs": facts, **row})
    return {"highs": version("highspy"), "source_run": record["run"],
            "exact_one": sum(c["exact_one"] for c in cases), "cases": cases}
