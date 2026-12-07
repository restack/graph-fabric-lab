"""ShuffleBox-constrained quasi-random graphs (paper section 6, Figures 4-6, appendices A and B).

The plant, as the paper builds it (phase1/notes/u7.md lists every choice the paper leaves open):

- R rooms with one shuffle panel each. A panel is a row of ShuffleBoxes.
- A ShuffleBox has d_r r-ports of f_r fiber pairs (FPs) and d_c c-ports of f_c FPs. The paper
  sets d_c = f_r = 4 and f_c = d_r = 32 and wires them "full bipartite": r-port i lane j runs to
  c-port j, which holds one FP of every r-port. Which slot of c-port j it takes is open. The
  default, "xor", orders c-port j so that its ShuffleBack pairs r-ports that differ in bit j, so
  an r-port's FPs reach different places as the paper intends. "transpose" puts r-port i in
  slot i of every c-port, so two ShuffleBacked c-ports of one box bridge the same pairs twice.
- A router's d uplinks are d FPs, f_r per r-port, in d / f_r random r-ports of its room's panel.
- Trunks join c-ports of different panels, round(alpha * c_a * c_b / sum(c)) between panels a and
  b, where c is a panel's c-port count (alpha * C * d_c / R for R equal panels, appendix B).
  A trunk joins slot s to slot s.
- Every port without a router or a trunk holds a ShuffleBack: on a c-port it bridges slot 2k with
  2k+1, on an r-port lane 2k with 2k+1.

A fiber path starts at a router lane, runs r-port -> c-port -> (trunk -> c-port) -> r-port, turns
at every ShuffleBack it meets, and ends at another router lane. Its connector count is the number
of ports it visits, so Figure 6 (a), (b) and (c) count 3, 4 and 7. A path over max_connectors is
disabled and a path back to its own router is a self-loop. A second path between two routers
either merges into the first, idle (Phase 1, the default), or with keep_parallel becomes a
parallel link that adds 1 to the arc's capacity. Every idle path leaves an uplink idle, so a
router's link count can fall below d.
"""

from dataclasses import dataclass, replace
from functools import cached_property

import numpy as np

from rnglab.topology import Topology, from_edges

D_R, F_R, D_C, F_C = 32, 4, 4, 32  # paper section 6, p.6
MAX_CONNECTORS = 7  # "We disable paths with over seven connectors" (section 6, p.6)

# FiberPaths.kind codes. LINK carries one unit of an arc's capacity; PARALLEL is a path merged,
# idle, into another between the same routers; SELF_LOOP and TOO_LONG are idle too.
LINK, PARALLEL, SELF_LOOP, TOO_LONG = 0, 1, 2, 3
KINDS = {"link": LINK, "parallel": PARALLEL, "self_loop": SELF_LOOP, "too_long": TOO_LONG}


@dataclass(frozen=True, eq=False)
class Plant:
    """Physical wiring. Box b owns r-ports b*r_ports + i and c-ports b*lanes + j.

    d_r = f_c = r_ports and f_r = d_c = lanes: r-port i lane j runs to c-port j.
    """

    d: int  # uplinks per router, one FP each
    r_ports: int  # d_r: r-ports per ShuffleBox, also f_c, the FPs of a c-port
    lanes: int  # f_r: FPs per r-port, also d_c, the c-ports of a ShuffleBox
    router_room: np.ndarray  # int32[n]
    box_room: np.ndarray  # int32[B]; the room's panel is its boxes
    rport_router: np.ndarray  # int32[B * r_ports], router on the r-port, -1 = ShuffleBack
    cport_peer: np.ndarray  # int32[B * lanes], c-port at the trunk's far end, -1 = ShuffleBack
    slot_rport: np.ndarray  # int32[lanes, r_ports], the r-port wired to slot s of c-port j, same in every box

    @cached_property
    def rport_slot(self) -> np.ndarray:
        """int32[lanes, r_ports], the slot of c-port j that r-port i is wired to."""
        return np.argsort(self.slot_rport, axis=1)

    @property
    def ports_per_box(self) -> int:
        return self.r_ports + self.lanes

    def rport_id(self, rport) -> np.ndarray:
        """Port id of global r-port b*r_ports + i: b*ports_per_box + i."""
        box, i = np.divmod(rport, self.r_ports)
        return box * self.ports_per_box + i

    def cport_id(self, cport) -> np.ndarray:
        """Port id of global c-port b*lanes + j: b*ports_per_box + r_ports + j."""
        box, j = np.divmod(cport, self.lanes)
        return box * self.ports_per_box + self.r_ports + j


