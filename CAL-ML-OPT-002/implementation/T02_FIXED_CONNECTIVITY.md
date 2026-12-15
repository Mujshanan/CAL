# T02 — Fixed-Connectivity Mesh Relocation

**Benchmark scenario:** CAL-ML-OPT-002 T02  
**Status:** Executable 1D relocation fixture; not a general G-Adaptivity implementation.

## Purpose

Isolate geometry-dependent certificate invalidation from topology changes. The mesh retains identical node identifiers, element identifiers, element types, and connectivity while node coordinates move.

## Procedure

1. Construct a four-node, three-element reference mesh.
2. Compute separate topology, geometry, and aggregate mesh digests.
3. Relocate interior nodes while retaining the exact topology.
4. Verify that the topology digest is unchanged while geometry and aggregate digests change.\n5. Independently check realized 1D element Jacobians; reject collapsed or reversed elements even when connectivity is unchanged.
6. Assess the prior certificate's dependency set. Because its numerical evidence depends on realized mesh geometry, the prior certificate becomes STALE.
7. The stale certificate returns ABSTAIN and cannot support PASS.
8. Recompute the exact-rational 1D P1 approximation and equilibrated-flux certificate on the relocated mesh.
9. Independently check the new certificate; only the fresh certificate can return PASS.

## Interpretation

Unchanged connectivity is not evidence of unchanged FEM validity. Node relocation changes element lengths, Jacobians, stiffness entries, and generally the solution and error estimator. The benchmark therefore binds mesh geometry separately from topology.

The fixture is deliberately one-dimensional and deterministic. It tests dependency invalidation semantics; it is not a mesh relocation algorithm, mesh-quality study, or proof of multidimensional geometric admissibility.
