from experiments.ffd_bivariate_sdp.benchmark import build_benchmark


def _artifact(decision, minimum, certificate_type="primal"):
    verified = decision != "INCONCLUSIVE"
    exact = {
        "verified": verified,
        "gram_psd": [True, True, True] if verified else [False, False, False],
        "residual_is_zero": verified,
        "psd_pivots": [["1/2"], ["1/3"], ["1/4"]] if verified else [],
    }
    return {
        "decision": decision,
        "min_b_ij": minimum,
        "grid_det_min": "1/10",
        "wall_time_sec": 0.5,
        "solver_status": (
            "primal=VERIFIED_PRIMAL;dual=INCONCLUSIVE"
            if certificate_type == "primal" and verified
            else "primal=INCONCLUSIVE;dual=INCONCLUSIVE"
        ),
        "sampling_provenance": {"regime": "near_identity", "sigma": "1/10"},
        "certificate": {
            "type": certificate_type if verified else "none",
            "exact_verification": exact if verified else {},
        },
        "solver": {
            "primal": {
                "status": "VERIFIED_PRIMAL" if verified and certificate_type == "primal" else "INCONCLUSIVE",
                "attempts": [{
                    "solver_time_sec": 0.1,
                    "rationalization_details": {
                        "psd_failure_pivots": {"Q0": "-1/1000"}
                    },
                }],
            },
            "dual": {"status": "INCONCLUSIVE", "attempts": [{"solver_time_sec": 0.2}]},
        },
    }


def test_stage3_benchmark_requires_exact_gate_and_counts_inconclusive_separately():
    summary = {
        "spec_version": "ffd-b-2x2-sdp-v2",
        "cone_tag": "qm",
        "benchmark_eligible": True,
        "benchmark_gate_reason": "verified separation witness found",
    }
    artifacts = [
        ("sep.json", _artifact("SEP_SOS_OVER_BERNSTEIN", "-1/2")),
        ("null.json", _artifact("NO_SEPARATION_FOUND", "1/10")),
        ("unknown.json", _artifact("INCONCLUSIVE", "-1/20")),
    ]
    result = build_benchmark(summary, artifacts)
    assert result["benchmark_status"] == "COMPLETED"
    assert result["decision_counts"] == {
        "SEP_SOS_OVER_BERNSTEIN": 1,
        "NO_SEPARATION_FOUND": 1,
        "INCONCLUSIVE": 1,
    }
    assert result["overall"]["rationalization_success"]["primal"]["verified"] == 2
    assert result["overall"]["separation_frequency"]["INCONCLUSIVE"]["count"] == 1
    assert result["overall"]["margin_distributions"]["bernstein_min_coefficient"]["min"] == "-1/2"


def test_stage3_benchmark_is_blocked_without_gate():
    result = build_benchmark(
        {
            "spec_version": "ffd-b-2x2-sdp-v2",
            "cone_tag": "qm",
            "benchmark_eligible": False,
            "benchmark_gate_reason": "inconclusive samples remain",
        },
        [],
    )
    assert result["benchmark_status"] == "BLOCKED"


def test_stage3_benchmark_rejects_unverified_separation_claim():
    summary = {
        "benchmark_eligible": True,
        "benchmark_gate_reason": "verified separation witness found",
    }
    invalid = _artifact("SEP_SOS_OVER_BERNSTEIN", "-1/2")
    invalid["certificate"]["exact_verification"]["verified"] = False
    try:
        build_benchmark(summary, [("bad.json", invalid)])
    except ValueError as exc:
        assert "invalid SEP_SOS_OVER_BERNSTEIN" in str(exc)
    else:
        raise AssertionError("unverified separation claim was accepted")
