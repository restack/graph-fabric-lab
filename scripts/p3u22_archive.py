"""Original U22 reports follow the packet runs and the parent records they used."""

from rnglab.experiments import reassigned_load as source

ARCHIVED_RUNS = {
    "p3u22d-slot-packets": (
        "20261220T033037Z-9c07331",
        "e49791ab2e7727c077366f4a8690a60e26e63bdb4b5030178515373300c1346b",
    ),
    "p3u22f-sparse-packets": (
        "20261220T042955Z-427c9ef",
        "55ec8b0987d0f33e37a3ee34981b97401d6c852871c3aa1691cacc118f205c64",
    ),
    "p3u22g-joint-packets": (
        "20261220T053602Z-752e40d",
        "42cefd0d6f0ac49372291560bdfd1b82048a438e60ea0bd2d4cedcbebca681e3",
    ),
}


def capacity_record(name):
    """Return a digest-checked source and the pin for its provenance gate."""
    for packet, (run, digest) in ARCHIVED_RUNS.items():
        record = source._read({"experiment": packet, "run": run, "sha256": digest})
        for ref in record["config"]["sources"].values():
            if ref["experiment"] == name:
                return source._read(ref), (ref["run"], ref["sha256"])
    raise ValueError(f"unknown U22 capacity study {name}")
