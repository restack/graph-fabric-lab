"""P3-U20 A gate: the physical baseline replication, audited from its record (phase3/notes/u20a.md section 4).

Run first:  uv run --frozen rnglab run experiments/p3u20-baseline.yaml
Check:      uv run --frozen python scripts/gate_units/p3u20a.py             (same checks as the gate entry)
Optional:   uv run --frozen python scripts/gate_units/p3u20a.py --resolve   (then also re-solves every LP)

No stored flag or class is trusted. check() and the CLI both run verify(): audit() on the record's content,
then evidence() on its run directory and git history. The replication row and the notes appear only when
the registered yaml is the plan and every step passes. The audit
- pins the config, a clean commit, the seed inventory, the run name (UTC start stamp and commit), a positive
  finite elapsed time, and the U8 source record by sha256; matches the registered designs to the source's
  passing designs and rebuilds every source demand with the U8 generator, by hash;
- refuses a row that a dict would silently collapse: duplicate fabrics, source records, LP or witness rows,
  and LP rows whose identity mixes replay and control fields;
- rebuilds each plant and template, counts the parallel links of every active fiber path from the routers at
  its two end lanes, and requires that count to be the traced graph and the recorded plant summary;
- re-derives each counting witness (the permutation from its tie-break stream, the derangement inside NIC
  classes, direct and two-hop capacities by explicit minima, the exact fraction and class);
- ties every LP row to its demand, graph and routing by hash, re-runs the routing verifier, recomputes every
  weak-duality bound from its stored lengths with separate shortest-path code, and refuses a bound above the
  row's realized split or feasible ratio (weak duality);
- reclassifies every LP from the raw numbers and the recomputed checks, refuses `inconsistent`, checks
  positive finite times, the time budget and the early-stop record, and rebuilds the summary with exactly
  the registered groups.
The evidence requires the commit to exist and be an ancestor of HEAD with experiments/p3u20-baseline.yaml
equal to the plan at that commit; the run directory named by the record, its config.yaml byte-equal to that
committed yaml and its result.json equal to the record; and run.log to hold exactly the lines the run writes
(header, source, witnesses, one line per LP at log precision, summary, completion at the elapsed time).
The comparison with the pre-check values of the note's section 1 is the registered replication test.
"""

import argparse
import base64
import binascii
import hashlib
import json
import math
import re
import subprocess
import sys
import zlib
from datetime import datetime, timedelta
from fractions import Fraction
from functools import cache
from pathlib import Path

import numpy as np
import yaml

from rnglab.experiments.physical_archive import matches

UNIT = "P3-U20A"
NAME = "p3u20-baseline"
ROOT = Path(__file__).resolve().parents[2]
PLAN = {
    "experiment": NAME, "kind": "physical_baseline", "seeds": [1, 2, 3],
    "source": {"record": "results/p3u8-crossover-audit/20261214T023447Z-ae40bcb/result.json",
               "sha256": "ded2646c3c6410d38cb7cb001358bf6240c74e10880a5821055b497e87971cc4"},
    "designs": [
        {"gpus": 20480, "ports": 64, "n": 147, "d": 46, "c_lo": 17, "c_hi": 18, "count_hi": 61, "p": 3, "h": 4},
        {"gpus": 81920, "ports": 128, "n": 291, "d": 92, "c_lo": 35, "c_hi": 36, "count_hi": 55, "p": 3, "h": 4}],
    "plants": [
        {"gpus": 20480, "role": "plant", "graph": "shufflebox", "n": 147, "d": 44},
        {"gpus": 20480, "role": "template", "graph": "shufflebox", "n": 147, "d": 48, "budget_d": 46},
        {"gpus": 81920, "role": "plant", "graph": "shufflebox", "n": 291, "d": 92}],
    "wiring": {"rooms": 10, "alpha": 1.0, "spare": 0.0, "wiring": "xor", "max_connectors": 7, "keep_parallel": True},
    "counting": {"stream": 73, "draw": 0},
    "pass_tolerance": 1e-4,
    "certificate": {"scale_bits": 32},
    "lp": {"solver": "pdlp", "tolerance": 1e-5, "threads": 1, "time_limit": 3600},
    "budget": {"workers": 3, "process_s": 3600, "post_reserve_s": 60},
}
SOURCE_DRAWS = (("counting", 0), ("counting", 1), ("counting", 2), ("search", 0), ("search", 1))
MARGIN = Fraction(1_000_000_001, 1_000_000_000)  # realized loads and feasible ratios are float sums
# Section 1 of the note: the pre-check values seen before this unit, rounded as registered there.
PRECHECK = {
    "replay": {"20480": ({"proven_overload": 15}, (1.0304, 1.0427)), "81920": ({"pass": 15}, (0.9799, 0.9856))},
    "witnesses": {"20480/plant": ([589, 591, 587], ["7680/7091", "2560/2363", "7680/7093"]),
                  "81920/plant": ([114, 223, 172], ["5120/5101", "30720/30497", "7680/7637"]),
                  "20480/template": ([50, 84, 41], ["768/763", "640/633", "7680/7639"])},
    "controls": ({"pass": 9}, (0.9274, 0.9410)),
}
INF = 1 << 60  # two INF terms still fit in int64
ERRORS = (KeyError, TypeError, ValueError, IndexError, ZeroDivisionError, AttributeError)


class AuditError(ValueError):
    """A failed check; `step` names the gate row it belongs to."""

    def __init__(self, step: str, message: str):
        super().__init__(f"{step}: {message}")
        self.step = step


def need(ok: bool, step: str, message: str) -> None:
    if not ok:
        raise AuditError(step, message)


def unpack(text: str, dtype) -> np.ndarray:
    try:
        return np.frombuffer(zlib.decompress(base64.b64decode(text, validate=True)), dtype=dtype).astype(np.int64)
    except (zlib.error, binascii.Error) as error:
        raise ValueError(f"packed array: {error}") from error


def number(value) -> bool:
    """A finite JSON number (not a bool, a string, NaN or an infinity)."""
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def positive(value) -> bool:
    return number(value) and value > 0


