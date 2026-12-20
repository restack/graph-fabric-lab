"""P3-U20 A: the U8 enlarged designs on actual ShuffleBox plants, a replication (phase3/notes/u20a.md).

Inputs: the U8 crossover-audit record, pinned by sha256. Its `pass: true` designs (147 ToRs / 46 links and
291 / 92, NIC loads c_lo/c_hi on the first count_hi ToRs, Spraypoint p = 3, h = 4) and their recorded
demands (graph seeds x search 0-1 and counting 0-2) are rebuilt with permutation_audit and must hash to the
record's traffic_sha.

Plants: shufflebox.generate(n, d, seed) with `wiring`, parallel links kept, one per (design, graph seed). The
role `plant` has d = design d - (d mod 4), the links four-lane cabling can give (44 for 46, 92 for 92); the
role `template` (only where d mod 4 > 0) has d = 4 ceil(d / 4) lanes and a budget of n * budget_d directed
link units, an optimistic model of choosing at most budget_d of the pre-wired lanes per switch. Every plant
must pass shufflebox.audit. A plant carries the design's NIC loads; Spraypoint on it uses the graph seed.

Per (design, graph seed):
  replay        the recorded demands as LPs on the plant (role plant): adversarial_audit.solve with the
                registered HiGHS options, the load of the LP's own split (realized_load / arc capacity), ECMP,
                and a weak-duality bound from the capacity duals (integer lengths, both signs, larger kept).
  witness       per plant and template: counting_permutation on A (directed parallel-link counts of active
                fiber paths) and b[s, t] = sum_v min(A[s, v], A[v, t]), ties by default_rng([seed, stream,
                draw]). Any routing at congestion r needs 3 sum c <= r (B + sum (2a + b)), a = A[s, sigma(s)],
                b = b[s, sigma(s)], B = sum A (plant) or n * budget_d (template): the exact fraction
                3 sum c / (B + sum (2a + b)) is a lower bound on r. Also the U7 integer floor sum f(c) - B.
  control       the witness permutation as an LP on the design's logical graph (permutation_audit._fabric),
                with the same split replay and weak-duality bound.
Classes (tol = pass_tolerance, exact rational test for every bound):
  LP rows       pass: plant audit and routing verified, Optimal, max(r_feasible, r_split) <= 1 + tol;
                proven_overload: weak-duality bound > 1 + tol; inconsistent: both; fail_unproven: verified,
                Optimal, above 1 + tol unproven; unresolved: anything else; not_run: stopped before start.
  witnesses     proven_overload when the counting bound > 1 + tol, else no_proof.
Budget: every LP runs in its own process with budget.process_s of wall time (HiGHS stops at that minus the
setup and post_reserve_s), at most budget.workers at once, lp.threads threads. After an LP ends at a time limit
or is killed, no further LP starts and the rest are not_run.
"""

import hashlib
import json
import math
import os
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from fractions import Fraction
from functools import cache
from pathlib import Path

import numpy as np

from rnglab import oversub, shufflebox
from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import capacity_bound as cb
from rnglab.experiments import nonblocking_search as ns
from rnglab.experiments import permutation_audit as pa
from rnglab.experiments import spread
from rnglab.spraypoint import SpraypointConfig, build
from rnglab.verify import verify

FIELDS = ("n", "d", "c_lo", "c_hi", "count_hi")
SOURCE_DRAWS = {"search": (0, 1), "counting": (0, 1, 2)}
LANES = shufflebox.F_R
TIMEOUT, KILLED = aa.TIMEOUT, aa.KILLED
THREAD_VARS = ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS")
UNRESOLVED = ("unresolved", "not_run")


# ----- inputs -----

def source(config: dict) -> dict:
    """The pinned U8 record; refuses changed bytes."""
    blob = Path(config["source"]["record"]).read_bytes()
    digest = hashlib.sha256(blob).hexdigest()
    if digest != config["source"]["sha256"]:
        raise ValueError(f"source record sha256 {digest} is not the registered {config['source']['sha256']}")
    return json.loads(blob)


