"""Traffic matrices between endpoints (paper section 9.1 matchings, section 9.3 patterns).

A Traffic is a sparse demand list. rate[i] is the share of the sender's capacity that
src[i] sends to dst[i], so the demand in arc units is rate * Topology.capacity[src].
The section 9.3 patterns keep every row and column sum at most 1, so each matrix is
routable in a non-blocking fabric.

Active sets and partners are drawn from np.random.default_rng(seed); seed may be an
int or a tuple of ints. With k = round(f * n) active nodes out of the n endpoints:
  matchings(f): k >= 2 nodes, a uniform random derangement among them, rate 1;
                f = 1 is the worst-case permutation of section 9.1.
  clique(f):    k >= 2 nodes, every ordered pair inside the set, rate 1/(k-1).
  hubs(f):      k >= 1 hubs, every ordered pair with a hub at either end, rate 1/(n-1);
                hub rows and columns sum to 1, the others to k/(n-1)
                (phase0/ext-spraypoint-flow-bypass.md section 3).
"""

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True, eq=False)
class Traffic:
    src: np.ndarray  # int32[m], sending endpoint
    dst: np.ndarray  # int32[m], receiving endpoint, never equal to src
    rate: np.ndarray  # float64[m], share of the sender's capacity
    meta: dict  # pattern, f, active count, seed


@dataclass(frozen=True, eq=False)
class GpuTraffic:
    """Bytes between GPUs over one whole transfer (phase3/PLAN.md section 2). GPU ids follow an
    `rnglab.attachment.Attachment`; `attachment.switch_traffic` turns this into a Traffic."""

    src: np.ndarray  # int32[m], sending GPU
    dst: np.ndarray  # int32[m], receiving GPU, never equal to src
    bytes: np.ndarray  # float64[m]
    meta: dict  # collective, its parameters, seed


def matchings(endpoints, f: float, seed) -> Traffic:
    nodes = _active(endpoints, f, 2, seed)
    rng = np.random.default_rng(seed)
    perm = derangement(nodes.size, rng)
    return _traffic(nodes, nodes[perm], np.ones(nodes.size), "matchings", f, nodes.size, seed)


def permutation(endpoints, seed) -> Traffic:
    """Every endpoint sends its full capacity to one other, a derangement (section 9.1)."""
    return matchings(endpoints, 1.0, seed)


def clique(endpoints, f: float, seed) -> Traffic:
    nodes = _active(endpoints, f, 2, seed)
    s, t = np.meshgrid(nodes, nodes, indexing="ij")
    off = s != t
    return _traffic(s[off], t[off], np.full(off.sum(), 1.0 / (nodes.size - 1)), "clique", f, nodes.size, seed)


def hubs(endpoints, f: float, seed) -> Traffic:
    endpoints = np.asarray(endpoints, dtype=np.int32)
    hub_nodes = _active(endpoints, f, 1, seed)
    is_hub = np.isin(endpoints, hub_nodes)
    s, t = np.meshgrid(endpoints, endpoints, indexing="ij")
    keep = (s != t) & (is_hub[:, None] | is_hub[None, :])
    rate = np.full(keep.sum(), 1.0 / (endpoints.size - 1))
    return _traffic(s[keep], t[keep], rate, "hubs", f, hub_nodes.size, seed)


PATTERNS = {"matchings": matchings, "clique": clique, "hubs": hubs}


def demand(traffic: Traffic, capacity: np.ndarray) -> np.ndarray:
    """float64[m], each entry's demand in arc units."""
    return traffic.rate * capacity[traffic.src]


def derangement(k: int, rng: np.random.Generator) -> np.ndarray:
    """A uniform random permutation of range(k) with no fixed point, by rejection
    (a draw succeeds with probability about 1/e)."""
    if k < 2:
        raise ValueError("a derangement needs at least 2 elements")
    while True:
        perm = rng.permutation(k)
        if not np.any(perm == np.arange(k)):
            return perm


def _active(endpoints, f: float, minimum: int, seed) -> np.ndarray:
    endpoints = np.asarray(endpoints, dtype=np.int32)
    if not 0 <= f <= 1:
        raise ValueError(f"active fraction {f} outside [0, 1]")
    k = min(endpoints.size, max(minimum, round(f * endpoints.size)))
    if k < minimum:
        raise ValueError(f"need at least {minimum} endpoints")
    # A separate stream from the partner draw so the active set does not shift with it.
    rng = np.random.default_rng([*np.atleast_1d(seed), 1])
    return np.sort(rng.choice(endpoints, size=k, replace=False))


def _traffic(src, dst, rate, pattern: str, f: float, active: int, seed) -> Traffic:
    seed = [int(x) for x in np.atleast_1d(seed)]
    meta = {"pattern": pattern, "f": f, "active": int(active), "seed": seed if len(seed) > 1 else seed[0]}
    return Traffic(src=_frozen(src, np.int32), dst=_frozen(dst, np.int32), rate=_frozen(rate, np.float64), meta=meta)


def _frozen(values, dtype) -> np.ndarray:
    array = np.array(values, dtype=dtype)
    array.flags.writeable = False
    return array
