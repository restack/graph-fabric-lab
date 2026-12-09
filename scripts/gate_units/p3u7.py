"""P3-U7 gates: the checks the paper needs after the external review (paper/paper-review.md M1-M3, section 5).

Criteria were fixed in .audit/p3u7.tsv (commit 1964cdd) before any run. Run first:
    uv run rnglab run experiments/p3u7-rail-clos.yaml        # C1, minutes
    uv run rnglab run experiments/p3u7-capacity-bound.yaml   # C3, a minute
    uv run rnglab run experiments/p3u7-permutations-232.yaml # C2, about 20 minutes
    uv run rnglab run experiments/p3u7-permutations-464.yaml # C2 if the budget allows
    uv run rnglab run experiments/p3u7-permutations-1016.yaml
    uv run rnglab run experiments/p3u7-p-scan-224.yaml       # C4
    uv run rnglab run experiments/p3u7-p-scan-216.yaml       # C4
    uv run rnglab run experiments/p3u7-p-scan-224-h8.yaml    # C4 sensitivity

C1 per-rail Clos: closed-form counts, no inter-plane link, every port used, r = 1 on rail-aligned traffic,
  no cross-rail path, and the three-way table against P3-U0's tree and P3-U1's smallest 1:1 RNG.
C2 permutations: per design and p, whether 1:1 survives the held-out and adversarial matrices and the pair
  cuts, the worst r per kind, and two sanity rows: the search matrices reproduce P3-U1's stored LPs, and no LP
  goes below its matrix's counting bound (that row belongs to C3's numeric check).
C3 bound: every P3-U1 answer meets n >= 3G/P and n d >= 2G where a non-adjacent within-class permutation
  exists, and n >= 3G/(P + 1) everywhere; the counting adversary's r per design and the scans are notes.
"""

import json
from pathlib import Path

UNIT = "P3-U7"
REPO = Path(__file__).resolve().parents[2]
P3U1_RUN = REPO / "results/p3u1-ai-search/20261208T043159Z-55b1f9e/result.json"
TOL = 1e-6


def check(gate, newest_result, notes) -> None:
    _c1(gate, newest_result, notes)
    _c2(gate, newest_result, notes)
    _c3(gate, newest_result, notes)


def _c1(gate, newest_result, notes) -> None:
    record = newest_result("p3u7-rail-clos")
    if record is None:
        gate(UNIT, "C1 per-rail Clos", False, "no result.json", "run experiments/p3u7-rail-clos.yaml")
        return
    sizes = record["result"]["sizes"]
    counts = [s["per_rail_clos"]["switches"] == s["closed_form"] and s["per_rail_clos"]["fabric_links"]
              == s["gpus"] * (len(s["plane_tiers"]) - 1) and s["all_ports_used"] and s["inter_plane_links"] == 0
              for s in sizes]
    gate(UNIT, "C1 per-rail Clos counts = closed form, no inter-plane link, every port used",
         len(sizes) == 6 and all(counts),
         ", ".join(f"{s['gpus']}x{s['ports']}: {s['per_rail_clos']['switches']}/{s['closed_form']}" for s in sizes),
         "six sizes, switches = 3G/P (two-tier planes)")
    leaf = [r for s in sizes for r in s["lps"] if r["traffic"] == "leaf_permutation"]
    server = [r for s in sizes for r in s["lps"] if r["traffic"] == "server_permutation"]
    leaf_ok = all(abs(r["lp_r"] - 1) <= TOL and abs(r["ecmp_r"] - 1) <= TOL for r in leaf)
    server_ok = all(r["lp_r"] <= 1 + TOL and r["ecmp_r"] <= 1 + TOL for r in server)
    gate(UNIT, "C1 rail-aligned permutations at NIC rate", leaf_ok and server_ok and len(leaf) == len(server) == 18,
         f"leaf LP/ECMP r max |r - 1| {max(max(abs(r['lp_r'] - 1), abs(r['ecmp_r'] - 1)) for r in leaf):.1e} over "
         f"{len(leaf)}; server max r {max(max(r['lp_r'], r['ecmp_r']) for r in server):.9f} over {len(server)}",
         "leaf r = 1 +- 1e-6, server r <= 1 + 1e-6")
    coll = record["result"]["collectives"]
    aligned = [r for r in coll if r["workload"] in ("ring", "all_to_all")]
    perm = [r for r in coll if r["workload"] == "permutation"]
    gate(UNIT, "C1 packet-sim ring and all-to-all fit the per-rail Clos",
         len(aligned) == 9 and all(r["routable_share"] == 1 and r["lp_r"] <= 1 + TOL and r["ecmp_r"] <= 1 + TOL
                                   for r in aligned),
         f"{len(aligned)} matrices, worst LP r {max(r['lp_r'] for r in aligned):.9f}, ECMP r "
         f"{max(r['ecmp_r'] for r in aligned):.9f}; the cross-rail switch permutation has a path for "
         f"{min(r['routable_share'] for r in perm):.3f}-{max(r['routable_share'] for r in perm):.3f} of its demand",
         "routable share 1, r <= 1 + 1e-6")
    gate(UNIT, "C1 cross-rail pair has no path (needs PXN)", all(not s["cross_rail_routable"] for s in sizes),
         f"routable at {sum(s['cross_rail_routable'] for s in sizes)} of {len(sizes)} sizes", "0 of 6")
    for s in sizes:
        rng = s["smallest_rng"]
        notes.append(f"{UNIT} C1 {s['gpus']:,} GPUs x {s['ports']} ports: tree {s['rail_fat_tree']['switches']} "
                     f"switches / {s['rail_fat_tree']['links']} links, per-rail Clos {s['per_rail_clos']['switches']} / "
                     f"{s['per_rail_clos']['links']}, smallest 1:1 RNG {rng['switches']} / {rng['links']}; Clos/RNG "
                     f"switches {s['ratios']['clos_over_rng_switches']:.3f}")


