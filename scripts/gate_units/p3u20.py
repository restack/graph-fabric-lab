"""P3-U20 C through H. Verify the ordered search and replay its primal and dual evidence.

Run from the repo root with uv run python scripts/gate_units/p3u20.py.
No LP solver runs here. A holdout failure is a result, not a record defect.
"""

import argparse
import hashlib
import json
import logging
import math
import re
import subprocess
import zlib
from collections import Counter
from datetime import datetime
from fractions import Fraction
from pathlib import Path

import numpy as np
import yaml

from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import fixed_confirmation as fixed
from rnglab.experiments import physical_archive as archive
from rnglab.experiments import physical_breakout as breakout
from rnglab.experiments import physical_crossover as pc
from rnglab.experiments import physical_witness as pw
from rnglab.experiments import reassigned_load as follow
from rnglab.experiments import shared_links as sl

ROOT = Path(__file__).resolve().parents[2]
NAME = "p3u20-physical-crossover"
EXTENSION = "p3u20-expanded-sample"
SHARED = "p3u20-shared-links"
REASSIGNED = "p3u20-reassigned-load"
TIGHT = "p3u20-reassigned-tight"
FIXED = "p3u20-fixed-confirmation"
BREAKOUT = "p3u20-breakout"
# Pin each protocol independently. Later analyses do not change earlier results.
CONFIG_HASH = {NAME: "8e98c9d15744e1944b4b3a9bcdb0c5b054650fdec926f03de621e3ceb6d2d13a",
               EXTENSION: "2ff4684295d12ee930ffb0de8c99c7dfef4d74cbcc87b442ef63c5be61fa8e17",
               SHARED: "8d74adb039e0caf48ec7257f5ecc068ac8956c21db56cfe6531201b80d782bca",
               REASSIGNED: "57fc04c765f0f60c6167f52e55421c8310ea22bffe8e61eee43e2c2946161790",
               TIGHT: "c785b1b64ae34df67dd2c59cce081e5e4bbff7f85a7a97a02a713ab9116f3e41",
               FIXED: "70d769117915fb430b7df17157c30339c320a529976a02eb0f1c619cc56e9664",
               BREAKOUT: "66c7014e9e76bbbf86e27f4c1403941787fd3f59842850621dfb26c595548bc3"}
LIMIT = Fraction(10001, 10000)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def positive(value):
    return type(value) in (float, int) and math.isfinite(value) and value > 0


def provenance(record, name=NAME):
    settings = f"experiments/{name}.yaml"
    raw = (ROOT / settings).read_bytes()
    cfg = yaml.safe_load(raw)
    require(hashlib.sha256(raw).hexdigest() == CONFIG_HASH[name], "registered YAML changed")
    require(record["experiment"] == name and record["kind"] == cfg["kind"]
            and record["config"] == cfg and record["seeds"] == cfg["seeds"], "run settings")
    sha = record["git"]["commit"]
    require(record["git"]["dirty"] is False and re.fullmatch("[a-f0-9]{40}", sha), "git provenance")
    require(subprocess.run(["git", "merge-base", "--is-ancestor", sha, "HEAD"],
                           cwd=ROOT, capture_output=True).returncode == 0, "missing run commit")
    require(subprocess.check_output(["git", "show", f"{sha}:{settings}"], cwd=ROOT) == raw,
            "YAML at run commit")
    start = datetime.fromisoformat(record["started_utc"])
    run = start.strftime("%Y%m%dT%H%M%SZ-") + sha[:7]
    require(record["run"] == run and positive(record["elapsed_s"]), "run identity or timing")
    folder = ROOT / "results" / name / run
    require((folder / "config.yaml").read_bytes() == raw, "copied settings")
    messages = archive.verify_log(folder, record, cfg)
    marker = " original=" if name == SHARED else " feasible="
    return cfg, [m for m in messages if marker in m]


