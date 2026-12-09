"""P3-U7 check 5: how good are the PDLP solutions behind P3-U1's 1:1 verdicts (review M3)?

On a P3-U1 design (`design`, as in p_scan) for every p, graph seed and switch permutation (P3-U1's LP: the
same graph, routing, matrix and options), solve the LP twice per solver in `solvers`: once through
oversub.lp_split, which gives r, r_feasible and the split, and once here with the same HiGHS options to read
the column values and row duals that oversub does not return. The two solves must give the same lambda.

From the column values x (A the LP matrix of oversub._lp_matrix, lambda the first column):
  conservation residual: the largest |A x| over the equality rows (flow conservation and spray sums) divided
    by the largest pair demand, so 1e-4 means a ten-thousandth of a switch's NIC capacity is unaccounted;
  capacity violation: the largest arc utilization minus 1, what r_feasible scales away;
  r_split: split_load of the LP's own per-hop split, the exact load of a routing that realizes the split,
    so the optimum r is at most r_split.
From the row duals y, a repaired dual certificate. For max lambda s.t. A_eq x = 0, A_cap x <= u, x >= 0, any y
with y_cap >= 0 and A^T y >= e_lambda bounds lambda by u . y_cap. Negative capacity duals are clipped to 0;
every flow column has a single +1 in its arc's capacity row, so raising y_cap on that arc by the column's
largest shortfall makes every flow column feasible; the lambda column touches only equality rows, so y is
then divided by (A^T y)_lambda. r_lb = 1 / (u . y_cap) is a lower bound on the optimum r, and
[r_lb, r_split] holds it whatever the solver's tolerance.
"""

import multiprocessing
import os
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace

import highspy
import numpy as np

from rnglab import aifabric, oversub
from rnglab.experiments import nonblocking_search as ns
from rnglab.spraypoint import SpraypointConfig, build


def run(config: dict, log) -> dict:
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(var, "1")
    design = config["design"]
    case = ns.Case("lp_quality", design["placement"], design["gpus"], design["ports"], (design["h"],), {})
    cand = ns.candidate(case, design["tors"])
    if isinstance(cand, str):
        raise ValueError(f"no RNG with {design['tors']} ToRs: {cand}")
    specs = [ns._cand_fields(cand) | {"p": p, "h": design["h"], "seed": s, "matrix": m, "solver": name}
             for name in config["solvers"] for p in config["p"] for s in config["seeds"]
             for m in range(config.get("matrices", 1))]
    context = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(config.get("workers", 1), mp_context=context) as pool:
        records = list(pool.map(_job, specs, [config["solvers"][s["solver"]] for s in specs]))
    for r in records:
        log.info("%s p=%d seed %d matrix %d: r %.7f r_feasible %.7f r_split %.7f r_lb %.7f (width %.1e), conservation "
                 "%.1e, capacity +%.1e, replica lambda diff %.1e, HiGHS objective error %.1e, %s, %.0f s", r["solver"],
                 r["p"], r["seed"], r["matrix"], r["r"], r["r_feasible"], r["r_split"], r["r_lb"], r["width"],
                 r["conservation_residual"], r["capacity_violation"], r["replica_lambda_diff"],
                 r["highs"]["primal_dual_objective_error"], r["status"], r["solve_s"])
    return {"candidate": ns._cand_fields(cand), "records": records}


