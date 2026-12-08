"""P3-U1: the smallest RNG that is 1:1 by LP, against a non-blocking tree of the same size (RQ3, H2).

A case is one fabric size and NIC placement. `ai` cases put G GPUs (8 per server, one 400G NIC each on
a 400G port) on P-port switches and compare with aifabric.rail_fat_tree(G, P). `figure14` cases put s
servers (one port each) on P-port ToRs and compare with the 3-tier fat tree of costs.fat_tree(s, P, 1),
5s/P switches with s links at every tier boundary; their search starts at the section 7.4 design
(model.design(s, P, 1)), whose every routing is LP'd on every graph and matrix as the Figure 14 check.
A figure14 group may set n_step (search n in its multiples), h_sets (a subset of the run's), or
check_only (LP that design on the first graph and matrix only and skip the search, for points where
only a few LPs fit the budget). An LP that ends other than Optimal, a time limit included, stops the run.

A candidate RNG has n ToRs. The case's servers split over them as evenly as whole servers allow:
  per_rack: a ToR holds whole servers, 8m NICs with m in {floor(S/n), ceil(S/n)};
  rail:     n in groups of 8 rail switches (attachment.rail), group k serving s_k servers in
            {floor(8S/n), ceil(8S/n)}, each of its switches holding s_k NICs;
  figure14: servers per ToR in {floor(s/n), ceil(s/n)}.
The first ToRs (or groups) take the larger load. Every ToR gets d = min(P - c_max, n - 1) mesh links
on one random d-regular graph (aifabric.regular), so a ToR with the smaller load leaves its spare
ports idle. An n with n*d odd, d < c_max, or a load class of a single switch has no candidate.

1:1 test (phase3/PLAN.md section 1, Phase 0 D2): switch permutations. Each load class runs its own
derangement, so every ToR sends its whole endpoint capacity to one other ToR and receives as much.
With one class this is the switch-level demand of collectives.switch_permutation at the same seed;
matrix 0 of graph seed s uses traffic seed (s, 1), P3-U0's. Spraypoint routes at every h of the
case's h set and p in {p_lo, d}: p_lo is the smallest p in [max(1, ceil(n/d^2)), d] whose Model 7.3
end-to-end ratio (c_avg/d) * ratio(n, d, p, h) is at most 1, else d. A candidate is 1:1 when one
routing's worst LP r_feasible over every graph seed and matrix is at most 1 + pass_tolerance, the
LP's precision (PDLP at 1e-5 KKT tolerance; r_feasible is the returned flow scaled into capacity).

Search, per case, over candidates in ascending n up to search_cap times the tree's switch count:
  prune: 2E - n > n*d, since every unit crosses two links except one unit per adjacent pair, so the
    LP r exceeds 1 under any routing; or Model 7.3 at p = d above prune_model_above for every h.
  screen: every routing on the first graph seed and matrix 0. The candidate fails when all exceed 1.
  locate: exponential, then binary, search for the first screened pass, assuming LP r falls as n
    rises. It starts at the first candidate the model puts at or below 1, or a figure14 case's
    section 7.4 n. When the pass is the lowest LP candidate and a model-pruned one lies below, that
    one is screened too, to test the prune.
  confirm: the best-screened routing on every graph and matrix, then the next best; when none holds,
    the candidate fails and the search moves up one candidate.
  trim: at the found n, bisect d down towards ceil(r_worst * d) with the confirmed routing, for the
    fewest links.
LP jobs are shared across the run by their arguments, so a case's h set of [2] reuses the h = 2 LPs
of [2, 4] and placements with the same loads share LPs. Jobs run in `workers` processes.
"""

import hashlib
import json
import math
import multiprocessing
import os
import threading
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import matplotlib
import numpy as np
from matplotlib.figure import Figure

