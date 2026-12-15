import os
import sys

import pytest

from cal import ExecutionBundle, EvidenceLedger, SupervisedProcessRunner


def test_bundle_is_content_addressed_and_staged_read_only(tmp_path):
    files = {"run.py": b"print('ok')", "data/input.txt": b"sample"}
    first = ExecutionBundle.stage(files, tmp_path / "bundles")
    second = ExecutionBundle.stage(dict(reversed(list(files.items()))), tmp_path / "bundles")
    assert first.bundle_hash == second.bundle_hash
    assert first.path == second.path
    assert first.verify() == ()
    assert not (first.path / "run.py").stat().st_mode & 0o222


@pytest.mark.parametrize("name", ["../escape", "/absolute", "a/../../b", r"a\\b"])
def test_bundle_rejects_unsafe_paths(name, tmp_path):
    with pytest.raises(ValueError):
        ExecutionBundle.stage({name: b"x"}, tmp_path / "bundles")


def test_bundle_rejects_non_bytes(tmp_path):
    with pytest.raises(TypeError):
        ExecutionBundle.create({"file.txt": "not bytes"})


def test_existing_staged_bundle_tampering_is_rejected(tmp_path):
    bundle = ExecutionBundle.stage({"run.py": b"print('safe')"}, tmp_path / "bundles")
    bundle.path.chmod(0o755)
    (bundle.path / "run.py").chmod(0o644)
    (bundle.path / "run.py").write_bytes(b"tampered")
    with pytest.raises(ValueError, match="existing content-addressed bundle failed verification"):
        ExecutionBundle.stage({"run.py": b"print('safe')"}, tmp_path / "bundles")


def test_supervised_runner_captures_child_and_output_hashes(tmp_path):
    bundle = ExecutionBundle.stage({"payload.txt": b"input"}, tmp_path / "bundles")
    runner = SupervisedProcessRunner()
    receipt = runner.run(
        bundle, [sys.executable, "-c", "print('child-output')"],
        task_id="task-1", run_id="run-1",
    )
    assert receipt.process_id != os.getpid()
    assert receipt.status == "SUCCEEDED"
    assert receipt.return_code == 0
    assert receipt.stdout.strip() == "child-output"
    assert len(receipt.stdout_sha256) == 64
    assert receipt.bundle_verified_after
    assert receipt.to_payload()["bundle_hash"] == bundle.bundle_hash


def test_supervised_runner_records_nonzero_exit(tmp_path):
    bundle = ExecutionBundle.stage({"payload.txt": b"x"}, tmp_path / "bundles")
    receipt = SupervisedProcessRunner().run(
        bundle, [sys.executable, "-c", "raise SystemExit(7)"],
        task_id="task-2", run_id="run-2",
    )
    assert receipt.status == "FAILED"
    assert receipt.return_code == 7


def test_supervised_runner_enforces_timeout(tmp_path):
    bundle = ExecutionBundle.stage({"payload.txt": b"x"}, tmp_path / "bundles")
    receipt = SupervisedProcessRunner().run(
        bundle, [sys.executable, "-c", "import time; time.sleep(5)"],
        task_id="task-3", run_id="run-3", timeout_seconds=0.1,
    )
    assert receipt.status == "TIMED_OUT"
    assert receipt.timed_out
    assert receipt.return_code is not None
    assert receipt.termination_action in {"process_group_killed", "process_killed", "already_exited"}


def test_bundle_mutation_is_detected_after_process(tmp_path):
    bundle = ExecutionBundle.stage({"payload.txt": b"x"}, tmp_path / "bundles")
    script = (
        "from pathlib import Path; "
        "Path('.').chmod(0o755); "
        "p=Path('payload.txt'); p.chmod(0o644); p.write_bytes(b'changed')"
    )
    receipt = SupervisedProcessRunner().run(
        bundle, [sys.executable, "-c", script],
        task_id="task-4", run_id="run-4",
    )
    assert receipt.status == "SUCCEEDED"
    assert not receipt.bundle_verified_after


