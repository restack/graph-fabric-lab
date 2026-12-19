"""Re-simulate the U21 pilot only with the legacy reader, using htsim_graph on uniform controls.

This is intentionally limited to the 1/32 pilot. Use a memory-limited scope
and the same build and LP checkpoints as the local gate replay. The legacy
parser retains the entire trace and is unsafe for the full design.
"""

import json
import math
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from rnglab import htsim_export as hx
from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import breakout_inputs as bi
from rnglab.experiments import breakout_packets as bp
from rnglab.experiments import breakout_static as bs
from rnglab.experiments import htsim_transport as ht
from rnglab.experiments import htsim_validation as hv


def compare(cfg, st, row):
    case = st["case"]
    binary = bp.BINARY if case["fabric"] == "breakout" else hx.BINARY
    with tempfile.TemporaryDirectory(dir=bs.cache_dir(cfg)) as tmp:
        tmp = Path(tmp)
        a = bi.export(cfg, case, tmp)
        if a.inputs != st["inputs"]:
            raise ValueError("different pilot inputs")
        if row["mode"] == "oracle":
            (tmp / "weights.txt").symlink_to(bs.check_weight(bs.cache_dir(cfg), st))
        subprocess.run([binary, *bp.command(cfg, case, row["mode"])], cwd=tmp, check=True, capture_output=True)
        out = hx.parse(tmp / "trace.txt")
    s, trace = a.schedule, row["trace"]
    timing = aa.unpack(row["finish_ps"], "<i8")
    if (not np.array_equal(out.finish_ps, timing) or out.header["events"] != row["header"]["events"]
            or out.rx_end.sum() != row["delivered_bytes"] or out.trace.shape[0] != trace["trace_rows"]):
        raise ValueError("different transfer, events or trace count")
    paths, missing = ht._paths(out.trace, s, a.links, row["header"]["lb"])
    illegal = hv._illegal(out.trace, a.links, a.route, a.hosts, s.src, s.dst)
    hops = np.asarray(paths[:, :a.links.fabric].sum(axis=1)).mean()
    if (illegal != trace["illegal"] or missing != trace["untraced"]
            or not math.isclose(hops, trace["fabric_hops"], abs_tol=1e-12)
            or out.link_bytes[:a.links.fabric].max() != trace["max_link_bytes"]):
        raise ValueError("different forwarding")
    print(f"{binary.name} {bi.label(case)}-{row['mode']} {timing.size} finishes, "
          f"{len(out.trace)} rows, {hops:.5f} hops agree", flush=True)


def main():
    record = json.loads(max((bi.ROOT / "results/p3u21-pilot").glob("*/result.json")).read_bytes())
    cfg = record["config"]
    if not cfg["pilot"] or cfg["size_scale"] != 1/32 or cfg["design"]["gpus"] != 20480:
        raise ValueError("use the reduced pilot only")
    statics = {s["key"]: s for s in record["result"]["statics"]}
    rows = record["result"]["records"]
    for row in rows:
        compare(cfg, statics[row["static_key"]], row)
    print(f"Cross-checked {len(rows)} pilot jobs")


if __name__ == "__main__":
    main()
