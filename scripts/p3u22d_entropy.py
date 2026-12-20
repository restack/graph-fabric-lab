"""Post hoc U22d, U22f and U22g diagnostic. lane assignments of the UEC prefix and first cycle.

This is a fixed volume replay without time, reverse traffic or feedback.
To test the lane choices against htsim_breakout, use --probe. The probe
retains nine 16 MB transfers and shrinks the rest to one packet each.
Use --sparse for the 12 U22f tables or --joint for the 3 U22g tables. The controls are in U22d.
If a U21 control table is missing locally, this re-solves its LP and checks its digest.
"""
import argparse
import csv
import hashlib
import io
import subprocess
import tempfile
from collections import defaultdict
from dataclasses import replace
from pathlib import Path

import numpy as np
import yaml

from rnglab import htsim_collectives as hc
from rnglab import htsim_export as hx
from rnglab import weight_precision as wp
from rnglab.experiments import breakout_inputs as bi
from rnglab.experiments import breakout_packets as bp
from rnglab.experiments import breakout_static as bs
from rnglab.experiments import slot_packets as sp

NAME = "p3u22d-slot-packets"
SPARSE = "p3u22f-sparse-packets"
JOINT = "p3u22g-joint-packets"


def initial_entropy(hosts, flows, seed):
    """rng.cpp masks 32-bit MT19937 outputs with INT_MAX. One rand per
    UecNIC, then two per UecMpOblivious in the matrix's connection order.
    RandomState uses the same single-integer initialization as std::mt19937.
    """
    stream = np.random.RandomState(seed).randint(2**32, size=hosts + 2 * flows, dtype=np.uint32)
    first, second = (stream[hosts:].reshape(-1, 2) & 0x7fff_ffff).T
    return ((first % 65535) & 32768) | (second & 32767)


def hash32(flow, entropy, salt):
    """The 32-bit MIX in freeBSDHash. Inputs broadcast over packets."""
    a = np.asarray(flow, dtype=np.uint32) + 0x9e3779b9
    b = np.asarray(salt, dtype=np.uint32) + 0x9e3779b9
    c = np.asarray(entropy, dtype=np.uint32)
    for sa, sb, sc in ((13, 8, 13), (12, 16, 5), (3, 10, 15)):
        a = (a - b - c) ^ (c >> sa)
        b = (b - c - a) ^ (a << sb)
        c = (c - a - b) ^ (b >> sc)
    return c


def ports(scene):
    """The order of ports in GraphSwitch is the order in graph.txt."""
    outgoing = defaultdict(list)
    toward = defaultdict(list)
    for link in range(scene.links.fabric):
        u, v = int(scene.links.tail[link]), int(scene.links.head[link])
        outgoing[u].append(link)
        toward[u, v].append(link)
    return outgoing, toward


def pointing(scene, target, toward, weights):
    """Concatenate the switch CDFs into one sorted array for this target.
    Each interval starts at a switch's offset. Keep the next-hop order,
    including a separate outcome per physical lane.
    """
    rows = scene.route.next_hop[scene.route.dst_index[target]]
    starts, links, mass = [0], [], []
    for u, hops in enumerate(rows.tolist()):
        row = weights.get(("point", target, u))
        for v in hops:
            if v < 0:
                continue
            lanes = toward[u, v]
            links.extend(lanes)
            mass.extend([1 if row is None else row.get(v, 0)] * len(lanes))
        starts.append(len(mass))
    cdf = np.cumsum([0, *mass], dtype=np.int64)
    base = cdf[starts]
    return np.asarray(links), cdf[1:], base[:-1], np.diff(base)


def assignments(scene, weights, seed, packets, selected=None):
    """Group flows by source ToR. Yield (zero-based flow indices, lane indices)
    at each hop. A revisit of the source uses its pointing row.
    """
    if not 1 <= packets <= 32768 or scene.route.first_hop != "all_neighbors":
        raise ValueError("expected 1 to 32768 choices in the first entropy cycle and Spraypoint")
    sched, links = scene.schedule, scene.links
    src, dst = scene.hosts.switch[sched.src], scene.hosts.switch[sched.dst]
    first = initial_entropy(scene.hosts.switch.size, len(src), seed)
    salt = np.array([wp.free_bsd_hash(u, seed, 0x5eed) for u in range(scene.topo.n)], dtype=np.uint32)
    outgoing, toward = ports(scene)
    if selected is None:
        selected = np.ones(len(src), dtype=bool)
    for s in np.unique(src[selected]).tolist():
        group = np.flatnonzero((src == s) & selected)
        t, = np.unique(dst[group]).tolist()
        if t == s:
            raise ValueError("expected a rack derangement")
        f = np.repeat(group.astype(np.uint32), packets)
        ev = (first[group, None] ^ np.arange(packets, dtype=np.uint32)).ravel()
        row = weights.get(("spray", t, s))
        lanes = np.asarray(outgoing[s])
        mass = [row.get(v, 0) for v in links.head[lanes]] if row else np.ones(len(lanes), dtype=np.int64)
        cdf = np.cumsum(mass)
        p = hash32(f + 1, ev, salt[s]) % cdf[-1]
        hop = lanes[np.searchsorted(cdf, p, side="right")]
        yield f, hop

        lanes, cdf, base, total = pointing(scene, t, toward, weights)
        for _ in range(scene.inputs["max_switch_hops"] - 1):
            current = links.head[hop]
            mask = current != t
            if not mask.any():
                break
            f, ev, u = f[mask], ev[mask], current[mask]
            if np.any(total[u] == 0):
                raise ValueError("no pointing hop")
            p = hash32(f + 1, ev, salt[u]) % total[u]
            hop = lanes[np.searchsorted(cdf, p + base[u], side="right")]
            yield f, hop
        if not np.all(links.head[hop] == t):
            raise ValueError("overlong route")


