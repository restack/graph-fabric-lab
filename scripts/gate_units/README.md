One file per unit, named `u<N>.py` for Phase 1, `p2u<N>.py` for Phase 2 and `p3u<N>.py` for Phase 3, defining

    def check(gate, newest_result, notes) -> None

`gate(unit, name, ok, measured, target)` records one row, `newest_result(experiment)` returns the newest `results/<experiment>/*/result.json` as a dict or None, and `notes` is a list of strings printed after the table. `scripts/gates.py` runs every file here after U0-U2, Phase 1 files first, then Phase 2, then Phase 3.