@dataclass(frozen=True, eq=False)
class FiberPaths:
    """One row per fiber path, the path between two router lanes. P = n*d/2."""

    fp: np.ndarray  # int32[P, 2], end lanes as r-port * lanes + lane, walk order
    ports: np.ndarray  # int32[P, W], port ids in walk order, -1 padded
    kind: np.ndarray  # int8[P], LINK, PARALLEL, SELF_LOOP or TOO_LONG
    arc: np.ndarray  # int32[P], arc from the lower to the higher router id; -1 unless LINK or PARALLEL

    @cached_property
    def connectors(self) -> np.ndarray:
        return (self.ports >= 0).sum(axis=1)


def build_plant(n: int, d: int, seed: int, *, rooms: int = 10, alpha: float = 1.0, spare: float = 0.0,
                wiring: str = "xor", r_ports: int = D_R, lanes: int = F_R) -> Plant:
    """Random plant: n routers in `rooms` equal rooms (sizes differ by at most 1), each panel
    just large enough for its uplinks plus a `spare` fraction, uplinks on random r-ports,
    balanced random trunks scaled by `alpha` (1 = baseline, 0.5 = biased cabling)."""
    if d % lanes:
        raise ValueError(f"d={d} is not a multiple of f_r={lanes}")
    if r_ports % 2 or lanes % 2:
        raise ValueError("ShuffleBacks bridge FP pairs, so r_ports and lanes must be even")
    rng = np.random.default_rng(seed)
    per_router = d // lanes
    sizes = np.full(rooms, n // rooms)
    sizes[: n % rooms] += 1
    boxes = np.ceil(sizes * per_router * (1 + spare) / r_ports).astype(np.int64)
    box_start = np.concatenate([[0], np.cumsum(boxes)])
    router_start = np.concatenate([[0], np.cumsum(sizes)])

    rport_router = np.full(box_start[-1] * r_ports, -1, dtype=np.int64)
    for room in range(rooms):
        panel = np.arange(box_start[room] * r_ports, box_start[room + 1] * r_ports)
        picked = rng.permutation(panel)[: sizes[room] * per_router]
        rport_router[picked] = np.repeat(np.arange(router_start[room], router_start[room + 1]), per_router)

    cports = boxes * lanes
    trunks = np.rint(alpha * np.outer(cports, cports) / cports.sum()).astype(np.int64)
    np.fill_diagonal(trunks, 0)
    if np.any(trunks.sum(axis=1) > cports):
        raise ValueError(f"trunk counts {trunks.sum(axis=1).tolist()} exceed panel c-ports {cports.tolist()}; "
                         "use fewer rooms or a smaller alpha")
    cport_peer = np.full(box_start[-1] * lanes, -1, dtype=np.int64)
    order = [rng.permutation(np.arange(box_start[r] * lanes, box_start[r + 1] * lanes)) for r in range(rooms)]
    used = np.zeros(rooms, dtype=np.int64)
    for a in range(rooms):
        for b in range(a + 1, rooms):
            m = trunks[a, b]
            ca, cb = order[a][used[a] : used[a] + m], order[b][used[b] : used[b] + m]
            used[a] += m
            used[b] += m
            cport_peer[ca], cport_peer[cb] = cb, ca

    return Plant(
        d=d,
        r_ports=r_ports,
        lanes=lanes,
        router_room=_frozen(np.repeat(np.arange(rooms), sizes)),
        box_room=_frozen(np.repeat(np.arange(rooms), boxes)),
        rport_router=_frozen(rport_router),
        cport_peer=_frozen(cport_peer),
        slot_rport=_frozen(box_wiring(wiring, r_ports, lanes)),
    )


def box_wiring(name: str, r_ports: int = D_R, lanes: int = F_R) -> np.ndarray:
    """int[lanes, r_ports]: the r-port at slot s of c-port j.

    "transpose": slot s holds r-port s on every c-port, so a c-port ShuffleBack bridges r-ports
    2k and 2k+1 whichever c-port it sits on. "xor": slots 2k and 2k+1 of c-port j hold the two
    r-ports that differ only in bit j, so each c-port pairs r-ports along its own bit.
    """
    slot = np.arange(r_ports)
    if name == "transpose":
        return np.tile(slot, (lanes, 1))
    if name == "xor":
        if r_ports & (r_ports - 1) or 1 << lanes > r_ports:
            raise ValueError("xor wiring needs r_ports a power of two with at least `lanes` bits")
        k, b = slot >> 1, slot & 1
        return np.stack([((k >> j) << (j + 1)) | (b << j) | (k & ((1 << j) - 1)) for j in range(lanes)])
    raise ValueError(f"unknown wiring {name!r}")


def trace(plant: Plant, *, max_connectors: int = MAX_CONNECTORS, keep_parallel: bool = False,
          meta: dict | None = None) -> Topology:
    """Follow every fiber path and return the logical router graph.

    keep_parallel keeps every path between two routers as a link of their arc instead of only the
    first. meta gets "plant", "paths" (FiberPaths), "max_connectors" and "keep_parallel" on top of
    the given keys.
    """
    n, lanes = plant.router_room.size, plant.lanes
    owned = np.flatnonzero(plant.rport_router >= 0)
    start = np.repeat(owned, lanes) * lanes + np.tile(np.arange(lanes), owned.size)
    end, ports = _walk(plant, start)

    keep = start < end  # each path is walked from both ends; keep one
    fp = np.stack([start[keep], end[keep]], axis=1)
    ports = _left_align(ports[keep])
    u, v = plant.rport_router[fp // lanes].T
    lo, hi = np.minimum(u, v), np.maximum(u, v)
    connectors = (ports >= 0).sum(axis=1)

    kind = np.full(fp.shape[0], PARALLEL, dtype=np.int8)
    kind[connectors > max_connectors] = TOO_LONG
    kind[(kind == PARALLEL) & (u == v)] = SELF_LOOP
    candidates = np.flatnonzero(kind == PARALLEL)
    if keep_parallel:
        kind[candidates] = LINK
    else:
        _, first = np.unique(lo[candidates] * n + hi[candidates], return_index=True)
        kind[candidates[first]] = LINK

    link = kind == LINK
    topo = from_edges(n, np.stack([lo[link], hi[link]], axis=1))
    arc = np.full(fp.shape[0], -1, dtype=np.int64)
    usable = (kind == LINK) | (kind == PARALLEL)
    arc[usable] = np.searchsorted(topo.arc_src.astype(np.int64) * n + topo.nbr, lo[usable] * n + hi[usable])
    paths = FiberPaths(fp=_frozen(fp), ports=_frozen(ports), kind=_frozen(kind, np.int8), arc=_frozen(arc))
    return replace(topo, meta={**(meta or {}), "plant": plant, "paths": paths, "max_connectors": max_connectors,
                               "keep_parallel": keep_parallel})


def generate(n: int, d: int, seed: int, *, rooms: int = 10, alpha: float = 1.0, spare: float = 0.0,
             wiring: str = "xor", max_connectors: int = MAX_CONNECTORS, keep_parallel: bool = False) -> Topology:
    """The ShuffleBox graph for `graphs.make("shufflebox", ...)`: build_plant, then trace."""
    plant = build_plant(n, d, seed, rooms=rooms, alpha=alpha, spare=spare, wiring=wiring)
    meta = {"generator": "shufflebox", "n": n, "d": d, "seed": seed, "rooms": rooms, "alpha": alpha,
            "spare": spare, "wiring": wiring, "d_r": D_R, "f_r": F_R, "d_c": D_C, "f_c": F_C}
    return trace(plant, max_connectors=max_connectors, keep_parallel=keep_parallel, meta=meta)


def lost_links(topo: Topology, *, ports=(), boxes=(), panels=()) -> np.ndarray:
    """int64[k]: the links that go down when the given ports, ShuffleBoxes or panels fail, as
    `failures.fail(topo, links=...)` takes them (an arc repeated once per lost link).

    A failed port cuts every fiber path through it (an r-port carries f_r paths, a c-port f_c);
    a box fails its ports, a panel (id = room id) its boxes. An arc keeps
    min(capacity, its uncut LINK and PARALLEL paths): a link merged from parallel paths stays up
    while any of them survives, and with keep_parallel each cut path costs one link. A room
    failure cuts the same links as its panel, because every path of a router starts in its own
    room's panel; its routers going down are node failures, failures.fail(nodes=...). topo must
    be the traced graph, not one that fail() returned.
    """
    plant, paths = topo.meta["plant"], topo.meta["paths"]
    failed_box = np.isin(plant.box_room, list(panels))
    failed_box[list(boxes)] = True
    failed = np.repeat(failed_box, plant.ports_per_box)
    failed[list(ports)] = True

    cut = (failed[paths.ports] & (paths.ports >= 0)).any(axis=1)
    usable = paths.arc >= 0
    surviving = np.bincount(paths.arc[usable & ~cut], minlength=topo.nbr.size)
    arcs = np.flatnonzero(topo.arc_src < topo.nbr)  # paths.arc runs from the lower router id
    return np.repeat(arcs, topo.arc_capacity[arcs] - np.minimum(topo.arc_capacity[arcs], surviving[arcs]))


def audit(topo: Topology) -> dict:
    """Re-check the plant and the traced graph, and count where every uplink went.

    Every entry of "violations" is 0 on a correct plant and trace.
    """
    plant, paths = topo.meta["plant"], topo.meta["paths"]
    n, d, lanes = topo.n, plant.d, plant.lanes
    limit = topo.meta["max_connectors"]
    peer, owner = plant.cport_peer, plant.rport_router
    trunked = np.flatnonzero(peer >= 0)
    cport_room = np.repeat(plant.box_room, lanes)
    rport_room = np.repeat(plant.box_room, plant.r_ports)
    on = owner >= 0

    ends = paths.fp.ravel()
    end_router = owner[ends // lanes]
    lanes_lost = np.zeros(n, dtype=np.int64)
    for code in (PARALLEL, SELF_LOOP, TOO_LONG):
        lanes_lost += np.bincount(end_router[np.repeat(paths.kind == code, 2)], minlength=n)
    rooms = int(plant.box_room.max()) + 1  # every room has a panel, not always routers
    trunks = np.zeros((rooms, rooms), dtype=np.int64)
    np.add.at(trunks, (cport_room[trunked], cport_room[peer[trunked]]), 1)
    off_diagonal = trunks[~np.eye(rooms, dtype=bool)] if rooms > 1 else np.zeros(1, dtype=np.int64)
    usable = paths.arc >= 0
    arc_routers = np.stack([topo.arc_src[paths.arc[usable]], topo.nbr[paths.arc[usable]]], axis=1)
    walk_routers = np.sort(owner[paths.fp[usable] // lanes], axis=1)

    violations = {
        "cport_slots_not_full_bipartite": int(np.sum(np.any(np.sort(plant.slot_rport, axis=1)
                                                            != np.arange(plant.r_ports), axis=1))),
        "router_rport_count": int(np.sum(np.bincount(owner[on], minlength=n) != d // lanes)),
        "router_outside_its_room": int(np.sum(plant.router_room[owner[on]] != rport_room[on])),
        "trunk_not_symmetric": int(np.sum(peer[peer[trunked]] != trunked)),
        "trunk_inside_one_room": int(np.sum(cport_room[trunked] == cport_room[peer[trunked]])),
        "enabled_path_over_limit": int(np.sum((paths.connectors > limit) & (paths.kind != TOO_LONG))),
        "lane_not_ending_one_path": int(np.sum(np.bincount(ends, minlength=owner.size * lanes)
                                               != np.repeat(on, lanes))),
        "arc_not_its_path_routers": int(np.sum(np.any(arc_routers != walk_routers, axis=1))),
        "edges_not_links": int(topo.arc_capacity.sum() // 2 - np.sum(paths.kind == LINK)),
        "degree_not_d_minus_idle_lanes": int(np.sum(topo.link_degree != d - lanes_lost)),
    }
    connectors = np.bincount(paths.connectors)
    return {
        "geometry": {"d_r": plant.r_ports, "f_r": lanes, "d_c": lanes, "f_c": plant.r_ports},
        "violations": violations,
        "rooms": rooms,
        "boxes": int(plant.box_room.size),
        "rport_shuffleback_fraction": float(np.mean(~on)),
        "cport_shuffleback_fraction": float(np.mean(peer < 0)),
        "trunks_per_room_pair": [int(off_diagonal.min()), int(off_diagonal.max())],
        "max_connectors_enabled": int(paths.connectors[paths.kind != TOO_LONG].max(initial=0)),
        "connectors_histogram": connectors.tolist(),
        "paths": {name: int(np.sum(paths.kind == code)) for name, code in KINDS.items()},
        "degree": {"mean": float(topo.link_degree.mean()), "min": int(topo.link_degree.min()),
                   "max": int(topo.link_degree.max())},
        "idle_lanes_histogram": np.bincount(d - topo.link_degree).tolist(),
    }


def _walk(plant: Plant, start: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Walk every start lane to the router lane it reaches. Returns the end lanes and int64[S, K],
    the port ids visited in order with -1 where a step visits no port (a c-port ShuffleBack has
    no far c-port, a finished walk has nothing)."""
    lanes, r_ports = plant.lanes, plant.r_ports
    box, i = np.divmod(start // lanes, r_ports)
    lane = start % lanes
    end = np.full(start.size, -1, dtype=np.int64)
    columns = [plant.rport_id(start // lanes)]
    active = np.arange(start.size)
    for _ in range(plant.rport_router.size * lanes + 1):
        if active.size == 0:
            break
        b, j = box[active], lane[active]
        near = b * lanes + j  # r-port i lane j -> c-port j
        slot = plant.rport_slot[j, i[active]]
        far = plant.cport_peer[near]
        back = far < 0  # c-port ShuffleBack: slot s -> slot s^1, back into the same box
        slot = np.where(back, slot ^ 1, slot)  # a trunk keeps the slot
        fbox, fj = np.divmod(np.where(back, near, far), lanes)
        rport = fbox * r_ports + plant.slot_rport[fj, slot]  # c-port fj slot s -> its r-port, lane fj

        step = np.full((start.size, 3), -1, dtype=np.int64)
        step[active, 0] = plant.cport_id(near)
        step[active[~back], 1] = plant.cport_id(far[~back])
        step[active, 2] = plant.rport_id(rport)
        columns.extend(step.T)

        done = plant.rport_router[rport] >= 0
        end[active[done]] = rport[done] * lanes + fj[done]
        box[active], i[active], lane[active] = fbox, rport % r_ports, fj ^ 1  # r-port ShuffleBack: lane j -> j^1
        active = active[~done]
    else:
        raise RuntimeError("a fiber path did not end; the plant is not a set of paths")
    return end, np.stack(columns, axis=1)


def _left_align(ports: np.ndarray) -> np.ndarray:
    order = np.argsort(ports < 0, axis=1, kind="stable")
    aligned = np.take_along_axis(ports, order, axis=1)
    width = int((ports >= 0).sum(axis=1).max(initial=0))
    return aligned[:, :width]


def _frozen(values, dtype=np.int32) -> np.ndarray:
    array = np.array(values, dtype=dtype)
    array.flags.writeable = False
    return array
