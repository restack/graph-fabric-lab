"""P3-U20 B gate unit: a genuine synthetic record passes, each tampering or malformed field is refused.

The synthetic record comes from physical_screen.run on a small scale with every status. The gate audits
it against that small plan, so the tests need neither the registered run nor its runtime.
"""

import copy
import importlib.util
import json
import logging
from pathlib import Path

import pytest
import yaml

from rnglab.experiments import physical_screen as ps

ROOT = Path(__file__).resolve().parents[1]
MINI = {"experiment": "mini", "kind": "physical_screen", "seeds": [1, 2],
        "scales": [{"gpus": 6144, "nics": 768, "ports": 32, "n": [48, 121], "clos_ideal": 120, "clos_wired": 122}],
        "rails": 8, "group": 4,
        "wiring": {"rooms": 10, "alpha": 1.0, "spare": 0.0, "wiring": "xor", "max_connectors": 7,
                   "keep_parallel": True},
        "counting_stream": [73, 0], "overload": [10001, 10000]}


@pytest.fixture(scope="module")
def gate():
    spec = importlib.util.spec_from_file_location("p3u20b_gate", ROOT / "scripts" / "gate_units" / "p3u20b.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def genuine():
    result = json.loads(json.dumps(ps.run(MINI, logging.getLogger("test_p3u20b_gate"))))
    record = {"experiment": "mini", "kind": "physical_screen", "seeds": MINI["seeds"], "config": MINI,
              "result": result}
    return record, {768: result["scales"][0]["clos"]}


def audit(gate, record, clos):
    return gate.audit(record, MINI, clos)


def index(record, n, seed, status=None):
    for k, line in enumerate(record["result"]["points"]):
        cells = line.split("\t")
        if int(cells[3]) == n and int(cells[4]) == seed and (status is None or cells[11] == status):
            return k
    raise LookupError


def first(record, status):
    for k, line in enumerate(record["result"]["points"]):
        if line.split("\t")[11] == status:
            return k
    raise LookupError(status)


def set_cell(record, k, column, value):
    cells = record["result"]["points"][k].split("\t")
    cells[ps.COLUMNS.index(column)] = value
    record["result"]["points"][k] = "\t".join(cells)


def cell(record, k, column):
    return record["result"]["points"][k].split("\t")[ps.COLUMNS.index(column)]


def test_genuine_record_passes_and_replays(gate, genuine):
    record, clos = genuine
    checked = audit(gate, record, clos)
    s = checked["summaries"][6144]
    assert s["first_not_excluded"] == record["result"]["scales"][0]["first_not_excluded"]
    targets = [(MINI["scales"][0], n, seed) for n in range(48, 122) for seed in (1, 2)]
    assert gate.replay_rows(checked["rows"], targets, MINI) == 148


def test_gate_columns_and_plan_are_the_registered_ones(gate):
    assert gate.COLUMNS == list(ps.COLUMNS)
    assert gate.STATUSES == ps.STATUSES
    assert yaml.safe_load((ROOT / "experiments" / "p3u20-screen.yaml").read_text()) == gate.PLAN
    for nics, ports in ((2560, 64), (10240, 128)):
        assert ps.clos_reference(nics, ports) == gate.CLOS[nics]


def counted(record):
    return first(record, "overloaded"), first(record, "not_excluded")


TAMPER = {
    "status flipped": lambda r: set_cell(r, first(r, "overloaded"), "status", "not_excluded"),
    "R1 plus one": lambda r: set_cell(r, first(r, "overloaded"), "R1",
                                      str(int(cell(r, first(r, "overloaded"), "R1")) + 1)),
    "g numerator": lambda r: set_cell(r, first(r, "not_excluded"), "g_lambda",
                                      "1" + cell(r, first(r, "not_excluded"), "g_lambda")),
    "r star": lambda r: set_cell(r, first(r, "overloaded"), "r_star", "1/1"),
    "r star float": lambda r: set_cell(r, first(r, "overloaded"), "r_star_float", "1.0"),
    "d": lambda r: set_cell(r, 0, "d", "8"),
    "reasons dropped": lambda r: set_cell(r, first(r, "ineligible"), "reasons", ""),
    "reasons added": lambda r: set_cell(r, first(r, "overloaded"), "reasons", "single_member_class"),
    "links": lambda r: set_cell(r, first(r, "not_excluded"), "links",
                                str(int(cell(r, first(r, "not_excluded"), "links")) - 1)),
    "U": lambda r: set_cell(r, first(r, "not_excluded"), "U", str(int(cell(r, first(r, "not_excluded"), "U")) + 2)),
    "tiers": lambda r: set_cell(r, first(r, "not_excluded"), "one",
                                str(int(cell(r, first(r, "not_excluded"), "one")) + 1)),
    "wiring error on a counted row": lambda r: set_cell(r, first(r, "not_excluded"), "wiring_error", "value_error"),
    "counting fields blanked": lambda r: [set_cell(r, first(r, "not_excluded"), k, "") for k in
                                          ("U", "R1", "one", "two", "three", "direct_pairs", "g_lambda", "r_star",
                                           "r_star_float", "sigma_sha")],
    "saving": lambda r: set_cell(r, 0, "saving_ideal", "0.5"),
    "degree above d": lambda r: set_cell(r, first(r, "not_excluded"), "degree_max", "99"),
    "line dropped": lambda r: r["result"]["points"].pop(5),
    "line repeated": lambda r: r["result"]["points"].insert(5, r["result"]["points"][5]),
    "lines swapped": lambda r: r["result"]["points"].__setitem__(slice(4, 6), r["result"]["points"][5:3:-1]),
    "field missing": lambda r: r["result"]["points"].__setitem__(0, r["result"]["points"][0].rsplit("\t", 1)[0]),
    "not an integer": lambda r: set_cell(r, 0, "n", "48.0"),
    "bad fraction": lambda r: set_cell(r, first(r, "not_excluded"), "r_star", "3/0"),
    "not a fraction": lambda r: set_cell(r, first(r, "not_excluded"), "g_lambda", "0.5"),
    "line not text": lambda r: r["result"]["points"].__setitem__(0, 7),
    "columns renamed": lambda r: r["result"]["columns"].__setitem__(0, "GPUs"),
    "seeds": lambda r: r["config"].__setitem__("seeds", [1, 2, 3]),
    "overload level": lambda r: r["config"].__setitem__("overload", [1001, 1000]),
    "summary first n": lambda r: r["result"]["scales"][0].__setitem__("first_not_excluded", 48),
    "summary counts": lambda r: r["result"]["scales"][0]["point_status"].__setitem__("overloaded", 0),
    "summary excluded above": lambda r: r["result"]["scales"][0].__setitem__("excluded_above_first", [121]),
    "clos reference": lambda r: r["result"]["scales"][0]["clos"]["wired"].__setitem__("switches", 121),
    "scale summary missing": lambda r: r["result"]["scales"].pop(),
}


@pytest.mark.parametrize("name", list(TAMPER))
def test_tampering_is_refused(gate, genuine, name):
    record, clos = genuine
    bad = copy.deepcopy(record)
    TAMPER[name](bad)
    with pytest.raises((gate.Invalid, KeyError, TypeError, ValueError, IndexError, AttributeError)):
        audit(gate, bad, clos)


@pytest.mark.parametrize("column, value", [("a_sha", "0" * 16), ("sigma_sha", "f" * 16), ("boxes", "999"),
                                           ("max_multiplicity", "9"), ("short_degree", "3")])
def test_replay_catches_what_the_identities_cannot(gate, genuine, column, value):
    record, clos = genuine
    bad = copy.deepcopy(record)
    k = first(bad, "not_excluded")
    set_cell(bad, k, column, value)
    checked = audit(gate, bad, clos)  # still self-consistent
    row = checked["rows"][k]
    with pytest.raises(gate.Invalid):
        gate.replay_rows(checked["rows"], [(MINI["scales"][0], row["n"], row["seed"])], MINI)


def test_provenance_refuses_dirty_unnamed_and_foreign_runs(gate):
    head = __import__("subprocess").run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
                                        text=True).stdout.strip()
    good = {"git": {"commit": head, "dirty": False}, "run": f"20261219T000000Z-{head[:7]}"}
    gate.provenance(good)
    for bad in ({**good, "git": {"commit": head, "dirty": True}}, {**good, "run": "20261219T000000Z-0000000"},
                {"git": {"commit": "ab" * 20, "dirty": False}, "run": "20261219T000000Z-ababab" + "a"}):
        with pytest.raises(gate.Invalid):
            gate.provenance(bad)


def test_check_reports_a_missing_record(gate):
    rows = []
    gate.check(lambda *row: rows.append(row), lambda name: None, [])
    assert rows == [(gate.UNIT, "registered physical screen", False, "missing or changed", gate.NAME)]


def test_check_reports_a_bad_record_without_raising(gate, genuine):
    record, _ = genuine
    rows = []
    gate.check(lambda *row: rows.append(row), lambda name: {**record, "config": gate.PLAN, "seeds": [1, 2, 3]}, [])
    assert rows[0][2] is True and rows[1][2] is False and len(rows) == 2
