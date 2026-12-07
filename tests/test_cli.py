import json
import re
from pathlib import Path

import pytest

from rnglab import cli

REPO = Path(__file__).resolve().parents[1]


def test_run_records_config_seeds_commit_and_log(tmp_path):
    config = REPO / "experiments" / "u0-empty.yaml"

    assert cli.main(["run", str(config), "--results", str(tmp_path)]) == 0

    (run_dir,) = (tmp_path / "u0-empty").iterdir()
    assert (run_dir / "config.yaml").read_text() == config.read_text()
    record = json.loads((run_dir / "result.json").read_text())
    assert record["seeds"] == [1, 2, 3]
    assert re.fullmatch(r"[0-9a-f]{40}", record["git"]["commit"])
    assert run_dir.name.endswith(record["git"]["commit"][:7])
    log = (run_dir / "run.log").read_text()
    assert "seeds [1, 2, 3]" in log
    assert record["git"]["commit"] in log


def test_run_rejects_config_without_seeds(tmp_path):
    config = tmp_path / "bad.yaml"
    config.write_text("experiment: x\nkind: empty\n")

    with pytest.raises(ValueError, match="seeds"):
        cli.run(config, tmp_path / "results")