def demand_sha(src, dst, demand) -> str:
    """sha1 of int64 sources and destinations then float64 demands, first 12 hex digits (U8's traffic_sha)."""
    raw = np.concatenate([np.asarray(src, dtype=np.int64), np.asarray(dst, dtype=np.int64)]).tobytes()
    return hashlib.sha1(raw + np.asarray(demand, dtype=np.float64).tobytes()).hexdigest()[:12]


def nic_loads(des: dict) -> np.ndarray:
    c = np.full(des["n"], des["c_lo"], dtype=np.int64)
    c[: des["count_hi"]] = des["c_hi"]
    return c


def start_time(record: dict) -> datetime:
    """The record's UTC start, which names the run; refuses another offset or a malformed stamp."""
    try:
        started = datetime.fromisoformat(record["started_utc"])
    except (TypeError, ValueError) as error:
        raise AuditError("config", f"start stamp {record.get('started_utc')!r}: {error}") from error
    need(started.utcoffset() == timedelta(0), "config", "start stamp is not UTC")
    need(started.isoformat(timespec="seconds") == record["started_utc"], "config", "wrong start stamp precision")
    return started


def frac(text: str) -> Fraction:
    num, den = text.split("/")
    return Fraction(int(num), int(den))


# ----- rebuilt inputs, cached per (plan, design, seed) -----

def source(plan: dict) -> dict:
    blob = (ROOT / plan["source"]["record"]).read_bytes()
    need(hashlib.sha256(blob).hexdigest() == plan["source"]["sha256"], "source", "U8 record bytes changed")
    return json.loads(blob)


def source_designs(plan: dict, u8: dict) -> dict:
    """{gpus: (design, {(seed, kind, index): record})} for the registered designs."""
    need(u8.get("kind") == "crossover_audit" and u8["config"]["lp"] == plan["lp"], "source",
         "not the crossover audit or other LP options")
    out = {}
    for des in plan["designs"]:
        cases = [c for c in u8["result"]["cases"] if (c["gpus"], c["ports"]) == (des["gpus"], des["ports"])]
        need(len(cases) == 1, "source", f"{len(cases)} cases for {des['gpus']} GPUs")
        passing = [d for d in cases[0]["designs"] if d["pass"] is True]
        need(len(passing) == 1 and passing[0]["candidate"] == {k: des[k] for k in ("n", "d", "c_lo", "c_hi",
                                                                                  "count_hi")},
             "source", f"passing design is not {des}")
        need(int(nic_loads(des).sum()) * 8 == des["gpus"] and des["d"] + des["c_hi"] <= des["ports"], "source",
             "NIC loads or ports")
        mine = [r for r in passing[0]["records"] if r["seed"] in plan["seeds"]]
        records = {(r["seed"], r["kind"], r["index"]): r for r in mine}
        need(len(records) == len(mine) and sorted(records) == sorted((s, k, i) for s in plan["seeds"]
                                                                     for k, i in SOURCE_DRAWS), "source",
             f"{des['gpus']}: source records are not seeds x search 0-1, counting 0-2, once each")
        need(all(r["p"] == des["p"] and r["h"] == des["h"] and r["n"] == des["n"] and r["d"] == des["d"]
                 for r in records.values()), "source", "records on another design")
        out[des["gpus"]] = (des, records)
    need(len(out) == len(plan["designs"]), "source", "two registered designs share a GPU count")
    return out


@cache
def _logical(key: str):
    from rnglab.experiments import permutation_audit as pa  # the U8 generator of graphs and demands
    from rnglab.verify import verify

    des, seed = json.loads(key)
    topo, routing, adj, cn = pa._fabric(*(des[k] for k in ("n", "d", "c_lo", "c_hi", "count_hi")), seed,
                                        des["p"], des["h"])
    need(np.array_equal(topo.capacity, nic_loads(des)), "demands", "logical NIC loads")
    demands = {}
    for kind, index in SOURCE_DRAWS:
        tr = pa._matrix({"kind": kind, "seed": seed, "index": index}, topo, adj, cn)
        sigma = np.full(des["n"], -1, dtype=np.int64)
        sigma[np.asarray(tr.src)] = np.asarray(tr.dst)
        demands[(kind, index)] = (demand_sha(tr.src, tr.dst, tr.rate * topo.capacity[tr.src]), sigma)
    return topo, routing, verify(topo, routing).ok, demands


def logical(des: dict, seed: int):
    return _logical(json.dumps([des, seed], sort_keys=True))


