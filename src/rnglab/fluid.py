"""Fluid models of long-lived flows that split their traffic over links in fixed fractions.

`maxmin` gives the max-min fair rates: raise every unfrozen flow's rate at the same pace and
freeze the flows on a link when it fills (progressive filling). A flow that puts fraction x of
its rate on a link uses x of the link per unit of rate. With every flow on one path this is the
classic single-path max-min allocation; with ECMP's even split it freezes every flow that
touches the hottest link at 1 / ECMP r of its demand, the oversub.ecmp number.

`ecmp_fractions` is that even split per flow: what oversub.ecmp puts on each link for one pair,
with a parallel link taking its share of the arc. Flows are host pairs; a host's uplink and
downlink carry all of its flow.
"""

import numpy as np
import scipy.sparse

from rnglab import oversub
from rnglab.htsim_export import Hosts, Links
from rnglab.routing import Routing
from rnglab.topology import Topology
from rnglab.traffic import Traffic

_TOL = 1e-9


def maxmin(fractions: scipy.sparse.csr_array, capacity: np.ndarray, demand: np.ndarray | None = None) -> np.ndarray:
    """float64[F]: max-min fair rates for F flows over D links. fractions[f, l] is the share of
    flow f's rate on link l, capacity[l] the link's capacity, demand[f] an optional rate cap."""
    flows = fractions.shape[0]
    demand = np.full(flows, np.inf) if demand is None else np.asarray(demand, dtype=np.float64)
    usage = scipy.sparse.csc_array(fractions)
    rate = np.zeros(flows)
    residual = np.asarray(capacity, dtype=np.float64).copy()
    active = np.ones(flows, dtype=bool)
    while active.any():
        pace = usage.T @ active.astype(np.float64)  # link load added per unit of rate
        loaded = pace > _TOL
        steps = np.full(residual.shape, np.inf)
        steps[loaded] = residual[loaded] / pace[loaded]
        step = min(steps.min(initial=np.inf), (demand - rate)[active].min())
        if not np.isfinite(step):
            raise ValueError("a flow touches no link and has no demand cap")
        rate[active] += step
        residual -= step * pace
        full = loaded & (residual <= _TOL * np.maximum(capacity, 1.0))
        stuck = np.asarray(usage[:, np.flatnonzero(full)].sum(axis=1)).ravel() > 0
        done = active & (stuck | (rate >= demand - _TOL))
        active &= ~done
    return rate


def ecmp_fractions(topo: Topology, routing: Routing, hosts: Hosts, exported: Links, src, dst) -> scipy.sparse.csr_array:
    """[F, D] even-split fractions of host flows src[i] -> dst[i] on the exported links."""
    src, dst = np.asarray(src), np.asarray(dst)
    s_sw, t_sw = hosts.switch[src], hosts.switch[dst]
    pairs = {}
    for s, t in set(zip(s_sw.tolist(), t_sw.tolist())):
        if s == t:
            continue
        one = Traffic(src=np.array([s], dtype=np.int32), dst=np.array([t], dtype=np.int32),
                      rate=np.array([1.0 / topo.capacity[s]]), meta={})
        pairs[s, t] = oversub.ecmp(topo, routing, one).arc_load  # demand 1 per pair
    fabric = exported.fabric
    per_link = 1.0 / topo.arc_capacity[exported.arc]  # an arc's load splits evenly over its links
    rows, cols, vals = [], [], []
    for f, (s, t) in enumerate(zip(s_sw.tolist(), t_sw.tolist())):
        if s != t:
            load = pairs[s, t][exported.arc] * per_link
            used = np.flatnonzero(load > _TOL)
            rows += [f] * used.size
            cols += used.tolist()
            vals += load[used].tolist()
        rows += [f, f]
        cols += [fabric + 2 * int(src[f]), fabric + 2 * int(dst[f]) + 1]
        vals += [1.0, 1.0]
    return scipy.sparse.csr_array((vals, (rows, cols)), shape=(src.size, exported.capacity.size))


def traced_fractions(trace: np.ndarray, flows: int, exported: Links, src, dst=None) -> scipy.sparse.csr_array:
    """[F, D] fractions measured by htsim_graph -trace.

    Without dst: a flow's data packets on each link, trimmed headers included, over the packets
    it sent up its uplink. A header keeps its packet's path, so this is where the switches sent
    the flow. With dst: its untrimmed packets on each link over the untrimmed packets that
    reached its downlink, the share of what it delivered that came over each link (exact when no
    packet is trimmed after crossing the link whole).
    """
    flow, link = trace[:, 0], trace[:, 1]
    if dst is None:
        data, ends = trace[:, 2], exported.fabric + 2 * np.asarray(src)
    else:
        data, ends = trace[:, 3], exported.fabric + 2 * np.asarray(dst) + 1
    total = np.zeros(flows)
    end = link == ends[flow]
    np.add.at(total, flow[end], data[end])
    if np.any(total == 0):
        raise ValueError("a traced flow has no packets at its host link")
    return scipy.sparse.csr_array((data / total[flow], (flow, link)), shape=(flows, exported.capacity.size))
