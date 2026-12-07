"""Routing: per-destination next-hop DAGs plus the rule for the first hop.

Spraypoint, ECMP shortest path and fat-tree up-down all produce this one shape,
so path length, min cut, LP and ECMP load code never branch on the routing kind.

A packet from source s to destination t takes its first hop by `first_hop`:
"all_neighbors" picks any neighbour of s (Spraypoint spraying), "next_hop" picks
from next_hop[row(t), s]. Every later hop, including a return to s, picks from
next_hop[row(t), u]. Rows of next_hop are padded with -1 after the valid entries.
"""

from dataclasses import dataclass
from functools import cached_property
from typing import Literal

import numpy as np

FirstHop = Literal["all_neighbors", "next_hop"]


@dataclass(frozen=True, eq=False)
class Routing:
    level: np.ndarray  # int8[n_dst, n], routing-specific node class per destination
    next_hop: np.ndarray  # int32[n_dst, n, k], -1 padded
    first_hop: FirstHop
    dst_index: np.ndarray  # int32[n], node -> row, -1 for non-endpoints
    meta: dict  # routing name, flags, seed

    @cached_property
    def destinations(self) -> np.ndarray:
        """int32[n_dst], the node of each row."""
        nodes = np.flatnonzero(self.dst_index >= 0)
        return nodes[np.argsort(self.dst_index[nodes])].astype(np.int32)


def freeze(array: np.ndarray) -> np.ndarray:
    array.flags.writeable = False
    return array
