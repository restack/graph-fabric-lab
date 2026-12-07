"""U4 gates (phase1/PLAN.md section 4): LP and ECMP oversubscription at S2 and L.

Run the configs first:

    uv run rnglab run experiments/u4-oversub-s2.yaml
    uv run rnglab run experiments/u4-oversub-l.yaml

Targets come from the external implementation's git history
(phase0/ext-spraypoint-flow-bypass.md 1 and 2.2): S2 LP worst of 10 in [3.32, 3.48]
(one graph, Garg-Koenemann interval) and ECMP 9.9; L LP worst of 10 in [3.12, 3.30],
the paper's 3.25 inside it. "Near" for S2 widens the interval by 0.05 for
graph-to-graph spread. Each LP target applies to the mean over graph seeds of the
worst of 10 matchings per seed.
"""

import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
LP_HOUR = 3600.0


def check(gate, newest_result, notes) -> None:
    tests = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests/test_u4_oversub.py", "-k", "by_hand"],
                           cwd=REPO, capture_output=True, text=True)
    summary = tests.stdout.strip().splitlines()[-1] if tests.stdout.strip() else tests.stderr.strip()
    gate("U4", "hand-checked LP and ECMP cases", tests.returncode == 0, summary,
         "K_n: LP 2(n-1)/n, ECMP 2; 4-cycle: LP 1, ECMP 1.5")

    s2 = _cases(newest_result("u4-oversub-s2"), "u4-oversub-s2", gate)
    if s2:
        case = s2["S2"]
        gate("U4", "S2 LP worst of 10", _lp_ok(case, 3.32 - 0.05, 3.48 + 0.05), _measured(case, "lp_worst"),
             "[3.32, 3.48] +-0.05, all Optimal (external)")
        gate("U4", "S2 ECMP per matrix", 8.9 <= case["ecmp_all"]["mean"] <= 10.9,
             f"{_spread(case['ecmp_all'])} over {_count(case)} matrices; worst of 10 {_measured(case, 'ecmp_worst')}",
             "9.9 +-1.0 (external: one permutation per seed)")
        for name in sorted(s2):
            if name != "S2":
                notes.append(f"U4 {name} (not a gate): LP worst {_measured(s2[name], 'lp_worst')}, "
                             f"ECMP worst {_measured(s2[name], 'ecmp_worst')}")

    big = _cases(newest_result("u4-oversub-l"), "u4-oversub-l", gate)
    if big:
        for name, case in big.items():
            gate("U4", f"{name} LP worst of 10 ({case.get('graph', 'random_regular')})",
                 _lp_ok(case, 3.12, 3.30), _measured(case, "lp_worst"),
                 "[3.12, 3.30] (external; paper 3.25), all Optimal")
        slowest = max(c["lp_wall_s"]["max"] for c in big.values())
        heaviest = max(c["lp_peak_rss_mb"]["max"] for c in big.values())
        gate("U4", "L LP time and memory recorded", slowest < LP_HOUR,
             f"wall max {slowest:.0f} s, peak RSS max {heaviest:.0f} MB per LP", "every LP under 1 h")

    every = {**(s2 or {}), **(big or {})}
    if every:
        ok = all(_split_consistent(m["ecmp"]) for c in every.values() for s in c["per_seed"] for m in s["matrices"])
        parts = "; ".join(
            f"{name}: adjacent {c['ecmp_adjacent_r_alone']['mean']:.2f}, non-adjacent "
            f"{c['ecmp_non_adjacent_r_alone']['mean']:.2f}, hottest arc last-hop share "
            f"{c['ecmp_hottest_last_hop_share']['mean']:.2f}, adjacent share {c['ecmp_hottest_adjacent_share']['mean']:.2f}"
            for name, c in every.items())
        gate("U4", "ECMP split by adjacency and hottest arc", ok, parts,
             "reported for every matrix; parts sum to the hottest load")
        for name, c in every.items():
            notes.append(f"U4 {name}: ECMP/LP {_spread(c['ecmp_over_lp'])}, return to source (adjacent pairs) "
                         f"mean {_spread(c['ecmp_return_to_source_mean'])} max {_spread(c['ecmp_return_to_source_max'])}, "
                         f"LP {c['lp_size']['columns']} cols {c['lp_size']['rows']} rows {c['lp_size']['nonzeros']} nnz, "
                         f"wall {_spread(c['lp_wall_s'], 1)} s, peak {_spread(c['lp_peak_rss_mb'], 0)} MB")


def _cases(record, experiment, gate):
    if record is None:
        gate("U4", f"{experiment} run", False, "no result.json", f"run experiments/{experiment}.yaml")
        return None
    return record["result"]["cases"]


def _lp_ok(case, lo, hi) -> bool:
    return case["lp_status"] == ["Optimal"] and case["verify_ok_all"] and lo <= case["lp_worst"]["mean"] <= hi


def _measured(case, key) -> str:
    seeds = len(case["per_seed"])
    return f"{_spread(case[key])} mean [min, max] over {seeds} seeds"


def _count(case) -> int:
    return sum(len(s["matrices"]) for s in case["per_seed"])


def _spread(stat, digits=3) -> str:
    return f"{stat['mean']:.{digits}f} [{stat['min']:.{digits}f}, {stat['max']:.{digits}f}]"


def _split_consistent(report) -> bool:
    hot = report["hottest"]
    parts = report["adjacent"].get("on_hottest", 0.0) + report["non_adjacent"].get("on_hottest", 0.0)
    return abs(parts - hot["load"]) <= 1e-9 * max(1.0, hot["load"]) and abs(hot["spray"] + hot["pointing"] - hot["load"]) <= 1e-9