def designs(config: dict, record: dict) -> list[dict]:
    """Each registered design matched to the source's passing design, with its records for config seeds."""
    if record.get("kind") != "crossover_audit" or record["config"]["lp"] != config["lp"]:
        raise ValueError("source record is not a crossover audit with the registered LP options")
    out = []
    for want in config["designs"]:
        case = [c for c in record["result"]["cases"] if c["gpus"] == want["gpus"] and c["ports"] == want["ports"]]
        if len(case) != 1:
            raise ValueError(f"source has {len(case)} cases for {want['gpus']} GPUs, {want['ports']} ports")
        passing = [d for d in case[0]["designs"] if d["pass"]]
        if len(passing) != 1 or any(passing[0]["candidate"][k] != want[k] for k in FIELDS):
            raise ValueError(f"source passing design {[d['candidate'] for d in passing]} is not {want}")
        if want["c_hi"] * want["count_hi"] + want["c_lo"] * (want["n"] - want["count_hi"]) != want["gpus"] // 8:
            raise ValueError("NIC loads do not add up to one rail's endpoints")
        records = [r for r in passing[0]["records"] if r["seed"] in config["seeds"]]
        keys = sorted((r["seed"], r["kind"], r["index"]) for r in records)
        expect = sorted((s, k, i) for s in config["seeds"] for k, draws in SOURCE_DRAWS.items() for i in draws)
        if keys != expect:
            raise ValueError(f"source records {keys} are not seeds x {SOURCE_DRAWS}")
        for r in records:
            if any(r[k] != want[k] for k in (*FIELDS, "p", "h")):
                raise ValueError(f"source record {r['seed']} {r['kind']} {r['index']} is not on design {want}")
        clos = case[0]["clos"]
        out.append(want | {"records": records, "switches": passing[0]["switches"], "saving": passing[0]["saving"],
                           "clos_ideal": clos["ideal"], "clos_wired": clos["wired"]})
    return out


def plants(config: dict) -> list[dict]:
    """Registered plants, checked against the cabling rule and the port budget of their design."""
    by_gpus = {d["gpus"]: d for d in config["designs"]}
    out = []
    for p in config["plants"]:
        des = by_gpus[p["gpus"]]
        if p["n"] != des["n"] or p["graph"] != "shufflebox":
            raise ValueError(f"plant {p} does not match design {des}")
        if p["role"] == "plant":
            if p["d"] != des["d"] - des["d"] % LANES or p["d"] + des["c_hi"] > des["ports"]:
                raise ValueError(f"plant {p}: d must be {des['d']} - ({des['d']} mod {LANES}) within the ports")
        elif p["role"] == "template":
            if (des["d"] % LANES == 0 or p["d"] != LANES * math.ceil(des["d"] / LANES)
                    or p["budget_d"] != des["d"] or p["budget_d"] + des["c_hi"] > des["ports"]):
                raise ValueError(f"template {p}: lanes must round {des['d']} up to {LANES}, budget {des['d']}")
        else:
            raise ValueError(f"unknown plant role {p['role']!r}")
        out.append(p)
    roles = [(p["gpus"], p["role"]) for p in out]
    if len(set(roles)) != len(roles) or {g for g, r in roles if r == "plant"} != set(by_gpus):
        raise ValueError("one plant per design and at most one template")
    return out


def capacity(des: dict) -> np.ndarray:
    return ns.Candidate(*(des[k] for k in FIELDS)).capacity()


def logical(des: dict, seed: int):
    """(topo, routing, adj, cn) of the U8 logical graph and its Spraypoint routing."""
    return pa._fabric(*(des[k] for k in FIELDS), seed, des["p"], des["h"])


@cache
def _plant(n: int, d: int, seed: int, wiring_json: str):
    return shufflebox.generate(n, d, seed, **json.loads(wiring_json))


def plant_graph(des: dict, d: int, seed: int, wiring: dict):
    """The traced plant with the design's NIC loads."""
    topo = _plant(des["n"], d, seed, json.dumps(wiring, sort_keys=True))
    return replace(topo, capacity=ns._frozen(capacity(des), np.float64))


