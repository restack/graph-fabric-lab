"""Audit P3-U18 from its record with code apart from rnglab.mcflow and the experiment module.

Inputs come from the pinned P3-U14 record: residual links are the graph minus the links on the stored
arms, demands are the U14 permutations at 8 per rack. Each stored path certificate is expanded into
per-commodity link flows in exact fractions, conservation is checked at every rack and the largest
directed load must equal the recorded r_up. Each length certificate is scaled to integers and run
through a separate Dijkstra; the bound must equal the recorded r_lo_dual. Verdicts and counts are then
recomputed from the registered thresholds. `python scripts/gate_units/p3u18.py` also re-solves every LP.
"""

import heapq
import json
import math
import re
from collections import Counter, defaultdict
from fractions import Fraction
from hashlib import sha256
from itertools import product
from pathlib import Path

import numpy as np
import yaml

from rnglab.experiments import gpu_slice

UNIT = "P3-U18"
NAME = "p3u18-unrestricted-flow"
ROOT = Path(__file__).resolve().parents[2]
PLAN = {
    "experiment": NAME, "kind": "unrestricted_flow", "seeds": [1, 2, 3, 4, 5],
    "source": {"record": "results/p3u14-gpu-slice/20261216T004522Z-5cf7f75/result.json",
               "sha256": "42c6e347c2d29631d36482d88054fc214d19112bf010e31719171cd4f3b6b255"},
    "fabric": {"n": 128, "d": 24, "nics": 8}, "gpu_racks": 16, "policies": ["full", "outside", "inside"],
    "permutations": [1, 2, 3], "epsilon": 1e-4, "optimality_gap": 1e-6,
    "lp": {"solver": "ipm", "crossover": True, "tolerance": 1e-9, "threads": 1, "time_limit": 3600},
    "certificate": {"denominator": 10000, "digits": 10},
    "checkpoints": "results/p3u18-unrestricted-flow/checkpoints",
}
SPLIT_SLACK = Fraction(1, 10**9)  # r_lo may not exceed what Spraypoint achieved in U14 by more than this


def sha(*arrays) -> str:
    h = sha256()
    for a in arrays:
        h.update(np.asarray(a, dtype="<i8").tobytes())
    return h.hexdigest()


def source(plan):
    blob = (ROOT / plan["source"]["record"]).read_bytes()
    if sha256(blob).hexdigest() != plan["source"]["sha256"]:
        raise ValueError("P3-U14 record changed")
    u14 = json.loads(blob)
    cfg = u14["config"]
    if (u14["git"]["dirty"] is not False or not set(plan["seeds"]) <= set(cfg["seeds"])
            or not set(plan["permutations"]) <= set(cfg["permutations"])
            or not set(plan["policies"]) <= set(cfg["policies"]) or plan["gpu_racks"] not in cfg["gpu_racks"]
            or any(cfg["fabric"][k] != v for k, v in plan["fabric"].items())):
        raise ValueError("P3-U14 record does not hold this sample")
    return u14


def rebuild(u14, plan):
    """{(seed, policy, draw): (arcs, commodities, facts)} from the U14 graphs, stored arms and permutations."""
    cfg, m = u14["config"], plan["gpu_racks"]
    stored = {(c["seed"], c["racks"], c["policy"]): c for c in u14["result"]["cases"]}
    out = {}
    for seed in plan["seeds"]:
        topo = gpu_slice.fabric(cfg, seed)
        links = {(int(u), int(v)) for u, v in zip(np.repeat(np.arange(topo.n), np.diff(topo.indptr)), topo.nbr)
                 if u < v}
        if len(links) * 2 != cfg["fabric"]["n"] * cfg["fabric"]["d"]:
            raise ValueError("graph is not d-regular and simple")
        for policy in plan["policies"]:
            case = stored[(seed, m, policy)]
            removed = []
            for arms in case["plan"].get("arms", []):
                for path in arms:
                    removed += [(min(a, b), max(a, b)) for a, b in zip(path, path[1:])]
            if len(set(removed)) != len(removed) or not set(removed) <= links or len(removed) != case["plan"]["links"]:
                raise ValueError(f"seed {seed} {policy}: stored arms reuse or invent links")
            residual = sorted(links - set(removed))
            arcs = sorted([(u, v) for u, v in residual] + [(v, u) for u, v in residual])
            rows = {row["draw"]: row for row in case["rows"]}
            for draw in plan["permutations"]:
                matrix = gpu_slice.background(topo, seed, m, draw)
                if gpu_slice.digest(matrix.src, matrix.dst) != rows[draw]["traffic_sha256"]:
                    raise ValueError("permutation differs from P3-U14")
                k = cfg["fabric"]["nics"]
                commodities = [(int(s), int(t), k) for s, t in zip(matrix.src, matrix.dst)]
                tail, head = zip(*arcs)
                facts = {"graph_sha256": sha(sorted(links)),
                         "removed_sha256": sha(np.array(sorted(removed), dtype=np.int64).reshape(-1, 2)),
                         "arcs_sha256": sha(tail, head, np.ones(len(arcs))),
                         "demand_sha256": sha(matrix.src, matrix.dst, np.full(matrix.src.size, k)),
                         "routing_sha256": case["plan"]["routing_sha256"],
                         "traffic_sha256": rows[draw]["traffic_sha256"], "links": len(links),
                         "removed_links": len(removed), "arcs": len(arcs), "commodities": len(commodities),
                         "demand": k, "u14": {key: rows[draw][key] for key in
                                              ("status", "r", "r_dual", "r_feasible", "r_split")}}
                out[(seed, policy, draw)] = (set(arcs), commodities, facts)
    return out


