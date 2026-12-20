# CAL-VERIFY-001 — sparse FEM solve evidence verifier

A small, fail-closed Rust/Python verification core for sparse linear-system solve evidence. It is a subproject of the CAL repository, not a replacement for the broader CAL execution-governance kernel.

## Contract

`cal-verify/1` accepts a canonical CSR matrix K, right-hand side f, submitted solution u_tilde, numerical policy, matrix-bound conditioning certificate, refinement log, and provenance.

The initial supported certificate is `gershgorin-spd-v1`. The verifier independently checks symmetry and strict-diagonal-dominance Gershgorin bounds. This is a sufficient condition for positive definiteness, not a general SPD test. Unsupported matrices produce ABSTAIN.

Checks include CSR structure and finite values; symmetry; conservative eigenvalue and condition-number bounds; certificate-to-matrix binding; normwise backward error; contiguous, non-increasing refinement residuals; final residual agreement; and provenance input digest.

Both implementations use the same binary digest encoding: little-endian uint64 dimensions/indices and little-endian IEEE-754 binary64 values. This avoids cross-language JSON float formatting.

## Verdicts

- PASS: every check in this contract passed.
- FAIL: a supported, evaluable condition was demonstrably violated.
- ABSTAIN: evidence was missing, malformed, or outside the supported certificate domain.

PASS is limited to this contract. It does not establish physical-model correctness, general solver correctness, structural safety, or design-code compliance. Provenance fields are not digitally signed in this initial version. The Gershgorin check is not an interval-arithmetic proof.

## Frozen vectors

- `vectors/vectors.json` contains inputs only.
- `vectors/expected.json` contains frozen expected verdict/reason pairs.

Python tests check the Python implementation against the frozen outcomes. The parity runner checks Python and the compiled Rust binary against the same expected outcomes and each other.

## Run

```bash
python -m pytest cal-verify/tests -q
cargo build --release --manifest-path cal-verify/rust/Cargo.toml
python cal-verify/python/run_vectors.py --rust-binary cal-verify/rust/target/release/cal-verify
```

The CI workflow runs these checks on a clean Ubuntu runner. Do not describe cross-language parity as verified until that workflow passes.


## CAL-CRT-001 executable conformance

The CRT transfer guard now has a Python reference implementation and a shared adversarial catalogue consumed by Python and Rust tests. The catalogue covers forged authorization signatures, stale source state, certificate/decision tampering, missing reviewer trust pins, authority trust-pin substitution, changed requirements, self-approval attempts, and altered slack debits. The requirements-change, issuer self-approval, and excessive-debit cases are re-hashed and re-signed using deterministic test-only Ed25519 keys, so they reach their intended policy branches instead of failing at an earlier integrity gate. Python and Rust both assert the exact expected ABSTAIN reason for every catalogue case.

`cal-verify/vectors/crt-state-v1.json` defines the pure single-use state transition. Python and Rust consume the same fixtures for successful commit preparation, certificate replay, decision replay, ineligible transfer, zero debit, slack exhaustion, and eligibility/decision mismatch.

The Python/Rust transition functions are pure and deterministic; they return a commit receipt and never emit final CAL PASS. The authoritative CAL EvidenceLedger has an internal append-once primitive, called only by the verified adapter. It serializes competing writers with BEGIN IMMEDIATE, rejects consumed certificate or decision identities, appends the commit event to the existing hash chain, and re-checks ledger integrity before committing. The public generic append path rejects CRT transfer event types. It creates no parallel ledger or consumption table. The Rust sidecar still relies on its host adapter to call this CAL ledger boundary. A committed event is not release authorization: the caller must verify ledger closure and the required CAL decision before any release-stage transition.

Run the Python catalogue with `python -m pytest cal-verify/tests -q` and the Rust tests with `cargo test --manifest-path cal-verify/rust/Cargo.toml`. The Lean parity job builds `CalVerifyFormal.CRT` specifically and rejects `sorry`/`admit` in that contract module. A whole-library `lake build CalVerifyFormal` currently fails in the separate `DependencyClosure.lean` and `GershgorinSPD.lean` modules; those pre-existing proof issues are not silently treated as CRT successes and remain a separate Lean remediation task.


## Rust CRT sidecar → CAL evidence ledger adapter

The Rust verifier accepts the cal-crt/2 request envelope on standard input and emits only
ELIGIBLE_FOR_LEDGER_COMMIT or ABSTAIN. It does not emit a CAL PASS.

Build the sidecar:

\`\`\`bash
cargo build --release --manifest-path cal-verify/rust/Cargo.toml
\`\`\`

The CAL Python adapter is cal.verify_and_commit_crt_transfer. It verifies the executable
against an out-of-band SHA-256 deployment pin, invokes it without a shell using a minimal
environment and private temporary working directory, enforces a timeout and output bounds,
checks the result schema and certificate /
decision / revision / slack bindings, then calls the existing internal EvidenceLedger CRT append primitive.
The ledger remains the sole durable record and enforces one-time consumption transactionally.
The adapter opens the executable with `O_NOFOLLOW`, hashes the open regular-file descriptor, and executes that pinned inode through `/proc/self/fd/<fd>` with the descriptor explicitly inherited. It re-hashes the same descriptor after execution and closes it on every exit path. This is Linux-only and fails closed when descriptor-based execution is unavailable; it does not prevent in-place writes by a privileged process. Production still requires an immutable, read-only verifier image and independently managed trust pin.
These process controls are not an OS sandbox. Production deployment must additionally run
the pinned sidecar in a network-isolated, resource-limited container or equivalent OS
sandbox, with read-only inputs and no credentials or unrelated host files exposed.

\`\`\`python
from cal import EvidenceLedger, verify_and_commit_crt_transfer

with EvidenceLedger("evidence.sqlite") as ledger:
    committed = verify_and_commit_crt_transfer(
        request_vector,
        verifier_binary="cal-verify/rust/target/release/cal-verify",
        expected_binary_sha256=PINNED_VERIFIER_SHA256,  # trusted deployment configuration
        ledger=ledger,
    )
    if not committed.ledger_closed:
        raise RuntimeError("ledger closure invalid; do not proceed")
\`\`\`

PINNED_VERIFIER_SHA256 must come from a trusted deployment manifest or equivalent trust
anchor. Do not calculate the expected pin from the same executable at runtime or accept it
from the request, an agent, or sidecar output. A successful append is only a durable CRT
transfer event; release still requires the downstream CAL policy and evidence-closure checks.

The test-only re-signing seeds in the shared Python/Rust conformance tests are public,
deterministic fixtures. They must never be reused for production signing.