def test_ledger_binds_staging_launch_and_completion(tmp_path):
    bundle = ExecutionBundle.stage({"payload.txt": b"x"}, tmp_path / "bundles")
    with EvidenceLedger(tmp_path / "ledger.sqlite") as ledger:
        receipt = SupervisedProcessRunner(ledger=ledger).run(
            bundle, [sys.executable, "-c", "print('ledger')"],
            task_id="task-5", run_id="run-5",
        )
        events = ledger.replay(aggregate_id="task-5")
        assert [event.event_type for event in events] == [
            "cal.bundle.staged", "cal.process.started", "cal.process.completed"
        ]
        assert all(event.payload["run_id"] == "run-5" for event in events)
        assert events[-1].payload["stdout_sha256"] == receipt.stdout_sha256
        assert ledger.verify().valid



def test_ledger_verifies_supervised_execution_closure(tmp_path):
    bundle = ExecutionBundle.stage({"payload.txt": b"x"}, tmp_path / "bundles")
    with EvidenceLedger(tmp_path / "ledger.sqlite") as ledger:
        receipt = SupervisedProcessRunner(ledger=ledger).run(
            bundle, [sys.executable, "-c", "print('closure')"],
            task_id="task-closure", run_id="run-closure",
        )
        closure = ledger.verify_supervised_execution("run-closure")
        assert closure.valid, closure.errors
        assert closure.task_id == "task-closure"
        assert closure.event_count == 3
        assert receipt.bundle_verified_after


def test_ledger_rejects_supervised_execution_with_missing_completion(tmp_path):
    bundle = ExecutionBundle.stage({"payload.txt": b"x"}, tmp_path / "bundles")
    with EvidenceLedger(tmp_path / "ledger.sqlite") as ledger:
        ledger.append(
            event_type="cal.bundle.staged", aggregate_id="task-open",
            payload={"task_id": "task-open", "run_id": "run-open", **bundle.manifest},
        )
        closure = ledger.verify_supervised_execution("run-open")
        assert not closure.valid
        assert any("sequence mismatch" in error for error in closure.errors)


def test_ledger_rejects_supervised_execution_after_bundle_mutation(tmp_path):
    bundle = ExecutionBundle.stage({"payload.txt": b"x"}, tmp_path / "bundles")
    with EvidenceLedger(tmp_path / "ledger.sqlite") as ledger:
        receipt = SupervisedProcessRunner(ledger=ledger).run(
            bundle, [sys.executable, "-c",
                     "from pathlib import Path; Path('.').chmod(0o755); "
                     "p=Path('payload.txt'); p.chmod(0o644); p.write_bytes(b'changed')"],
            task_id="task-mutated", run_id="run-mutated",
        )
        assert not receipt.bundle_verified_after
        closure = ledger.verify_supervised_execution("run-mutated")
        assert not closure.valid
        assert any("post-execution verification" in error for error in closure.errors)



def test_supervised_runner_bounds_retained_output_but_hashes_full_stream(tmp_path):
    bundle = ExecutionBundle.stage({"payload.txt": b"x"}, tmp_path / "bundles")
    runner = SupervisedProcessRunner(output_limit_bytes=128)
    receipt = runner.run(
        bundle, [sys.executable, "-c", "import sys; sys.stdout.write('A' * 10000); sys.stderr.write('B' * 9000)"],
        task_id="task-output-limit", run_id="run-output-limit",
    )
    assert receipt.status == "SUCCEEDED"
    assert len(receipt.stdout.encode("utf-8")) == 128
    assert len(receipt.stderr.encode("utf-8")) == 128
    assert receipt.stdout_truncated
    assert receipt.stderr_truncated
    assert len(receipt.stdout_sha256) == 64
    assert len(receipt.stderr_sha256) == 64
