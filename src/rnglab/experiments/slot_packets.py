"""P3-U22d, U22f and U22g. Replay U21 stress cases with constrained first-hop tables."""

import csv
import multiprocessing
import shutil
import tempfile
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from rnglab import htsim_export as hx
from rnglab import slot_tables as files
from rnglab import sparse_tables
from rnglab.experiments import breakout_inputs as bi
from rnglab.experiments import breakout_packets as bp
from rnglab.experiments import breakout_static as bs
from rnglab.experiments import physical_archive as archive
from rnglab.experiments import reassigned_load as source
from rnglab.experiments import sparse_pointing as study


@dataclass
class Trial:
    size: int
    variant: str
    cfg: dict
    reference: dict
    oracle: dict
    clos: dict
    proof: dict
    digest: str | None
    scale: int
    first_hops: np.ndarray | None = None

    @property
    def seed(self):
        return self.reference["case"]["seed"]


def trials(cfg):
    """Bind each variant to one U21 control and one pinned capacity study."""
    studies = {key: source._read(ref) for key, ref in cfg["sources"].items()}
    plan = studies["first_only"]["config"]
    if cfg["seeds"] != plan["primary_seeds"] or cfg["repeat_seed"] not in cfg["seeds"]:
        raise ValueError("unexpected U21 seed set")
    digests = {}
    if "neighbors" in studies:
        with (bi.ROOT / "phase3/notes/u22b-weights.tsv").open() as stream:
            digests = {int(row["seed"]): row["weight_sha256"] for row in csv.DictReader(stream, delimiter="\t")}
    if "sparse" in studies and studies["sparse"]["config"]["source"] != cfg["sources"]["first_only"]:
        raise ValueError("different U22e input")
    refs = plan["packet_sources"]
    allowed = {}
    if "sparse" in studies and "neighbor_source" in studies["sparse"]["config"]:
        # Select the packet scale from the pinned study. Rebuild the allowed
        # outputs from the H witness and check its U22b control on the way.
        joint = studies["sparse"]["config"]
        refs = [ref for case, ref in zip(plan["cases"], refs, strict=True) if case["gpus"] in joint["gpus"]]
        for item in study.sample(joint):
            cols, info = study.prepare(item, joint)
            allowed[info["fabric_sha256"], info["traffic_sha"]] = (info["first_hops_sha256"], cols.allowed)
    out = []
    for spec, ref in zip(cfg["cases"], refs, strict=True):
        packet = source._read(ref)
        settings, result = packet["config"], packet["result"]
        design, size = settings["design"], spec["gpus"]
        if (settings["pilot"] or settings["size_scale"] != 1 or settings["source"] != plan["source"]
                or design["gpus"] != size or design["tors"] != spec["tors"]
                or result["engine"]["binary_sha256"] != cfg["binary_sha256"]):
            raise ValueError("different U21 case or simulator")
        for seed in cfg["seeds"]:
            case = {"fabric": "breakout", "workload": "reassigned", "seed": seed}
            baseline = {**case, "fabric": "fat_tree"}
            st, = (s for s in result["statics"] if s["case"] == case)
            other, = (s for s in result["statics"] if s["case"] == baseline)
            oracle, = (p for p in result["records"] if p["case"] == case and p["mode"] == "oracle")
            clos, = (p for p in result["records"] if p["case"] == baseline and p["mode"] == "oblivious")
            inputs = st["inputs"]
            if (oracle["static_key"] != st["key"] or oracle["weight_sha256"] != st["weight_sha256"]
                    or clos["static_key"] != other["key"]
                    or any(inputs[k] != other["inputs"][k] for k in ("matrix_sha256", "t_nic_s", "connections"))):
                raise ValueError("unpaired oracle or Clos")
            labels = (["repeat"] if seed == cfg["repeat_seed"] else []) + spec["variants"]
            for variant in labels:
                row = {}
                mask = None
                scale = plan["flow_scale"]
                digest = st["weight_sha256"] if variant == "repeat" else None
                if variant != "repeat":
                    key = variant.partition("_")[0] if variant.startswith(("slots_", "sparse_")) else variant
                    origin = studies[key]
                    if variant.startswith("sparse_"):
                        scale = origin["config"]["flow_scale"]
                    row, = (r for r in origin["result"]["records"] if r["fabric_sha256"] == inputs["plant_sha256"]
                            and r["traffic_sha"] == inputs["h_traffic_sha"])
                    if allowed:
                        expected, mask = allowed[row["fabric_sha256"], row["traffic_sha"]]
                        if row["first_hops_sha256"] != expected:
                            raise ValueError("wrong neighbor mask")
                    if row["seed"] != seed:
                        raise ValueError("wrong wiring seed")
                    if variant.startswith("slots_") and (row["width"], row["demand"], row["verdict"]) != (
                            spec["narrow"], spec["full"], "exact"):
                        raise ValueError("different slot limits")
                    if variant == "neighbors":
                        digest = digests[seed]
                out.append(Trial(size, variant, settings, st, oracle, clos, row, digest, scale, mask))
    return out


