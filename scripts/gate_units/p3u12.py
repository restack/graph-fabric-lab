"""P3-U12 gates: adversarial full-rate permutations on the P3-U8 131,072-GPU all-rail RNG.

The rules were fixed in phase3/notes/u12.md sections 4-5 before the run. Run first:
    uv run --frozen rnglab run experiments/p3u12-adversarial-131072.yaml
    uv run --frozen python scripts/p3u12_verify_certificates.py   (independent recheck of the stored proofs)

The gates check the record, not the design: a clean-tree run of the registered config on the source run's
design and routings, and every LP that ran on the routing of its seed; the nine registered matrices, each
prepared permutation hashing to its recorded matrix and every LP and certificate that ran carrying that hash;
every class recomputed from the recorded numbers by the registered rule (exact rational test for certificates)
and the verdict from the classes; the secondary search LPs classified by the same rule, their LPs and
certificates on the recorded permutation; every bound's r_lb equal to its num / den and no certificate above a
realized split (weak duality, exact); every claim above line rate carrying its lengths; early stops explained.
The verdict and the secondary search go to the notes.
"""

import base64
import hashlib
import zlib
from fractions import Fraction
from pathlib import Path

import numpy as np
import yaml

UNIT = "P3-U12"
EXPERIMENT = "p3u12-adversarial-131072"
REPO = Path(__file__).resolve().parents[2]
SOURCE_SHA = {"1": "fadb19c16bee", "2": "269c8fe68d17", "3": "922306f85367"}
DESIGN = {"n": 4176, "d": 96, "c_lo": 31, "c_hi": 32, "count_hi": 1616, "p": 96, "h": 4}


def above(cert: dict | None, tol: str) -> bool:
    return bool(cert) and cert["den"] > 0 and Fraction(cert["num"], cert["den"]) > 1 + Fraction(tol)


def expected_class(row: dict, tol: float) -> str:
    lp, proven = row["lp"], above(row["certificate"], str(tol))
    if lp is None:
        return "proven_overload" if proven else "not_run"
    ok = lp.get("status") == "Optimal" and lp.get("verify_ok") is True and lp.get("r_split") is not None
    passes = ok and max(lp["r_feasible"], lp["r_split"]) <= 1 + tol
    if passes and proven:
        return "inconsistent"
    return "pass" if passes else "proven_overload" if proven else "fail_unproven" if ok else "unresolved"


def ran(lp: dict | None) -> bool:
    """The LP stage returned a record (any solver status), as opposed to a kill, a crash or no start."""
    status = (lp or {}).get("status")
    return bool(status) and not status.startswith(("Time limit reached (process killed)", "worker exited"))


def matrix_sha(packed: str, des: dict) -> str:
    """adversarial_audit.traffic_sha of the full-rate permutation packed as uint16 destinations."""
    sigma = np.frombuffer(zlib.decompress(base64.b64decode(packed)), dtype=np.uint16).astype(np.int64)
    capacity = np.full(des["n"], float(des["c_lo"]))
    capacity[: des["count_hi"]] = des["c_hi"]
    nodes = np.arange(des["n"], dtype=np.int64)
    return hashlib.sha1(np.concatenate([nodes, sigma]).tobytes() + capacity.tobytes()).hexdigest()[:12]


def on_matrix(row: dict, sha: str) -> bool:
    """A row's LP (when it ran) and certificate (when present) both carry the matrix hash."""
    lp_ok = not ran(row["lp"]) or row["lp"].get("traffic_sha") == sha
    cert_ok = not row["certificate"] or row["certificate"].get("traffic_sha") == sha
    return lp_ok and cert_ok


def exact(bound: dict) -> bool:
    """r_lb is the float of num / den, with a positive denominator."""
    return bound["den"] > 0 and bound.get("r_lb") == bound["num"] / bound["den"]


def expected_verdict(classes: list[str]) -> str:
    for cls, verdict in (("inconsistent", "inconsistent"), ("proven_overload", "proven_fail"),
                         ("fail_unproven", "fail")):
        if cls in classes:
            return verdict
    return "unresolved" if {"unresolved", "not_run"} & set(classes) else "pass_sample"


