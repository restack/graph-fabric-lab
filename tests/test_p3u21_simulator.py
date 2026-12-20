"""P3-U21: htsim_breakout, htsim_graph with a NIC rate apart from the fabric lane rate.

Microtests on two- and three-switch graphs check the NIC rate, RTT, BDP, queues and NSCC
parameters the binary derives, the throughput of one 100G lane against four lanes under one and
many entropies, uneven and weighted neighbours, and that one rate reproduces htsim_graph's output.
They need third_party/uet-htsim/build.sh and scripts/p3u21_build.sh and skip without them.
"""

import math
import re
import subprocess
from pathlib import Path

import numpy as np
import pytest

from rnglab import weight_precision as wp
from rnglab.htsim_export import parse

BUILD = Path(__file__).resolve().parents[1] / "third_party" / "uet-htsim" / "build"
BREAKOUT = BUILD / "htsim_breakout"
LEGACY = BUILD / "htsim_graph"

pytestmark = pytest.mark.skipif(not BREAKOUT.exists(), reason="run scripts/p3u21_build.sh")

MTU = 4096
LANE_GBPS = 100


def graph(switches, links, hosts, routes, max_switch_hops):
    """Format 1 text. hosts: (switch, speed) pairs; routes: (t, u, [next hops])."""
    lines = ["htsim-graph 1", f"switches {switches}", "first_hop all_neighbors",
             f"max_switch_hops {max_switch_hops}", f"links {len(links)}"]
    lines += [f"{u} {v}" for u, v in links]
    lines += [f"hosts {len(hosts)}"] + [f"{s} {speed}" for s, speed in hosts]
    lines += [f"routes {len(routes)}"] + [f"{t} {u} " + " ".join(map(str, vs)) for t, u, vs in routes]
    return "\n".join(lines) + "\n"


def two_switches(lanes, speed):
    """Hosts 0 and 1 on switches 0 and 1, joined by `lanes` parallel links."""
    return graph(2, [(0, 1)] * lanes, [(0, speed), (1, speed)], [(1, 0, [1]), (0, 1, [0])], 1)


def uneven(speed):
    """Switch 0 has three lanes to switch 1 and one to switch 2; switch 2 has one lane to 1."""
    links = [(0, 1)] * 3 + [(0, 2), (2, 1)]
    routes = [(1, 0, [1]), (1, 2, [1]), (0, 1, [0]), (0, 2, [0]), (2, 0, [2]), (2, 1, [2])]
    return graph(3, links, [(0, speed), (1, speed), (2, speed)], routes, 2)


def matrix(hosts, flows):
    """flows: (src, dst, size bytes, start us); size 0 never ends."""
    lines = [f"Nodes {hosts}", f"Connections {len(flows)}"]
    lines += [f"{s}->{d} id {i + 1} start {t} size {b}" for i, (s, d, b, t) in enumerate(flows)]
    return "\n".join(lines) + "\n"


def run(tmp_path, binary, graph_text, tm_text, *args, name="run", weights=None):
    (tmp_path / f"{name}.graph").write_text(graph_text)
    (tmp_path / f"{name}.cm").write_text(tm_text)
    cmd = [str(binary), "-graph", str(tmp_path / f"{name}.graph"), "-tm", str(tmp_path / f"{name}.cm"),
           "-o", str(tmp_path / f"{name}.out"), "-stdout", str(tmp_path / f"{name}.log"), *map(str, args)]
    if weights is not None:
        (tmp_path / f"{name}.weights").write_text(weights)
        cmd += ["-weights", str(tmp_path / f"{name}.weights")]
    done = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    return tmp_path / f"{name}.out"


def expected(link_gbps, nic_gbps, max_switch_hops, hop_us=1.0, switch_us=0.0):
    """The binary's formulas in the same double arithmetic: rtt_ps, bdp_pkt, nic_bdp_pkt."""
    link, nic = int(link_gbps * 1e9), int(nic_gbps * 1e9)
    k = max_switch_hops
    serial = int((MTU + 64) * 8.0 * (k + 2.0 * link / nic) / link * 1e12)
    rtt = 2 * ((k + 2) * int(hop_us * 1e6) + (k + 1) * int(switch_us * 1e6)) + serial
    bdp = math.ceil(rtt / 1e12 * link / 8 / MTU)
    nic_bdp = math.ceil(rtt / 1e12 * nic / 8 / MTU)
    return rtt, bdp, nic_bdp


