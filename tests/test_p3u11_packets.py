"""One full plane of the resized U8 designs, with U5's per-NIC traffic."""

import json
from pathlib import Path

import numpy as np
import pytest
import yaml

from rnglab import attachment
from rnglab.experiments import htsim_weighted as hw

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "results/p3u8-crossover-audit/20261214T023447Z-ae40bcb/result.json"


@pytest.mark.parametrize("gpus", [20480, 81920])
def test_plane_matches_audited_design_and_full_job(gpus):
    config = yaml.safe_load((ROOT / f"experiments/p3u11-packets-{gpus}.yaml").read_text())
    case, = [c for c in json.loads(AUDIT.read_text())["result"]["cases"] if c["gpus"] == gpus]
    resized, = [d for d in case["designs"] if d["pass"]]
    d = config["design"]
    assert config["seeds"] == [1, 2, 3]
    assert d["ports"] == case["ports"]
    assert {(r["p"], r["h"]) for r in resized["records"]} == {(d["p"], d["h"])}
    topo, rng, _ = hw._fabric(json.dumps(d), "rng", 1)
    tree, clos, _ = hw._fabric(json.dumps(d), "fat_tree", 1)
    assert (8 * topo.n, 8 * tree.n) == (resized["switches"], case["clos"]["wired"])
    assert np.all(topo.link_degree == resized["candidate"]["d"])
    assert max(tree.link_degree + tree.capacity) <= d["ports"]
    assert rng.gpus == clos.gpus == gpus // 8
    assert rng.gpus_per_server == clos.gpus_per_server == 1
    assert np.array_equal(topo.capacity, rng.switch_capacity(topo.n))
    # Full 8-GPU servers, with rail 0 selected after generating the complete job.
    full = attachment.per_rack(np.arange(gpus // 8), 1)
    for kind, original in config["workloads"].items():
        projected = hw._spec(config, kind, 1.0)
        _, all_rails = hw._workload(full, gpus // 8, original, 1, 1)
        keep = all_rails.src % 8 == 0
        for att, n in [(rng, topo.n), (clos, tree.n)]:
            _, plane = hw._workload(att, n, projected, 1, 1)
            assert np.array_equal(plane.src * 8, all_rails.src[keep])
            assert np.array_equal(plane.dst * 8, all_rails.dst[keep])
            assert np.array_equal(plane.size, all_rails.size[keep])
            assert np.array_equal(plane.phase, all_rails.phase[keep])


def test_partial_server_rejected():
    with pytest.raises(ValueError, match="whole servers"):
        hw._fabric(json.dumps({"placement": "per_rail", "gpus": 999}), "rng", 1)
