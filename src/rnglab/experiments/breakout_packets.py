"""P3-U21. Run one complete physical/regular/Clos comparison at a common 400 Gb/s NIC rate.

Build third_party/uet-htsim/build.sh and scripts/p3u21_build.sh, then run the YAML
with rnglab. Use a memory-limited scope. RNGLAB_U21_WORKERS adjusts concurrency
(default 1). Per-job completion vectors in the record are in connection-file order,
picoseconds, signed little-endian int64, zlib then Base64. Traces are streamed.
"""

import multiprocessing
import os
import resource
import subprocess
import tempfile
import time
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from pathlib import Path

from rnglab import breakout_trace
from rnglab import htsim_collectives as hc
from rnglab import htsim_export as hx
from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import breakout_inputs as bi
from rnglab.experiments import breakout_static as bs

BINARY = hx.HTSIM_DIR / "build" / "htsim_breakout"


def command(cfg, case, mode):
    settings = cfg["modes"][mode]
    sim = cfg["sim"]
    gbps = cfg["units"]["lane_gbps" if case["fabric"] == "breakout" else "nic_gbps"]
    args = ["-graph", "graph.txt", "-tm", "matrix.cm", "-o", "trace.txt", "-trace",
            "-transport", sim["transport"], "-lb", settings["lb"], "-paths", settings["paths"],
            "-linkspeed_gbps", gbps, "-mtu", sim["mtu"], "-hop_latency_us", sim["hop_latency_us"],
            "-switch_latency_us", sim["switch_latency_us"], "-seed", case["seed"],
            "-end_us", sim["end_us"], "-window_us", 0, sim["end_us"]]
    if mode == "oracle":
        args += ["-weights", "weights.txt"]
    return list(map(str, args))


def identity(cfg, static, mode, engine):
    case = static["case"]
    job = dict(case=case, mode=mode, static_key=static["key"], args=command(cfg, case, mode),
               weight_sha256=static["weight_sha256"] if mode == "oracle" else None)
    return job | {"key": bi.digest([job, engine])}


def times(finish_ps, inputs):
    """T is the last sender completion. Keep a missing value if even one flow did not finish."""
    if (finish_ps < 0).any():
        return dict(t_s=None, t_over_nic=None, efficiency=None, goodput_gbps=None)
    t = int(finish_ps.max()) * 1.0e-12
    return dict(t_s=t, t_over_nic=t / inputs["t_nic_s"], efficiency=inputs["t_nic_s"] / t,
                goodput_gbps=inputs["payload_bytes"] * 8e-9 / (inputs["hosts"] * t))


def measure(scene, path):
    res, trace = breakout_trace.read_trace(path, scene.links, scene.route, scene.hosts, scene.schedule)
    header = dict(res.header, window_ps=list(res.header["window_ps"]))
    wire = hc.wire_bytes(scene.schedule.size, header["mtu"])
    short = (res.rx_end != wire) | (res.rx_window[:, 0] != 0) | (res.rx_window[:, 1] != res.rx_end)
    return dict(header=header, trace=trace, finish_ps=aa.pack(res.finish_ps, "<i8"),
                delivered_bytes=int(res.rx_end.sum()), rx_mismatch=int(short.sum()),
                completion=times(res.finish_ps, scene.inputs))