@cache
def _plant(key: str):
    """The plant rebuilt, its links counted from fiber-pair end routers, and (role plant) its routing."""
    from rnglab import shufflebox
    from rnglab.spraypoint import SpraypointConfig, build
    from rnglab.verify import verify

    plan_wiring, des, p, seed = json.loads(key)
    topo = shufflebox.generate(des["n"], p["d"], seed, **plan_wiring)
    layout, paths = topo.meta["plant"], topo.meta["paths"]
    n = des["n"]
    owner = layout.rport_router
    need(np.array_equal(np.bincount(owner[owner >= 0], minlength=n), np.full(n, p["d"] // layout.lanes)),
         "plants", f"{p['role']} seed {seed}: a router without d / 4 r-ports")
    ends = owner[np.asarray(paths.fp) // layout.lanes]
    connectors = (np.asarray(paths.ports) >= 0).sum(axis=1)
    active = (connectors <= plan_wiring["max_connectors"]) & (ends[:, 0] != ends[:, 1])
    a = np.zeros((n, n), dtype=np.int64)
    np.add.at(a, (ends[active, 0], ends[active, 1]), 1)
    np.add.at(a, (ends[active, 1], ends[active, 0]), 1)
    need(int(a.sum()) + 2 * int((~active).sum()) == n * p["d"], "plants", "every lane must end one fiber path")
    traced = np.zeros_like(a)
    traced[topo.arc_src, topo.nbr] = topo.arc_capacity
    need(np.array_equal(a, traced), "plants", f"{p['role']} seed {seed}: traced links differ from fiber endpoints")
    audit = shufflebox.audit(topo)
    need(not any(audit["violations"].values()), "plants", f"{p['role']} seed {seed}: audit {audit['violations']}")
    sha = hashlib.sha1(np.concatenate([topo.arc_src.astype(np.int64), topo.nbr.astype(np.int64),
                                       topo.arc_capacity.astype(np.int64)]).tobytes()).hexdigest()[:12]
    facts = {"d": p["d"], "links": int(a.sum() // 2), "arc_units": int(a.sum()),
             "distinct_pairs": int((a > 0).sum() // 2), "adjacency_sha": sha}
    routing, ok = None, None
    if p["role"] == "plant":
        from dataclasses import replace

        topo = replace(topo, capacity=nic_loads(des).astype(np.float64))
        routing = build(topo, SpraypointConfig(p=des["p"], h=des["h"], seed=seed))
        ok = verify(topo, routing).ok
    return a, topo, routing, ok, facts


def plant(plan: dict, des: dict, p: dict, seed: int):
    return _plant(json.dumps([plan["wiring"], des, p, seed], sort_keys=True))


def two_hop(a: np.ndarray) -> np.ndarray:
    """b[s, t] = sum_v min(a[s, v], a[v, t]), one source row at a time."""
    return np.stack([np.minimum(a[s][:, None], a).sum(axis=0) for s in range(a.shape[0])])


# ----- weak-duality bound with its own shortest paths -----

def pair_lengths(topo, routing, lengths: np.ndarray, dst: np.ndarray) -> np.ndarray:
    """For each source s: the shortest allowed path to dst[s] under integer arc lengths (any first hop, then
    the destination's pointing DAG), INF when none."""
    n = topo.n
    weight = np.full((n, n), INF, dtype=np.int64)
    weight[topo.arc_src, topo.nbr] = lengths
    hops = routing.next_hop
    rows = routing.dst_index[dst]
    need(bool(np.all(rows >= 0)), "bounds", "a destination without a routing row")
    out = np.empty(n, dtype=np.int64)
    for s in range(n):
        row, t = rows[s], dst[s]
        nh = hops[row]
        valid = nh >= 0
        step = np.where(valid, weight[np.arange(n)[:, None], np.where(valid, nh, 0)], INF)
        dist = np.full(n, INF, dtype=np.int64)
        dist[t] = 0
        for _ in range(n + 1):
            new = np.minimum(dist, np.minimum(step + dist[np.where(valid, nh, 0)], INF).min(axis=1))
            new[t] = 0
            if np.array_equal(new, dist):
                break
            dist = new
        else:
            raise AuditError("bounds", "pointing DAG has a cycle")
        out[s] = np.minimum(weight[s] + dist, INF).min()
    return out


def recompute_bound(topo, routing, cert: dict, sigma: np.ndarray, demand: np.ndarray, bits: int) -> tuple[int, int]:
    lengths = unpack(cert["lengths"], np.uint32)
    need(lengths.size == topo.nbr.size and int(lengths.max(initial=0)) < (1 << bits) and cert["sign"] in (1, -1)
         and cert["scale_bits"] == bits, "bounds", "stored lengths do not fit the graph and scale")
    dist = pair_lengths(topo, routing, lengths, sigma)
    need(bool(np.all(dist < INF)), "bounds", "a pair has no allowed path")
    num = sum(int(d) * int(x) for d, x in zip(demand, dist))
    den = sum(int(c) * int(x) for c, x in zip(topo.arc_capacity, lengths))
    return num, den


# ----- classification, independent of the stored strings -----

def lp_class(row: dict, plant_ok, verify_ok: bool, proven: bool, tol: Fraction) -> str:
    ok = (row.get("status") == "Optimal" and verify_ok and plant_ok is not False
          and row.get("r_feasible") is not None and row.get("r_split") is not None)
    passes = ok and max(Fraction(row["r_feasible"]), Fraction(row["r_split"])) <= 1 + tol
    if passes and proven:
        return "inconsistent"
    return "pass" if passes else "proven_overload" if proven else "fail_unproven" if ok else "unresolved"


def group_verdict(classes: list[str]) -> str:
    for cls, out in (("inconsistent", "inconsistent"), ("proven_overload", "proven_fail"), ("fail_unproven", "fail")):
        if cls in classes:
            return out
    return "unresolved" if {"unresolved", "not_run"} & set(classes) else "pass_sample"


def tally(values) -> dict:
    out: dict[str, int] = {}
    for v in values:
        out[v] = out.get(v, 0) + 1
    return dict(sorted(out.items()))


def bounds_of(values) -> dict:
    return {"min": min(values), "max": max(values)}


# ----- the audit -----

def audit(record: dict, plan: dict) -> dict:
    """Raises AuditError naming the failed step; returns per-step facts for the gate rows."""
    facts: dict[str, str] = {}
    step = "config"
    need(record.get("experiment") == plan["experiment"] and record.get("kind") == plan["kind"]
         and matches(record.get("config"), plan), step, "config differs from the registered plan")
    need(record["git"]["dirty"] is False and isinstance(record["git"]["commit"], str)
         and re.fullmatch("[0-9a-f]{40}", record["git"]["commit"]) is not None, step, "not a clean commit")
    need(matches(record.get("seeds"), plan["seeds"]), step,
         f"seed inventory {record.get('seeds')} is not {plan['seeds']}")
    started = start_time(record)
    need(record.get("run") == f"{started:%Y%m%dT%H%M%SZ}-{record['git']['commit'][:7]}", step,
         f"run name {record.get('run')!r} is not the start stamp and the commit")
    need(positive(record.get("elapsed_s")), step, f"elapsed time {record.get('elapsed_s')!r} is not positive")
    facts[step] = f"commit {record['git']['commit'][:7]}, clean, run {record['run']}, seeds {record['seeds']}"
    out = record["result"]
    tol = Fraction(str(plan["pass_tolerance"]))
    bits = plan["certificate"]["scale_bits"]

    step = "source"
    u8 = source(plan)
    designs = source_designs(plan, u8)
    need(out["source"] == {"record": plan["source"]["record"], "sha256": plan["source"]["sha256"], "run": u8["run"],
                           "git": u8["git"]}, step, "recorded source differs")
    need([{k: d[k] for k in des} for d, des in zip(out["designs"], plan["designs"])] == plan["designs"]
         and len(out["designs"]) == len(plan["designs"]), step, "recorded designs differ")
    facts[step] = f"U8 run {u8['run']} sha256 {plan['source']['sha256'][:12]}, designs {sorted(designs)}"

    step = "demands"
    fabrics = {(f["gpus"], f["seed"]): f for f in out["fabrics"]}
    need(len(fabrics) == len(out["fabrics"]) and sorted(fabrics) == sorted((g, s) for g in designs
                                                                           for s in plan["seeds"]), step,
         "fabric rows are not one per design and seed")
    replays = [r for r in out["lps"] if r["group"] == "replay"]
    controls = [r for r in out["lps"] if r["group"] == "control"]
    need(len(replays) + len(controls) == len(out["lps"]), step, "an LP row outside replay and control")
    need(all(r["witness"] is None and isinstance(r["u8"], dict) and r["graph"] == "plant" for r in replays)
         and all(r["index"] is None and r["u8"] is None and r["kind"] == "counting" and r["graph"] == "logical"
                 and r["plant_d"] is None and r["witness"] in ("plant", "template") for r in controls), step,
         "an LP row's identity mixes replay and control fields")
    keys = sorted((r["gpus"], r["seed"], r["kind"], r["index"]) for r in replays)
    need(keys == sorted((g, s, k, i) for g in designs for s in plan["seeds"] for k, i in SOURCE_DRAWS), step,
         "replay rows are not the source demands, once each")
    for r in replays:
        des, records = designs[r["gpus"]]
        src = records[(r["seed"], r["kind"], r["index"])]
        rebuilt = logical(des, r["seed"])[3][(r["kind"], r["index"])][0]
        need(src["traffic_sha"] == rebuilt == r["traffic_sha"], step,
             f"{r['gpus']} seed {r['seed']} {r['kind']} {r['index']}: demand hash")
        need(r["u8"] == {k: src[k] for k in r["u8"]} and set(r["u8"]) >= {"r_split", "r_feasible", "status"}, step,
             "recorded U8 values differ from the source")
    facts[step] = f"{len(replays)} replay demands rebuilt and matched to the U8 hashes"

    step = "plants"
    plants = {(p["gpus"], p["role"]): p for p in plan["plants"]}
    need(len(plants) == len(plan["plants"]) and {g for g, r in plants if r == "plant"} == set(designs)
         and {r for _, r in plants} <= {"plant", "template"}, step, "one plant per design and at most one template")
    for (gpus, role), p in plants.items():
        des = designs[gpus][0]
        if role == "plant":
            need(p["d"] == des["d"] - des["d"] % 4 and p["d"] + des["c_hi"] <= des["ports"], step,
                 f"plant {p} is not the four-lane cut of d")
        else:
            need(des["d"] % 4 and p["d"] == des["d"] + 4 - des["d"] % 4 and p["budget_d"] == des["d"]
                 and p["budget_d"] + des["c_hi"] <= des["ports"], step,
                 f"template {p} is not the four-lane round-up with budget d")
    for (gpus, seed), f in fabrics.items():
        des = designs[gpus][0]
        topo, routing, ok, _ = logical(des, seed)
        from rnglab.experiments.adversarial_audit import routing_sha  # sha1 of next_hop bytes

        need(f["logical"]["routing_sha"] == routing_sha(routing) and ok and f["logical"]["verify_ok"] is True, step,
             f"{gpus} seed {seed}: logical routing")
        for role in ("plant", "template"):
            p = plants.get((gpus, role))
            if p is None:
                need(role not in f, step, f"{gpus} seed {seed}: unregistered {role}")
                continue
            _, _, prouting, pok, pf = plant(plan, des, p, seed)
            stored = f[role]
            need(all(stored[k] == v for k, v in pf.items()) and stored["audit_ok"] is True, step,
                 f"{gpus} seed {seed} {role}: recorded summary differs from the rebuilt plant")
            if role == "plant":
                need(stored["routing_sha"] == routing_sha(prouting) and pok and stored["verify_ok"] is True, step,
                     f"{gpus} seed {seed}: plant routing")
    facts[step] = f"{len(fabrics)} fabrics, every plant and template rebuilt from fiber endpoints"

    step = "witnesses"
    from rnglab.experiments.capacity_bound import counting_permutation  # the registered adversary

    wits = {(w["gpus"], w["seed"], w["role"]): w for w in out["witnesses"]}
    need(len(wits) == len(out["witnesses"]) and sorted(wits) == sorted((g, s, r) for (g, r) in plants
                                                                       for s in plan["seeds"]), step, "witness rows")
    wclass = {}
    for (gpus, seed, role), w in wits.items():
        des = designs[gpus][0]
        p = plants[(gpus, role)]
        a = plant(plan, des, p, seed)[0]
        b = two_hop(a)
        c = nic_loads(des)
        sigma = unpack(w["sigma"], np.uint16)
        s = np.arange(des["n"])
        need(np.array_equal(np.sort(sigma), s) and np.all(sigma != s) and np.array_equal(c[sigma], c), step,
             f"{gpus} seed {seed} {role}: not a derangement inside NIC classes")
        rng = np.random.default_rng([seed, plan["counting"]["stream"], plan["counting"]["draw"]])
        need(np.array_equal(counting_permutation(a, b, c.astype(np.float64), rng), sigma), step,
             f"{gpus} seed {seed} {role}: not the registered counting permutation")
        one, via = a[s, sigma], b[s, sigma]
        units = int(a.sum()) if role == "plant" else des["n"] * p["budget_d"]
        num, den = 3 * int(c.sum()), units + int((2 * one + via).sum())
        floor = np.minimum(c, one) + 2 * np.minimum(np.maximum(c - one, 0), via) + 3 * np.maximum(c - one - via, 0)
        need(w["direct"] == one.tolist() and w["two_hop"] == via.tolist() and (w["num"], w["den"]) == (num, den)
             and w["units"] == units and w["required_at_r1"] == int(floor.sum())
             and w["excess"] == int(floor.sum()) - units and w["r_lb"] == num / den
             and w["traffic_sha"] == demand_sha(s, sigma, c.astype(np.float64)), step,
             f"{gpus} seed {seed} {role}: recorded witness differs from the recomputation")
        wclass[(gpus, seed, role)] = "proven_overload" if Fraction(num, den) > 1 + tol else "no_proof"
        need(w["class"] == wclass[(gpus, seed, role)], step, f"{gpus} seed {seed} {role}: class")
    facts[step] = ", ".join(f"{g}/{r}/{s} {wits[(g, s, r)]['num']}/{wits[(g, s, r)]['den']}"
                            for g, s, r in sorted(wits))

    step = "bounds"
    ckeys = sorted((r["gpus"], r["seed"], r["witness"]) for r in controls)
    need(ckeys == sorted(wits), step, "control rows are not the witnesses, once each")
    classes = {}
    for r in out["lps"]:
        gpus, seed = r["gpus"], r["seed"]
        des = designs[gpus][0]
        tag = f"{r['group']} {gpus} seed {seed} {r['kind']} {r['index'] if r['index'] is not None else r['witness']}"
        if r["group"] == "replay":
            p = plants[(gpus, "plant")]
            need(r["graph"] == "plant" and r["plant_d"] == p["d"], step, f"{tag}: not on the registered plant")
            _, topo, routing, verify_ok, pf = plant(plan, des, p, seed)
            plant_ok = True
            sigma = logical(des, seed)[3][(r["kind"], r["index"])][1]
        else:
            need(r["graph"] == "logical" and r["plant_d"] is None and r["kind"] == "counting", step,
                 f"{tag}: not on the logical graph")
            topo, routing, verify_ok, _ = logical(des, seed)
            pf, plant_ok = None, None
            sigma = unpack(wits[(gpus, seed, r["witness"])]["sigma"], np.uint16)
            need(r["traffic_sha"] == wits[(gpus, seed, r["witness"])]["traffic_sha"], step, f"{tag}: demand")
        if not ran(r):
            classes[tag] = "not_run"
            need(r["class"] == "not_run" and bool(out["early_stop"]), step, f"{tag}: not run without a stop reason")
            continue
        if "routing_sha" not in r:  # killed or crashed: only a status and the wall time came back
            classes[tag] = "unresolved"
            need(r["class"] == "unresolved", step, f"{tag}: a killed or crashed LP must be unresolved")
            continue
        from rnglab.experiments.adversarial_audit import routing_sha

        need(all(positive(r[k]) for k in ("wall_s", "solve_s", "time_limit_s"))
             and all(number(r[k]) and r[k] >= 0 for k in ("build_s", "matrix_s", "post_s"))
             and all(r[k] is None or number(r[k]) for k in ("r_feasible", "r_split"))
             and isinstance(r["status"], str), step, f"{tag}: malformed numbers")
        need(r["routing_sha"] == routing_sha(routing), step, f"{tag}: routing")
        if pf is not None:
            need(r["adjacency_sha"] == pf["adjacency_sha"] and r["plant_ok"] is True, step, f"{tag}: plant")
        need(r["verify_ok"] is verify_ok, step, f"{tag}: recorded verification differs")
        proven = False
        cert = r.get("certificate")
        if cert:
            demand = nic_loads(des)
            need(demand_sha(np.arange(des["n"]), sigma, demand.astype(np.float64)) == r["traffic_sha"], step,
                 f"{tag}: the bound's demand")
            num, den = recompute_bound(topo, routing, cert, sigma, demand, bits)
            need((cert["num"], cert["den"]) == (num, den) and cert["r_lb"] == num / den, step,
                 f"{tag}: recorded bound {cert['num']}/{cert['den']} is not {num}/{den}")
            bound = Fraction(num, den)
            for key in ("r_split", "r_feasible"):
                if r.get(key) is not None:
                    need(bound <= Fraction(r[key]) * MARGIN, step, f"{tag}: bound above the {key} (weak duality)")
            proven = bound > 1 + tol
        classes[tag] = lp_class(r, plant_ok, verify_ok, proven, tol)
        need(classes[tag] == r["class"], step, f"{tag}: recorded class {r['class']} is not {classes[tag]}")
    facts[step] = f"{sum('certificate' in r and r['certificate'] is not None for r in out['lps'])} bounds recomputed"

    step = "classes"
    need("inconsistent" not in classes.values() and out["summary"]["inconsistent"] is False, step,
         "a pass and a proven overload on one LP: the run is void")
    facts[step] = str(tally(classes.values()))

    step = "budget"
    process_s = plan["budget"]["process_s"]
    need(plan["lp"]["threads"] == 1 and plan["budget"]["workers"] <= 3 and process_s <= 3600, step, "registered budget")
    timed_out = []
    for r in out["lps"]:
        if not ran(r):
            continue
        need(positive(r["wall_s"]) and r["wall_s"] <= min(process_s, record["elapsed_s"]), step,
             f"an LP process ran {r['wall_s']} s (run {record['elapsed_s']} s)")
        if r["status"].startswith("Time limit"):
            timed_out.append(r)
        elif "solve_s" in r:
            need(r["solve_s"] <= r["time_limit_s"] <= plan["lp"]["time_limit"], step, "solve time over its limit")
    need(not timed_out or bool(out["early_stop"]), step, "a time limit without an early stop")
    done = [r for r in out["lps"] if ran(r)]
    facts[step] = (f"{len(done)} LPs, max wall {max((r['wall_s'] for r in done), default=0):.0f} s, "
                   f"max solve {max((r['solve_s'] for r in done if 'solve_s' in r), default=0):.0f} s, "
                   f"{len(timed_out)} at a time limit")

    step = "summary"
    s = out["summary"]
    groups = {f"{g}/{r}" for g, r in plants}
    need(set(s) == {"replay", "witnesses", "controls", "lps", "inconsistent"}
         and set(s["replay"]) == {str(g) for g in designs} and set(s["witnesses"]) == groups
         and set(s["controls"]) == groups, step, "summary groups are not the registered ones")
    for gpus in sorted({r["gpus"] for r in replays}):
        rows = [r for r in replays if r["gpus"] == gpus]
        got = [classes[k] for k in classes if k.startswith(f"replay {gpus} ")]
        split, stored = [r["r_split"] for r in rows if r.get("r_split") is not None], s["replay"][str(gpus)]["r_split"]
        need(s["replay"][str(gpus)]["classes"] == tally(got) and s["replay"][str(gpus)]["verdict"] == group_verdict(got)
             and (stored is None if not split else {k: stored[k] for k in ("min", "max")} == bounds_of(split)), step,
             f"replay {gpus}")
    for (gpus, role) in plants:
        key = f"{gpus}/{role}"
        got = [wclass[(gpus, seed, role)] for seed in plan["seeds"]]
        mine = [wits[(gpus, seed, role)] for seed in plan["seeds"]]
        need(s["witnesses"][key]["classes"] == tally(got) and s["witnesses"][key]["excess"] == [w["excess"] for w in mine]
             and s["witnesses"][key]["fractions"] == [f"{w['num']}/{w['den']}" for w in mine], step, f"witnesses {key}")
        ctrl = [classes[k] for k in classes if k.startswith(f"control {gpus} ") and k.endswith(f" {role}")]
        need(s["controls"][key]["classes"] == tally(ctrl) and s["controls"][key]["verdict"] == group_verdict(ctrl),
             step, f"controls {key}")
    need(s["lps"]["classes"] == tally(classes.values()) and s["lps"]["count"] == len(out["lps"]), step, "LP counts")
    facts[step] = "replay, witness and control summaries rebuilt"
    return facts


def ran(row: dict) -> bool:
    """The LP process returned a record with a status (a crash or a kill still has one)."""
    return "status" in row


def replication(out: dict) -> tuple[bool, str]:
    """The note's section 1 values against the audited rows: classes, witness excesses and fractions, and LP
    ranges rounded to four decimals. A group missing from the record does not replicate."""
    parts, ok = [], True

    def lp_group(name: str, rows: list[dict], classes: dict, lo: float, hi: float) -> None:
        nonlocal ok
        got = tally(r["class"] for r in rows)
        split = [r["r_split"] for r in rows if r.get("r_split") is not None]
        same = got == classes and bool(split) and (round(min(split), 4), round(max(split), 4)) == (lo, hi)
        ok &= same
        parts.append(f"{name} {got} r_split {min(split, default=0):.4f}-{max(split, default=0):.4f}"
                     + ("" if same else " (differs)"))

    for gpus, (classes, (lo, hi)) in PRECHECK["replay"].items():
        lp_group(f"replay {gpus}", [r for r in out["lps"] if r["group"] == "replay" and str(r["gpus"]) == gpus],
                 classes, lo, hi)
    for key, (excess, fractions) in PRECHECK["witnesses"].items():
        rows = sorted((w for w in out["witnesses"] if f"{w['gpus']}/{w['role']}" == key), key=lambda w: w["seed"])
        same = ([w["excess"] for w in rows] == excess
                and [Fraction(w["num"], w["den"]) for w in rows] == [frac(f) for f in fractions])
        ok &= same
        parts.append(f"{key} excess {[w['excess'] for w in rows]}" + ("" if same else " (differs)"))
    classes, (lo, hi) = PRECHECK["controls"]
    lp_group("controls", [r for r in out["lps"] if r["group"] == "control"], classes, lo, hi)
    return ok, "; ".join(parts)


STEPS = {"config": "registered config, clean commit, run name, seeds, timing",
         "source": "U8 record and designs pinned",
         "demands": "30 replay demands rebuilt by hash", "plants": "plants rebuilt from fiber endpoints",
         "witnesses": "counting witnesses recomputed exactly", "bounds": "LP inputs, routings and bounds recomputed",
         "classes": "classes from raw numbers, none inconsistent", "budget": "1 h per LP, 3 at once, 1 thread",
         "summary": "summary rebuilt",
         "provenance": "commit in history, committed yaml, config copy and result file",
         "log": "run.log lines at log precision, complete"}
RUN_NAME = re.compile(r"\d{8}T\d{6}Z-[0-9a-f]{7}")
LOG_LINE = re.compile(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d{3}) ([A-Z]+) (.*)")


# ----- evidence on disk and in git -----

def git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, check=False)


def read(path: Path, step: str) -> bytes:
    try:
        return path.read_bytes()
    except OSError as error:
        raise AuditError(step, f"{path.name}: {error.strerror or error}") from error


def run_dir_of(record: dict, results: Path) -> Path:
    run = record.get("run")
    need(isinstance(run, str) and RUN_NAME.fullmatch(run) is not None, "provenance", f"run name {run!r}")
    return results / NAME / run


def evidence(record: dict, plan: dict, run_dir: Path, *, head: str = "HEAD", repo: Path = ROOT) -> dict:
    """The commit is a commit in this history whose yaml is the plan; the run directory is the record's, its
    config.yaml is that committed yaml byte for byte, its result.json is the record, and run.log agrees."""
    step = "provenance"
    commit = record["git"]["commit"]
    kind = git(repo, "cat-file", "-t", commit)
    need(kind.returncode == 0 and kind.stdout.strip() == b"commit", step, f"{commit[:12]} is not a commit here")
    need(git(repo, "merge-base", "--is-ancestor", commit, head).returncode == 0, step,
         f"{commit[:7]} is not an ancestor of {head}")
    shown = git(repo, "show", f"{commit}:experiments/{NAME}.yaml")
    need(shown.returncode == 0, step, f"experiments/{NAME}.yaml is not in commit {commit[:7]}")
    try:
        committed = yaml.safe_load(shown.stdout)
    except yaml.YAMLError as error:
        raise AuditError(step, f"committed yaml: {error}") from error
    need(committed == plan, step, f"the yaml committed at {commit[:7]} is not the plan")
    need(run_dir.name == record["run"], step, f"run directory {run_dir.name} is not run {record['run']}")
    need(read(run_dir / "config.yaml", step) == shown.stdout, step, "config.yaml differs from the committed yaml")
    try:
        stored = json.loads(read(run_dir / "result.json", step))
    except ValueError as error:
        raise AuditError(step, f"result.json: {error}") from error
    need(matches(stored, record), step, "the record is not the run directory's result.json")
    facts = {step: f"{commit[:7]} is an ancestor of {head}; committed yaml = config.yaml copy = plan; "
                   f"result.json is the record"}
    facts["log"] = check_log(record, plan, read(run_dir / "run.log", "log").decode("utf-8", "replace"))
    return facts


def fmt(value, digits: int = 6) -> str:
    """The experiment's log format for a ratio or a time."""
    return "none" if value is None else f"{value:.{digits}f}"


def lp_message(row: dict) -> str:
    """The run.log line of a finished LP, without its leading [t s]."""
    tag = (f"{row['group']} {row['gpus']} seed {row['seed']} "
           + (f"{row['kind']} {row['index']}" if row["group"] == "replay" else f"{row['witness']} witness"))
    cert = row.get("certificate")
    return (f"{tag}: {row['status']} r_feasible {fmt(row.get('r_feasible'))} r_split {fmt(row.get('r_split'))} "
            f"r_lb {fmt(cert['r_lb']) if cert else 'none'} ECMP {fmt(row.get('ecmp_r'))} "
            f"(solve {fmt(row.get('solve_s'), 1)} s, wall {row['wall_s']:.0f} s)")


def check_log(record: dict, plan: dict, text: str) -> str:
    """Every line the run logs, rebuilt from the record: header, source, witnesses, one line per LP at the log's
    precision (each identity once), the closing summary and the completion line with the run's elapsed time."""
    step = "log"
    lines: list[list[str]] = []
    for line in text.splitlines():
        m = LOG_LINE.fullmatch(line)
        if m:
            lines.append(list(m.groups()))
        else:
            need(bool(lines), step, "run.log does not start with a log line")
            lines[-1][2] += "\n" + line  # a multi-line message
    need(len(lines) > 0 and all(level == "INFO" for _, level, _ in lines), step, "an empty log or a line above INFO")
    out, msgs = record["result"], [m for _, _, m in lines]
    fabrics = {(f["gpus"], f["seed"]): f for f in out["fabrics"]}
    head = [f"experiment {record['experiment']} kind {record['kind']} seeds {record['seeds']}",
            f"git commit {record['git']['commit']}",
            f"source {out['source']['run']} ({out['source']['sha256'][:12]}), {len(out['designs'])} designs, plants "
            f"{[(p['gpus'], p['role'], p['d']) for p in plan['plants']]}"]
    for w in out["witnesses"]:
        f = fabrics[(w["gpus"], w["seed"])][w["role"]]
        head.append(f"{w['gpus']} GPUs seed {w['seed']} {w['role']} d={w['d']}: {f['links']} links on "
                    f"{f['distinct_pairs']} pairs (mean {f['mean_neighbors']:.2f} neighbours), counting witness needs "
                    f"{w['required_at_r1']} of {w['units']} units (excess {w['excess']}), r >= {w['num']}/{w['den']} "
                    f"= {w['r_lb']:.6f}, {w['class']}")
    lps = out["lps"]
    head.append(f"{len(lps)} LPs ({sum(r['group'] == 'replay' for r in lps)} replays, "
                f"{sum(r['group'] == 'control' for r in lps)} controls), {plan['budget']['workers']} at once, "
                f"{plan['budget']['process_s']} s per LP process")
    for i, want in enumerate(head):
        need(i < len(msgs) and msgs[i] == want, step, f"line {i + 1} is not {want!r}")
    done = [r for r in lps if ran(r)]
    expected = {lp_message(r): r for r in done}
    need(len(expected) == len(done), step, "two LP rows would log the same line")
    seen = set()
    for m in msgs[len(head): len(head) + len(done)]:
        parts = re.fullmatch(r"\[(\d+) s\] (.*)", m, re.S)
        need(parts is not None and parts.group(2) in expected and parts.group(2) not in seen, step,
             f"LP line {m[:90]!r} is not a recorded LP at log precision, or repeats one")
        seen.add(parts.group(2))
        row, t = expected[parts.group(2)], int(parts.group(1))
        need(int(f"{row['wall_s']:.0f}") - 1 <= t <= record["elapsed_s"] + 1, step,
             f"LP finished at {t} s with wall {row['wall_s']:.0f} s in a {record['elapsed_s']} s run")
    need(len(seen) == len(done), step, f"{len(done) - len(seen)} recorded LPs have no log line")
    s = out["summary"]
    tail = [f"replay {({k: v['classes'] for k, v in s['replay'].items()})}; witnesses "
            f"{({k: v['classes'] for k, v in s['witnesses'].items()})}; controls "
            f"{({k: v['classes'] for k, v in s['controls'].items()})}; early stop: {out['early_stop'] or 'none'}"]
    if s["inconsistent"]:
        tail.append("INCONSISTENT: a pass and a proven overload on the same LP; the run is void")
    rest = msgs[len(head) + len(done):]
    need(rest[:-1] == tail and len(rest) == len(tail) + 1, step, "the closing summary lines differ or are missing")
    closing = re.fullmatch(r"done in (\d+\.\d) s", rest[-1])
    need(closing is not None and abs(float(closing.group(1)) - record["elapsed_s"]) <= 0.051, step,
         f"the log does not end with the run's completion ({rest[-1][:60]!r})")
    first, last = (datetime.strptime(stamp, "%Y-%m-%d %H:%M:%S,%f") for stamp in (lines[0][0], lines[-1][0]))
    span = (last - first).total_seconds()
    need(0 <= span and abs(span - record["elapsed_s"]) <= 60, step,
         f"the log spans {span:.0f} s but the run took {record['elapsed_s']} s")
    return f"{len(lines)} lines, {len(done)} LP lines at log precision, done in {closing.group(1)} s"


# ----- entry points -----

def configured_plan():
    try:
        return yaml.safe_load((ROOT / "experiments" / f"{NAME}.yaml").read_text())
    except (OSError, yaml.YAMLError):
        return None


def newest_run_dir(results: Path) -> Path | None:
    """The run directory scripts/gates.py's newest_result reads: the last results/<NAME>/*/result.json by name."""
    runs = sorted((results / NAME).glob("*/result.json"))
    return runs[-1].parent if runs else None


def verify(record: dict, *, plan: dict = PLAN, results: Path = ROOT / "results", head: str = "HEAD",
           read_from: Path | None = None) -> dict:
    """The full gate: the record's content (audit), then its run directory, git history and log (evidence).
    read_from is the directory the record was read from; it must be the record's own run directory."""
    facts = audit(record, plan)
    run_dir = run_dir_of(record, results)
    need(read_from is None or read_from.resolve() == run_dir.resolve(), "provenance",
         f"the record was read from {getattr(read_from, 'name', None)}, not its run directory {run_dir.name}")
    facts.update(evidence(record, plan, run_dir, head=head))
    return facts


def withhold(gate, reason: str) -> None:
    gate(UNIT, "replicates the pre-check", False, f"withheld: {reason}", "section 1 values, on valid evidence")


def check(gate, newest_result, notes) -> None:
    configured = configured_plan()
    plan_ok = configured == PLAN
    gate(UNIT, "registered plan", plan_ok, "yaml = PLAN" if plan_ok else "yaml changed or unreadable",
         "experiments/p3u20-baseline.yaml = PLAN")
    try:
        record = newest_result(NAME)
    except (OSError, ValueError) as error:
        gate(UNIT, "record readable", False, str(error), "well-formed result.json")
        withhold(gate, "the record is unreadable")
        return
    if record is None:
        gate(UNIT, "baseline run recorded", False, "no run", f"results/{NAME}/<run>/result.json")
        return
    try:
        facts = verify(record, plan=PLAN, read_from=newest_run_dir(ROOT / "results"))
    except AuditError as error:
        if error.step not in STEPS:
            gate(UNIT, "record readable", False, str(error), "a known audit step")
        else:
            for step, target in STEPS.items():
                if step == error.step:
                    gate(UNIT, target, False, str(error), "section 4 of phase3/notes/u20a.md")
                    break
                gate(UNIT, target, True, "passed before the failing step", "")
        withhold(gate, "the evidence failed")
        return
    except ERRORS as error:
        gate(UNIT, "record readable", False, f"{type(error).__name__}: {error}", "well-formed result.json")
        withhold(gate, "the record is malformed")
        return
    for step, target in STEPS.items():
        gate(UNIT, target, True, facts[step], "section 4 of phase3/notes/u20a.md")
    if not plan_ok:
        withhold(gate, "the registered yaml changed")
        return
    ok, measured = replication(record["result"])
    gate(UNIT, "replicates the pre-check", ok, measured, "section 1 values")
    s = record["result"]["summary"]
    notes.append(f"{UNIT} replay {({k: v['classes'] for k, v in s['replay'].items()})}; witnesses "
                 f"{({k: v['excess'] for k, v in s['witnesses'].items()})} units over capacity; controls "
                 f"{({k: v['classes'] for k, v in s['controls'].items()})}. 44 links is a smaller alternative to "
                 "U8's 46, and the template bound covers only link choices inside those three templates.")


def resolve(record: dict) -> int:
    """Re-solve every LP of the record with the experiment's own stage and compare status and ratios."""
    from rnglab.experiments import physical_baseline as pb

    config, out = record["config"], record["result"]
    wits = {(w["gpus"], w["seed"], w["role"]): w for w in out["witnesses"]}
    designs = {d["gpus"]: {k: d[k] for k in ("gpus", "ports", "n", "d", "c_lo", "c_hi", "count_hi", "p", "h")}
               for d in config["designs"]}
    bad = 0
    for r in out["lps"]:
        if not ran(r):
            continue
        des = designs[r["gpus"]]
        if r["group"] == "replay":
            sigma = logical(des, r["seed"])[3][(r["kind"], r["index"])][1]
            packed = base64.b64encode(zlib.compress(sigma.astype(np.uint16).tobytes(), 9)).decode()
        else:
            packed = wits[(r["gpus"], r["seed"], r["witness"])]["sigma"]
        import time

        args = {"graph": r["graph"], "design": des, "seed": r["seed"], "plant_d": r["plant_d"],
                "wiring": config["wiring"], "kind": r["kind"], "sigma": packed, "traffic_sha": r["traffic_sha"],
                "lp": config["lp"], "budget": config["budget"], "scale_bits": config["certificate"]["scale_bits"],
                "started": time.monotonic()}
        fresh = pb._stage("lp", args, float(config["budget"]["process_s"]))
        same = fresh["status"] == r["status"] and all(abs(fresh[k] - r[k]) <= 1e-9 for k in ("r_feasible", "r_split"))
        bad += not same
        print(r["group"], r["gpus"], r["seed"], r["kind"], r["index"], r["witness"], fresh["status"],
              fresh.get("r_feasible"), fresh.get("r_split"), "same" if same else "DIFFERS", flush=True)
    return bad


def main(argv: list[str] | None = None, results: Path = ROOT / "results") -> int:
    """The default CLI runs the same checks as the gate entry; exit 1 on any failure, the replication included."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--resolve", action="store_true", help="also re-solve every LP after the checks pass")
    args = parser.parse_args(argv)
    newest = newest_run_dir(results)
    if newest is None:
        print(f"FAIL no run under {results / NAME}")
        return 1
    print(newest / "result.json")
    if configured_plan() != PLAN:
        print("FAIL experiments/p3u20-baseline.yaml is not the registered plan")
        return 1
    try:
        record = json.loads((newest / "result.json").read_text())
        facts = verify(record, plan=PLAN, results=results, read_from=newest)
    except (AuditError, *ERRORS) as error:
        print(f"FAIL {type(error).__name__}: {error}")
        return 1
    for name, fact in facts.items():
        print(f"{name}: {fact}")
    ok, measured = replication(record["result"])
    print(f"replication {'PASS' if ok else 'FAIL'}: {measured}")
    if not ok:
        return 1
    return resolve(record) if args.resolve else 0


if __name__ == "__main__":
    sys.exit(main())
