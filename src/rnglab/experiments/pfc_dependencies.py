"""P3-U13. Static channel dependencies and observed RoCE/PFC queue retention."""

import hashlib
import json
import tempfile
from collections import defaultdict, deque
from pathlib import Path

import networkx as nx
import numpy as np

from rnglab import htsim_collectives as hc
from rnglab import htsim_export as hx
from rnglab.experiments import htsim_transport as u4
from rnglab.experiments.htsim_validation import _illegal, _multipath

BASELINE = "p3u4-transport/20261208T052445Z-c4f3b90/result.json"


def turns(links, routing, pairs):
    """One reachable (source, target) witness per ordered pair of directed physical links.

    After injection only the destination and incoming link matter. Visit each such
    state once, including returns to a source. The routing must have terminating
    point DAGs (checked by max_switch_hops and the missing successor check).
    """
    hx.max_switch_hops(routing)
    sources = defaultdict(set)
    for s, t in pairs:
        if s != t:
            sources[int(t)].add(int(s))
    ports = defaultdict(list)
    neighbors = defaultdict(list)
    heads = links.head[:links.fabric].tolist()
    for i, (u, v) in enumerate(zip(links.tail[:links.fabric].tolist(), heads)):
        ports[u, v].append(i)
        neighbors[u].append(i)

    out = {}
    for t in sorted(sources):
        row = int(routing.dst_index[t])
        if row < 0:
            raise ValueError("non-endpoint destination")
        toward = {}
        for u, choices in enumerate(routing.next_hop[row].tolist()):
            toward[u] = [i for v in choices if v >= 0 for i in ports[u, v]]
        queue = deque()
        for s in sorted(sources[t]):
            first = neighbors[s] if routing.first_hop == "all_neighbors" else toward[s]
            if not first:
                raise ValueError(f"unreachable pair {s}, {t}")
            queue.extend((i, s) for i in first)
        seen = set()
        while queue:
            a, s = queue.popleft()
            if a in seen or heads[a] == t:
                continue
            seen.add(a)
            if not toward[heads[a]]:
                raise ValueError(f"dead end on link {a} toward {t}")
            for b in toward[heads[a]]:
                out.setdefault((a, b), (s, t))
                if b not in seen:
                    queue.append((b, s))
    return out


def describe(links, edges):
    """Count cyclic channels separately from upstream channels blocked by cycles."""
    graph = nx.DiGraph()
    graph.add_edges_from(edges.keys())
    cyclic = [c for c in nx.strongly_connected_components(graph) if len(c) > 1]
    cycle = []
    if cyclic:
        component = min(cyclic, key=lambda c: (-len(c), min(c)))
        a = min(component)
        b = min(v for v in graph[a] if v in component)
        path = [a] + nx.shortest_path(graph, b, a)
        cycle = [[i, j, int(links.tail[i]), int(links.head[i]), int(links.head[j]), *edges[i, j]]
                 for i, j in zip(path, path[1:])]
    graph.remove_edges_from([(a, b) for a, b in edges if links.tail[a] == links.head[b]])
    return {"turns": len(edges), "cyclic_sccs": len(cyclic), "cyclic_channels": sum(map(len, cyclic)),
            "largest_cyclic_scc": max(map(len, cyclic), default=0), "cycle": cycle,
            "cycle_without_reversals": not nx.is_directed_acyclic_graph(graph)}


def persistent(links, allowed, observation):
    """Greatest set of paused channels that retain at least low bytes within the set."""
    low, paused, held = (observation[k] for k in ("low_bytes", "paused", "held"))
    remaining = set(paused)
    if low <= 0 or len(remaining) != len(paused) or not remaining <= set(range(links.fabric)):
        raise ValueError("invalid threshold or paused channel list")
    weights = {}
    for a, b, size in held:
        if size <= 0 or b not in remaining or (a, b) not in allowed or (a, b) in weights:
            raise ValueError("invalid held turn")
        weights[a, b] = size
    while True:
        charged = defaultdict(int)
        for (a, b), size in weights.items():
            if b in remaining:
                charged[a] += size
        keep = {a for a in remaining if charged[a] >= low}
        if keep == remaining:
            break
        remaining = keep
    core = {(a, b): (size,) for (a, b), size in weights.items() if a in keep and b in keep}
    return {"retained_channels": sorted(keep), **describe(links, core)}


