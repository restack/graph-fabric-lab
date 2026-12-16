"""P3-U19: htsim_graph against uet-htsim's own recorded load-balancing validation.

The target is upstream's `validate_outputs/validate_load_balancing_snd.out` at the commit that
recorded it (`upstream.recorded_commit`): ten 1024-host permutations of 2,000,000 B on upstream's
k=16 three-tier fat tree, NSCC sender CC, 128 entropy values. phase3/notes/u19.md section 1 holds
the registered plan; this module only measures, and `verdicts` applies the registered rules.

Layers (config `layers`, run in this order, one process at a time):

  L0   recorded-commit htsim_uec, every experiment, the recorded command line (seed 13 by default)
  L1   pinned-commit htsim_uec, the same ten command lines
  L1b  pinned htsim_uec, the `calibrated` experiments, `-seed s` for every config seed
  L2   pinned htsim_graph on the exported fat tree, the `calibrated` experiments, `-seed s`
  D    htsim_graph again for `determinism.experiment` at `determinism.seed`

Every run records each connection's finish time (us; all connections start at 0, so this is its
FCT), ordered by source host, plus tail (max), min, median, p99, tail/min and the finished count.
htsim_uec also gives its closing packet summary (New, Rtx, ACKs, NACKs, ...). The checkpoint
holds the full FCT vector; result.json holds its sha256 and the statistics.

Inputs are checked first: the four upstream files' sha256 at both commits (I1), the recorded
table parsed from the .out against `experiments[].recorded`, and every experiment's parameters
against the `!Param` lines of the spec file. The exported fabric is checked against upstream's
FatTreeTopology wiring under the core relabelling in `upstream_edges` (S1).
"""

import gzip
import hashlib
import json
import math
import os
import re
import signal
import subprocess
import tempfile
import time
from functools import cache
from pathlib import Path

import numpy as np
from scipy import stats

from rnglab import htsim_export as hx
from rnglab.experiments.fabric_lp import _fabric

ROOT = Path(__file__).resolve().parents[3]
RUN_FORMAT = 1
TIME = Path("/usr/bin/time")  # GNU time, for each simulator's own peak RSS
FINISHED = re.compile(r"^Flow Uec_(\d+)_(\d+) flowId (\d+) .* finished at (\S+) total messages (\d+)")
SUMMARY = re.compile(r"^New: (\d+) Rtx: (\d+) RTS: (\d+) Bounced: (\d+) ACKs: (\d+) NACKs: (\d+) Pulls: (\d+)"
                     r" sleek_pkts: (\d+)")
SUMMARY_KEYS = ("new", "rtx", "rts", "bounced", "acks", "nacks", "pulls", "sleek")
NSCC_STATIC = re.compile(r"^Initializing static NSCC parameters:.*$", re.M)
ECN_LINE = re.compile(r"^queue_id \d+ ecn_low (\d+) ecn_high (\d+)$", re.M)


# ---------------------------------------------------------------- the experiment


