# PFC three-bar truss regression benchmark

This benchmark implements two complementary tests:

- **PFC-001:** fully pinned A and B. The AB member has zero axial extension and force, so changing its fracture threshold must not invent a fracture event.
- **PFC-002:** A is pinned; B is vertically restrained and horizontally supported by a finite spring. AB carries axial force. A reduced fracture threshold is reached, the event is recorded, AB is removed, and the successor equilibrium is checked.

## Model scope

- Linear-elastic axial bars with stiffness (EA/L).
- Small-displacement, quasi-static equilibrium.
- AC and BC are checked against a yield threshold; plastic return mapping is not implemented.
- AB fracture is represented by element removal at the verified force threshold.
- The PFC-002 spring is part of the physical model and is retained after AB removal.
- The event is treated as quasi-static continuation to the final load. Dynamic fracture, impact, crack propagation, material uncertainty, and validated FEM error bounds are outside scope.

## Run

```bash
python -m pytest tests/test_pfc_three_bar_pfc.py -q
```

The test uses only the Python standard library plus pytest already declared in CAL's development dependencies. It does not add a runtime dependency to the CAL package.

## Expected semantics

PFC-001: equilibrium and intact-state admissibility persist; no event is recorded.

PFC-002: the reference equilibrium equation still has a solution after the threshold change, but the intact state is no longer admissible under the new fracture threshold. The event is independently checked, then successor equilibrium and remaining-member yield conditions are checked.

The benchmark is a regression test of event/provenance bookkeeping and claim-relative evidence scope. It is not a general structural certification theorem and does not establish a general economic advantage for incremental verification.
