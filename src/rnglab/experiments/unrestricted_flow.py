"""P3-U18. P3-U14's 16-GPU-rack background question under unrestricted splittable flow.

The inputs are the committed P3-U14 record: five 128-rack graphs, the outside and inside GPU arm
reservations and three fixed-point-free background permutations per graph, plus the full baseline on the
same permutations. Every input is rebuilt and must equal the record (plan, residual routing hash,
traffic hash) before any LP runs. Background racks then send on every residual directed link with GPU
racks free to forward, and rnglab.mcflow gives r* with exact certificates:

    r_up  largest load of path flows that conserve exactly (an achievable r)
    r_lo  max(weak-duality bound from arc lengths, per-node cut bound)

A case passes when r_up <= 1 + eps and fails only when r_lo > 1 + eps; anything else is unresolved.
When r_lo <= 1 < r_up, one more LP at r fixed to 1 looks for an exact rational flow (refine).
Finished cases are checkpointed under a key of code, inputs and options, and re-verified on reuse.
"""

import json
import tempfile
from collections import Counter
from fractions import Fraction
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path

import numpy as np

from rnglab import mcflow
from rnglab.experiments import gpu_slice
from rnglab.topology import is_simple

ROOT = Path(__file__).resolve().parents[3]
UNIT = "p3u18"
CODE = [Path(mcflow.__file__), Path(__file__), Path(gpu_slice.__file__)]


def digest(*arrays) -> str:
    h = sha256()
    for a in arrays:
        h.update(np.ascontiguousarray(a, dtype="<i8").tobytes())
    return h.hexdigest()


def edge_array(links) -> np.ndarray:
    return np.array(sorted(links), dtype=np.int64).reshape(-1, 2)


def load_source(config: dict) -> dict:
    """The P3-U14 record, refused unless its bytes, provenance and settings match this config."""
    source = config["source"]
    blob = (ROOT / source["record"]).read_bytes()
    if sha256(blob).hexdigest() != source["sha256"]:
        raise ValueError("P3-U14 record bytes differ from the pinned sha256")
    record = json.loads(blob)
    u14 = record["config"]
    if record["kind"] != "gpu_slice" or record["git"]["dirty"] is not False:
        raise ValueError("P3-U14 record is not a clean gpu_slice run")
    if (u14["seeds"] != config["seeds"] or u14["permutations"] != config["permutations"]
            or u14["policies"] != config["policies"] or config["gpu_racks"] not in u14["gpu_racks"]
            or any(u14["fabric"][k] != v for k, v in config["fabric"].items())):
        raise ValueError("config does not select the P3-U14 sample")
    return record


def inputs(record: dict, config: dict):
    """Yield one (key, network, facts) per case after matching every input to the P3-U14 record."""
    u14, m = record["config"], config["gpu_racks"]
    k = u14["fabric"]["nics"]
    stored = {(c["seed"], c["racks"], c["policy"]): c for c in record["result"]["cases"]}
    for seed in config["seeds"]:
        topo = gpu_slice.fabric(u14, seed)
        if not is_simple(topo) or topo.n != u14["fabric"]["n"] or set(topo.degree.tolist()) != {u14["fabric"]["d"]}:
            raise ValueError(f"seed {seed}: graph is not simple {u14['fabric']['d']}-regular")
        links = gpu_slice.edges(topo)
        for policy in config["policies"]:
            case = stored[(seed, m, policy)]
            plan, residual, _ = gpu_slice.prepare(topo, m, policy, u14, seed)
            if plan != case["plan"]:
                raise ValueError(f"seed {seed} {policy}: reservation or routing hash differs from P3-U14")
            removed = (gpu_slice.certificate(topo, m, k, policy, case["plan"], u14["transit_ports"])
                       if policy != "full" else set())
            if (gpu_slice.edges(residual) != links - removed or not is_simple(residual)
                    or len(removed) != case["plan"]["links"]):
                raise ValueError(f"seed {seed} {policy}: residual links are not the graph minus the arms")
            rows = {row["draw"]: row for row in case["rows"]}
            for draw in config["permutations"]:
                matrix = gpu_slice.background(topo, seed, m, draw)
                if gpu_slice.digest(matrix.src, matrix.dst) != rows[draw]["traffic_sha256"]:
                    raise ValueError(f"seed {seed} {policy} draw {draw}: permutation differs from P3-U14")
                racks = np.arange(m, topo.n)
                if (not np.array_equal(np.sort(matrix.src), racks) or not np.array_equal(np.sort(matrix.dst), racks)
                        or np.any(matrix.src == matrix.dst)):
                    raise ValueError("background traffic is not a derangement of the background racks")
                demand = matrix.rate * residual.capacity[matrix.src]
                if not np.all(demand == k):
                    raise ValueError("background demand is not one full rack per pair")
                net = mcflow.from_topology(residual, matrix.src, matrix.dst, demand.astype(np.int64))
                facts = {
                    "graph_sha256": digest(edge_array(links)),
                    "removed_sha256": digest(edge_array(removed)),
                    "arcs_sha256": digest(net.tail, net.head, net.cap),
                    "demand_sha256": digest(net.src, net.dst, net.demand),
                    "routing_sha256": case["plan"]["routing_sha256"],
                    "traffic_sha256": rows[draw]["traffic_sha256"],
                    "links": len(links), "removed_links": len(removed), "arcs": int(net.tail.size),
                    "commodities": int(net.src.size), "demand": k,
                    "u14": {key: rows[draw][key] for key in ("status", "r", "r_dual", "r_feasible", "r_split")},
                }
                yield {"seed": seed, "policy": policy, "draw": draw}, net, facts