def run(config: dict, log) -> dict:
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(var, "1")
    checkpoint = ROOT / config["checkpoint"]
    (checkpoint / "tmp").mkdir(parents=True, exist_ok=True)
    log.info("MemAvailable %s kB at start", _mem_available())

    sources = check_sources(config)
    log.info("I1 sources: %s", "ok" if sources["ok"] else sources["problems"])
    if not sources["ok"]:
        raise ValueError(f"upstream sources differ from the registered ones: {sources['problems']}")
    binaries = describe_binaries(config)
    for name, b in binaries.items():
        log.info("I2 %s: %s %s, commit %s, clean %s", name, b["path"], b["sha256"][:16], b["commit"], b["clean"])

    topo, routing = _fabric(config["fabric"], 0)
    hosts = hx.hosts_per_switch(topo, config["fabric"]["hosts_per_switch"])
    fabric = check_fabric(topo, routing, hosts, config["fabric"])
    log.info("S1 fabric: %s", "ok" if fabric["ok"] else fabric["problems"])
    inputs = checkpoint / "inputs"
    inputs.mkdir(exist_ok=True)
    graph = inputs / "graph.txt"
    hx.write_graph(graph, topo, routing, hosts)
    matrix = upstream_path(config, "matrix")

    runs = []
    t0 = time.perf_counter()
    plan = jobs(config)
    for i, job in enumerate(plan, start=1):
        record = one(config, job, binaries, matrix, graph, checkpoint)
        runs.append(record)
        s = record["stats"]
        log.info("[%d/%d %.0f s] %s %s seed %s: tail %.3f us, min %.3f, median %.3f, finished %d/%d, wall %.1f s, "
                 "simulator max RSS %s MB%s", i, len(plan), time.perf_counter() - t0, job["layer"], job["experiment"],
                 job["seed"] if job["seed"] is not None else "default", s["tail_us"], s["min_us"], s["median_us"],
                 s["finished"], s["connections"], record["wall_s"],
                 "-" if record.get("sim_maxrss_kb") is None else f"{record['sim_maxrss_kb'] / 1024:.0f}",
                 " (checkpoint)" if record["from_checkpoint"] else "")
        if i % 20 == 0:
            log.info("MemAvailable %s kB", _mem_available())

    result = {"sources": sources, "binaries": binaries, "fabric": fabric,
              "graph_sha256": _sha256_file(graph), "matrix_sha256": _sha256_file(matrix),
              "runs": [{k: v for k, v in r.items() if k != "fct_us"} for r in runs]}
    result["static"] = static_check(runs, config)
    log.info("S2 static: %s", "ok" if result["static"]["ok"] else result["static"]["problems"])
    result["verdicts"] = verdicts(result["runs"], config)
    for key, row in result["verdicts"]["calibration"].items():
        log.info("C %s: d %+.2f%% [%+.2f, %+.2f] %s, spread %+.3f %s, median %+.2f%% %s, rho %s %s",
                 key, 100 * row["c1"]["d"], 100 * row["c1"]["ci"][0], 100 * row["c1"]["ci"][1], row["c1"]["word"],
                 row["c2"]["diff"], row["c2"]["ok"], 100 * row["c3"]["d"], row["c3"]["ok"],
                 "-" if row["c4"] is None else f"{row['c4']['diff']:+.3f}", "-" if row["c4"] is None else row["c4"]["ok"])
    log.info("verdict %s", result["verdicts"]["overall"])
    return result


def jobs(config: dict) -> list[dict]:
    """Every run in execution order. seed None means the recorded command line (upstream default)."""
    keys = [e["key"] for e in config["experiments"]]
    out = []
    for layer in ("L0", "L1"):
        out += [{"layer": layer, "experiment": k, "seed": None, "repeat": 0} for k in keys]
    for seed in config["seeds"]:
        for k in config["calibrated"]:
            out += [{"layer": "L1b", "experiment": k, "seed": seed, "repeat": 0},
                    {"layer": "L2", "experiment": k, "seed": seed, "repeat": 0}]
    d = config["determinism"]
    out.append({"layer": "D", "experiment": d["experiment"], "seed": d["seed"], "repeat": 1})
    return out


def one(config: dict, job: dict, binaries: dict, matrix: Path, graph: Path, checkpoint: Path) -> dict:
    exp = experiment(config, job["experiment"])
    if job["layer"] in ("L2", "D"):
        binary = binaries["graph"]
        args = graph_args(config, exp, job["seed"])
        inputs = {"graph": _sha256_file(graph), "matrix": _sha256_file(matrix)}
    else:
        binary = binaries["recorded" if job["layer"] == "L0" else "pinned"]
        args = list(map(str, exp["params"])) + ([] if job["seed"] is None else ["-seed", str(job["seed"])])
        inputs = {"matrix": _sha256_file(matrix)}
    key = _key({"format": RUN_FORMAT, "binary": binary["sha256"], "inputs": inputs, "args": args,
                "repeat": job["repeat"]})
    path = checkpoint / f"{key}.json"
    if path.exists():
        return json.loads(path.read_text()) | {"from_checkpoint": True}

    with tempfile.TemporaryDirectory(prefix="p3u19-", dir=checkpoint / "tmp") as tmp:
        tmp = Path(tmp)
        if binary["kind"] == "htsim_graph":
            out = tmp / "out.txt"
            cmd = [binary["path"], "-graph", str(graph), "-tm", str(matrix), "-o", str(out),
                   "-stdout", str(tmp / "console.txt")] + args
            wall, rss, code, _, own = spawn(cmd, tmp, config["timeout_s"])
            if code != 0:
                raise RuntimeError(f"htsim_graph exited {code} for {job}")
            res = hx.parse(out)
            console = (tmp / "console.txt").read_text()
            fct, src = graph_fct(res)
            extra = {"events": int(res.header["events"]), "rtt_ps": int(res.header["rtt_ps"]),
                     "bdp_pkt": int(res.header["bdp_pkt"]), "queue_bytes": int(res.header["queue_bytes"]),
                     "mtu": int(res.header["mtu"]), "linkspeed_bps": int(res.header["linkspeed_bps"])}
            counters = None
        else:
            cmd = [binary["path"], "-tm", str(matrix)] + args
            wall, rss, code, console, own = spawn(cmd, tmp, config["timeout_s"])
            if code != 0:
                raise RuntimeError(f"htsim_uec exited {code} for {job}")
            parsed = parse_uec(console)
            fct, src, counters = parsed["fct_us"], parsed["src"], parsed["summary"]
            extra = {"first_line_us": parsed["first_line_us"], "last_line_us": parsed["last_line_us"]}
        raw = gzip.compress(console.encode())

    connections = int(config["connections"])
    record = {**job, "binary": binary["name"], "binary_sha256": binary["sha256"], "args": args, "inputs": inputs,
              "key": key, "wall_s": wall, "maxrss_kb": rss, "sim_maxrss_kb": own, "stats": fct_stats(fct, connections),
              "fct_sha256": fct_digest(fct, src), "summary": counters, **extra,
              "nscc_static": _first(NSCC_STATIC, console), "ecn": [list(map(int, m)) for m in ECN_LINE.findall(console)]}
    _write(path, record | {"fct_us": fct.tolist(), "src": src.tolist()})
    (checkpoint / f"{key}.console.gz").write_bytes(raw)
    return record | {"from_checkpoint": False}