def check_bound(cand, cfg, saved):
    # Independent accounting, summing the min of the two link multiplicities
    # for the selected pairs. A valid witness on any registered seed suffices.
    seed = saved["seed"]
    require(type(seed) is int and seed in cfg["search_seeds"], "bound seed")
    g = pc.plant(cand, seed, cfg["plant"])
    a, via = pc.structure(g)
    tr = pc.matrix(g, a, via, seed, "counting", 0)
    one = a[tr.src, tr.dst]
    two = np.minimum(a[tr.src], a[tr.dst]).sum(axis=1)
    require(np.array_equal(two, via[tr.src, tr.dst]), "two-hop capacity")
    q = aa.integer_demand(tr, g.capacity) * LIMIT.denominator
    # One hop for all units, one more beyond direct capacity, then one
    # more beyond the sum of direct and two-hop capacities.
    needed = int((q + np.maximum(q - 10001*one, 0) + np.maximum(q - 10001*(one+two), 0)).sum())
    budget = 10001 * int(g.link_degree.sum())
    require(needed > budget and saved == dict(needed=needed, budget=budget, scale=10001,
            seed=seed, traffic_sha=aa.traffic_sha(tr, g.capacity)), "counting exclusion")


def check_lower(row, g, rt, tr):
    """Replay the row's price certificate on the same inputs; weak duality against the replayed split."""
    lower = row["lower"]
    bound = pw.check_prices(g, rt, tr, lower["prices"])
    require(type(lower["num"]) is int and type(lower["den"]) is int
            and lower == dict(prices=lower["prices"], **bound)
            and (row["r_split"] is None or bound["r_lb"] <= row["r_split"] + 1e-9), "dual overload proof")
    return Fraction(bound["num"], bound["den"])


# HiGHS stops that leave a G or H LP undecided. Any other non-optimal status is not a valid G/H record:
# a timeout stops the experiment, and errors, infeasibility or unboundedness cannot occur on a sound input.
UNDECIDED = ("Unknown", "Iteration limit reached")


def check_lp(row, g, rt, tr, plant, *, allow_unproven=False, strict=False):
    """Verify one LP row and return its evidence class. strict (G and H, strict_witness) also accepts an
    undecided solver stop and a dual bound on a pass whose exact flow exceeds one, and splits passes into
    pass_within_one, pass_above_one (certified, within tolerance) and pass_undecided_at_one."""
    undecided = strict and row["status"] in UNDECIDED
    require(row["verify_ok"] is True and (row["status"] == "Optimal" or undecided), "routing or LP status")
    require(row["fabric_sha256"] == plant["sha256"] and
            row["traffic_sha"] == aa.traffic_sha(tr, g.capacity), "LP input")
    loads = ("r_feasible", "r_split")
    require(all(positive(row[k]) for k in ("lp_s", "elapsed_s", "columns", "rss_mb", "ecmp_r"))
            and all(positive(row[k]) or (undecided and row[k] is None) for k in loads)
            and row["lp_s"] <= row["elapsed_s"] < 3600, "non-finite load or timing")
    require(type(row["columns"]) is int and type(row["seed"]) is int and type(row["index"]) is int,
            "non-integral row field")
    if undecided:
        # Without an optimal LP there is no pass and no flow. Only a price bound can decide it.
        require("upper" not in row and allow_unproven, "pass or flow claimed without an optimal LP")
        proven = "lower" in row and LIMIT < check_lower(row, g, rt, tr)
        require(row["verdict"] == ("proven_overload" if proven else "unresolved"), "undecided LP classification")
        evidence = row["verdict"]
    elif max(row["r_split"], row["r_feasible"]) <= float(LIMIT):
        require((strict or "lower" not in row) and row["verdict"] == "pass", "pass classification")
        upper = row["upper"]
        r = pw.check_flow(g, rt, tr, upper["flow"], upper["scale"])
        require(type(upper["num"]) is int and type(upper["den"]) is int
                and len(aa.unpack(upper["flow"], "<u4")) + 1 == row["columns"], "invalid flow metadata")
        require((r.numerator, r.denominator) == (upper["num"], upper["den"]) and 0 < r <= LIMIT,
                "exact feasible flow")
        evidence = "pass"
        if strict and r <= 1:
            require("lower" not in row, "dual bound on a pass within one")
            evidence = "pass_within_one"
        elif strict:
            lower = check_lower(row, g, rt, tr) if "lower" in row else None
            require(lower is None or lower <= r, "dual bound above the exact flow")
            evidence = "pass_above_one" if lower is not None and lower > 1 else "pass_undecided_at_one"
    else:
        require("upper" not in row, "flow claimed on rejected input")
        proven = "lower" in row and LIMIT < check_lower(row, g, rt, tr)
        require(row["verdict"] == ("proven_overload" if proven else "fail_unproven")
                and (proven or allow_unproven), "uncertified rejection")
        evidence = row["verdict"]
    require(abs(pc.oversub.ecmp(g, rt, tr).r - row["ecmp_r"]) < 1e-9, "ECMP load")
    return evidence


