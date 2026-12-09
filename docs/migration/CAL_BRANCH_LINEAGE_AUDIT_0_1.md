# CAL Historical Branch and Pull-Request Lineage Audit 0.1

**Audit date:** 2026-12-09  
**Scope:** Read-only review of open CAL-related pull requests and branches in `Mujshanan/MovingSpace`.  
**Status:** Documentation only. No source branches or pull requests were changed.

## Executive finding

The historical CAL work is not one clean, merged release line. At audit time, GitHub reports **21 open CAL-related pull requests**, all marked draft. Several are independent branches based directly on MovingSpace `main`; later work is a stacked sequence of dependent branches. There are also competing or duplicate branches for CAL-012 and CAL-015.

The standalone extraction must therefore use a deliberately selected, immutable source commit and a file-level provenance manifest. It must not merge all open PRs, cherry-pick by feature number, or combine files from branches by filename.

## Candidate implementation snapshots

| Purpose | Source commit | PR / branch | Interpretation |
|---|---|---|---|
| Tessera compatibility baseline | `466d234358b5191636ee3a7625cbd2ec0891e88b` | MovingSpace PR #31, `feature/cal-010-attestation-bound-supervised-execution` | CAL 0.10.0 line; includes the `cal.external_assurance` API used by Tessera. |
| Later feature-complete candidate | `87e64cb7e8f894528a3edb905e3d922a93c4bec6` | MovingSpace PR #49, `feature/cal-019-provider-backup-anti-rollback` | CAL 0.19.0 line; includes CAL-001 through CAL-019 candidate history, but does not include the 0.10 external-assurance module. |

These are source snapshots from MovingSpace branches, not published standalone CAL releases. The 0.19.0 line has its own declared runtime dependency `cryptography>=42`; the 0.10.0 compatibility snapshot declares no runtime dependency.

## Open pull-request topology

### A. Independent or main-based draft lines

The following PRs were observed as open drafts with base `main`:

- #18 — CAL-001/002 core and task lifecycle.
- #21 — CAL-003 authorization and overrides.
- #23 — CAL-004 durable evidence ledger.
- #24 — CAL-005 execution/evidence integration.
- #25 — CAL-006 execution identity and evidence closure.
- #26 — CAL-007 artifact attestation.
- #27 — CAL-008 measured runtime identity.
- #29 — CAL-009 immutable execution bundles and supervised process isolation.
- #31 — CAL-010 attestation-bound supervised execution plus the external-assurance prototype.
- #32 — CAL-011 signed evidence checkpoints.
- #33 — CAL-012 independent anchor service and recovery.
- #34 — CAL-012 independent anchoring and recovery (alternate implementation line).

These PRs contain overlapping historical development. Their existence does not mean their changes are present in MovingSpace `main`, and their independent base refs mean they must not be treated as a simple sequential merge queue.

### B. Stacked CAL-012 through CAL-019 candidate line

The later candidate line is represented by this dependency chain:

```text
main
  └─ #34 CAL-012 recovery
      └─ #35 CAL-013 witnessing
          └─ #37 CAL-014 recovery integration
              └─ #43 CAL-015 policy epochs (rebased line)
                  └─ #45 CAL-016 policy persistence
                      └─ #47 CAL-017 provider policy reconciliation
                          └─ #48 CAL-018 provider adapter
                              └─ #49 CAL-019 backup / anti-rollback
```

Observed source commit anchors:

- #34 head: `5eda5d16e45bcdf31509dea1f1c1021157e79f44`
- #35 head: `0f5d626dcc2247266755bca92410dd20904fb471`
- #37 head: `59d000db6a0340cec535cc58b491683836d7c542`
- #43 head: `7289cec852ff494f0fb4e8f5270e245a1660eb6f`
- #45 head: `9b54f952f81c65cd1946049b9f83523a2da241dd`
- #47 head: `62329470c5f73fbb86ad11b531781739ac1c39ce`
- #48 head: `6fe718afa5dbfd579b02990fe3564201be4407dc`
- #49 head: `87e64cb7e8f894528a3edb905e3d922a93c4bec6`

### C. Competing branches requiring explicit exclusion or reconciliation

- **CAL-012:** #33 and #34 are two distinct main-based implementations. The #34 line is the one inherited by the later #35 → #37 → #43 → #45 → #47 → #48 → #49 candidate chain. Do not silently mix #33 files into that chain.
- **CAL-015:** #40 (`feature/cal-015-versioned-witness-policy`) and #43 (`feature/cal-015-witness-policy-epochs-rebased`) both build from the CAL-014 head. #43 is the branch inherited by #45 and the later candidate line. Treat #40 as an alternate, not an additive patch.
- **External assurance:** #31 is the 0.10.0-compatible implementation line. #50 is a documentation/schema PR based on an earlier CAL-010 core commit (`13000676552b14c698f8e1a248d88725366e03c2`), rather than the exact #31 head. The #50 protocol document is not itself an implementation and must be reconciled against the actual #31 service before being treated as the final API contract.

## Extraction decision

1. **Do not merge the MovingSpace PR stack as an extraction mechanism.** Preserve MovingSpace's current branch/PR state.
2. Use `87e64cb7e8f894528a3edb905e3d922a93c4bec6` as the provisional 0.19.0 candidate snapshot only after rights and contributor permissions are confirmed.
3. Preserve `466d234358b5191636ee3a7625cbd2ec0891e88b` as the 0.10.0 compatibility source for Tessera's `cal.external_assurance` interface.
4. Restore the compatibility interface in standalone CAL only by an explicit, tested compatibility module or adapter. Do not claim 0.19.0 is drop-in compatible.
5. For every imported file, record source commit, original path, blob SHA-256, destination path, and any adaptation. Keep source snapshots immutable.
6. Before importing implementation or tests, resolve copyright ownership, contributor permissions, and the destination licence. The historical placeholder licence is not authorization to redistribute.

## Safety and scope

This audit did not modify MovingSpace branches or PRs, copy historical implementation code, alter Tessera, or select a licence. The standalone CAL foundation PR remains a draft and the extraction remains gated on ownership and licensing.


## Standalone extraction status (addendum, 2026-12-09)

The historical lineage analysis above remains a record of the MovingSpace branch topology at audit time. The standalone CAL extraction selected the immutable 0.19.0 source snapshot `87e64cb7e8f894528a3edb905e3d922a93c4bec6` and separately retained the 0.10.0 `cal.external_assurance` module from `466d234358b5191636ee3a7625cbd2ec0891e88b`.

The selected package, inventoried test modules, and compatibility surface now exist on the CAL draft PR branch. Source/destination blob comparisons are recorded in `EXTRACTION_PROVENANCE_0_19_0.md`. The current Tessera sidecar tests pass against that PR branch; Tessera's source and dependency pin have not been changed. The CAL PR remains open, draft, and unmerged.

This addendum supersedes the historical recommendations above that implementation transfer, sidecar restoration, and compatibility testing must happen in the future. It does not close the remaining provenance, security, API inventory, SBOM, or release gates.
