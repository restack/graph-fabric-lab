"""States the P2-U3 LP run rebuilds: the plant before, during and after a panel landing."""

import numpy as np

from rnglab.experiments.expansion_curves import walk
from rnglab.experiments.expansion_lp import plant_at, solve
from rnglab.shufflebox import LINK, trace

CONFIG = {"rooms": 2, "tors_per_room": 20, "d": 64, "p": 4, "h": 2,
          "variant": {"wiring": "transpose", "picker": "lane_pair"}, "curves": {"without": None},
          "lp": {"ipm_up_to_n": 150, "ipm": {"solver": "ipm", "tolerance": 1e-7, "threads": 1}}}


def same_plant(a, b):
    return all(np.array_equal(getattr(a, f), getattr(b, f))
               for f in ("router_room", "box_room", "rport_router", "cport_peer"))


def test_before_is_the_full_previous_room_and_after_adds_the_panel():
    full, _ = plant_at(CONFIG, None, 1, ("rack", 20))
    before, changed = plant_at(CONFIG, None, 1, ("during", 1, 1))
    after, _ = plant_at(CONFIG, None, 1, ("after", 1))
    assert same_plant(before, full)
    assert np.all(changed < before.box_room.size * before.ports_per_box)
    assert after.box_room.size == 2 * before.box_room.size
    assert np.array_equal(after.rport_router[: before.rport_router.size], before.rport_router)


def test_draining_every_repatched_cport_removes_the_links_the_landing_breaks():
    steps = walk(CONFIG, CONFIG["variant"], None, 1)
    patch = steps["patches"][0]
    record = solve(CONFIG, "without", ("during", 1, 1), 1, 0)
    before, _ = plant_at(CONFIG, None, 1, ("rack", 20))
    links_before = int(np.sum(trace(before, keep_parallel=True).meta["paths"].kind == LINK))
    assert record["drained_links"] == patch["drained_links"] == patch["broken_links"] > 0
    assert record["links"] == links_before - record["drained_links"]
    assert record["lp"]["status"] == "Optimal" and record["verify_ok"]
