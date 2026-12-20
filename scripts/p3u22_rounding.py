"""Post hoc U22f/g diagnostic. Isolate rounding of spray and pointing tables.

    uv run --frozen python scripts/p3u22_rounding.py [--check]

Mix only the rows of already verified integer files for the same flow.
No change to packet configurations. No LP or simulation.
"""

import argparse
import csv
import io
import tempfile
from dataclasses import replace
from fractions import Fraction
from itertools import product
from pathlib import Path

import yaml
from p3u22e_verify import Network, require
from p3u22f_verify import traverse

from rnglab import sparse_tables as files
from rnglab import weight_precision as wp
from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import breakout_inputs as bi
from rnglab.experiments import slot_packets as sp

NOTES = bi.ROOT / "phase3/notes"
TABLE = NOTES / "u22-rounding.tsv"
METHODS = ("scale", "max")


def combine(first, later):
    """Take whole rows, never individual weights or thresholds."""
    require(first.keys() == later.keys(), "different row sets")
    require(all(k[0] in ("spray", "point") for k in first), "unknown packet table")
    return {k: first[k] if k[0] == "spray" else later[k] for k in first}


def layers(unit, trial, sources, directory):
    tables, originals = {}, {}
    for method in METHODS:
        variant = "sparse_" + method
        proof = sources.pop((trial.size, trial.seed, variant))
        scene, st = sp.prepare(replace(trial, variant=variant), directory)
        require(st["weight_sha256"] == proof["weight_sha256"] and st["peak"] == proof["peak"], "weight file")
        tables[method] = wp.parse_weights(directory / "variant.weights", scene.topo.n)
        originals[method] = Fraction(st["peak"])
    net = Network(scene.topo, scene.route, scene.demand)
    sigma = aa.sigma_of(scene.demand)
    for spray, point in product(METHODS, repeat=2):
        combined = combine(tables[spray], tables[point])
        wp.validate(combined, scene.topo, scene.route)
        if trial.first_hops is not None:
            files.check_support(scene.topo, sigma, combined, trial.first_hops)
        peak, active, _, _ = traverse(net, combined)
        check, used, _ = files.replay(scene.topo, scene.route, sigma, combined)
        require(peak == check and active == used, "different load or number of overrides")
        if spray == point:
            require(peak == originals[spray], "original table changed")
        yield [unit, trial.size, trial.seed, spray, point, active, str(peak), f"{float(peak):.10f}", int(peak <= 1)]


def report():
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter="\t", lineterminator="\n")
    writer.writerow(["unit", "gpus", "seed", "spray", "point", "active_point", "exact_peak", "r", "fits"])
    for unit, study, n in (("u22f", "p3u22f-sparse-packets", 6), ("u22g", "p3u22g-joint-packets", 3)):
        cfg = yaml.safe_load((bi.ROOT / "experiments" / (study + ".yaml")).read_bytes())
        with (NOTES / (unit + "-weights.tsv")).open() as stream:
            inputs = list(csv.DictReader(stream, delimiter="\t"))
        sources = {(int(r["gpus"]), int(r["seed"]), r["variant"]): r for r in inputs}
        require(len(inputs) == len(sources) == 2 * n, "weight coverage")
        for trial in sp.trials(cfg):
            if trial.variant == "sparse_max":
                with tempfile.TemporaryDirectory() as directory:
                    writer.writerows(layers(unit, trial, sources, Path(directory)))
        require(not sources, "omitted input")
    return buf.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = report()
    if args.check:
        require(TABLE.read_text() == result, "changed layer diagnostic")
    else:
        TABLE.write_text(result)
    print(result, end="")
