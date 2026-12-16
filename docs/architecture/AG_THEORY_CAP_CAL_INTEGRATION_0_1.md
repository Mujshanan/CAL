# AG Theory Solver, CAP and CAL — Integration Architecture 0.1

**Status:** proposed architecture for review  
**Date:** 2026-12-16  
**Related issue:** https://github.com/Mujshanan/CAL/issues/40

## 1. Purpose

Define a reusable architecture in which mathematical and engineering solvers can operate with or without machine learning while their mathematical claims, numerical certificates and computational evidence remain independently reviewable.

The architecture separates three responsibilities:

- **AG Theory Solver** constructs mathematical problem instances, develops and executes domain-specific solution methods, and produces candidate results with domain-specific certificates.
- **CAP (Computer-Assisted Proof)** formalizes selected mathematical propositions and checks proof artifacts using a trusted proof assistant/kernel.
- **CAL (Computational Assurance Layer)** validates declared computational obligations, artifact identity, evidence integrity, verifier outcomes and scoped release dispositions.

These are cooperating subsystems, not three competing solvers.

## 2. Core mechanism: problem contract → candidate → certificate → verification

For a problem instance, define a versioned problem contract

\[
\mathcal P=(\mathcal A,\mathcal D,\mathcal C,\mathcal V),
\]

where:

- \(\mathcal A\): explicit assumptions and model hypotheses;
- \(\mathcal D\): admissible input/parameter domain;
- \(\mathcal C\): claims or properties to establish;
- \(\mathcal V\): required verification obligations and verifier identities.

A solver produces a candidate

\[
\widehat u = S(\mathcal P,\xi),
\]

where \(\xi\) may be a deterministic initial state, an algorithmic strategy, or an optional ML proposal.

A domain-specific certificate constructor produces evidence

\[
\mathcal E = C(\mathcal P,\widehat u,\text{solver trace}).
\]

A verifier evaluates the contract and evidence:

\[
\operatorname{Verify}(\mathcal P,\widehat u,\mathcal E)
\in \{\texttt{PASS},\texttt{FAIL},\texttt{ABSTAIN}\}.
\]

The certificate constructor is not itself the trust anchor. The verifier must check the declared obligations independently of the producer's success flag wherever feasible.

## 3. CAP: proof-obligation kernel

CAP owns formal mathematical claims, not numerical execution or physical model validation.

For each formalized claim, CAP should bind:

- theorem identifier and version;
- exact proposition and assumptions;
- Lean/Mathlib toolchain and dependency revisions;
- proof source revision;
- successful proof-check/build evidence;
- declared axioms, admitted theorems and trust assumptions;
- applicability conditions connecting the theorem to a certificate family.

A paper derivation, numerical test, or uncompiled Lean file is not a machine-checked proof. A checked theorem establishes only its formal statement under its assumptions; it does not establish that a particular engineering model satisfies those assumptions.

CAP may be invoked with or without ML. ML can propose conjectures, proof strategies or proof terms, but the trusted proof checker determines whether the proof artifact is accepted.

## 4. AG Theory Solver: solver and certificate construction

AG Theory Solver owns domain-specific mathematical and computational methods:

- problem and operator definitions;
- admissibility and parameter-domain checks;
- analytical and numerical solver implementations;
- residual construction;
- stability, sensitivity and error-bound calculations;
- domain-specific certificate payloads;
- reproducible benchmark execution.

The solver may use deterministic algorithms, symbolic computation, numerical methods, human-specified methods, ML proposals, or hybrids. The certificate and verification requirements do not change merely because the candidate-generation method changes.

### Illustrative residual certificate

For a well-posed operator problem \(Au=f\), a numerical candidate \(u_h\) has residual

\[
r_h=f-Au_h.
\]

Under an appropriate stability or inf-sup estimate, one may establish a bound of the form