def graph_args(config: dict, exp: dict, seed: int) -> list[str]:
    g = config["graph"]
    return ["-transport", "uec", "-lb", exp["graph_lb"], "-paths", str(g["paths"]), "-end_us", str(g["end_us"]),
            "-seed", str(seed)] + list(map(str, g["extra"]))


def spawn(cmd: list, cwd: Path, timeout_s: float) -> tuple[float, int, int, str, int | None]:
    """Run one simulator process. Returns wall seconds, wait4's max RSS in kB, the exit code, stdout,
    and the simulator's own max RSS in kB from GNU time (None without /usr/bin/time).

    wait4's figure is only an upper bound: Linux keeps ru_maxrss across execve, so a child forked
    from this Python process starts at the parent's resident size (phase3/notes/u19.md 2.6). The run
    gets its own session so a timeout kills the simulator, not just the time wrapper."""
    rss_file = cwd / "rss.txt"
    wrapped = [str(TIME), "-f", "%M", "-o", str(rss_file)] if TIME.exists() else []
    t0 = time.perf_counter()
    with open(cwd / "stdout.txt", "w") as stdout:
        proc = subprocess.Popen(wrapped + list(map(str, cmd)), cwd=cwd, stdout=stdout, stderr=subprocess.STDOUT,
                                start_new_session=True)
        deadline = t0 + timeout_s
        while True:
            pid, status, usage = os.wait4(proc.pid, os.WNOHANG)
            if pid:
                break
            if time.perf_counter() > deadline:
                os.killpg(proc.pid, signal.SIGKILL)
                os.wait4(proc.pid, 0)
                proc.returncode = -signal.SIGKILL
                raise TimeoutError(f"{cmd[0]} exceeded {timeout_s} s")
            time.sleep(0.05)
    proc.returncode = os.waitstatus_to_exitcode(status)
    own = int(rss_file.read_text().split()[-1]) if wrapped and rss_file.exists() else None
    return time.perf_counter() - t0, int(usage.ru_maxrss), proc.returncode, (cwd / "stdout.txt").read_text(), own


# ---------------------------------------------------------------- parsing


def parse_uec(text: str) -> dict:
    """htsim_uec's console: one 'finished at' line per connection and the closing packet summary."""
    rows, order = {}, []
    for line in text.splitlines():
        m = FINISHED.match(line)
        if m:
            src, dst, _flow, at, messages = m.groups()
            if int(messages) != 1:
                raise ValueError(f"connection {src}->{dst} reports {messages} messages")
            if int(src) in rows:
                raise ValueError(f"source {src} finished twice")
            rows[int(src)] = float(at)
            order.append(float(at))
    summaries = [SUMMARY.match(line) for line in text.splitlines()]
    summaries = [m for m in summaries if m]
    if len(summaries) != 1:
        raise ValueError(f"expected one packet summary, found {len(summaries)}")
    src = np.array(sorted(rows), dtype=np.int64)
    return {"src": src, "fct_us": np.array([rows[s] for s in src]),
            "summary": dict(zip(SUMMARY_KEYS, map(int, summaries[0].groups()))),
            "first_line_us": order[0] if order else math.nan, "last_line_us": order[-1] if order else math.nan}


