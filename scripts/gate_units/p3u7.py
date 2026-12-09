"""P3-U7 gates: the checks the paper needs after the external review (paper/paper-review.md M1-M3, section 5).

Criteria were fixed in .audit/p3u7.tsv (commit 1964cdd) before any run. Run first:
    uv run rnglab run experiments/p3u7-rail-clos.yaml        # C1, minutes
    uv run rnglab run experiments/p3u7-p-scan-224.yaml       # C4
    uv run rnglab run experiments/p3u7-p-scan-216.yaml       # C4
    uv run rnglab run experiments/p3u7-p-scan-224-h8.yaml    # C4 sensitivity

C1 per-rail Clos: closed-form counts, no inter-plane link, every port used, r = 1 on rail-aligned traffic,
  no cross-rail path, and the three-way table against P3-U0's tree and P3-U1's smallest 1:1 RNG.
"""

UNIT = "P3-U7"
TOL = 1e-6


def check(gate, newest_result, notes) -> None:
    _c1(gate, newest_result, notes)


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