from rnglab import aifabric, oversub
from rnglab.attachment import Attachment
from rnglab.costs import fat_tree
from rnglab.experiments import spread
from rnglab.model import design, oversubscription
from rnglab.spraypoint import SpraypointConfig, build
from rnglab.traffic import Traffic, derangement
from rnglab.verify import verify

GPUS_PER_SERVER = 8
SWITCH_PERMUTATION = 1  # P3-U0's traffic seed code for the switch permutation


@dataclass(frozen=True)
class Case:
    name: str
    placement: str  # per_rack, rail or figure14
    endpoints: int  # GPUs (one NIC each) or servers (one port each)
    ports: int
    hs: tuple[int, ...]
    baseline: dict  # the tree: switches, fabric_links, nic_links, links, ports_used, tiers
    start_n: int | None = None  # figure14: the section 7.4 n
    step: int = 1  # search n in multiples of step * block (and start_n)
    check_only: bool = False  # figure14: LP the section 7.4 design on the first graph and matrix only, no search

    @property
    def servers(self) -> int:
        return self.endpoints if self.placement == "figure14" else self.endpoints // GPUS_PER_SERVER

    @property
    def block(self) -> int:
        """Switches that share one load: a rail group."""
        return GPUS_PER_SERVER if self.placement == "rail" else 1

    @property
    def per_server(self) -> int:
        """Endpoints a server puts on each switch of its block."""
        return GPUS_PER_SERVER if self.placement == "per_rack" else 1


@dataclass(frozen=True)
class Candidate:
    n: int
    d: int
    c_lo: int
    c_hi: int
    count_hi: int  # the first count_hi switches hold c_hi, the rest c_lo

    def capacity(self) -> np.ndarray:
        c = np.full(self.n, float(self.c_lo))
        c[: self.count_hi] = self.c_hi
        return c

    @property
    def c_avg(self) -> float:
        return float(self.capacity().mean())


def candidate(case: Case, n: int, d: int | None = None) -> Candidate | str:
    """The candidate with n ToRs (and d mesh links, by default all that fit), or why there is none."""
    if n % case.block:
        return "n not in whole rail groups"
    blocks = n // case.block
    k, extra = divmod(case.servers, blocks)
    if k < 1:
        return "fewer servers than ToRs"
    c_lo, c_hi, count_hi = k * case.per_server, (k + (extra > 0)) * case.per_server, extra * case.block
    if extra and min(count_hi, n - count_hi) < 2:
        return "a load class of one switch"
    d = min(case.ports - c_hi, n - 1) if d is None else d
    if d < c_hi:
        return "d < endpoints per ToR"
    if n * d % 2:
        return "n*d odd"
    return Candidate(n, d, c_lo, c_hi, count_hi)


def model_ratio(cand: Candidate, p: int, h: int) -> float:
    """Model 7.3 end-to-end: (c_avg / d) times the mesh ratio."""
    return cand.c_avg / cand.d * oversubscription(cand.n, cand.d, p, h).ratio


def prune(case: Case, cand: Candidate, model_above: float) -> str | None:
    if 2 * case.endpoints - cand.n > cand.n * cand.d:
        return "capacity bound"
    if min(model_ratio(cand, cand.d, h) for h in case.hs) > model_above:
        return "model"
    return None


def routings(case: Case, cand: Candidate) -> list[dict]:
    """{p, h, p_rule} for p_lo and p = d at every h, p_lo first."""
    out = []
    for h in case.hs:
        p_range = range(max(1, math.ceil(cand.n / cand.d**2)), cand.d + 1)
        p_lo = next((p for p in p_range if model_ratio(cand, p, h) <= 1), cand.d)
        out += [{"p": p_lo, "h": h, "p_rule": "p_lo"}] if p_lo != cand.d else []
        out.append({"p": cand.d, "h": h, "p_rule": "d"})
    return out