def sample(cand, cfg, entry, stage, lines):
    require(entry["stage"] == stage and (entry["n"], entry["d"]) == (cand.n, cand.d),
            "size or stage")
    seeds = cfg[stage + "_seeds"]
    plants = {s: pc.fabric(cand, s, cfg) for s in seeds}
    require(entry["plants"] == [p[-1] for p in plants.values()], "wiring diagnostics")
    rows = entry["records"]
    expected = [(s, kind, i) for kind, draws in (("counting", range(3)), ("search", range(2)))
                for i in draws for s in seeds]
    required = len(expected)
    failed = False
    for row, (seed, kind, index) in zip(rows, expected):
        require((row["seed"], row["kind"], row["index"]) == (seed, kind, index), "missing or reordered LP")
        g, rt, a, via, info = plants[seed]
        tr = pc.matrix(g, a, via, seed, kind, index)
        check_lp(row, g, rt, tr, info)
        if row["verdict"] == "proven_overload":
            failed = True
            if stage == "search":
                stop = 1 if kind == "counting" and index == 0 else 3 if kind == "counting" else 5
                required = min(required, stop * len(seeds))
        lines.append(f"{stage} n={cand.n} d={cand.d} seed={seed} {kind}[{index}] "
                     f"{row['traffic_sha']} {row['verdict']} feasible={row['r_feasible']} "
                     f"split={row['r_split']} {row['elapsed_s']:.3f}s")
    require(len(rows) == required, "incomplete or duplicated wave")
    require(entry["summary"] == pc.describe(entry["plants"], rows), "load summary")
    require(entry["verdict"] == ("proven_fail" if failed else "pass_sample"), "sample verdict")
    return not failed


def verify_case(case, cfg, stored, lines):
    base = pc.baseline(case)
    require(stored["case"] == case and stored["baseline"] == base, "Clos baseline")
    selected = None
    attempts = stored["attempts"]
    start = case.get("first_n", base["start"])
    for n, entry in enumerate(attempts, start):
        require(n == entry["n"] and n < base["wired"] and selected is None, "gap in ascending search")
        cand = pc.candidate(case, n)
        if isinstance(cand, str):
            require(entry == dict(n=n, verdict="ineligible", reason=cand), "size exclusion")
            continue
        require(entry["d"] == cand.d, "bundle size")
        if entry["verdict"] == "unbuildable":
            try:
                pc.plant(cand, cfg["search_seeds"][0], cfg["plant"])
            except ValueError as exc:
                require(str(exc).startswith("trunk counts ") and str(exc) == entry["reason"], "trunk exclusion")
                continue
            raise ValueError("buildable plant skipped")
        if entry["verdict"] == "capacity":
            check_bound(cand, cfg, entry["bound"])
            continue
        require(pc.screen(cand, cfg) is None, "LP on excluded plant")
        if sample(cand, cfg, entry, "search", lines):
            selected = cand
    if selected is None:
        require(len(attempts) == base["wired"] - start and
                all(stored[k] is None for k in ("selected", "cost", "holdout")), "truncated search")
        return f"{case['gpus']}: no sampled win"
    n = selected.n
    require(n == stored["selected"] and stored["cost"] == pc.cost(case, base, selected), "selection or savings")
    passed = sample(selected, cfg, stored["holdout"], "holdout", lines)
    text = "pass" if passed else "overload"
    return (f"{case['gpus']} GPUs: first sample pass at {n} x {selected.d}, "
            f"{1-n/base['wired']:.2%} fewer switches than wired Clos, holdout {text}")


