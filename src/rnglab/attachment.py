"""Attachment: the switch each GPU NIC plugs into (phase3/PLAN.md section 2).

In Phases 1-2 the endpoint was a ToR. In an AI fabric it is a GPU NIC, and many NICs share a
switch. GPU g is NIC rail[g] of server server[g], numbered server-major: g = server *
gpus_per_server + rail, every server with the same NIC count. One NIC takes one switch port of
nic_capacity link units.

Two placements (brief section 4 Phase 3 step 1):
  per_rack: all NICs of a server on one switch, its rack's ToR.
  rail:     switches in groups of gpus_per_server; NIC i of each of a group's servers on the
            group's switch i, its rail leaf (phase0/related-work.md R13, R14).

`attach` sets a Topology's endpoints and capacities from an Attachment: a switch with NICs is an
endpoint and sends at most the sum of its NIC capacity. `switch_traffic` turns GPU-level bytes
into the switch-level Traffic that oversub.lp and oversub.ecmp take:
  - a same-server pair rides the server's scale-up domain (NVLink) and never reaches a NIC;
  - a same-switch pair turns at the switch and never reaches the fabric;
  - bytes scale so the busiest NIC, sending or receiving, runs at line rate.
So r of the result is how far the fabric stretches the transfer past its NIC bound, and r <= 1
means the NICs, not the fabric, set the time.
"""

import dataclasses
from dataclasses import dataclass

import numpy as np

from rnglab.topology import Topology
from rnglab.traffic import GpuTraffic, Traffic


