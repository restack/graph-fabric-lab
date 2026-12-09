"""Run a Topology and Routing in uet-htsim: write the graph and a connection matrix, run
`htsim_graph`, parse what it measured.

htsim_graph is upstream uet-htsim (third_party/uet-htsim/COMMIT) plus the GraphSwitch overlay in
third_party/uet-htsim/overlay, built by third_party/uet-htsim/build.sh. The graph file is format 1
of overlay/graph_topology.h:

  switches, first_hop       Topology.n and Routing.first_hop
  links                     one line per physical link, so an arc with arc_capacity c appears c
                            times; link i is directed links 2i (u -> v, u < v) and 2i + 1
  hosts                     the switch and NIC speed (link units) of every host; host h's uplink
                            is directed link 2L + 2h and its downlink 2L + 2h + 1
  routes                    "t u v..." for every destination row t and node u with next hops

A host is one NIC. `Hosts` carries what htsim needs of an attachment: the switch and speed per
host. `hosts_per_switch` puts the same number of hosts on every endpoint, numbered switch-major;
a GPU attachment (phase3/PLAN.md section 2) maps to Hosts(switch=Attachment.switch, speed=
nic_capacity) the same way.

Switches pick among candidates by hash(flow id, packet entropy, switch salt), weighted per link;
see overlay/graph_switch.h for the rule and `run` for the transport modes. `write_weights` writes an
oversub.Split as the weights file of overlay/graph_topology.h (format 1):

  spray     "t s v:w..." for every pair whose shares are not the even split, at source switch s
  point     "t u v:w..." for every (destination, node) likewise

A row's integer weights are its shares per link times `scale`, rounded; a row whose nonzero shares
are equal per link is written as weight 1 on each of those links, so an even row is exactly the
unweighted hash mod the candidate count. Rows left out keep weight 1 everywhere.
"""

import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from rnglab.oversub import Split, even_split
from rnglab.routing import Routing
from rnglab.topology import Topology

FORMAT = 1
WEIGHTS_FORMAT = 1
HTSIM_DIR = Path(__file__).resolve().parents[2] / "third_party" / "uet-htsim"
BINARY = HTSIM_DIR / "build" / "htsim_graph"


@dataclass(frozen=True, eq=False)
class Hosts:
    switch: np.ndarray  # int32[H], the switch each host's NIC attaches to
    speed: np.ndarray  # float64[H], NIC speed in link units


@dataclass(frozen=True, eq=False)
class Links:
    """The directed links of an exported graph, in htsim_graph's numbering."""

    arc: np.ndarray  # int64[2L], the Topology arc of each fabric directed link
    tail: np.ndarray  # int32[D], D = 2L + 2H: switch, or -1 for a host uplink's tail
    head: np.ndarray  # int32[D]: switch, or -1 for a host downlink's head
    host: np.ndarray  # int32[D]: the host of a host link, -1 on fabric links
    capacity: np.ndarray  # float64[D], link units

    @property
    def fabric(self) -> int:
        return self.arc.size

    def uplink(self, host) -> np.ndarray:
        return self.fabric + 2 * np.asarray(host)

    def downlink(self, host) -> np.ndarray:
        return self.fabric + 2 * np.asarray(host) + 1


