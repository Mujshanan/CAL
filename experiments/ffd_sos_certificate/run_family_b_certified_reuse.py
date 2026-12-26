"""Registered three-state certified-reuse experiment for Family B.

Partition and query design are fixed before evaluation. Engineering limits,
clause identifiers/versions, and acceptance thresholds are mandatory inputs;
the script never invents code limits or performance criteria.
"""
from __future__ import annotations

import argparse
import json
import math
import signal
import time
from contextlib import contextmanager
from pathlib import Path

import numpy as np
from sksparse.cholmod import cho_factor

from family_b import C, PropF
from audit_family_b_atlas import _sparse_element_matrix
from family_b_cell_intervals import certify_family_b_cell, decide_cell_query


PARTITION = (4, 4)
MESHES = ((40, 4), (80, 8), (160, 16))
NON_COVERED = [
    "global code provisions beyond the two converted constraints",
    "contact and slip",
    "load-geometry coupling",
    "non-rigid connections unless represented by declared stiffness",
    "continuum-mesh error and other geometry families",
]


class WallClockTimeout(TimeoutError):
    """A bounded experiment stage exceeded its registered wall-clock budget."""


@contextmanager
def wall_clock_timeout(seconds):
    """Interrupt a single blocking stage on the Linux CI runner."""
    if seconds <= 0:
        raise WallClockTimeout("no wall-clock budget remains")
    if not hasattr(signal, "setitimer"):
        raise RuntimeError("hard stage timeouts require POSIX setitimer support")
    started = time.monotonic()
    previous_handler = signal.getsignal(signal.SIGALRM)
    previous_timer = signal.getitimer(signal.ITIMER_REAL)

    def expire(_signum, _frame):
        raise WallClockTimeout(f"stage exceeded {seconds:.3f}s timeout")

    signal.signal(signal.SIGALRM, expire)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous_handler)
        if previous_timer[0] > 0:
            remaining = max(0.0, previous_timer[0]-(time.monotonic()-started))
            if remaining > 0:
                signal.setitimer(signal.ITIMER_REAL, remaining, previous_timer[1])


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def cell_box(i, j):
    nx, ny = PARTITION
    return (
        (-1 + 2*i/nx, -1 + 2*(i+1)/nx),
        (-1 + 2*j/ny, -1 + 2*(j+1)/ny),
    )


def cell_index(z):
    def one(x):
        return min(max(int(math.floor((x+1)*2)), 0), 3)
    return one(z[0]), one(z[1])