@dataclass(frozen=True, eq=False)
class Attachment:
    gpus: int
    server: np.ndarray  # int32[G], g // gpus_per_server
    rail: np.ndarray  # int32[G], NIC index inside the server, g % gpus_per_server
    switch: np.ndarray  # int32[G], switch node the NIC plugs into
    nic_capacity: float  # NIC bandwidth in fabric link units
    meta: dict  # placement and its parameters

    def __post_init__(self):
        for name in ("server", "rail", "switch"):
            array = np.array(getattr(self, name), dtype=np.int32)
            array.flags.writeable = False
            object.__setattr__(self, name, array)
        if not self.server.size == self.rail.size == self.switch.size == self.gpus > 0:
            raise ValueError("server, rail and switch need one entry per GPU")
        g = np.arange(self.gpus)
        per = self.gpus // (int(self.server[-1]) + 1)
        if not (np.array_equal(self.server, g // per) and np.array_equal(self.rail, g % per)):
            raise ValueError("GPUs must be numbered server-major with the same NIC count per server")
        if self.switch.min() < 0 or self.nic_capacity <= 0:
            raise ValueError("switch ids must be nodes and NICs must have capacity")

    @property
    def gpus_per_server(self) -> int:
        return int(self.rail[-1]) + 1

    @property
    def servers(self) -> int:
        return int(self.server[-1]) + 1

    def switch_capacity(self, n: int) -> np.ndarray:
        """float64[n]: the NIC capacity attached to each node."""
        return np.bincount(self.switch, minlength=n).astype(np.float64) * self.nic_capacity


def per_rack(switches, servers_per_switch: int, *, gpus_per_server: int = 8, nic_capacity: float = 1.0) -> Attachment:
    """Server k's NICs on switches[k // servers_per_switch]."""
    switches = np.asarray(switches, dtype=np.int32)
    gpus = switches.size * servers_per_switch * gpus_per_server
    g = np.arange(gpus)
    meta = {"placement": "per_rack", "gpus_per_server": gpus_per_server, "servers_per_switch": servers_per_switch}
    return Attachment(gpus=gpus, server=g // gpus_per_server, rail=g % gpus_per_server,
                      switch=switches[g // (gpus_per_server * servers_per_switch)], nic_capacity=nic_capacity,
                      meta=meta)


def rail(switches, servers_per_group: int, *, gpus_per_server: int = 8, nic_capacity: float = 1.0) -> Attachment:
    """switches in consecutive groups of gpus_per_server; NIC i of server k sits on switch i of group
    k // servers_per_group, so each switch holds servers_per_group NICs of one rail."""
    switches = np.asarray(switches, dtype=np.int32)
    if switches.size % gpus_per_server:
        raise ValueError(f"{switches.size} switches do not form groups of {gpus_per_server} rails")
    gpus = switches.size * servers_per_group
    g = np.arange(gpus)
    server, nic = g // gpus_per_server, g % gpus_per_server
    meta = {"placement": "rail", "gpus_per_server": gpus_per_server, "servers_per_group": servers_per_group}
    return Attachment(gpus=gpus, server=server, rail=nic,
                      switch=switches[(server // servers_per_group) * gpus_per_server + nic],
                      nic_capacity=nic_capacity, meta=meta)


def attach(topo: Topology, att: Attachment) -> Topology:
    """topo with the switches that hold NICs as its endpoints, each sending its NIC capacity."""
    capacity = att.switch_capacity(topo.n)
    if capacity.size != topo.n:
        raise ValueError("a NIC sits on a node outside the topology")
    endpoint = capacity > 0
    for array in (capacity, endpoint):
        array.flags.writeable = False
    return dataclasses.replace(topo, endpoint=endpoint, capacity=capacity,
                               meta={**topo.meta, "attachment": att.meta})


def switch_traffic(att: Attachment, flows: GpuTraffic) -> Traffic:
    """Switch-level Traffic of `flows`, scaled so the busiest NIC runs at line rate (module docstring).

    rate is the share of the sending switch's NIC capacity, as Traffic defines it, so a topology
    passed through `attach` reads demand = rate * capacity[src] in link units. meta keeps the byte
    split (nvlink, switch_local, fabric) and peak_nic_bytes, the bytes on the busiest NIC: the
    transfer takes peak_nic_bytes / NIC bandwidth at line rate, r times that on the fabric.
    """
    src, dst, size = flows.src, flows.dst, np.asarray(flows.bytes, dtype=np.float64)
    if np.any(src == dst) or np.any(size < 0):
        raise ValueError("a flow from a GPU to itself or with negative bytes")
    nic = att.server[src] != att.server[dst]
    sw_src, sw_dst = att.switch[src], att.switch[dst]
    fabric = nic & (sw_src != sw_dst)
    sent = np.bincount(src[nic], size[nic], minlength=att.gpus)
    received = np.bincount(dst[nic], size[nic], minlength=att.gpus)
    peak = float(max(sent.max(), received.max()))

    n = int(att.switch.max()) + 1
    keys, inverse = np.unique(sw_src[fabric].astype(np.int64) * n + sw_dst[fabric], return_inverse=True)
    pair_bytes = np.bincount(inverse, size[fabric], minlength=keys.size)
    pair_src, pair_dst = np.divmod(keys, n)
    keep = pair_bytes > 0
    pair_src, pair_dst, pair_bytes = pair_src[keep], pair_dst[keep], pair_bytes[keep]
    demand = pair_bytes / peak * att.nic_capacity if peak > 0 else pair_bytes
    rate = demand / att.switch_capacity(n)[pair_src]
    meta = {**flows.meta, "placement": att.meta.get("placement"), "peak_nic_bytes": peak,
            "bytes": {"total": float(size.sum()), "nvlink": float(size[~nic].sum()),
                      "switch_local": float(size[nic & ~fabric].sum()), "fabric": float(size[fabric].sum())}}
    return Traffic(src=_frozen(pair_src, np.int32), dst=_frozen(pair_dst, np.int32), rate=_frozen(rate, np.float64),
                   meta=meta)


def _frozen(values, dtype) -> np.ndarray:
    array = np.array(values, dtype=dtype)
    array.flags.writeable = False
    return array
