"""Rebuild P3-U14 reservations and paired background inputs. Optionally re-solve every LP."""

import json
import math
import re
from collections import Counter
from itertools import product
from pathlib import Path

import yaml

from rnglab import oversub
from rnglab.experiments import gpu_slice as study

UNIT = "P3-U14"
NAME = "p3u14-gpu-slice"
ROOT = Path(__file__).resolve().parents[2]
PLAN = {
    "experiment": NAME, "kind": "gpu_slice", "seeds": [1, 2, 3, 4, 5],
    "fabric": {"n": 128, "d": 24, "nics": 8, "p": 4, "h": 2},
    "gpu_racks": [4, 8, 12, 16, 20], "policies": ["full", "outside", "inside"],
    "transit_ports": 8, "attempts": 8, "permutations": [1, 2, 3],
    "lp": {"solver": "ipm", "tolerance": 1e-7, "threads": 1, "time_limit": 3600},
}
EPS = 1e-4


def validate_row(row, graph, routing, matrix, options, resolve):
    if row["traffic_sha256"] != study.digest(matrix.src, matrix.dst):
        raise ValueError("different background permutation")
    if row["status"] != "Optimal" or not 0 <= row["solve_s"] < options["time_limit"]:
        raise ValueError("solver status or budget")
    values = [row[k] for k in ("r", "r_dual", "r_feasible", "r_split")]
    if not all(math.isfinite(r) and r > 0 for r in values) or max(values) - min(values) > EPS:
        raise ValueError("LP or replay mismatch")
    cut = max(graph.capacity[u] / graph.degree[u] for u in matrix.src)
    even = oversub.ecmp(graph, routing, matrix).r
    if (min(values) < cut - EPS or max(values) > even + EPS
            or not math.isclose(row["r_ecmp"], even, rel_tol=0, abs_tol=1e-10)):
        raise ValueError("background cut or ECMP")
    if resolve:
        fresh = study.measure(graph, routing, matrix, options)
        if any(not math.isclose(row[key], fresh[key], rel_tol=0, abs_tol=EPS)
               for key in ("r", "r_dual", "r_feasible", "r_split")):
            raise ValueError("fresh LP differs")


def audit(record, plan, *, resolve=False):
    if (record["config"] != plan or any(record[k] != plan[k] for k in ("experiment", "kind", "seeds"))
            or record["git"]["dirty"] is not False or not re.fullmatch("[a-f0-9]{40}", record["git"]["commit"])):
        raise ValueError("config or provenance")
    cases = record["result"]["cases"]
    expected = Counter(product(plan["seeds"], plan["gpu_racks"], plan["policies"]))
    if Counter((c["seed"], c["racks"], c["policy"]) for c in cases) != expected:
        raise ValueError("missing or duplicate case")
    graphs = {s: study.fabric(plan, s) for s in plan["seeds"]}
    counts = Counter()
    for case in cases:
        seed, m, policy = case["seed"], case["racks"], case["policy"]
        topo = graphs[seed]
        rebuilt, graph, routing = study.prepare(topo, m, policy, plan, seed)
        if case["plan"] != rebuilt:
            raise ValueError(f"reservation or routing mismatch at {seed}/{m}/{policy}")
        counts[rebuilt["state"]] += 1
        draws = plan["permutations"] if graph is not None else []
        if Counter(row["draw"] for row in case["rows"]) != Counter(draws):
            raise ValueError("missing or duplicate measurement")
        for row in case["rows"]:
            matrix = study.background(topo, seed, m, row["draw"])
            validate_row(row, graph, routing, matrix, plan["lp"], resolve)
            counts["LP"] += 1
    return counts


def check(gate, newest_result, notes):
    record = newest_result(NAME)
    configured = yaml.safe_load((ROOT / "experiments" / f"{NAME}.yaml").read_text())
    valid = bool(record and configured == PLAN and record.get("config") == PLAN)
    gate(UNIT, "registered design", valid, "present" if valid else "missing or changed", NAME)
    if not valid:
        return
    try:
        counts = audit(record, PLAN)
    except (KeyError, TypeError, ValueError, IndexError) as error:
        gate(UNIT, "reservation and paired costs", False, str(error), "replayable inputs and consistent loads")
        return
    gate(UNIT, "reservation and paired costs", True, str(dict(counts)),
         "exact arms, complementary routing, matching permutations, LP bounds and even splits")
    notes.append(f"{UNIT} GPU certificates cover every admissible matrix on the selected racks. "
                 "Background costs are paired permutation samples.")


if __name__ == "__main__":
    result = max((ROOT / "results" / NAME).glob("*/result.json"))
    print(result)
    print(audit(json.loads(result.read_text()), PLAN, resolve=True))
