"""P3-U10: collective completion time after failures on the per-rail Clos, the 3-tier rail fat tree and
the cost-saving RNG (phase3/PLAN.md section 8).

Fabrics, 64-port switches and 4,096 GPUs in rail placement (`design`):
  clos  aifabric.per_rail_clos: 8 rail planes of 16 leaves + 8 spines (192 switches), 4 parallel links
        per leaf-spine pair, no link between planes. ECMP (shortest.build).
  tree  aifabric.rail_fat_tree: 128 leaves + 128 aggregation + 64 spines (320). ECMP.
  rng   P3-U1's cheapest 1:1 design as P3-U5 builds it (htsim_weighted._fabric): 232 ToRs of 17 or 18
        NICs, d = 46, graph seed = the run seed, Spraypoint p = 46, h = 4.

Workloads, GPU-level and fixed by the run seed:
  ring         P3-U4's rail-aligned ring all-reduce (htsim_transport._workload), one phase
  all_to_all   P3-U4's MoE dispatch (rail r of 8 random servers per group), then the combine: the same
               pairs reversed, GPU e's combine waiting for every dispatch into e
  permutation  clos and tree: rail_clos.leaf_permutation of the Clos lifted to GPUs. Tree leaf 8j + r holds
               the GPUs of Clos leaf j of plane r, so both fabrics carry the same flows. rng: P3-U1's
               class permutation (htsim_weighted.class_permutation, its matrix 0). Every switch sends its
               whole NIC capacity to one other switch of its fabric.
Ring and all-to-all flows are identical on the three fabrics, so their NIC bound is too.

Failure states per (fabric, seed), `states`: none; one switch of each role in `switch_roles` (clos spine
and leaf, tree spine, aggregation and leaf, rng tor), `instances` draws without replacement; one link,
`instances` draws from failures.physical_links; random link failures at each fraction of `levels` of the
fabric's own switch-to-switch links, `trials` nested draws (trial k fails a prefix of one random order).
failures.fail removes the links and switches, and the routing is rebuilt with the fabric's builder.

Stranded NICs: a NIC on a failed switch, or on a switch left with no link, has no path. Every state that
strands NICs is evaluated three ways:
  drop   flows touching a stranded NIC are removed; their bytes and the NIC count are reported. The
         collective cannot finish this way; the row shows what the fabric does to the rest.
  pxn1   the stranded end of a flow moves over NVLink to NIC (r + 1) mod 8 of the same server.
  pxn7   the stranded end's bytes spread evenly over the server's other 7 NICs.
On the per-rail Clos a moved end and the other end are on different planes, which no path joins; the
other end then also uses the moved end's rail (it receives on that NIC and forwards over NVLink). This
rule is generic: an end moves only when the pair is not routable on the failed fabric otherwise.

Completion, in units of the no-failure NIC bound of the same workload and seed (identical on the three
fabrics for ring and all-to-all; each permutation sends one unit per NIC):
  nic    sum over phases of the busiest NIC's bytes
  lp     sum over phases of the busiest NIC's bytes * max(1, LP r): the shortest time any split of the
         routing's paths allows, the oracle weights of P3-U5
  ecmp   the same with the even split's r (oversub.ecmp): ECMP on the trees, even spray on the RNG
  fluid  the last finish when connections (one per GPU pair and phase, barriers as above) share links
         max-min fairly over a fixed split (htsim_collectives.fluid_finish): the even split on every
         fabric (fluid_even) and the LP split on the RNG (fluid_lp). NIC links are links of capacity 1.
A synchronous collective finishes with its slowest flow, which every one of these values is.

Work runs as one job per (fabric, seed, state) in `workers` spawned processes, at most `heavy_workers` RNG
jobs at a time; each job's record goes to <checkpoint>/<key>.json, so a killed run resumes.
"""

import hashlib
import json
import multiprocessing
import os
import time
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import numpy as np
import scipy.sparse

