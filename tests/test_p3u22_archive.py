"""Capacity reports must use exactly the sources of the figures and packet runs."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import p3u22_archive as archive


def test_capacity_records_follow_the_published_packets_even_after_reruns(
    tmp_path, monkeypatch
):
    # A separate result tree lets both generations coexist without writing to the checkout.
    refs = {}
    for packet, (run, _) in archive.ARCHIVED_RUNS.items():
        p = ROOT / "results" / packet / run
        for ref in json.loads((p / "result.json").read_bytes())["config"][
            "sources"
        ].values():
            name = ref["experiment"]
            assert refs.setdefault(name, ref) == ref
        (tmp_path / "results" / packet).mkdir(parents=True)
        (tmp_path / "results" / packet / run).symlink_to(p)
    assert len(refs) == 5
    monkeypatch.setattr(archive.source.sl, "ROOT", tmp_path)
    for name, ref in refs.items():
        original = ROOT / "results" / name / ref["run"]
        selected = tmp_path / "results" / name / ref["run"]
        selected.mkdir(parents=True)
        (selected / "result.json").symlink_to(original / "result.json")
        later = selected.with_name("20990101T000000Z-0000000")
        later.mkdir()
        (later / "result.json").write_text("{}")
        record, pin = archive.capacity_record(name)
        assert pin == (ref["run"], ref["sha256"])
        assert record["run"] == ref["run"] and record["experiment"] == name
        (selected / "result.json").unlink()
        (selected / "result.json").write_text("{}")
        with pytest.raises(ValueError, match="source digest"):
            archive.capacity_record(name)


def test_unknown_study_is_not_substituted():
    with pytest.raises(ValueError, match="unknown U22 capacity"):
        archive.capacity_record("unknown")
