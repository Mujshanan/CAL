import copy
import unittest

from cal_contract import analytical_reference, build_evidence, verify_evidence
from reference_harness import generate_cases, sha256, solve_truss\nfrom train_surrogate import generate_dataset


MODEL_HASH = "a" * 64
RUN_ID = "run-004-test"


def valid_case():
    return {
        "case_id": "cal004-valid-001",
        "L": 6.0, "H": 4.0, "A": 0.005, "E": 200e9,
        "Fx": 0.0, "Fy": -10_000.0,
    }


def make_valid_evidence(case=None):
    case = case or valid_case()
    return build_evidence(
        case=case,
        run_id=RUN_ID,
        model_artifact_sha256=MODEL_HASH,
        prediction=[0.0, -0.05, -0.03, -0.03, 0.01],
    )


class CALContractTests(unittest.TestCase):
    def verify(self, case, evidence):
        return verify_evidence(
            case=case,
            evidence=evidence,
            expected_run_id=RUN_ID,
            expected_model_artifact_sha256=MODEL_HASH,
        )

    def test_independent_reduced_solution_matches_direct_stiffness(self):
        for case in generate_cases():
            primary = solve_truss(case)
            independent = analytical_reference(case)
            self.assertAlmostEqual(primary["apex_displacement_x"],
                                   independent["apex_displacement_x"], places=11)
            self.assertAlmostEqual(primary["apex_displacement_y"],
                                   independent["apex_displacement_y"], places=11)
            for a, b in zip(primary["member_axial_forces"],
                            independent["member_axial_forces"]):
                self.assertAlmostEqual(a, b, places=6)

    def test_independent_reduced_solution_matches_randomized_domain(self):
        rows = generate_dataset(count=120, seed=4404)
        for row in rows:
            case = row["case"]
            primary = solve_truss(case)
            independent = analytical_reference(case)
            self.assertAlmostEqual(primary["apex_displacement_x"],
                                   independent["apex_displacement_x"], places=10)
            self.assertAlmostEqual(primary["apex_displacement_y"],
                                   independent["apex_displacement_y"], places=10)
            for a, b in zip(primary["member_axial_forces"],
                            independent["member_axial_forces"]):
                self.assertAlmostEqual(a, b, places=5)

    def test_nan_reference_payload_abstains_without_crashing(self):
        case = valid_case()
        evidence = make_valid_evidence(case)
        evidence["reference_result"]["apex_displacement_y"] = float("nan")
        self.assertEqual(self.verify(case, evidence)["verdict"], "ABSTAIN")

    def test_complete_in_domain_evidence_passes(self):
        case = valid_case()
        self.assertEqual(self.verify(case, make_valid_evidence(case))["verdict"], "PASS")

    def test_missing_evidence_abstains(self):
        self.assertEqual(self.verify(valid_case(), None)["verdict"], "ABSTAIN")

    def test_cross_run_and_stale_model_evidence_abstain(self):
        case = valid_case()
        evidence = make_valid_evidence(case)
        evidence["run_id"] = "different-run"
        self.assertEqual(self.verify(case, evidence)["verdict"], "ABSTAIN")
        evidence = make_valid_evidence(case)
        evidence["model_artifact_sha256"] = "b" * 64
        self.assertEqual(self.verify(case, evidence)["verdict"], "ABSTAIN")

    def test_prediction_tampering_or_nonfinite_prediction_abstains(self):
        case = valid_case()
        evidence = make_valid_evidence(case)
        evidence["prediction"][0] += 1.0
        self.assertEqual(self.verify(case, evidence)["verdict"], "ABSTAIN")
        evidence = make_valid_evidence(case)
        evidence["prediction"][0] = float("nan")
        self.assertEqual(self.verify(case, evidence)["verdict"], "ABSTAIN")

    def test_out_of_domain_case_abstains(self):
        case = dict(valid_case(), H=5.0)
        self.assertEqual(self.verify(case, make_valid_evidence(case))["verdict"], "ABSTAIN")

    def test_reference_result_tampering_fails_even_with_rehashed_payload(self):
        case = valid_case()
        evidence = make_valid_evidence(case)
        evidence["reference_result"]["apex_displacement_y"] += 0.1
        evidence["reference_result_sha256"] = sha256(evidence["reference_result"])
        self.assertEqual(self.verify(case, evidence)["verdict"], "FAIL")

    def test_forged_check_verdict_fails(self):
        case = dict(valid_case(), L=10.0, Fy=-200_000.0)
        evidence = make_valid_evidence(case)
        self.assertEqual(evidence["check_verdict"], "FAIL")
        evidence["check_verdict"] = "PASS"
        self.assertEqual(self.verify(case, evidence)["verdict"], "FAIL")

    def test_exact_response_envelope_failure_is_not_passed(self):
        case = dict(valid_case(), Fy=-200_000.0)
        evidence = make_valid_evidence(case)
        self.assertEqual(self.verify(case, evidence)["verdict"], "FAIL")


if __name__ == "__main__":
    unittest.main()
