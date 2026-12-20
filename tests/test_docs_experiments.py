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
