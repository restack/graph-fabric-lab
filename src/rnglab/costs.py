"""Switch counts for the section 9.4 cost comparison (Figure 14): 3-tier fat tree against RNG.

The paper counts switches only; transceivers scale with them, passive optics are ignored
(section 9.4, p.12). Fat-tree layout (phase0/paper-unknowns.md section 4.2, FT-A): ToRs are
not oversubscribed (P/2 ports down to servers, P/2 up); each aggregation switch splits its P
ports r:1 down:up, so the r:1 oversubscription sits between aggregation and spine; spine
switches use all P ports down. Counts stay fractional, as averages over the fabric, which is
what Figure 14 plots. A 2:1 aggregation split is not integral for 32 or 128 ports; the paper
assumes 3-way splittable ports (section 9.4), which this fractional count matches.
"""

from dataclasses import dataclass

from rnglab.model import design


@dataclass(frozen=True)
class FatTree:
    tor: float
    aggregation: float
    spine: float

    @property
    def switches(self) -> float:
        return self.tor + self.aggregation + self.spine


def fat_tree(servers: int, ports: int, oversub: float) -> FatTree:
    """Generalized 3-tier fat tree for `servers` at oversub:1, in total (s/P)(3 + 2/r) switches."""
    return FatTree(
        tor=2 * servers / ports,
        aggregation=servers * (oversub + 1) / (oversub * ports),
        spine=servers / (oversub * ports),
    )


def reduction(servers: int, ports: int, oversub: float, *, h: int = 2) -> float:
    """Figure 14: fraction of switches RNG saves against the fat tree at the same oversubscription.

    RNG has ToRs only; their number is the n of the section 7.4 design (`model.design`).
    """
    return 1 - design(servers, ports, oversub, h=h).n / fat_tree(servers, ports, oversub).switches
