import csv
import json
from fractions import Fraction
from pathlib import Path

import yaml

from rnglab.experiments import neighbor_cap as cap

ROOT = Path(__file__).resolve().parents[1]
NAME = "p3u22b-neighbor-cap"
RUN = "20261220T024950Z-fca1a54"
CFG = yaml.safe_load((ROOT / "experiments" / f"{NAME}.yaml").read_bytes())


def test_restricted_run_matches_h_and_the_active_table_replays():
    record = json.loads((ROOT / "results" / NAME / RUN / "result.json").read_bytes())
    assert record["git"]["dirty"] is False and record["git"]["commit"].startswith("fca1a54")
    assert record["run"] == RUN and record["config"] == CFG
    rows = record["result"]["records"]
    with (ROOT / "phase3/notes/u22b-weights.tsv").open() as stream:
        tables = list(csv.DictReader(stream, delimiter="\t"))
    assert len(rows) == len(tables) == 9
    for row, item, table in zip(rows, cap.sample(CFG), tables, strict=True):
        old = item[-1]
        assert row["seed"] == old["seed"] == int(table["seed"])
        assert row["traffic_sha"] == old["traffic_sha"] and row["fabric_sha256"] == old["fabric_sha256"]
        assert row["status"] == "Optimal" and row["verdict"] == "fits"
        assert row["old_width"] > row["width"] == 128
        assert Fraction(row["lower"]) <= Fraction(row["peak"]) == Fraction(table["flow_upper"]) <= 1
        assert int(table["quantized_width"]) <= 128
        assert 0 < Fraction(table["exact_table_peak"]) <= 1
        assert table["verdict"] == "fits"
        assert float(table["table_peak"]) == round(float(Fraction(table["exact_table_peak"])), 9)