from rnglab import aifabric, attachment, failures, oversub, shortest
from rnglab import htsim_collectives as hc
from rnglab.attachment import Attachment
from rnglab.experiments import htsim_transport as ht
from rnglab.experiments import htsim_weighted as hw
from rnglab.experiments import nonblocking_search as ns
from rnglab.experiments.rail_clos import leaf_permutation
from rnglab.routing import Routing
from rnglab.spraypoint import SpraypointConfig, build
from rnglab.topology import Topology, arc_index
from rnglab.traffic import GpuTraffic, Traffic
from rnglab.verify import verify

FABRICS = ("clos", "tree", "rng")
FAIL_CODE = 10  # rng seed code for failure draws: (seed, FAIL_CODE, model code, fabric code, ...)
MODEL_CODES = {"spine": 1, "aggregation": 2, "leaf": 3, "tor": 4, "link": 5, "random": 6}
FABRIC_CODES = {"clos": 1, "tree": 2, "rng": 3}
TREATMENTS = ("drop", "pxn1", "pxn7")
# routing label -> (fabric, static method, fluid method): the routing each fabric would really use
ROUTINGS = {"clos ECMP": ("clos", "ecmp", "fluid_even"), "tree ECMP": ("tree", "ecmp", "fluid_even"),
            "rng even": ("rng", "ecmp", "fluid_even"), "rng oracle": ("rng", "lp", "fluid_lp")}
_TOL = 1e-12


@dataclass(frozen=True, eq=False)
class Fabric:
    name: str
    topo: Topology  # attached, no failure
    att: Attachment
    roles: dict  # role -> int64 node ids
    spraypoint: SpraypointConfig | None  # None: ECMP shortest path

    def route(self, topo: Topology) -> Routing:
        """Recompute paths on the surviving graph with the intact run's Spraypoint seed."""
        return shortest.build(topo) if self.spraypoint is None else build(topo, self.spraypoint)


def run(config: dict, log) -> dict:
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(var, "1")
    checkpoint = Path(config.get("checkpoint", f"results/{config['experiment']}/checkpoint"))
    checkpoint.mkdir(parents=True, exist_ok=True)
    jobs = [{"fabric": f, "seed": s, "state": st} for f in config["fabrics"] for s in config["seeds"]
            for st in state_specs(config, f, s)]
    log.info("%d jobs (%s) in %d workers, at most %d RNG at a time, checkpoint %s", len(jobs),
             ", ".join(f"{f} {sum(j['fabric'] == f for j in jobs)}" for f in config["fabrics"]),
             config.get("workers", 1), config.get("heavy_workers", 1), checkpoint)
    t0 = time.perf_counter()
    records = []
    for rec in _schedule(config, jobs, str(checkpoint)):
        records.append(rec)
        st = rec["state"]
        worst = max((v["ecmp"] for w in rec["workloads"].values() for v in w.values()), default=float("nan"))
        log.info("[%d/%d %.0f s] %s seed %d %s%s: %d stranded NICs, verify %s, worst ECMP time %.3f, %.0f s%s",
                 len(records), len(jobs), time.perf_counter() - t0, rec["fabric"], rec["seed"], st["model"],
                 f" x={st['x']}" if st.get("x") else f" #{st['k']}", rec["stranded_nics"], rec["verify_ok"], worst,
                 rec["wall_s"], " (checkpoint)" if rec["from_checkpoint"] else "")
    order = {f: i for i, f in enumerate(FABRICS)}
    records.sort(key=lambda r: (order[r["fabric"]], r["seed"], _state_order(r["state"])))
    return {"records": records, "slowdowns": slowdowns(records)}


def state_specs(config: dict, fabric: str, seed: int) -> list[dict]:
    """JSON-able failure states of one (fabric, seed): what `failed` turns into links and nodes."""
    fab = _fabric(json.dumps(config["design"], sort_keys=True), fabric, seed)
    out = [{"model": "none", "k": 0}]
    k = config["instances"]
    for role in config["switch_roles"].get(fabric, []):
        rng = np.random.default_rng([seed, FAIL_CODE, MODEL_CODES[role], FABRIC_CODES[fabric]])
        picks = rng.choice(fab.roles[role], size=k, replace=False)
        out += [{"model": role, "k": i, "nodes": [int(u)]} for i, u in enumerate(picks)]
    links = failures.physical_links(fab.topo)
    rng = np.random.default_rng([seed, FAIL_CODE, MODEL_CODES["link"], FABRIC_CODES[fabric]])
    out += [{"model": "link", "k": i, "draw": int(j)} for i, j in enumerate(rng.choice(links.size, size=k,
                                                                                       replace=False))]
    for trial in range(config["trials"]):
        for x in config["levels"]:
            out.append({"model": "random", "k": trial, "x": x, "count": int(round(x * links.size))})
    return out


