"""No tracked text file may carry merge-conflict markers (one slipped into main once)."""

import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
MARKER = re.compile(rb"^(<<<<<<< |=======$|>>>>>>> )", re.MULTILINE)
SKIP = {".svg", ".png", ".pdf", ".json", ".tsv"}


def test_no_conflict_markers():
    files = subprocess.run(["git", "ls-files"], cwd=REPO, capture_output=True, text=True, check=True).stdout.split()
    bad = [f for f in files if Path(f).suffix not in SKIP and (REPO / f).is_file() and MARKER.search((REPO / f).read_bytes())]
    assert bad == []
