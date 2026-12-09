"""P3-U7 check 1: per-rail Clos against the rail fat tree and the smallest 1:1 RNG (review M2).

For every size {gpus, ports} in `sizes`: aifabric.per_rail_clos and aifabric.rail_fat_tree, their counts,
and checks on the Clos: switches equal the closed form (3G/P with two-tier planes, 5G/P with three), no
link joins two planes, every port is used. Routing is shortest-path ECMP. LP r (oversub.lp) and ECMP r on
rail-aligned traffic, one matrix per seed:
  leaf permutation:   each plane's leaves deranged; NIC j of leaf u sends to NIC j of u's partner.
  server permutation: a derangement sigma of servers; GPU (k, r) sends to GPU (sigma(k), r).
`cross_rail` reports whether a GPU pair on two rails has a path (it should not). `collectives` are
packet-sim workload specs (htsim_transport._workload, the very traffic P3-U4 to P3-U6 simulated) LP'd on
the Clos of `collectives_size`; the switch-permutation workload is cross-rail, so for it the result is
the share of its fabric demand that a path serves. `rng_search` is a P3-U1 result.json: its smallest 1:1
RNG per size and placement (h set [2, 4], the trimmed design when there is one) fills the cost table.
"""

import json
from pathlib import Path

import numpy as np

from rnglab import aifabric, attachment, oversub, shortest
from rnglab.experiments.htsim_transport import _workload
from rnglab.traffic import GpuTraffic, derangement
from rnglab.verify import verify


def run(config: dict, log) -> dict:
    rng_answers = _rng_answers(json.loads(Path(config["rng_search"]).read_text()))
    sizes = [_size(spec, config, rng_answers, log) for spec in config["sizes"]]
    out = {"sizes": sizes}
    if config.get("collectives"):
        out["collectives"] = _collectives(config, log)
    return out