@cache
def _plant_routing(n: int, d: int, seed: int, wiring_json: str, p: int, h: int, design_json: str):
    topo = plant_graph(json.loads(design_json), d, seed, json.loads(wiring_json))
    return topo, build(topo, SpraypointConfig(p=p, h=h, seed=seed))


def plant_fabric(des: dict, d: int, seed: int, wiring: dict):
    """(topo, routing): the plant with NIC loads and Spraypoint p, h, graph seed."""
    core = {k: des[k] for k in (*FIELDS, "p", "h")}
    return _plant_routing(des["n"], d, seed, json.dumps(wiring, sort_keys=True), des["p"], des["h"],
                          json.dumps(core, sort_keys=True))


def multiplicity(topo) -> np.ndarray:
    """int64[n, n]: parallel links between each pair of routers (0 on the diagonal)."""
    a = np.zeros((topo.n, topo.n), dtype=np.int64)
    a[topo.arc_src, topo.nbr] = topo.arc_capacity
    return a


def two_hop(a: np.ndarray) -> np.ndarray:
    """int64[n, n]: b[s, t] = sum_v min(a[s, v], a[v, t])."""
    b = np.zeros_like(a)
    for k in range(1, int(a.max(initial=0)) + 1):
        layer = (a >= k).astype(np.int64)
        b += layer @ layer
    return b


def adjacency_sha(topo) -> str:
    return hashlib.sha1(np.concatenate([topo.arc_src.astype(np.int64), topo.nbr.astype(np.int64),
                                        topo.arc_capacity.astype(np.int64)]).tobytes()).hexdigest()[:12]


