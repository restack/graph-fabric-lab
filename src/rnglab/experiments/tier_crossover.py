"""P3-U8: where a per-rail Clos needs a third tier, does the 1:1 RNG get cheaper again?

Every count is a function of one endpoint count E on P-port switches, 400G NICs on 400G ports:
  clos(E, P):  the non-blocking k-tier folded Clos (fat tree) for E endpoints, k the fewest tiers with
               E <= 2 (P/2)^k. Tiers below the top have ceil(2E/P) switches (P/2 down, P/2 up), the top
               ceil(E/P) (all P down); one switch when E <= P. Links k E (E NIC links, E per tier
               boundary), ports used (2k - 1) E. This port-count model is optimistic when a spine
               cannot divide its ports evenly among pods. crossover_audit builds those reference planes.
  bound(E, P): P3-U1's capacity bound for a simple-graph RNG at 1:1, n >= 3E/(P + 1).
  model(E, P): the RNG as P3-U1 sized it before its LP: the first nonblocking_search candidate, in
               ascending n, that passes its capacity prune and whose Model 7.3 end-to-end ratio at
               p = d is at most 1 for some h of the set (its search start).
With 8 GPUs per server and NIC i on rail i, a fabric for G GPUs is one of
  all-rail tree  clos(G)          the P3-U0 rail fat tree, every rail under one Clos;
  per-rail Clos  8 clos(G/8)      one Clos per rail, enough for rail-aligned traffic only;
  all-rail RNG   model(G)         one RNG for every NIC (rail placement, n in groups of 8), any traffic;
  per-rail RNG   8 model(G/8)     one RNG per rail (one NIC per endpoint slot, any n), rail-aligned.
A rail-placement candidate with E endpoints and n = 8m is the same switch-level problem as a per-rail
candidate with E endpoints and the same n (same loads, same load classes, same permutations), so one LP
at E speaks for the all-rail RNG at G = E and the per-rail RNG at G = 8E.

LP checks (pre-registered in .audit/p3u8.tsv): a check is (E, P, placement, h set, sample). It runs
P3-U1's screen (Spraypoint at p in {p_lo, d} for every h of the check's set, first graph seed and
matrix) and confirm (the best screened routing on every graph seed x switch permutation of the check's
sample, worst r_feasible <= 1 + tolerance) from the model's n times the check's start_factor, stepping
n up by `step` (a fraction of n) after a failure, below the Clos count for E. A pass is an LP-verified 1:1 design, not the smallest.
Checks run in threads over one pool of LP workers, sharing LPs with equal arguments. A check whose LP
ends other than Optimal (a time limit included) stops with an `error` and decides nothing; the other
checks go on. A check that fails at every step below the Clos count is an LP loss.
"""

import math
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from rnglab.experiments.lp_checkpoint import LPWorker
from rnglab.experiments.nonblocking_search import Candidate, Case, Jobs, Search, candidate, model_ratio, prune
from rnglab.model import regime

RAILS = 8
PLACEMENTS = {"all_rail": "rail", "per_rail": "figure14"}  # nonblocking_search placement of each RNG