def check_extension(original, extension):
    """D's starting sizes are justified by C, including the failed holdout at 299."""
    cfg, expanded = original["config"], extension["config"]
    require(set(cfg["seeds"]) <= set(expanded["search_seeds"])
            and set(cfg["seeds"]).isdisjoint(expanded["holdout_seeds"]), "leaked final seeds")
    for old, new in zip(original["result"]["cases"], extension["result"]["cases"], strict=True):
        require(old["selected"] is not None
                and old["case"] == {k: v for k, v in new["case"].items() if k != "first_n"}, "D baseline")
        first = old["selected"] + int(old["holdout"]["verdict"] == "proven_fail")
        require(first == new["case"]["first_n"], "D skipped an untested size")
        if first == old["selected"]:
            # A repeat on the same plant must be the same input. An early
            # failure in an enlarged sample can legitimately shorten the wave.
            def inputs(batch):
                return {(r["seed"], r["kind"], r["index"]): (r["fabric_sha256"], r["traffic_sha"])
                        for r in batch["records"]}
            known = {**inputs(old["attempts"][-1]), **inputs(old["holdout"])}
            for key, data in inputs(new["attempts"][0]).items():
                require(key not in known or known[key] == data, "D repeated input changed")


def inspect_prices(graph, sigma, proof):
    """Examine all possible two-edge routes. No LP, cut or path choice required."""
    src = np.arange(graph.n)
    require(sigma.dtype.kind in "iu" and sigma.shape == src.shape and
            np.array_equal(np.sort(sigma), src) and np.all(sigma != src)
            and np.array_equal(graph.capacity[sigma], graph.capacity), "invalid E permutation")
    price = aa.unpack(proof["prices"], "<u1")
    require(price.shape == graph.nbr.shape and np.all((price >= 2) & (price <= 6)), "invalid E prices")
    # Each physical first arc (u,v) needs price >= 6 for direct demand.
    # For a two-hop route its second arc can only be (v, sigma[u]).
    targets = sigma[graph.arc_src]
    require(np.all(price[targets == graph.nbr] >= 6), "direct price")
    order = graph.arc_src * graph.n + graph.nbr
    require(np.all(np.diff(order) > 0), "noncanonical or duplicate CSR arcs")
    second = graph.nbr * graph.n + targets
    pos = np.searchsorted(order, second)
    pos = np.minimum(pos, len(order) - 1)
    require(np.all((order[pos] != second) | (price + price[pos] >= 6)), "two-hop price")
    cost = int(graph.arc_capacity @ price)
    r = Fraction(6 * int(graph.capacity.sum()), cost)
    require(type(proof["num"]) is int and type(proof["den"]) is int
            and (proof["num"], proof["den"]) == (r.numerator, r.denominator)
            and proof["r"] == float(r) and proof["status"] == ("overload" if r > LIMIT else "inconclusive"),
            "E price bound")
    return cost


def inspect_stress(graph, proof, settings):
    cost = inspect_prices(graph, np.asarray(proof["sigma"]), proof)
    idx, weight, step = proof["start"], proof["weight"], proof["step"]
    weights, rounds = settings["weights"], settings["rounds"]
    require(all(type(v) is int for v in (idx, weight, step, proof["distinct"]))
            and 0 <= idx < 3 and ((weight == step == 0) or (weight in weights and 1 <= step <= rounds)),
            "stress search index")
    width = 1 + len(weights)*rounds
    position = idx*width + (weights.index(weight)*rounds + step if step else 0)
    costs = proof["costs"]
    require(len(costs) == 3*width and all(type(c) is int and c > 0 for c in costs)
            and 1 <= proof["distinct"] <= len(costs)
            and cost == min(costs) and position == costs.index(cost), "best price evidence")


