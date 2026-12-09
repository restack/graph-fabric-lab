"""AI training fabrics sized by GPU count (phase3/PLAN.md section 3, P3-U0).

Both builders return (Topology, Attachment), the topology passed through `attachment.attach` so
its endpoints are the switches that hold NICs. A NIC takes one switch port of its own speed (400G
NICs on 400G ports), so it is one link unit, and a switch's P ports split into NICs and fabric
links.

rail_fat_tree(gpus, ports): rail-optimized and non-blocking. A rail group (scalable unit) is
  gpus_per_server leaves serving P/2 servers; leaf i of the group takes NIC i of each server on P/2
  ports and sends P/2 links up (phase0/related-work.md R13, R14). Two tiers while the L = 2G/P
  leaves fit under P-port spines: every leaf meets every spine over c parallel links, c the largest
  divisor of P/2 with L c <= P, so P/(2c) spines. Three tiers beyond that, or when asked:
  fattree.topology(P, 1, pods, tors_per_pod=a) with the leaves as its ToRs, pods of a leaves
  (default the full pod P/2, always whole rail groups), aggregation P/2 down and P/2 up, spines
  all down. Up equals down at every tier, so a permutation's LP r is 1. When L divides P the
  counts are 2G/P leaves + G/P spines (two tiers) or 2G/P + 2G/P + G/P (three).
per_rail_clos(gpus, ports): gpus_per_server independent rail planes and no link between them.
  Plane r is rail_fat_tree(G/gpus_per_server, P, gpus_per_server=1) over NIC r of every server:
  two tiers while a rail's L = 2G/(gpus_per_server P) leaves fit under P-port spines (a rail of at
  most P^2/2 NICs), else three. Nodes run plane by plane, each plane's leaves first, so plane r is
  nodes [r m, (r + 1) m). 3G/P switches with two-tier planes, 5G/P with three. Only rail-aligned
  traffic (NIC r to NIC r) has a path; cross-rail traffic needs NVLink forwarding (PXN) first.
rng(gpus, ports, nics, placement, seed): a ToR has `nics` NIC ports and d = P - nics mesh links,
  d >= nics; n = G / nics ToRs on a random d-regular graph (the complement of a random
  (n-1-d)-regular graph when d > (n-1)/2, where networkx's pairing stalls; complementing maps the
  uniform distribution to the uniform one). The graph depends on the seed, not the placement, so
  per_rack and rail on one seed share it.
rng_sizes(gpus, ports): every nics that whole servers and a simple graph allow, with the p values
  at which Model 7.3 puts the end-to-end ratio (nics/d) * mesh ratio at or below 1, the section 7.4
  procedure of `model.design` restricted to whole servers. rng_size picks the fewest ToRs that
  have such a p. Model 7.3 assumes d << n; the LP decides whether a size is really 1:1.
"""

import math
from dataclasses import dataclass, replace

import networkx as nx
import numpy as np

from rnglab import attachment, fattree
from rnglab.attachment import Attachment
from rnglab.model import oversubscription
from rnglab.topology import Topology, from_edges, random_regular

PLACEMENTS = ("per_rack", "rail")