def _c2(gate, newest_result, notes) -> None:
    stored = {(r["n"], r["d"], r["p"], r["h"], r["seed"], r["matrix"]): r["r_feasible"]
              for r in json.loads(P3U1_RUN.read_text())["result"]["lp_records"]}
    for tors in (232, 464, 1016):
        record = newest_result(f"p3u7-permutations-{tors}")
        if record is None:
            gate(UNIT, f"C2 {tors}-ToR permutations", tors != 232, "not run",
                 "run experiments/p3u7-permutations-232.yaml" if tors == 232 else "optional (budget)")
            continue
        out = record["result"]
        records = out["records"]
        for row in out["by_p"]:
            k = row["kinds"]
            cut = out["min_cut"].get(str(row["p"]))
            gate(UNIT, f"C2 {tors}-ToR p={row['p']}: 1:1 survives held-out and adversarial matrices", row["survives"],
                 "; ".join(f"{kind} {v['lps']} worst {v['r_feasible_max']:.4f}" for kind, v in k.items())
                 + (f"; pair cuts below c {cut['within_class_below_demand']}, worst c/cut "
                    f"{cut['worst_within_ratio']:.3f}" if cut else ""),
                 "every 1:1 kind r_feasible <= 1 + 1e-4 and no pair cut below c")
        search = [r for r in records if r["kind"] == "search"]
        same = [r["r_feasible"] == stored.get((r["n"], r["d"], r["p"], r["h"], r["seed"], r["index"])) for r in search
                if (r["n"], r["d"], r["p"], r["h"], r["seed"], r["index"]) in stored]
        if search:
            gate(UNIT, f"C2 {tors}-ToR search matrices reproduce P3-U1's LPs", len(same) >= 6 and all(same),
                 f"{sum(same)} of {len(same)} stored LPs equal", "all equal, at least 6")
        below = [r for r in records if r["r_split"] < r["r_count"] * (1 - 1e-9) or r["r_feasible"] < r["r_count"]
                 * (1 - 1e-4)]
        gate(UNIT, f"C3 {tors}-ToR LPs never beat the counting bound", not below and all(
            r["status"] == "Optimal" for r in records),
             f"{len(below)} of {len(records)} below; smallest r_split / r_count "
             f"{min(r['r_split'] / r['r_count'] for r in records):.4f}; statuses "
             f"{sorted({r['status'] for r in records})}", "0 below, all Optimal")


def _c3(gate, newest_result, notes) -> None:
    record = newest_result("p3u7-capacity-bound")
    if record is None:
        gate(UNIT, "C3 bound", False, "no result.json", "run experiments/p3u7-capacity-bound.yaml")
        return
    rows = record["result"]["designs"]
    applies = [r for r in rows if r["bound_applies"]]
    held = [r["n_ge_3g_over_p"] and r["nd_ge_2g"] for r in applies]
    weak = [r["n"] >= r["bound_3g_over_p1"] for r in rows]
    gate(UNIT, "C3 every P3-U1 answer meets the bound", len(rows) == 30 and all(held) and all(weak),
         f"{len(applies)} of {len(rows)} answers have a non-adjacent within-class permutation on every seed and all "
         f"meet n >= 3G/P and nd >= 2G ({sum(held)}); n >= 3G/(P + 1) at {sum(weak)} of {len(rows)}; smallest "
         f"n / (3G/P) {min(r['n'] / r['bound_3g_over_p'] for r in rows):.3f}",
         "30 answers, no violation")
    over = [r for r in rows if r["r_count_max"] > 1]
    notes.append(f"{UNIT} C3 counting adversary forces r > 1 under any routing at {len(over)} of {len(rows)} P3-U1 "
                 f"answers: " + ", ".join(f"{r['case']} n {r['n']} r >= "
                                          f"{min(g['r_count'] for g in r['graphs']):.4f}" for r in over))
    for scan in record["result"]["scans"]:
        pts = [p for p in scan["points"] if "r_count_max" in p]
        notes.append(f"{UNIT} C3 scan {scan['gpus']:,} GPUs x {scan['ports']} ports {scan['placement']}: smallest n with "
                     f"counting r <= 1 on every seed {scan['smallest_n_counting_ok']} ("
                     + ", ".join(f"n {p['n']}: {p['r_count_max']:.4f}" for p in pts) + ")")
