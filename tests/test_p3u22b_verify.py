from fractions import Fraction
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import numpy as np
import pytest

from rnglab import spraypoint, topology
from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import physical_crossover as pc
from rnglab.experiments import physical_witness as witness


@pytest.fixture
def verify(monkeypatch):
    scripts = Path(__file__).resolve().parents[1] / "scripts"
    monkeypatch.syspath_prepend(str(scripts))
    spec = spec_from_file_location("u22b_verify", scripts / "p3u22b_verify.py")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("weight", [1, 2, 17])
def test_charge_return_path_and_parallel_links(verify, weight):
    g = topology.from_edges(4, [(0, 1)] + [(1, 2)] * 3 + [(2, 3), (3, 0)])
    route = spraypoint.build(g, spraypoint.SpraypointConfig(p=3, h=4, seed=1))
    m = np.zeros((4, 4), dtype=int)
    m[g.arc_src, g.nbr] = g.arc_capacity
    sigma = np.array([3, 0, 1, 2])
    tab = {("spray", int(t), s): {int(t): 1} for s, t in enumerate(sigma)}
    tab["spray", 3, 0] = {1: 1}
    if weight != 1:
        tab["point", 3, 1] = {0: 1, 2: weight}
    args = (m, route.next_hop, sigma, np.ones(4, dtype=int))
    peak, width = verify.exact_peak(*args, m > 0, tab)
    # Arc 1->0 carries the full own demand and the returning share of 0->1->0->3.
    assert (peak, width) == (1 + Fraction(1, 1 + 3 * weight), 1)
    allowed = m > 0
    allowed[0, 1] = False
    with pytest.raises(ValueError, match="outside mask"):
        verify.exact_peak(*args, allowed, tab)


def test_weight_export_on_a_permutation(verify, tmp_path):
    g = topology.from_edges(4, [(0, 1), (1, 2), (2, 3), (3, 0)], capacity=np.ones(4))
    route = spraypoint.build(g, spraypoint.SpraypointConfig(p=3, h=4, seed=1))
    tr = pc.full_permutation(g, np.array([2, 3, 0, 1]))
    _, x, cm, idx, _, _ = aa.solve(g, route, tr, solver="simplex", time_limit=30)
    proof = witness.primal(g, route, tr, cm, x, idx, 1)
    tab = verify.make_weights(g, route, tr, proof, tmp_path / "flow.weights")
    m = np.zeros((4, 4), dtype=int)
    m[g.arc_src, g.nbr] = g.arc_capacity
    peak, width = verify.exact_peak(m, route.next_hop, tr.dst, np.ones(4, dtype=int), m > 0, tab)
    assert peak == 1 and width in (1, 2)


def test_verify_table_includes_file_digests(verify, tmp_path):
    path = tmp_path / "table.tsv"
    data = "seed\tweight_sha256\n1\t" + "a" * 64 + "\n"
    path.write_text(data)
    verify.verify_table(data, path)
    with pytest.raises(ValueError, match="replayed table differs"):
        verify.verify_table(data[:-2] + "b\n", path)