def parse_window(path):
    header, *lines = path.read_text().splitlines()
    label, low = header.split()
    if label != "low_bytes":
        raise ValueError("missing PFC threshold")
    paused, held = [], []
    for line in lines:
        tag, *values = line.split()
        if tag == "paused" and len(values) == 1:
            paused.append(int(values[0]))
        elif tag == "held" and len(values) == 3:
            held.append(list(map(int, values)))
        else:
            raise ValueError(f"bad PFC record: {line}")
    return {"low_bytes": int(low), "paused": paused, "held": held}


def inputs(config, fabric, seed, tmp):
    topo, att, routing = u4._fabric(json.dumps(config["design"], sort_keys=True), fabric, seed)
    hosts = hx.Hosts(switch=att.switch, speed=np.full(att.gpus, att.nic_capacity))
    _, schedule = u4._workload(att, config["workload"], 1, seed)
    links = hx.write_graph(tmp / "graph.txt", topo, routing, hosts)
    hc.write(tmp / "matrix.cm", att.gpus, schedule)
    return links, routing, hosts, schedule


def analyze(links, routing, hosts, schedule, observation):
    tors = routing.destinations.tolist()
    all_pairs = turns(links, routing, ((s, t) for t in tors for s in tors if s != t))
    pairs = set(zip(hosts.switch[schedule.src].tolist(), hosts.switch[schedule.dst].tolist()))
    pairs |= {(t, s) for s, t in pairs}  # RoCE replies share the lossless class.
    active = turns(links, routing, pairs)
    if not active.keys() <= all_pairs.keys():
        raise ValueError("permutation turns outside full routing")
    return {"channels": links.fabric, "all_pairs": describe(links, all_pairs),
            "permutation": describe(links, active), "persistent": persistent(links, active, observation)}


def digests(tmp):
    return {name: hashlib.sha256((tmp / name).read_bytes()).hexdigest() for name in ("graph.txt", "matrix.cm")}


def run(config, log):
    records = []
    work = config["workload"]
    for seed in config["seeds"]:
        for fabric in config["fabrics"]:
            log.info("seed %s %s", seed, fabric)
            with tempfile.TemporaryDirectory(prefix="p3u13-") as folder:
                tmp = Path(folder)
                links, routing, hosts, s = inputs(config, fabric, seed, tmp)
                window = tmp / "pfc.txt"
                res = hx.run(tmp / "graph.txt", tmp / "matrix.cm", tmp / "out.txt",
                             transport="roce", lb="single", seed=seed, trace=True,
                             end_us=work["end_us"], window_us=tuple(work["window_us"]),
                             extra=("-pfc_window", str(window)))
                if not np.array_equal(res.src, s.src) or not np.array_equal(res.dst, s.dst):
                    raise ValueError("simulator changed the connection order")
                observation = parse_window(window)
                raw = digests(tmp)
            rates = res.rate()
            checks = {"illegal": _illegal(res.trace, links, routing, hosts, s.src, s.dst),
                      "multipath": _multipath(res.trace, links, routing, hosts, s.src),
                      "untraced": int(s.src.size - np.unique(res.trace[:, 0]).size)}
            analysis = analyze(links, routing, hosts, s, observation)
            records.append({"seed": seed, "fabric": fabric, "inputs": raw, "sim": res.header,
                            "forwarding": checks, "connections": int(rates.size),
                            "stalled": int((rates < u4.STALLED).sum()), "mean_rate": float(rates.mean()),
                            "observation": observation, **analysis})
            log.info("%s slow pairs, %s paused outputs, %s channels on persistent cycles",
                     records[-1]["stalled"], len(observation["paused"]), analysis["persistent"]["cyclic_channels"])
    return {"htsim_commit": u4._commit(), "records": records}
