"""P3-U20 B gate: the exact physical screen, rebuilt from the record and from separate code.

The registered plan is phase3/notes/u20b.md section 1 (phase3/notes/u20.md sections 2-3 B). The gate
trusts no summary and no verdict in result.json:

  record      the config equals PLAN, the run used a clean tree whose commit is an ancestor of HEAD,
              the columns are the registered ones, and every (scale, n, seed) of the plan is there once.
  identities  each row is re-derived from E, P and n (loads, port grouping, ineligible reasons, cost
              accounting) and checked for the integer identities of the wiring (paths = links + loops
              + too long = nd/2, U = 2 links, degree bounds) and of the bound (one + two + three = E,
              R1 = one + 2 two + 3 three, bracket of g(lam) by R1, verdict = [g(lam) > U] = [r* > num/den],
              [R1 > U] = [r* > 1]). The status is recomputed from those fields.
  summaries   the per-scale summaries and the Clos references are recomputed from the rows.
  replay      a few points per scale are rebuilt here without physical_screen: A from the traced fiber
              paths, B from explicit minima, f and g in Python integers and Fractions, the integer
              maximum by a separate assignment, and r* checked by g(1/r*) = U exactly.

The everyday gate replays only SPOT points. `uv run python scripts/gate_units/p3u20b.py --replay`
replays every point of the newest record (about one minute).
"""

import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime
from fractions import Fraction
from pathlib import Path

import numpy as np
import yaml
from scipy.optimize import linear_sum_assignment

from rnglab import shufflebox
from rnglab.experiments import capacity_bound as cb
from rnglab.experiments import physical_archive

UNIT = "P3-U20B"
NAME = "p3u20-screen"
ROOT = Path(__file__).resolve().parents[2]
PLAN = {
    "experiment": NAME, "kind": "physical_screen", "seeds": [1, 2, 3],
    "scales": [{"gpus": 20480, "nics": 2560, "ports": 64, "n": [80, 202], "clos_ideal": 200, "clos_wired": 203},
               {"gpus": 81920, "nics": 10240, "ports": 128, "n": [160, 401], "clos_ideal": 400, "clos_wired": 402}],
    "rails": 8, "group": 4,
    "wiring": {"rooms": 10, "alpha": 1.0, "spare": 0.0, "wiring": "xor", "max_connectors": 7, "keep_parallel": True},
    "counting_stream": [73, 0], "overload": [10001, 10000],
}
# Clos references of u8.md section 10: ideal tiers and the wired rail_fat_tree plane.
CLOS = {2560: {"ideal": {"switches": 200, "layers": [80, 80, 40], "fabric_links": 5120, "nic_links": 2560,
                         "ports_used": 12800},
               "wired": {"switches": 203, "tiers": {"leaf": 80, "aggregation": 80, "spine": 43},
                         "fabric_links": 5120, "nic_links": 2560, "ports_used": 12800, "ports": 12992}},
        10240: {"ideal": {"switches": 400, "layers": [160, 160, 80], "fabric_links": 20480, "nic_links": 10240,
                          "ports_used": 51200},
                "wired": {"switches": 402, "tiers": {"leaf": 160, "aggregation": 160, "spine": 82},
                          "fabric_links": 20480, "nic_links": 10240, "ports_used": 51200, "ports": 51456}}}
STATUSES = ("ineligible", "wiring_failed", "overloaded", "not_excluded")
INT = ("gpus", "nics", "ports", "n", "seed", "d", "d_raw", "c_lo", "c_hi", "count_hi", "count_lo", "switches_total",
       "allocated_links", "nic_links", "ports_total", "unused_ports", "boxes", "links", "self_loops", "too_long",
       "distinct_pairs", "max_multiplicity", "degree_min", "degree_max", "short_degree", "U", "R1", "one", "two",
       "three", "direct_pairs")
FLOAT = ("saving_ideal", "saving_wired", "r_star_float")
FRACTION = ("g_lambda", "r_star")
TEXT = ("status", "reasons", "wiring_error", "a_sha", "sigma_sha")
COLUMNS = ["gpus", "nics", "ports", "n", "seed", "d", "d_raw", "c_lo", "c_hi", "count_hi", "count_lo", "status",
           "reasons", "switches_total", "saving_ideal", "saving_wired", "allocated_links", "nic_links", "ports_total",
           "unused_ports", "wiring_error", "boxes", "links", "self_loops", "too_long", "distinct_pairs",
           "max_multiplicity", "degree_min", "degree_max", "short_degree", "a_sha", "U", "R1", "one", "two", "three",
           "direct_pairs", "g_lambda", "r_star", "r_star_float", "sigma_sha"]
