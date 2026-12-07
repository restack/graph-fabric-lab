"""Graph generators by name, the one place experiments look up a `graph:` config key."""

from collections.abc import Callable

from rnglab.topology import Topology, configuration_model, random_regular


def _shufflebox(n: int, d: int, seed: int, **kwargs) -> Topology:
    from rnglab.shufflebox import generate  # built in unit U7

    return generate(n, d, seed, **kwargs)


GENERATORS: dict[str, Callable[..., Topology]] = {
    "random_regular": random_regular,
    "configuration_model": configuration_model,
    "shufflebox": _shufflebox,
}


def make(name: str, n: int, d: int, seed: int, **kwargs) -> Topology:
    return GENERATORS[name](n, d, seed, **kwargs)