def peak_load(n, arcs, commodities, paths) -> Fraction:
    """Largest directed load of the stored paths, each commodity scaled to its demand."""
    return max(link_loads(n, arcs, commodities, paths).values())


def link_loads(n, arcs, commodities, paths) -> dict:
    """Directed load per arc of the stored paths, each commodity scaled to its demand; checks
    conservation at every rack and that every hop is a residual arc."""
    if len(paths) != len(commodities):
        raise ValueError("path lists and commodities differ in number")
    load = defaultdict(Fraction)
    for (s, t, d), text in zip(commodities, paths):
        items = [item.split("@") for item in text.split(";") if item]
        weights = [Fraction(w) for w, _ in items]
        if not items or min(weights) <= 0:
            raise ValueError("empty path list or non-positive weight")
        scale = Fraction(d) / sum(weights)
        net = [Fraction(0)] * n
        for w, (_, nodes) in zip(weights, items):
            path = [int(v) for v in nodes.split(".")]
            if path[0] != s or path[-1] != t:
                raise ValueError("path endpoints")
            for hop in zip(path, path[1:]):
                if hop not in arcs:
                    raise ValueError(f"hop {hop} is not a residual arc")
                load[hop] += w * scale
                net[hop[0]] += w * scale
                net[hop[1]] -= w * scale
        if any(net[v] != (d if v == s else -d if v == t else 0) for v in range(n)):
            raise ValueError("flow not conserved")
    return load


def length_bound(n, arcs, commodities, text) -> Fraction:
    """sum_k d_k dist(s_k, t_k) / sum_a l_a with the lengths scaled to integers (unit capacities)."""
    lengths = {}
    for item in filter(None, text.split(";")):
        key, q = item.split(":")
        arc = tuple(int(v) for v in key.split(">"))
        if arc not in arcs or arc in lengths or Fraction(q) < 0:
            raise ValueError(f"length {item}")
        lengths[arc] = Fraction(q)
    if not lengths:
        return Fraction(0)
    scale = math.lcm(*(q.denominator for q in lengths.values()))
    weight = {arc: int(q * scale) for arc, q in lengths.items()}
    succ = defaultdict(list)
    for u, v in arcs:
        succ[u].append((v, weight.get((u, v), 0)))
    total = 0
    for s in sorted({s for s, _, _ in commodities}):
        dist = {s: 0}
        heap, done = [(0, s)], set()
        while heap:
            du, u = heapq.heappop(heap)
            if u in done:
                continue
            done.add(u)
            for v, w in succ[u]:
                if du + w < dist.get(v, du + w + 1):
                    dist[v] = du + w
                    heapq.heappush(heap, (du + w, v))
        total += sum(d * dist[t] for src, t, d in commodities if src == s)
    return Fraction(total, sum(weight.values()))


def node_cut(n, arcs, commodities) -> Fraction:
    out_deg, in_deg = Counter(u for u, _ in arcs), Counter(v for _, v in arcs)
    return max([Fraction(d, out_deg[s]) for s, _, d in commodities] + [Fraction(d, in_deg[t]) for _, t, d in commodities])


def label(up, lo, status, errors, eps, gap):
    if up is not None and up <= 1 + eps:
        verdict = "pass"
    elif lo > 1 + eps:
        verdict = "fail"
    elif status == "Time limit reached":
        verdict = "timeout"
    elif status != "Optimal" or errors:
        verdict = "solver_failure"
    else:
        verdict = "unresolved"
    return {"verdict": verdict, "exact_le_one": up is not None and up <= 1, "above_one": lo > 1,
            "optimal": status == "Optimal" and up is not None and up - lo <= gap}


