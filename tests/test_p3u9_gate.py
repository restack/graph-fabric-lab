import importlib.util
from pathlib import Path

import pytest


@pytest.fixture(scope="module")
def gate():
    path = Path(__file__).resolve().parents[1] / "scripts" / "gate_units" / "p3u9.py"
    spec = importlib.util.spec_from_file_location("p3u9_gate", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def rec(fabric, workload, mode, values, variant="base"):
    return [{"fabric": fabric, "workload": workload, "mode": mode, "seed": s, "variant": variant,
             "completion": {"t_over_nic": v}} for s, v in enumerate(values, start=1)]


def u5(tree=1.0, reps=1.6, oracle=1.02):
    out = []
    for w in ("ring", "all_to_all", "permutation"):
        out += rec("rng", w, "reps", [reps] * 3) + rec("rng", w, "oracle", [oracle] * 3)
        out += rec("rng", w, "oblivious", [2.0] * 3)
        out += rec("fat_tree", w, "oblivious", [tree] * 3) + rec("fat_tree", w, "reps", [tree] * 3)
    return out


def schemes(shortest, hose):
    out = []
    for w in ("ring", "all_to_all", "permutation"):
        out += rec("rng", w, "shortest", [shortest[w]] * 3) + rec("rng", w, "hose", [hose[w]] * 3)
    return out


def test_part_a_reads_closes_partly_and_no(gate):
    good = dict(ring=1.10, all_to_all=1.12, permutation=9.0)
    partly = dict(ring=1.40, all_to_all=1.45, permutation=2.0)
    bad = dict(ring=1.55, all_to_all=1.45, permutation=2.0)
    _, word, best = gate.part_a(schemes(good, bad), u5())
    assert word.startswith("CLOSES with shortest") and best == "shortest"
    _, word, best = gate.part_a(schemes(bad, partly), u5())
    assert word.startswith("PARTLY with hose") and best == "hose"
    _, word, best = gate.part_a(schemes(bad, dict(bad, ring=1.52)), u5())
    assert word.startswith("NO with hose")  # tie on the word, hose has the lower mean T


def test_part_a_reads_against_a_transport_limited_tree(gate):
    cells, word, _ = gate.part_a(schemes(*[dict(ring=1.30, all_to_all=1.30, permutation=2.0)] * 2), u5(tree=1.2))
    assert word.startswith("CLOSES")  # 1.30 / 1.2 <= 1.15
    assert cells["hose", "ring"]["read"].startswith("T_RNG / T_tree")


def test_part_b_flags_a_flip_of_the_base_order(gate):
    base_u5 = u5(tree=1.0, reps=1.6, oracle=1.02)
    a_runs = schemes(dict(ring=1.5, all_to_all=1.5, permutation=3.0), dict(ring=1.4, all_to_all=1.4, permutation=1.4))
    same, flipped = [], []
    for w in ("ring", "all_to_all", "permutation"):
        for out, reps in ((same, 1.6), (flipped, 2.5 if w == "ring" else 1.6)):
            out += rec("rng", w, "oblivious", [2.0], "fast") + rec("rng", w, "reps", [reps], "fast")
            out += rec("rng", w, "oracle", [1.02], "fast") + rec("rng", w, "hose", [1.4], "fast")
            out += rec("fat_tree", w, "reps", [1.0], "fast")
    rows = gate.part_b(same, base_u5, a_runs, "hose")
    assert rows["base"]["verdict"] == "WEIGHTS NEEDED" and rows["fast"]["holds"]
    rows = gate.part_b(flipped, base_u5, a_runs, "hose")
    assert not rows["fast"]["h3"] and "ring reps<oblivious" in rows["fast"]["flips"]
    assert rows["fast"]["h1"] and rows["fast"]["h2"]
