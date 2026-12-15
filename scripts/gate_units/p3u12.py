"""P3-U12 gates: adversarial full-rate permutations on the P3-U8 131,072-GPU all-rail RNG.

The rules were fixed in phase3/notes/u12.md sections 4-5 before the run. Run first:
    uv run --frozen rnglab run experiments/p3u12-adversarial-131072.yaml
    uv run --frozen python scripts/p3u12_verify_certificates.py   (independent recheck of the stored proofs)

The gates check the record, not the design: a clean-tree run of the registered config on the source run's
design and routings; the nine registered matrices, each LP on the matrix it was prepared for; every class
recomputed from the recorded numbers by the registered rule (exact rational test for certificates) and the
verdict from the classes; the secondary search LPs classified by the same rule; no certificate above a realized
split (weak duality); every claim above line rate carrying its lengths; early stops explained. The verdict and
the secondary search go to the notes.
"""

from fractions import Fraction
from pathlib import Path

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
    gate(UNIT, "design and routings are P3-U8's", all(des[k] == v for k, v in DESIGN.items())
         and des["routing_sha"] == SOURCE_SHA and shas == SOURCE_SHA and all(p["verify_ok"] for p in out["prepared"]),
         f"n {des['n']} d {des['d']} p {des['p']} h {des['h']}, routings {sorted(shas.values())}",
         "n 4176 d 96 p 96 h 4, source routing hashes")
    rows = out["matrices"]
    keys = sorted((r["seed"], r["index"]) for r in rows)
    same = all(r["lp"] is None or r["lp"].get("traffic_sha") in (None, r["prepared"]["traffic_sha"]) for r in rows)
    gate(UNIT, "nine registered counting matrices", keys == [(s, k) for s in (1, 2, 3) for k in range(3)] and same,
         f"{len(rows)} matrices, LP matrix = prepared {same}", "seeds 1-3 x draws 0-2, same matrices")
    tol = config["pass_tolerance"]
    classes = [expected_class(r, tol) for r in rows]
    gate(UNIT, "classes follow the registered rule", classes == [r["class"] for r in rows],
         ", ".join(f"{r['seed']}.{r['index']} {c}" for r, c in zip(rows, classes)), "section 4 rule")
    gate(UNIT, "verdict follows the classes", out["verdict"] == expected_verdict(classes), out["verdict"],
         expected_verdict(classes))
    search = [r for r in out["search"] if "class" in r]
    gate(UNIT, "search LPs follow the same rule", all(expected_class(r, tol) == r["class"] for r in search),
         ", ".join(f"{r['seed']}.{r['round']} {r['source']} {r['class']}" for r in search) or "none",
         "section 4 rule, outside the registered verdict")
    solved = rows + search
    split = [r for r in solved if r["certificate"] and r["lp"] and r["lp"].get("r_split") is not None]
    weak = all(r["certificate"]["r_lb"] <= r["lp"]["r_split"] * (1 + 1e-9) for r in split)
    adv = all(r["adversary"]["num"] * r["certificate"]["den"] >= r["certificate"]["num"] * r["adversary"]["den"]
              for r in solved if r["adversary"] and r["certificate"])
    gate(UNIT, "certificates below realized splits", weak and adv,
         f"{len(split)} pairs, adversary never below its matrix {adv}", "r_lb <= r_split (weak duality)")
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
