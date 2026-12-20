"""P3-U20 G/H boundary evidence: undecided solver stops, dual bounds on passes above one, fail-closed checks.

The small fabrics have 16 ToRs. Outcomes such as "Unknown" are injected around the real HiGHS solve in
this process (thread pools), so every flow and price certificate the gate replays is genuine. The design
512 GPUs / 16 ports / 16 ToRs (4 NICs, 12 fabric links per ToR) gives, at the registered 1.0001, certified
overloads, exact passes within one, and passes at r* = 1 whose integer flow stays at 1 + 2^-24 with a dual
just below one (undecided at one). Tiny integer fabrics cannot put r* in (1, 1.0001], so one record widens
the tolerance to 0.5 in the experiment, the E2 search and the gate together, to exercise passes certified
above one. An additional replay uses the exact prices and flows of the real 300-ToR F and F2 cases
at the original threshold.
"""

import copy
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from fractions import Fraction
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import numpy as np
import pytest
import yaml

from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import fixed_confirmation as fixed
from rnglab.experiments import physical_breakout as h
from rnglab.experiments import physical_crossover as pc
from rnglab.experiments import shared_links as sl

ROOT = Path(__file__).resolve().parents[1]
G_CASE = dict(gpus=512, ports=16, u8_tors=16, n=16, d=12, stages=["historical", "holdout"])
WIDE = Fraction(3, 2)  # the widened tolerance 0.5 as the gate's limit
REAL_SOLVE = aa.solve


@pytest.fixture(scope="module")
def gate():
    spec = spec_from_file_location("p3u20_boundary_gate", ROOT / "scripts/gate_units/p3u20.py")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Capture:
    def __init__(self):
        self.lines = []

    def info(self, template, *args):
        self.lines.append(template % args)


def g_config(tolerance=1e-4):
    cfg = yaml.safe_load((ROOT / "experiments/p3u20-fixed-confirmation.yaml").read_text())
    cfg.update(historical_seeds=[1], holdout_seeds=[2, 3], seeds=[1, 2, 3], workers=2, pass_tolerance=tolerance)
    cfg["plant"]["rooms"] = 2
    cfg["stress"]["rounds"] = 2
    cfg["cases"] = [dict(G_CASE)]
    return cfg


def g_cand():
    return pc.candidate(G_CASE, G_CASE["n"])


def demand_sha(cand, cfg, seed, kind, index):
    """The traffic hash of one draw on its plant, the reassigned draw included."""
    graph, _, a, via, _ = pc.fabric(cand, seed, cfg)
    if kind == "reassigned":
        starts = [aa.sigma_of(pc.matrix(graph, a, via, seed, "counting", k)) for k in range(3)]
        tr = pc.full_permutation(graph, sl.stress(graph, a, via, starts, seed, cfg["stress"])["sigma"])
    else:
        tr = pc.matrix(graph, a, via, seed, kind, index)
    return aa.traffic_sha(tr, graph.capacity)


def injecting(rules):
    """aa.solve that reports chosen inputs, keyed by (seed, traffic hash), as stopped HiGHS runs."""
    def solve(topo, route, tr, **options):
        result, x, c, index, duals, info = REAL_SOLVE(topo, route, tr, **options)
        rule = rules.get((topo.meta["seed"], aa.traffic_sha(tr, topo.capacity)))
        if rule is not None:
            result = replace(result, status=rule.get("status", "Unknown"))
            if rule.get("no_values"):
                info = {**info, "value_valid": False}
            if rule.get("no_duals"):
                duals = duals[:0]
        return result, x, c, index, duals, info
    return solve


def run_g(cfg):
    capture = Capture()
    with ThreadPoolExecutor(cfg["workers"]) as pool:
        batches = [fixed.evaluate(pool, cfg, *batch, capture) for batch in fixed.design(cfg)]
    return {"result": {"batches": batches}}, capture.lines


def rows_of(record):
    return [r for b in record["result"]["batches"] for block in b["blocks"] for r in block["records"]]


def find(record, seed, kind, index):
    return next(r for r in rows_of(record) if (r["seed"], r["kind"], r["index"]) == (seed, kind, index))


def exact(bound):
    return Fraction(bound["num"], bound["den"])


