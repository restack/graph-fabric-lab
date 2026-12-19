"""P3-U20 A gate evidence: the registered run's directory, git history and run.log, at both entry points.

Each case copies the registered run directory into a temporary results tree, damages one thing, and runs the
gate's verify() (the path check() and the CLI share) or its CLI main() on the copy. No LP runs; git is only read.
"""

import copy
import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("p3u20a", ROOT / "scripts/gate_units/p3u20a.py")
gate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate)
RUN = "20261219T032106Z-3825a90"
SOURCE = ROOT / "results" / gate.NAME / RUN
BASE = "691e744"  # the plan commit: an ancestor of the run without the experiment's yaml


@pytest.fixture(scope="module")
def record():
    return json.loads((SOURCE / "result.json").read_text())


def stage(tmp_path: Path, name: str = RUN, record: dict | None = None) -> Path:
    """results/<NAME>/<name>/ holding copies of the registered run's files; returns the results root."""
    target = tmp_path / "results" / gate.NAME / name
    target.mkdir(parents=True)
    for file in ("config.yaml", "run.log", "result.json"):
        shutil.copyfile(SOURCE / file, target / file)
    if record is not None:
        (target / "result.json").write_text(json.dumps(record, indent=2) + "\n")
    return tmp_path / "results"


def edit(path: Path, old: str, new: str) -> None:
    text = path.read_text()
    assert text.count(old) == 1, old
    path.write_text(text.replace(old, new))


def recommitted(record: dict, commit: str) -> dict:
    """The record re-labelled with another commit and the run name that commit implies."""
    out = copy.deepcopy(record)
    out["git"]["commit"] = commit
    out["run"] = f"{RUN[:16]}-{commit[:7]}"
    return out


def test_registered_run_passes_on_a_copy(tmp_path, record):
    results = stage(tmp_path)
    facts = gate.verify(record, results=results, read_from=results / gate.NAME / RUN)
    assert facts["log"] == "54 lines, 39 LP lines at log precision, done in 509.0 s"
    assert facts["provenance"].startswith("3825a90 is an ancestor of HEAD")


LOG = Path(gate.NAME) / RUN / "run.log"


@pytest.mark.parametrize("old, new, message", [
    ("r_split 0.980252 r_lb 0.980201", "r_split 0.980253 r_lb 0.980201", "log precision"),
    ("git commit 3825a90b3da1edb9cc61e7289ac0303cab7800a0\n",
     "git commit 3825a90b3da1edb9cc61e7289ac0303cab7800a0 (dirty code tree)\n", "line 2"),
    ("kind physical_baseline seeds [1, 2, 3]", "kind physical_baseline seeds [1]", "line 1"),
    ("(excess 589)", "(excess 588)", "line 4"),
    ("39 LPs (30 replays, 9 controls)", "39 LPs (29 replays, 10 controls)", "line 13"),
    ("done in 509.0 s", "done in 400.0 s", "completion"),
    ("[95 s] replay 81920 seed 1 counting 2:", "[5 s] replay 81920 seed 1 counting 2:", "finished at 5 s"),
    ("[95 s] replay 81920 seed 1 counting 2:", "[900 s] replay 81920 seed 1 counting 2:", "finished at 900 s"),
    (" INFO 39 LPs", " WARNING 39 LPs", "above INFO"),
    ("2026-12-19 12:21:06,852 INFO experiment", "2026-12-19 11:21:06,852 INFO experiment", "spans"),
    ("early stop: none", "early stop: ['LP x reached the time budget']", "closing summary"),
])
def test_damaged_logs_fail(tmp_path, record, old, new, message):
    results = stage(tmp_path)
    edit(results / LOG, old, new)
    with pytest.raises(gate.AuditError, match=message) as error:
        gate.verify(record, results=results)
    assert error.value.step == "log"


@pytest.mark.parametrize("change, message", [
    (lambda lines: lines.insert(14, lines[13]), "repeats one"),  # an LP line twice
    (lambda lines: lines.pop(13), "not a recorded LP"),  # an LP line missing
    (lambda lines: lines.pop(), "closing summary"),  # no completion line
    (lambda lines: lines.insert(52, lines[52].replace("replay {", "INCONSISTENT: x; replay {")), "closing summary"),
    (lambda lines: lines.insert(0, "Traceback (most recent call last):"), "does not start"),
    (lambda lines: lines.clear(), "empty log"),
])
def test_restructured_logs_fail(tmp_path, record, change, message):
    results = stage(tmp_path)
    lines = (results / LOG).read_text().splitlines()
    change(lines)
    (results / LOG).write_text("".join(f"{line}\n" for line in lines))
    with pytest.raises(gate.AuditError, match=message) as error:
        gate.verify(record, results=results)
    assert error.value.step == "log"


def test_missing_files_fail(tmp_path, record):
    for file, step in (("run.log", "log"), ("config.yaml", "provenance"), ("result.json", "provenance")):
        results = stage(tmp_path / file)
        (results / gate.NAME / RUN / file).unlink()
        with pytest.raises(gate.AuditError, match=file) as error:
            gate.verify(record, results=results)
        assert error.value.step == step