def nscc(log):
    """(network linkspeed, network rtt, per-flow maxwnd values) from upstream's console lines."""
    text = Path(log).read_text()
    static = re.search(r"Initializing static NSCC.* _network_linkspeed=(\d+) _network_rtt=(\d+)", text)
    return int(static[1]), int(static[2]), [int(w) for w in re.findall(r"_maxwnd=(\d+)", text)]


def data_on(result, links):
    """Untrimmed data packets of all flows on the given directed links."""
    t = result.trace
    return np.array([t[t[:, 1] == link, 3].sum() for link in links])


LONG = ("-end_us", 400, "-window_us", 100, 400)


def test_header_rtt_bdp_and_nscc_follow_the_nic_and_lane_rates(tmp_path):
    out = run(tmp_path, BREAKOUT, two_switches(4, 4), matrix(2, [(0, 1, 0, 0)]), "-linkspeed_gbps", LANE_GBPS,
              "-end_us", 20)
    h = parse(out).header
    rtt, bdp, nic_bdp = expected(100, 400, 1)
    # 2 NIC wires at 400G and one fabric wire at 100G: 6 us of hops plus 499.2 ns serialization
    assert rtt == 6_499_200
    assert (h["linkspeed_bps"], h["nic_bps"], h["rtt_ps"]) == (100e9, 400e9, rtt)
    assert (h["bdp_pkt"], h["nic_bdp_pkt"]) == (bdp, nic_bdp) == (20, 80)
    assert (h["queue_bytes"], h["nic_queue_bytes"]) == (bdp * MTU, nic_bdp * MTU)
    speed, net_rtt, maxwnd = nscc(tmp_path / "run.log")
    assert (speed, net_rtt) == (400e9, rtt)
    assert maxwnd == [int(1.5 * int(rtt / 1e12 * 400e9 / 8))]


def test_legacy_sets_every_wire_and_nscc_to_the_lane_rate(tmp_path):
    """What htsim_breakout fixes: htsim_graph on the same graph."""
    if not LEGACY.exists():
        pytest.skip("run third_party/uet-htsim/build.sh")
    run(tmp_path, LEGACY, two_switches(4, 4), matrix(2, [(0, 1, 0, 0)]), "-linkspeed_gbps", LANE_GBPS,
        "-end_us", 20)
    speed, net_rtt, _ = nscc(tmp_path / "run.log")
    assert (speed, net_rtt) == (100e9, expected(100, 100, 1)[0])


@pytest.mark.parametrize("q_args, fabric_pkt, nic_pkt", [
    ((), 20, 80),
    (("-q_bdp", 2.5), 50, 200),  # each output's own BDP
    (("-q", 33), 33, 33),         # every switch output, as written
])
def test_queue_options_per_output_speed(tmp_path, q_args, fabric_pkt, nic_pkt):
    out = run(tmp_path, BREAKOUT, two_switches(4, 4), matrix(2, [(0, 1, 0, 0)]), "-linkspeed_gbps", LANE_GBPS,
              "-end_us", 20, *q_args)
    h = parse(out).header
    assert (h["queue_bytes"], h["nic_queue_bytes"]) == (fabric_pkt * MTU, nic_pkt * MTU)


def test_one_lane_carries_one_lane_rate(tmp_path):
    out = run(tmp_path, BREAKOUT, two_switches(1, 1), matrix(2, [(0, 1, 0, 0)]), "-linkspeed_gbps", LANE_GBPS,
              "-trace", *LONG)
    r = parse(out)
    assert r.header["nic_bps"] == r.header["linkspeed_bps"] == 100e9
    assert 0.95 < r.rate()[0] <= 1.0


@pytest.mark.parametrize("lb, low, high, lanes_used", [("single", 0.95, 1.0, 1), ("oblivious", 3.8, 4.0, 4)])
def test_four_lanes_need_many_entropies(tmp_path, lb, low, high, lanes_used):
    """400G NIC over 4 x 100G lanes: one entropy keeps one lane, spraying fills all four."""
    out = run(tmp_path, BREAKOUT, two_switches(4, 4), matrix(2, [(0, 1, 0, 0)]), "-linkspeed_gbps", LANE_GBPS,
              "-lb", lb, "-trace", *LONG)
    r = parse(out)
    assert low < r.rate()[0] <= high  # in 100G lane units
    lanes = data_on(r, [0, 2, 4, 6])  # directed links 2i, switch 0 -> 1
    assert (lanes > 0).sum() == lanes_used
    if lanes_used == 4:
        assert lanes.min() > 0.8 * lanes.mean()


