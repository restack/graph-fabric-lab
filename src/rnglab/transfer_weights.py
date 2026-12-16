"""P3-U15: LP weights solved for one job placement, used on another placement of the same job on the
same graph (phase3/notes/u15.md sections 3 and 5).

`restrict` turns the LP split of a source matrix into the transfer split:

  spray row (s, t)    the source LP's shares when (s, t) is a pair of the source matrix, else even
  pointing (t, u)     at a node with two or more next hops: the source LP's shares when the source
                      matrix, carried by that split at full demand, puts at least `theta` link
                      units into (t, u); else even

Even rows are what GraphSwitch does on a (destination, switch) absent from the weights file, so the
fallback is topology-only and needs no row. theta = 0 keeps every state the LP split set, which is
`oversub.lp_split` unchanged; its coverage counts the states the source matrix reaches.

`replay` carries a target matrix over a transfer split (as `oversub.split_load`) and tracks how much
of it only ever met source-derived decisions. Nothing here sees the target matrix while building the
split: `transfer_split` takes the source matrix alone.
"""

import hashlib
from dataclasses import dataclass

import numpy as np

from rnglab import oversub
from rnglab.routing import Routing
from rnglab.topology import Topology
from rnglab.traffic import Traffic, demand

TRANSFERS_RHO = 1.10  # mean T_transfer / T_oracle at or below this: TRANSFERS
PARTLY_KAPPA = 0.50  # else mean share of the oracle's gain over even spray at or above this: PARTLY
WORDS = ("TRANSFERS", "PARTLY", "NO")


@dataclass(frozen=True, eq=False)
class Transfer:
    split: oversub.Split
    spray_covered: np.ndarray  # bool[n, n_dst]: pair (s, row t) is in the source matrix
    point_covered: np.ndarray  # bool[n_dst, n]: choice state (row t, u) the source split set
    choice: np.ndarray  # bool[n_dst, n]: node u has two or more next hops toward row t
    meta: dict


def transfer_split(topo: Topology, routing: Routing, source: Traffic, lp_options: dict,
                   theta: float) -> tuple[oversub.LPResult, oversub.Split, Transfer]:
    """The source LP, its split and the transfer split built from it. Takes no target."""
    result, split = oversub.lp_split(topo, routing, source, **lp_options)
    return result, split, restrict(topo, routing, source, split, theta)


def restrict(topo: Topology, routing: Routing, source: Traffic, split: oversub.Split, theta: float) -> Transfer:
    if routing.first_hop != "all_neighbors":
        raise ValueError("transfer splits are defined for spraying routings")
    if theta < 0:
        raise ValueError("theta must be >= 0")
    even = oversub.even_split(topo, routing)
    rows = routing.dst_index[source.dst]
    spray_covered = np.zeros(even.spray.shape[:2], dtype=bool)
    spray_covered[source.src, rows] = True
    spray = np.where(spray_covered[..., None], split.spray, even.spray)
    choice = (routing.next_hop >= 0).sum(axis=2) >= 2
    through = oversub.split_load(topo, routing, source, split).through
    if theta > 0:
        point_covered = choice & (through >= theta)
        point = np.where(point_covered[..., None], split.point, even.point)
    else:  # lp_split unchanged; coverage still counts only states the source reaches
        point_covered = choice & (through > 0)
        point = split.point.copy()
    meta = {"source": "transfer", "theta": float(theta), "spray_rows": int(spray_covered.sum()),
            "point_states": int(point_covered.sum()), "choice_states": int(choice.sum()),
            "source_positive_states": int((choice & (through > 0)).sum()),
            "traffic": dict(source.meta)}
    return Transfer(split=oversub.Split(spray=spray, point=point, meta=meta), spray_covered=spray_covered,
                    point_covered=point_covered, choice=choice, meta=meta)