def execute(cfg, static, mode, engine, commit):
    cache = bs.cache_dir(cfg)
    job = identity(cfg, static, mode, engine)
    path = cache / (job["key"] + ".sim")
    if path.exists():
        saved = bs.load(path, job["key"])
        if any(saved[k] != v for k, v in job.items()):
            raise ValueError("different job in packet checkpoint")
        return saved | {"from_checkpoint": True}
    if bi.sha(BINARY) != engine["binary_sha256"]:
        raise ValueError("simulator changed")
    with tempfile.TemporaryDirectory(dir=cache) as directory:
        folder = Path(directory)
        scene = bi.export(cfg, job["case"], folder)
        if static["inputs"] != scene.inputs:
            raise ValueError("simulator inputs differ from the LP")
        if mode == "oracle":
            (folder / "weights.txt").symlink_to(bs.check_weight(cache, static))
        start = time.monotonic()
        proc = subprocess.run([BINARY, *job["args"]], cwd=folder, capture_output=True)
        simulated = time.monotonic() - start
        if proc.returncode:
            raise RuntimeError(f"htsim_breakout exited {proc.returncode}: {proc.stderr[-1024:]!r}")
        trace = folder / "trace.txt"
        start = time.monotonic()
        row = measure(scene, trace)
        row.update(output_sha256=bi.sha(trace), output_bytes=trace.stat().st_size, commit=commit,
                   process_s=simulated, read_s=time.monotonic() - start,
                   sim_rss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                   reader_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, **job)
        bs.save(path, row)
    return row | {"from_checkpoint": False}


def logline(row):
    t = row["completion"]["t_s"]
    return (f"packet {bi.label(row['case'])}-{row['mode']} T={t} "
            f"events={row['header']['events']} rows={row['trace']['trace_rows']} "
            f"rss_kib={row['sim_rss_kib']}/{row['reader_rss_kib']} "
            f"cached={row['from_checkpoint']} sha256={bi.digest(row)}")


def cost(static, mode):
    """Scheduling estimates in GiB, not a memory limit. The cgroup provides the hard limit."""
    case = static["case"]
    if static["inputs"]["hosts"] <= 2560:
        return 4
    if case["workload"] == "all_to_all":
        if case["fabric"] == "breakout":
            return 15 if mode != "reps" else 11
        return 12
    if case["fabric"] == "breakout":
        return 5
    return 4


def schedule(cfg, statics, engine, commit, log):
    workers = int(os.getenv("RNGLAB_U21_WORKERS", "1"))
    if not 1 <= workers <= 8:
        raise ValueError("use 1 to 8 simulator workers")
    pending = [(st, mode) for st, (case, modes) in zip(statics, bi.cases(cfg), strict=True)
               for mode in modes]
    results, active = {}, {}
    # Hardest traces first. Leave space for smaller jobs while one is running.
    queue = sorted(pending, key=lambda job: -cost(*job))
    with ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("spawn"),
                             max_tasks_per_child=1) as pool:
        while queue or active:
            free = 29 - sum(active.values())
            while len(active) < workers:
                idx = next((i for i, job in enumerate(queue) if cost(*job) <= free), None)
                if idx is None:
                    break
                static, mode = queue.pop(idx)
                weight = cost(static, mode)
                log.info("start %s-%s", bi.label(static["case"]), mode)
                task = pool.submit(execute, cfg, static, mode, engine, commit)
                active[task] = weight
                free -= weight
            done, _ = wait(active, return_when=FIRST_COMPLETED)
            for future in done:
                del active[future]
                row = future.result()
                results[row["static_key"], row["mode"]] = row
                log.info(logline(row))
    return [results[static["key"], mode] for static, mode in pending]


def run(config, log):
    commit = bs.clean_head(config)
    if not BINARY.is_file():
        raise FileNotFoundError("run third_party/uet-htsim/build.sh and scripts/p3u21_build.sh first")
    engine = dict(code=bi.source_id(commit, packets=True), binary_sha256=bi.sha(BINARY),
                  upstream=(hx.HTSIM_DIR / "COMMIT").read_text().strip())
    log.info("engine %s", bi.digest(engine))
    statics = bs.stage(config, log, commit)
    paired = {}
    for static in statics:
        case, inputs = static["case"], static["inputs"]
        key = case["workload"], case["seed"]
        ref = inputs["matrix_sha256"], inputs["t_nic_s"]
        if paired.setdefault(key, ref) != ref:
            raise ValueError(f"unpaired matrices or NIC times for {key}")
    records = schedule(config, statics, engine, commit, log)
    if bi.sha(BINARY) != engine["binary_sha256"]:
        raise ValueError("simulator changed during experiment")
    return dict(engine=engine, statics=statics, records=records)