def graph_fct(res: hx.SimResult) -> tuple[np.ndarray, np.ndarray]:
    """htsim_graph finish times in us ordered by source host; unfinished connections are NaN."""
    if np.unique(res.src).size != res.src.size or not np.all(res.start_us == 0):
        raise ValueError("expected one connection per source, all starting at 0")
    order = np.argsort(res.src)
    fct = np.where(res.finish_ps >= 0, res.finish_ps * 1e-6, np.nan)
    return fct[order], res.src[order].astype(np.int64)


def parse_record(text: str) -> list[dict]:
    """upstream validate_outputs/*.out: one row per experiment as validate.py printed it."""
    rows, row = [], None
    for line in text.splitlines():
        if line.startswith("Experiment: "):
            row = {"name": line[len("Experiment: "):].strip()}
            rows.append(row)
        elif row is None:
            continue
        elif line.startswith("Running "):
            row["command"] = line[len("Running "):].split()
        elif "Tail FCT" in line:
            row["tail_us"] = float(line.split()[3])
        elif line.startswith("[PASS] Connection count") or line.startswith("[FAIL] Total connections"):
            row["connections_ok"] = line.startswith("[PASS]")
        elif line.startswith("FCT Spread"):
            words = line.split()
            row["min_us"], row["spread_ratio"] = float(words[2]), float(words[6])
        elif line.startswith("Summary: "):
            m = SUMMARY.match(line[len("Summary: "):])
            if not m:
                raise ValueError(f"bad summary line: {line}")
            row["summary"] = dict(zip(SUMMARY_KEYS, map(int, m.groups())))
    return rows


def parse_spec(text: str) -> list[dict]:
    """upstream validate_*.txt: a matrix line, then !Experiment, !Binary, !Param and !tailFCT lines."""
    rows = []
    for line in text.splitlines():
        line = line.rstrip()
        if not line or line.startswith("#"):
            continue
        if not line.startswith("!"):
            rows.append({"matrix": line, "params": []})
            continue
        word, _, value = line[1:].partition(" ")
        if word == "Experiment":
            rows[-1]["name"] = value.strip()
        elif word == "Binary":
            rows[-1]["binary"] = value.strip()
        elif word == "Param":
            rows[-1]["params"] += value.split()
        elif word == "tailFCT":
            rows[-1]["tail_target_us"] = int(value)
    return rows


# ---------------------------------------------------------------- inputs and fabric


def upstream_path(config: dict, name: str) -> Path:
    """A file of the pinned upstream checkout."""
    return hx.HTSIM_DIR / "src" / config["upstream"]["files"][name]["path"]


def upstream_bytes(config: dict, name: str, commit: str) -> bytes:
    """A file's bytes at an upstream commit, read from git."""
    path = config["upstream"]["files"][name]["path"]
    return subprocess.run(["git", "-C", str(hx.HTSIM_DIR / "src"), "show", f"{commit}:{path}"], check=True,
                          capture_output=True).stdout


def check_sources(config: dict) -> dict:
    """I1: registered sha256 of the upstream files at both commits; the record and spec as registered."""
    up = config["upstream"]
    pinned = (hx.HTSIM_DIR / "COMMIT").read_text().strip()
    problems, digests = [], {}
    for name, spec in up["files"].items():
        for label, commit in (("recorded", up["recorded_commit"]), ("pinned", pinned)):
            digest = hashlib.sha256(upstream_bytes(config, name, commit)).hexdigest()
            digests[f"{name}@{label}"] = digest
            if digest != spec["sha256"]:
                problems.append(f"{name} at {label} commit {commit[:8]} has sha256 {digest[:16]}")
        on_disk = _sha256_file(upstream_path(config, name))
        if on_disk != spec["sha256"]:
            problems.append(f"{name} in the pinned checkout has sha256 {on_disk[:16]}")
    record = parse_record(upstream_bytes(config, "record", up["recorded_commit"]).decode())
    spec = parse_spec(upstream_bytes(config, "spec", up["recorded_commit"]).decode())
    problems += compare_registered(config, record, spec)
    return {"ok": not problems, "problems": problems, "sha256": digests, "pinned_commit": pinned,
            "recorded_commit": up["recorded_commit"], "record": record}


