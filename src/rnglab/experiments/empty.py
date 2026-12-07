"""An experiment that computes nothing. It proves the run record: config, seeds, commit, log."""


def run(config: dict, log) -> dict:
    for seed in config["seeds"]:
        log.info("seed %d: nothing to compute", seed)
    return {"seeds_seen": list(config["seeds"])}
