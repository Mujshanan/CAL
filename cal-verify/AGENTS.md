# cal-verify agent instructions

## Scope
`cal-verify/` is a narrow Rust/Python verifier for sparse linear FEM solve evidence. It is separate from CAL's broader Python execution-governance kernel and is not a structural solver.

Both implementations must evaluate the same versioned input contract and frozen golden vectors. Expected outcomes are independently authored and frozen; normal tests must never regenerate them.

## Assurance rules
- Missing, malformed, unsupported, or unverifiable evidence must never produce PASS.
- PASS means only that this verifier's declared contract passed. It does not prove physical correctness, model adequacy, solver correctness, code compliance, or professional approval.
- The initial conditioning certificate supports only the explicitly implemented Gershgorin strict-diagonal-dominance sufficient condition. Do not generalize it to arbitrary SPD sparse matrices.
- Matrix and input digests use explicit little-endian uint64 and IEEE-754 binary64 encodings, not language-default JSON serialization.
- Changes to frozen vectors require a versioned contract change, rationale, and independent review.
- Keep Python and Rust verdict/reason codes aligned.
- Do not add solver adapters, optimization, network services, or a GUI without a separate design decision.

## Development checks
```bash
python -m pytest cal-verify/tests -q
cargo test --manifest-path cal-verify/rust/Cargo.toml
cargo build --release --manifest-path cal-verify/rust/Cargo.toml
python cal-verify/python/run_vectors.py --rust-binary cal-verify/rust/target/release/cal-verify
```

Do not report Rust parity as passing unless the Rust binary was built and the parity runner executed successfully.
