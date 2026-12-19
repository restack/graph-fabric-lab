"""Pin the original validation failure separately from the expanded sample."""

import csv
import hashlib
import json
from collections import Counter
from fractions import Fraction
from pathlib import Path

import pytest

from rnglab.experiments import adversarial_audit as aa

ROOT = Path(__file__).resolve().parents[1]


def read(name):
    files = sorted((ROOT / "results" / f"p3u20-{name}").glob("*/result.json"))
    if not files:
        pytest.skip(f"missing P3-U20 {name}")
    return json.loads(files[-1].read_text())


@pytest.fixture(scope="module")
def studies():
    return read("physical-crossover"), read("expanded-sample")


def rows(record):
    return [r for case in record["result"]["cases"]
            for b in [*case["attempts"], case["holdout"]] for r in b.get("records", [])]


def test_c_is_preserved(studies):
    c, _ = studies
    small, large = c["result"]["cases"]
    assert (small["selected"], large["selected"]) == (160, 299)
    assert (small["holdout"]["verdict"], large["holdout"]["verdict"]) == ("pass_sample", "proven_fail")
    failed = [r for r in large["holdout"]["records"] if r["verdict"] == "proven_overload"]
    assert {(r["seed"], r["kind"], r["index"]) for r in failed} == {
        (s, "counting", i) for s in (5, 6) for i in range(3)}
    assert Counter(r["verdict"] for r in rows(c)) == {"pass": 54, "proven_overload": 21}
    assert [b["n"] for b in large["attempts"] if b["verdict"] == "proven_fail"] == list(range(294, 299))


def test_expansion_uses_a_disjoint_final_set(studies):
    c, d = studies
    assert c["config"]["seeds"] == list(range(1, 7))
    assert d["config"]["search_seeds"] == list(range(1, 13))
    assert d["config"]["holdout_seeds"] == list(range(13, 19))
    for original, sample in zip(c["result"]["cases"], d["result"]["cases"], strict=True):
        # Every size skipped at the bottom of D's range was previously
        # eliminated, either in C's sizing or on seeds now used for sizing.
        first = sample["case"]["first_n"]
        assert original["case"] == {k: v for k, v in sample["case"].items() if k != "first_n"}
        assert first == original["selected"] + (original["holdout"]["verdict"] == "proven_fail")
        for batch, seeds in ((sample["attempts"][-1], range(1, 13)), (sample["holdout"], range(13, 19))):
            assert Counter(r["seed"] for r in batch["records"]) == {s: 5 for s in seeds}
            assert len({(r["fabric_sha256"], r["traffic_sha"]) for r in batch["records"]}) == 5*len(seeds)


def test_thirty_repeated_flows_are_the_same(studies):
    c, d = studies

    def by_input(data):
        return {(r["fabric_sha256"], r["traffic_sha"]):
                (r["r_feasible"], r["r_split"], r["ecmp_r"], r.get("upper")) for r in rows(data)}
    original, expanded = by_input(c), by_input(d)
    shared = original.keys() & expanded.keys()
    assert len(original) == 75 and len(shared) == 30
    assert all(original[k] == expanded[k] for k in shared)


def test_expanded_result(studies):
    _, d = studies
    small, large = d["result"]["cases"]
    assert (small["selected"], large["selected"]) == (160, 300)
    assert (small["cost"]["switches"], large["cost"]["switches"]) == (1280, 2400)
    assert (small["cost"]["clos_fabric_links"], large["cost"]["clos_fabric_links"]) == (40960, 163840)
    assert len(rows(d)) == 180
    assert all(r["status"] == "Optimal" and r["verdict"] == "pass" for r in rows(d))
    assert max(Fraction(r["upper"]["num"], r["upper"]["den"]) for r in rows(d)) <= 1


def test_partial_log_is_reproduced_without_inflating_the_count(studies):
    _, d = studies
    folder = ROOT / "results" / d["experiment"]
    interrupted = folder / "20261219T031332Z-413d5fe"
    completed = folder / d["run"]

    def observations(path):
        # Remove only the log timestamp and elapsed seconds.
        return [line.split(" INFO ")[1].rsplit(" ", 1)[0]
                for line in (path / "run.log").read_text().splitlines() if " feasible=" in line]
    assert (completed / "config.yaml").read_bytes() == (interrupted / "config.yaml").read_bytes()
    assert not (interrupted / "result.json").exists()
    old = observations(interrupted)
    assert len(old) == 168
    assert old == observations(completed)[:len(old)]

def test_a_and_b_reproduce_the_same_six_physical_witnesses(studies):
    a = read("baseline")["result"]
    b = read("screen")["result"]
    c, _ = studies
    table = csv.DictReader(b["points"], fieldnames=b["columns"], delimiter="\t")
    screen = {(int(r["gpus"]), int(r["n"]), int(r["seed"])): r for r in table}
    plants = {(f["gpus"], f["seed"]): f["plant"] for f in a["fabrics"]}
    cases = {x["case"]["gpus"]: x for x in c["result"]["cases"]}
    tested = set()
    for w in a["witnesses"]:
        if w["role"] == "template":
            continue  # This 48-lane superset is deliberately outside the scan.
        gpus, n, seed = w["gpus"], w["n"], w["seed"]
        key = (gpus, n, seed)
        r, p = screen[key], plants[gpus, seed]
        assert r["status"] == "overloaded"
        assert int(r["d"]) == w["d"] == p["d"]
        assert int(r["U"]) == w["units"] == p["arc_units"]
        assert int(r["links"]) == p["links"]
        assert int(r["distinct_pairs"]) == p["distinct_pairs"]
        assert int(r["R1"]) == w["required_at_r1"]
        assert Fraction(r["r_star"]) == Fraction(w["num"], w["den"])
        sigma = aa.unpack(w["sigma"], "<u2").astype("<i8")
        assert hashlib.sha256(sigma.tobytes()).hexdigest()[:16] == r["sigma_sha"]
        entry = next(t for t in cases[gpus]["attempts"] if t["n"] == n)
        assert entry["verdict"] == "capacity"
        bound = entry["bound"]
        if bound["seed"] == seed:
            assert bound["traffic_sha"] == w["traffic_sha"]
            assert Fraction(bound["needed"], bound["scale"]) == Fraction(r["g_lambda"])
        tested.add(key)
    assert tested == {(g, n, s) for g, n in [(20480, 147), (81920, 291)] for s in range(1, 4)}