def switch_permutation(capacity: np.ndarray, seed) -> Traffic:
    """A derangement inside each load class, rate 1: every switch sends and receives its capacity."""
    rng = np.random.default_rng(seed)
    src, dst = [], []
    for c in np.unique(capacity):
        nodes = np.flatnonzero(capacity == c)
        src.append(nodes)
        dst.append(nodes[derangement(nodes.size, rng)])
    src, dst = np.concatenate(src), np.concatenate(dst)
    order = np.argsort(src)
    seed = [int(x) for x in np.atleast_1d(seed)]
    meta = {"pattern": "switch_permutation_by_load", "classes": int(np.unique(capacity).size),
            "seed": seed if len(seed) > 1 else seed[0]}
    return Traffic(src=_frozen(src[order], np.int32), dst=_frozen(dst[order], np.int32),
                   rate=_frozen(np.ones(src.size), np.float64), meta=meta)


def traffic_seed(seed: int, matrix: int):
    return (seed, SWITCH_PERMUTATION) if matrix == 0 else (seed, SWITCH_PERMUTATION, matrix)


def attachment_for(case: Case, cand: Candidate) -> Attachment:
    """The GPU-to-switch map of an ai candidate; its switch capacities are the candidate's loads."""
    blocks = cand.n // case.block
    k, extra = divmod(case.servers, blocks)
    block_of_server = np.repeat(np.arange(blocks), np.where(np.arange(blocks) < extra, k + 1, k))
    g = np.arange(case.endpoints)
    server, nic = g // GPUS_PER_SERVER, g % GPUS_PER_SERVER
    switch = block_of_server[server] * case.block + (nic if case.placement == "rail" else 0)
    att = Attachment(gpus=case.endpoints, server=server, rail=nic, switch=switch, nic_capacity=1.0,
                     meta={"placement": case.placement})
    if not np.array_equal(att.switch_capacity(cand.n), cand.capacity()):
        raise AssertionError(f"{case.name}: attachment loads differ from candidate n={cand.n}")
    return att


def counts(case: Case, cand: Candidate) -> dict:
    fabric = cand.n * cand.d // 2
    return {"switches": cand.n, "fabric_links": fabric, "nic_links": case.endpoints,
            "links": fabric + case.endpoints, "ports_used": 2 * fabric + case.endpoints,
            "ports": cand.n * case.ports}


def first_pass(passes, size: int, start: int) -> tuple[int | None, int]:
    """(first index i with passes(i), last failing index below it or -1) on a predicate that is False
    then True over range(size): exponential search from `start`, then bisection. None when all fail."""
    if passes(start):
        lo, hi, step = -1, start, 1
        while hi - step >= 0:
            if not passes(hi - step):
                lo = hi - step
                break
            hi, step = hi - step, step * 2
    else:
        lo, step = start, 1
        while True:
            if lo + step >= size:
                if lo + 1 >= size or not passes(size - 1):
                    return None, size - 1
                hi = size - 1
                break
            if passes(lo + step):
                hi = lo + step
                break
            lo, step = lo + step, step * 2
    while hi - lo > 1:
        mid = (lo + hi) // 2
        lo, hi = (lo, mid) if passes(mid) else (mid, hi)
    return hi, lo