WIRED = ("boxes", "links", "self_loops", "too_long", "distinct_pairs", "max_multiplicity", "degree_min",
         "degree_max", "short_degree", "a_sha")
COUNTED = ("U", "R1", "one", "two", "three", "direct_pairs", "g_lambda", "r_star", "r_star_float", "sigma_sha")


class Invalid(ValueError):
    pass


# ---------------------------------------------------------------- parsing


def parse(record: dict, plan: dict) -> list[dict]:
    result = record["result"]
    if result["columns"] != COLUMNS:
        raise Invalid("columns differ from the registered ones")
    rows = []
    for k, text in enumerate(result["points"]):
        if not isinstance(text, str):
            raise Invalid(f"point {k} is not a line")
        cells = text.split("\t")
        if len(cells) != len(COLUMNS):
            raise Invalid(f"point {k} has {len(cells)} fields")
        row = {}
        for name, cell in zip(COLUMNS, cells):
            if cell == "":
                row[name] = None
            elif name in INT:
                if cell.lstrip("-").isdigit() is False:
                    raise Invalid(f"point {k} {name}={cell!r} is not an integer")
                row[name] = int(cell)
            elif name in FLOAT:
                row[name] = float(cell)
            elif name in FRACTION:
                num, sep, den = cell.partition("/")
                if not sep or not num.isdigit() or not den.isdigit() or int(den) == 0:
                    raise Invalid(f"point {k} {name}={cell!r} is not a fraction")
                row[name] = Fraction(int(num), int(den))
            else:
                row[name] = cell
        rows.append(row)
    expected = [(s["gpus"], n, seed) for s in plan["scales"] for n in range(s["n"][0], s["n"][1] + 1)
                for seed in plan["seeds"]]
    keys = [(r["gpus"], r["n"], r["seed"]) for r in rows]
    if keys != expected:
        missing, extra = set(expected) - set(keys), [k for k in keys if keys.count(k) > 1 or k not in expected]
        raise Invalid(f"points do not cover the plan once in order: missing {sorted(missing)[:3]}, "
                      f"extra or repeated {extra[:3]}")
    return rows


# ---------------------------------------------------------------- per-row identities