def failed(fab: Fabric, state: dict, seed: int) -> tuple[np.ndarray, np.ndarray]:
    """(failed physical links as base arc ids, failed switches) of a state spec."""
    links = failures.physical_links(fab.topo)
    if state["model"] == "link":
        return links[[state["draw"]]], np.empty(0, dtype=np.int64)
    if state["model"] == "random":
        rng = np.random.default_rng([seed, FAIL_CODE, MODEL_CODES["random"], FABRIC_CODES[fab.name], state["k"]])
        return links[rng.permutation(links.size)[: state["count"]]], np.empty(0, dtype=np.int64)
    return np.empty(0, dtype=np.int64), np.asarray(state.get("nodes", []), dtype=np.int64)


def workload_flows(fab: Fabric, spec: dict, seed: int) -> GpuTraffic:
    """The workload's first phase at GPU level, network pairs only (all-to-all: the dispatch)."""
    if spec["kind"] == "permutation":
        if fab.name == "rng":
            return hw.class_permutation(fab.att, fab.topo.n, seed)
        clos, att = _clos(fab.att.gpus, fab.topo.meta["ports"])
        m, g = clos.meta["plane_switches"], att.gpus_per_server
        if fab.name == "tree" and not np.array_equal(fab.att.switch, att.switch % m * g + att.switch // m):
            raise AssertionError("tree leaf g j + r does not hold the GPUs of Clos leaf j of plane r")
        return leaf_permutation(clos, att, seed)
    phases, _ = ht._workload(fab.att, spec, 1, seed)
    return phases[0]


def treat(flows: GpuTraffic, att: Attachment, stranded: np.ndarray, how: str, routable) -> tuple[GpuTraffic, np.ndarray]:
    """flows with the stranded NICs handled by `how` (module docstring), and each output flow's input
    index. routable(src_switch, dst_switch) -> bool[] says which switch pairs the failed fabric serves."""
    src, dst, size = flows.src.astype(np.int64), flows.dst.astype(np.int64), flows.bytes
    hit = stranded[src] | stranded[dst]
    if how == "intact" or not hit.any():
        return flows, np.arange(src.size)
    if how == "drop":
        keep = np.flatnonzero(~hit)
        return _gpu(src[keep], dst[keep], size[keep], flows.meta), keep
    g = att.gpus_per_server
    shifts = np.array([1]) if how == "pxn1" else np.arange(1, g)
    origin = np.concatenate([np.flatnonzero(~hit), np.repeat(np.flatnonzero(hit), shifts.size)])
    moved = np.repeat(np.flatnonzero(hit), shifts.size)
    shift = np.tile(shifts, int(hit.sum()))
    new_src, new_dst = src[origin].copy(), dst[origin].copy()
    part = slice(int((~hit).sum()), None)

    def to_rail(gpu, rail):
        return att.server[gpu].astype(np.int64) * g + rail

    s_rail = (att.rail[src[moved]] + shift) % g  # the stranded end's backup rail
    d_rail = (att.rail[dst[moved]] + shift) % g
    both = stranded[src[moved]] & stranded[dst[moved]]
    d_rail = np.where(both, s_rail, d_rail)  # both ends stranded (one switch): one backup rail for the pair
    new_src[part] = np.where(stranded[src[moved]], to_rail(src[moved], s_rail), src[moved])
    new_dst[part] = np.where(stranded[dst[moved]], to_rail(dst[moved], d_rail), dst[moved])
    lost = ~routable(att.switch[new_src[part]], att.switch[new_dst[part]])
    fix_dst = lost & stranded[src[moved]]  # receive on the sender's backup rail, then NVLink
    fix_src = lost & ~stranded[src[moved]]
    new_dst[part] = np.where(fix_dst, to_rail(dst[moved], s_rail), new_dst[part])
    new_src[part] = np.where(fix_src, to_rail(src[moved], d_rail), new_src[part])
    out_size = np.concatenate([size[~hit], size[moved] / shifts.size])
    return _gpu(new_src, new_dst, out_size, {**flows.meta, "treatment": how}), origin


def pair_fractions(topo: Topology, routing: Routing, split: oversub.Split, src, dst) -> scipy.sparse.csr_array:
    """[P, A] share of a unit of pair (src[i] -> dst[i]) on each arc under `split` (oversub.Split), the
    per-pair form of oversub.split_load. Per destination row t, a unit entering node u reaches arcs by
    N R, N = (I - M)^-1 with M[u, v] node u's share to next hop v and R[u, a] its share on arc a (the
    pointing DAG makes M nilpotent). A spraying source adds its own arcs by its spray shares."""
    src, dst = np.asarray(src, dtype=np.int64), np.asarray(dst, dtype=np.int64)
    n, arcs = topo.n, topo.nbr.size
    out = [None] * src.size
    spraying = routing.first_hop == "all_neighbors"
    for t in np.unique(dst):
        row = routing.dst_index[t]
        mine = np.flatnonzero(dst == t)
        nh, share = routing.next_hop[row], split.point[row]
        valid = (nh >= 0) & (share > 0)
        tails = np.broadcast_to(np.arange(n)[:, None], nh.shape)[valid]
        heads, w = nh[valid], share[valid]
        m = np.zeros((n, n))
        np.add.at(m, (tails, heads), w)
        reach = np.linalg.inv(np.eye(n) - m)  # reach[u, v]: share of a unit entering u that passes v
        r = scipy.sparse.csr_array((w, (tails, arc_index(topo, tails, heads))), shape=(n, arcs))
        through = (r.T @ reach.T).T  # [n, A]: a unit entering u, on each arc
        s = src[mine]
        if spraying:
            deg = topo.degree[s]
            slot = np.arange(split.spray.shape[2])
            ok = slot[None, :] < deg[:, None]
            arc = (topo.indptr[s][:, None] + slot)[ok]
            q = split.spray[s[:, None], row, slot[None, :]][ok]
            who = np.broadcast_to(np.arange(s.size)[:, None], ok.shape)[ok]
            entry = scipy.sparse.csr_array((q, (who, topo.nbr[arc])), shape=(s.size, n))
            first = scipy.sparse.csr_array((q, (who, arc)), shape=(s.size, arcs))
            block = scipy.sparse.csr_array(entry @ through) + first
        else:
            block = scipy.sparse.csr_array(through[s])
        block = block.tocsr()
        block.data[block.data < _TOL] = 0.0
        block.eliminate_zeros()
        for i, j in enumerate(mine):
            out[j] = block[[i]]
    return scipy.sparse.csr_array(scipy.sparse.vstack(out, format="csr"))


def slowdowns(records: list[dict]) -> list[dict]:
    """One row per (fabric, seed, state, workload, treatment, method): completion over the same fabric's
    and the Clos's no-failure completion by the routing each fabric uses (the Clos ECMP), same seed."""
    base = {}
    for rec in records:
        if rec["state"]["model"] == "none":
            for w, by in rec["workloads"].items():
                base[rec["fabric"], rec["seed"], w] = by["intact"]
    rows = []
    for rec in records:
        for w, by in rec["workloads"].items():
            own = base.get((rec["fabric"], rec["seed"], w))
            clos = base.get(("clos", rec["seed"], w))
            for treatment, v in by.items():
                for method in ("nic", "lp", "ecmp", "fluid_even", "fluid_lp"):
                    if v.get(method) is None or own is None or own.get(method) is None:
                        continue
                    rows.append({"fabric": rec["fabric"], "seed": rec["seed"], **_state_key(rec["state"]),
                                 "workload": w, "treatment": treatment, "method": method, "time": v[method],
                                 "self": v[method] / own[method],
                                 "over_clos": v[method] / clos["ecmp"] if clos else None})
    return rows


def failure_class(row: dict) -> str | None:
    """SWITCH (any one switch), LINK1 (one link), R1, R5, R10 (random links at 1, 5, 10%), None (no failure)."""
    if row["model"] in ("spine", "aggregation", "leaf", "tor"):
        return "SWITCH"
    if row["model"] == "link":
        return "LINK1"
    if row["model"] == "random":
        return f"R{round(row['x'] * 100)}"
    return None


def _job(config: dict, job: dict, checkpoint: str) -> dict:
    design = json.dumps(config["design"], sort_keys=True)
    key = _key(config, job)
    path = Path(checkpoint) / f"{key}.json"
    if path.exists():
        return json.loads(path.read_text()) | {"from_checkpoint": True}
    t0 = time.perf_counter()
    fab = _fabric(design, job["fabric"], job["seed"])
    links, nodes = failed(fab, job["state"], job["seed"])
    topo = failures.fail(fab.topo, links=links, nodes=nodes)
    routing = fab.route(topo)
    report = verify(topo, routing)
    alive_links = topo.link_degree[fab.att.switch] > 0
    stranded = ~alive_links | ~topo.endpoint[fab.att.switch]
    treatments = TREATMENTS if stranded.any() else ("intact",)
    lp_options = config["lp"].get(fab.name)
    fluid_methods = config["fluid"].get(fab.name, [])

    def routable(s_sw, d_sw):
        keys, inverse = np.unique(np.stack([s_sw, d_sw]), axis=1, return_inverse=True)
        ok = keys[0] == keys[1]
        cross = ~ok
        if cross.any():
            probe = Traffic(src=keys[0][cross].astype(np.int32), dst=keys[1][cross].astype(np.int32),
                            rate=np.ones(int(cross.sum())), meta={})
            ok[cross] = oversub.routable(topo, routing, probe)
        return ok[inverse.ravel()]

    out = {}
    for name, spec in config["workloads"].items():
        flows0 = workload_flows(fab, spec, job["seed"])
        two = spec["kind"] == "all_to_all"
        norm = _peak(flows0, fab.att) * (2 if two else 1)
        out[name] = {}
        for how in treatments:
            flows, origin = treat(flows0, fab.att, stranded, how, routable)
            out[name][how] = _evaluate(topo, routing, fab.att, flows, origin, two, norm, lp_options, fluid_methods,
                                       flows0)
    record = {**job, "key": key, "failed_links": int(links.size), "failed_nodes": nodes.tolist(),
              "lost_link_share": float(links.size + fab.topo.link_degree[nodes].sum()) / _links(fab.topo),
              "stranded_nics": int(stranded.sum()), "stranded_servers": int(np.unique(fab.att.server[stranded]).size),
              "verify_ok": report.ok, "unreachable_endpoint_pairs": int(report.stats.get("unreachable_endpoint_pairs", 0)),
              "workloads": out, "wall_s": time.perf_counter() - t0}
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(record, default=ht._to_json))
    tmp.rename(path)
    return record | {"from_checkpoint": False}