class Jobs:
    """LP jobs shared across searches by their arguments."""

    def __init__(self, pool, lp_options: dict, log):
        self.pool, self.lp_options, self.log = pool, lp_options, log
        self.lock = threading.Lock()
        self.futures: dict[str, object] = {}
        self.t0 = time.perf_counter()

    def run(self, specs: list[dict]) -> list[dict]:
        futures = []
        with self.lock:
            for spec in specs:
                key = json.dumps(spec, sort_keys=True)
                if key not in self.futures:
                    future = self.pool.submit(_job, spec, self.lp_options)
                    future.add_done_callback(self._logged)
                    self.futures[key] = future
                futures.append(self.futures[key])
        records = [f.result() for f in futures]
        bad = [r for r in records if r["status"] != "Optimal"]
        if bad:  # a time limit or a solver failure stops the run: its r decides nothing
            raise RuntimeError(f"LP {bad[0]['status']} after {bad[0]['lp_s']:.0f} s: "
                               f"{ {k: bad[0][k] for k in ('n', 'd', 'p', 'h', 'seed', 'matrix')} }")
        return records

    def records(self) -> list[dict]:
        return [self.futures[k].result() for k in sorted(self.futures)]

    def _logged(self, future) -> None:
        if future.exception() is not None:
            return
        r = future.result()
        self.log.info("[%d LPs, %.0f s] n=%d d=%d c=%d..%d p=%d h=%d seed %d matrix %d: LP r %.5f (%s, %d cols, "
                      "%.0f s) ECMP r %.3f verify %s", len(self.futures), time.perf_counter() - self.t0, r["n"], r["d"],
                      r["c_lo"], r["c_hi"], r["p"], r["h"], r["seed"], r["matrix"], r["r_feasible"], r["status"],
                      r["columns"], r["lp_s"], r["ecmp_r"], r["verify_ok"])


def _job(spec: dict, lp_options: dict) -> dict:
    t0 = time.perf_counter()
    cand = Candidate(spec["n"], spec["d"], spec["c_lo"], spec["c_hi"], spec["count_hi"])
    graph = aifabric.regular(cand.n, cand.d, spec["seed"])
    topo = replace(graph, capacity=_frozen(cand.capacity(), np.float64))
    routing = build(topo, SpraypointConfig(p=spec["p"], h=spec["h"], seed=spec["seed"]))
    report = verify(topo, routing)
    tr = switch_permutation(cand.capacity(), traffic_seed(spec["seed"], spec["matrix"]))
    t1 = time.perf_counter()
    result = oversub.lp(topo, routing, tr, **lp_options)
    lp_s = time.perf_counter() - t1
    return {**spec, "verify_ok": report.ok, "r": result.r, "r_feasible": result.r_feasible,
            "r_dual": 1 / result.dual_bound if result.dual_bound > 0 else float("inf"), "status": result.status,
            "columns": result.size["columns"], "build_s": t1 - t0, "lp_s": lp_s,
            "peak_rss_mb": result.timing["peak_rss_mb"], "ecmp_r": oversub.ecmp(topo, routing, tr).r,
            "routing_sha": hashlib.sha1(routing.next_hop.tobytes()).hexdigest()[:12]}