def test_config_copy_must_be_the_committed_yaml(tmp_path, record):
    results = stage(tmp_path)
    with (results / gate.NAME / RUN / "config.yaml").open("a") as copy_file:
        copy_file.write("# edited after the run\n")  # same parsed config, other bytes
    with pytest.raises(gate.AuditError, match="config.yaml differs"):
        gate.verify(record, results=results)


def test_record_must_be_the_run_directorys_file(tmp_path, record):
    changed = copy.deepcopy(record)
    changed["environment"]["python"] = "0.0"  # a field no content check reads
    results = stage(tmp_path)
    with pytest.raises(gate.AuditError, match="not the run directory's result.json"):
        gate.verify(changed, results=results)


def test_record_must_be_read_from_its_own_directory(tmp_path, record):
    results = stage(tmp_path)
    shutil.copytree(results / gate.NAME / RUN, results / gate.NAME / "20261220T000000Z-3825a90")  # a later name
    assert gate.newest_run_dir(results).name == "20261220T000000Z-3825a90"
    with pytest.raises(gate.AuditError, match="was read from 20261220T000000Z-3825a90") as error:
        gate.verify(record, results=results, read_from=gate.newest_run_dir(results))
    assert error.value.step == "provenance"


def test_commit_must_exist_in_this_history(tmp_path, record):
    fake = recommitted(record, "0" * 40)
    results = stage(tmp_path, fake["run"], fake)
    with pytest.raises(gate.AuditError, match="not a commit here"):
        gate.verify(fake, results=results)


def test_commit_must_be_an_ancestor(tmp_path, record):
    results = stage(tmp_path)
    with pytest.raises(gate.AuditError, match=f"not an ancestor of {BASE}"):
        gate.verify(record, results=results, head=BASE)


def test_commit_must_hold_the_registered_yaml(tmp_path, record):
    base = subprocess.run(["git", "rev-parse", BASE], cwd=ROOT, capture_output=True, text=True, check=True)
    other = recommitted(record, base.stdout.strip())
    results = stage(tmp_path, other["run"], other)
    with pytest.raises(gate.AuditError, match="is not in commit 691e744"):
        gate.verify(other, results=results)


def test_committed_yaml_must_be_the_plan(tmp_path, record):
    plan = copy.deepcopy(gate.PLAN)
    plan["budget"]["process_s"] = 3599  # content checks still pass under this plan
    changed = copy.deepcopy(record)
    changed["config"] = plan
    results = stage(tmp_path, record=changed)
    with pytest.raises(gate.AuditError, match="committed at 3825a90 is not the plan"):
        gate.verify(changed, plan=plan, results=results)


def five(record):
    """The coordinator's five records that the gate passed 11/11 before the hardening."""
    cases = {name: copy.deepcopy(record) for name in ("seeds", "run", "commit", "fabric", "timing")}
    cases["seeds"]["seeds"] = [1]
    cases["run"]["run"] = "not-the-run"
    cases["commit"]["git"]["commit"] = "0" * 40
    cases["fabric"]["result"]["fabrics"].append(cases["fabric"]["result"]["fabrics"][0])
    cases["timing"]["elapsed_s"] = 0
    return cases


@pytest.mark.parametrize("name", ["seeds", "run", "commit", "fabric", "timing"])
def test_check_withholds_on_the_five_records(record, name):
    rows, notes = [], []
    damaged = five(record)[name]
    gate.check(lambda unit, row, ok, measured, target: rows.append((row, ok)), lambda _: damaged, notes)
    assert notes == [] and rows[-1] == ("replicates the pre-check", False) and not all(ok for _, ok in rows)
    assert ("replicates the pre-check", True) not in rows


def test_check_withholds_when_the_yaml_is_not_the_plan(record, monkeypatch):
    changed = copy.deepcopy(gate.PLAN)
    changed["pass_tolerance"] = 1e-3
    monkeypatch.setattr(gate, "configured_plan", lambda: changed)
    rows, notes = [], []
    gate.check(lambda unit, row, ok, measured, target: rows.append((row, ok)), lambda _: record, notes)
    assert rows[0] == ("registered plan", False) and notes == []
    assert rows[1:] == [(name, True) for name in gate.STEPS.values()] + [("replicates the pre-check", False)]


def test_cli_verifies_the_newest_run(tmp_path, capsys, monkeypatch):
    assert gate.main([], results=stage(tmp_path / "ok")) == 0
    assert "replication PASS" in capsys.readouterr().out

    broken = stage(tmp_path / "log")
    lines = (broken / LOG).read_text().splitlines()
    (broken / LOG).write_text("".join(f"{line}\n" for line in lines[:-1]))
    assert gate.main([], results=broken) == 1
    assert "FAIL AuditError: log" in capsys.readouterr().out

    newer = stage(tmp_path / "newer")
    shutil.copytree(newer / gate.NAME / RUN, newer / gate.NAME / "20261220T000000Z-3825a90")
    assert gate.main([], results=newer) == 1
    assert "was read from 20261220T000000Z-3825a90" in capsys.readouterr().out

    assert gate.main([], results=tmp_path / "empty") == 1
    monkeypatch.setattr(gate, "configured_plan", lambda: None)
    assert gate.main([], results=stage(tmp_path / "yaml")) == 1
    assert "not the registered plan" in capsys.readouterr().out