def evidence_of(rows):
    """Expected strict pass classes from the stored rows alone."""
    out = {"within": 0, "above": 0, "undecided": 0}
    for r in rows:
        if r["verdict"] != "pass":
            continue
        if exact(r["upper"]) <= 1:
            out["within"] += 1
        elif "lower" in r and exact(r["lower"]) > 1:
            out["above"] += 1
        else:
            out["undecided"] += 1
    return out


def noted(note, label):
    """The count before a label in a gate finding, e.g. '3 within one'."""
    return int(note.split(" " + label)[0].rsplit(" ", 1)[-1])


@pytest.fixture(scope="module")
def g_real():
    """Registered tolerance with four injected HiGHS stops: two proven, two unresolved."""
    cfg, cand = g_config(), g_cand()
    rules = {(1, demand_sha(cand, cfg, 1, "reassigned", 0)): {},
             (1, demand_sha(cand, cfg, 1, "search", 1)): {"no_values": True},
             (2, demand_sha(cand, cfg, 2, "search", 1)): {"no_duals": True},
             (1, demand_sha(cand, cfg, 1, "counting", 2)): {"status": "Iteration limit reached"}}
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(aa, "solve", injecting(rules))
        record, lines = run_g(cfg)
    return cfg, record, lines


@pytest.fixture(scope="module")
def g_wide():
    """Tolerance 0.5 everywhere, so passes between one and 1.5 occur on the same tiny fabrics."""
    cfg = g_config(tolerance=0.5)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(sl, "LIMIT", WIDE)
        record, lines = run_g(cfg)
    return cfg, record, lines


def validate(gate, monkeypatch, name, cfg, record, lines, *, wide=False, source=None):
    monkeypatch.setattr(gate, "provenance", lambda *_: (cfg, lines))
    if wide:
        monkeypatch.setattr(gate, "LIMIT", WIDE)
        monkeypatch.setattr(sl, "LIMIT", WIDE)
    if source is not None:
        monkeypatch.setattr(gate.follow, "_read", lambda _: source)
    return gate.validate(record, name)


# ----- the experiment side -----

def test_registered_record_keeps_every_class(g_real):
    _, record, _ = g_real
    got = {(r["seed"], r["kind"], r["index"]): (r["status"], r["verdict"], "lower" in r, "upper" in r,
                                                r["r_split"] is None) for r in rows_of(record)}
    assert got[1, "reassigned", 0] == ("Unknown", "proven_overload", True, False, False)
    # On seed 1 the E2 search keeps counting draw 0, so the same demand is solved twice and stopped twice.
    assert find(record, 1, "reassigned", 0)["traffic_sha"] == find(record, 1, "counting", 0)["traffic_sha"]
    assert got[1, "counting", 0] == got[1, "reassigned", 0]
    assert got[1, "search", 1] == ("Unknown", "unresolved", True, False, True)
    assert got[2, "search", 1] == ("Unknown", "unresolved", False, False, False)
    assert got[1, "counting", 2] == ("Iteration limit reached", "proven_overload", True, False, False)
    for r in rows_of(record):
        if r["verdict"] == "pass":  # a dual only where the exact flow stays above one
            assert ("lower" in r) == (exact(r["upper"]) > 1)
    assert [b["summary"]["counts"] for b in record["result"]["batches"]] == [
        {"pass": 1, "proven_overload": 4, "unresolved": 1}, {"pass": 10, "proven_overload": 1, "unresolved": 1}]
    assert evidence_of(rows_of(record)) == {"within": 4, "above": 0, "undecided": 7}


def test_strict_pass_above_one_keeps_its_dual(g_wide):
    _, record, _ = g_wide
    above = [r for r in rows_of(record) if r["verdict"] == "pass" and exact(r["upper"]) > 1]
    assert above and all(r["verdict"] == "pass" for r in rows_of(record))
    for r in above:
        assert exact(r["lower"]) <= exact(r["upper"]) <= WIDE and float(exact(r["lower"])) <= r["r_split"] + 1e-9
    assert evidence_of(rows_of(record)) == {"within": 6, "above": 5, "undecided": 7}


def test_non_strict_configs_store_no_dual_on_a_pass():
    cfg = g_config(tolerance=0.5)
    del cfg["strict_witness"]
    _, row = pc.solve(g_cand(), cfg, 1, "counting", 0)
    assert row["verdict"] == "pass" and exact(row["upper"]) > 1 and "lower" not in row