def audit_case(case, built, plan, n):
    arcs, commodities, facts = built
    if case["inputs"] != json.loads(json.dumps(facts)):
        raise ValueError("inputs differ from the rebuilt P3-U14 case")
    eps, gap = Fraction(str(plan["epsilon"])), Fraction(str(plan["optimality_gap"]))
    cert = case["certificate"]
    up = peak_load(n, arcs, commodities, cert["paths"])
    lo_dual = length_bound(n, arcs, commodities, cert["lengths"])
    lo_cut = node_cut(n, arcs, commodities)
    lo = max(lo_dual, lo_cut)
    recorded = {"r_up": str(up), "r_lo_dual": str(lo_dual), "r_lo_cut": str(lo_cut), "r_lo": str(lo)}
    for key, value in recorded.items():
        if case.get(key) != value:
            raise ValueError(f"{key} differs from the exact recomputation")
    if lo > up or lo > Fraction(facts["u14"]["r_split"]) + SPLIT_SLACK:
        raise ValueError("bounds cross, or the lower bound exceeds the Spraypoint load U14 achieved")
    flags = label(up, lo, case["status"], case["errors"], eps, gap)
    if any(case[k] != v for k, v in flags.items()):
        raise ValueError("verdict differs from the registered thresholds")
    limit = min(plan["lp"]["time_limit"], 3600)
    times = [case["stats"]["solve_s"]] + ([case["refine"]["stats"]["solve_s"]] if case["refine"] else [])
    if not all(0 <= t < limit for t in times):
        raise ValueError("an LP ran past its budget")
    if case["status"] == "Optimal" and not float(lo) - 1e-6 <= case["r_lp"] <= float(up) + 1e-6:
        raise ValueError("solver objective outside the certified bracket")
    return flags


def summary(cases, plan):
    out = {}
    for policy in plan["policies"]:
        rows = [c for c in cases if c["policy"] == policy]
        passed = Counter(c["seed"] for c in rows if c["verdict"] == "pass")
        out[policy] = {"verdicts": dict(Counter(c["verdict"] for c in rows)),
                       "graphs_passing": sum(passed[s] == len(plan["permutations"]) for s in plan["seeds"]),
                       "permutations_passing": sum(passed.values()),
                       "exact_le_one": sum(c["exact_le_one"] for c in rows),
                       "above_one": sum(c["above_one"] for c in rows),
                       "optimal": sum(c["optimal"] for c in rows), "cases": len(rows)}
    return out


def audit(record, plan, *, resolve=False):
    if (record["config"] != plan or record["experiment"] != plan["experiment"] or record["kind"] != plan["kind"]
            or record["git"]["dirty"] is not False or not re.fullmatch("[a-f0-9]{40}", record["git"]["commit"])):
        raise ValueError("config or provenance")
    u14 = source(plan)
    if record["result"]["source_run"] != u14["run"]:
        raise ValueError("source run")
    cases = record["result"]["cases"]
    expected = Counter(product(plan["seeds"], plan["policies"], plan["permutations"]))
    if Counter((c["seed"], c["policy"], c["draw"]) for c in cases) != expected:
        raise ValueError("missing or duplicate case")
    built = rebuild(u14, plan)
    n = u14["config"]["fabric"]["n"]
    counts = Counter()
    for case in cases:
        key = (case["seed"], case["policy"], case["draw"])
        flags = audit_case(case, built[key], plan, n)
        counts[f"{case['policy']} {flags['verdict']}"] += 1
        counts[case["origin"]] += 1
        if resolve:
            from rnglab import mcflow  # the solver path, only for the optional re-solve

            arcs, commodities, _ = built[key]
            tail, head = zip(*sorted(arcs))
            s, t, d = zip(*commodities)
            net = mcflow.Network(n, *(np.array(x, dtype=np.int64) for x in (tail, head, [1] * len(tail), s, t, d)))
            lp = plan["lp"]
            fresh = mcflow.solve(net, solver=lp["solver"], crossover=lp["crossover"], tolerance=lp["tolerance"],
                                 threads=lp["threads"], time_limit=min(lp["time_limit"], 3600))
            if fresh.status != case["status"] or abs(fresh.r - case["r_lp"]) > 1e-6:
                raise ValueError(f"{key}: fresh LP differs")
    if record["result"]["summary"] != summary(cases, plan):
        raise ValueError("summary counts")
    return counts