@dataclass(frozen=True, eq=False)
class SimResult:
    header: dict  # transport, lb, paths, linkspeed_bps, mtu, bdp_pkt, rtt_ps, queue_bytes, end_ps, events, wall_s, window_ps
    src: np.ndarray  # int32[F], host
    dst: np.ndarray  # int32[F], host
    size: np.ndarray  # int64[F] bytes, 0 for a flow that never ends
    start_us: np.ndarray  # float64[F], -1 when a trigger starts it
    finish_ps: np.ndarray  # int64[F], -1 if it did not finish
    rx_window: np.ndarray  # int64[F][2], delivered wire bytes at the window's start and end
    rx_end: np.ndarray  # int64[F], delivered wire bytes when the run stopped
    link_bytes: np.ndarray  # int64[D], bytes that crossed each directed link inside the window
    trace: np.ndarray  # int64[K, 4] over the whole run (with -trace): flow, directed link, data
    # packets that crossed it (trimmed headers included, so counts follow paths), and untrimmed ones

    @property
    def window_s(self) -> float:
        a, b = self.header["window_ps"]
        return (b - a) * 1e-12

    def rate(self) -> np.ndarray:
        """float64[F], each flow's goodput inside the window in link units: wire bits of the
        unique data packets its sink delivered in order, over the link speed."""
        bits = 8.0 * (self.rx_window[:, 1] - self.rx_window[:, 0])
        return bits / self.window_s / self.header["linkspeed_bps"]

    def utilization(self, links: Links) -> np.ndarray:
        """float64[D], window bytes per directed link over what the link could carry. Host
        downlinks count before a trim at their queue, so they can read high under incast."""
        return 8.0 * self.link_bytes / self.window_s / (self.header["linkspeed_bps"] * links.capacity)


def hosts_per_switch(topo: Topology, count: int, speed: float = 1.0) -> Hosts:
    """`count` hosts on every endpoint switch, numbered switch-major."""
    switches = np.repeat(np.flatnonzero(topo.endpoint), count).astype(np.int32)
    return Hosts(switch=switches, speed=np.full(switches.size, float(speed)))


def links(topo: Topology, hosts: Hosts) -> Links:
    """The directed links write_graph exports, in its order."""
    up = np.flatnonzero(topo.arc_src < topo.nbr)
    fabric_up = np.repeat(up, topo.arc_capacity[up])
    arc = np.stack([fabric_up, topo.rev[fabric_up]], axis=1).ravel().astype(np.int64)
    h = hosts.switch.size
    tail = np.concatenate([topo.arc_src[arc], np.stack([np.full(h, -1), hosts.switch], axis=1).ravel()])
    head = np.concatenate([topo.nbr[arc], np.stack([hosts.switch, np.full(h, -1)], axis=1).ravel()])
    host = np.concatenate([np.full(arc.size, -1), np.repeat(np.arange(h), 2)])
    capacity = np.concatenate([np.ones(arc.size), np.repeat(hosts.speed, 2)])
    return Links(arc=arc, tail=tail.astype(np.int32), head=head.astype(np.int32), host=host.astype(np.int32),
                 capacity=capacity)


def max_switch_hops(routing: Routing) -> int:
    """Switch-to-switch hops on the longest routing path, an upper bound for spraying routings
    (one spray hop plus the deepest pointing path)."""
    rows, n, _ = routing.next_hop.shape
    valid = routing.next_hop >= 0
    targets = np.where(valid, routing.next_hop, 0)
    depth = np.zeros((rows, n), dtype=np.int64)
    index = np.arange(rows)[:, None, None]
    for _ in range(n + 1):
        fresh = np.where(valid, depth[index, targets] + 1, 0).max(axis=2)
        if np.array_equal(fresh, depth):
            break
        depth = fresh
    else:
        raise ValueError("pointing graph has a cycle")
    return int(depth.max()) + (1 if routing.first_hop == "all_neighbors" else 0)


def write_graph(path: Path, topo: Topology, routing: Routing, hosts: Hosts) -> Links:
    if np.any(routing.dst_index[hosts.switch] < 0):
        raise ValueError("a host sits on a switch that is not a routing destination")
    exported = links(topo, hosts)
    fabric = exported.arc[0::2]
    lines = [f"# rnglab.htsim_export, {routing.meta.get('routing')} on {topo.meta.get('generator', topo.meta)}",
             f"htsim-graph {FORMAT}", f"switches {topo.n}", f"first_hop {routing.first_hop}",
             f"max_switch_hops {max_switch_hops(routing)}", f"links {fabric.size}"]
    lines += [f"{u} {v}" for u, v in zip(topo.arc_src[fabric].tolist(), topo.nbr[fabric].tolist())]
    lines.append(f"hosts {hosts.switch.size}")
    lines += [f"{s} {x:g}" for s, x in zip(hosts.switch.tolist(), hosts.speed.tolist())]
    route_lines = []
    for row, t in enumerate(routing.destinations.tolist()):
        hops = routing.next_hop[row]
        for u in np.flatnonzero((hops >= 0).any(axis=1)).tolist():
            route_lines.append(f"{t} {u} " + " ".join(map(str, hops[u][hops[u] >= 0].tolist())))
    lines.append(f"routes {len(route_lines)}")
    lines += route_lines
    Path(path).write_text("\n".join(lines) + "\n")
    return exported