# ----- the gate on low-level rows -----

def check(gate, row, cfg, *, strict=True, allow_unproven=True):
    graph, route, a, via, plant = pc.fabric(g_cand(), row["seed"], cfg)
    tr = pc.matrix(graph, a, via, row["seed"], row["kind"], row["index"])
    return gate.check_lp(row, graph, route, tr, plant, allow_unproven=allow_unproven, strict=strict)


def test_strict_evidence_classes(gate, g_real, g_wide, monkeypatch):
    cfg, record, _ = g_real
    assert check(gate, find(record, 1, "search", 1), cfg) == "unresolved"
    assert check(gate, find(record, 2, "search", 1), cfg) == "unresolved"
    assert check(gate, find(record, 1, "counting", 2), cfg) == "proven_overload"
    assert check(gate, find(record, 1, "counting", 0), cfg) == "proven_overload"  # stopped, as its duplicate
    assert check(gate, find(record, 1, "counting", 1), cfg) == "proven_overload"  # optimal
    assert check(gate, find(record, 1, "search", 0), cfg) == "pass_within_one"
    assert check(gate, find(record, 1, "search", 0), cfg, strict=False) == "pass"
    assert check(gate, find(record, 3, "counting", 0), cfg) == "pass_undecided_at_one"
    wide_cfg, wide, _ = g_wide
    monkeypatch.setattr(gate, "LIMIT", WIDE)
    row = find(wide, 1, "counting", 0)
    assert check(gate, row, wide_cfg) == "pass_above_one"
    old = {k: v for k, v in row.items() if k != "lower"}  # a G/H record written before this change
    assert check(gate, old, wide_cfg) == "pass_undecided_at_one"


def broken(row, change):
    row = copy.deepcopy(row)
    change(row)
    return row


@pytest.mark.parametrize("draw, change, message", [
    # undecided stops: only the documented statuses, no pass, no flow, the class their proof gives
    ((2, "search", 1), lambda r: r.update(status="Time limit reached"), "LP status"),
    ((2, "search", 1), lambda r: r.update(status="Infeasible"), "LP status"),
    ((2, "search", 1), lambda r: r.update(status="Solve error"), "LP status"),
    ((2, "search", 1), lambda r: r.update(status="unknown"), "LP status"),
    ((2, "search", 1), lambda r: r.update(status=None), "LP status"),
    ((2, "search", 1), lambda r: r.update(verify_ok=False), "LP status"),
    ((2, "search", 1), lambda r: r.update(verdict="pass"), "undecided LP classification"),
    ((2, "search", 1), lambda r: r.update(verdict="fail_unproven"), "undecided LP classification"),
    ((2, "search", 1), lambda r: r.update(r_split=float("nan")), "non-finite"),
    ((2, "search", 1), lambda r: r.update(r_split="1.0"), "non-finite"),
    ((2, "search", 1), lambda r: r.update(r_feasible=0.0), "non-finite"),
    ((2, "search", 1), lambda r: r.update(traffic_sha="0" * 12), "LP input"),
    ((1, "search", 1), lambda r: r.update(verdict="proven_overload"), "undecided LP classification"),
    ((1, "search", 1), lambda r: r["lower"].update(num=r["lower"]["num"] + 1), "dual overload proof"),
    ((1, "counting", 2), lambda r: r.update(verdict="unresolved"), "undecided LP classification"),
    ((1, "counting", 2), lambda r: r["lower"].update(num=r["lower"]["num"] + 1), "dual overload proof"),
    ((1, "counting", 2), lambda r: r.update(upper={"num": 1, "den": 1, "flow": "", "scale": 4096}),
     "without an optimal LP"),
    ((1, "counting", 2), lambda r: r.update(r_split=1.0), "dual overload proof"),
    # optimal rows keep their fail-closed rules
    ((1, "search", 0), lambda r: r.update(r_split=None), "non-finite"),
    ((1, "search", 0), lambda r: r.update(verdict="proven_overload"), "pass classification"),
    ((1, "search", 0), lambda r: r["upper"].update(num=r["upper"]["num"] + 1), "exact feasible flow"),
    ((1, "counting", 1), lambda r: r.update(verdict="unresolved"), "uncertified rejection"),
    ((3, "counting", 0), lambda r: r["lower"].update(den=r["lower"]["den"] + 1), "dual overload proof"),
    ((3, "counting", 0), lambda r: r.update(verdict="unresolved"), "pass classification"),
])
def test_forged_or_malformed_rows_fail(gate, g_real, draw, change, message):
    cfg, record, _ = g_real
    with pytest.raises(ValueError, match=message):
        check(gate, broken(find(record, *draw), change), cfg)


