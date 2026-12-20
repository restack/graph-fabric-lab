"""Keep input identity strict even when Python would equate two JSON types."""

from copy import deepcopy
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import shutil

import pytest

from rnglab.experiments import physical_archive as archive

ROOT = Path(__file__).resolve().parents[1]


def load_gate(name):
    spec = spec_from_file_location(name, ROOT / f"scripts/gate_units/{name}.py")
    gate = module_from_spec(spec)
    spec.loader.exec_module(gate)
    return gate


@pytest.fixture(scope="module")
def sample():
    path = ROOT / "results/p3u20-reassigned-tight/20261219T035304Z-bc57a51"
    return path, json.loads((path / "result.json").read_bytes())


@pytest.mark.parametrize("key", ["zone", "fraction", "elapsed", "seeds", "plan", "boolean", "header",
                                  "trailing", "duplicate", "stale", "missing"])
def test_malformed_or_forged_archive(tmp_path, sample, key):
    source, raw = sample
    record = deepcopy(raw)
    folder = tmp_path / record["run"]
    shutil.copytree(source, folder)
    archive.verify_log(folder, record, raw["config"])
    log = folder / "run.log"
    lines = log.read_text().splitlines()
    if key == "zone":
        record["started_utc"] = record["started_utc"].replace("+00:00", "+09:00")
    elif key == "fraction":
        record["started_utc"] = record["started_utc"].replace("+00:00", ".100+00:00")
    elif key == "elapsed":
        record["elapsed_s"] += .001
    elif key == "seeds":
        record["seeds"][0] *= 1.0
    elif key == "plan":
        record["config"]["seeds"][0] *= 1.0
    elif key == "boolean":
        record["config"]["plant"]["keep_parallel"] = 1
    elif key == "header":
        lines[0] = lines[0].replace("[7, 18]", "[1, 2]")
    elif key == "trailing":
        lines.append(lines[2])
    elif key == "duplicate":
        lines.insert(2, lines[1])
    elif key == "stale":
        lines[-1] = lines[-1].replace("7.6 s", "3.0 s")
    else:
        lines.pop(1)
    if key in ("zone", "fraction", "seeds", "plan", "boolean"):
        # The independent clock and settings checks still apply to a coordinated change.
        (folder / "result.json").write_text(json.dumps(record))
    log.write_text("\n".join(lines) + "\n")
    with pytest.raises(ValueError):
        archive.verify_log(folder, record, raw["config"])


def test_latest_must_belong_to_the_record(tmp_path, sample):
    source, record = sample
    name = record["experiment"]
    shutil.copytree(source, tmp_path / name / record["run"])
    archive.check_path(tmp_path, name, record)
    shutil.copytree(source, tmp_path / name / "later-copy")
    with pytest.raises(ValueError, match="outside"):
        archive.check_path(tmp_path, name, record)


@pytest.mark.parametrize("name", ["p3u20a", "p3u20b", "p3u20"])
def test_bad_json_withholds_findings_instead_of_interrupting_the_suite(name):
    def malformed(_):
        return json.loads("{")

    rows, notes = [], []
    load_gate(name).check(lambda *row: rows.append(row), malformed, notes)
    assert rows and not rows[-1][2] and not notes


@pytest.mark.parametrize("name", ["p3u20a", "p3u20b", "p3u20"])
@pytest.mark.parametrize("field", ["utc", "seeds", "config"])
def test_each_gate_checks_its_real_run_metadata(name, field):
    gate = load_gate(name)
    exp = gate.TIGHT if name == "p3u20" else gate.NAME
    path = max((ROOT / "results" / exp).glob("*/result.json"))
    record = json.loads(path.read_text())
    if field == "utc":
        record["started_utc"] = record["started_utc"].replace("+00:00", ".100+00:00")
    elif field == "seeds":
        record["seeds"][0] *= 1.0
    else:
        record["config"]["seeds"][0] *= 1.0
    if name == "p3u20a":
        with pytest.raises(gate.AuditError):
            gate.audit(record, gate.PLAN)
    elif name == "p3u20b":
        rows = gate.parse(json.loads(path.read_text()), gate.PLAN)
        with pytest.raises(gate.Invalid):
            gate.archive(record, rows)
    else:
        with pytest.raises(ValueError):
            gate.provenance(record, exp)