def compare_registered(config: dict, record: list[dict], spec: list[dict]) -> list[str]:
    """The config's experiments are upstream's, in upstream's order, with upstream's recorded values."""
    problems = []
    exps = config["experiments"]
    if not (len(exps) == len(record) == len(spec)):
        return [f"{len(exps)} registered experiments, {len(record)} recorded, {len(spec)} in the spec"]
    matrix = Path(config["upstream"]["files"]["matrix"]["path"]).relative_to("htsim/sim/datacenter")
    for e, r, s in zip(exps, record, spec):
        if e["name"] != r["name"] or e["name"] != s.get("name"):
            problems.append(f"{e['key']}: name differs from upstream")
        if list(map(str, e["params"])) != s["params"]:
            problems.append(f"{e['key']}: params differ from the spec's !Param lines")
        if s["matrix"] != str(matrix) or s.get("binary") != "./htsim_uec":
            problems.append(f"{e['key']}: matrix or binary differs from the spec")
        if r.get("command") != ["./htsim_uec", "-tm", str(matrix)] + s["params"]:
            problems.append(f"{e['key']}: recorded command differs from the spec")
        want = e["recorded"]
        got = {"tail_us": r.get("tail_us"), "min_us": r.get("min_us"), **(r.get("summary") or {})}
        for k, v in want.items():
            if got.get(k) != v:
                problems.append(f"{e['key']}: recorded {k} {got.get(k)} != registered {v}")
        if not r.get("connections_ok"):
            problems.append(f"{e['key']}: upstream did not finish every connection")
    return problems


def describe_binaries(config: dict) -> dict:
    """I2: where each binary came from."""
    out = {}
    pinned = (hx.HTSIM_DIR / "COMMIT").read_text().strip()
    for name, spec in config["binaries"].items():
        path = ROOT / spec["path"]
        if not path.exists():
            raise FileNotFoundError(f"{path} is missing; run scripts/p3u19_build_upstream.sh")
        checkout = ROOT / spec["checkout"]
        head = _git(checkout, "rev-parse", "HEAD")
        clean = _git(checkout, "status", "--porcelain", "--untracked-files=no") == ""
        want = config["upstream"]["recorded_commit"] if spec["commit"] == "recorded" else pinned
        if head != want or not clean:
            raise ValueError(f"{name}: checkout {checkout} at {head[:8]} (clean {clean}), expected {want[:8]}")
        if spec["kind"] == "htsim_graph":
            stale = [p.name for p in (hx.HTSIM_DIR / "overlay").iterdir() if p.stat().st_mtime > path.stat().st_mtime]
            if stale:
                raise RuntimeError(f"{path} is older than overlay/{', '.join(sorted(stale))}; run build.sh")
        out[name] = {"name": name, "kind": spec["kind"], "path": str(path), "sha256": _sha256_file(path),
                     "commit": head, "clean": clean, "compiler": _compiler()}
    return out