EXACT = "p3u18-relay-exact"
EXACT_PLAN = {
    "experiment": EXACT, "kind": "relay_exact", "seeds": [1, 2, 3, 4, 5], "source": PLAN["source"],
    "fabric": PLAN["fabric"], "gpu_racks": 16, "policies": ["outside"], "permutations": [1, 2, 3],
    "lp": PLAN["lp"], "certificate": PLAN["certificate"],
}


def audit_exact(record, plan):
    """Post-hoc composed flows: load exactly 1 on every relay link, rho_up on the rest, exact peak."""
    if (record["config"] != plan or record["kind"] != plan["kind"] or record["git"]["dirty"] is not False
            or not re.fullmatch("[a-f0-9]{40}", record["git"]["commit"])):
        raise ValueError("config or provenance")
    u14 = source(plan)
    cases = record["result"]["cases"]
    if Counter((c["seed"], c["draw"]) for c in cases) != Counter(product(plan["seeds"], plan["permutations"])):
        raise ValueError("missing or duplicate case")
    centers = {c["seed"]: sorted(c["plan"]["centers"]) for c in u14["result"]["cases"]
               if c["racks"] == plan["gpu_racks"] and c["policy"] == "outside"}
    built = rebuild(u14, plan)
    n, exact = u14["config"]["fabric"]["n"], 0
    for case in cases:
        arcs, commodities, facts = built[(case["seed"], "outside", case["draw"])]
        relays = set(centers[case["seed"]])
        if case["inputs"] != json.loads(json.dumps(facts)) or case["relays"] != sorted(relays):
            raise ValueError("inputs or relays differ from P3-U14")
        load = link_loads(n, arcs, commodities, case["certificate"]["paths"])
        up, cut = max(load.values()), node_cut(n, arcs, commodities)
        relay_links = [a for a in arcs if relays & set(a)]
        rest = [x for a, x in load.items() if not relays & set(a)]
        if (str(up) != case["r_up"] or str(cut) != case["r_lo_cut"] or str(max(rest)) != case["rho_up"]
                or any(load.get(a) != 1 for a in relay_links)):
            raise ValueError("composed loads differ from the record")
        if case["exact_one"] != (up == 1 and cut == 1) or not 0 <= case["stats"]["solve_s"] < 3600:
            raise ValueError("exact flag or budget")
        exact += case["exact_one"]
    if record["result"]["exact_one"] != exact:
        raise ValueError("exact count")
    return exact


def check(gate, newest_result, notes):
    check_registered(gate, newest_result, notes)
    record = newest_result(EXACT)
    configured = yaml.safe_load((ROOT / "experiments" / f"{EXACT}.yaml").read_text())
    valid = bool(record and configured == EXACT_PLAN and record.get("config") == EXACT_PLAN)
    gate(UNIT, "post-hoc exact relay design", valid, "present" if valid else "missing or changed", EXACT)
    if not valid:
        return
    try:
        exact = audit_exact(record, EXACT_PLAN)
    except (KeyError, TypeError, ValueError, IndexError, ZeroDivisionError) as error:
        gate(UNIT, "post-hoc exact relay flows", False, str(error), "relay links at 1, exact composed peak")
        return
    gate(UNIT, "post-hoc exact relay flows", True, f"exact r* = 1 in {exact}/{len(record['result']['cases'])}",
         "relay links at exactly 1, rest at rho_up, exact composed peak")


def check_registered(gate, newest_result, notes):
    record = newest_result(NAME)
    configured = yaml.safe_load((ROOT / "experiments" / f"{NAME}.yaml").read_text())
    valid = bool(record and configured == PLAN and record.get("config") == PLAN)
    gate(UNIT, "registered design", valid, "present" if valid else "missing or changed", NAME)
    if not valid:
        return
    try:
        counts = audit(record, PLAN)
    except (KeyError, TypeError, ValueError, IndexError, ZeroDivisionError) as error:
        gate(UNIT, "inputs and exact certificates", False, str(error), "U14 inputs, exact flows and bounds")
        return
    gate(UNIT, "inputs and exact certificates", True, str(dict(sorted(counts.items()))),
         "U14 inputs, conserving path flows, exact length and cut bounds, registered verdicts")
    notes.append(f"{UNIT} verdicts are exact bounds on unrestricted flow for the 45 sampled U14 cases at 16 GPU "
                 "racks. They say nothing about other permutations or about Spraypoint.")


if __name__ == "__main__":
    result = max((ROOT / "results" / NAME).glob("*/result.json"))
    print(result)
    print(audit(json.loads(result.read_text()), PLAN, resolve=True))