def test_one_400g_unit_matches_four_sprayed_lanes(tmp_path):
    """Unit control: one 400G link unit with host speed 1 reaches the same NIC rate."""
    out = run(tmp_path, BREAKOUT, two_switches(1, 1), matrix(2, [(0, 1, 0, 0)]), "-linkspeed_gbps", 400, *LONG)
    r = parse(out)
    assert r.header["nic_bps"] == r.header["linkspeed_bps"] == 400e9
    assert 0.95 < r.rate()[0] <= 1.0


def test_integer_weights_on_parallel_spray_and_pointing_lanes(tmp_path):
    """Follow an entire 15-bit entropy cycle across two weighted switches.

    Both switches use the same packet entropy. The second switch sees only
    the subset that the first sent to it. At each switch the weight assigned
    to a neighbor is applied separately to each of its physical lanes.
    """
    links = [(0, 1)] * 3 + [(0, 2)] * 4 + [(1, 3)] + [(1, 4)] * 2 + [(2, 4)] * 4 + [(3, 4)]
    routes = [(4, 0, [1, 2]), (4, 1, [3, 4]), (4, 2, [4]), (4, 3, [4]),
              (0, 4, [1, 2]), (0, 3, [1]), (0, 1, [0]), (0, 2, [0])]
    plant = graph(5, links, [(0, 4), (4, 4)], routes, 3)
    weights = "htsim-weights 1\nswitches 5\nspray 1\n4 0 1:5 2:7\npoint 1\n4 1 3:2 4:3\n"
    packets, seed = 32768, 1
    tm = matrix(2, [(0, 1, packets * (MTU - 64), 0)])
    path = run(tmp_path, BREAKOUT, plant, tm, "-linkspeed_gbps", LANE_GBPS, "-lb", "oblivious",
               "-paths", packets, "-seed", seed, "-trace", "-end_us", 30000, weights=weights)
    result = parse(path)
    assert result.finish_ps[0] > 0 and np.array_equal(result.trace[:, 2], result.trace[:, 3])
    first = data_on(result, range(0, 14, 2))
    second = data_on(result, [14, 16, 18])
    assert first.sum() == packets and second.sum() == first[:3].sum()
    for top in (0, 1):
        ids = np.arange(packets) | (top << 15)
        a = wp.predicted_picks([5] * 3 + [7] * 4, 1, ids, wp.free_bsd_hash(0, seed, 0x5EED))
        if np.array_equal(np.bincount(a, minlength=7), first):
            b = wp.predicted_picks([2, 3, 3], 1, ids[a < 3], wp.free_bsd_hash(1, seed, 0x5EED))
            assert np.array_equal(np.bincount(b, minlength=3), second)
            break
    else:
        pytest.fail("first-hop counts differ from both UEC entropy cycles")


@pytest.mark.parametrize("weights, low, high", [(None, 3.6, 4.0), ("0 1:1 2:0", 2.85, 3.0)])
def test_uneven_and_weighted_neighbours(tmp_path, weights, low, high):
    """Three lanes to switch 1 and one detour via switch 2. Spraying per lane sends a quarter on
    the detour and fills the NIC; weight 0 on switch 2 leaves three lanes, 300G."""
    w = None if weights is None else f"htsim-weights 1\nswitches 3\nspray 1\n1 {weights}\npoint 0\n"
    out = run(tmp_path, BREAKOUT, uneven(4), matrix(3, [(0, 1, 0, 0)]), "-linkspeed_gbps", LANE_GBPS,
              "-lb", "oblivious", "-trace", *LONG, weights=w)
    r = parse(out)
    assert low < r.rate()[0] <= high
    direct, detour = data_on(r, [0, 2, 4]), data_on(r, [6])[0]
    if weights is None:
        assert direct.min() > 0.8 * detour and detour > 0.8 * direct.max()
    else:
        assert detour == 0 and direct.min() > 0.8 * direct.max()


def compare_with_legacy(tmp_path, graph_text, tm_text, *args):
    if not LEGACY.exists():
        pytest.skip("run third_party/uet-htsim/build.sh")
    new = run(tmp_path, BREAKOUT, graph_text, tm_text, *args, name="new").read_text().splitlines()
    old = run(tmp_path, LEGACY, graph_text, tm_text, *args, name="old").read_text().splitlines()
    nic = [line for line in new if line.startswith("nic_bps ")]
    assert len(nic) == 1
    new.remove(nic[0])
    strip = lambda lines: [re.sub(r" wall_s \S+", "", line) for line in lines]  # noqa: E731
    assert strip(new) == strip(old)
    assert len(old) > 20