def rail_fat_tree(gpus: int, ports: int, *, gpus_per_server: int = 8, tiers: int | None = None,
                  leaves_per_pod: int | None = None) -> tuple[Topology, Attachment]:
    half = ports // 2
    if ports % 2 or gpus % (half * gpus_per_server):
        raise ValueError(f"{gpus} GPUs do not fill rail groups of {gpus_per_server} leaves x {half} servers")
    leaves = gpus // half
    tiers = tiers or (2 if leaves <= ports else 3)
    if tiers == 2:
        if leaves > ports:
            raise ValueError(f"{leaves} leaves do not fit under {ports}-port spines")
        c = max(c for c in range(1, half + 1) if half % c == 0 and leaves * c <= ports)
        spines = half // c
        pairs = np.stack(np.meshgrid(np.arange(leaves), leaves + np.arange(spines), indexing="ij"), axis=-1)
        topo = from_edges(leaves + spines, np.repeat(pairs.reshape(-1, 2), c, axis=0))
        layers = {"leaf": leaves, "spine": spines}
        extra = {"leaf_spine_links": c}
    elif tiers == 3:
        per_pod = leaves_per_pod or half
        if per_pod % gpus_per_server or leaves % per_pod:
            raise ValueError(f"pods of {per_pod} leaves do not hold whole rail groups of {leaves} leaves")
        topo = fattree.topology(ports, 1, leaves // per_pod, tors_per_pod=per_pod)
        m = topo.meta
        layers = {"leaf": m["tor"], "aggregation": m["aggregation"], "spine": m["spine"]}
        extra = {"pods": m["pods"], "leaves_per_pod": per_pod, "leaf_aggregation_links": m["tor_agg_links"],
                 "spine_pod_links": m["spine_pod_links"]}
    else:
        raise ValueError(f"tiers must be 2 or 3, not {tiers}")
    topo = replace(topo, meta={"generator": "rail_fat_tree", "gpus": gpus, "ports": ports,
                               "gpus_per_server": gpus_per_server, "tiers": layers, **extra})
    att = attachment.rail(np.arange(leaves), half, gpus_per_server=gpus_per_server)
    return attachment.attach(topo, att), att


def per_rail_clos(gpus: int, ports: int, *, gpus_per_server: int = 8,
                  tiers: int | None = None) -> tuple[Topology, Attachment]:
    if gpus % gpus_per_server:
        raise ValueError(f"{gpus} GPUs are not whole servers of {gpus_per_server}")
    plane, plane_att = rail_fat_tree(gpus // gpus_per_server, ports, gpus_per_server=1, tiers=tiers)
    m = plane.n
    tails = plane.arc_src
    up = tails < plane.nbr  # each link once, parallel links by their capacity
    edges = np.repeat(np.stack([tails[up], plane.nbr[up]], axis=1), plane.arc_capacity[up].astype(np.int64), axis=0)
    edges = (edges[None] + m * np.arange(gpus_per_server)[:, None, None]).reshape(-1, 2)
    layers = {k: v * gpus_per_server for k, v in plane.meta["tiers"].items()}
    meta = {"generator": "per_rail_clos", "gpus": gpus, "ports": ports, "gpus_per_server": gpus_per_server,
            "planes": gpus_per_server, "plane_switches": m, "plane_tiers": dict(plane.meta["tiers"]), "tiers": layers}
    topo = from_edges(m * gpus_per_server, edges, meta=meta)
    g = np.arange(gpus)
    server, nic = g // gpus_per_server, g % gpus_per_server
    att = Attachment(gpus=gpus, server=server, rail=nic, switch=nic * m + plane_att.switch[server],
                     nic_capacity=plane_att.nic_capacity,
                     meta={"placement": "rail_planes", "gpus_per_server": gpus_per_server,
                           "servers_per_leaf": ports // 2})
    return attachment.attach(topo, att), att


def rng(gpus: int, ports: int, nics: int, *, placement: str, seed: int,
        gpus_per_server: int = 8) -> tuple[Topology, Attachment]:
    n, d = _check_rng(gpus, ports, nics, gpus_per_server)
    tors = np.arange(n)
    if placement == "per_rack":
        att = attachment.per_rack(tors, nics // gpus_per_server, gpus_per_server=gpus_per_server)
    elif placement == "rail":
        att = attachment.rail(tors, nics, gpus_per_server=gpus_per_server)
    else:
        raise ValueError(f"unknown placement {placement!r}, expected one of {PLACEMENTS}")
    graph = regular(n, d, seed)
    topo = replace(graph, meta={"generator": "rng", "gpus": gpus, "ports": ports, "nics": nics, "d": d,
                                "seed": seed, "gpus_per_server": gpus_per_server, "tiers": {"tor": n},
                                "graph": graph.meta})
    return attachment.attach(topo, att), att


def regular(n: int, d: int, seed: int) -> Topology:
    """A random simple d-regular graph; the complement of a random (n-1-d)-regular one when d is dense."""
    if 2 * d <= n - 1:
        return random_regular(n, d, seed)
    graph = nx.complement(nx.random_regular_graph(n - 1 - d, n, seed=seed))
    meta = {"generator": "complement of networkx.random_regular_graph", "n": n, "d": d, "seed": seed}
    return from_edges(n, list(graph.edges()), meta=meta)


@dataclass(frozen=True)
class RngSize:
    gpus: int
    ports: int
    nics: int  # NIC ports per ToR
    tors: int
    d: int  # mesh links per ToR
    h: int
    p_feasible: tuple[int, ...]  # p in [max(1, ceil(n/d^2)), d] with model_ratio(p) <= 1, ascending

    def model_ratio(self, p: int) -> float:
        """End-to-end Model 7.3 ratio: the ToR's nics/d times the mesh ratio."""
        return self.nics / self.d * oversubscription(self.tors, self.d, p, self.h).ratio


def rng_sizes(gpus: int, ports: int, *, h: int = 2, gpus_per_server: int = 8) -> list[RngSize]:
    """Fewest ToRs first: every nics the builder accepts under both placements."""
    out = []
    for nics in range(ports // 2 // gpus_per_server * gpus_per_server, 0, -gpus_per_server):
        try:
            n, d = _check_rng(gpus, ports, nics, gpus_per_server)
        except ValueError:
            continue
        size = RngSize(gpus, ports, nics, n, d, h, ())
        p_range = range(max(1, math.ceil(n / d**2)), d + 1)
        out.append(RngSize(gpus, ports, nics, n, d, h, tuple(p for p in p_range if size.model_ratio(p) <= 1)))
    return out


def rng_size(gpus: int, ports: int, *, h: int = 2, gpus_per_server: int = 8) -> RngSize:
    for size in rng_sizes(gpus, ports, h=h, gpus_per_server=gpus_per_server):
        if size.p_feasible:
            return size
    raise ValueError(f"no whole-server RNG of {ports}-port ToRs reaches 1:1 for {gpus} GPUs under Model 7.3")


def counts(topo: Topology, att: Attachment) -> dict:
    """Switches per tier, fabric links (switch to switch, parallel links counted), NIC links, ports."""
    fabric = int(topo.arc_capacity.sum() // 2)
    return {"gpus": att.gpus, "switches": topo.n, "tiers": dict(topo.meta["tiers"]), "fabric_links": fabric,
            "nic_links": att.gpus, "links": fabric + att.gpus, "ports_used": 2 * fabric + att.gpus,
            "ports": topo.n * topo.meta["ports"]}


def _check_rng(gpus: int, ports: int, nics: int, gpus_per_server: int) -> tuple[int, int]:
    """(n, d) of an RNG both placements can serve, or ValueError."""
    d = ports - nics
    if nics < 1 or nics % gpus_per_server or gpus % nics or d < nics:
        raise ValueError(f"{nics} NICs per ToR: need whole servers, G divisible by it, and d = {d} >= it")
    n = gpus // nics
    if n % gpus_per_server or d > n - 1 or (n * d) % 2:
        raise ValueError(f"no simple {d}-regular graph on {n} ToRs in whole rail groups of {gpus_per_server}")
    return n, d
