"""Datacenter expansion on a ShuffleBox plant (paper appendix A, Figures 15-17).

Growth runs as events on one physical plant, as appendix A describes it (p.15-16):

- A panel lands with every r-port and c-port ShuffleBacked. Its c-ports are then patched to the
  panels already there, and the existing trunks are rebalanced: every landed panel pair (a, b)
  targets round(c_a * c_b / sum(c)) trunks, c a panel's c-port count, the rule
  `shufflebox.build_plant` uses at alpha = 1 (half of each panel for two equal panels, a third
  each for three). Randomly chosen trunks over target are broken; the c-ports they free connect
  to the new panel first, then randomly chosen ShuffleBacked c-ports.
- A rack lands: its ToR takes d / f_r random free r-ports of its panel, one 400G port per
  r-port (phase1/notes/u7.md choice 4).
- With phases, a room's panel is split into stages (logical rooms, p.16): the ToRs of a stage use
  only its boxes, and the next stage's boxes join the plant, as a panel, once the stage is full.

The logical graph after any event is `shufflebox.trace` of `Growth.plant()`. `Plant.box_room` and
`Plant.router_room` hold the stage (panel) id; `Growth.stages` maps it to the physical room.

Choices the paper leaves open, as parameters:
- `picker`: which c-ports of a new panel get trunks. "port" picks single c-ports at random,
  as p.15 reads ("The ports are picked randomly"). "lane_pair" picks c-ports 2k and 2k+1 of a box
  together, so an FP that enters the empty panel by trunk, crosses an r-port ShuffleBack (lane
  j to j^1) and leaves by c-port j^1 always meets a trunk and returns within seven connectors.
- The box wiring (`shufflebox.box_wiring`) and the connector limit are trace's arguments.
"""

from dataclasses import dataclass

import numpy as np

from rnglab.shufflebox import D_R, F_R, Plant, box_wiring

PICKERS = ("port", "lane_pair")


@dataclass(frozen=True)
class Stage:
    """One panel: a whole room, or a phase of a room. Its routers land on its boxes only."""

    room: int
    boxes: int
    routers: int