def leaf_permutation(topo, att, seed) -> GpuTraffic:
    m = topo.meta["plane_switches"]
    leaves, per_leaf = np.unique(att.switch, return_counts=True)
    nics = np.argsort(att.switch, kind="stable").reshape(leaves.size, per_leaf[0])
    partner = np.empty_like(nics)
    rng = np.random.default_rng(seed)
    for plane in np.unique(leaves // m):
        rows = np.flatnonzero(leaves // m == plane)
        partner[rows] = nics[rows[derangement(rows.size, rng)]]
    return _flows(nics.ravel(), partner.ravel(), {"collective": "rail_leaf_permutation", "seed": seed})


def server_permutation(att, seed) -> GpuTraffic:
    sigma = derangement(att.servers, np.random.default_rng(seed))
    g = np.arange(att.gpus)
    return _flows(g, sigma[att.server] * att.gpus_per_server + att.rail,
                  {"collective": "rail_server_permutation", "seed": seed})


def _size(spec: dict, config: dict, rng_answers: dict, log) -> dict:
    gpus, ports = spec["gpus"], spec["ports"]
    topo, att = aifabric.per_rail_clos(gpus, ports)
    tree = aifabric.counts(*aifabric.rail_fat_tree(gpus, ports))
    clos = aifabric.counts(topo, att)
    m = topo.meta["plane_switches"]
    three = "aggregation" in topo.meta["plane_tiers"]
    closed = (5 if three else 3) * gpus // ports
    routing = shortest.build(topo)
    lps = []
    for seed in config["seeds"]:
        for name, flows in (("leaf_permutation", leaf_permutation(topo, att, seed)),
                            ("server_permutation", server_permutation(att, seed))):
            tr = attachment.switch_traffic(att, flows)
            lp = oversub.lp(topo, routing, tr, **config["lp"])
            lps.append({"traffic": name, "seed": seed, "pairs": int(tr.src.size), "lp_r": lp.r,
                        "lp_status": lp.status, "columns": lp.size["columns"],
                        "ecmp_r": oversub.ecmp(topo, routing, tr).r})
    a, b = 0, att.gpus_per_server + 1  # server 0 rail 0 to server 1 rail 1
    cross = attachment.switch_traffic(att, _flows([a], [b], {}))
    row = {"gpus": gpus, "ports": ports, "per_rail_clos": clos, "rail_fat_tree": tree, "closed_form": closed,
           "plane_tiers": topo.meta["plane_tiers"], "plane_switches": m,
           "inter_plane_links": int(np.sum(topo.arc_src // m != topo.nbr // m)),
           "all_ports_used": bool(np.all(topo.link_degree + topo.capacity == ports)),
           "verify_ok": verify(topo, routing).ok,
           "cross_rail_routable": bool(oversub.routable(topo, routing, cross)[0]), "lps": lps,
           "rng": {pl: rng_answers.get((ports, gpus, pl)) for pl in ("rail", "per_rack")}}
    rngs = [v for v in row["rng"].values() if v]
    best = min(rngs, key=lambda v: v["switches"]) if rngs else None
    row["smallest_rng"] = best
    if best:
        row["ratios"] = {"clos_over_rng_switches": clos["switches"] / best["switches"],
                         "rng_over_tree_switches": best["switches"] / tree["switches"],
                         "clos_over_tree_switches": clos["switches"] / tree["switches"],
                         "clos_over_rng_links": clos["links"] / best["links"]}
    worst = max(max(r["lp_r"], r["ecmp_r"]) for r in lps)
    log.info("%d GPUs x %d ports: per-rail Clos %d switches (closed form %d, plane %s), tree %d, smallest 1:1 RNG %s; "
             "inter-plane links %d; worst LP/ECMP r %.9f; cross-rail routable %s", gpus, ports, clos["switches"], closed,
             topo.meta["plane_tiers"], tree["switches"], best and best["switches"], row["inter_plane_links"], worst,
             row["cross_rail_routable"])
    return row


def _collectives(config: dict, log) -> list[dict]:
    size = config["collectives_size"]
    topo, att = aifabric.per_rail_clos(size["gpus"], size["ports"])
    routing = shortest.build(topo)
    out = []
    for name, spec in config["collectives"].items():
        for seed in config["seeds"]:
            for k, flows in enumerate(_workload(att, spec, 1, seed)[0]):
                tr = attachment.switch_traffic(att, flows)
                ok = oversub.routable(topo, routing, tr)
                demand = tr.rate * topo.capacity[tr.src]
                row = {"workload": name, "seed": seed, "part": k, "pairs": int(tr.src.size),
                       "routable_share": float(demand[ok].sum() / demand.sum())}
                if ok.all():
                    lp = oversub.lp(topo, routing, tr, **config["lp"])
                    row |= {"lp_r": lp.r, "lp_status": lp.status, "ecmp_r": oversub.ecmp(topo, routing, tr).r}
                out.append(row)
                log.info("%s seed %d part %d on the per-rail Clos: %d switch pairs, routable share %.4f, LP r %s, "
                         "ECMP r %s", name, seed, k, row["pairs"], row["routable_share"], row.get("lp_r"),
                         row.get("ecmp_r"))
    return out


def _rng_answers(search: dict) -> dict:
    """{(ports, gpus, placement): counts and design} of P3-U1's h-set [2, 4] answers."""
    out = {}
    for case in search["result"]["cases"]:
        c = case["case"]
        if c["placement"] == "figure14" or list(c["hs"]) != [2, 4] or not case["found"]:
            continue
        final = case.get("trimmed") or case["found"]
        out[(c["ports"], c["endpoints"], c["placement"])] = {
            **final["counts"], "d": final["d"], "c_lo": final["c_lo"], "c_hi": final["c_hi"],
            "p": final["routing"]["p"], "h": final["routing"]["h"], "r_worst": final["routing"]["r_feasible"]["max"]}
    return out


def _flows(src, dst, meta: dict) -> GpuTraffic:
    src, dst = np.asarray(src, dtype=np.int32), np.asarray(dst, dtype=np.int32)
    return GpuTraffic(src=src, dst=dst, bytes=np.ones(src.size), meta=meta)
