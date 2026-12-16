"""P3-U16: integer spray and point weights at finite precision (phase3/notes/u16.md section 3).

A *group* is one weighted pick in GraphSwitch: spray (t, s) at source switch s over all of its
fabric links, point (t, u) at u over its next hops toward t. An oversub.Split gives each group's
shares x_i (sum 1). htsim_export.write_weights classifies a group as

  E  even: every share within 1e-12 of the even split. No line, so htsim keeps weight 1 on
     every candidate.
  U  uniform subset: the positive per-link shares equal within relative 1e-9. Weight 1 on them.
  W  weighted: the rest, the only class precision touches.

and writes a W group as rint(x_i * scale) per link, leaving out zeros. `scale_table(bits=b)` is that
rule at scale 2^b ("scale-b"); `slot_table(bits=b)` fills exactly 2^b WCMP slots per W group by
largest remainder ("slots-b"), ties to the larger share, then to `tie_key`. E and U groups are the
same in both. A *table* maps ("spray" | "point", t, u) to {neighbour: weight} for the written
lines; a group absent from it keeps weight 1 on every candidate.

htsim reads a line's "v:w" with std::stoul, gives every link to v weight w, and picks the
candidate whose cumulative weight first exceeds hash mod the total, so a link's odds are its
weight over the group total. `parse_weights` reads a file the same way (stricter: decimal tokens
only, no duplicates) and `replay_split` turns a table back into the Split those odds realize, so the
fluid replay uses the integers htsim reads and nothing is rounded twice.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from rnglab.htsim_export import WEIGHTS_FORMAT
from rnglab.oversub import Split, even_split
from rnglab.routing import Routing
from rnglab.topology import Topology

EVEN_ATOL = 1e-12  # htsim_export._weight_line and write_weights
UNIFORM_RTOL = 1e-9
UINT32_MAX = (1 << 32) - 1
MASK64 = (1 << 64) - 1
KINDS = ("spray", "point")

Key = tuple[str, int, int]  # (kind, destination switch t, deciding switch u)
Table = dict[Key, dict[int, int]]


@dataclass(frozen=True)
class Group:
    """One group's candidates (neighbour switches, in GraphSwitch's port order) and shares."""

    kind: str
    t: int
    u: int
    neighbours: np.ndarray  # int[k]
    share: np.ndarray  # float64[k], per arc, the Split's value
    capacity: np.ndarray  # int[k], parallel links per arc


def require_simple(topo: Topology) -> None:
    """The slot rule counts one slot per link and the replay maps one neighbour to one arc."""
    if np.any(topo.arc_capacity != 1):
        raise ValueError("P3-U16 assumes one link per neighbour; this topology has parallel links")


def groups(topo: Topology, routing: Routing, split: Split):
    """Every group of `split` in write_weights order: spray by source then destination row, point
    by destination row then node."""
    if routing.first_hop == "all_neighbors":
        for s in range(topo.n):
            if routing.dst_index[s] < 0:
                continue
            deg = int(topo.degree[s])
            arcs = np.arange(topo.indptr[s], topo.indptr[s + 1])
            for row, t in enumerate(routing.destinations.tolist()):
                if t != s:
                    yield Group("spray", t, s, topo.nbr[arcs], split.spray[s, row, :deg], topo.arc_capacity[arcs])
    for row, t in enumerate(routing.destinations.tolist()):
        hops = routing.next_hop[row]
        for u in np.flatnonzero((hops >= 0).any(axis=1)).tolist():
            valid = hops[u] >= 0
            heads = hops[u][valid]
            arcs = topo.indptr[u] + np.searchsorted(topo.neighbors(u), heads)
            yield Group("point", t, u, heads, split.point[row, u][valid], topo.arc_capacity[arcs])


def classify(group: Group, even: np.ndarray) -> str:
    """E, U or W, as write_weights decides (`even` is the group's even-split shares)."""
    if np.allclose(group.share, even, rtol=0, atol=EVEN_ATOL):
        return "E"
    per_link = group.share / group.capacity
    used = per_link > 0
    if np.allclose(per_link[used], per_link[used].max(), rtol=UNIFORM_RTOL, atol=0):
        return "U"
    return "W"


def scale_weights(per_link: np.ndarray, bits: int) -> np.ndarray:
    """Scale-b weights of a W group: rint(x * 2^b), half to even."""
    return np.rint(per_link * float(1 << bits)).astype(np.int64)


def slot_weights(per_link: np.ndarray, bits: int, tie: np.ndarray) -> np.ndarray:
    """Slots-b weights of a W group: exactly 2^b slots by largest remainder among positive shares;
    ties to the larger share, then to the smaller `tie` key."""
    slots = 1 << bits
    positive = per_link > 0
    quota = np.where(positive, per_link / per_link[positive].sum() * slots, 0.0)
    weight = np.floor(quota).astype(np.int64)
    left = slots - int(weight.sum())
    if left < 0 or left > int(positive.sum()):
        raise ValueError(f"slot apportionment left {left} slots for {int(positive.sum())} positive links")
    candidates = np.flatnonzero(positive)
    remainder = quota[candidates] - weight[candidates]
    order = np.lexsort((tie[candidates], -per_link[candidates], -remainder))
    weight[candidates[order[:left]]] += 1
    return weight


def tie_key(t: int, u: int, v: np.ndarray) -> np.ndarray:
    """A fixed 64-bit mix of (t, u, v) (splitmix64 finalizer), so slot ties do not favour low ids."""
    out = []
    for x in np.asarray(v).tolist():
        z = ((t << 42) ^ (u << 21) ^ int(x)) & MASK64
        z = (z + 0x9E3779B97F4A7C15) & MASK64
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & MASK64
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & MASK64
        out.append(z ^ (z >> 31))
    return np.array(out, dtype=np.uint64)


def table(topo: Topology, routing: Routing, split: Split, interpretation: str, bits: int) -> tuple[Table, dict]:
    """The weights file a precision writes, as a table, and per-class group counts.
    interpretation: scale (write_weights at scale 2^bits) or slots."""
    if interpretation not in ("scale", "slots"):
        raise ValueError(f"unknown interpretation {interpretation!r}")
    require_simple(topo)
    even = even_split(topo, routing)
    out: Table = {}
    classes = {f"{k}_{c}": 0 for k in KINDS for c in "EUW"}
    for g in groups(topo, routing, split):
        e = (even.spray[g.u, routing.dst_index[g.t], : g.neighbours.size] if g.kind == "spray"
             else even.point[routing.dst_index[g.t], g.u][: g.neighbours.size])
        c = classify(g, e)
        classes[f"{g.kind}_{c}"] += 1
        if c == "E":
            continue
        per_link = g.share / g.capacity
        if c == "U":
            weight = (per_link > 0).astype(np.int64)
        elif interpretation == "scale":
            weight = scale_weights(per_link, bits)
        else:
            weight = slot_weights(per_link, bits, tie_key(g.t, g.u, g.neighbours))
        keep = weight > 0
        if not keep.any():
            raise ValueError(f"{g.kind} group (t={g.t}, u={g.u}) rounds to all zero at {interpretation}-{bits}")
        out[(g.kind, g.t, g.u)] = dict(zip(g.neighbours[keep].tolist(), weight[keep].tolist()))
    return out, classes


def write_table(path: Path, tab: Table, n: int, comment: str) -> None:
    """Write `tab` as htsim_graph -weights format 1, spray lines by (source, t) and point lines by
    (t, node), the order write_weights uses for a Spraypoint routing whose rows are in switch order."""
    lines = [f"# {comment}", f"htsim-weights {WEIGHTS_FORMAT}", f"switches {n}"]
    for kind in KINDS:
        keys = sorted((k for k in tab if k[0] == kind), key=(lambda k: (k[2], k[1])) if kind == "spray" else None)
        lines.append(f"{kind} {len(keys)}")
        lines += [f"{t} {u} " + " ".join(f"{v}:{w}" for v, w in tab[(kind, t, u)].items()) for kind, t, u in keys]
    Path(path).write_text("\n".join(lines) + "\n")


def parse_weights(path: Path, n: int) -> Table:
    """Read a weights file as GraphTopology::loadWeights does. Raises on anything it would reject
    and, more strictly, on non-decimal tokens, values above 2^32 - 1 and repeated lines or neighbours."""
    rows = [line for line in Path(path).read_text().splitlines() if line and not line.startswith("#")]
    pos = 0

    def expect(word: str) -> int:
        nonlocal pos
        parts = rows[pos].split() if pos < len(rows) else []
        if len(parts) != 2 or parts[0] != word or not parts[1].isdigit():
            raise ValueError(f"{path}: expected '{word} <count>' at line {pos}")
        pos += 1
        return int(parts[1])

    if expect("htsim-weights") != WEIGHTS_FORMAT:
        raise ValueError(f"{path}: only weights format {WEIGHTS_FORMAT} is supported")
    if expect("switches") != n:
        raise ValueError(f"{path}: switch count differs from the graph's")
    out: Table = {}
    for kind in KINDS:
        for _ in range(expect(kind)):
            if pos >= len(rows):
                raise ValueError(f"{path}: {kind} section ends early")
            words = rows[pos].split()
            pos += 1
            if len(words) < 2 or not words[0].isdigit() or not words[1].isdigit():
                raise ValueError(f"{path}: bad {kind} line {words}")
            t, u = int(words[0]), int(words[1])
            if t >= n or u >= n or (kind, t, u) in out:
                raise ValueError(f"{path}: bad or repeated {kind} line ({t}, {u})")
            weights: dict[int, int] = {}
            for entry in words[2:]:
                v, colon, w = entry.partition(":")
                if not colon or not v.isdigit() or not w.isdigit() or int(w) > UINT32_MAX or int(v) in weights:
                    raise ValueError(f"{path}: bad entry {entry!r} on {kind} line ({t}, {u})")
                weights[int(v)] = int(w)
            out[(kind, t, u)] = weights
    if pos != len(rows):
        raise ValueError(f"{path}: {len(rows) - pos} lines after the point section")
    return out


def validate(tab: Table, topo: Topology, routing: Routing) -> None:
    """Raise where htsim_graph would abort: a neighbour outside the group's candidates, a group
    total of 0 or above 2^32 - 1 (GraphSwitch::cumulative), or a destination that is no route row."""
    for (kind, t, u), weights in tab.items():
        if t == u or routing.dst_index[t] < 0:
            raise ValueError(f"{kind} line ({t}, {u}): not a routed destination")
        if kind == "spray":
            if routing.first_hop != "all_neighbors":
                raise ValueError("spray lines need a spraying routing")
            candidates = topo.neighbors(u)
        else:
            hops = routing.next_hop[routing.dst_index[t], u]
            candidates = hops[hops >= 0]
        outside = set(weights) - set(candidates.tolist())
        if outside:
            raise ValueError(f"{kind} line ({t}, {u}): neighbours {sorted(outside)} are not candidates")
        arcs = topo.indptr[u] + np.searchsorted(topo.neighbors(u), list(weights))
        total = sum(w * int(c) for w, c in zip(weights.values(), topo.arc_capacity[arcs].tolist()))
        if total <= 0 or total > UINT32_MAX:
            raise ValueError(f"{kind} line ({t}, {u}): weight total {total}")


def replay_split(tab: Table, topo: Topology, routing: Routing) -> Split:
    """The Split a table realizes: listed groups at weight * links / total per arc, the rest even."""
    even = even_split(topo, routing)
    spray, point = even.spray.copy(), even.point.copy()
    for (kind, t, u), weights in tab.items():
        row = routing.dst_index[t]
        if kind == "spray":
            nbrs = topo.neighbors(u)
            w = np.array([weights.get(v, 0) for v in nbrs.tolist()], dtype=np.float64)
            w *= topo.arc_capacity[topo.indptr[u] : topo.indptr[u + 1]]
            spray[u, row, :] = 0.0
            spray[u, row, : nbrs.size] = w / w.sum()
        else:
            hops = routing.next_hop[row, u]
            valid = hops >= 0
            arcs = topo.indptr[u] + np.searchsorted(topo.neighbors(u), hops[valid])
            w = np.array([weights.get(v, 0) for v in hops[valid].tolist()], dtype=np.float64)
            w *= topo.arc_capacity[arcs]
            point[row, u, :] = 0.0
            point[row, u, : valid.sum()] = w / w.sum()
    return Split(spray=spray, point=point, meta={"source": "table"})


def table_digest(tab: Table) -> str:
    """sha256 of a table's canonical text, independent of file comments and line order."""
    h = hashlib.sha256()
    for key in sorted(tab):
        h.update(f"{key[0]} {key[1]} {key[2]} ".encode())
        h.update(" ".join(f"{v}:{w}" for v, w in sorted(tab[key].items())).encode())
        h.update(b"\n")
    return h.hexdigest()


def file_digest(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def support_stats(routing: Routing, full: Split, hat: Split, pairs, through: np.ndarray, tab: Table,
                  bits: int) -> dict:
    """Support loss and moved share of `hat` against `full` over the groups that carry flow.

    pairs: oversub._Commodities of the demand (its spraying pairs pair_src, pair_row, pair_amount);
    through: oversub.split_load(full).through, row t's flow entering each node, the flow of a point
    group. A dropped entry has a positive share in `full` and none in `hat`."""
    parts = {}
    if full.spray.size:
        src, row = pairs.pair_src, pairs.pair_row
        x = full.spray[src, row]  # padding past a switch's degree is 0 in every Split
        parts["spray"] = (x, hat.spray[src, row], np.ones(x.shape, dtype=bool), pairs.pair_amount)
    rows_, nodes = np.nonzero(through > 0)
    keep = routing.destinations[rows_] != nodes
    rows_, nodes = rows_[keep], nodes[keep]
    parts["point"] = (full.point[rows_, nodes], hat.point[rows_, nodes], routing.next_hop[rows_, nodes] >= 0,
                      through[rows_, nodes])
    out = {}
    for kind, (x, y, ok, flow) in parts.items():
        x, y = np.where(ok, x, 0.0), np.where(ok, y, 0.0)
        dropped = (x > 0) & (y == 0)
        total = float(flow.sum())
        lost = (flow * np.where(dropped, x, 0.0).sum(axis=1)).sum()
        moved = (flow * 0.5 * np.abs(y - x).sum(axis=1)).sum()
        out[kind] = {
            "groups": int(x.shape[0]),
            "entries_positive": int((x > 0).sum()),
            "entries_dropped": int(dropped.sum()),
            "groups_with_drop": int(dropped.any(axis=1).sum()),
            "dropped_flow_fraction": float(lost / total) if total else 0.0,
            "moved_flow_fraction": float(moved / total) if total else 0.0,
            "max_dropped_share": float(np.where(dropped, x, 0.0).max(initial=0.0)),
            "max_share_error": float(np.abs(y - x).max(initial=0.0)),
            "flow": total,
        }
    weights = [w for line in tab.values() for w in line.values()]
    totals = [sum(line.values()) for line in tab.values()]
    out["weights"] = {"lines": {k: sum(1 for key in tab if key[0] == k) for k in KINDS},
                      "entries": len(weights), "max": max(weights, default=0),
                      "at_or_above_2_to_bits": sum(1 for w in weights if w >= 1 << bits),
                      "total_min": min(totals, default=0), "total_max": max(totals, default=0)}
    return out


def free_bsd_hash(target1: int, target2: int = 0, target3: int = 0) -> int:
    """uet-htsim's freeBSDHash (datacenter/fat_tree_switch.h), the hash GraphSwitch picks with:
    hash(flow id, packet entropy, switch salt); a switch's salt is hash(switch, -seed, 0x5eed)."""
    m = 0xFFFFFFFF
    a, b, c = (0x9E3779B9 + target1) & m, (0x9E3779B9 + target3) & m, target2 & m
    for sa, sb, sc in ((13, 8, 13), (12, 16, 5), (3, 10, 15)):  # MIX(a, b, c)
        a = ((a - b - c) & m) ^ (c >> sa)
        b = ((b - c - a) & m) ^ ((a << sb) & m)
        c = ((c - a - b) & m) ^ (b >> sc)
    return c


def predicted_picks(weights: list[int], flow_id: int, entropies, salt: int) -> np.ndarray:
    """Candidate index GraphSwitch picks for each entropy, from the integer weights in port order."""
    cum = np.cumsum(np.asarray(weights, dtype=np.int64))
    r = np.array([free_bsd_hash(flow_id, int(e), salt) for e in entropies], dtype=np.int64) % int(cum[-1])
    return np.searchsorted(cum, r, side="right")