class Search:
    def __init__(self, case: Case, config: dict, jobs: Jobs, log):
        self.case, self.jobs, self.log = case, jobs, log
        self.seeds, self.matrices = config["seeds"], config.get("matrices", 1)
        self.model_above = config["prune_model_above"]
        self.limit = 1 + config.get("pass_tolerance", 0.0)
        cap = math.ceil(config["search_cap"] * case.baseline["switches"])
        self.table, self.cands = [], []  # every n with its fate; the LP candidates in ascending n
        for n in range(2, cap + 1):
            if (n % (case.block * case.step) and n != case.start_n) or (case.check_only and n < case.start_n):
                continue
            cand = candidate(case, n)
            if isinstance(cand, str):
                if n % case.block == 0 and cand != "fewer servers than ToRs":
                    self.table.append({"n": n, "skip": cand})
                continue
            reason = prune(case, cand, self.model_above)
            row = {"n": n, **_cand_fields(cand), "model_best": min(model_ratio(cand, cand.d, h) for h in case.hs)}
            self.table.append({**row, "skip": reason} if reason else row)
            if reason is None:
                self.cands.append(cand)
                if case.check_only:
                    break
        self.screens: dict[int, dict] = {}  # candidate index -> {routing key: record}
        self.trail: list[dict] = []

    def run(self) -> dict:
        case = self.case
        out = {"case": asdict(case), "check": None, "space": self._space()}
        if not self.cands:
            out |= {"candidates": [], "trail": [], "found": None}
            return out
        if case.start_n is not None:
            start = next(i for i, c in enumerate(self.cands) if c.n >= case.start_n)
            if case.check_only:
                out["check"] = self._check(self.cands[start], [(self.seeds[0], 0)])
                return out | {"candidates": [], "trail": self.trail, "found": None}
            out["check"] = self._check(self.cands[start], self._all_pairs())
        else:
            start = next((i for i, c in enumerate(self.cands)
                          if min(model_ratio(c, c.d, h) for h in case.hs) <= 1), len(self.cands) - 1)
        found, below = first_pass(self._screen, len(self.cands), start)
        confirmed = None
        while found is not None:
            confirmed = self._confirm(self.cands[found])
            if confirmed:
                break
            found = next((j for j in range(found + 1, len(self.cands)) if self._screen(j)), None)
            below = len(self.cands) - 1 if found is None else found - 1  # each one up to it failed
        centre = self.cands[found].n if found is not None else self.cands[start].n
        out["candidates"] = [r for r in self.table if abs(r["n"] - centre) <= 64 * case.block]
        out["trail"] = self.trail
        if found is None:
            self.log.info("%s: no 1:1 candidate up to %d switches", case.name, self.cands[-1].n)
            out["found"] = None
            return out
        cand = self.cands[found]
        out["found"] = {**_cand_fields(cand), "routing": confirmed, "counts": counts(case, cand),
                        "below": self._below(found, below)}
        if case.placement != "figure14":
            attachment_for(case, cand)
        out["trimmed"] = self._trim(cand, confirmed)
        final = out["trimmed"] or out["found"]
        base = case.baseline
        out["saving"] = {"switches": 1 - final["counts"]["switches"] / base["switches"],
                         "links": 1 - final["counts"]["links"] / base["links"],
                         "ports_used": 1 - final["counts"]["ports_used"] / base["ports_used"]}
        self.log.info("%s: smallest 1:1 RNG n=%d d=%d (c %d..%d) at p=%d h=%d, worst r %.5f; tree %s switches; "
                      "switch saving %.1f%%", case.name, final["n"], final["d"], final["c_lo"], final["c_hi"],
                      final["routing"]["p"], final["routing"]["h"], final["routing"]["r_feasible"]["max"],
                      base["switches"], 100 * out["saving"]["switches"])
        return out

    def _space(self) -> dict:
        """The searched n range and how many n each skip or prune reason removed."""
        reasons: dict[str, int] = {}
        for row in self.table:
            reasons[row.get("skip") or "lp"] = reasons.get(row.get("skip") or "lp", 0) + 1
        return {"n_max": self.table[-1]["n"] if self.table else None, "by_reason": reasons,
                "lp_n": [self.cands[0].n, self.cands[-1].n] if self.cands else None}

    def _specs(self, cand: Candidate, routing: dict, pairs) -> list[dict]:
        return [{**_cand_fields(cand), "p": routing["p"], "h": routing["h"], "seed": s, "matrix": m}
                for s, m in pairs]

    def _all_pairs(self):
        return [(s, m) for s in self.seeds for m in range(self.matrices)]

    def _screen_records(self, cand: Candidate) -> list[dict]:
        rs = routings(self.case, cand)
        recs = self.jobs.run([spec for r in rs for spec in self._specs(cand, r, [(self.seeds[0], 0)])])
        return [{**r, "r_feasible": rec["r_feasible"], "ecmp_r": rec["ecmp_r"], "routing_sha": rec["routing_sha"]}
                for r, rec in zip(rs, recs)]

    def _screen(self, i: int) -> bool:
        if i not in self.screens:
            cand = self.cands[i]
            rows = self._screen_records(cand)
            self.screens[i] = rows
            ok = min(r["r_feasible"] for r in rows) <= self.limit
            self.trail.append({"step": "screen", "n": cand.n, "d": cand.d, "pass": ok, "routings": rows})
            self.log.info("%s: screen n=%d d=%d c=%d..%d: %s -> %s", self.case.name, cand.n, cand.d, cand.c_lo,
                          cand.c_hi, ", ".join(f"p={r['p']} h={r['h']} {r['r_feasible']:.4f}" for r in rows),
                          "pass" if ok else "fail")
        return min(r["r_feasible"] for r in self.screens[i]) <= self.limit

    def _worst(self, cand: Candidate, routing: dict, pairs=None) -> dict:
        recs = self.jobs.run(self._specs(cand, routing, pairs or self._all_pairs()))
        return {**routing, "lps": len(recs), "r_feasible": spread([r["r_feasible"] for r in recs]),
                "ecmp_r": spread([r["ecmp_r"] for r in recs]), "status": sorted({r["status"] for r in recs}),
                "verify_ok": all(r["verify_ok"] for r in recs)}

    def _confirm(self, cand: Candidate) -> dict | None:
        i = self.cands.index(cand)
        for row in sorted(self.screens[i], key=lambda r: r["r_feasible"]):
            if row["r_feasible"] > self.limit:
                break
            routing = {k: row[k] for k in ("p", "h", "p_rule")}
            worst = self._worst(cand, routing)
            ok = worst["r_feasible"]["max"] <= self.limit
            self.trail.append({"step": "confirm", "n": cand.n, "d": cand.d, "pass": ok, **worst})
            self.log.info("%s: confirm n=%d p=%d h=%d over %d LPs: r %s -> %s", self.case.name, cand.n,
                          routing["p"], routing["h"], worst["lps"], _fmt(worst["r_feasible"]), "pass" if ok else "fail")
            if ok:
                return worst
        return None

    def _check(self, cand: Candidate, pairs: list) -> dict:
        """Figure 14: every routing of the section 7.4 design on these graphs and matrices. With fewer
        than all of them a pass is inconclusive (None), a fail is not."""
        rows = [self._worst(cand, r, pairs) for r in routings(self.case, cand)]
        for row in rows:
            self.log.info("%s: section 7.4 check n=%d d=%d p=%d h=%d: r %s, model %.3f", self.case.name, cand.n,
                          cand.d, row["p"], row["h"], _fmt(row["r_feasible"]), model_ratio(cand, row["p"], row["h"]))
        return {**_cand_fields(cand), "counts": counts(self.case, cand),
                "routings": [{**row, "model": model_ratio(cand, row["p"], row["h"])} for row in rows],
                "lps_per_routing": len(pairs),
                "one_to_one": (any(row["r_feasible"]["max"] <= self.limit for row in rows)
                               if len(pairs) == len(self._all_pairs()) else
                               False if all(row["r_feasible"]["min"] > self.limit for row in rows) else None)}

    def _below(self, found: int, below: int) -> dict:
        """What rules out the next smaller candidate: its screen or confirmation, or a skip or prune (a
        model prune is tested by LP)."""
        if below >= 0:
            n, rows = self.cands[below].n, self.screens[below]
            if min(r["r_feasible"] for r in rows) > self.limit:
                return {"n": n, "by": "screen", "screen": rows}
            confirms = [t for t in self.trail if t["step"] == "confirm" and t["n"] == n]
            return {"n": n, "by": "confirm", "screen": rows, "confirm": confirms}
        n = self.cands[found].n
        row = next((r for r in reversed(self.table) if r["n"] < n and r.get("skip")), None)
        if row is None:
            return {"n": None, "by": "none below"}
        out = {"n": row["n"], "by": row["skip"]}
        if row["skip"] == "model":
            cand = candidate(self.case, row["n"])
            rows = self._screen_records(cand)
            ok = min(r["r_feasible"] for r in rows) <= self.limit
            out |= {"screen": rows, "prune_holds": not ok}
            self.log.info("%s: prune check n=%d: best screen r %.4f -> %s", self.case.name, row["n"],
                          min(r["r_feasible"] for r in rows), "prune holds" if not ok else "PRUNE WRONG")
        return out

    def _trim(self, cand: Candidate, routing: dict) -> dict | None:
        """Fewest links at this n: bisect d in [ceil(r_worst d), d] keeping the routing's p rule and h."""
        need = math.ceil(routing["r_feasible"]["max"] * cand.d)
        ds = [d for d in range(max(need, cand.c_hi), cand.d) if isinstance(candidate(self.case, cand.n, d), Candidate)]
        if not ds:
            return None

        def passes(j: int) -> bool:
            c = candidate(self.case, cand.n, ds[j])
            same_h = [x for x in routings(self.case, c) if x["h"] == routing["h"]]
            r = next((x for x in same_h if x["p_rule"] == routing["p_rule"]), same_h[-1])  # p_lo may equal d
            worst = self._worst(c, r)
            ok = worst["r_feasible"]["max"] <= self.limit
            self.trail.append({"step": "trim", "n": c.n, "d": c.d, "pass": ok, **worst})
            self.log.info("%s: trim n=%d d=%d p=%d h=%d: r %s -> %s", self.case.name, c.n, c.d, r["p"], r["h"],
                          _fmt(worst["r_feasible"]), "pass" if ok else "fail")
            trimmed[j] = worst if ok else None
            return ok

        trimmed: dict[int, dict | None] = {}
        lo, hi = -1, len(ds)  # ds[hi] stands for the untrimmed d, which passes
        while hi - lo > 1:
            mid = (lo + hi) // 2
            lo, hi = (lo, mid) if passes(mid) else (mid, hi)
        if hi == len(ds):
            return None
        c = candidate(self.case, cand.n, ds[hi])
        return {**_cand_fields(c), "routing": trimmed[hi], "counts": counts(self.case, c)}


