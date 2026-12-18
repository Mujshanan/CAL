# CRT sidecar production isolation boundary

**Status: rootless-Podman launcher implemented; real runtime enforcement and production acceptance remain unverified.**

The adapter now has two explicit execution paths. The development path retains executable digest pinning, fd-pinned execution on Linux, request/response limits, timeout handling, process-group cleanup, and response/ledger binding checks; it requires the explicit `allow_host_execution=True` opt-in and is not a production boundary. The new `run_rootless_podman_verifier` path checks rootless Podman, verifies a digest-pinned local image and a separate executable digest, creates the container with the required restrictions, and inspects effective container settings before starting the verifier. The adapter selects this path when `sandbox_image_ref` and `expected_image_sha256` are supplied.

Production use remains prohibited until real rootless-Podman integration tests pass on supported Linux hosts and an independent security review is complete. A dedicated Linux CI job now builds a disposable verifier image and exercises the launcher against real rootless Podman. Its assertions cover the effective UID/GID, zero effective capabilities, read-only root mount, constrained `/tmp` mount flags, absence of external network connectivity, loopback-only interfaces, and inability to read a host marker file. This gate is newly added and remains unaccepted until it completes successfully on the current PR head; passing it would still not replace the broader adversarial acceptance suite or independent review.

## Required execution boundary

Run the verifier in a dedicated, rootless OCI container (or a separately reviewed equivalent OS sandbox) with an immutable image pinned by digest. The verifier must not execute directly as an unrestricted host child.

Minimum runtime policy:

- Network namespace: no network interfaces or external connectivity; no DNS, host networking, or network namespace sharing.
- Root filesystem: read-only; verifier and runtime dependencies baked into the digest-pinned image. No package installation or runtime downloads.
- Identity: dedicated unprivileged numeric UID/GID; no supplementary host groups.
- Privileges: no-new-privileges; drop all Linux capabilities; never use privileged mode; no host PID, IPC, or user namespace sharing.
- Resources: explicit memory, CPU, PID, file-size, open-file, and wall-clock limits. Initial ceiling proposal: 256 MiB memory, 1 CPU, 32 PIDs, 16 MiB writable tmpfs, and 10 seconds wall-clock. Validate or tighten these values against measured verifier requirements before production.
- Writable storage: only a size-limited, noexec/nosuid/nodev temporary filesystem for scratch data. Inputs and verifier image are read-only. No host directory, home directory, workspace, database, or Docker/container-runtime socket mounts.
- Secrets: no credentials, tokens, signing keys, cloud metadata access, or inherited environment variables. Pass only the canonical request on stdin.
- Syscalls and mandatory access control: default-deny/restrictive seccomp profile and the host's supported AppArmor or SELinux confinement. Record the effective policy.
- Output: stdout is the only result channel and remains subject to the adapter's strict byte limit. Stderr is discarded or captured only in a separately bounded, non-sensitive diagnostic channel.
- Lifecycle: timeout, malformed output, runtime failure, policy mismatch, or inability to verify effective isolation must terminate the whole container and yield ABSTAIN/no ledger append. Never fall back to direct host execution.

The container runtime must be controlled by a trusted deployment component. The untrusted verifier must never receive access to the runtime socket or authority to change its own container policy.

## Required preflight and evidence

Before accepting a transfer, the trusted launcher must verify and bind all of:

1. OCI image digest and verifier executable digest against independently managed pins.
2. Runtime identity/version and the effective (not merely requested) isolation settings.
3. Network isolation, read-only root, unprivileged identity, dropped capabilities, no-new-privileges, resource limits, seccomp, and MAC profile.
4. Exact request/response schema and the existing certificate, decision, revision, and slack bindings already checked by the adapter.
5. Container exit status and complete termination of its process namespace.

The resulting audit evidence should record the image digest, verifier digest, runtime version, policy/profile digest, resource limits, and transfer decision hash. Do not record secrets or raw environment values.

## Mandatory adversarial acceptance tests

The deployment test suite must demonstrate that the verifier cannot:

- establish outbound or inbound network connectivity;
- read host files, user home directories, credentials, unrelated project files, the CAL database, or container-runtime sockets;
- write to the image/root filesystem or any host-mounted path;
- gain additional capabilities, change identity, or escape its PID/user/mount namespaces;
- fork beyond the PID limit, exceed memory/CPU/file-size limits, or survive timeout;
- influence a later invocation through writable shared state.

Each negative test must prove the attempted operation was denied by the runtime boundary, not merely that the verifier chose not to perform it. Include a positive known-good invocation and verify deterministic response bindings.

## Release gate

- [x] A rootless-Podman launcher and explicit adapter route are implemented; direct host execution requires an explicit development-only opt-in.
- [ ] The real rootless-Podman CI integration gate passes on the current PR head and is repeated on each supported deployment host.
- [ ] The launcher fails closed if the runtime, image pin, or effective policy is absent.
- [ ] The complete adversarial acceptance suite passes on each supported deployment host.
- [ ] An independent security reviewer validates the threat model, launcher, policy, and test evidence.
- [ ] CAL ledger append remains eligibility-only; it is not a CAL PASS, engineer approval, or release authorization.

Until every item is satisfied, the sidecar integration is a development/test feature, not a production security boundary.

## Selected implementation target: rootless Podman on Linux

The first production implementation target is rootless Podman on Linux. This narrows the OCI requirement into a concrete, testable deployment contract. Other runtimes are not implicitly supported.

The trusted host launcher in `src/cal/crt_sandbox.py` implements the initial runtime flow. It is expected to:

1. Require an image reference of the form `registry/name@sha256:<64 lowercase hex characters>`; tags are not accepted.
2. Require `podman info --format json` to report `host.security.rootless == true`.
3. Require the exact digest-pinned image to be present locally and use `--pull=never` during verification. Image acquisition and signature/provenance verification happen before the isolated execution phase.
4. Verify the verifier binary inside that exact image against the separately managed executable SHA-256 pin before accepting any result.
5. Invoke the image with an explicit entrypoint and no shell, using at least these runtime controls:

```text
podman run --rm --interactive --pull=never
  --network=none
  --read-only
  --user=65532:65532
  --userns=private
  --pid=private
  --ipc=private
  --cap-drop=all
  --security-opt=no-new-privileges
  --pids-limit=32
  --memory=256m
  --cpus=1
  --ulimit=nofile=64:64
  --ulimit=fsize=16777216:16777216
  --tmpfs=/tmp:rw,noexec,nosuid,nodev,size=16m
  <digest-pinned-image>
  /usr/local/bin/cal-verify
```

The command above is a minimum invocation shape, not proof that the host enforced every control. The launcher must inspect the effective container configuration and runtime security state; it must not infer enforcement merely because flags were supplied. Podman's default seccomp profile must remain enabled, and the host's active AppArmor or SELinux confinement must not be disabled. No host paths or runtime sockets are mounted into the container.

For timeout handling, the launcher must retain the container ID (via a host-side cidfile), terminate the container through Podman, and confirm removal. Killing only the Podman client process is insufficient evidence that the container and descendants stopped.

The integration test must run on a Linux CI worker with rootless Podman enabled. Fake-runtime unit tests may validate argument construction and failure handling, but they do not count as sandbox acceptance tests. If rootless Podman or any required control cannot be verified on a worker, the integration gate must fail or be explicitly marked unavailable; it must not silently pass or fall back to host execution.