def expected_fields(scale: dict, n: int, plan: dict) -> dict:
    e, p, group = scale["nics"], scale["ports"], plan["group"]
    hi_count, base = e % n, e // n
    c_max = base + (hi_count > 0)
    d = group * ((p - c_max) // group)
    sizes = [hi_count, n - hi_count] if hi_count else [n]
    reasons = [r for r, bad in (("d_below_max_nics", d < c_max), ("single_member_class", 1 in sizes)) if bad]
    return {"nics": e, "ports": p, "d": d, "d_raw": p - c_max, "c_lo": base, "c_hi": c_max,
            "count_hi": hi_count or n, "count_lo": n - hi_count if hi_count else 0, "reasons": ",".join(reasons) or None,
            "switches_total": plan["rails"] * n, "saving_ideal": 1 - n / scale["clos_ideal"],
            "saving_wired": 1 - n / scale["clos_wired"], "allocated_links": n * d // 2, "nic_links": e,
            "ports_total": n * p, "unused_ports": n * p - e - n * d}


def check_row(row: dict, scale: dict, plan: dict) -> None:
    where = f"{row['gpus']} n {row['n']} seed {row['seed']}"
    exp = expected_fields(scale, row["n"], plan)
    for k, v in exp.items():
        if row[k] != v:
            raise Invalid(f"{where}: {k} {row[k]!r} != {v!r}")
    n, d, e = row["n"], row["d"], scale["nics"]
    wired = row["wiring_error"] is None
    if any((row[k] is None) == wired for k in WIRED):
        raise Invalid(f"{where}: wiring fields and wiring_error disagree")
    counted = row["R1"] is not None
    if any((row[k] is None) == counted for k in COUNTED):
        raise Invalid(f"{where}: counting fields partly present")
    if counted and (not wired or exp["reasons"]):
        raise Invalid(f"{where}: counted although ineligible or unwired")
    if wired and not exp["reasons"] and not counted:
        raise Invalid(f"{where}: eligible wired point without counting fields")
    if wired:
        if row["links"] + row["self_loops"] + row["too_long"] != n * d // 2:
            raise Invalid(f"{where}: paths do not close to nd/2")
        if not (0 < row["distinct_pairs"] <= row["links"] and row["max_multiplicity"] >= 1
                and row["degree_min"] <= row["degree_max"] <= d
                and n * row["degree_min"] <= 2 * row["links"] <= n * row["degree_max"]
                and 0 <= row["short_degree"] <= n and row["boxes"] > 0 and len(row["a_sha"]) == 16):
            raise Invalid(f"{where}: wiring diagnostics out of range")
        if row["distinct_pairs"] * row["max_multiplicity"] < row["links"]:
            raise Invalid(f"{where}: multiplicity cannot hold the links")
    if counted:
        num, den = plan["overload"]
        lam = Fraction(den, num)
        g, rs, r1, u = row["g_lambda"], row["r_star"], row["R1"], row["U"]
        if u != 2 * row["links"] or row["one"] + row["two"] + row["three"] != e:
            raise Invalid(f"{where}: U or tier totals wrong")
        if r1 != row["one"] + 2 * row["two"] + 3 * row["three"] or not 0 <= row["direct_pairs"] <= n:
            raise Invalid(f"{where}: R1 is not its tiers")
        if not (r1 - 3 * (1 - lam) * e <= g <= min(lam * r1, r1 - (1 - lam) * e)):
            raise Invalid(f"{where}: g(lam) outside its bracket from R1")
        if (g > u) != (rs > Fraction(num, den)) or (r1 > u) != (rs > 1) or row["r_star_float"] != float(rs):
            raise Invalid(f"{where}: verdict, R1 and r* disagree")
        if not Fraction(e, u) <= rs <= Fraction(3 * e, u) or len(row["sigma_sha"]) != 16:
            raise Invalid(f"{where}: r* outside [E/U, 3E/U]")
    status = ("ineligible" if exp["reasons"] else "wiring_failed" if not wired else
              "overloaded" if row["g_lambda"] > row["U"] else "not_excluded")
    if row["status"] != status:
        raise Invalid(f"{where}: status {row['status']} recomputes as {status}")


def summarise(rows: list[dict], seeds) -> dict:
    by_n = {}
    for r in rows:
        by_n.setdefault(r["n"], []).append(r["status"])
    n_status = {n: "not_excluded" if set(s) == {"not_excluded"} else min(s, key=STATUSES.index)
                for n, s in by_n.items()}
    ok = sorted(n for n, s in n_status.items() if s == "not_excluded")
    first = ok[0] if ok else None
    seed_first = {}
    for seed in seeds:
        ns = [r["n"] for r in rows if r["seed"] == seed and r["status"] == "not_excluded"]
        seed_first[str(seed)] = min(ns) if ns else None
    return {"first_not_excluded": first, "not_excluded_n": ok,
            "excluded_above_first": sorted(n for n, s in n_status.items()
                                           if first is not None and n > first and s != "not_excluded"),
            "mixed_seed_n": sorted(n for n, s in by_n.items() if len(set(s)) > 1),
            "first_not_excluded_per_seed": seed_first,
            "point_status": {s: sum(r["status"] == s for r in rows) for s in STATUSES},
            "n_status": {s: sum(v == s for v in n_status.values()) for s in STATUSES}}


def audit(record: dict, plan: dict, clos: dict = CLOS) -> dict:
    """Raise Invalid on any inconsistency; return {gpus: summary} recomputed from the rows."""
    if record.get("config") != plan or record.get("seeds") != plan["seeds"] or record.get("kind") != plan["kind"]:
        raise Invalid("record config differs from the registered plan")
    rows = parse(record, plan)
    scales = {s["gpus"]: s for s in plan["scales"]}
    for row in rows:
        check_row(row, scales[row["gpus"]], plan)
    stored = record["result"]["scales"]
    if [s["gpus"] for s in stored] != list(scales):
        raise Invalid("scale summaries missing or reordered")
    out = {}
    for s in stored:
        mine = summarise([r for r in rows if r["gpus"] == s["gpus"]], plan["seeds"])
        theirs = {k: s.get(k) for k in mine}
        if theirs != mine:
            diff = [k for k in mine if theirs[k] != mine[k]]
            raise Invalid(f"{s['gpus']} GPUs: stored summary differs in {diff}")
        sc = scales[s["gpus"]]
        if s["nics"] != sc["nics"] or s["ports"] != sc["ports"] or s["clos"] != clos.get(sc["nics"]):
            raise Invalid(f"{s['gpus']} GPUs: Clos reference differs")
        if (clos[sc["nics"]]["ideal"]["switches"], clos[sc["nics"]]["wired"]["switches"]) != \
                (sc["clos_ideal"], sc["clos_wired"]):
            raise Invalid(f"{s['gpus']} GPUs: plan Clos counts differ from the references")
        out[s["gpus"]] = mine
    return {"rows": rows, "summaries": out}


def provenance(record: dict) -> None:
    git = record.get("git", {})
    if git.get("dirty") is not False:
        raise Invalid("run used a dirty code tree")
    commit = git.get("commit", "")
    if not (re.fullmatch(r"[0-9a-f]{40}", commit) and record.get("run", "").endswith(commit[:7])):
        raise Invalid("run name does not carry its commit")
    ok = subprocess.run(["git", "merge-base", "--is-ancestor", commit, "HEAD"], cwd=ROOT, capture_output=True)
    if ok.returncode != 0:
        raise Invalid("run commit is not an ancestor of HEAD")


def archive(record: dict, rows: list[dict]) -> None:
    """Connect the stored screen to its actual clean run and registered YAML."""
    provenance(record)
    sha = record["git"]["commit"]
    start = datetime.fromisoformat(record["started_utc"])
    if record["experiment"] != NAME or record["run"] != start.strftime("%Y%m%dT%H%M%SZ-") + sha[:7]:
        raise Invalid("wrong experiment or start time")
    settings = f"experiments/{NAME}.yaml"
    raw = (ROOT / settings).read_bytes()
    folder = ROOT / "results" / NAME / record["run"]
    source = subprocess.run(["git", "show", f"{sha}:{settings}"], cwd=ROOT, capture_output=True)
    if (source.returncode or source.stdout != raw or (folder / "config.yaml").read_bytes() != raw
            or yaml.safe_load(raw) != PLAN):
        raise Invalid("screen settings differ at source or in run copy")
    try:
        messages = physical_archive.verify_log(folder, record, PLAN)
    except ValueError as error:
        raise Invalid(str(error)) from error
    events = [m for m in messages if re.match(r"\d+ GPUs n \d+ d ", m)]
    expected = []
    for p in rows:
        line = f"{p['gpus']} GPUs n {p['n']} d {p['d']} seed {p['seed']}: {p['status']}"
        if p["R1"] is None:
            line += f" {p['reasons'] or p['wiring_error']}"
        else:
            line += (f", links {p['links']} of {p['allocated_links']}, R1 {p['R1']} "
                     f"vs U {p['U']}, r* {p['r_star_float']:.6f}")
        expected.append(line)
    if events != expected:
        raise Invalid("point inventory or values differ from run.log")


# ---------------------------------------------------------------- independent replay


def replay(scale: dict, n: int, seed: int, plan: dict) -> dict:
    """The record columns of one point from the generator and capacity_bound.counting_permutation only."""
    exp = expected_fields(scale, n, plan)
    row = {"gpus": scale["gpus"], "n": n, "seed": seed, **exp}
    e, d = scale["nics"], exp["d"]
    c = np.array([e // n + (i < e % n) for i in range(n)], dtype=np.int64)
    try:
        topo = shufflebox.generate(n, d, seed, **plan["wiring"])
    except ValueError as exc:
        row["wiring_error"] = "trunks_exceed_cports" if "exceed panel c-ports" in str(exc) else "value_error"
        row["status"] = "ineligible" if exp["reasons"] else "wiring_failed"
        return row
    plant, paths = topo.meta["plant"], topo.meta["paths"]
    ends = plant.rport_router[paths.fp // plant.lanes]
    link = paths.kind == shufflebox.LINK
    a = np.zeros((n, n), dtype=np.int64)
    np.add.at(a, (ends[link, 0], ends[link, 1]), 1)
    np.add.at(a, (ends[link, 1], ends[link, 0]), 1)
    degree = a.sum(axis=1)
    row |= {"boxes": int(plant.box_room.size), "links": int(link.sum()),
            "self_loops": int(np.sum(paths.kind == shufflebox.SELF_LOOP)),
            "too_long": int(np.sum(paths.kind == shufflebox.TOO_LONG)),
            "distinct_pairs": int(np.count_nonzero(np.triu(a))), "max_multiplicity": int(a.max()),
            "degree_min": int(degree.min()), "degree_max": int(degree.max()), "short_degree": int(np.sum(degree < c)),
            "a_sha": sha(a)}
    if exp["reasons"]:
        row["status"] = "ineligible"
        return row
    b = np.stack([np.minimum(a[s][:, None], a).sum(axis=0) for s in range(n)])
    sigma = cb.counting_permutation(a, b, c, np.random.default_rng([seed, *plan["counting_stream"]]))
    if sorted(sigma.tolist()) != list(range(n)) or any(int(sigma[i]) == i or c[sigma[i]] != c[i] for i in range(n)):
        raise Invalid(f"n {n} seed {seed}: counting permutation is not a within-class derangement")
    pair_a = [int(a[i, sigma[i]]) for i in range(n)]
    pair_b = [int(b[i, sigma[i]]) for i in range(n)]
    tiers = [tier(int(c[i]), pair_a[i], pair_b[i]) for i in range(n)]
    one, two, three = (sum(t[k] for t in tiers) for k in range(3))
    r1 = one + 2 * two + 3 * three
    if r1 != integer_max(a, b, c):
        raise Invalid(f"n {n} seed {seed}: counting permutation misses the integer maximum")
    units = int(a.sum())
    num, den = plan["overload"]
    g = g_fraction(Fraction(den, num), c, pair_a, pair_b)
    rs = r_star_bisect(c, pair_a, pair_b, units)
    row |= {"U": units, "R1": r1, "one": one, "two": two, "three": three,
            "direct_pairs": sum(x > 0 for x in pair_a), "g_lambda": g, "r_star": rs, "r_star_float": float(rs),
            "sigma_sha": sha(sigma), "status": "overloaded" if g > units else "not_excluded"}
    return row


def sha(values) -> str:
    return hashlib.sha256(np.ascontiguousarray(values, dtype="<i8").tobytes()).hexdigest()[:16]


def tier(x: int, a: int, b: int) -> tuple[int, int, int]:
    direct = min(x, a)
    via = min(x - direct, b)
    return direct, via, x - direct - via


def g_fraction(lam: Fraction, c, pair_a, pair_b) -> Fraction:
    total = Fraction(0)
    for ci, ai, bi in zip(c, pair_a, pair_b):
        x = lam * int(ci)
        direct = min(x, ai)
        via = min(x - direct, bi)
        total += direct + 2 * via + 3 * (x - direct - via)
    return total


def r_star_bisect(c, pair_a, pair_b, units: int) -> Fraction:
    """1/lam* with g(lam*) = units: bisect the knots of g, interpolate on the bracketing segment, check exactly."""
    knots = sorted({Fraction(0)} | {Fraction(ai, int(ci)) for ci, ai in zip(c, pair_a)}
                   | {Fraction(ai + bi, int(ci)) for ci, ai, bi in zip(c, pair_a, pair_b)})
    knots.append(knots[-1] + Fraction(units, int(sum(int(x) for x in c))) + 1)  # g >= lam E > units there
    lo, hi = 0, len(knots) - 1  # g(knots[lo]) <= units < g(knots[hi])
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if g_fraction(knots[mid], c, pair_a, pair_b) <= units:
            lo = mid
        else:
            hi = mid
    glo, ghi = g_fraction(knots[lo], c, pair_a, pair_b), g_fraction(knots[hi], c, pair_a, pair_b)
    if not glo <= units < ghi:
        raise Invalid("no segment brackets U")
    lam = knots[lo] + (units - glo) * (knots[hi] - knots[lo]) / (ghi - glo)  # g is linear between knots
    if g_fraction(lam, c, pair_a, pair_b) != units:
        raise Invalid("g(1/r*) is not U")
    return 1 / lam


def integer_max(a: np.ndarray, b: np.ndarray, c: np.ndarray) -> int:
    total = 0
    for value in np.unique(c):
        nodes = np.flatnonzero(c == value)
        x = int(value)
        sub_a, sub_b = a[np.ix_(nodes, nodes)], b[np.ix_(nodes, nodes)]
        direct = np.minimum(x, sub_a)
        via = np.minimum(x - direct, sub_b)
        w = direct + 2 * via + 3 * (x - direct - via)
        cost = (w.max() - w).astype(np.float64)
        np.fill_diagonal(cost, np.inf)
        rows, cols = linear_sum_assignment(cost)
        total += int(w[rows, cols].sum())
    return total


def spot_points(summaries: dict, plan: dict) -> list[tuple[dict, int, int]]:
    """Per scale: the range start, the U8 size, the first not excluded n and the largest n below it."""
    u8 = {2560: 147, 10240: 291}
    out = []
    for scale in plan["scales"]:
        s = summaries[scale["gpus"]]
        ns = {scale["n"][0], u8.get(scale["nics"], scale["n"][0])}
        if s["first_not_excluded"] is not None:
            ns |= {s["first_not_excluded"], max(scale["n"][0], s["first_not_excluded"] - 1)}
        out += [(scale, n, 1) for n in sorted(ns)]
    return out


def compare(row: dict, mine: dict) -> list[str]:
    return [k for k in COLUMNS if k in mine and row[k] != mine[k]] + \
           [k for k in COLUMNS if k not in mine and row[k] is not None]


def replay_rows(rows: list[dict], targets, plan: dict) -> int:
    index = {(r["gpus"], r["n"], r["seed"]): r for r in rows}
    for scale, n, seed in targets:
        bad = compare(index[(scale["gpus"], n, seed)], replay(scale, n, seed, plan))
        if bad:
            raise Invalid(f"{scale['gpus']} n {n} seed {seed}: replay differs in {bad}")
    return len(targets)


# ---------------------------------------------------------------- gate rows


def check(gate, newest_result, notes):
    try:
        record = newest_result(NAME)
        configured = yaml.safe_load((ROOT / "experiments" / f"{NAME}.yaml").read_text())
    except (OSError, ValueError, yaml.YAMLError) as error:
        gate(UNIT, "registered physical screen", False, str(error), NAME)
        return
    valid = bool(record and configured == PLAN)
    gate(UNIT, "registered physical screen", valid, "present" if valid else "missing or changed", NAME)
    if not valid:
        return
    try:
        checked = audit(record, PLAN)
        physical_archive.check_path(ROOT / "results", NAME, record)
        archive(record, checked["rows"])
        replayed = replay_rows(checked["rows"], spot_points(checked["summaries"], PLAN), PLAN)
    except (Invalid, KeyError, TypeError, ValueError, IndexError, AttributeError, OSError, OverflowError) as error:
        gate(UNIT, "record, identities and spot replay", False, str(error), "clean run, exact rows, replay equal")
        return
    gate(UNIT, "record, identities and spot replay", True,
         f"{len(checked['rows'])} points, {replayed} replayed", "clean run, exact rows, replay equal")
    for gpus, s in checked["summaries"].items():
        gate(UNIT, f"{gpus} GPUs first n not excluded", s["first_not_excluded"] is not None,
             f"{s['first_not_excluded']}, excluded above it {s['excluded_above_first']}, n status {s['n_status']}",
             "reported, necessary condition only")
    notes.append(f"{UNIT} screens one counting permutation per seed with a necessary condition. A not excluded n "
                 "is not shown to be 1:1; deeper replay: python scripts/gate_units/p3u20b.py --replay.")


def main(argv) -> int:
    path = max((ROOT / "results" / NAME).glob("*/result.json"))
    record = json.loads(path.read_text())
    physical_archive.check_path(ROOT / "results", NAME, record)
    checked = audit(record, PLAN)
    archive(record, checked["rows"])
    targets = spot_points(checked["summaries"], PLAN)
    if "--replay" in argv:
        targets = [(s, n, seed) for s in PLAN["scales"] for n in range(s["n"][0], s["n"][1] + 1)
                   for seed in PLAN["seeds"]]
    count = replay_rows(checked["rows"], targets, PLAN)
    print(path)
    print(f"{len(checked['rows'])} points audited, {count} replayed")
    for gpus, s in checked["summaries"].items():
        print(gpus, json.dumps(s))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
