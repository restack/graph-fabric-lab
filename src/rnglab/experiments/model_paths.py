"""U5: Model 7.2 path length fractions (Figure 7 model lines) and Model 7.1 edge-disjoint
path counts (the Figure 12 reference) for each (n, d, p, h) case. Closed form, no randomness."""

from itertools import accumulate

from rnglab.model import edge_disjoint_paths, path_length_fractions


def run(config: dict, log) -> dict:
    cases = {}
    for case in config["cases"]:
        n, d, p, h = case["n"], case["d"], case["p"], case["h"]
        fractions = path_length_fractions(n, d, p)
        cdf = dict(zip(fractions, accumulate(fractions.values())))
        edp = {
            "non_neighbor": edge_disjoint_paths(d, p, h, neighbor=False),
            "neighbor": edge_disjoint_paths(d, p, h, neighbor=True),
        }
        cases[case["name"]] = {
            **case,
            "pmf": {str(k): v for k, v in fractions.items()},
            "cdf": {str(k): v for k, v in cdf.items()},
            "edge_disjoint_paths": edp,
        }
        log.info("%s: lengths %s cdf %s; edge-disjoint paths %.1f (s not adjacent), %.1f (adjacent)",
                 case["name"], [round(100 * v, 2) for v in fractions.values()],
                 [round(v, 4) for v in cdf.values()], edp["non_neighbor"], edp["neighbor"])
    return {"cases": cases}