PERMUTATION = [(0, 1, 2_000_000, 0), (1, 2, 1_000_000, 0), (2, 0, 1_500_000, 5), (0, 2, 0, 10)]


@pytest.mark.parametrize("args", [
    ("-lb", "oblivious", "-paths", 64),
    ("-lb", "single", "-q_bdp", 2),
    ("-lb", "reps", "-no_ecn", "-seed", 3),
    ("-transport", "roce"),
    ("-transport", "roce", "-lossy"),  # DCQCN runs away in both binaries (README)
])
def test_one_rate_reproduces_htsim_graph(tmp_path, args):
    """With host speed 1 everything but wall_s and the added nic line is htsim_graph's, trace
    rows and their order included."""
    compare_with_legacy(tmp_path, uneven(1), matrix(3, PERMUTATION), "-linkspeed_gbps", 400, "-trace",
                        "-end_us", 300, *args)


def test_trace_rows_match_their_count(tmp_path):
    out = run(tmp_path, BREAKOUT, uneven(4), matrix(3, PERMUTATION), "-linkspeed_gbps", LANE_GBPS,
              "-lb", "oblivious", "-trace", "-end_us", 300)
    lines = out.read_text().splitlines()
    at = next(i for i, line in enumerate(lines) if line.startswith("trace "))
    assert int(lines[at].split()[1]) == len(lines) - at - 1 == len(parse(out).trace) > 0


@pytest.mark.parametrize("graph_text, args, why", [
    (graph(2, [(0, 1)], [(0, 4), (1, 1)], [(1, 0, [1]), (0, 1, [0])], 1), (), "same speed"),
    (two_switches(4, 4), ("-transport", "roce"), "needs -transport uec"),
])
def test_rejects_unequal_hosts_and_lossless_mixed_rates(tmp_path, graph_text, args, why):
    (tmp_path / "g").write_text(graph_text)
    (tmp_path / "m").write_text(matrix(2, [(0, 1, 0, 0)]))
    done = subprocess.run([str(BREAKOUT), "-graph", str(tmp_path / "g"), "-tm", str(tmp_path / "m"),
                           "-o", str(tmp_path / "o"), "-linkspeed_gbps", str(LANE_GBPS), *args],
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 2 and why in done.stderr


@pytest.mark.parametrize("lanes", [1, 4])
@pytest.mark.parametrize("payload", [4032, 4033, 2_000_000])
def test_ack_counter_and_short_final_packet(tmp_path, lanes, payload):
    """The cumulative ACK counter rounds up to MTU. Actual link service does not."""
    out = run(tmp_path, BREAKOUT, two_switches(lanes, lanes), matrix(2, [(0, 1, payload, 0)]),
              "-linkspeed_gbps", 400 // lanes, "-end_us", 10000, "-window_us", 0, 10000,
              "-lb", "oblivious", "-paths", 32768, "-trace")
    result = parse(out)
    packets = (payload + 4031) // 4032
    assert result.finish_ps[0] > 0
    assert (result.trace[:, 2] == result.trace[:, 3]).all()  # no trimming or retransmit here
    assert result.rx_end[0] == packets * MTU
    assert result.link_bytes[2 * lanes] == payload + 64 * packets
    assert result.link_bytes[:2 * lanes:2].sum() == payload + 64 * packets


def test_cumulative_ack_counts_rts_as_well_as_data(tmp_path):
    """Timeout control packets take sequence numbers even under sender-based NSCC."""
    plant = graph(2, [(0, 1)], [(0, 4)] * 4 + [(1, 4)], [(0, 1, [0]), (1, 0, [1])], 1)
    traffic = matrix(5, [(i, 4, 2_000_000, 0) for i in range(4)])
    out = run(tmp_path, BREAKOUT, plant, traffic, "-linkspeed_gbps", 100, "-end_us", 30000,
              "-window_us", 0, 30000, "-trace", "-lb", "oblivious", "-paths", 32768, "-q", 500)
    counts = re.findall(r"total packets (\d+) RTS (\d+) total bytes (\d+)", (tmp_path / "run.log").read_text())
    assert counts == [("498", "1", str(497 * 4032))] * 4
    result = parse(out)
    assert (result.finish_ps > 0).all()
    assert (result.rx_end == 498 * MTU).all()
    assert (result.rx_end - MTU == math.ceil(2_000_000 / 4032) * MTU).all()