def probe(trial, scene, table, path, folder):
    """Compare each (flow, directed lane) multiplicity with an unmodified binary."""
    size = scene.schedule.size
    long = np.zeros(len(size), dtype=bool)
    long[np.linspace(0, len(size) - 1, 9, dtype=int)] = True
    small = replace(scene.schedule, size=np.where(long, size, 4032))
    hc.write(folder / "matrix.cm", scene.inputs["hosts"], small)
    (folder / "weights.txt").symlink_to(path)
    subprocess.run([bp.BINARY, *trial.oracle["args"]], check=True, cwd=folder, capture_output=True)
    measured = hx.parse(folder / "trace.txt")
    if (not (np.array_equal(measured.src, small.src) and np.array_equal(measured.dst, small.dst))
            or not (measured.finish_ps > 0).all() or not np.array_equal(measured.rx_end, hc.wire_bytes(small.size, 4096))):
        raise ValueError("invalid reduced run")
    n = scene.links.fabric
    f, link, data, full = measured.trace[measured.trace[:, 1] < n].T
    observed = np.repeat(f * n + link, data)
    predicted = np.concatenate([
        i.astype(np.int64) * n + e for packets, mask in ((1, ~long), (3969, long))
        for i, e in assignments(scene, table, trial.seed, packets, mask)
    ])
    if not np.array_equal(data, full) or not np.array_equal(np.sort(observed), np.sort(predicted)):
        raise ValueError("reduced run lane mismatch")
    return int(predicted.size)


def density(scene, table, seed, packets):
    """Count every directed lane visit, including returns."""
    count = np.zeros(scene.links.fabric, dtype=np.int64)
    for _, hop in assignments(scene, table, seed, packets):
        count += np.bincount(hop, minlength=len(count))
    return {"packets_per_flow": packets, "peak_packets": int(count.max()), "peak_lane": int(count.argmax()),
            "peak_over_nic": f"{4 * count.max() / packets:.9f}", "crossings": int(count.sum()),
            "lanes_sha256": hashlib.sha256(count.astype("<i8").tobytes()).hexdigest()}


def profile(trial, directory, run_probe):
    scene, static = sp.prepare(trial, directory, cache=directory)
    path = bs.check_weight(directory, static)
    table = wp.parse_weights(path, scene.topo.n)
    wp.validate(table, scene.topo, scene.route)
    args = trial.oracle["args"]
    if (args != bp.command(trial.cfg, static["case"], "oracle")
            or args[args.index("-paths") + 1] != "32768" or args[args.index("-lb") + 1] != "oblivious"
            or args[args.index("-mtu") + 1] != "4096" or not np.all(scene.schedule.size == 16_000_000)
            or not np.all(scene.hosts.speed == 4) or scene.inputs["max_switch_hops"] != 3):
        raise ValueError("not a U21 reassignment")
    label = "u21" if trial.variant == "repeat" else trial.variant
    header = {"gpus": trial.size, "seed": trial.seed, "variant": label}
    if run_probe:
        return dict(**header, flows=scene.inputs["connections"], crossings=probe(trial, scene, table, path, directory))
    short = density(scene, table, trial.seed, (16_000_000 + 4031) // 4032)
    cycle = density(scene, table, trial.seed, 32768)
    return {**header, "weight_sha256": static["weight_sha256"], "fluid_r": f"{static['quantized_r']:.9f}",
            **short, **{"cycle_" + k: v for k, v in cycle.items()}}


def cases(cfg):
    for trial in sp.trials(cfg):
        if cfg["experiment"] in (SPARSE, JOINT) and trial.variant == "repeat":
            continue
        if trial.variant == "first_only" and trial.seed != cfg["repeat_seed"]:
            yield replace(trial, variant="repeat", proof={}, digest=trial.reference["weight_sha256"])
        yield trial


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true", help="compare the complete table")
    group.add_argument("--probe", action="store_true", help="check a reduced matrix against htsim_breakout")
    variant = parser.add_mutually_exclusive_group()
    variant.add_argument("--sparse", action="store_true", help="profile U22f")
    variant.add_argument("--joint", action="store_true", help="profile U22g")
    args = parser.parse_args()
    name = JOINT if args.joint else SPARSE if args.sparse else NAME
    tag, expected = {JOINT: ("u22g", 3), SPARSE: ("u22f", 12), NAME: ("u22d", 27)}[name]
    table = bi.ROOT / "phase3/notes" / f"{tag}-entropy.tsv"
    cfg = yaml.safe_load((bi.ROOT / "experiments" / (name + ".yaml")).read_text())
    if args.probe and bi.sha(bp.BINARY) != cfg["binary_sha256"]:
        raise ValueError("different binary")
    records = []
    for trial in cases(cfg):
        with tempfile.TemporaryDirectory() as name:
            row = profile(trial, Path(name), args.probe)
        records.append(row)
        print(*row.values(), flush=True)
    if len({(r["gpus"], r["seed"], r["variant"]) for r in records}) != len(records) or len(records) != expected:
        raise ValueError("incomplete replay grid")
    if args.probe:
        for field in ("flows", "crossings"):
            print(field, sum(r[field] for r in records))
        return
    records.sort(key=lambda r: (r["gpus"], r["seed"], r["variant"]))
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=records[0], delimiter="\t", lineterminator="\n")
    writer.writeheader()
    writer.writerows(records)
    if args.check:
        if table.read_text() != output.getvalue():
            raise ValueError("changed lane replay")
    else:
        table.write_text(output.getvalue())


if __name__ == "__main__":
    main()
