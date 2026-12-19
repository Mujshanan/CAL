# CAL Rust verdict-core — Aeneas translation pilot

Status: translation smoke workflow added; execution pending.

## Immutable toolchain pins

- CAL source under test: PR #46 head commit is selected by the workflow checkout.
- Aeneas: `AeneasVerif/aeneas` commit `ab0f2177190919e93e9ad19ede397c239ab229eb`.
- Charon: `AeneasVerif/charon` commit `bea3fcc27f625ee05ffe2a1acd1d761e8d2f32b9`, taken from the matching Aeneas `charon-pin` file.
- Lean backend toolchain declared by that Aeneas revision: `leanprover/lean4:v4.36.0`.
- Nix installer action: `cachix/install-nix-action` commit `75c75c31ebece974e48ebc36b4ad125bd97bd97b`.
- Artifact upload action: `actions/upload-artifact` commit `ea165f8d65b6e75b540449e92b4886f43607fa02`.

The Aeneas commit's `flake.lock` pins its Nix inputs, including the Charon revision. The Charon pin is repeated explicitly in the workflow so the two-stage pipeline is auditable.

## Pipeline

1. Build the Aeneas package from the pinned Aeneas flake revision.
2. Build the explicit `#charon` package from the pinned Charon flake revision. The package wrapper supplies its pinned Rust toolchain and runtime paths; the default development shell alone does not put the Charon executable on `PATH`.
3. From `rust/cal-verdict-core`, invoke the built binary by its Nix store path:

   ```sh
   "$CHARON_STORE_PATH/bin/charon" cargo --preset=aeneas --dest-file "$RUNNER_TEMP/cal_verdict_core.llbc"
   ```

4. Translate the LLBC file to Lean using the pinned Aeneas binary:

   ```sh
   aeneas -backend lean "$RUNNER_TEMP/cal_verdict_core.llbc" \
     -dest "$RUNNER_TEMP/aeneas-generated" \
     -subdir /CalVerdictCore/Code -split-files -namespace CalVerdictCore
   ```

5. Upload the LLBC, generated Lean files, and pin manifest as a workflow artifact for inspection.

## Scope of this gate

This is a translation smoke test only. A successful run means Charon extracted the crate and Aeneas emitted Lean code for the supported subset. It does **not** prove the generated Lean project builds, establish Rust/Lean semantic correspondence, prove CAL invariants, verify the compiler or toolchain, or authorize production use.

The next stage after translation is to inspect generated declarations and external templates, create a Lean project using the exact Aeneas backend toolchain, compile the generated code, then state and prove the CAL verdict correspondence obligations. If translation fails, record the exact unsupported construct and simplify or isolate the Rust boundary without changing the Python reference semantics.