def write_weights(path: Path, topo: Topology, routing: Routing, split: Split, *, scale: int = 1 << 16,
                  every_row: bool = False) -> dict:
    """Write `split` as htsim_graph -weights input. every_row writes even rows too (as weight 1
    per link), which exercises the weighted pick with the unweighted outcome. Returns row counts."""
    even = even_split(topo, routing)
    counts = {"spray": 0, "point": 0}
    sections = {"spray": [], "point": []}
    if routing.first_hop == "all_neighbors":
        for s in range(topo.n):
            if routing.dst_index[s] < 0:
                continue
            deg = int(topo.degree[s])
            arcs = np.arange(topo.indptr[s], topo.indptr[s + 1])
            for row, t in enumerate(routing.destinations.tolist()):
                if t == s:
                    continue
                share = split.spray[s, row, :deg]
                if every_row or not np.allclose(share, even.spray[s, row, :deg], rtol=0, atol=1e-12):
                    sections["spray"].append(_weight_line(t, s, topo.nbr[arcs], share, topo.arc_capacity[arcs], scale))
    for row, t in enumerate(routing.destinations.tolist()):
        hops = routing.next_hop[row]
        for u in np.flatnonzero((hops >= 0).any(axis=1)).tolist():
            valid = hops[u] >= 0
            share = split.point[row, u][valid]
            if every_row or not np.allclose(share, even.point[row, u][valid], rtol=0, atol=1e-12):
                links = topo.arc_capacity[_arcs(topo, u, hops[u][valid])]
                sections["point"].append(_weight_line(t, u, hops[u][valid], share, links, scale))
    lines = [f"# rnglab.htsim_export, split {split.meta.get('source')}", f"htsim-weights {WEIGHTS_FORMAT}",
             f"switches {topo.n}"]
    for kind in ("spray", "point"):
        counts[kind] = len(sections[kind])
        lines.append(f"{kind} {counts[kind]}")
        lines += sections[kind]
    Path(path).write_text("\n".join(lines) + "\n")
    return counts


def _arcs(topo: Topology, u: int, heads: np.ndarray) -> np.ndarray:
    return topo.indptr[u] + np.searchsorted(topo.neighbors(u), heads)


def _weight_line(t: int, u: int, heads: np.ndarray, share: np.ndarray, links: np.ndarray, scale: int) -> str:
    """'t u v:w ...' with w the per-link weight; equal nonzero per-link shares become 1."""
    per_link = share / links
    used = per_link > 0
    if np.allclose(per_link[used], per_link[used].max(), rtol=1e-9, atol=0):
        weight = used.astype(np.int64)
    else:
        weight = np.rint(per_link * scale).astype(np.int64)
    keep = weight > 0
    return f"{t} {u} " + " ".join(f"{v}:{w}" for v, w in zip(heads[keep].tolist(), weight[keep].tolist()))


def write_matrix(path: Path, hosts: int, src, dst, size, start_us=0) -> None:
    """Upstream's connection matrix; flow i gets id i + 1. size 0 never ends; start in whole
    microseconds (UecSrc truncates it)."""
    src, dst = np.asarray(src), np.asarray(dst)
    size = np.broadcast_to(np.asarray(size, dtype=np.int64), src.shape)
    start = np.broadcast_to(np.asarray(start_us, dtype=np.int64), src.shape)
    if np.any(src == dst):
        raise ValueError("a flow from a host to itself")
    if np.any(size > np.iinfo(np.int32).max):
        raise ValueError("upstream reads size as an int")
    lines = [f"Nodes {hosts}", f"Connections {src.size}"]
    lines += [f"{s}->{d} id {i + 1} start {t} size {b}"
              for i, (s, d, t, b) in enumerate(zip(src.tolist(), dst.tolist(), start.tolist(), size.tolist()))]
    Path(path).write_text("\n".join(lines) + "\n")


