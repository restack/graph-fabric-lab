"""The LP certificate brackets the optimum: r_lb <= r <= r_split, tight when the solver is tight."""

import numpy as np
import pytest

from rnglab import shortest
from rnglab.experiments import lp_quality
from rnglab.experiments import nonblocking_search as ns
from rnglab.experiments import permutation_audit as pa
from rnglab.topology import from_edges
from rnglab.traffic import Traffic

IPX = {"solver": "ipm", "tolerance": 1e-9}


def test_cycle_antipodes_bracket_one_and_a_half():
    # C6 with antipodal pairs: every unit needs 3 arcs, 18 arc-units on 12 arcs, so r = 1.5 exactly.
    topo = from_edges(6, [(i, (i + 1) % 6) for i in range(6)], capacity=np.ones(6))
    nodes = np.arange(6, dtype=np.int32)
    tr = Traffic(src=nodes, dst=(nodes + 3) % 6, rate=np.ones(6), meta={})
    cert = lp_quality.certificate(topo, shortest.build(topo), tr, IPX)
    assert cert["r_lb"] <= 1.5 + 1e-9 and cert["r_split"] >= 1.5 - 1e-9
    assert cert["r_split"] == pytest.approx(1.5, rel=1e-7)
    assert cert["width"] < 1e-6
    assert cert["conservation_residual"] < 1e-6 and cert["replica_lambda_diff"] < 1e-12


def test_spraypoint_lp_is_bracketed_for_ipx_and_pdlp():
    cand = pa._candidate({"gpus": 512, "ports": 32, "placement": "rail", "tors": 40, "h": 4})
    topo, routing, _, _ = pa._fabric(*ns._cand_fields(cand).values(), 1, 4, 4)
    tr = ns.switch_permutation(cand.capacity(), ns.traffic_seed(1, 0))
    tight = lp_quality.certificate(topo, routing, tr, IPX)
    assert tight["r_lb"] <= tight["r"] * (1 + 1e-6) and tight["r"] <= tight["r_split"] * (1 + 1e-6)
    assert tight["width"] < 1e-5
    loose = lp_quality.certificate(topo, routing, tr, {"solver": "pdlp", "tolerance": 1e-5})
    assert loose["r_lb"] <= tight["r_split"] and tight["r_lb"] <= loose["r_split"]  # both brackets hold the optimum
