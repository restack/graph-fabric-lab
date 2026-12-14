"""P3-U8 probe: P3-U7's counting-adversary bound on P3-U8's LP-verified designs.

For each design (E endpoints, P ports, RNG kind, n) it takes P3-U7's r_count (phase3/notes/u7.md
section 4, `capacity_bound.graph_check`) on graph seeds 1-3, and if any exceeds 1 steps n up by 3%
until all are at most 1. r_count is a lower bound on the worst switch permutation's r under any
routing. Passing this necessary test establishes neither minimality nor worst-case 1:1.
For solved adversarial LPs see experiments/p3u8-crossover-audit.yaml.
The module is on main from P3-U7 (167d8fc); before a merge pass a copy's folder as the first argument.

    uv run python scripts/p3u8_counting_probe.py [folder with capacity_bound_main.py]
"""

import json
import math
import sys

from rnglab.experiments import nonblocking_search as ns
from rnglab.experiments import tier_crossover as tc

DESIGNS = [(2560, 64, "per_rail", 142), (10240, 128, "per_rail", 282), (32768, 128, "all_rail", 992),
           (32768, 64, "all_rail", 2176), (65536, 64, "all_rail", 4960), (81920, 128, "all_rail", 2568)]

try:
    from rnglab.experiments import capacity_bound as cb
except ImportError:
    sys.path.insert(0, sys.argv[1])
    import capacity_bound_main as cb


def scan(e: int, p: int, rng: str, n: int) -> list[dict]:
    case, against, out = tc.case(e, p, rng, (4,)), tc.clos(e, p)["switches"], []
    while n < 1.2 * against:
        cand = ns.candidate(case, n)
        if not isinstance(cand, ns.Candidate):
            n += 1
            continue
        rs = [cb.graph_check(cand, s, e, p)["r_count"] for s in (1, 2, 3)]
        out.append({"n": n, "d": cand.d, "r_count": rs})
        if max(rs) <= 1:
            break
        n = math.ceil(n * 1.03)
    return out


if __name__ == "__main__":
    rows = [{"endpoints": e, "ports": p, "rng": rng, "found_n": n, "clos": tc.clos(e, p)["switches"],
             "scan": scan(e, p, rng, n)} for e, p, rng, n in DESIGNS]
    print(json.dumps(rows, indent=1))