def test_undecided_rows_stay_invalid_outside_g_and_h(gate, g_real):
    cfg, record, _ = g_real
    for draw in ((2, "search", 1), (1, "counting", 2)):
        with pytest.raises(ValueError, match="LP status"):
            check(gate, find(record, *draw), cfg, strict=False)
    with pytest.raises(ValueError, match="without an optimal LP"):
        check(gate, find(record, 2, "search", 1), cfg, allow_unproven=False)
    with pytest.raises(ValueError, match="pass classification"):  # C-F2 passes still take no dual
        check(gate, find(record, 3, "counting", 0), cfg, strict=False)


def test_dual_on_a_pass_must_hold_against_the_same_evidence(gate, g_real, g_wide, monkeypatch):
    real_cfg, real, _ = g_real
    cfg, record, _ = g_wide
    monkeypatch.setattr(gate, "LIMIT", WIDE)
    row = find(record, 1, "counting", 0)
    within = find(real, 1, "search", 0)
    with pytest.raises(ValueError, match="dual bound on a pass within one"):
        check(gate, dict(within, lower=row["lower"]), real_cfg)
    with pytest.raises(ValueError, match="dual overload proof"):  # price replay
        check(gate, broken(row, lambda r: r["lower"].update(den=r["lower"]["den"] - 1)), cfg)
    with pytest.raises(ValueError, match="dual overload proof"):  # weak duality against the replayed split
        check(gate, dict(row, r_split=float(exact(row["lower"])) - 1e-6), cfg)
    with pytest.raises(ValueError, match="dual overload proof"):  # another input's prices on this input
        check(gate, dict(row, lower=find(record, 1, "counting", 1)["lower"]), cfg)
    # A dual above the exact flow can only come from inconsistent evidence; the gate compares exactly.
    # Simulate it with a price checker returning a bound just above the flow, and a split above both.
    bound = Fraction(exact(row["upper"]).numerator * 10**6 + 1, exact(row["upper"]).denominator * 10**6)
    inflated = dict(row["lower"], num=bound.numerator, den=bound.denominator, r_lb=float(bound))
    monkeypatch.setattr(gate.pw, "check_prices", lambda *_: {k: inflated[k] for k in ("num", "den", "r_lb")})
    with pytest.raises(ValueError, match="dual bound above the exact flow"):
        check(gate, dict(row, lower=inflated, r_split=float(bound) + 1e-6), cfg)


# ----- realistic records through the gate: draws, trials, summaries, logs and findings -----

def test_g_record_with_undecided_stops_passes_the_gate(gate, g_real, monkeypatch):
    cfg, record, lines = g_real
    count, notes = validate(gate, monkeypatch, gate.FIXED, cfg, record, lines)
    assert count == 18 and len(notes) == 2
    assert str(record["result"]["batches"][0]["summary"]["counts"]) in notes[0]
    assert "exact evidence: 1 within one, 0 certified above one within tolerance, 0 undecided at one" in notes[0]
    assert "exact evidence: 3 within one, 0 certified above one within tolerance, 7 undecided at one" in notes[1]


def test_g_record_above_one_is_reported_not_reclassified(gate, g_wide, monkeypatch):
    cfg, record, lines = g_wide
    _, notes = validate(gate, monkeypatch, gate.FIXED, cfg, record, lines, wide=True)
    assert [b["summary"]["counts"] for b in record["result"]["batches"]] == [{"pass": 6}, {"pass": 12}]
    assert [sum(noted(n, label) for n in notes) for label in ("within one", "certified", "undecided")] == [6, 5, 7]
    # A record written before this change (no dual on such passes) stays valid and counts as undecided.
    old = copy.deepcopy(record)
    for r in rows_of(old):
        r.pop("lower", None)
    _, notes = validate(gate, monkeypatch, gate.FIXED, cfg, old, lines, wide=True)
    assert [sum(noted(n, label) for n in notes) for label in ("within one", "certified", "undecided")] == [6, 0, 12]


