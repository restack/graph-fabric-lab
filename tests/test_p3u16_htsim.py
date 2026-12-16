"""P3-U16: htsim_graph picks with exactly the integers a weights file holds.

One connection sends 32,768 packets under -lb oblivious -paths 32768. The oblivious sprayer steps
through every 15-bit entropy once per cycle with one fixed top bit (uec_mp.cpp UecMpOblivious), so
the packets leaving the source switch hit links exactly as freeBSDHash(flow id, entropy, salt)
mod the group total and the cumulative weights predict. With a total of about 2^b and 32,768
hashes every remainder occurs, so equal counts pin the whole cumulative table htsim built."""

import tempfile
from pathlib import Path

import numpy as np
import pytest

from rnglab import htsim_export as hx
from rnglab import shortest, spraypoint
from rnglab import weight_precision as wp
from rnglab.topology import random_regular

needs_binary = pytest.mark.skipif(not hx.BINARY.exists(), reason="run third_party/uet-htsim/build.sh")
PACKETS = 32768
PAYLOAD = 4096 - 64  # htsim_collectives.MSS_HEADER


def first_hop_counts(topo, routing, tab, s, t, seed):
    hosts = hx.hosts_per_switch(topo, 1)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        exported = hx.write_graph(tmp / "g.txt", topo, routing, hosts)
        wp.write_table(tmp / "w.txt", tab, topo.n, "test_p3u16_htsim")
        assert wp.parse_weights(tmp / "w.txt", topo.n) == tab
        wp.validate(tab, topo, routing)
        hx.write_matrix(tmp / "m.cm", hosts.switch.size, [s], [t], [PACKETS * PAYLOAD])
        res = hx.run(tmp / "g.txt", tmp / "m.cm", tmp / "o.txt", lb="oblivious", paths=PACKETS, end_us=30000,
                     trace=True, weights=tmp / "w.txt", seed=seed)
    assert res.finish_ps[0] > 0
    trace = res.trace[(res.trace[:, 1] < exported.fabric) & (exported.tail[res.trace[:, 1]] == s)]
    return {int(exported.head[link]): (int(all_), int(data)) for _, link, all_, data in trace}


def no_return(topo, routing, s, t) -> bool:
    """t is not a neighbour of s and no neighbour of s points back to s toward t, so every packet
    crosses s's links once, by its spray group."""
    hops = routing.next_hop[routing.dst_index[t]]
    nbrs = topo.neighbors(s)
    return s != t and t not in nbrs and not (hops[nbrs] == s).any()


def predictions(weights_in_order, s, seed):
    salt = wp.free_bsd_hash(s, seed, 0x5EED)
    out = []
    for top in (0, 1):
        picks = wp.predicted_picks(weights_in_order, 1, [e | top << 15 for e in range(PACKETS)], salt)
        out.append(np.bincount(picks, minlength=len(weights_in_order)).tolist())
    return out


@needs_binary
@pytest.mark.parametrize("bits", [6, 7])
def test_spray_group_counts_equal_the_hash_prediction(bits):
    topo = random_regular(16, 4, 1)
    routing = spraypoint.build(topo, spraypoint.SpraypointConfig(p=2, h=2, seed=1))
    s, t = next((s, t) for s in range(topo.n) for t in range(topo.n) if no_return(topo, routing, s, t))
    nbrs = topo.neighbors(s).tolist()
    weights = wp.scale_weights(np.array([0.61, 0.27, 0.111, 0.009]), bits)  # 6 bits: 39, 17, 7, 1
    tab = {("spray", t, s): {v: int(w) for v, w in zip(nbrs, weights) if w > 0}}
    got = first_hop_counts(topo, routing, tab, s, t, seed=1)
    counts = [got.get(v, (0, 0))[1] for v in nbrs]
    assert sum(counts) == PACKETS and all(a == d for a, d in got.values())  # no trims, no revisits of s
    assert counts in predictions(weights.tolist(), s, 1)


@needs_binary
@pytest.mark.parametrize("bits", [6, 7])
def test_zero_weight_link_and_slot_table_are_honoured(bits):
    topo = random_regular(16, 4, 2)
    routing = spraypoint.build(topo, spraypoint.SpraypointConfig(p=2, h=2, seed=2))
    s, t = next((s, t) for s in range(topo.n) for t in range(topo.n) if no_return(topo, routing, s, t))
    nbrs = topo.neighbors(s).tolist()
    weights = wp.slot_weights(np.array([0.5, 0.0, 0.3, 0.2]), bits, wp.tie_key(t, s, np.array(nbrs)))
    assert weights.sum() == 1 << bits and weights[1] == 0
    tab = {("spray", t, s): {v: int(w) for v, w in zip(nbrs, weights) if w > 0}}
    got = first_hop_counts(topo, routing, tab, s, t, seed=2)
    counts = [got.get(v, (0, 0))[1] for v in nbrs]
    assert counts[1] == 0 and sum(counts) == PACKETS
    assert counts in predictions(weights.tolist(), s, 2)


@needs_binary
@pytest.mark.parametrize("bits", [6, 7])
def test_point_group_counts_equal_the_hash_prediction(bits):
    topo = random_regular(16, 4, 1)
    routing = shortest.build(topo)  # first hop by next_hop: the source uses its point group
    s = 0
    t, hops = next((t, h[h >= 0]) for t in range(1, topo.n)
                   if (h := routing.next_hop[routing.dst_index[t], s]).__ge__(0).sum() >= 2)
    share = np.linspace(2.0, 1.0, hops.size)
    weights = wp.scale_weights(share / share.sum(), bits)
    tab = {("point", t, s): {int(v): int(w) for v, w in zip(hops, weights)}}
    got = first_hop_counts(topo, routing, tab, s, t, seed=1)
    counts = [got.get(int(v), (0, 0))[1] for v in hops]
    assert sum(counts) == PACKETS
    assert counts in predictions(weights.tolist(), s, 1)
