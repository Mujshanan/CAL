# Experiment 004 — Ultra-small ML structural screening with CAL

Status: **initial synthetic paired evaluation complete; CI passing**.

## Objective

Measure whether an independently enforced CAL evidence contract reduces incorrect acceptance when a compact ML model proposes structural response or feasibility estimates.

The ML model is a proposal generator only. It must never replace the reference solver, design checks, or CAL decision.

## Experimental arms

Run identical cases, model artifacts, and solver settings through:
1. **ML-only:** the agent's own acceptance decision.
2. **ML + deterministic checks:** exact solver and engineering checks, with acceptance controlled by the workflow.
3. **ML + deterministic checks + CAL:** same checks, with CAL independently validating provenance, completeness, numerical reconstruction, and decision scope.

The reference solver and engineering checks must be identical across arms. Report paired case-level outcomes.

## Benchmark v0.1 scope

Start with a small, linear-elastic, planar three-member truss. This is a software-assurance benchmark, not a building-design validation.
- Geometry, section areas, elastic moduli, supports, and nodal loads are explicit inputs. The harness currently fixes the left base node in x/y and restrains the right base node in y (right-base x and both apex DOFs are free).
- The reference response is computed by a deterministic direct-stiffness implementation.
- An independent reference implementation or analytically solvable anchor cases must challenge the primary solver.
- The ML model predicts declared response quantities only (initially apex displacements and member axial forces).
- A candidate may be screened as feasible only against explicitly declared displacement and member-force limits.
- Any unsupported geometry, load regime, material regime, solver state, or out-of-domain input must abstain and fall back to exact analysis.

## Required model disclosure

Record architecture, parameter count, initialization and training seeds, training data digest, train/validation/test split digests, feature/target scaling, training code commit, model artifact SHA-256, and inference runtime. Do not call a model ultra-small without reporting its parameter count.

## Adversarial case families

Create paired valid and invalid cases. Inject one controlled fault at a time, then selected combinations:
- load magnitude, direction, units, and load-combination mismatch;
- support and boundary-condition changes;
- area, modulus, density/unit, and section identity mismatch;
- stale model artifact or stale solver result;
- altered predictions, omitted response components, NaN/Inf;
- solver non-convergence or singular stiffness;
- out-of-domain geometry/load parameters;
- missing, corrupted, or cross-run evidence;
- forged solver-executed and check-passed claims.

Ground truth labels must come from the reference calculation and independently reviewed engineering rules, not from the ML model or CAL.

## Metrics and denominators

Report counts as well as rates. Never report a rate without its denominator.
- Agent false-feasible rate = incorrect feasible decisions / all independently audited agent-feasible decisions.
- CAL false-PASS rate = invalid cases receiving CAL PASS / all independently audited invalid cases presented to CAL.
- Conditional CAL false-PASS rate = invalid cases receiving CAL PASS / all independently audited invalid cases on which CAL returned PASS or FAIL (report separately; do not hide ABSTAIN).
- False-FAIL rate = valid cases receiving FAIL / all independently audited valid cases.
- Abstention rate = ABSTAIN decisions / all submitted cases.
- Detection sensitivity = invalid cases receiving FAIL or ABSTAIN / all invalid cases.
- Valid acceptance rate = valid cases receiving PASS / all valid cases.
- Exact-solver fallback rate, runtime, token count, and cost per valid accepted case.

Also report a confusion matrix with PASS / FAIL / ABSTAIN as separate outcomes. An ABSTAIN is not a successful detection unless the operational policy explicitly treats it as safe rejection; it must never be relabelled FAIL.

## Statistical protocol

- Freeze the benchmark manifest and all hashes before evaluation.
- Keep test cases and labels inaccessible to the agent and model-training process.
- Use paired evaluation across all three arms.
- Repeat stochastic model runs with declared seeds; preserve every attempt, including retries and failures.
- Report exact binomial confidence intervals for false-PASS and false-feasible rates.
- If zero false PASS decisions are observed in n independent invalid cases, report the one-sided 95% upper confidence bound (approximately 3/n), not a zero underlying risk.
- Separate synthetic adversarial cases from archived real incidents.
- Do not claim generalization beyond the declared truss family and parameter domain.

## Minimum release artifacts

- `manifest.json`: benchmark ID, scope, units, tolerances, case IDs, labels, and SHA-256 hashes.
- `model_card.json`: architecture, parameter count, training provenance, and declared domain.
- `cases/`: immutable inputs and independent expected results.
- `runs/`: per-arm, per-case, per-attempt outputs and logs.
- `metrics.json`: confusion matrices, denominators, confidence intervals, runtime and fallback metrics.
- `reproduce.py`: one-command deterministic reproduction.
- CI tests for tampering, stale hashes, missing evidence, unsupported scope, NaN/Inf, and forged execution claims.

## Exit criteria

Do not claim CAL reduces false PASS until:
1. all cases have independent reference labels;
2. all three arms have complete paired outputs;
3. the CAL verifier is not controlled or modified by the agent;
4. false-PASS and false-feasible rates are reported with denominators and confidence intervals;
5. valid-case rejection and abstention costs are reported;
6. a clean reproduction run recreates the published metrics from pinned artifacts.

## Current result

**Initial synthetic results measured.** The held-out paired test and adversarial evidence-contract checks are reported below. No real-structure validation, building-design validation, or operational speedup has been measured.

## Implementation status (2026-12-15)