@pytest.mark.parametrize("damage", ["pass_flag", "status", "timeout", "proof", "lower", "flow", "log",
                                    "summary", "reassigned_flow", "stress", "undecided_dual", "within_one_dual"])
def test_damaged_g_records_fail(gate, g_real, g_wide, monkeypatch, damage):
    wide = damage == "within_one_dual"
    cfg, record, lines = copy.deepcopy(g_wide if wide else g_real)
    rows = {(r["seed"], r["kind"], r["index"]): r for r in rows_of(record)}
    if damage == "pass_flag":
        rows[2, "search", 1]["verdict"] = "pass"
    elif damage == "status":
        rows[1, "search", 1]["status"] = "Infeasible"
    elif damage == "timeout":
        rows[2, "search", 1]["status"] = "Time limit reached"
    elif damage == "proof":
        rows[1, "reassigned", 0]["lower"]["prices"] = rows[2, "counting", 1]["lower"]["prices"]
    elif damage == "lower":
        rows[1, "counting", 2].pop("lower")
    elif damage == "flow":
        rows[1, "search", 0]["upper"]["den"] += 1
    elif damage == "log":
        at = next(i for i, line in enumerate(lines) if "seed=1 counting[1]" in line)
        lines[at] = lines[at].replace("Optimal proven_overload", "Unknown proven_overload")
    elif damage == "summary":
        record["result"]["batches"][0]["summary"]["counts"]["unresolved"] += 1
    elif damage == "reassigned_flow":
        rows[1, "reassigned", 0]["upper"] = copy.deepcopy(rows[1, "search", 0]["upper"])
    elif damage == "stress":
        record["result"]["batches"][0]["blocks"][0]["stress"]["num"] += 1
    elif damage == "undecided_dual":
        rows[3, "counting", 0]["lower"] = copy.deepcopy(rows[3, "counting", 1]["lower"])
    else:
        rows[1, "search", 0]["lower"] = copy.deepcopy(rows[1, "counting", 0]["lower"])
    with pytest.raises(ValueError):
        validate(gate, monkeypatch, gate.FIXED, cfg, record, lines, wide=wide)


# ----- H with controls -----

def h_plan():
    plan = yaml.safe_load((ROOT / "experiments/p3u20-breakout.yaml").read_text())
    plan.update(historical_seeds=[1], holdout_seeds=[2], seeds=[1, 2], workers=1)
    plan["plant"]["rooms"] = 2
    plan["stress"]["rounds"] = 2
    plan["cases"] = [dict(gpus=128, ports=8, u8_tors=16, n=16, fabric_ports=7)]
    return plan


def h_source(plan):
    """A tiny stand-in for the pinned A record: five U8 draws and two witnesses on seed 1."""
    des = dict(gpus=128, ports=8, n=16, d=7, c_lo=1, c_hi=1, count_hi=0, p=3, h=4)
    graph, _, a, via = h.baseline.logical(des, 1)
    lps = []
    for kind in ("counting", "search"):
        for i in plan["draws"][kind]:
            tr = pc.matrix(graph, a, via, 1, kind, i)
            lps.append(dict(group="replay", gpus=128, seed=1, kind=kind, index=i,
                            traffic_sha=aa.traffic_sha(tr, graph.capacity)))
    witnesses = []
    for k, role in enumerate(["plant", "template"], 1):
        sigma = np.roll(np.arange(16), k)
        sha = aa.traffic_sha(pc.full_permutation(graph, sigma), graph.capacity)
        witnesses.append(dict(gpus=128, seed=1, sigma=aa.pack(sigma, aa.SIGMA_DTYPE), role=role, traffic_sha=sha))
    return dict(kind="physical_baseline", seeds=[1], config=dict(wiring=copy.deepcopy(plan["plant"])),
                result=dict(designs=[des], lps=lps, witnesses=witnesses))