def replay(topo: Topology, routing: Routing, target: Traffic, transfer: Transfer) -> dict:
    """Fluid load of `target` on the transfer split, and how much of it the source data decided.

    covered mass starts as a covered pair's spray and stays covered through states with one next hop
    or a covered choice state; an uncovered choice state turns it into fallback traffic.
    """
    c = oversub._Commodities(topo, routing, target)
    split = transfer.split
    rows, n = c.valid.shape[:2]
    j = c.spray_arc - topo.indptr[c.pair_src[c.spray_pair]]
    amount = c.pair_amount[c.spray_pair] * split.spray[c.pair_src[c.spray_pair], c.pair_row[c.spray_pair], j]
    pair_covered = transfer.spray_covered[c.pair_src, c.pair_row]
    amount_covered = amount * pair_covered[c.spray_pair]
    total = np.zeros(rows * n)
    covered = np.zeros(rows * n)
    np.add.at(total, c.entry_row * n + c.entry_node, amount)
    np.add.at(covered, c.entry_row * n + c.entry_node, amount_covered)
    through, through_covered = total.copy(), covered.copy()
    keeps = (~transfer.choice | transfer.point_covered).reshape(-1)
    flat = c.valid.reshape(rows * n, -1)
    share_of = np.flatnonzero(flat.any(axis=1))
    tail = np.repeat(np.arange(rows * n), flat.sum(axis=1))
    head = (np.arange(rows)[:, None, None] * n + c.next_hop)[c.valid]
    share = split.point[c.valid]
    for _ in range(n + 1):
        if not total[share_of].any():
            break
        total = np.bincount(head, weights=total[tail] * share, minlength=rows * n)
        covered = np.bincount(head, weights=(covered * keeps)[tail] * share, minlength=rows * n)
        through += total
        through_covered += covered
    else:
        raise ValueError("pointing graph has a cycle")
    through, through_covered = through.reshape(rows, n), through_covered.reshape(rows, n)
    keep_rows = keeps.reshape(rows, n)
    at = c.valid.nonzero()[:2]
    arcs = topo.nbr.size
    load = (np.bincount(c.nh_arc[c.valid], weights=through[at] * share, minlength=arcs)
            + np.bincount(c.spray_arc, weights=amount, minlength=arcs))
    load_covered = (np.bincount(c.nh_arc[c.valid], weights=(through_covered * keep_rows)[at] * share, minlength=arcs)
                    + np.bincount(c.spray_arc, weights=amount_covered, minlength=arcs))
    utilization = load / topo.arc_capacity
    peak = int(np.argmax(utilization))
    pair_amount = c.pair_amount
    dest_rows = np.unique(c.pair_row)
    dest_nodes = routing.destinations[dest_rows]
    arrived = through[dest_rows, dest_nodes].sum()
    arrived_covered = through_covered[dest_rows, dest_nodes].sum()
    choice_total = through[transfer.choice].sum()
    return {
        "r": float(utilization.max()),
        "arc_load": load,
        "pairs": int(target.src.size),
        "pairs_covered": int(pair_covered.sum()),
        "pair_share": float(pair_covered.mean()),
        "demand_share": float(pair_amount[pair_covered].sum() / pair_amount.sum()),
        "point_share": float(through[transfer.point_covered].sum() / choice_total) if choice_total > 0 else 1.0,
        "full_share": float(arrived_covered / arrived),
        "delivered": float(arrived / pair_amount.sum()),
        "peak_arc": peak,
        "peak_covered_share": float(load_covered[peak] / load[peak]) if load[peak] > 0 else 0.0,
        "mean_utilization": float(utilization.mean()),
    }


def matrix_digest(traffic: Traffic) -> str:
    """sha256 of the matrix in (src, dst) order: equal digests mean equal pairs and rates."""
    order = np.lexsort((traffic.dst, traffic.src))
    h = hashlib.sha256()
    for array, dtype in ((traffic.src, np.int64), (traffic.dst, np.int64), (traffic.rate, np.float64)):
        h.update(np.ascontiguousarray(np.asarray(array)[order], dtype=dtype).tobytes())
    return h.hexdigest()


def compare(source: Traffic, target: Traffic, capacity: np.ndarray) -> dict:
    """How the source matrix differs from the target, in link units of demand."""
    n = capacity.size
    a = np.zeros(n * n)
    b = np.zeros(n * n)
    np.add.at(a, source.src.astype(np.int64) * n + source.dst, demand(source, capacity))
    np.add.at(b, target.src.astype(np.int64) * n + target.dst, demand(target, capacity))
    sa, sb = a > 0, b > 0
    return {"source_pairs": int(sa.sum()), "target_pairs": int(sb.sum()), "common_pairs": int((sa & sb).sum()),
            "jaccard": float((sa & sb).sum() / (sa | sb).sum()),
            "target_demand_on_common": float(b[sa & sb].sum() / b.sum()),
            "l1_over_target": float(np.abs(a - b).sum() / b.sum()),
            "source_demand": float(a.sum()), "target_demand": float(b.sum()),
            "source_sha256": matrix_digest(source), "target_sha256": matrix_digest(target)}


def paired(t_transfer: float, t_oracle: float, t_even: float) -> tuple[float, float]:
    """(rho, kappa) of one target job: time over the oracle's, and the share of the oracle's gain over
    even spray that the transfer keeps (1 = oracle, 0 = even, negative = slower than even)."""
    return t_transfer / t_oracle, (t_even - t_transfer) / (t_even - t_oracle)


def word(rhos, kappas) -> dict:
    """The registered rule on one workload's seeds (phase3/notes/u15.md section 6)."""
    rho, kappa = float(np.mean(rhos)), float(np.mean(kappas))
    if rho <= TRANSFERS_RHO:
        w = "TRANSFERS"
    elif kappa >= PARTLY_KAPPA:
        w = "PARTLY"
    else:
        w = "NO"
    noise = (min(rhos) <= TRANSFERS_RHO < max(rhos)) or (min(kappas) < PARTLY_KAPPA <= max(kappas))
    return {"word": w, "harmful": kappa < 0, "noise": bool(noise), "rho": rho, "kappa": kappa,
            "rho_range": [float(min(rhos)), float(max(rhos))], "kappa_range": [float(min(kappas)), float(max(kappas))]}


def overall(words: dict) -> str:
    """One word when every workload agrees, else MIXED with each workload's word."""
    found = {w["word"] for w in words.values()}
    if len(found) == 1:
        return found.pop()
    return "MIXED (" + ", ".join(f"{k} {v['word']}" for k, v in words.items()) + ")"