def tiers(endpoints: int, ports: int) -> int:
    k = 1
    while endpoints > 2 * (ports // 2) ** k:
        k += 1
    return k


def clos(endpoints: int, ports: int) -> dict:
    """Ideal tier counts for the registered comparison. Wiring can require extra switches."""
    k = tiers(endpoints, ports)
    layers = [1] if k == 1 else [math.ceil(2 * endpoints / ports)] * (k - 1) + [math.ceil(endpoints / ports)]
    return {"tiers": k, "layers": layers, "switches": sum(layers), "links": k * endpoints,
            "ports_used": (2 * k - 1) * endpoints}


def bound(endpoints: int, ports: int) -> dict:
    """n >= 3E/(P + 1); fabric links >= (2E - n)/2, so ports used >= 3E - n."""
    n = 3 * endpoints / (ports + 1)
    return {"switches": n, "links": (2 * endpoints - n) / 2 + endpoints, "ports_used": 3 * endpoints - n}


def case(endpoints: int, ports: int, rng: str, hs, baseline: int | None = None) -> Case:
    """The nonblocking_search case of an all_rail or per_rail RNG for E endpoints."""
    return Case(f"{ports}p-{endpoints}-{rng}-h{''.join(map(str, hs))}", PLACEMENTS[rng], endpoints, ports, tuple(hs),
                {"switches": baseline or 0})


def model(endpoints: int, ports: int, rng: str, hs) -> dict:
    c = case(endpoints, ports, rng, hs)
    n = max(2, math.floor(3 * endpoints / (ports + 1)))
    while True:
        cand = candidate(c, n)
        if isinstance(cand, Candidate) and prune(c, cand, math.inf) is None:
            ratios = {h: model_ratio(cand, cand.d, h) for h in hs}
            if min(ratios.values()) <= 1:
                return {**_fields(cand), **rng_counts(endpoints, cand),
                        "model_ratio": {str(h): r for h, r in ratios.items()},
                        "regime_d_much_less_than_n": regime(cand.n, cand.d, cand.d, min(hs))["i_d_much_less_than_n"]}
        n += 1


def rng_counts(endpoints: int, cand: Candidate) -> dict:
    fabric = cand.n * cand.d // 2
    return {"switches": cand.n, "links": fabric + endpoints, "ports_used": 2 * fabric + endpoints}


def fabrics(gpus: int, ports: int, hs) -> dict:
    """Every fabric for G GPUs, counts summed over rails where the fabric is per rail."""
    per_rail = gpus // RAILS
    rail_clos, rail_model = clos(per_rail, ports), model(per_rail, ports, "per_rail", hs)
    return {
        "gpus": gpus, "ports": ports, "per_rail_endpoints": per_rail,
        "all_rail_tree": clos(gpus, ports),
        "per_rail_clos": {**rail_clos, **{k: RAILS * rail_clos[k] for k in ("switches", "links", "ports_used")},
                          "per_rail": rail_clos},
        "rng_bound": bound(gpus, ports),
        "all_rail_rng": model(gpus, ports, "all_rail", hs),
        "per_rail_rng": {**{k: RAILS * rail_model[k] for k in ("switches", "links", "ports_used")},
                         "per_rail": rail_model},
    }


def run(config: dict, log, *, run_dir: Path | None = None, resume_from: Path | None = None) -> dict:
    hs = config["routing"]["spraypoint"]["h"]
    table = [fabrics(g, p, hs) for p in config["ports"] for g in config["gpus"]]
    for row in table:
        log.info("%dp %d GPUs: all-rail tree %d (%d tiers), per-rail Clos %d (%d tiers), bound %.0f, "
                 "all-rail RNG model %d, per-rail RNG model %d", row["ports"], row["gpus"],
                 row["all_rail_tree"]["switches"], row["all_rail_tree"]["tiers"], row["per_rail_clos"]["switches"],
                 row["per_rail_clos"]["tiers"], row["rng_bound"]["switches"], row["all_rail_rng"]["switches"],
                 row["per_rail_rng"]["switches"])
    curve = [fabrics(g, p, hs) for p in config["ports"] for g in curve_gpus(config["curve"], p)]
    checks, lps = _checks(config, log, run_dir, resume_from) if config.get("lp_checks") else ([], [])
    return {"table": table, "curve": curve, "checks": checks, "lps": lps}


def curve_gpus(spec: dict, ports: int) -> list[int]:
    """G from lo to hi at `per_octave` points per doubling, rounded to whole rails of P endpoints."""
    unit = RAILS * ports
    lo, hi, k = spec["lo"], spec["hi"], spec["per_octave"]
    steps = round(k * math.log2(hi / lo))
    return sorted({max(unit, round(lo * 2 ** (i / k) / unit) * unit) for i in range(steps + 1)})


def _checks(config: dict, log, run_dir: Path | None, resume_from: Path | None) -> tuple[list[dict], list[dict]]:
    """Checks marked `small` get their own pool of `small_workers`, so they never queue behind the big LPs."""
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(var, "1")
    worker = LPWorker(run_dir, resume_from)
    big = ThreadPoolExecutor(config.get("workers", 1))
    small = ThreadPoolExecutor(config.get("small_workers", 1))
    try:
        jobs = {k: Jobs(pool, config.get("lp", {}), log, job=worker, serial=config.get(name, 1) == 1)
                for k, pool, name in ((False, big, "workers"), (True, small, "small_workers"))}
        with ThreadPoolExecutor(len(config["lp_checks"])) as threads:
            futures = [threads.submit(check, spec, config, jobs[bool(spec.get("small"))], log)
                       for spec in config["lp_checks"]]
            return [f.result() for f in futures], jobs[False].records() + jobs[True].records()
    finally:
        big.shutdown(cancel_futures=True)
        small.shutdown(cancel_futures=True)


def check(spec: dict, config: dict, jobs: Jobs, log) -> dict:
    """Screen and confirm from the model's n upwards until a design passes or n reaches the Clos count."""
    endpoints, ports, rng, hs = spec["endpoints"], spec["ports"], spec["rng"], tuple(spec["h"])
    against = clos(endpoints, ports)
    c = case(endpoints, ports, rng, hs, against["switches"])
    start = model(endpoints, ports, rng, hs)
    search = Search(c, {"seeds": spec.get("seeds", config["seeds"]), "matrices": spec.get("matrices", config["matrices"]),
                        "prune_model_above": config["prune_model_above"], "pass_tolerance": config["pass_tolerance"],
                        "search_cap": 1}, jobs, log)
    cands = search.cands
    first = math.ceil(start["n"] * spec.get("start_factor", 1.0))
    i = next((j for j, cand in enumerate(cands) if cand.n >= first), len(cands))
    tried = []
    while i < len(cands) and cands[i].n < against["switches"]:
        cand = cands[i]
        try:
            passed = search._screen(i)
            confirmed = search._confirm(cand) if passed else None
        except RuntimeError as error:  # an LP past its time limit: this check decides nothing
            log.info("%s: stopped at n=%d: %s", c.name, cand.n, error)
            return {**spec, "clos": against, "model": start, "tried": tried, "trail": search.trail, "found": None,
                    "error": str(error)}
        tried.append({"n": cand.n, "d": cand.d, "screen": search.screens[i], "confirmed": confirmed})
        if confirmed:
            log.info("%s: LP-verified 1:1 at n=%d d=%d (model n %d), Clos %d", c.name, cand.n, cand.d, start["n"],
                     against["switches"])
            return {**spec, "clos": against, "model": start, "tried": tried, "trail": search.trail,
                    "found": {**_fields(cand), **rng_counts(endpoints, cand), "routing": confirmed}}
        target = math.ceil(cand.n * (1 + config["step"]))
        i = next((j for j, x in enumerate(cands) if x.n >= target), len(cands))
    log.info("%s: no LP-verified 1:1 design below the Clos count %d", c.name, against["switches"])
    return {**spec, "clos": against, "model": start, "tried": tried, "trail": search.trail, "found": None}


def _fields(cand: Candidate) -> dict:
    return {"n": cand.n, "d": cand.d, "c_lo": cand.c_lo, "c_hi": cand.c_hi, "count_hi": cand.count_hi}


def proved_loss(endpoints: int, ports: int, rng: str, switches: float) -> bool:
    """No candidate with fewer than `switches` ToRs survives P3-U1's capacity prune (2E - n > n d), so no
    routing makes any of them 1:1. It covers P3-U1's design space: one regular graph, d = P - c_hi."""
    c = case(endpoints, ports, rng, (2,))
    return all(not isinstance(cand := candidate(c, n), Candidate) or prune(c, cand, math.inf) is not None
               for n in range(2, math.ceil(switches)))


def verdicts(table: list[dict], checks: list[dict], u1_cases: list[dict]) -> list[dict]:
    """Per grid row and RNG kind against the per-rail Clos: an LP win, an LP loss, a proved loss, or the
    model's call. LP designs come from this unit's checks and P3-U1's smallest 1:1 rail designs (h in
    {2, 4}); a P3-U1 answer at or above the Clos count is an LP loss because it is the smallest."""
    lp_found = {}  # (rng, ports, endpoints) -> (n, source, smallest)
    for c in u1_cases:
        case_ = c["case"]
        if case_["placement"] == "rail" and tuple(case_["hs"]) == (2, 4) and c.get("found"):
            for rng in PLACEMENTS:
                lp_found[rng, case_["ports"], case_["endpoints"]] = (c["found"]["n"], "P3-U1", True)
    exhausted = set()  # every step failed up to the Clos count the check ran against
    for c in checks:
        rngs = PLACEMENTS if c["rng"] == "all_rail" else ("per_rail",)
        for rng in rngs:
            if c["found"]:
                lp_found.setdefault((rng, c["ports"], c["endpoints"]), (c["found"]["n"], "P3-U8", False))
            elif c["tried"] and not c.get("error"):
                exhausted.add((rng, c["ports"], c["endpoints"], c["clos"]["switches"]))
    out = []
    for row in table:
        g, p = row["gpus"], row["ports"]
        clos_count = row["per_rail_clos"]["switches"]
        for rng in PLACEMENTS:
            e, scale = (g, 1) if rng == "all_rail" else (g // RAILS, RAILS)
            limit = clos_count / scale  # switches one RNG of E endpoints must beat
            model_n = row[f"{rng}_rng"]["switches"] / scale
            lp = lp_found.get((rng, p, e))
            if lp and lp[0] < limit:
                call = "LP win"
            elif (lp and lp[2]) or (rng, p, e, limit) in exhausted:
                call = "LP loss"
            elif proved_loss(e, p, rng, limit):
                call = "proved loss"
            else:
                call = "model win" if model_n < limit else "model loss"
            out.append({"gpus": g, "ports": p, "rng": rng, "clos_switches": clos_count,
                        "clos_tiers": row["per_rail_clos"]["tiers"], "model_switches": scale * model_n,
                        "lp_switches": scale * lp[0] if lp else None, "lp_source": lp[1] if lp else None,
                        "call": call})
    return out


def crossovers(calls: list[dict]) -> dict:
    """Per (ports, rng): the model's first winning G, the first LP win, and the largest G below that
    with an LP or proved loss, so the LP places the crossover in (last_loss, first LP win]."""
    out = {}
    for key in sorted({(c["ports"], c["rng"]) for c in calls}):
        rows = sorted((c for c in calls if (c["ports"], c["rng"]) == key), key=lambda c: c["gpus"])
        model_win = next((c["gpus"] for c in rows if c["model_switches"] < c["clos_switches"]), None)
        lp_win = next((c["gpus"] for c in rows if c["call"] == "LP win"), None)
        losses = [c["gpus"] for c in rows if c["call"] in ("LP loss", "proved loss")
                  and (lp_win is None or c["gpus"] < lp_win)]
        out[f"{key[0]}p {key[1]}"] = {"model_first_win": model_win, "lp_first_win": lp_win,
                                      "last_loss_below": max(losses) if losses else None,
                                      "lp_wins": [c["gpus"] for c in rows if c["call"] == "LP win"],
                                      "model_only_wins": [c["gpus"] for c in rows if c["call"] == "model win"]}
    return out