def stages(rooms: int, tors_per_room: int, d: int, *, first_phase: float | None = None,
           r_ports: int = D_R, lanes: int = F_R) -> list[Stage]:
    """The stages of `rooms` rooms of `tors_per_room` ToRs, each room's panel exactly full when
    its ToRs land (phase1/notes/u7.md choice 3). first_phase splits room 0 in two: the first
    stage takes round(first_phase * boxes) boxes and as many ToRs as fill them."""
    if d % lanes:
        raise ValueError(f"d={d} is not a multiple of f_r={lanes}")
    per_box = r_ports // (d // lanes)
    if r_ports % (d // lanes) or tors_per_room % per_box:
        raise ValueError(f"{tors_per_room} ToRs of {d // lanes} r-ports do not fill whole boxes of {r_ports}")
    boxes = tors_per_room // per_box
    out = [Stage(room, boxes, tors_per_room) for room in range(rooms)]
    if first_phase is not None:
        first = round(first_phase * boxes)
        if not 0 < first < boxes:
            raise ValueError(f"first phase of {first} boxes out of {boxes}")
        out[0:1] = [Stage(0, first, first * per_box), Stage(0, boxes - first, (boxes - first) * per_box)]
    return out


@dataclass(frozen=True)
class PanelPatch:
    """What landing a panel changed. Port ids are shufflebox port ids (box * ports_per_box + j)."""

    stage: int
    changed_ports: np.ndarray  # int64[k], every c-port whose far end changed, both trunk ends
    trunks_broken: int
    trunks_made: int
    shufflebacks_removed: int  # on c-ports of panels that were already there


class Growth:
    """A growing plant. Call land_panel and land_rack in deployment order; plant() snapshots it."""

    def __init__(self, stages: list[Stage], d: int, seed, *, picker: str = "port", wiring: str = "xor",
                 r_ports: int = D_R, lanes: int = F_R):
        if picker not in PICKERS:
            raise ValueError(f"unknown picker {picker!r}")
        self.stages, self.d, self.picker = stages, d, picker
        self.r_ports, self.lanes = r_ports, lanes
        self.slot_rport = box_wiring(wiring, r_ports, lanes)
        self.rng = np.random.default_rng(seed)
        self.box_stage = np.zeros(0, dtype=np.int64)
        self.rport_router = np.zeros(0, dtype=np.int64)
        self.cport_peer = np.zeros(0, dtype=np.int64)
        self.router_stage: list[int] = []
        self.landed: list[int] = []

    def plant(self) -> Plant:
        return Plant(d=self.d, r_ports=self.r_ports, lanes=self.lanes,
                     router_room=np.array(self.router_stage, dtype=np.int32), box_room=self.box_stage.copy(),
                     rport_router=self.rport_router.copy(), cport_peer=self.cport_peer.copy(),
                     slot_rport=self.slot_rport)

    def land_panel(self, stage: int) -> PanelPatch:
        if stage in self.landed:
            raise ValueError(f"stage {stage} already landed")
        old_boxes = self.box_stage.size
        boxes = self.stages[stage].boxes
        self.box_stage = np.concatenate([self.box_stage, np.full(boxes, stage)])
        self.rport_router = np.concatenate([self.rport_router, np.full(boxes * self.r_ports, -1)])
        self.cport_peer = np.concatenate([self.cport_peer, np.full(boxes * self.lanes, -1)])
        before = self.cport_peer.copy()
        self.landed.append(stage)

        cport_stage = np.repeat(self.box_stage, self.lanes)
        landed = np.array(self.landed)
        target = _trunk_targets(np.array([self.stages[s].boxes * self.lanes for s in landed]))
        index = {int(s): i for i, s in enumerate(landed)}
        current = np.zeros_like(target)
        trunked = np.flatnonzero(self.cport_peer >= 0)
        np.add.at(current, ([index[s] for s in cport_stage[trunked]],
                            [index[s] for s in cport_stage[self.cport_peer[trunked]]]), 1)

        freed: dict[int, list[int]] = {int(s): [] for s in landed}
        broken = 0
        for a, b in zip(*np.triu_indices(landed.size, 1)):
            excess = current[a, b] - target[a, b]
            if excess <= 0:
                continue
            ends = trunked[(cport_stage[trunked] == landed[a]) & (cport_stage[self.cport_peer[trunked]] == landed[b])]
            for port in self.rng.choice(ends, size=excess, replace=False):
                peer = self.cport_peer[port]
                self.cport_peer[[port, peer]] = -1
                freed[int(landed[a])].append(int(port))
                freed[int(landed[b])].append(int(peer))
            broken += excess

        queue = {int(s): self._open_cports(int(s), freed[int(s)], old_boxes) for s in landed}
        made = 0
        for a, b in zip(*np.triu_indices(landed.size, 1)):
            missing = target[a, b] - current[a, b]
            if missing <= 0:
                continue
            ends_a = [queue[int(landed[a])].pop() for _ in range(missing)]
            ends_b = [queue[int(landed[b])].pop() for _ in range(missing)]
            self.cport_peer[ends_a], self.cport_peer[ends_b] = ends_b, ends_a
            made += missing

        changed = np.flatnonzero(self.cport_peer != before)
        old = changed[changed < old_boxes * self.lanes]
        return PanelPatch(stage=stage, changed_ports=self._cport_id(changed), trunks_broken=int(broken),
                          trunks_made=int(made), shufflebacks_removed=int(np.sum(before[old] < 0)))

    def land_rack(self) -> np.ndarray:
        """Land the next ToR on the stage it belongs to. Returns the r-port ids it took."""
        router = len(self.router_stage)
        stage = int(np.searchsorted(np.cumsum([s.routers for s in self.stages]), router, side="right"))
        if stage not in self.landed:
            raise ValueError(f"router {router} belongs to stage {stage}, whose panel has not landed")
        boxes = np.flatnonzero(self.box_stage == stage)
        rports = (boxes[:, None] * self.r_ports + np.arange(self.r_ports)).ravel()
        free = rports[self.rport_router[rports] < 0]
        taken = self.rng.choice(free, size=self.d // self.lanes, replace=False)
        self.rport_router[taken] = router
        self.router_stage.append(stage)
        box, i = np.divmod(taken, self.r_ports)
        return box * (self.r_ports + self.lanes) + i

    def _open_cports(self, stage: int, freed: list[int], old_boxes: int) -> list[int]:
        """The c-ports of `stage` that new trunks take, in pop() order: freed ones first, then
        ShuffleBacked ones at random. A new panel under the lane_pair picker hands out c-ports
        2k and 2k+1 of a box back to back."""
        cports = np.flatnonzero(np.repeat(self.box_stage, self.lanes) == stage)
        spare = cports[(self.cport_peer[cports] < 0) & ~np.isin(cports, freed)]
        if self.picker == "lane_pair" and cports[0] >= old_boxes * self.lanes:
            pairs = self.rng.permutation(spare.reshape(-1, 2))
            spare = pairs.ravel()
        else:
            spare = self.rng.permutation(spare)
        return list(spare[::-1]) + list(self.rng.permutation(freed))

    def _cport_id(self, cport) -> np.ndarray:
        box, j = np.divmod(np.asarray(cport, dtype=np.int64), self.lanes)
        return box * (self.r_ports + self.lanes) + self.r_ports + j


def _trunk_targets(cports: np.ndarray) -> np.ndarray:
    """int64[k, k], trunks per landed panel pair: round(c_a c_b / sum(c)), none inside a panel."""
    target = np.rint(np.outer(cports, cports) / cports.sum()).astype(np.int64)
    np.fill_diagonal(target, 0)
    if np.any(target.sum(axis=1) > cports):
        raise ValueError(f"trunk targets {target.sum(axis=1).tolist()} exceed c-ports {cports.tolist()}")
    return target


def deploy(stages: list[Stage], d: int, seed, **options):
    """Yield (event, growth) after every event of the deployment, in order: ("panel", PanelPatch)
    when a stage's panel lands, ("rack", r-port ids) when a ToR lands. A stage's panel lands when
    the previous stage is full."""
    growth = Growth(stages, d, seed, **options)
    for index, stage in enumerate(stages):
        yield ("panel", growth.land_panel(index)), growth
        for _ in range(stage.routers):
            yield ("rack", growth.land_rack()), growth


def model_a1(t: np.ndarray, bounds: list[float]) -> np.ndarray:
    """Model A.1 (appendix A.2, p.16): the matched-uplink fraction at installed fraction t when
    stages end at `bounds` (t_1 < t_2 < ...). The first stage rises as t / t_1; in stage
    [t_1, t_2] it is t_1 / t + (t - t_1) / t_2."""
    t = np.asarray(t, dtype=float)
    ends = np.asarray(bounds, dtype=float)
    k = np.searchsorted(ends, t, side="left")
    k = np.minimum(k, ends.size - 1)
    t2 = ends[k]
    t1 = np.where(k > 0, ends[np.maximum(k - 1, 0)], 0.0)
    with np.errstate(divide="ignore", invalid="ignore"):
        later = t1 / t + (t - t1) / t2
    return np.where(k == 0, t / t2, later)


def beta_star(alpha):
    """Theorem A.1 (appendix A.3, p.17): with two phases in a room, the smallest beta (fraction of
    the room deployed) after which the average degree stays at least alpha * d. The first phase
    then holds beta / alpha of the room."""
    alpha = np.asarray(alpha, dtype=float)
    return alpha * (1 - np.sqrt(1 - alpha)) ** 2