def upstream_edges(ports: int) -> np.ndarray:
    """Upstream FatTreeTopology (tiers 3, 1:1) as rnglab node ids: ToR t -> t, aggregation a -> T + a,
    core c -> T + A + (k/2)(c mod k/2) + c div k/2. Upstream links aggregation a (pod position
    j = a mod k/2) to cores j + (k/2) l, l < k/2 (fat_tree_topology.cpp, `core = podpos +
    _agg_switches_per_pod * l`); rnglab.fattree links aggregation j of every pod to spines (k/2) j + l."""
    half = ports // 2
    pods, tors = ports, ports * half
    edges = []
    for t in range(tors):
        pod = t // half
        edges += [(t, tors + pod * half + j) for j in range(half)]
    for a in range(tors):
        j = a % half
        for core in (j + half * l for l in range(half)):
            edges.append((tors + a, 2 * tors + half * (core % half) + core // half))
    assert len(edges) == 2 * tors * half and pods * half == tors
    return np.array(edges, dtype=np.int64)


def check_fabric(topo, routing, hosts, spec: dict) -> dict:
    """S1: same links as upstream, hosts h on ToR h // hosts_per_switch, upstream's ECMP candidates."""
    problems = []
    ports = spec["fat_tree"]["ports"]
    half = ports // 2
    tors = ports * half
    mine = sorted(map(tuple, _edges(topo)))
    theirs = sorted(map(tuple, np.sort(upstream_edges(ports), axis=1)))
    if mine != theirs:
        problems.append(f"links differ: {len(set(mine) ^ set(theirs))} in one set only")
    if topo.n != tors + tors + tors // 2:
        problems.append(f"{topo.n} switches, upstream has {tors + tors + tors // 2}")
    if not np.array_equal(hosts.switch, np.arange(hosts.switch.size) // spec["hosts_per_switch"]):
        problems.append("hosts are not numbered ToR-major as upstream's HOST_POD_SWITCH")
    nbrs = [set(topo.nbr[topo.indptr[u]:topo.indptr[u + 1]].tolist()) for u in range(topo.n)]
    bad = 0
    for t in range(tors):
        row = routing.dst_index[t]
        for u in range(topo.n):
            if u == t:
                continue
            got = set(routing.next_hop[row, u][routing.next_hop[row, u] >= 0].tolist())
            if u < tors:  # ToR: up to every aggregation switch of its pod
                want, count = {v for v in nbrs[u] if v >= tors}, half
            elif u < 2 * tors and t // half == (u - tors) // half:  # aggregation in t's pod: down to t
                want, count = {t}, 1
            elif u < 2 * tors:  # aggregation elsewhere: up to all its cores
                want, count = {v for v in nbrs[u] if v >= 2 * tors}, half
            else:  # core: down to the aggregation switch it shares with t's pod
                want, count = {v for v in nbrs[u] if tors <= v < 2 * tors and (v - tors) // half == t // half}, 1
            bad += got != want or len(want) != count
    if bad:
        problems.append(f"{bad} (switch, destination) next-hop sets differ from upstream's ECMP candidates")
    return {"ok": not problems, "problems": problems, "switches": int(topo.n), "links": len(mine),
            "hosts": int(hosts.switch.size)}


def static_check(runs: list[dict], config: dict) -> dict:
    """S2: htsim_graph's derived RTT, BDP, queue and NSCC constants equal upstream's for the same fabric.

    `ok` is the registered exact test. `nscc_relative` is descriptive: the largest relative
    difference of each numeric NSCC constant between the htsim_graph and pinned htsim_uec lines."""
    want = config["static"]
    problems = []
    graph = [r for r in runs if r["binary"] == "graph"]
    pinned = [r for r in runs if r["binary"] == "pinned"]
    for key in ("rtt_ps", "bdp_pkt", "queue_bytes", "mtu", "linkspeed_bps"):
        seen = {r[key] for r in graph}
        if seen != {want[key]}:
            problems.append(f"htsim_graph {key} {sorted(seen)} != {want[key]}")
    nscc = {r["nscc_static"] for r in graph} | {r["nscc_static"] for r in pinned}
    if len(nscc) != 1 or None in nscc:
        problems.append(f"{len(nscc)} different static NSCC lines across htsim_graph and pinned htsim_uec")
    ecn = {tuple(map(tuple, r["ecn"])) for r in graph + pinned}
    if ecn != {((want["ecn_low"], want["ecn_high"]),)}:
        problems.append(f"ECN thresholds printed {sorted(ecn)}")
    relative = {}
    for g in {r["nscc_static"] for r in graph if r["nscc_static"]}:
        for u in {r["nscc_static"] for r in pinned if r["nscc_static"]}:
            for name, (a, b) in nscc_pairs(g, u).items():
                rel = abs(a - b) / abs(b) if b else abs(a - b)
                relative[name] = max(relative.get(name, 0.0), rel)
    return {"ok": not problems, "problems": problems, "nscc_static": sorted(x for x in nscc if x),
            "nscc_relative": relative}


def nscc_pairs(graph_line: str, upstream_line: str) -> dict:
    """Numeric NSCC constants present in both 'Initializing static NSCC parameters' lines."""
    def values(line):
        out = {}
        for name, value in re.findall(r"(_\w+)=(\S+)", line):
            try:
                out[name] = float(value)
            except ValueError:
                pass
        return out
    a, b = values(graph_line), values(upstream_line)
    return {k: (a[k], b[k]) for k in sorted(a.keys() & b.keys())}


# ---------------------------------------------------------------- statistics and verdicts


def fct_stats(fct: np.ndarray, connections: int) -> dict:
    done = fct[np.isfinite(fct)]
    if done.size == 0:
        return {"connections": connections, "finished": 0, "tail_us": math.nan, "min_us": math.nan,
                "median_us": math.nan, "p99_us": math.nan, "spread_ratio": math.nan}
    return {"connections": connections, "finished": int(done.size), "tail_us": float(done.max()),
            "min_us": float(done.min()), "median_us": float(np.median(done)),
            "p99_us": float(np.quantile(done, 0.99)), "spread_ratio": float(done.max() / done.min())}


def fct_digest(fct: np.ndarray, src: np.ndarray) -> str:
    """sha256 of (source, FCT in whole ns) pairs, so a rerun can be compared without the vector."""
    ns = np.where(np.isfinite(fct), np.round(fct * 1000), -1).astype(np.int64)
    return hashlib.sha256(np.stack([src.astype(np.int64), ns], axis=1).tobytes()).hexdigest()


def valid(run: dict) -> bool:
    s = run["stats"]
    return s["finished"] == s["connections"] and math.isfinite(s["tail_us"])


def welch(g: np.ndarray, u: np.ndarray, level: float = 0.95) -> tuple[float, tuple[float, float]]:
    """d = mean(g) / mean(u) - 1 and its Welch interval, the difference interval over mean(u)
    (the denominator's own error is left out)."""
    mg, mu = g.mean(), u.mean()
    vg, vu = g.var(ddof=1) / g.size, u.var(ddof=1) / u.size
    se = math.sqrt(vg + vu)
    if se == 0:
        return mg / mu - 1, (mg / mu - 1, mg / mu - 1)
    df = (vg + vu) ** 2 / (vg ** 2 / (g.size - 1) + vu ** 2 / (u.size - 1))
    half = stats.t.ppf(0.5 + level / 2, df) * se
    return mg / mu - 1, ((mg - mu - half) / mu, (mg - mu + half) / mu)


def c1_word(d: float, ci: tuple[float, float], gates: dict) -> dict:
    a = abs(d)
    word = "PASS" if a <= gates["c1_pass"] else "NEAR" if a <= gates["c1_near"] else "FAIL"
    lo, hi = ci
    noisy = any(lo < edge < hi for b in (gates["c1_pass"], gates["c1_near"]) for edge in (-b, b))
    return {"d": d, "ci": list(ci), "word": word, "in_noise": noisy}


def verdicts(runs: list[dict], config: dict) -> dict:
    """The registered rules of phase3/notes/u19.md 1.7, from the per-run statistics alone."""
    gates = config["gates"]
    by = {}
    for r in runs:
        by.setdefault((r["layer"], r["experiment"]), []).append(r)
    reproduction = {}
    for layer in ("L0", "L1"):
        rows = {}
        for e in config["experiments"]:
            got = by.get((layer, e["key"]), [])
            if len(got) != 1:
                rows[e["key"]] = {"ok": False, "problem": f"{len(got)} runs"}
                continue
            r = got[0]
            measured = {"tail_us": _printed(r["stats"]["tail_us"]), "min_us": _printed(r["stats"]["min_us"]),
                        **(r["summary"] or {})}
            diff = {k: [measured.get(k), v] for k, v in e["recorded"].items() if measured.get(k) != v}
            rows[e["key"]] = {"ok": not diff and valid(r), "differs": diff,
                              "tail_delta_us": r["stats"]["tail_us"] - e["recorded"]["tail_us"]}
        reproduction[layer] = {"ok": all(v["ok"] for v in rows.values()), "rows": rows}

    determinism = {}
    l1 = {e: by.get(("L1", e), [None])[0] for e in config["calibrated"]}
    seed13 = {e: next((r for r in by.get(("L1b", e), []) if r["seed"] == 13), None) for e in config["calibrated"]}
    determinism["seed13_equals_default"] = all(
        l1[e] is not None and seed13[e] is not None and l1[e]["fct_sha256"] == seed13[e]["fct_sha256"]
        and l1[e]["summary"] == seed13[e]["summary"] for e in config["calibrated"]) if 13 in config["seeds"] else None
    d = config["determinism"]
    first = next((r for r in by.get(("L2", d["experiment"]), []) if r["seed"] == d["seed"]), None)
    again = by.get(("D", d["experiment"]), [None])[0]
    determinism["graph_rerun_identical"] = bool(first and again and first["fct_sha256"] == again["fct_sha256"]
                                                and first.get("events") == again.get("events"))

    calibration, tails = {}, {}
    for e in config["calibrated"]:
        u_runs, g_runs = by.get(("L1b", e), []), by.get(("L2", e), [])
        complete = (sorted(r["seed"] for r in u_runs) == sorted(config["seeds"])
                    and sorted(r["seed"] for r in g_runs) == sorted(config["seeds"]))
        if not complete or not all(map(valid, u_runs + g_runs)):
            calibration[e] = {"invalid": True, "c1": {"word": "INVALID"}}
            continue
        u = {k: np.array([r["stats"][k] for r in u_runs]) for k in ("tail_us", "median_us", "spread_ratio")}
        g = {k: np.array([r["stats"][k] for r in g_runs]) for k in ("tail_us", "median_us", "spread_ratio")}
        tails[e] = (g["tail_us"].mean(), u["tail_us"].mean())
        dd, ci = welch(g["tail_us"], u["tail_us"])
        recorded = experiment(config, e)["recorded"]["tail_us"]
        calibration[e] = {
            "invalid": False,
            "upstream": _summary(u["tail_us"]), "graph": _summary(g["tail_us"]),
            "c1": c1_word(dd, ci, gates),
            "c2": {"diff": float(g["spread_ratio"].mean() - u["spread_ratio"].mean()),
                   "ok": bool(abs(g["spread_ratio"].mean() - u["spread_ratio"].mean()) <= gates["c2"])},
            "c3": {"d": float(g["median_us"].mean() / u["median_us"].mean() - 1),
                   "ok": bool(abs(g["median_us"].mean() / u["median_us"].mean() - 1) <= gates["c3"])},
            "c4": None,
            "c5": {"recorded_us": recorded, "inside_graph_range": bool(g["tail_us"].min() <= recorded <= g["tail_us"].max()),
                   "graph_percentile": float((g["tail_us"] < recorded).mean() + 0.5 * (g["tail_us"] == recorded).mean()),
                   "inside_upstream_range": bool(u["tail_us"].min() <= recorded <= u["tail_us"].max())},
        }
    base = config["calibrated"][0]
    if base in tails:
        for e in config["calibrated"][1:]:
            if e in tails and not calibration[e]["invalid"]:
                rho_g, rho_u = tails[e][0] / tails[base][0], tails[e][1] / tails[base][1]
                calibration[e]["c4"] = {"rho_graph": rho_g, "rho_upstream": rho_u, "diff": rho_g - rho_u,
                                        "ok": bool(abs(rho_g - rho_u) <= gates["c4"])}
    return {"reproduction": reproduction, "determinism": determinism, "calibration": calibration,
            "overall": overall(calibration)}


def overall(calibration: dict) -> str:
    words = [row["c1"]["word"] for row in calibration.values()]
    if "INVALID" in words or not words:
        return "UNRESOLVED"
    if "FAIL" in words:
        return "NOT CALIBRATED"
    secondary = all(row["c2"]["ok"] and row["c3"]["ok"] and (row["c4"] is None or row["c4"]["ok"])
                    for row in calibration.values())
    return "CALIBRATED" if all(w == "PASS" for w in words) and secondary else "PARTLY"


# ---------------------------------------------------------------- helpers


def experiment(config: dict, key: str) -> dict:
    return next(e for e in config["experiments"] if e["key"] == key)


def _summary(values: np.ndarray) -> dict:
    return {"mean": float(values.mean()), "sd": float(values.std(ddof=1)), "min": float(values.min()),
            "max": float(values.max()), "n": int(values.size)}


def _printed(value: float) -> float:
    """A float as htsim's cout prints it (6 significant digits) and validate.py reads it back."""
    return float(f"{value:.6g}")


def _edges(topo) -> np.ndarray:
    up = np.flatnonzero(topo.arc_src < topo.nbr)
    return np.repeat(np.stack([topo.arc_src[up], topo.nbr[up]], axis=1), topo.arc_capacity[up], axis=0)


def _first(pattern: re.Pattern, text: str) -> str | None:
    m = pattern.search(text)
    return m.group(0) if m else None


def _key(payload: dict) -> str:
    return "p3u19-" + hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:24]


def _write(path: Path, record: dict) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(record, default=_json))
    tmp.rename(path)


def _json(value):
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    raise TypeError(f"not JSON serializable: {type(value).__name__}")


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True).stdout.strip()


@cache
def _compiler() -> str:
    return subprocess.run(["c++", "--version"], capture_output=True, text=True).stdout.splitlines()[0]


def _mem_available() -> int:
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1])
    return -1