def verify_shared(record):
    cfg, logged = provenance(record, SHARED)
    blocks = record["result"]["blocks"]
    lines = []
    for batch, block in zip(sl.batches(cfg), blocks, strict=True):
        meta, graph, a, via, pairs, attack = batch
        require(all(block[k] == v for k, v in meta.items()) and ("stress" in block) == attack,
                "missing or different E plant")
        for (row, sigma), proof in zip(pairs, block["original"], strict=True):
            require(all(row[k] == proof[k] for k in ("kind", "index", "traffic_sha", "verdict")),
                    "E original demand")
            inspect_prices(graph, sigma, proof)
            if row["verdict"] == "pass":
                upper = row["upper"]
                require(proof["num"] * upper["den"] <= upper["num"] * proof["den"], "E bound exceeds flow")
        if attack:
            inspect_stress(graph, block["stress"], cfg["stress"])
        original = block["original"]
        rejected = sum(t["status"] == "overload" for t in original)
        peak = block["stress"]["r"] if attack else None
        lines.append(f"{meta['source']} {meta['gpus']} n={meta['n']} {meta['stage']} seed={meta['seed']} "
                     f"original={len(pairs)} overload={rejected} stress={peak}")
    require(lines == logged, "E plant log mismatch")
    summary = sl.describe(blocks)
    require(record["result"]["summary"] == summary, "E summary")
    notes = [f"{summary['explained']} of {summary['rejected']} failed LPs also ruled out under any routing"]
    for item in summary["stress"]:
        hits = item["counts"].get("overload", 0)
        notes.append(f"{item['gpus']} GPUs: {hits}/{item['plants']} plants with a counterexample in E2")
    return summary["original"], notes


def reassigned_sample(case, cfg, batch, winners):
    """Check E's best permutation and the separate F proof on this exact pair."""
    cand = pc.candidate(case, case["n"])
    require(batch["case"] == case and cand.d == case["d"], "wrong finalist")
    rows, lines = batch["records"], []
    require([r["seed"] for r in rows] == cfg["seeds"], "missing or repeated F plant")
    for row in rows:
        seed = row["seed"]
        gpus = case["gpus"]
        require(row["kind"] == "reassigned" and row["index"] == 0, "wrong follow-up demand kind")
        graph, route, _, _, plant = pc.fabric(cand, seed, cfg)
        require(row["plant"] == plant, "F plant wiring")
        winner = winners[gpus, seed]
        sigma = np.asarray(winner["sigma"])
        inspect_stress(graph, winner, {"rounds": 12, "weights": [1, 2]})
        bound = Fraction(winner["num"], winner["den"])
        require(row["unrestricted_lower"] == str(bound), "E2 price changed")
        demand = pc.full_permutation(graph, sigma)
        check_lp(row, graph, route, demand, plant, allow_unproven=True)
        require(float(bound) <= row["r_split"] + 1e-9, "E2 conflicts with F replay")
        if "upper" in row:
            require(bound <= Fraction(row["upper"]["num"], row["upper"]["den"]), "E2 conflicts with F flow")
        lines.append(f"{gpus} seed={seed} {row['traffic_sha']} {row['status']} {row['verdict']} "
                     f"feasible={row['r_feasible']} split={row['r_split']} {row['elapsed_s']:.3f}s")
    require(batch["summary"] == follow.summary(rows), "F summary")
    return lines


def verify_reassigned(record, name=REASSIGNED):
    cfg, logged = provenance(record, name)
    winners = follow.inventory(cfg)
    lines, findings = [], []
    for case, batch in zip(cfg["cases"], record["result"]["cases"], strict=True):
        lines.extend(reassigned_sample(case, cfg, batch, winners))
        findings.append(f"{case['gpus']} GPUs: E2 winners on Spraypoint {batch['summary']['counts']}")
    require(lines == logged, "F runs disagree with log")
    return len(lines), findings


