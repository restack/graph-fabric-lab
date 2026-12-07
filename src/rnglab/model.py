"""The paper's closed-form models (section 7, appendices E-G) and the section 7.4 design procedure.

Model 7.1 counts edge-disjoint Spraypoint paths, Model 7.2 gives the path length distribution,
Model 7.3 the mesh-layer oversubscription ratio. All three take the random d-regular graph of
appendix D and hold in the regime of section 7: 2(ln n + 5) <= d << n, p >= (n/d^2)^(1/l),
h << d (`regime` reports each condition). Models 7.1 and 7.3 assume l = 1.

Two departures from the printed formulas, both from phase0/paper-crosscheck.md:
- mu5 uses sigma5 = exp(-pd^2/n) as section 7.3 writes it; appendix G.2 prints sigma4 (E1).
- Model 7.3 sums max(mu_i, 0) as appendix G.2 eq. (10) does; section 7.3 sums mu_i. They
  differ only where sigma4 < 0, that is (p + 1) d > n.
"""

import math
from dataclasses import dataclass

from rnglab.spraypoint import num_levels


def edge_disjoint_paths(d: int, p: int, h: int, *, neighbor: bool) -> float:
    """Model 7.1 (section 7.1, appendix F.3): expected s-t min cut of the Spraypoint graph.

    `neighbor` is s in WP0(t), i.e. s adjacent to t, the low case of appendix F.3.
    """
    if neighbor:
        return min(d - p, d * (1 - math.exp(-(1 - p / d) * h)))
    return d * (1 - math.exp(-h))


def path_length_fractions(n: int, d: int, p: int) -> dict[int, float]:
    """Model 7.2 (section 7.2, appendix E.2): fraction of Spraypoint paths of each length.

    l is set by the section 5 rule (`spraypoint.num_levels`). Lengths 1..l+2 take 1/n and
    p^(i-2) d/n, length l+4 takes exp(-p^l d^2/n), length l+3 the rest. Where those terms
    sum past 1 (pd > n, Figure 7 p=16) each is capped at the mass left, so the CDF reaches 1
    at the first length that overflows, as the Figure 7 model line does.
    """
    ell = num_levels(n, d, p)
    left = 1.0
    out = {}
    for i in range(1, ell + 3):
        term = 1 / n if i == 1 else p ** (i - 2) * d / n
        out[i] = min(term, left)
        left -= out[i]
    out[ell + 4] = min(math.exp(-(p**ell) * d * d / n), left)
    out[ell + 3] = left - out[ell + 4]
    return dict(sorted(out.items()))


@dataclass(frozen=True)
class Oversubscription:
    """Model 7.3 terms: mu_i is the flow fraction a source sends on i-hop paths (appendix G.2)."""

    mu2: float
    mu3: float
    mu4: float
    mu5: float

    @property
    def ratio(self) -> float:
        """Appendix G.2 eq. (10): 1 / sum of max(mu_i, 0)."""
        return 1 / sum(max(mu, 0.0) for mu in (self.mu2, self.mu3, self.mu4, self.mu5))


def oversubscription(n: int, d: int, p: float, h: int) -> Oversubscription:
    """Model 7.3 (section 7.3, appendix G.2 eqs. 6-10), mesh layer, l = 1."""
    mu2 = d / n
    phi3 = min(p * mu2, 1 - mu2) * (1 - mu2) * (1 - (4 * mu2) ** h)
    kappa3 = (1 - phi3) ** 6 / 2 + (1 - phi3**2) ** 3 / 6 + 1 / 3
    mu3 = phi3 * kappa3
    sigma5 = math.exp(-p * d * d / n)
    sigma4 = 1 - (p + 1) * mu2 - sigma5
    beta = 1 - (1 - (1 - 2 * mu2) * (1 - (4 * mu2) ** h)) ** h
    mu4 = sigma4 * beta * (1 - mu2 - 2 * mu3) / 4
    mu5 = sigma5 * (1 - mu2 - 2 * mu3 - 3 * mu4) / 5
    return Oversubscription(mu2, mu3, mu4, mu5)


def oversubscription_h2_approx(n: int, d: int, p: float) -> float:
    """Footnote 7 (p.8): for h = 2, log_d(n/p) + 2 approximates Model 7.3.

    It meets Figure 11's n panel model curve within 0.008 at all seven readings, where Model 7.3
    misses by up to 0.14 (crosscheck E8); the d and p panels follow Model 7.3 instead.
    """
    return math.log(n / p, d) + 2


def regime(n: int, d: int, p: int, h: int, *, factor: float = 10.0) -> dict[str, bool]:
    """Section 7's validity conditions, l = 1, reading "a << b" as factor * a <= b.

    (i) 2(ln n + 5) <= d << n, (ii) p >= n/d^2, (iii) h << d. Appendix F's further
    assumptions (pd/n << 1, d >> ln^2 n) are left out: the paper's own default point
    (n=1000, d=64, p=4: pd/n = 0.26, d / ln^2 n = 1.3) fails them at any useful factor.
    """
    return {
        "i_d_floor": d >= 2 * (math.log(n) + 5),
        "i_d_much_less_than_n": factor * d <= n,
        "ii_p_floor": p * d * d >= n,
        "iii_h_much_less_than_d": factor * h <= d,
    }


@dataclass(frozen=True)
class Design:
    """One RNG design: n ToRs of P ports, d to the mesh and P - d to servers."""

    servers: int
    ports: int
    target: float
    n: int
    d: int
    h: int
    p_feasible: tuple[int, ...]

    @property
    def tor_ratio(self) -> float:
        return (self.ports - self.d) / self.d

    @property
    def p(self) -> int:
        """Section 7.4: the largest p in [n/d^2, d] whose mesh oversubscription meets the target."""
        return self.p_feasible[-1]

    @property
    def p_min(self) -> int:
        return self.p_feasible[0]


def design(servers: int, ports: int, target: float, *, h: int = 2) -> Design:
    """Section 7.4: the fewest ToRs that connect `servers` at end-to-end oversubscription <= target.

    As read for Figure 14 (phase0/paper-unknowns.md section 5.2): ToRs are not oversubscribed
    (d >= P/2); d rises from P/2 and the first d whose n = ceil(s/(P-d)) admits some integer
    p in [max(1, ceil(n/d^2)), d] with ((P-d)/d) * Model 7.3 <= target wins. h is fixed (the
    ECMP memory bound on h is not applied) and the regime floor d >= 2(ln n + 5) is not
    applied; `regime` reports it instead.
    """
    for d in range(math.ceil(ports / 2), ports):
        n = math.ceil(servers / (ports - d))
        mesh_target = target * d / (ports - d)
        p_range = range(max(1, math.ceil(n / d**2)), d + 1)
        feasible = tuple(p for p in p_range if oversubscription(n, d, p, h).ratio <= mesh_target)
        if feasible:
            return Design(servers, ports, target, n, d, h, feasible)
    raise ValueError(f"no d in [{ports}/2, {ports}) reaches {target}:1 for {servers} servers")