def prepare(trial, directory, *, cache=None):
    """Build a fresh table. A repeat may use the original checked U21 weight file."""
    cfg, ref = trial.cfg, trial.reference
    case = ref["case"]
    scene = bi.export(cfg, case, directory)
    if not archive.matches(scene.inputs, ref["inputs"]):
        raise ValueError("not the same inputs as U21")
    path = directory / "variant.weights"
    if trial.variant == "repeat":
        weights = {"weight_sha256": ref["weight_sha256"], "quantized_r": ref["quantized_r"], **ref["rows"]}
        if cache is not None:
            original = bi.ROOT / "results" / (cfg["experiment"] + "-checkpoint") / (ref["key"] + ".weights")
            if original.is_file():
                shutil.copyfile(original, path)
            else:
                bs.solve(cfg, scene, path)
            actual = files.check_file(path, scene.topo, scene.route, scene.demand)
            if not archive.matches(actual, weights):
                raise ValueError("different U21 repeat weights")
    elif trial.variant in ("sparse_scale", "sparse_max"):
        weights = sparse_tables.write(path, scene, trial.variant, trial.proof, trial.scale,
                                      first_hops=trial.first_hops)
    else:
        weights = files.write(path, scene, trial.variant, trial.proof, flow_scale=trial.scale,
                              weight_scale=cfg["modes"]["oracle"]["weight_scale"])
    if trial.digest is not None and trial.digest != weights["weight_sha256"]:
        raise ValueError("archived weights mismatch")
    key = bi.digest([trial.size, trial.variant, ref["key"], weights])
    static = {"gpus": trial.size, "variant": trial.variant, "case": case, "inputs": scene.inputs,
              "parent": ref["key"], "key": key, **weights}
    if cache is not None:
        path.replace(cache / (key + ".weights"))
    return scene, static


def same_repeat(packet, reference):
    """Wall times and trace hashes include elapsed host time. Compare simulated data."""
    def data(item):
        fields = ("case", "args", "weight_sha256", "trace", "finish_ps", "completion", "delivered_bytes",
                  "rx_mismatch")
        return {**{k: item[k] for k in fields},
                "header": {k: v for k, v in item["header"].items() if k != "wall_s"}}

    return archive.matches(data(packet), data(reference))


def logline(item):
    st, row = item["static"], item["packet"]
    return (f"{st['gpus']} {st['variant']} seed={st['case']['seed']} T={row['completion']['t_s']} "
            f"r={st['quantized_r']} events={row['header']['events']} rx={row['rx_mismatch']} "
            f"cached={row['from_checkpoint']} sha256={bi.digest(item)}")


def run(config, log):
    commit = bs.clean_head(config)
    engine = {"code": bi.source_id(commit, packets=True), "binary_sha256": bi.sha(bp.BINARY),
              "upstream": (hx.HTSIM_DIR / "COMMIT").read_text().strip()}
    if engine["binary_sha256"] != config["binary_sha256"]:
        raise ValueError("expected the pinned U21 htsim_breakout")
    cache = bs.cache_dir(config)
    items = trials(config)
    # Only one new table in memory at a time. Repeats start first, then longer jobs.
    ordered = sorted(items, key=lambda t: (t.variant != "repeat", -t.size, t.variant, t.seed))
    jobs = []
    for trial in ordered:
        with tempfile.TemporaryDirectory(dir=cache) as name:
            _, static = prepare(trial, Path(name), cache=cache)
            jobs.append((trial, static))
    log.info("engine %s prepared %s jobs", bi.digest(engine), len(jobs))
    results = {}
    with ProcessPoolExecutor(config["workers"], mp_context=multiprocessing.get_context("spawn")) as pool:
        futures = {}
        for trial, static in jobs:
            settings = {**trial.cfg, "experiment": config["experiment"]}
            future = pool.submit(bp.execute, settings, static, "oracle", engine, commit)
            futures[future] = trial, static
        for future in as_completed(futures):
            trial, static = futures[future]
            row = future.result()
            if trial.variant == "repeat" and not same_repeat(row, trial.oracle):
                for pending in futures:
                    pending.cancel()
                raise ValueError("U21 packet replay failed")
            item = {"static": static, "packet": row}
            log.info(logline(item))
            results[static["key"]] = item
    if bi.sha(bp.BINARY) != engine["binary_sha256"]:
        raise ValueError("simulator changed during experiment")
    return {"engine": engine, "records": [results[s["key"]] for _, s in jobs]}
