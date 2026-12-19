"""P3-U20 C and D. Verify the ordered search and replay its primal and dual evidence.

Run from the repo root with uv run python scripts/gate_units/p3u20.py.
No LP solver runs here. A holdout failure is a result, not a record defect.
"""

import hashlib
import json
import math
import re
import subprocess
import zlib
from datetime import datetime
from fractions import Fraction
from pathlib import Path

import numpy as np
import yaml

from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import physical_crossover as pc
from rnglab.experiments import physical_witness as pw

ROOT = Path(__file__).resolve().parents[2]
NAME = "p3u20-physical-crossover"
EXTENSION = "p3u20-expanded-sample"
# Both YAML files are pinned separately. D does not change C.
CONFIG_HASH = {NAME: "8e98c9d15744e1944b4b3a9bcdb0c5b054650fdec926f03de621e3ceb6d2d13a",
               EXTENSION: "2ff4684295d12ee930ffb0de8c99c7dfef4d74cbcc87b442ef63c5be61fa8e17"}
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
    log = (folder / "run.log").read_text()
    require(f"git commit {sha}\n" in log and f"done in {record['elapsed_s']:.1f} s" in log, "run log")
    return cfg, [x.split(" INFO ", 1)[1] for x in log.splitlines() if " feasible=" in x]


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


def check_lp(row, g, rt, tr, plant):
    require(row["verify_ok"] is True and row["status"] == "Optimal", "routing or LP status")
    require(row["fabric_sha256"] == plant["sha256"] and
            row["traffic_sha"] == aa.traffic_sha(tr, g.capacity), "LP input")
    require(all(positive(row[k]) for k in ("lp_s", "elapsed_s", "columns", "rss_mb",
                                         "r_feasible", "r_split", "ecmp_r"))
            and row["lp_s"] <= row["elapsed_s"] < 3600, "non-finite load or timing")
    peak = max(row["r_split"], row["r_feasible"])
    if peak <= float(LIMIT):
        require("lower" not in row and row["verdict"] == "pass", "pass classification")
        upper = row["upper"]
        r = pw.check_flow(g, rt, tr, upper["flow"], upper["scale"])
        require((r.numerator, r.denominator) == (upper["num"], upper["den"]) and 0 < r <= LIMIT,
                "exact feasible flow")
    else:
        require("upper" not in row and row["verdict"] == "proven_overload", "uncertified rejection")
        lower = row["lower"]
        bound = pw.check_prices(g, rt, tr, lower["prices"])
        require(lower == dict(prices=lower["prices"], **bound)
                and LIMIT < Fraction(bound["num"], bound["den"])
                and bound["r_lb"] <= row["r_split"] + 1e-9, "dual overload proof")
    require(abs(pc.oversub.ecmp(g, rt, tr).r - row["ecmp_r"]) < 1e-9, "ECMP load")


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


def validate(record, name=NAME):
    cfg, logged = provenance(record, name)
    data = record["result"]["cases"]
    require(len(data) == len(cfg["cases"]), "case inventory")
    lines = []
    findings = [verify_case(case, cfg, stored, lines) for case, stored in zip(cfg["cases"], data)]
    require(lines == logged, "LP rows disagree with run.log")
    return len(lines), findings


def check(gate, newest_result, notes):
    for unit, name in (("P3-U20C", NAME), ("P3-U20D", EXTENSION)):
        try:
            count, findings = validate(newest_result(name), name)
        except (OSError, ValueError, TypeError, IndexError, KeyError, OverflowError,
                zlib.error, subprocess.SubprocessError) as exc:
            gate(unit, "physical crossover audit", False, f"withheld ({str(exc)[:130]})", "valid evidence")
            continue
        gate(unit, "ordered sizes, disjoint seeds and exact certificates", True,
             f"{count} LPs", "clean run, all earlier sizes accounted for, integer flow or price proof")
        notes.extend(f"{unit} {x}" for x in findings)


if __name__ == "__main__":
    for name in CONFIG_HASH:
        result = sorted((ROOT / "results" / name).glob("*/result.json"))[-1]
        total, messages = validate(json.loads(result.read_text()), name)
        print(f"{name}: {total} LPs verified", *messages, sep="\n")
