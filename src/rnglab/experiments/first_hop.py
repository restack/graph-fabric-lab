"""P3-U22. Replay U20 H in fixed order, matching the six U21 permutation inputs."""

import hashlib
import math
import multiprocessing
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from fractions import Fraction

import numpy as np

from rnglab import first_hop as fh
from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import physical_breakout as pb
from rnglab.experiments import physical_crossover as pc
from rnglab.experiments import reassigned_load as follow


@dataclass(frozen=True)
class Draw:
    identity: dict
    design: pc.ns.Candidate
    settings: dict
    sigma: np.ndarray | None


def packet_inputs(cfg):
    out = {}
    for source in cfg["packet_sources"]:
        run = follow._read(source)
        size = run["config"]["design"]["gpus"]
        if run["config"]["source"] != cfg["source"] or run["config"]["pilot"]:
            raise ValueError("packet control is not a full U21 run on H")
        for st in run["result"]["statics"]:
            case = st["case"]
            if case["fabric"] == "breakout" and case["workload"] == "reassigned":
                key = (size, case["seed"])
                if key in out:
                    raise ValueError("duplicate U21 control")
                data = st["inputs"]
                out[key] = (data["plant_sha256"], data["h_traffic_sha"])
    return out


def groups(cfg):
    """One group per wiring. Only the six U21 rows are primary, counted once."""
    h = follow._read(cfg["source"])
    settings = h["config"]
    if (h["seeds"] != cfg["seeds"] or settings["historical_seeds"] != cfg["primary_seeds"]
            or settings["spraypoint"] != cfg["spraypoint"] or settings["units"]["lane_gbps"] != 100):
        raise ValueError("seed, routing or lane mismatch")
    packets = packet_inputs(cfg)
    original = follow._read(settings["source"])
    batches = h["result"]["batches"]
    result = []
    seen = set()
    for case, design in zip(cfg["cases"], settings["cases"], strict=True):
        size = case["gpus"]
        if (size, case["tors"], case["fabric_ports"]) != (design["gpus"], design["n"], design["fabric_ports"]):
            raise ValueError("different wiring design")
        _, lanes = pb.candidates(design, settings["units"])
        old = pb.history(settings, original, design)
        counts = 0
        seeds = []
        for batch in batches:
            if batch["case"] != design:
                continue
            for block in batch["blocks"]:
                plant = block["plant"]
                seed = plant["seed"]
                seeds.append(seed)
                rows = block["records"] + [r for r in batch.get("controls", []) if r["seed"] == seed]
                draws = []
                for saved in rows:
                    kind, index = saved["kind"], saved["index"]
                    sigma = None
                    if kind == "reassigned":
                        sigma = np.asarray(block["stress"]["sigma"])
                    elif kind not in ("counting", "search"):
                        sigma, source_id = old[seed][kind, index]
                        if saved["original_sha"] != source_id:
                            raise ValueError("wrong historical control")
                    key = (plant["sha256"], saved["traffic_sha"])
                    bound = saved["upper"]
                    if (saved["seed"] != seed or saved["fabric_sha256"] != key[0] or key in seen
                            or saved["status"] != "Optimal" or not 0 < bound["num"] <= bound["den"]):
                        raise ValueError("duplicate, mismatched or infeasible H reference")
                    primary = kind == "reassigned" and seed in cfg["primary_seeds"]
                    if primary and packets.pop((size, seed), None) != key:
                        raise ValueError("U21 stress case does not match H")
                    seen.add(key)
                    info = {"gpus": size, "seed": seed, "kind": kind, "index": index, "primary": primary,
                            "fabric_sha256": key[0], "traffic_sha": key[1], "full_r": saved["r_split"],
                            "full_upper": str(Fraction(bound["num"], bound["den"])), "even_r": saved["ecmp_r"]}
                    draws.append(Draw(info, lanes, settings, sigma))
                result.append(draws)
                counts += len(draws)
        if seeds != cfg["seeds"] or counts != case["samples"]:
            raise ValueError("incomplete H sample")
    if packets:
        raise ValueError("unused U21 stress cases")
    return result


def reconstruct(draw):
    info = draw.identity
    seed = info["seed"]
    g, route, adj, via, plant = pc.fabric(draw.design, seed, draw.settings)
    tr = (pc.full_permutation(g, draw.sigma) if draw.sigma is not None
          else pc.matrix(g, adj, via, seed, info["kind"], info["index"]))
    if (plant["sha256"] != info["fabric_sha256"] or not np.all(tr.rate == 1)
            or aa.traffic_sha(tr, g.capacity) != info["traffic_sha"]):
        raise ValueError("reconstructed graph or demand differs from H")
    model = fh.build(g, route, aa.sigma_of(tr))
    even = g.arc_capacity * (g.capacity / g.link_degree)[g.arc_src]
    if not math.isclose(float((model.loads(even) / g.arc_capacity).max()), info["even_r"], rel_tol=1e-12):
        raise ValueError("uniform lane replay differs from H")
    return model, route, tr


def logline(row):
    key = f"{row['gpus']} {row['seed']} {row['kind']}[{row['index']}] {row['traffic_sha']}"
    return (f"{key} {row['status']} {row['verdict']} r={row['lp_r']} "
            f"[{row['lower']}, {row['upper']}] {row['digest']} {row['elapsed_s']:.6f}s")


def proof_digest(flow, prices):
    return hashlib.sha256(f"{flow}:{prices}".encode("ascii")).hexdigest()


def solve(draw, cfg):
    start = time.monotonic()
    model, _, _ = reconstruct(draw)
    status, r, x, duals = fh.optimize(model, **cfg["lp"])
    row = {**draw.identity, "status": status, "lp_r": r, "verdict": "unresolved",
           "lower": None, "upper": None, "flow": None, "prices": None}
    if status == "Optimal":
        ticks = fh.integer_flow(model.graph, x, cfg["flow_scale"])
        prices = aa.lengths_from_duals(duals, 1, cfg["price_bits"])
        if prices is None:
            raise ValueError("missing positive prices")
        lo, hi = fh.bounds(model, ticks, prices, flow_scale=cfg["flow_scale"], bound_scale=cfg["bound_scale"])
        row.update(lower=str(lo), upper=str(hi), verdict=fh.classify(lo, hi),
                   flow=aa.pack(ticks, "<u4"), prices=aa.pack(prices, "<u4"))
    row["digest"] = proof_digest(row["flow"], row["prices"])
    row["elapsed_s"] = time.monotonic() - start
    if row["elapsed_s"] >= 3600:
        raise TimeoutError("first-hop LP wall time budget exhausted")
    return row


def run(config, log):
    sample = groups(config)
    workers = config["workers"]
    rows = []
    with ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context("spawn")) as pool:
        for i in range(0, len(sample), workers):
            wave = sample[i:i + workers]
            for j in range(max(map(len, wave))):
                jobs = [pool.submit(solve, group[j], config) for group in wave if j < len(group)]
                for job in jobs:
                    row = job.result()
                    log.info(logline(row))
                    rows.append(row)
    return {"records": rows}