def run(graph: Path, matrix: Path, out: Path, *, transport: str = "uec", lb: str = "single", paths: int = 256,
        end_us: float = 1000, window_us: tuple[float, float] | None = None, trace: bool = False, seed: int = 1,
        weights: Path | None = None, extra: tuple[str, ...] = (), binary: Path = BINARY) -> SimResult:
    """Run htsim_graph once and parse its output. lb: single (one entropy per connection, one
    path), flowlet (new entropy after an idle gap), oblivious / reps / bitmap / mixed (upstream's
    per-packet sprayers over `paths` entropy values). RoCE and DCQCN take single only. weights: a
    write_weights file; the entropy then draws links with those odds per flow, flowlet or packet."""
    if not binary.exists():
        raise FileNotFoundError(f"{binary} is missing; run {HTSIM_DIR / 'build.sh'}")
    stale = [p.name for p in (HTSIM_DIR / "overlay").iterdir() if p.stat().st_mtime > binary.stat().st_mtime]
    if binary == BINARY and stale:
        raise RuntimeError(f"{binary} is older than overlay/{', '.join(sorted(stale))}; run {HTSIM_DIR / 'build.sh'}")
    args = [str(binary), "-graph", str(graph), "-tm", str(matrix), "-o", str(out), "-transport", transport,
            "-lb", lb, "-paths", str(paths), "-end_us", str(end_us), "-seed", str(seed)]
    if window_us is not None:
        args += ["-window_us", str(window_us[0]), str(window_us[1])]
    if trace:
        args.append("-trace")
    if weights is not None:
        args += ["-weights", str(weights)]
    args += list(extra)
    t0 = time.perf_counter()
    done = subprocess.run(args, capture_output=True, text=True)
    if done.returncode != 0:
        tail = "\n".join((done.stdout + done.stderr).strip().splitlines()[-20:])
        raise RuntimeError(f"htsim_graph exited {done.returncode}:\n{tail}")
    result = parse(out)
    result.header["process_s"] = time.perf_counter() - t0
    return result


def parse(path: Path) -> SimResult:
    lines = Path(path).read_text().splitlines()
    if lines[0] != f"htsim-graph-result {FORMAT}":
        raise ValueError(f"{path}: not an htsim_graph result")
    header: dict = {}
    pos = 1
    while not lines[pos].startswith("flows "):
        words = lines[pos].split()
        if words[0] == "window_ps":
            header["window_ps"] = (int(words[1]), int(words[2]))
        else:
            for key, value in zip(words[0::2], words[1::2]):
                header[key] = _number(value)
        pos += 1
    count = int(lines[pos].split()[1])
    flows = np.array([line.split() for line in lines[pos + 1 : pos + 1 + count]], dtype=np.float64).reshape(-1, 9)
    pos += 1 + count
    count = int(lines[pos].split()[1])
    link_bytes = np.array(lines[pos + 1 : pos + 1 + count], dtype=np.int64)
    pos += 1 + count
    count = int(lines[pos].split()[1])
    trace = np.array([line.split() for line in lines[pos + 1 : pos + 1 + count]], dtype=np.int64).reshape(-1, 4)
    return SimResult(header=header, src=flows[:, 1].astype(np.int32), dst=flows[:, 2].astype(np.int32),
                     size=flows[:, 3].astype(np.int64), start_us=flows[:, 4], finish_ps=flows[:, 5].astype(np.int64),
                     rx_window=flows[:, 6:8].astype(np.int64), rx_end=flows[:, 8].astype(np.int64),
                     link_bytes=link_bytes, trace=trace)


def _number(text: str):
    try:
        return int(text)
    except ValueError:
        try:
            return float(text)
        except ValueError:
            return text