def bounds(net: mcflow.Network, certificate: dict | None, eps: Fraction) -> dict:
    """Exact bounds and their verdict. Any check failure leaves the bound out, never a guess."""
    out = {"r_lo_cut": mcflow.cut(net)}
    errors = []
    if certificate is not None:
        try:
            checked = mcflow.primal(net, certificate["paths"])
            out.update(r_up=checked["r_up"], peak_arc=checked["arc"], paths=checked["paths"],
                       scaled_commodities=checked["scaled_commodities"])
        except ValueError as error:
            errors.append(f"primal: {error}")
        try:
            out["r_lo_dual"] = mcflow.dual(net, certificate["lengths"])
        except ValueError as error:
            errors.append(f"dual: {error}")
    out["r_lo"] = max(out["r_lo_cut"], out.get("r_lo_dual", Fraction(0)))
    out["errors"] = errors
    return out


def verdict(row: dict, eps: Fraction, gap: Fraction) -> dict:
    up, lo = row.get("r_up"), row["r_lo"]
    if up is not None and lo > up:
        raise ValueError("certified lower bound above certified upper bound")
    if up is not None and up <= 1 + eps:
        label = "pass"
    elif lo > 1 + eps:
        label = "fail"
    elif row["status"] == "Time limit reached":
        label = "timeout"
    elif row["status"] != "Optimal" or row["errors"]:
        label = "solver_failure"
    else:
        label = "unresolved"
    return {"verdict": label, "exact_le_one": up is not None and up <= 1, "above_one": lo > 1,
            "optimal": row["status"] == "Optimal" and up is not None and up - lo <= gap}


def _fingerprint() -> str:
    h = sha256()
    for path in CODE:
        h.update(path.name.encode())
        h.update(path.read_bytes())
    for name in ("highspy", "numpy", "scipy"):
        h.update(f"{name}={version(name)}".encode())
    return h.hexdigest()


def _text(value):
    return str(value) if isinstance(value, Fraction) else value


def measure(net: mcflow.Network, config: dict) -> dict:
    eps, gap = Fraction(str(config["epsilon"])), Fraction(str(config["optimality_gap"]))
    lp, cert_opts = config["lp"], config["certificate"]
    options = {"solver": lp["solver"], "crossover": lp["crossover"], "tolerance": lp["tolerance"],
               "threads": lp["threads"], "time_limit": min(float(lp["time_limit"]), 3600.0)}
    sol = mcflow.solve(net, **options)
    certificate = mcflow.certify(net, sol, **cert_opts) if np.isfinite(sol.r) else None
    row = {"status": sol.status, "r_lp": sol.r, "dual_objective": sol.dual_objective,
           "size": sol.size, "stats": sol.stats}
    row.update(bounds(net, certificate, eps))
    row["refine"] = None
    if row.get("r_up") is not None and row["r_lo"] <= 1 < row["r_up"]:
        fixed = mcflow.solve(net, **options, fixed_r=1.0)
        refine = {"status": fixed.status, "stats": fixed.stats}
        if np.isfinite(fixed.r):
            attempt = mcflow.certify(net, fixed, **cert_opts)
            try:
                checked = mcflow.primal(net, attempt["paths"])
                refine.update(r_up=_text(checked["r_up"]), exact_commodities=attempt["exact_commodities"])
                if checked["r_up"] < row["r_up"]:
                    certificate["paths"] = attempt["paths"]
                    row.update(r_up=checked["r_up"], peak_arc=checked["arc"], paths=checked["paths"],
                               scaled_commodities=checked["scaled_commodities"])
                    refine["adopted"] = True
            except ValueError as error:
                refine["error"] = str(error)
        row["refine"] = refine
    row.update(verdict(row, eps, gap))
    if certificate is not None:
        certificate["sha256"] = sha256(json.dumps([certificate["paths"], certificate["lengths"]]).encode()).hexdigest()
    row["certificate"] = certificate
    return {key: _text(value) for key, value in row.items()}


