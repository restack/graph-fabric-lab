One file per Phase 1 unit, named `u<N>.py`, defining

    def check(gate, newest_result, notes) -> None

`gate(unit, name, ok, measured, target)` records one row, `newest_result(experiment)` returns the newest `results/<experiment>/*/result.json` as a dict or None, and `notes` is a list of strings printed after the table. `scripts/gates.py` runs every file here after U0-U2.