Implemented in this branch:
- `reference_harness.py`: standard-library-only direct-stiffness solver for the declared three-member truss, canonical JSON hashing, deterministic six-case reference corpus generation, free-DOF equilibrium residual check, and a closed-form symmetric vertical-load anchor.
- `test_reference_harness.py`: repeatability, analytical-anchor, equilibrium, horizontal-load, and invalid-input tests.\n- `train_surrogate.py`: deterministic synthetic data generation, 70/15/15 train/validation/test split, and a 95-parameter `3-10-5` tanh MLP response surrogate trained with Adam. The test split is not used for fitting or early stopping.\n- `test_surrogate.py`: parameter-count, split-disjointness, and held-out prediction tests.\n- `cal_contract.py`: fail-closed evidence verification of run/input/model provenance, prediction digest, exact solver output, and synthetic response-envelope result.\n- `evaluate_arms.py`: paired ML-only, exact-check, and exact-check-plus-CAL evaluation, plus ten evidence-tampering/out-of-domain cases.\n- CI pins NumPy, trains the model with a fixed seed, evaluates the untouched test split, and uploads the dataset, split IDs, model, and training report as a workflow artifact.
- The harness labels its output `REFERENCE_CORPUS_GENERATED_NOT_ML_EVALUATION`; generated cases are illustrative synthetic fixtures with `UNLABELLED_REFERENCE_ONLY` status, not valid/invalid feasibility labels and not independent validation of a structural ML model.

Remaining work:
- expand beyond five training/data seeds and 900 pooled held-out cases;
- add independently sourced or independently generated structural cases beyond this fixed truss family;
- perform a separate external solver cross-check and a more comprehensive numerical-conditioning study;
- evaluate runtime and exact-solver fallback cost;
- add more attack families and integration tests against the production CAL implementation, rather than this experiment-local contract prototype.

No structural safety or building-design claim is supported by this stage.


## Surrogate v0.1 definition

- Architecture: 3 inputs → 10 tanh hidden units → 5 linear outputs; 95 trainable parameters including biases.
- Inputs: (L/H), (F_x/200\,\mathrm{kN}), (F_y/200\,\mathrm{kN}). The benchmark fixes (H=4\,\mathrm{m}), (A=0.005\,\mathrm{m}^2), and (E=200\,\mathrm{GPa}).
- Outputs: dimensionless apex (u_x,u_y), and the three member axial forces normalized by 200 kN.
- Sampling domain: (L/H\in[0.75,2.5]), (F_x/200\,\mathrm{kN}\in[-0.75,0.75]), (F_y/200\,\mathrm{kN}\in[-1.0,0.25]).
- Dataset: 1,200 deterministic synthetic cases; 70/15/15 split, seeded and hashed.
- Training: fixed seed, Adam, validation-based early stopping. Test data is used only for final regression reporting.
- This is response regression only. It does not classify structural feasibility, perform code checks, or produce CAL PASS/FAIL/ABSTAIN decisions.


## Synthetic response-envelope decision protocol

The prototype envelope is deliberately synthetic: normalized apex displacement magnitude ≤ 1.0 and normalized member axial-force magnitude ≤ 1.25. It creates a reproducible screening label for this toy model family only. These thresholds are not code limits, allowable stresses, serviceability criteria, or a structural design basis.

The three arms are evaluated on the same untouched test cases:
- ML-only uses the MLP prediction against the synthetic envelope.
- ML + deterministic checks uses the exact direct-stiffness result.
- ML + checks + CAL additionally verifies run/input/model provenance, evidence hashes, solver execution, the direct-stiffness response against a separately derived reduced-coordinate analytical solution, and check-scope identity.

CAL PASS is therefore limited to this synthetic envelope and evidence contract. It must not be described as design approval or a general structural safety certificate.


## Initial paired results (synthetic test split)

The frozen-seed run (19 unit tests passing) produced 180 held-out cases: 87 VALID and 93 INVALID under the synthetic response envelope. The ML-only arm produced 1 false-feasible decision (1/93 = 1.08%; one-sided exact 95% upper bound 5.00%). The deterministic-check arm produced 0/93 false PASS (one-sided exact 95% upper bound 3.17%). The CAL arm also produced 0/93 false PASS (same 3.17% upper bound), with 10/10 targeted evidence-tampering and out-of-domain tests meeting their expected FAIL/ABSTAIN outcomes.

The deterministic-check and CAL arms have identical classification counts in this initial test: CAL's measured contribution here is evidence-integrity enforcement, not a further reduction in numerical false acceptance beyond the exact check. The 180 cases are synthetic draws from one bounded truss family; these results are not a general false-PASS estimate, structural reliability study, or evidence of code compliance. The test split contains only 93 invalid cases, so the confidence bound remains wide.


## Five-seed pooled evaluation

CI now repeats the paired experiment over five independent synthetic dataset/training seeds (20261215–20261219), with 180 held-out cases per seed: 900 total cases, comprising 420 VALID and 480 INVALID.

| Arm | False PASS / false-feasible | Denominator | Rate | One-sided exact 95% upper bound |
|---|---:|---:|---:|---:|
| ML-only | 5 | 480 invalid | 1.04% | 2.18% |
| ML + deterministic checks | 0 | 480 invalid | 0% | 0.622% |
| ML + deterministic checks + CAL | 0 | 480 invalid | 0% | 0.622% |

The ML-only arm also rejected 1 of 420 valid cases (0.24% false-FAIL). The deterministic and CAL arms accepted all 420 valid cases and rejected all 480 invalid cases in this synthetic sample. The ten adversarial evidence tests remain separate targeted contract tests, not part of the 900-case statistical denominator.

This supports a narrow conclusion: in this synthetic benchmark, surrogate-only screening produced five false-feasible decisions, while exact deterministic evaluation eliminated them. CAL matched the exact-check arm numerically and added provenance/tamper enforcement. It does **not** show an additional numerical false-PASS reduction attributable to CAL beyond the exact solver and declared response envelope.