def check(gate, newest_result, notes) -> None:
    record = newest_result(EXPERIMENT)
    if record is None:
        gate(UNIT, "adversarial run recorded", False, "no run", f"results/{EXPERIMENT}/<run>/result.json")
        return
    config = yaml.safe_load((REPO / f"experiments/{EXPERIMENT}.yaml").read_text())
    out = record["result"]
    gate(UNIT, "clean tree, registered config", not record["git"]["dirty"] and record["config"] == config,
         f"commit {record['git']['commit'][:7]}, dirty {record['git']['dirty']}", "clean commit, config = yaml")
    des = out["design"]
    shas = {str(p["seed"]): p["routing_sha"] for p in out["prepared"]}
    rows = out["matrices"]
    search = [r for r in out["search"] if "class" in r]
    lps = [r for r in rows + search if ran(r["lp"])]
    lp_routes = all(r["lp"].get("routing_sha") == SOURCE_SHA.get(str(r["seed"])) and r["lp"].get("verify_ok") is True
                    for r in lps)
    gate(UNIT, "design and routings are P3-U8's", all(des[k] == v for k, v in DESIGN.items())
         and des["routing_sha"] == SOURCE_SHA and shas == SOURCE_SHA and all(p["verify_ok"] for p in out["prepared"])
         and lp_routes,
         f"n {des['n']} d {des['d']} p {des['p']} h {des['h']}, routings {sorted(shas.values())}, "
         f"{len(lps)} LPs on their seed's routing {lp_routes}", "n 4176 d 96 p 96 h 4, source routing hashes")
    keys = sorted((r["seed"], r["index"]) for r in rows)
    prepared = all(matrix_sha(r["prepared"]["sigma"], des) == r["prepared"]["traffic_sha"] for r in rows)
    same = prepared and all(on_matrix(r, r["prepared"]["traffic_sha"]) for r in rows) and \
        all((r["lp"]["seed"], r["lp"]["index"], r["lp"]["kind"]) == (r["seed"], r["index"], "counting")
            for r in rows if ran(r["lp"]))
    gate(UNIT, "nine registered counting matrices", keys == [(s, k) for s in (1, 2, 3) for k in range(3)] and same,
         f"{len(rows)} matrices, permutations hash to their matrices {prepared}, LP and certificate on them {same}",
         "seeds 1-3 x draws 0-2, same matrices")
    tol = config["pass_tolerance"]
    classes = [expected_class(r, tol) for r in rows]
    gate(UNIT, "classes follow the registered rule", classes == [r["class"] for r in rows],
         ", ".join(f"{r['seed']}.{r['index']} {c}" for r, c in zip(rows, classes)), "section 4 rule")
    gate(UNIT, "verdict follows the classes", out["verdict"] == expected_verdict(classes), out["verdict"],
         expected_verdict(classes))
    searched = all(on_matrix(r, matrix_sha(r["sigma"], des)) for r in search)
    gate(UNIT, "search LPs follow the same rule",
         all(expected_class(r, tol) == r["class"] for r in search) and searched,
         (", ".join(f"{r['seed']}.{r['round']} {r['source']} {r['class']}" for r in search) or "none")
         + f"; LP and certificate on the recorded permutation {searched}",
         "section 4 rule, outside the registered verdict")
    solved = rows + search
    bounds = [b for r in solved for b in (r["certificate"], r["adversary"]) if b] + \
        [r["proposal"] for r in out["search"] if r.get("proposal") and "num" in r["proposal"]]
    exact_ok = all(exact(b) for b in bounds)
    split = [r for r in solved if r["certificate"] and r["lp"] and r["lp"].get("r_split") is not None]
    margin = Fraction(1_000_000_001, 1_000_000_000)  # the realized load is a float sum
    weak = all(Fraction(r["certificate"]["num"], r["certificate"]["den"]) <= Fraction(r["lp"]["r_split"]) * margin
               for r in split)
    adv = all(r["adversary"]["num"] * r["certificate"]["den"] >= r["certificate"]["num"] * r["adversary"]["den"]
              for r in solved if r["adversary"] and r["certificate"])
    gate(UNIT, "certificates below realized splits", exact_ok and weak and adv,
         f"{len(bounds)} bounds with r_lb = num/den {exact_ok}, {len(split)} pairs, adversary never below its "
         f"matrix {adv}", "r_lb = num/den <= r_split (weak duality)")
    claims = [r for r in solved if above(r["certificate"], "0") or above(r["adversary"], "0")]
    proposals = [r["proposal"] for r in out["search"] if r.get("proposal") and above(r["proposal"], "0")]
    gate(UNIT, "claims above line rate carry lengths",
         all(r.get("lengths") for r in claims) and all(p.get("lengths") for p in proposals),
         f"{len(claims)} LP claims, {len(proposals)} proposals", "lengths stored for scripts/p3u12_verify_certificates.py")
    not_run = [r for r in rows if r["class"] == "not_run"]
    gate(UNIT, "early stops explained", (not not_run) or bool(out["early_stop"]),
         f"{len(not_run)} not run, reasons {out['early_stop']}", "a reason for every stop")
    summary = out["summary"]
    notes.append(f"P3-U12 verdict {out['verdict']} {summary['classes']}; r_feasible {summary['r_feasible']}, "
                 f"r_lb {summary['r_lb']}; secondary {out['secondary']}")
    if summary["r_lb"]:
        notes.append(f"P3-U12 counterexample proven: {out['counterexample_proven']}")