def _evaluate(topo, routing, att, flows, origin, two: bool, norm: float, lp_options, fluid_methods,
              flows0) -> dict:
    """Completion values of one treated workload (module docstring), in units of `norm`."""
    phases = [flows] + ([_gpu(flows.dst, flows.src, flows.bytes, flows.meta)] if two else [])
    demands = [attachment.switch_traffic(att, f) for f in phases]
    peaks = np.array([d.meta["peak_nic_bytes"] for d in demands]) / norm
    rows, lost = [], 0.0
    for d in demands:
        ok = oversub.routable(topo, routing, d)
        total = float((d.rate * topo.capacity[d.src]).sum()) if d.src.size else 0.0
        lost += float((d.rate * topo.capacity[d.src])[~ok].sum()) / total if total else 0.0
        rows.append(Traffic(src=d.src[ok], dst=d.dst[ok], rate=d.rate[ok], meta=d.meta))
    same = two and hw._same_matrix(rows[0], rows[1])
    res = {"nic": float(peaks.sum()), "lost_demand_share": lost / len(rows),
           "moved_bytes_share": float(flows.bytes[_moved(flows, flows0, origin)].sum() / flows0.bytes.sum()),
           "dropped_bytes_share": 1.0 - float(flows.bytes.sum() / flows0.bytes.sum()),
           "pairs": int(rows[0].src.size)}
    ecmp = [oversub.ecmp(topo, routing, t).r for t in rows]
    res["ecmp_r"] = ecmp
    res["ecmp"] = float((peaks * np.maximum(1, ecmp)).sum())
    splits = {"even": oversub.even_split(topo, routing)}
    if lp_options:
        solved = [oversub.lp_split(topo, routing, t, **lp_options) for t in rows[: 1 if same else None]]
        solved = solved * 2 if same else solved
        res["lp_r"] = [s[0].r for s in solved]
        res["lp_r_feasible"] = [s[0].r_feasible for s in solved]
        res["lp_status"] = [s[0].status for s in solved]
        res["lp"] = float((peaks * np.maximum(1, res["lp_r_feasible"])).sum())
        if not same and two and "lp" in fluid_methods:
            raise ValueError("the LP-split fluid needs one split for both all-to-all phases")
        splits["lp"] = solved[0][1]
    for method in fluid_methods:
        res[f"fluid_{method}"] = _fluid(topo, routing, att, flows, flows0.dst[origin], two, norm, splits[method])
    return res