def certificate(topo, routing, traffic, options: dict) -> dict:
    """Residuals of the solution oversub.lp_split returns and the repaired dual bound (module docstring)."""
    result, split = oversub.lp_split(topo, routing, traffic, **options)
    r_split = oversub.split_load(topo, routing, traffic, split).r
    c = oversub._Commodities(topo, routing, traffic)
    matrix, row_upper, var_arc, _, _ = oversub._lp_matrix(topo, c)
    x, y, info, status, solve_s = _solve(matrix, row_upper, options)
    lam = float(x[0])
    activity = matrix @ x
    equality = row_upper == 0
    cap_rows = np.flatnonzero(~equality)
    demand = float(c.pair_amount.max())
    y = y.copy() if (matrix.T @ y)[0] >= 0 else -y  # HiGHS may sign a maximization's duals either way
    y[cap_rows] = np.maximum(y[cap_rows], 0)
    slack = matrix.T @ y  # A^T y; the target is >= 0 on flow columns and >= 1 on lambda
    shortfall = np.maximum(-slack[1:], 0)
    raise_by = np.zeros(cap_rows.size)
    np.maximum.at(raise_by, var_arc, shortfall)  # capacity rows follow the arcs in order
    y[cap_rows] += raise_by
    scale = float((matrix.T @ y)[0])
    bound = float(row_upper[cap_rows] @ y[cap_rows]) / scale if scale > 0 else float("inf")
    r_lb = 1 / bound if scale > 0 else 0.0
    return {"r": result.r, "r_feasible": result.r_feasible, "status": result.status, "r_split": r_split, "r_lb": r_lb,
            "width": r_split / r_lb - 1 if r_lb > 0 else float("inf"),
            "replica_lambda_diff": abs(lam - result.lam), "replica_status": status,
            "conservation_residual": float(np.abs(activity[equality]).max() / demand),
            "capacity_violation": float((activity[cap_rows] - row_upper[cap_rows]).max()),
            "min_column": float(x.min()), "dual_scale": scale, "dual_raise_max": float(raise_by.max()),
            "dual_raise_sum": float(raise_by.sum()), "highs": info, "solve_s": solve_s,
            "columns": int(matrix.shape[1]), "rows": int(matrix.shape[0])}


def _solve(matrix, row_upper, options: dict):
    """oversub._solve's HiGHS setup, returning column values, row duals and HiGHS's own quality figures."""
    model = highspy.HighsLp()
    model.num_col_, model.num_row_ = matrix.shape[1], matrix.shape[0]
    model.col_cost_ = np.eye(1, matrix.shape[1]).ravel()
    model.col_lower_ = np.zeros(matrix.shape[1])
    model.col_upper_ = np.full(matrix.shape[1], highspy.kHighsInf)
    model.row_lower_ = np.where(row_upper == 0, 0.0, -highspy.kHighsInf)
    model.row_upper_ = row_upper
    model.sense_ = highspy.ObjSense.kMaximize
    model.a_matrix_.format_ = highspy.MatrixFormat.kColwise
    model.a_matrix_.start_ = matrix.indptr
    model.a_matrix_.index_ = matrix.indices
    model.a_matrix_.value_ = matrix.data
    h = highspy.Highs()
    h.setOptionValue("output_flag", False)
    h.setOptionValue("solver", options.get("solver", "ipm"))
    h.setOptionValue("threads", options.get("threads", 1))
    h.setOptionValue("time_limit", options.get("time_limit", float("inf")))
    for option in ("kkt_tolerance", "ipm_optimality_tolerance", "pdlp_optimality_tolerance"):
        h.setOptionValue(option, options.get("tolerance", 1e-7))
    if options.get("solver", "ipm") == "ipm":
        h.setOptionValue("run_crossover", "off")
    h.passModel(model)
    t0 = time.perf_counter()
    h.run()
    solve_s = time.perf_counter() - t0
    solution = h.getSolution()
    i = h.getInfo()
    info = {k: float(getattr(i, k)) for k in ("objective_function_value", "primal_dual_objective_error",
                                              "max_primal_infeasibility", "max_dual_infeasibility",
                                              "max_relative_primal_residual_error", "max_relative_dual_residual_error")}
    info["iterations"] = int(i.pdlp_iteration_count + i.ipm_iteration_count)
    return (np.asarray(solution.col_value), np.asarray(solution.row_dual), info,
            h.modelStatusToString(h.getModelStatus()), solve_s)


def _job(spec: dict, options: dict) -> dict:
    cand = ns.Candidate(spec["n"], spec["d"], spec["c_lo"], spec["c_hi"], spec["count_hi"])
    topo = replace(aifabric.regular(cand.n, cand.d, spec["seed"]), capacity=ns._frozen(cand.capacity(), np.float64))
    routing = build(topo, SpraypointConfig(p=spec["p"], h=spec["h"], seed=spec["seed"]))
    tr = ns.switch_permutation(cand.capacity(), ns.traffic_seed(spec["seed"], spec["matrix"]))
    return {**spec, **certificate(topo, routing, tr, options)}