def strict_witness(cfg):
    """G and H seek exact flows at one (strict_witness); their rows get the strict evidence check."""
    return cfg.get("strict_witness") is True


def evidence_note(counts):
    """The 1.0001 passes split by exact evidence. Counts and the 1.0001 summary stay as recorded."""
    return (f"; exact evidence: {counts['pass_within_one']} within one, {counts['pass_above_one']} certified "
            f"above one within tolerance, {counts['pass_undecided_at_one']} undecided at one")


def fixed_plant(cand, cfg, stage, seed, block, evidence=None):
    """Rebuild all 75 proposals as well as the six demand and evidence pairs."""
    graph, route, a, via, plant = pc.fabric(cand, seed, cfg)
    require(block["plant"] == plant, "G wiring or seed")
    proof = block["stress"]
    inspect_stress(graph, proof, cfg["stress"])
    starts = [aa.sigma_of(pc.matrix(graph, a, via, seed, "counting", i)) for i in range(3)]
    require(sl.stress(graph, a, via, starts, seed, cfg["stress"]) == proof, "G reassignment replay")
    bound = Fraction(proof["num"], proof["den"])
    keys = [("counting", i) for i in range(3)] + [("search", 0), ("search", 1), ("reassigned", 0)]
    lines = []
    for row, (kind, i) in zip(block["records"], keys, strict=True):
        require((row["seed"], row["kind"], row["index"]) == (seed, kind, i), "G draw order")
        if kind == "reassigned":
            tr = pc.full_permutation(graph, proof["sigma"])
        else:
            tr = pc.matrix(graph, a, via, seed, kind, i)
        found = check_lp(row, graph, route, tr, plant, allow_unproven=True, strict=strict_witness(cfg))
        if evidence is not None:
            evidence[found] += 1
        if kind == "reassigned":
            # An undecided LP may have no replayed split; then only its price bound speaks.
            require(row["r_split"] is None or float(bound) <= row["r_split"] + 1e-9, "G contradicts replay")
            if "upper" in row:
                u = row["upper"]
                require(bound <= Fraction(u["num"], u["den"]), "G contradicts feasible flow")
        lines.append(f"{stage} n={cand.n} seed={seed} {kind}[{i}] {row['traffic_sha']} "
                     f"{row['status']} {row['verdict']} feasible={row['r_feasible']} "
                     f"split={row['r_split']} {row['elapsed_s']:.3f}s")
    return lines


def audit_fixed_draws(cfg, stage, batch, cand):
    evidence = Counter()
    reports = [fixed_plant(cand, cfg, stage, seed, block, evidence)
               for seed, block in zip(cfg[stage + "_seeds"], batch["blocks"], strict=True)]
    # Within each wave the log has one row per seed, then the next draw.
    lines = []
    for start in range(0, len(reports), cfg["workers"]):
        for wave in zip(*reports[start:start + cfg["workers"]], strict=True):
            lines.extend(wave)
    summary = fixed.summarize(batch["blocks"])
    require(summary == batch["summary"], "six-draw counts or loads")
    return lines, summary, evidence