def _fluid(topo, routing, att, flows, receiver, two: bool, norm: float, split) -> float:
    """Last finish of the max-min fluid (module docstring), in units of norm. receiver[i] is flow i's
    receiving GPU before any PXN move: GPU e's combine waits for every dispatch into e."""
    src, dst = flows.src.astype(np.int64), flows.dst.astype(np.int64)
    count = src.size
    if two:
        src, dst = np.concatenate([src, dst]), np.concatenate([dst, src])
    keys, row = np.unique(np.stack([att.switch[src], att.switch[dst]]), axis=1, return_inverse=True)
    cross = keys[0] != keys[1]
    fabric = scipy.sparse.vstack([pair_fractions(topo, routing, split, keys[0][cross], keys[1][cross]),
                                  scipy.sparse.csr_array((1, topo.nbr.size))], format="csr")
    pair_row = np.full(keys.shape[1], int(cross.sum()))  # a same-switch pair uses no fabric arc
    pair_row[cross] = np.arange(int(cross.sum()))
    hosts = scipy.sparse.csr_array((np.ones(2 * src.size), (np.repeat(np.arange(src.size), 2),
                                    np.stack([2 * src, 2 * dst + 1], axis=1).ravel())),
                                   shape=(src.size, 2 * att.gpus))
    fractions = scipy.sparse.hstack([fabric[pair_row[row.ravel()]], hosts], format="csr")
    capacity = np.concatenate([topo.arc_capacity.astype(np.float64), np.ones(2 * att.gpus)])
    wire = np.tile(flows.bytes, 2 if two else 1) / norm
    one = np.ones(src.size, dtype=np.int64)
    if two:
        experts, barrier = np.unique(receiver, return_inverse=True)
        none = np.full(count, -1)
        s = hc.Schedule(src=src.astype(np.int32), dst=dst.astype(np.int32), size=one,
                        phase=np.repeat([0, 1], count).astype(np.int8), pair=np.tile(np.arange(count), 2).astype(np.int32),
                        after=np.concatenate([none, barrier]).astype(np.int32),
                        signals=np.concatenate([barrier, none]).astype(np.int32), barriers=int(experts.size))
    else:
        none = np.full(count, -1, dtype=np.int32)
        s = hc.Schedule(src=src.astype(np.int32), dst=dst.astype(np.int32), size=one, phase=np.zeros(count, np.int8),
                        pair=np.arange(count, dtype=np.int32), after=none, signals=none.copy(), barriers=0)
    return float(hc.fluid_finish(s, fractions, capacity, wire).max())