def recheck(net: mcflow.Network, row: dict, config: dict) -> None:
    """Re-verify a stored row's certificate and verdict; raises when anything differs."""
    eps, gap = Fraction(str(config["epsilon"])), Fraction(str(config["optimality_gap"]))
    again = bounds(net, row["certificate"], eps)
    again["status"] = row["status"]
    again.update(verdict(again, eps, gap))
    for key in ("r_up", "r_lo", "r_lo_cut", "r_lo_dual", "verdict", "exact_le_one", "above_one", "optimal"):
        if _text(again.get(key)) != row.get(key):
            raise ValueError(f"checkpoint {key} differs on re-verification")


class Checkpoints:
    def __init__(self, config: dict):
        self.root = ROOT / config["checkpoints"]
        self.root.mkdir(parents=True, exist_ok=True)
        self.code = _fingerprint()

    def key(self, case: dict, facts: dict, config: dict) -> str:
        identity = {"unit": UNIT, "code": self.code, "case": case, "facts": facts,
                    **{k: config[k] for k in ("lp", "certificate", "epsilon", "optimality_gap")}}
        return sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()

    def load(self, key: str):
        path = self.root / f"{key}.json"
        return json.loads(path.read_text()) if path.is_file() else None

    def save(self, key: str, row: dict) -> None:
        with tempfile.NamedTemporaryFile("w", dir=self.root, delete=False) as tmp:
            json.dump(row, tmp)
        Path(tmp.name).replace(self.root / f"{key}.json")


def summary(cases: list[dict], config: dict) -> dict:
    out = {}
    for policy in config["policies"]:
        rows = [c for c in cases if c["policy"] == policy]
        by_seed = Counter(c["seed"] for c in rows if c["verdict"] == "pass")
        out[policy] = {"verdicts": dict(Counter(c["verdict"] for c in rows)),
                       "graphs_passing": sum(by_seed[s] == len(config["permutations"]) for s in config["seeds"]),
                       "permutations_passing": sum(by_seed.values()),
                       "exact_le_one": sum(c["exact_le_one"] for c in rows),
                       "above_one": sum(c["above_one"] for c in rows),
                       "optimal": sum(c["optimal"] for c in rows), "cases": len(rows)}
    return out


def run(config: dict, log) -> dict:
    record = load_source(config)
    store = Checkpoints(config)
    cases = []
    for case, net, facts in inputs(record, config):
        key = store.key(case, facts, config)
        row = store.load(key)
        if row is not None:
            recheck(net, row, config)
            origin = "reused"
        else:
            row = measure(net, config)
            store.save(key, row)
            origin = "fresh"
        if row.get("r_lo") is not None and Fraction(row["r_lo"]) > Fraction(facts["u14"]["r_split"]) + Fraction(1, 10**9):
            raise ValueError(f"{case}: certified lower bound above the Spraypoint load P3-U14 achieved")
        log.info("seed %d %s draw %d: %s %s, r_lp %.9f, r_up %.9f, r_lo %.9f, U14 r_split %.5f, %.1f s, %.0f MB, %s",
                 case["seed"], case["policy"], case["draw"], row["verdict"], row["status"], row["r_lp"],
                 float(Fraction(row["r_up"])) if row.get("r_up") else float("nan"), float(Fraction(row["r_lo"])),
                 facts["u14"]["r_split"], row["stats"]["solve_s"], row["stats"]["peak_rss_mb"], origin)
        cases.append({**case, "checkpoint": key, "origin": origin, "inputs": facts, **row})
    return {"highs": version("highspy"), "source_run": record["run"], "summary": summary(cases, config),
            "cases": cases}
