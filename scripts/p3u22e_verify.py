"""P3-U22e and U22g. Recheck the integer certificates by direct path enumeration.

Run uv run --frozen python scripts/p3u22e_verify.py [--joint] [--check] after the gate.
No sparse visit matrix, LP or vectorized credit computation is used here.
"""

import argparse
import csv
import io
import json
import math
from collections import Counter
from fractions import Fraction

from rnglab.experiments import adversarial_audit as aa
from rnglab.experiments import breakout_inputs as bi
from rnglab.experiments import first_hop as exp
from rnglab.experiments import sparse_pointing as study

NAME = "p3u22e-pointing-rows"
TABLE = bi.ROOT / "phase3/notes/u22e-rows.tsv"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def counts(changes):
    return [sum(changes.values()), len(changes), max(changes.values(), default=0)]


class Network:
    def __init__(self, g, route, traffic):
        self.demand = [int(x) for x in g.capacity]
        self.destination = dict(zip(traffic.src.tolist(), traffic.dst.tolist(), strict=True))
        self.neighbors = [g.neighbors(s).tolist() for s in range(g.n)]
        self.allowed = [set(row) for row in self.neighbors]
        self.arcs = [(s, u) for s in range(g.n) for u in self.neighbors[s]]
        self.lanes = dict(zip(self.arcs, g.arc_capacity.tolist(), strict=True))
        # All reachable (u,t) and their successors in routing-table order.
        hops = route.next_hop[route.dst_index].tolist()
        self.paths = {}
        for s, u in self.arcs:
            t = self.destination[s]
            vs = [v for v in hops[t][u] if v >= 0]
            require(bool(vs) == (u != t), "missing or extra path")
            if vs:
                self.paths[u, t] = vs
            for v in vs:
                if v != t:
                    require([i for i in hops[t][v] if i >= 0] == [t], "unexpected final hop")
                    self.paths[v, t] = [t]
        self.reachable = sorted(self.paths, key=lambda pair: (int(route.dst_index[pair[1]]), pair[0]))

    def restrict(self, original, control, limit):
        """Rebuild the U22b choices from the H injections in source order."""
        old = iter(aa.unpack(original["flow"], "<u4")[-len(self.arcs):].tolist())
        new = iter(aa.unpack(control["flow"], "<u4")[-len(self.arcs):].tolist())
        for s in self.destination:
            mass = {u: next(old) for u in self.neighbors[s]}
            self.allowed[s] = set(sorted(mass, key=lambda u: (-mass[u], u))[:limit])
            for u in self.neighbors[s]:
                require(not next(new) or u in self.allowed[s], "U22b support")
        return bi.digest([u in self.allowed[s] for s, u in self.arcs])

    def h_control(self, proof):
        """Count overrides in the original H table, in reachable-DAG order."""
        vector = iter(aa.unpack(proof["flow"], "<u4").tolist())
        changed = Counter()
        for u, t in self.reachable:
            if len({Fraction(next(vector), self.lanes[u, v]) for v in self.paths[u, t]}) > 1:
                changed[u] += 1
        require(len(list(vector)) == len(self.arcs), "wrong H control length")
        return counts(changed)

    def flow(self, certificate, scale):
        """Expand each uniform column and then add explicit flows to those same paths."""
        amounts = iter(aa.unpack(certificate, "<u4").tolist())
        uniform = [next(amounts) for _ in self.arcs]
        common = math.lcm(*range(1, 21))
        load, delivered, changed = Counter(), Counter(), Counter()
        for (s, u), x in zip(self.arcs, uniform, strict=True):
            t = self.destination[s]
            require(not x or u in self.allowed[s], "forbidden uniform column")
            if u == t:
                load[s, u] += x * common
                delivered[s] += x * common
                continue
            choices = self.paths[u, t]
            width = sum(self.lanes[u, v] for v in choices)
            require(common % width == 0, "unrepresentable divisor")
            rates = set()
            for v in choices:
                y = next(amounts) if v != t else 0
                require(not y or u in self.allowed[s], "forbidden explicit path")
                mass = (common // width) * self.lanes[u, v] * x + common * y
                load[s, u] += mass
                load[u, v] += mass
                if v != t:
                    load[v, t] += mass
                delivered[s] += mass
                rates.add(Fraction(mass, self.lanes[u, v]))
            if len(rates) > 1:
                changed[u] += 1
        require(next(amounts, None) is None, "extra path")
        require(all(delivered[s] == b * scale * common for s, b in enumerate(self.demand)), "demand")
        peak = max(Fraction(load[a], self.lanes[a] * scale * common) for a in self.arcs)
        return str(peak), counts(changed)

    def prices(self, certificate, scale):
        """Expand the suffix caps as individual units, fill the first hop by least cost."""
        price = dict(zip(self.arcs, aa.unpack(certificate, "<u4").tolist(), strict=True))
        credit = [[] for _ in self.demand]
        gap = -scale * sum(price[a] * self.lanes[a] for a in self.arcs)
        for s, demand in enumerate(self.demand):
            t = self.destination[s]
            costs, alternatives = [], {}
            for u in self.allowed[s]:
                start = price[s, u] * scale
                if u == t:
                    costs.append(start)
                    continue
                units = []
                alternatives[u] = []
                for v in self.paths[u, t]:
                    cost = start + price[u, v] * scale
                    limit = self.lanes[u, v]
                    if v != t:
                        cost += price[v, t] * scale
                        limit = min(limit, self.lanes[v, t])
                    units.extend([cost] * self.lanes[u, v])
                    alternatives[u].extend([cost] * limit)
                costs.append(sum(units) // len(units))
            best = min(costs)
            gap += demand * best
            for u, options in alternatives.items():
                saving = sum(max(0, best - q) for q in sorted(options)[:self.lanes[s, u]])
                if saving:
                    credit[u].append(saving)
        if gap <= 0:
            return [0, 0, 0]

        def minimum(values):
            total = 0
            for rank, value in enumerate(sorted(values, reverse=True), 1):
                total += value
                if total >= gap:
                    return rank
            raise ValueError("prices exclude every full split")

        for values in credit:
            values.sort(reverse=True)
        rows = minimum(v for vs in credit for v in vs)
        switches = minimum(sum(vs) for vs in credit)
        busiest = next(k for k in range(1, len(credit) + 1) if sum(sum(vs[:k]) for vs in credit) >= gap)
        return [rows, switches, busiest]


def verify(item, row, cfg):
    draw, original, proof = item[:3]
    fixed, route, traffic = exp.reconstruct(draw)
    net = Network(fixed.graph, route, traffic)
    old = net.h_control(proof)
    restricted = []
    if "neighbor_source" in cfg:
        require(net.restrict(proof, item[3], cfg["limit"]) == row["first_hops_sha256"], "wrong mask")
        restricted = net.h_control(item[3])
        require(row["cap_changed"] == restricted, "U22b changes")
    base = net.prices(original, cfg["bound_scale"])
    require(old == row["h_changed"] and base == row["original_price_bound"], "control")
    bounds = [base]
    available = []
    output = []
    for i, r in enumerate(row["rounds"], 1):
        peak, changed = net.flow(r["flow"], cfg["flow_scale"])
        necessary = net.prices(r["prices"], cfg["bound_scale"])
        require((peak, changed, necessary) == (r["peak"], r["changed"], r["necessary"]), "certificate")
        bounds.append(necessary)
        if Fraction(peak) <= 1:
            available.append((changed[0], changed[2], changed[1], i))
        output.append([row["gpus"], row["seed"], i, int(row["selected"] == i), peak, *changed,
                       *necessary, *old, *base, *restricted, r["objective"], r["elapsed_s"]])
    require([max(v) for v in zip(*bounds, strict=True)] == row["necessary"], "lower bound")
    pick = min(available)[-1] if available else None
    require(pick == row["selected"] and (output[pick - 1][5:8] if pick else None) == row["achieved"], "choice")
    return output


def report(record):
    cfg = record["config"]
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter="\t", lineterminator="\n")
    controls = ["", "lower_", "H_", "U22_price_"]
    if "neighbor_source" in cfg:
        controls.append("U22b_")
    writer.writerow(["gpus", "seed", "round", "selected", "peak",
                     *(label + k for label in controls
                       for k in ("rows", "switches", "busiest")), "objective", "elapsed_s"])
    n = 0
    for item, row in zip(study.sample(cfg), record["result"]["records"], strict=True):
        outputs = verify(item, row, cfg)
        writer.writerows(outputs)
        n += len(outputs)
    require(n == (9 if "neighbor_source" in cfg else 18), "incomplete archive")
    return buf.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--joint", action="store_true", help="use the 128-neighbor U22g study")
    args = parser.parse_args()
    name = "p3u22g-joint-pointing" if args.joint else NAME
    table = TABLE.with_name("u22g-rows.tsv") if args.joint else TABLE
    path = max((bi.ROOT / "results" / name).glob("*/result.json"))
    text = report(json.loads(path.read_bytes()))
    if args.check:
        require(table.read_text() == text, "changed table")
    else:
        table.write_text(text)
    print(text, end="")