def _moved(flows: GpuTraffic, flows0: GpuTraffic, origin) -> np.ndarray:
    return (flows.src != flows0.src[origin]) | (flows.dst != flows0.dst[origin])


def _peak(flows: GpuTraffic, att: Attachment) -> float:
    nic = att.server[flows.src] != att.server[flows.dst]
    sent = np.bincount(flows.src[nic], flows.bytes[nic], minlength=att.gpus)
    received = np.bincount(flows.dst[nic], flows.bytes[nic], minlength=att.gpus)
    return float(max(sent.max(), received.max()))


def _gpu(src, dst, size, meta) -> GpuTraffic:
    return GpuTraffic(src=np.asarray(src, dtype=np.int32), dst=np.asarray(dst, dtype=np.int32),
                      bytes=np.asarray(size, dtype=np.float64), meta=meta)


def _links(topo: Topology) -> int:
    return int(topo.arc_capacity.sum() // 2)


@cache
def _clos(gpus: int, ports: int):
    return aifabric.per_rail_clos(gpus, ports)


@cache
def _fabric(design_json: str, name: str, seed: int) -> Fabric:
    design = json.loads(design_json)
    gpus, ports = design["gpus"], design["ports"]
    if name == "clos":
        topo, att = _clos(gpus, ports)
        m, tiers = topo.meta["plane_switches"], topo.meta["plane_tiers"]
        planes = np.arange(topo.meta["planes"])[:, None] * m
        roles = {"leaf": (planes + np.arange(tiers["leaf"])).ravel(),
                 "spine": (planes + tiers["leaf"] + np.arange(tiers["spine"])).ravel()}
        return Fabric(name, topo, att, roles, None)
    if name == "tree":
        topo, att = aifabric.rail_fat_tree(gpus, ports)
        bounds = np.cumsum([0, *topo.meta["tiers"].values()])
        roles = {role: np.arange(bounds[i], bounds[i + 1]) for i, role in enumerate(topo.meta["tiers"])}
        return Fabric(name, topo, att, roles, None)
    if name == "rng":
        r = design["rng"]
        case = ns.Case("p3u10", "rail", gpus, ports, (r["h"],), {})
        cand = ns.candidate(case, r["tors"])
        if isinstance(cand, str):
            raise ValueError(f"no RNG with {r['tors']} ToRs: {cand}")
        att = ns.attachment_for(case, cand)
        topo = attachment.attach(aifabric.regular(cand.n, cand.d, seed), att)
        return Fabric(name, topo, att, {"tor": np.arange(cand.n)}, SpraypointConfig(p=r["p"], h=r["h"], seed=seed))
    raise ValueError(f"unknown fabric {name!r}")


def _schedule(config: dict, jobs: list[dict], checkpoint: str):
    """Yield finished job records, RNG jobs first, at most heavy_workers of them running."""
    context = multiprocessing.get_context("spawn")
    pending = sorted(jobs, key=lambda j: j["fabric"] != "rng")
    heavy_cap, workers = config.get("heavy_workers", 1), config.get("workers", 1)
    running: dict = {}
    with ProcessPoolExecutor(workers, mp_context=context) as pool:
        while pending or running:
            while pending and len(running) < workers:
                heavy_now = sum(j["fabric"] == "rng" for j in running.values())
                pick = next((j for j in pending if j["fabric"] != "rng" or heavy_now < heavy_cap), None)
                if pick is None:
                    break
                pending.remove(pick)
                running[pool.submit(_job, config, pick, checkpoint)] = pick
            done, _ = wait(running, return_when=FIRST_COMPLETED)
            for future in done:
                del running[future]
                yield future.result()


def _key(config: dict, job: dict) -> str:
    h = hashlib.sha256(json.dumps([job, config["design"], config["workloads"], config["lp"], config["fluid"]],
                                  sort_keys=True).encode())
    for module in (Path(__file__), Path(oversub.__file__), Path(hc.__file__)):
        h.update(module.read_bytes())
    return h.hexdigest()[:24]


def _state_key(state: dict) -> dict:
    return {"model": state["model"], "k": state["k"], "x": state.get("x")}


def _state_order(state: dict):
    models = ["none", "spine", "aggregation", "leaf", "tor", "link", "random"]
    return models.index(state["model"]), state.get("x") or 0, state["k"]