def run(config: dict, log) -> dict:
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(var, "1")
    cases = _cases(config)
    log.info("%d cases, %d workers: %s", len(cases), config.get("workers", 1), ", ".join(c.name for c in cases))
    pool = ProcessPoolExecutor(config.get("workers", 1), mp_context=multiprocessing.get_context("spawn"))
    try:
        jobs = Jobs(pool, config.get("lp", {}), log)
        searches = [Search(case, config, jobs, log) for case in cases]
        with ThreadPoolExecutor(len(searches)) as threads:
            futures = [threads.submit(search.run) for search in searches]
            for future in as_completed(futures):
                if future.exception() is not None:  # drop queued LPs so the other searches stop soon
                    pool.shutdown(wait=False, cancel_futures=True)
                    raise future.exception()
            outcomes = [f.result() for f in futures]
        records = jobs.records()
    finally:
        pool.shutdown(cancel_futures=True)
    if config.get("figure"):
        _plot(outcomes, Path(config["figure"]))
    return {"cases": outcomes, "lp_records": records,
            "lps": {"count": len(records), "statuses": sorted({r["status"] for r in records}),
                    "slowest_s": max(r["lp_s"] for r in records), "verify_ok": all(r["verify_ok"] for r in records)}}


def _cases(config: dict) -> list[Case]:
    cases = []
    for hs in config["routing"]["spraypoint"]["h_sets"]:
        tag = "h" + "".join(str(h) for h in hs)
        ai = config.get("ai")
        if ai:
            for ports in ai["ports"]:
                for gpus in ai["gpus"]:
                    tree = aifabric.counts(*aifabric.rail_fat_tree(gpus, ports, gpus_per_server=GPUS_PER_SERVER))
                    baseline = {k: tree[k] for k in ("switches", "fabric_links", "nic_links", "links", "ports_used")}
                    baseline["tiers"] = tree["tiers"]
                    cases += [Case(f"{ports}p-{gpus}-{placement}-{tag}", placement, gpus, ports, tuple(hs), baseline)
                              for placement in ai["placements"]]
        for f14 in config.get("figure14", []):
            if hs not in f14.get("h_sets", [hs]):
                continue
            for servers in f14["servers"]:
                ports = f14["ports"]
                ft = fat_tree(servers, ports, 1)
                baseline = {"switches": ft.switches, "fabric_links": 2 * servers, "nic_links": servers,
                            "links": 3 * servers, "ports_used": 5 * servers,
                            "tiers": {"tor": ft.tor, "aggregation": ft.aggregation, "spine": ft.spine}}
                start = design(servers, ports, 1, h=2).n
                cases.append(Case(f"{ports}p-{servers}srv-{tag}", "figure14", servers, ports, tuple(hs), baseline,
                                  start_n=start, step=f14.get("n_step", 1), check_only=f14.get("check_only", False)))
    return cases