\[
\|u-u_h\|_V \leq C_{\mathrm{stab}}\|r_h\|_{V'}.
\]

This is a schematic pattern, not a universal estimator. The function spaces, residual norm, stability constant, computable upper bounds and assumptions must be defined for each problem class. A numerically evaluated residual is not automatically a rigorous bound; validated arithmetic or a separately justified enclosure may be required.

## 5. CAL: domain-independent computational assurance

CAL must remain independent of specific PDE, Fourier, FEM or structural solver mathematics.

CAL validates the declared assurance process, including:

- versioned task and certificate schemas;
- authorization and scope;
- immutable binding of inputs, outputs, software, policies and verifier identities;
- evidence provenance and integrity;
- independent verifier outcomes;
- lifecycle closure and stale-evidence detection;
- explicit invalidation, re-certification and abstention behavior.

CAL must not silently infer physical correctness from a passing software test, a solver convergence flag, a proof reference, or an internally consistent evidence ledger.

A CAL PASS is limited to the exact declared contract, artifacts, verifiers, policy and scope. Professional engineering approval remains separate.

## 6. Common certificate envelope

Use one stable outer envelope with versioned, domain-specific payloads.

Required identity and scope fields:

- certificate_schema_id and certificate_schema_version;
- problem_id and problem_contract_hash;
- assumptions_ref and admissible_domain_ref;
- candidate_artifact_hash;
- solver_id, solver_version, configuration and input hashes;
- certificate_family and domain-specific payload;
- theorem_ref and proof-build reference when a formal theorem is claimed;
- numerical_verifier_id, version, configuration and evidence references;
- evidence_manifest_hash;
- applicability_result and explicit limitations.

Domain-specific payloads may include:

- PDE: operator, spaces, residual norm, stability/inf-sup bound, estimator and enclosure;
- Fourier–Galerkin: truncation, projection, aliasing conditions, residual, tail bound and convergence assumptions;
- moving-space sensitivity: parameter path, pullback, trial-space motion, derivative residual and sensitivity estimator;
- FEM/structural: model revision, units, constraints, loads, solver outputs, independent reference checks and code-check scope;
- geometry: map family, admissible parameter region and Jacobian lower-bound evidence.

The outer envelope must not flatten away domain-specific assumptions. Missing or unrecognized required fields must fail closed.

## 7. ML-independent operating modes

### Deterministic mode

\[
\text{problem contract}
\rightarrow \text{deterministic solver}
\rightarrow \text{certificate}
\rightarrow \text{CAP/CAL verification}.
\]

### ML-assisted mode

\[
\text{problem contract}
\rightarrow \text{ML proposal}
\rightarrow \text{deterministic refinement/check}
\rightarrow \text{certificate}
\rightarrow \text{CAP/CAL verification}.
\]

ML may propose candidates, reduced models, preconditioners, meshes, search directions or proof strategies. It cannot waive assumptions, self-approve a result, manufacture a trusted proof, or override a failed/abstaining verifier. Where a learned approximation itself is part of the claimed method, its approximation error and applicability must be included in the certificate obligations.

## 8. Existing repository ownership

This architecture does not create a monorepo and does not move historical research.

| Repository | Canonical responsibility |
|---|---|
| Mujshanan/CAL | Domain-independent assurance contracts, evidence, lifecycle and verification |
| Mujshanan/MovingSpace | Moving-Galerkin spaces, PEDAT and sensitivity research |
| Mujshanan/NS-3D-Research | Navier–Stokes Fourier diagnostics, Fourier reconstructions and their provenance |
| Mujshanan/Parametric-FFD | AG-DDC-RG, geometric parameterization and structural admissibility research |
| Mujshanan/Tessera | Engineering workspace, project revisions, workflow orchestration, solver adapters and reports |

AG Theory Solver is a proposed logical integration layer and may initially be represented by versioned solver/certificate interfaces across these repositories. A dedicated repository should be created only after the common problem and certificate interfaces, one reproducible solver certificate and one compiler-checked theorem have been demonstrated.

CAP should initially be organized as a formal-verification subsystem with explicit theorem ownership and build evidence. It should not duplicate solver implementations or CAL's evidence ledger.

## 9. First vertical slice and acceptance gates

Choose one bounded problem and complete the whole chain before generalizing.

Recommended first mathematical slice: one linear coercive parametric PDE or the MovingSpace finite-dimensional moving-Galerkin derivative oracle.

Required gates:

1. **Problem:** precise equations, spaces, assumptions and admissible parameter domain.
2. **Solver:** deterministic reference implementation with reproducible inputs and outputs.
3. **Certificate:** computable residual and a justified stability/error bound; identify any non-rigorous estimator explicitly.
4. **CAP:** at least one relevant theorem is compiled and checked with a pinned Lean/Mathlib toolchain; record axioms and build evidence.
5. **CAL:** validate artifact identity, scope, evidence completeness, verifier result and stale/out-of-domain rejection.
6. **ML ablation:** run the same assurance pipeline with no ML; optionally compare an ML-proposed candidate using the identical certificate and verifier requirements.
7. **Second implementation:** demonstrate that a second solver can use the same outer envelope without changing CAL's core.

No result is promoted from proposed to proved, implemented, tested, numerically demonstrated, independently reproduced or engineering-validated without its corresponding evidence.

## 10. Explicit non-goals

- No universal solver or universal certificate.
- No requirement to use ML.
- No claim that formal proof validates physical assumptions or input data.
- No claim that residual smallness alone proves a rigorous error bound.
- No automatic engineering sign-off or replacement of qualified professional review.
- No migration, deletion, branch closure or licensing change in existing repositories as part of this architecture document.

## 11. Decision

Adopt the separation:

\[
\boxed{
\text{AG Theory Solver: formulate / solve / construct certificates}
\quad
\text{CAP: formally prove selected mathematical claims}
\quad
\text{CAL: assure scoped computational evidence}
}
\]

The central reusable mechanism is the versioned problem-contract and certificate interface. Candidate generation may be deterministic or ML-assisted; the same explicit proof obligations and computational verification requirements apply in either mode.
