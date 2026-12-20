"""P3-U21 inputs shared by the runner and its replay.

H represents each NIC in four link units. Its switch assignment, though, is
in NICs (17/18 or 35/36), exactly as on U11's single-rail logical graph.
The connection matrix is in bytes and must be identical even on the Clos.
"""

import hashlib
import json
import subprocess
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

from rnglab import attachment, htsim_collectives as hc, htsim_export as hx
from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import htsim_transport as ht
from rnglab.experiments import htsim_weighted as hw
from rnglab.experiments import physical_breakout as pb
from rnglab.experiments import physical_crossover as pc
from rnglab.experiments import reassigned_load as follow
from rnglab.routing import Routing
from rnglab.topology import Topology
from rnglab.traffic import GpuTraffic, Traffic

ROOT = Path(__file__).resolve().parents[3]
NIC_BPS = 400_000_000_000
SOURCE = {
    "experiment": "p3u20-breakout",
    "run": "20261219T040925Z-98bdd5f",
    "sha256": "61be66b0bec15c8782519fdc2355a97c68e5ac976a6d7605c2eee192f5a61701",
}


def sha(path):
    with open(path, "rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


def digest(obj):
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


@lru_cache(maxsize=16)
def source_id(commit, *, packets):
    """Pin all package inputs and solver versions. A reader-only fix need not repeat the LP."""
    paths = ["src/rnglab", "uv.lock", "pyproject.toml"]
    if packets:
        paths += ["third_party/uet-htsim", "scripts/p3u21_build.sh"]
    lines = git("ls-tree", "-r", commit, "--", *paths).splitlines()
    skip = ("src/rnglab/breakout_trace.py", "src/rnglab/experiments/breakout_packets.py")
    return digest([line for line in lines if packets or not line.endswith(skip)])


def cases(cfg):
    for workload in cfg["workloads"]:
        table = cfg["stress" if workload == "reassigned" else "collectives"]
        for fabric, modes in table.items():
            for seed in cfg["seeds"]:
                yield dict(fabric=fabric, workload=workload, seed=seed), modes


def label(case):
    return f"{case['fabric']}-{case['workload']}-{case['seed']}"


@lru_cache(maxsize=1)
def archive():
    return follow._read(SOURCE)


def reference(cfg, seed):
    """Return the archived H design and the one selected E2 attack, without reselecting it."""
    if cfg["source"] != SOURCE:
        raise ValueError("expected the original U20 H record")
    record = archive()
    settings = record["config"]
    design = cfg["design"]
    batch, = (b for b in record["result"]["batches"]
              if b["case"]["gpus"] == design["gpus"] and b["stage"] == "historical")
    case = batch["case"]
    if (case["n"] != design["tors"] or case["ports"] != design["ports"]
            or settings["spraypoint"] != {key: design[key] for key in ("p", "h")}
            or design["placement"] != "per_rail"
            or any(settings["units"][k] != cfg["units"][k] for k in ("nic_gbps", "lane_gbps", "lanes_per_port"))):
        raise ValueError("U20 H design or unit mismatch")
    block, = (b for b in batch["blocks"] if b["plant"]["seed"] == seed)
    return settings, case, block


def network(cfg, case):
    design, seed, fabric = cfg["design"], case["seed"], case["fabric"]
    if fabric in ("rng", "fat_tree"):
        return hw._fabric(json.dumps(design, sort_keys=True), fabric, seed)
    if fabric != "breakout":
        raise ValueError("unknown fabric")
    settings, design_h, block = reference(cfg, seed)
    ports, lanes = pb.candidates(design_h, settings["units"])
    topo, route, _, _, facts = pc.fabric(lanes, seed, settings)
    if facts != block["plant"]:
        raise ValueError("the physical plant or Spraypoint tables differ from H")
    switch = np.repeat(np.arange(ports.n), ports.capacity().astype(int))
    hosts = switch.size
    att = attachment.Attachment(gpus=hosts, server=np.arange(hosts), rail=np.zeros(hosts, dtype=np.int32),
                                switch=switch, nic_capacity=float(settings["units"]["lanes_per_port"]),
                                meta={"placement": "per_rail"})
    return topo, att, route


def nic_permutation(counts, sigma):
    """NIC j in a source rack sends to NIC j of its equal-size partner."""
    nics = np.arange(int(counts.sum()))
    aa.check_permutation(np.arange(counts.size), sigma, counts)
    racks = np.repeat(np.arange(counts.size), counts)
    starts = counts.cumsum() - counts
    return nics, starts[sigma[racks]] + nics - starts[racks]


def workload(cfg, case, topo, att):
    name, seed = case["workload"], case["seed"]
    spec = hw._spec(cfg, name, cfg["size_scale"])  # includes U11's full-job to single-rail ring factor
    if name != "reassigned":
        return hw._workload(att, topo.n, spec, 1, seed)
    settings, design_h, block = reference(cfg, seed)
    ports, _ = pb.candidates(design_h, settings["units"])
    src, dst = nic_permutation(ports.capacity().astype(int), np.asarray(block["stress"]["sigma"]))
    flows = GpuTraffic(src=src, dst=dst, bytes=np.full(src.size, spec["size"]), meta={"workload": name})
    # A permutation, like the collapsed ring, is one simultaneous batch of independent finite transfers.
    return [flows], hc.ring(flows, att.server, 1)


@dataclass
class Scene:
    topo: Topology
    route: Routing
    hosts: hx.Hosts
    links: hx.Links
    schedule: hc.Schedule
    demand: Traffic
    inputs: dict


def export(cfg, case, directory: Path) -> Scene:
    topo, att, route = network(cfg, case)
    if not np.array_equal(topo.capacity, att.switch_capacity(topo.n)):
        raise ValueError("wrong injection capacity for attached NICs")
    breakout = case["fabric"] == "breakout"
    lane_bps = 10**9 * cfg["units"]["lane_gbps" if breakout else "nic_gbps"]
    if att.gpus * 8 != cfg["design"]["gpus"] or att.nic_capacity * lane_bps != NIC_BPS:
        raise ValueError("wrong NIC count or speed")
    phases, s = workload(cfg, case, topo, att)
    demand, *rest = [attachment.switch_traffic(att, p) for p in phases]
    if not all(hw._same_matrix(demand, d) for d in rest):
        raise ValueError("one static split cannot represent both phases")
    plant_sha = traffic_sha = None
    if breakout:
        _, _, block = reference(cfg, case["seed"])
        plant_sha = block["plant"]["sha256"]
        if case["workload"] == "reassigned":
            saved, = (r for r in block["records"] if r["kind"] == "reassigned")
            traffic_sha = aa.traffic_sha(demand, topo.capacity)
            if (traffic_sha != saved["traffic_sha"] or saved["fabric_sha256"] != plant_sha
                    or not np.all(demand.rate == 1) or not np.array_equal(demand.dst, block["stress"]["sigma"])):
                raise ValueError("reassigned demand differs from U20 H")
    graph, matrix = directory / "graph.txt", directory / "matrix.cm"
    hosts = hx.Hosts(switch=att.switch, speed=np.full(att.gpus, att.nic_capacity))
    links = hx.write_graph(graph, topo, route, hosts)
    hc.write(matrix, att.gpus, s)
    wire = hc.wire_bytes(s.size, cfg["sim"]["mtu"])
    nic_s = sum(ht._nic_time(s, wire, p, att.gpus, NIC_BPS) for p in range(len(phases)))
    # For all three workloads every NIC injects the same bytes per phase.
    # Record bytes as well as time to catch use of the lane speed instead of NIC speed.
    wire_bytes = int(wire.sum())
    if wire_bytes != int(round(nic_s * (NIC_BPS / 8))) * att.gpus:
        raise ValueError("unbalanced wire bytes")
    links_used = int(links.fabric // 2)
    inputs = dict(plant_sha256=plant_sha, h_traffic_sha=traffic_sha, graph_sha256=sha(graph),
                  matrix_sha256=sha(matrix), lane_bps=lane_bps, nic_bps=NIC_BPS,
                  hosts=att.gpus, switches=topo.n, fabric_links=links_used,
                  neighbor_pairs=int(topo.nbr.size // 2), max_switch_hops=hx.max_switch_hops(route),
                  connections=int(s.src.size), phases=len(phases), pairs=int(demand.src.size),
                  payload_bytes=int(s.size.sum()), wire_bytes=wire_bytes, t_nic_s=nic_s)
    return Scene(topo, route, hosts, links, s, demand, inputs)