def _cand_fields(cand: Candidate) -> dict:
    return {"n": cand.n, "d": cand.d, "c_lo": cand.c_lo, "c_hi": cand.c_hi, "count_hi": cand.count_hi}


def _fmt(stat: dict) -> str:
    return f"{stat['mean']:.4f} [{stat['min']:.4f}, {stat['max']:.4f}]"


def _frozen(values, dtype) -> np.ndarray:
    array = np.array(values, dtype=dtype)
    array.flags.writeable = False
    return array


COLORS = {"per_rack": "#257de0", "rail": "#f47230"}


def _plot(outcomes: list[dict], path: Path) -> None:
    """RNG switches over tree switches per GPU count, one panel per port count."""
    done = [o for o in outcomes if o["case"]["placement"] != "figure14"]
    ports = sorted({o["case"]["ports"] for o in done})
    fig = Figure(figsize=(9, 3.9), layout="constrained")
    axes = np.atleast_1d(fig.subplots(1, len(ports), sharey=True))
    gpus = sorted({o["case"]["endpoints"] for o in done})
    for ax, p in zip(axes, ports):
        for k, placement in enumerate(("per_rack", "rail")):
            for hs, filled in (((2, 4), True), ((2,), False)):
                pts = [o for o in done if o["case"]["ports"] == p and o["case"]["placement"] == placement
                       and tuple(o["case"]["hs"]) == hs and o["found"]]
                x = [gpus.index(o["case"]["endpoints"]) + (k - 0.5) * 0.16 + (0 if filled else 0.04) for o in pts]
                y = [1 - o["saving"]["switches"] for o in pts]
                ax.plot(x, y, ls="none", marker="o", ms=7, mew=1.5, mec=COLORS[placement],
                        mfc=COLORS[placement] if filled else "white",
                        label=f"{placement}, h in {{{', '.join(map(str, hs))}}}")
        ax.axhline(1, color="#666666", lw=1)
        ax.axhline(0.55, color="#191919", lw=1, ls="--")
        ax.text(len(gpus) - 0.6, 0.56, "45% saving (paper, 3:1)", fontsize=8, ha="right", va="bottom")
        ax.set_xticks(range(len(gpus)), [f"{g:,}" for g in gpus])
        ax.set_xlim(-0.5, len(gpus) - 0.5)
        ax.set_title(f"{p}-port switches", fontsize=10, color="#191919")
        ax.set_xlabel("GPUs")
        ax.grid(axis="y", color="#e6e6e6", lw=0.8)
        ax.set_axisbelow(True)
        ax.tick_params(colors="#666666")
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
    axes[0].set_ylabel("Smallest 1:1 RNG / rail fat tree, switches")
    axes[0].set_ylim(0.4, max(2.2, max(1 - o["saving"]["switches"] for o in done if o["found"]) + 0.1))
    fig.legend(*axes[0].get_legend_handles_labels(), frameon=False, fontsize=8, ncols=4, loc="outside lower center")
    path.parent.mkdir(parents=True, exist_ok=True)
    with matplotlib.rc_context({"svg.fonttype": "none", "svg.hashsalt": "p3u1"}):
        fig.savefig(path, metadata={"Date": None})