def plant_summary(topo) -> dict:
    audit = shufflebox.audit(topo)
    a = multiplicity(topo)
    return {"links": int(a.sum() // 2), "arc_units": int(a.sum()), "distinct_pairs": int((a > 0).sum() // 2),
            "mean_neighbors": float((a > 0).sum() / topo.n), "max_parallel": int(a.max()),
            "paths": audit["paths"], "degree": audit["degree"], "violations": audit["violations"],
            "audit_ok": not any(audit["violations"].values()), "adjacency_sha": adjacency_sha(topo)}


def witness(a: np.ndarray, c: np.ndarray, seed: int, counting: dict, budget: int | None, tol: float) -> dict:
    """The counting permutation on a and its exact routing-free lower bound on r."""
    two = two_hop(a)
    sigma = cb.counting_permutation(a, two, c, np.random.default_rng([seed, counting["stream"], counting["draw"]]))
    aa.check_permutation(np.arange(c.size), sigma, c)
    c = c.astype(np.int64)
    s = np.arange(c.size)
    one, via = a[s, sigma], two[s, sigma]
    units = int(a.sum()) if budget is None else int(budget)
    num, den = 3 * int(c.sum()), units + int((2 * one + via).sum())
    required = int(cb.arc_floor(c, one, via).sum())
    tr = pa._traffic(s, sigma, np.ones(c.size), "counting")
    cls = "proven_overload" if aa.above(num, den, tol) else "no_proof"
    return {"sigma": aa.pack(sigma, aa.SIGMA_DTYPE), "traffic_sha": aa.traffic_sha(tr, c.astype(np.float64)),
            "nics": int(c.sum()), "direct": one.tolist(), "two_hop": via.tolist(), "direct_sum": int(one.sum()),
            "two_hop_sum": int(via.sum()), "short_above_demand": int((one + via > c).sum()), "units": units,
            "required_at_r1": required, "excess": required - units, "num": num, "den": den, "r_lb": num / den,
            "class": cls}


# ----- one LP in its own process -----

def _lp(args: dict) -> dict:
    """LP of one demand on a plant or the logical graph: split replay, ECMP, weak-duality bound."""
    start = args["started"]
    t0 = time.perf_counter()
    des, seed, budget = args["design"], args["seed"], args["budget"]
    if args["graph"] == "plant":
        topo, routing = plant_fabric(des, args["plant_d"], seed, args["wiring"])
        plant_ok = not any(shufflebox.audit(topo)["violations"].values())
    else:
        topo, routing, _, _ = logical(des, seed)
        plant_ok = None
    report = verify(topo, routing)
    sigma = aa.unpack(args["sigma"], aa.SIGMA_DTYPE)
    tr = pa._traffic(np.arange(topo.n), sigma, np.ones(topo.n), args["kind"])
    sha = aa.traffic_sha(tr, topo.capacity)
    if sha != args["traffic_sha"]:
        raise ValueError(f"demand {sha} is not the registered {args['traffic_sha']}")
    demand = aa.integer_demand(tr, topo.capacity)
    t1 = time.perf_counter()
    left = budget["process_s"] - (time.monotonic() - start) - budget["post_reserve_s"]
    limit = max(1.0, min(float(args["lp"]["time_limit"]), left))
    result, x, c, index, duals, info = aa.solve(topo, routing, tr, **(args["lp"] | {"time_limit": limit}))
    t2 = time.perf_counter()
    r_split = float((aa.realized_load(topo, routing, c, x, index) / topo.arc_capacity).max()) if x.size else None
    del c, x
    ecmp_r = oversub.ecmp(topo, routing, tr).r
    best = None
    rows = routing.dst_index[tr.dst]
    for sign in (1, -1):
        lengths = aa.lengths_from_duals(duals, sign, args["scale_bits"]) if duals.size else None
        if lengths is None:
            continue
        dist = aa.distances(topo, routing, lengths)
        b = aa.bound(demand, aa.first_hop_distances(topo, lengths, dist, tr.src, rows), topo, lengths)
        if best is None or Fraction(b["num"], b["den"]) > Fraction(best[1]["num"], best[1]["den"]):
            best = (sign, b, lengths)
    certificate = None
    if best is not None:
        sign, b, lengths = best
        certificate = {"sign": sign, "scale_bits": args["scale_bits"], **b,
                       "lengths_nonzero": int((lengths > 0).sum()), "lengths": aa.pack(lengths, np.uint32)}
    return {"status": result.status, "plant_ok": plant_ok, "verify_ok": report.ok,
            "routing_sha": aa.routing_sha(routing), "adjacency_sha": adjacency_sha(topo), "traffic_sha": sha,
            "r": result.r, "r_feasible": result.r_feasible if result.lam > 0 else None,
            "r_dual": 1 / result.dual_bound if result.dual_bound > 0 else math.inf, "r_split": r_split,
            "ecmp_r": ecmp_r, "certificate": certificate, "time_limit_s": limit,
            "columns": result.size["columns"], "rows": result.size["rows"], "nonzeros": result.size["nonzeros"],
            "build_s": t1 - t0, "solve_s": result.timing["solve_s"], "matrix_s": result.timing["build_s"],
            "post_s": time.perf_counter() - t2, "peak_rss_mb": result.timing["peak_rss_mb"],
            "pdlp_iterations": result.timing["pdlp_iterations"], **info}


STAGES = {"lp": _lp}


def _stage(stage: str, args: dict, limit: float) -> dict:
    """One stage in a fresh process with a hard wall limit; a kill or a crash is a status."""
    start = time.monotonic()
    try:
        proc = subprocess.run([sys.executable, "-m", "rnglab.experiments.physical_baseline", stage],
                              input=json.dumps(args), capture_output=True, text=True, timeout=limit, check=True)
    except subprocess.TimeoutExpired:
        return {"status": KILLED, "wall_s": time.monotonic() - start}
    except subprocess.CalledProcessError as exc:
        return {"status": f"worker exited {exc.returncode}: {exc.stderr[-800:]}", "wall_s": time.monotonic() - start}
    out = json.loads(proc.stdout)
    out["wall_s"] = time.monotonic() - start
    return out


# ----- classification -----

def classify(lp: dict | None, tol: float) -> str:
    """Class of an LP row from its raw numbers (section 4 of the note)."""
    if lp is None:
        return "not_run"
    cert = lp.get("certificate")
    proven = bool(cert) and aa.above(cert["num"], cert["den"], tol)
    ok = (lp.get("status") == "Optimal" and lp.get("verify_ok") is True and lp.get("plant_ok") is not False
          and lp.get("r_feasible") is not None and lp.get("r_split") is not None)
    passes = ok and max(lp["r_feasible"], lp["r_split"]) <= 1 + tol
    if passes and proven:
        return "inconsistent"
    if passes:
        return "pass"
    if proven:
        return "proven_overload"
    return "fail_unproven" if ok else "unresolved"


def verdict(classes: list[str]) -> str:
    if "inconsistent" in classes:
        return "inconsistent"
    if "proven_overload" in classes:
        return "proven_fail"
    if "fail_unproven" in classes:
        return "fail"
    if any(c in UNRESOLVED for c in classes):
        return "unresolved"
    return "pass_sample"


def counts(values) -> dict:
    out: dict[str, int] = {}
    for v in values:
        out[v] = out.get(v, 0) + 1
    return dict(sorted(out.items()))


def _spread(rows: list[dict], key: str) -> dict | None:
    values = [r[key] for r in rows if r.get(key) is not None]
    return spread(values) if values else None


def summary(lps: list[dict], witnesses: list[dict]) -> dict:
    """Classes, verdicts and spreads per group, all from the rows."""
    out = {"replay": {}, "witnesses": {}, "controls": {}}
    for gpus in sorted({r["gpus"] for r in lps if r["group"] == "replay"}):
        rows = [r for r in lps if r["group"] == "replay" and r["gpus"] == gpus]
        classes = [r["class"] for r in rows]
        out["replay"][str(gpus)] = {
            "plant_d": rows[0]["plant_d"], "classes": counts(classes), "verdict": verdict(classes),
            "r_feasible": _spread(rows, "r_feasible"), "r_split": _spread(rows, "r_split"),
            "r_lb": _spread([r.get("certificate") or {} for r in rows], "r_lb"), "ecmp_r": _spread(rows, "ecmp_r"),
            "u8_r_split": spread([r["u8"]["r_split"] for r in rows])}
    for key in sorted({(w["gpus"], w["role"]) for w in witnesses}):
        rows = [w for w in witnesses if (w["gpus"], w["role"]) == key]
        out["witnesses"][f"{key[0]}/{key[1]}"] = {
            "classes": counts(w["class"] for w in rows), "excess": [w["excess"] for w in rows],
            "fractions": [f"{w['num']}/{w['den']}" for w in rows], "r_lb": spread([w["r_lb"] for w in rows])}
        ctrl = [r for r in lps if r["group"] == "control" and (r["gpus"], r["witness"]) == key]
        classes = [r["class"] for r in ctrl]
        out["controls"][f"{key[0]}/{key[1]}"] = {
            "classes": counts(classes), "verdict": verdict(classes), "r_feasible": _spread(ctrl, "r_feasible"),
            "r_split": _spread(ctrl, "r_split")}
    ran = [r for r in lps if r["class"] != "not_run"]
    out["lps"] = {"count": len(lps), "ran": len(ran), "classes": counts(r["class"] for r in lps),
                  "max_wall_s": max((r["wall_s"] for r in ran), default=None),
                  "max_solve_s": max((r["solve_s"] for r in ran if r.get("solve_s") is not None), default=None),
                  "max_peak_rss_mb": max((r["peak_rss_mb"] for r in ran if r.get("peak_rss_mb")), default=None)}
    out["inconsistent"] = any(r["class"] == "inconsistent" for r in lps)
    return out


# ----- run -----

def prepare(config: dict, des: dict, plant_rows: list[dict], seed: int, log) -> tuple[dict, list, list]:
    """Logical graph, rebuilt source demands, plants and witnesses of one (design, graph seed)."""
    tol, wiring = config["pass_tolerance"], config["wiring"]
    topo, routing, adj, cn = logical(des, seed)
    report = verify(topo, routing)
    fabric = {"gpus": des["gpus"], "seed": seed,
              "logical": {"routing_sha": aa.routing_sha(routing), "verify_ok": report.ok,
                          "adjacency_sha": adjacency_sha(topo), "links": int(topo.arc_capacity.sum() // 2)}}
    c = capacity(des)
    demands = []
    for r in sorted((r for r in des["records"] if r["seed"] == seed), key=lambda r: (r["kind"], r["index"])):
        tr = pa._matrix(r, topo, adj, cn)
        aa.check_permutation(tr.src, tr.dst, topo.capacity)
        sha = aa.traffic_sha(tr, topo.capacity)
        if sha != r["traffic_sha"] or not np.array_equal(tr.src, np.arange(topo.n)) or not np.all(tr.rate == 1):
            raise ValueError(f"seed {seed} {r['kind']} {r['index']}: demand {sha} is not the source's "
                             f"{r['traffic_sha']}")
        demands.append({"kind": r["kind"], "index": r["index"], "traffic_sha": sha,
                        "sigma": aa.pack(aa.sigma_of(tr), aa.SIGMA_DTYPE),
                        "u8": {k: r[k] for k in ("status", "verify_ok", "r_feasible", "r_split", "ecmp_r",
                                                 "r_count")}})
    witnesses = []
    for p in plant_rows:
        graph = plant_graph(des, p["d"], seed, wiring)
        info = plant_summary(graph)
        if not info["audit_ok"]:
            raise ValueError(f"{p['role']} {des['gpus']} seed {seed} fails the plant audit {info['violations']}")
        budget = p["n"] * p["budget_d"] if p["role"] == "template" else None
        if p["role"] == "plant":
            ptopo, prouting = plant_fabric(des, p["d"], seed, wiring)
            info |= {"routing_sha": aa.routing_sha(prouting), "verify_ok": verify(ptopo, prouting).ok}
        fabric[p["role"]] = {"d": p["d"], **info}
        w = witness(multiplicity(graph), c, seed, config["counting"], budget, tol)
        w = {"gpus": des["gpus"], "seed": seed, "role": p["role"], "n": p["n"], "d": p["d"], **w}
        witnesses.append(w)
        log.info("%d GPUs seed %d %s d=%d: %d links on %d pairs (mean %.2f neighbours), counting witness needs %d "
                 "of %d units (excess %d), r >= %d/%d = %.6f, %s", des["gpus"], seed, p["role"], p["d"],
                 info["links"], info["distinct_pairs"], info["mean_neighbors"], w["required_at_r1"], w["units"],
                 w["excess"], w["num"], w["den"], w["r_lb"], w["class"])
    return fabric, demands, witnesses


def run(config: dict, log) -> dict:
    for var in THREAD_VARS:
        os.environ[var] = "1"
    record = source(config)
    des_rows = designs(config, record)
    plant_rows = plants(config)
    tol, budget = config["pass_tolerance"], config["budget"]
    if config["lp"]["threads"] != 1 or budget["workers"] > 3 or budget["process_s"] > 3600:
        raise ValueError("the registered budget is one thread, at most 3 LPs at once and 1 h per LP")
    log.info("source %s (%s), %d designs, plants %s", record["run"], config["source"]["sha256"][:12],
             len(des_rows), [(p["gpus"], p["role"], p["d"]) for p in plant_rows])

    fabrics, witnesses, jobs = [], [], []
    for des in des_rows:
        mine = [p for p in plant_rows if p["gpus"] == des["gpus"]]
        plant_d = next(p["d"] for p in mine if p["role"] == "plant")
        core = {k: des[k] for k in ("gpus", "ports", *FIELDS, "p", "h")}
        for seed in config["seeds"]:
            fabric, demands, wits = prepare(config, des, mine, seed, log)
            fabrics.append(fabric)
            witnesses += wits
            for m in demands:
                jobs.append({"group": "replay", "gpus": des["gpus"], "seed": seed, "graph": "plant",
                             "plant_d": plant_d, "witness": None, "kind": m["kind"], "index": m["index"],
                             "traffic_sha": m["traffic_sha"], "sigma": m["sigma"], "u8": m["u8"], "design": core})
            for w in wits:
                jobs.append({"group": "control", "gpus": des["gpus"], "seed": seed, "graph": "logical",
                             "plant_d": None, "witness": w["role"], "kind": "counting", "index": None,
                             "traffic_sha": w["traffic_sha"], "sigma": w["sigma"], "u8": None, "design": core})
    jobs.sort(key=lambda j: -j["design"]["n"])  # the large LPs first
    log.info("%d LPs (%d replays, %d controls), %d at once, %d s per LP process", len(jobs),
             sum(j["group"] == "replay" for j in jobs), sum(j["group"] == "control" for j in jobs),
             budget["workers"], budget["process_s"])

    stop = threading.Event()
    reasons: list[str] = []
    t0 = time.perf_counter()

    def solve_one(job: dict) -> dict:
        tag = (f"{job['group']} {job['gpus']} seed {job['seed']} "
               + (f"{job['kind']} {job['index']}" if job["group"] == "replay" else f"{job['witness']} witness"))
        if stop.is_set():
            return {"not_run": reasons[0]}
        args = {"graph": job["graph"], "design": job["design"], "seed": job["seed"], "plant_d": job["plant_d"],
                "wiring": config["wiring"], "kind": job["kind"], "sigma": job["sigma"],
                "traffic_sha": job["traffic_sha"], "lp": config["lp"], "budget": budget,
                "scale_bits": config["certificate"]["scale_bits"], "started": time.monotonic()}
        out = _stage("lp", args, float(budget["process_s"]))
        status = out["status"]
        if status.startswith(TIMEOUT) or out["wall_s"] > budget["process_s"]:
            if not stop.is_set():
                reasons.append(f"LP {tag} reached the time budget ({status}, {out['wall_s']:.0f} s)")
            stop.set()
        cert = out.get("certificate")
        log.info("[%.0f s] %s: %s r_feasible %s r_split %s r_lb %s ECMP %s (solve %s s, wall %.0f s)",
                 time.perf_counter() - t0, tag, status, _f(out.get("r_feasible")), _f(out.get("r_split")),
                 _f(cert["r_lb"]) if cert else "none", _f(out.get("ecmp_r")), _f(out.get("solve_s"), 1),
                 out["wall_s"])
        return out

    with ThreadPoolExecutor(budget["workers"]) as pool:
        results = list(pool.map(solve_one, jobs))

    lps = []
    for job, res in zip(jobs, results):
        row = {k: v for k, v in job.items() if k not in ("sigma", "design")}
        if "not_run" in res:
            row |= {"lp": None, "not_run": res["not_run"], "class": "not_run"}
        else:
            row |= res
            row["class"] = classify(res, tol)
        lps.append(row)
    lps.sort(key=lambda r: (r["group"] != "replay", r["gpus"], r["seed"], r["witness"] or "", r["kind"],
                            -1 if r["index"] is None else r["index"]))
    out = {"source": {"record": config["source"]["record"], "sha256": config["source"]["sha256"],
                      "run": record["run"], "git": record["git"]},
           "designs": [{k: v for k, v in d.items() if k != "records"} for d in des_rows],
           "fabrics": fabrics, "witnesses": witnesses, "lps": lps, "early_stop": reasons,
           "summary": summary(lps, witnesses)}
    s = out["summary"]
    log.info("replay %s; witnesses %s; controls %s; early stop: %s", {k: v["classes"] for k, v in s["replay"].items()},
             {k: v["classes"] for k, v in s["witnesses"].items()}, {k: v["classes"] for k, v in s["controls"].items()},
             reasons or "none")
    if s["inconsistent"]:
        log.info("INCONSISTENT: a pass and a proven overload on the same LP; the run is void")
    return out


def _f(value, digits: int = 6) -> str:
    return "none" if value is None else f"{value:.{digits}f}"


if __name__ == "__main__":
    # "started" is the parent's time.monotonic() at launch: CLOCK_MONOTONIC is shared by every process.
    print(json.dumps(STAGES[sys.argv[1]](json.load(sys.stdin)),
                     default=lambda v: v.item() if isinstance(v, np.generic) else v))