def solve_full_fem(model, z):
    start = time.perf_counter()
    K = _sparse_element_matrix(model, z, "elastic")
    K = (0.5*(K+K.T)).tocsc()
    factor = cho_factor(K, lower=True)
    u = np.asarray(factor.solve(np.asarray(model.P, dtype=float)))
    elapsed = time.perf_counter()-start
    compliance = float(model.P @ u)
    load_index = 2*(model.NX*(C.NY+1)+C.NY//2)+1-2*(C.NY+1)
    displacement = float(u[load_index])
    if not np.isfinite(compliance) or compliance <= 0 or not np.isfinite(displacement):
        raise ArithmeticError("full FEM ground-truth solve returned invalid response")
    return {"compliance": compliance, "displacement": displacement,
            "solve_seconds": elapsed}


def grid_points(n):
    xs = np.linspace(-1.0, 1.0, n)
    return [(float(x), float(y)) for x in xs for y in xs]


def select_queries(pool, cmax, dmax):
    uniform = grid_points(9)
    uniform_set = set(uniform)
    candidates = [z for z in grid_points(17) if z not in uniform_set]
    cscale = max(abs(cmax), 1e-30)
    dscale = max(abs(dmax), 1e-30)
    by_c = sorted(candidates, key=lambda z: (
        abs(pool[z]["compliance"]-cmax)/cscale, z
    ))
    selected_c = by_c[:4]
    used = set(selected_c)
    remaining = [z for z in candidates if z not in used]
    by_d = sorted(remaining, key=lambda z: (
        abs(abs(pool[z]["displacement"])-dmax)/dscale, z
    ))
    selected_d = by_d[:4]
    return uniform, selected_c, selected_d


def run(args):
    output = Path(args.output)
    proof_dir = Path(args.proof_dir) if args.proof_dir else output.parent/"family_b_cell_proofs"
    deadline = time.monotonic()+args.timeout_seconds
    report = {
        "experiment": "Family B certified bounded reuse",
        "status": "IN_PROGRESS",
        "registered_partition": {"shape": list(PARTITION), "cell_count": 16,
                                 "rule": "fixed 4x4 partition; no adaptive refinement"},
        "geometry": "camber+thick",
        "normalized_box": [[-1, 1], [-1, 1]],
        "physical_scaling": {"mu0": "1.5*z0", "mu1": "0.3*z1"},
        "load": "fixed unit downward load at middle node of right edge",
        "boundary_conditions": "full left clamp",
        "displacement_point": "vertical displacement at the loaded right-edge node",
        "constraints": {
            "compliance": {"clause": args.compliance_clause,
                           "version": args.compliance_version,
                           "limit": args.compliance_limit},
            "displacement": {"clause": args.displacement_clause,
                             "version": args.displacement_version,
                             "limit": args.displacement_limit},
        },
        "non_covered_clauses": NON_COVERED,
        "acceptance_thresholds": {
            "minimum_decision_rate": args.minimum_decision_rate,
            "minimum_speedup": args.minimum_speedup,
            "false_certified_decisions": 0,
        },
        "meshes": {},
    }
    main_cells = None
    main_certification_seconds = 0.0

    for nx, ny in MESHES:
        mesh = f"{nx}x{ny}"
        C.NY = ny
        model = PropF(nx, (1.5, 0.3), "camber+thick")
        mesh_record = {
            "mesh": mesh, "free_dofs": len(model.FREE),
            "partition_cell_count": 16, "cells": {},
            "certification_seconds": 0.0,
            "status": "IN_PROGRESS",
        }
        report["meshes"][mesh] = mesh_record
        for i in range(4):
            for j in range(4):
                key = f"{i},{j}"
                if time.monotonic() >= deadline:
                    mesh_record["cells"][key] = {
                        "status": "ABSTAIN_TIMEOUT",
                        "reason": "registered wall-clock budget exhausted between cells",
                    }
                    continue
                start = time.perf_counter()
                try:
                    remaining = deadline-time.monotonic()
                    with wall_clock_timeout(min(args.cell_timeout_seconds, remaining)):
                        cert = certify_family_b_cell(
                            model, cell_box(i,j), dps=60, inverse_digits=14,
                            include_proof_matrices=False, max_free_dofs=2000,
                            proof_dir=proof_dir/mesh, proof_name=f"cell_{i}_{j}",
                        )
                except WallClockTimeout as exc:
                    cert = {"status":"ABSTAIN_TIMEOUT", "reason":str(exc)}
                except Exception as exc:
                    cert = {"status": "ABSTAIN_CERTIFICATION_EXCEPTION",
                            "reason": f"{type(exc).__name__}: {exc}"}
                elapsed = time.perf_counter()-start
                cert["certification_seconds"] = elapsed
                mesh_record["cells"][key] = cert
                mesh_record["certification_seconds"] += elapsed
                if mesh == "80x8":
                    main_certification_seconds += elapsed
                write_json(output, report)
        certified = [c for c in mesh_record["cells"].values()
                     if c.get("status") == "CERTIFIED"]
        mesh_record["certified_cell_count"] = len(certified)
        mesh_record["eta_by_cell"] = {
            k: v.get("eta") for k,v in mesh_record["cells"].items()
        }
        def relative_width(interval):
            if interval is None:
                return None
            lo,hi=map(float,interval)
            return (hi-lo)/max(abs(0.5*(hi+lo)),1e-300)
        mesh_record["relative_interval_width_by_cell"] = {
            k: {
                "compliance": relative_width(v.get("compliance_interval")),
                "displacement": relative_width(v.get("displacement_interval")),
            } for k,v in mesh_record["cells"].items()
        }
        has_timeout = any(
            c.get("status") == "ABSTAIN_TIMEOUT"
            for c in mesh_record["cells"].values()
        )
        mesh_record["status"] = (
            "PARTIAL_TIMEOUT" if has_timeout else
            ("COMPLETE" if len(mesh_record["cells"]) == 16 else "PARTIAL")
        )
        write_json(output, report)
        if mesh == "80x8":
            main_cells = mesh_record["cells"]

    # Do not start query scoring if the registered certification budget
    # expired or the main-mesh cell table is incomplete.
    if (time.monotonic() >= deadline or main_cells is None or
        len(main_cells) != 16 or any(
            c.get("status") == "ABSTAIN_TIMEOUT" for c in main_cells.values()
        )):
        report["status"] = "PARTIAL_TIMEOUT"
        report["disposition"] = "ABSTAIN_TIMEOUT_BEFORE_QUERY_SCORING"
        write_json(output, report)
        return report

    # Ground-truth pool is a separate design step used only to choose
    # deliberately near-limit test points; its cost is reported separately.
    C.NY = 8
    main_model = PropF(80, (1.5, 0.3), "camber+thick")
    pool_start = time.perf_counter()
    pool = {}
    for z in grid_points(17):
        if time.monotonic() >= deadline:
            report["status"] = "PARTIAL_TIMEOUT"
            report["disposition"] = "ABSTAIN_TIMEOUT_DURING_BOUNDARY_SELECTION_POOL"
            write_json(output, report)
            return report
        try:
            remaining = deadline-time.monotonic()
            with wall_clock_timeout(min(args.fem_solve_timeout_seconds, remaining)):
                pool[z] = solve_full_fem(main_model, z)
        except WallClockTimeout as exc:
            report["status"] = "PARTIAL_TIMEOUT"
            report["boundary_selection_pool_completed"] = len(pool)
            report["disposition"] = f"ABSTAIN_TIMEOUT_DURING_BOUNDARY_SELECTION_POOL: {exc}"
            write_json(output, report)
            return report
    selection_pool_seconds = time.perf_counter()-pool_start
    uniform, near_c, near_d = select_queries(
        pool, args.compliance_limit, args.displacement_limit
    )
    query_sources = {z: "uniform_9x9" for z in uniform}
    for z in near_c:
        query_sources[z] = "near_compliance_boundary"
    for z in near_d:
        query_sources[z] = "near_displacement_boundary"
    query_points = sorted(query_sources)
    rows = []
    baseline_seconds = 0.0
    fallback_seconds = 0.0
    decision_seconds = 0.0
    false_decisions = 0
    decided = fallbacks = refused = 0
    undecided_causes = {"near_limit": 0, "abstaining_cell": 0,
                        "out_of_box": 0, "timeout": 0, "other": 0}

    for z in query_points:
        start = time.perf_counter()
        ci, cj = cell_index(z)
        cert = (main_cells or {}).get(f"{ci},{cj}", {})
        decision = decide_cell_query(
            cert, z, args.compliance_limit, args.displacement_limit
        ) if cert else {"state":"ABSTAIN","reason":"MISSING_CELL_CERTIFICATE"}
        decision_seconds += time.perf_counter()-start
        truth = pool[z]
        baseline_seconds += truth["solve_seconds"]
        actual_pass = (
            truth["compliance"] <= args.compliance_limit and
            abs(truth["displacement"]) <= args.displacement_limit
        )
        state = decision["state"]
        if state in ("CERTIFIED_PASS","CERTIFIED_FAIL"):
            decided += 1
            if (state=="CERTIFIED_PASS" and not actual_pass) or (
                state=="CERTIFIED_FAIL" and actual_pass
            ):
                false_decisions += 1
        elif state=="UNDECIDED":
            fallbacks += 1
            fallback_seconds += truth["solve_seconds"]
            undecided_causes["near_limit"] += 1
        elif state=="ABSTAIN":
            refused += 1
            reason = decision.get("reason", "")
            if reason == "ABSTAIN_TIMEOUT":
                undecided_causes["timeout"] += 1
            else:
                undecided_causes["abstaining_cell"] += 1
        elif state=="REFUSED":
            refused += 1
            undecided_causes["out_of_box"] += 1
        else:
            refused += 1
            undecided_causes["other"] += 1
        rows.append({
            "z": list(z), "test_source": query_sources[z],
            "decision": decision, "ground_truth": truth,
            "ground_truth_pass": actual_pass,
            "false_certified_decision": bool(
                (state=="CERTIFIED_PASS" and not actual_pass) or
                (state=="CERTIFIED_FAIL" and actual_pass)
            ),
        })

    method_seconds = main_certification_seconds+decision_seconds+fallback_seconds
    decision_rate = decided/len(query_points) if query_points else 0.0
    speedup = baseline_seconds/method_seconds if method_seconds>0 else 0.0
    accepted = (
        false_decisions==0 and
        decision_rate>=args.minimum_decision_rate and
        speedup>=args.minimum_speedup
    )
    report["main_run"] = {
        "mesh":"80x8", "query_count":len(query_points),
        "uniform_query_count":len(uniform),
        "near_compliance_boundary_count":len(near_c),
        "near_displacement_boundary_count":len(near_d),
        "boundary_selection_pool_count":len(pool),
        "boundary_selection_pool_seconds_excluded":selection_pool_seconds,
        "decision_rate":decision_rate, "decided_without_fallback":decided,
        "fallback_count":fallbacks, "refused_count":refused,
        "false_certified_decisions":false_decisions,
        "undecided_causes":undecided_causes,
        "certification_seconds":main_certification_seconds,
        "query_decision_seconds":decision_seconds,
        "fallback_seconds":fallback_seconds,
        "method_total_seconds":method_seconds,
        "full_fem_every_query_seconds":baseline_seconds,
        "speedup":speedup,
        "accepted":accepted,
        "query_table":rows,
    }
    report["status"] = "COMPLETE" if all(
        len(x["cells"])==16 and x["status"]!="PARTIAL_TIMEOUT"
        for x in report["meshes"].values()
    ) else "PARTIAL"
    mesh_stability_complete = all(
        report["meshes"][m].get("certified_cell_count",0)==16
        for m in report["meshes"]
    )
    report["main_run"]["main_mesh_acceptance"] = accepted
    report["main_run"]["mesh_stability_complete"] = mesh_stability_complete
    report["main_run"]["ground_truth_level"] = "floating-point FEM scoring only"
    report["disposition"] = (
        "CLAIM_SUPPORTED_ON_MAIN_MESH_WITH_MESH_STABILITY_COMPLETE"
        if accepted and mesh_stability_complete else
        ("MAIN_MESH_CLAIM_SUPPORTED_BUT_MESH_STABILITY_INCOMPLETE"
         if accepted else "CLAIM_NOT_SUPPORTED_BY_THIS_RUN")
    )
    write_json(output,report)
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",required=True)
    parser.add_argument("--proof-dir",default=None)
    parser.add_argument("--compliance-limit",type=float,required=True)
    parser.add_argument("--displacement-limit",type=float,required=True)
    parser.add_argument("--compliance-clause",required=True)
    parser.add_argument("--compliance-version",required=True)
    parser.add_argument("--displacement-clause",required=True)
    parser.add_argument("--displacement-version",required=True)
    parser.add_argument("--minimum-decision-rate",type=float,required=True)
    parser.add_argument("--minimum-speedup",type=float,required=True)
    parser.add_argument("--timeout-seconds",type=int,default=2400)
    parser.add_argument("--cell-timeout-seconds",type=float,default=180.0)
    parser.add_argument("--fem-solve-timeout-seconds",type=float,default=30.0)
    args=parser.parse_args()
    if not 0<=args.minimum_decision_rate<=1:
        parser.error("--minimum-decision-rate must lie in [0,1]")
    if (args.minimum_speedup<=0 or args.timeout_seconds<1 or
        args.cell_timeout_seconds<=0 or args.fem_solve_timeout_seconds<=0):
        parser.error("speedup and all timeout values must be positive")
    if args.compliance_limit<0 or args.displacement_limit<0:
        parser.error("engineering limits must be nonnegative")
    for name in ("compliance_clause","compliance_version",
                 "displacement_clause","displacement_version"):
        if not getattr(args,name).strip():
            parser.error(f"--{name.replace('_','-')} must be nonempty")
    report=run(args)
    print(json.dumps({
        "status":report["status"],
        "disposition":report.get("disposition"),
        "main_run":{k:report["main_run"].get(k) for k in (
            "decision_rate","false_certified_decisions","speedup","accepted"
        )},
    },indent=2))


if __name__=="__main__":
    main()