@pytest.fixture(scope="module")
def h_real():
    """H in threads, as physical_breakout.run does in processes, with a stopped control and a stopped trial."""
    plan, capture = h_plan(), Capture()
    source = h_source(plan)
    case = plan["cases"][0]
    old = h.history(plan, source, case)
    ports, lanes = h.candidates(case, plan["units"])
    graph, _, _, _, _ = pc.fabric(lanes, 1, plan)
    control = pc.full_permutation(graph, old[1]["u8_counting", 1][0])
    rules = {(1, aa.traffic_sha(control, graph.capacity)): {"no_values": True, "no_duals": True},
             (2, demand_sha(lanes, plan, 2, "reassigned", 0)): {}}
    batches = []
    with pytest.MonkeyPatch.context() as patch, ThreadPoolExecutor(plan["workers"]) as pool:
        patch.setattr(aa, "solve", injecting(rules))
        for stage in ("historical", "holdout"):
            batch = fixed.evaluate(pool, plan, case, lanes, stage, capture)
            batch["cost"] = h.cost(case, ports, lanes)
            if stage == "historical":
                h.controls(pool, plan, batch, old, capture)
            batches.append(batch)
    return plan, source, {"result": {"batches": batches}}, capture.lines


def test_h_record_with_stopped_control_and_trial_passes(gate, h_real, monkeypatch):
    plan, source, record, lines = h_real
    old, new = record["result"]["batches"]
    stopped = [r for r in old["controls"] if r["status"] == "Unknown"]
    assert [(r["kind"], r["index"], r["verdict"], r["r_split"], "lower" in r) for r in stopped] == [
        ("u8_counting", 1, "unresolved", None, False)]
    trial = new["blocks"][0]["records"][-1]
    assert (trial["kind"], trial["status"], trial["verdict"]) == ("reassigned", "Unknown", "unresolved")
    count, notes = validate(gate, monkeypatch, gate.BREAKOUT, plan, record, lines, source=source)
    assert count == 17 and len(notes) == 3
    assert "{'pass': 4, 'unresolved': 1}" in notes[1] and "exact evidence: 4 within one" in notes[1]
    assert "'unresolved': 1" in notes[2]


@pytest.mark.parametrize("damage", ["control_pass", "control_status", "control_flow", "trial_pass",
                                    "control_summary", "log"])
def test_damaged_h_records_fail(gate, h_real, monkeypatch, damage):
    plan, source, record, lines = copy.deepcopy(h_real)
    old, new = record["result"]["batches"]
    stopped = next(r for r in old["controls"] if r["status"] == "Unknown")
    if damage == "control_pass":
        stopped["verdict"] = "pass"
    elif damage == "control_status":
        stopped["status"] = "Time limit reached"
    elif damage == "control_flow":
        stopped["upper"] = copy.deepcopy(next(r for r in old["controls"] if "upper" in r)["upper"])
    elif damage == "trial_pass":
        new["blocks"][0]["records"][-1]["verdict"] = "pass"
    elif damage == "control_summary":
        old["control_summary"]["counts"] = {"pass": 5}
    else:
        lines[-1] = lines[-1].replace("unresolved", "pass")
    with pytest.raises(ValueError):
        validate(gate, monkeypatch, gate.BREAKOUT, plan, record, lines, source=source)


def test_real_seed_18_bracket_is_decisive_only_when_the_dual_is_present(gate):
    """Test the G/H evidence rule with real certificates at the original 1.0001."""
    tight = json.loads((ROOT / "results/p3u20-reassigned-tight/20261219T035304Z-bc57a51/result.json").read_bytes())
    cfg = tight["config"]
    prior = gate.follow._read(cfg["refine"])["result"]["cases"][1]
    original = {r["seed"]: r for r in prior["records"]}
    case, = cfg["cases"]
    cand = pc.candidate(case, case["n"])
    candidates = gate.follow.inventory(cfg)
    assert gate.LIMIT == 1 + Fraction(str(cfg["pass_tolerance"])) == Fraction(10001, 10000)
    for row in tight["result"]["cases"][0]["records"]:
        seed = row["seed"]
        before = original[seed]
        assert (row["fabric_sha256"], row["traffic_sha"]) == (before["fabric_sha256"], before["traffic_sha"])
        g, route, _, _, plant = pc.fabric(cand, seed, cfg)
        sigma = candidates[case["gpus"], seed]["sigma"]
        tr = pc.full_permutation(g, sigma)
        outcome = gate.check_lp(row, g, route, tr, plant, strict=True)
        if seed == 7:
            assert outcome == "pass_within_one"
        else:
            assert seed == 18 and outcome == "pass_undecided_at_one"
            both = dict(row, lower=before["lower"])
            assert gate.check_lp(both, g, route, tr, plant, strict=True) == "pass_above_one"