def check_lane_units(case, cfg, ports, lanes, batch):
    """Validate speed equivalence against physical connectors on each router."""
    units = cfg["units"]
    n, d = case["n"], case["fabric_ports"]
    demand = np.full(n, case["gpus"] // (8*n))
    demand[:(case["gpus"] // 8) % n] += 1
    require(np.array_equal(demand, ports.capacity())
            and np.array_equal(demand*units["nic_gbps"], lanes.capacity()*units["lane_gbps"])
            and d * units["port_gbps"] == lanes.d * units["lane_gbps"]
            and np.all(demand+d <= case["ports"]), "H per-ToR bandwidth")
    cost = batch["cost"]
    require(cost == breakout.cost(case, ports, lanes)
            and cost["allocated_400g_pairs"] == 4*n*d
            and cost["allocated_100g_pairs"] == 16*n*d, "H link counts")
    for block in batch["blocks"]:
        info = block["plant"]
        g, *_ = pc.fabric(lanes, info["seed"], cfg)
        wiring = g.meta["plant"]
        owners = wiring.rport_router
        require(wiring.lanes == 4 and np.all(np.bincount(owners[owners >= 0], minlength=n) == d)
                and len(g.meta["paths"].kind) == n*d*2
                and info["active_links"] + info["self_loops"] + info["too_long"] == n*d*2,
                "H physical port and lane inventory")


def control_lines(cfg, batch, ports, lanes, history, evidence=None):
    """Two original U8 random draws are already in each six-draw block."""
    seeds = cfg["historical_seeds"]
    kinds = [("u8_counting", i) for i in range(3)] + [("a_plant", 0)]
    if ports.d % 4:
        kinds.append(("a_template", 0))
    expected = [(s, kind, i) for kind, i in kinds for s in seeds]
    rows = batch["controls"]
    lines = []
    for s, block in zip(seeds, batch["blocks"], strict=True):
        graph, _, a, via, _ = pc.fabric(lanes, s, cfg)
        for i in range(2):
            tr = pc.matrix(graph, a, via, s, "search", i)
            require(history[s]["search", i][1] == aa.traffic_sha(tr, ports.capacity()), "H random control")
    for (seed, kind, i), row in zip(expected, rows, strict=True):
        require((row["seed"], row["kind"], row["index"]) == (seed, kind, i), "H control identity")
        graph, route, _, _, info = pc.fabric(lanes, seed, cfg)
        sigma, original = history[seed][kind, i]
        tr = pc.full_permutation(graph, sigma)
        require(row["original_sha"] == aa.traffic_sha(tr, ports.capacity()) == original,
                "H original 400G traffic")
        found = check_lp(row, graph, route, tr, info, allow_unproven=True, strict=strict_witness(cfg))
        if evidence is not None:
            evidence[found] += 1
        lines.append(f"control n={lanes.n} seed={seed} {kind}[{i}] {original} -> {row['traffic_sha']} "
                     f"{row['status']} {row['verdict']} feasible={row['r_feasible']} "
                     f"split={row['r_split']} {row['elapsed_s']:.3f}s")
    require(batch["control_summary"] == fixed.summarize([{"records": rows}]), "H control summary")
    return lines


def verify_breakout(record):
    cfg, logged = provenance(record, BREAKOUT)
    source = follow._read(cfg["source"])
    lines, findings = [], []
    order = [(case, stage) for case in cfg["cases"] for stage in ("historical", "holdout")]
    for (case, stage), batch in zip(order, record["result"]["batches"], strict=True):
        ports, lanes = breakout.candidates(case, cfg["units"])
        require(batch["stage"] == stage and batch["case"] == case
                and batch["baseline"] == pc.baseline(case), "H stage or Clos reference")
        sample_lines, summary, evidence = audit_fixed_draws(cfg, stage, batch, lanes)
        lines.extend(sample_lines)
        check_lane_units(case, cfg, ports, lanes, batch)
        findings.append(f"{case['gpus']} GPUs {stage} {summary['counts']}, "
                        f"{summary['strict_flows']} flows within capacity using 100G lanes"
                        + evidence_note(evidence))
        if stage == "historical":
            old = breakout.history(cfg, source, case)
            control_evidence = Counter()
            lines.extend(control_lines(cfg, batch, ports, lanes, old, control_evidence))
            findings.append(f"{case['gpus']} GPUs additional controls {batch['control_summary']['counts']}"
                            + evidence_note(control_evidence))
        else:
            require("controls" not in batch and "control_summary" not in batch, "H leaked controls")
    require(logged == lines, "H does not match log")
    return len(lines), findings


def verify_fixed(record):
    cfg, logged = provenance(record, FIXED)
    lines, findings = [], []
    for (case, cand, stage), batch in zip(fixed.design(cfg), record["result"]["batches"], strict=True):
        base = pc.baseline(case)
        require(batch["stage"] == stage and batch["case"] == case and batch["baseline"] == base
                and batch["cost"] == pc.cost(case, base, cand), "G stage or physical cost")
        sample_lines, summary, evidence = audit_fixed_draws(cfg, stage, batch, cand)
        lines.extend(sample_lines)
        findings.append(f"{case['gpus']} GPUs n={cand.n} {stage} {summary['counts']}, "
                        f"{summary['strict_flows']} flows within unit capacity" + evidence_note(evidence))
    require(logged == lines, "G does not match log")
    return len(lines), findings


def validate(record, name=NAME):
    if name == BREAKOUT:
        return verify_breakout(record)
    if name == FIXED:
        return verify_fixed(record)
    if name in (REASSIGNED, TIGHT):
        return verify_reassigned(record, name)
    if name == SHARED:
        return verify_shared(record)
    cfg, logged = provenance(record, name)
    data = record["result"]["cases"]
    require(len(data) == len(cfg["cases"]), "case inventory")
    lines = []
    findings = [verify_case(case, cfg, stored, lines) for case, stored in zip(cfg["cases"], data)]
    require(lines == logged, "LP rows disagree with run.log")
    return len(lines), findings


def check(gate, newest_result, notes):
    original = None
    for unit, name in (("P3-U20C", NAME), ("P3-U20D", EXTENSION), ("P3-U20E", SHARED),
                       ("P3-U20F", REASSIGNED), ("P3-U20F2", TIGHT), ("P3-U20G", FIXED),
                       ("P3-U20H", BREAKOUT)):
        try:
            record = newest_result(name)
            archive.check_path(ROOT / "results", name, record)
            count, findings = validate(record, name)
            if name == NAME:
                original = record
            elif name == EXTENSION:
                require(original is not None, "C evidence required to interpret D")
                check_extension(original, record)
        except (OSError, ValueError, TypeError, IndexError, KeyError, OverflowError, AttributeError,
                zlib.error, subprocess.SubprocessError) as exc:
            gate(unit, "physical crossover audit", False, f"withheld ({str(exc)[:130]})", "valid evidence")
            continue
        if name == SHARED:
            gate(unit, "original and reassigned permutations, all path prices", True,
                 f"{count} LP inputs", "pinned source records and valid unrestricted bounds")
        elif name == BREAKOUT:
            gate(unit, "four-lane breakout and same-demand controls", True,
                 f"{count} LPs", "fixed physical budgets, all controls and attack trials verified")
        elif name == FIXED:
            gate(unit, "fixed designs, six draws and all reassignment trials", True,
                 f"{count} LPs", "reconstructed plants, historical and new seeds separate")
        elif name in (REASSIGNED, TIGHT):
            gate(unit, "reassigned demands and Spraypoint evidence", True,
                 f"{count} LPs", "fixed E2 winners tested once per configuration")
        else:
            gate(unit, "ordered sizes, disjoint seeds and exact certificates", True,
                 f"{count} LPs", "clean run, all earlier sizes accounted for, integer flow or price proof")
        notes.extend(f"{unit} {x}" for x in findings)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--replay", action="store_true", help="also repeat every E2 reassignment and cut")
    args = parser.parse_args()
    for name in CONFIG_HASH:
        result = sorted((ROOT / "results" / name).glob("*/result.json"))[-1]
        record = json.loads(result.read_text())
        archive.check_path(ROOT / "results", name, record)
        total, messages = validate(record, name)
        if name == NAME:
            original = record
        elif name == EXTENSION:
            check_extension(original, record)
        print(f"{name}: {total} LP inputs verified", *messages, sep="\n", flush=True)
        if name == SHARED and args.replay:
            fresh = sl.run(record["config"], logging.getLogger(name))
            require(record["result"] == fresh, "E replay differs")
            print("All E1 and E2 prices, permutations and costs reproduced")
