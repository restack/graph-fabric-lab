"""P3-U0 gates (phase3/PLAN.md section 3): Attachment, rail-optimized fat tree, non-blocking RNG
sizing, collective generators and GPU-to-switch demand.

Run first:
    uv run rnglab run experiments/p3u0-designs.yaml

The RNG's LP r is reported as notes, not gated: whether the Model 7.3 size is really 1:1 is U1's
question. LP r carries PDLP's 1e-5 KKT tolerance, so "equal" allows a relative 1e-4.
"""

import subprocess
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
LP_TOL = 1e-4
LP_HOUR = 3600.0
TESTS = [
    ("Attachment placements and switch demand by hand", ["tests/test_p3u0_attachment.py"],
     "per_rack and rail NIC maps, NVLink and same-switch pairs dropped, busiest NIC at line rate"),
    ("collective byte totals", ["tests/test_p3u0_collectives.py"],
     "ring 2(N-1) size, all-to-all (E-1) size per group, PS 2 W size, switch permutation = matchings(1)"),
    ("rail fat tree and RNG builders by hand", ["tests/test_p3u0_aifabric.py"],
     "8-port 2- and 3-tier rail trees counted, verify ok, permutation LP = ECMP = 1; RNG sizes"),
]


def check(gate, newest_result, notes) -> None:
    for name, args, target in TESTS:
        tests = subprocess.run([sys.executable, "-m", "pytest", "-q", *args], cwd=REPO, capture_output=True, text=True)
        summary = tests.stdout.strip().splitlines()[-1] if tests.stdout.strip() else tests.stderr.strip()
        gate("P3-U0", name, tests.returncode == 0, summary, f"exit 0: {target}")
    record = newest_result("p3u0-designs")
    if record is None:
        gate("P3-U0", "p3u0-designs run", False, "no result.json", "run experiments/p3u0-designs.yaml")
        return
    res = record["result"]
    _rail_trees(gate, res)
    _rng(gate, notes, res)


def _closed_form(gpus: int, ports: int) -> dict:
    """Rail fat tree tiers when the leaves divide the port count: 2G/P leaves, then G/P spines
    (two tiers) or 2G/P aggregation and G/P spines (three)."""
    leaves = 2 * gpus // ports
    if leaves <= ports:
        return {"leaf": leaves, "spine": gpus // ports}
    return {"leaf": leaves, "aggregation": leaves, "spine": gpus // ports}


def _rail_trees(gate, res):
    designs = res["designs"]
    bad = []
    for key, d in designs.items():
        c = d["rail_fat_tree"]["counts"]
        ok = (res["checks"][f"{key}/rail_fat_tree"]["verify_ok"] and c["tiers"] == _closed_form(d["gpus"], d["ports"])
              and c["fabric_links"] == d["gpus"] * (len(c["tiers"]) - 1) and c["ports_used"] == c["ports"])
        bad += [] if ok else [key]
    built = ", ".join(f"{k} {'+'.join(str(v) for v in d['rail_fat_tree']['counts']['tiers'].values())}"
                      for k, d in designs.items())
    gate("P3-U0", "rail fat trees: verify and closed-form counts", not bad,
         f"{built}; failing: {bad or 'none'}", "verify ok, 2G/P + G/P (2 tiers) or 2G/P + 2G/P + G/P, every port used")

    tree = [r for r in res["records"] if r["fabric"] == "rail_fat_tree"]
    perm = [r for r in tree if r["pattern"] == "switch_permutation"]
    gap = max(abs(r["lp"]["r"] - 1) for r in perm)
    gpu = max(r["lp"]["r"] for r in tree if r["pattern"] == "gpu_permutation")
    statuses = sorted({r["lp"]["status"] for r in tree})
    ecmp = max(abs(r["ecmp_r"] - 1) for r in perm)
    gate("P3-U0", "rail fat tree permutation LP r = 1", statuses == ["Optimal"] and gap <= LP_TOL and gpu <= 1 + LP_TOL,
         f"switch permutation max |r - 1| {gap:.1e} over {len(perm)} matrices (ECMP {ecmp:.1e}); GPU permutation max r "
         f"{gpu:.5f}; status {statuses}", f"|r - 1| <= {LP_TOL:g}, GPU permutation r <= 1, all Optimal")


def _rng(gate, notes, res):
    checks = [c for name, c in res["checks"].items() if "/rng/" in name]
    rng = [r for r in res["records"] if r["fabric"] == "rng"]
    statuses = sorted({r["lp"]["status"] for r in rng})
    slowest = max(r["lp"]["wall_s"] for r in rng)
    verified = all(c["verify_ok"] for c in checks)
    gate("P3-U0", "RNG Spraypoint routings verify, every LP solves", verified and statuses == ["Optimal"]
         and slowest < LP_HOUR, f"{len(checks)} routings verify ok={verified}; {len(rng)} LPs, status {statuses}, "
         f"slowest {slowest:.0f} s", "verify ok, all Optimal, each under 1 h")

    for key, d in res["designs"].items():
        ft, g = d["rail_fat_tree"]["counts"], d["rng"]
        parts = []
        for p in g["p"]:
            rows = [r for r in rng if r["design"] == key and r["p"] == p]
            perm = [r["lp"]["r"] for r in rows if r["pattern"] == "switch_permutation"]
            line = f"p={p} switch permutation LP r {_spread(perm)}, ECMP r {_spread([r['ecmp_r'] for r in rows if r['pattern'] == 'switch_permutation'])}"
            for placement in ("per_rack", "rail"):
                gpu = [r["lp"]["r"] for r in rows if r["pattern"] == "gpu_permutation" and r["placement"] == placement]
                line += f", GPU permutation {placement} {_spread(gpu)}"
            parts.append(line)
        notes.append(f"P3-U0 {key}: rail fat tree {ft['switches']} switches {ft['tiers']}, {ft['links']} links; RNG "
                     f"{g['tors']} ToRs ({g['nics']} NICs, d={g['d']}), {g['counts']['links']} links, Model 7.3 "
                     f"end-to-end {', '.join(f'p={p} {v:.3f}' for p, v in g['model_ratio'].items())}; " + "; ".join(parts))


def _spread(values) -> str:
    values = np.asarray(values, dtype=float)
    return f"{values.mean():.3f} [{values.min():.3f}, {values.max():.3f}]" if values.size else "-"
