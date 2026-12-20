import importlib.util
import shutil
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("docs_experiments", REPO / "scripts" / "docs_experiments.py")
docs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(docs)


def test_experiment_pages_match_configs_and_runs():
    assert docs.main(["--check"]) == 0, "run: uv run python scripts/docs_experiments.py"


@pytest.mark.parametrize("experiment", ["p3u21-pilot", "p3u21-packets-20480", "p3u21-packets-81920"])
def test_breakout_index_includes_physical_wiring_and_both_controls(experiment):
    config = yaml.safe_load((REPO / "experiments" / f"{experiment}.yaml").read_text())
    assert docs.topologies(config) == ["random_regular", "shufflebox", "rail_fat_tree"]
    assert docs.routings(config) == [docs.SPRAYPOINT_PAGE, docs.SHORTEST_PAGE]


def _stale(page: Path) -> None:
    page.write_text(page.read_text().replace("| `seeds` | `[1, 2, 3]` |", "| `seeds` | `[1, 2]` |"))


def _placeholder(page: Path) -> None:
    page.write_text(page.read_text().replace("- 트래픽:", f"- 트래픽: {docs.PLACEHOLDER}", 1))


def _unlinked(page: Path) -> None:
    page.write_text(page.read_text().replace("](../topologies/rng-random-regular.md)", "]()"))


@pytest.mark.parametrize("damage", [_stale, _placeholder, _unlinked, Path.unlink])
def test_check_fails_when_a_page_drifts(tmp_path, monkeypatch, capsys, damage):
    copy = tmp_path / "experiments"
    shutil.copytree(docs.DOCS, copy)
    monkeypatch.setattr(docs, "DOCS", copy)
    assert docs.main(["--check"]) == 0

    damage(copy / "u3-min-cut.md")

    assert docs.main(["--check"]) == 1
    assert "u3-min-cut.md" in capsys.readouterr().err


def test_equal_slot_study_is_indexed_as_a_phase_three_unit():
    name = "p3u22c-equal-slots"
    config = yaml.safe_load((REPO / "experiments" / f"{name}.yaml").read_text())
    assert docs.unit(name) == "Phase 3 P3-U22c"
    assert docs.scale(config) == "ToR 147–291"
    assert docs.topologies(config) == ["shufflebox"]


@pytest.mark.parametrize(("experiment", "expected"), [
    ("p3u22b-neighbor-cap", "GPU 81,920"),
    ("p3u22e-pointing-rows", "GPU 20,480 · 81,920"),
    ("p3u22f-sparse-packets", "ToR 147–291"),
    ("p3u22g-joint-pointing", "GPU 81,920"),
    ("p3u22g-joint-packets", "ToR 291"),
])
def test_inherited_paths_and_scale(experiment, expected):
    config = yaml.safe_load((REPO / "experiments" / f"{experiment}.yaml").read_text())
    assert docs.scale(config) == expected
    assert docs.routings(config) == [docs.SPRAYPOINT_PAGE]


def test_index_keeps_link_text_and_removes_source_tags():
    page = "- 논문 대상: §6.7의 [ShuffleBox](../topologies/rng-shufflebox.md) 순열 [측정]. 다음 문장."
    assert docs.target(page) == "§6.7의 ShuffleBox 순열"


def test_index_propagates_ignore_check_errors(tmp_path, monkeypatch):
    import subprocess

    monkeypatch.setattr(docs, "REPO", tmp_path)
    folder = tmp_path / "results" / "study" / "run"
    folder.mkdir(parents=True)
    (folder / "result.json").write_text("{}")
    failure = subprocess.CompletedProcess(["git", "check-ignore"], 128, "", "git failed")
    monkeypatch.setattr(docs.subprocess, "run", lambda *args, **kwargs: failure)
    with pytest.raises(subprocess.CalledProcessError):
        docs.newest_run("study")
