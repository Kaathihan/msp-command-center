"""Tests for asynchronous ToolRunner and all 7 MSP tool adapters."""

from __future__ import annotations

import pytest

from msp_command_center.fixtures import seed_demo_data
from msp_command_center.runner import TOOL_IDS, ToolRunner
from msp_command_center.store import Store


def test_runner_executes_all_seven_tools(tmp_path) -> None:
    store = Store(tmp_path / "runner.db")
    seed_demo_data(store)
    runner = ToolRunner(store, simulated_delay=0.0)
    try:
        for tool in sorted(TOOL_IDS):
            job = runner.enqueue_job(client_id="northstar-med", tool=tool, mode="adapter")
            assert job["status"] in {"queued", "running", "succeeded", "failed"}
            done = runner.wait_for_job(job["id"], timeout=5.0)
            assert done is not None
            assert done["status"] == "succeeded"
            assert done["exit_code"] == 0
            assert done["stdout"].strip() != ""
            assert isinstance(done["result"], dict)
    finally:
        runner.shutdown(wait=True)
        store.close()


def test_runner_cutover_ops_reflects_failing_check(tmp_path) -> None:
    store = Store(tmp_path / "runner_fail.db")
    seed_demo_data(store)
    runner = ToolRunner(store, simulated_delay=0.0)
    try:
        # vanguard-mfg has a failing WAN2 NAT Hairpin check
        job = runner.enqueue_job(client_id="vanguard-mfg", tool="cutover-ops", mode="adapter")
        done = runner.wait_for_job(job["id"], timeout=5.0)
        assert done is not None
        assert done["status"] == "failed"
        assert done["exit_code"] == 2
        assert done["result"]["fail"] >= 1
    finally:
        runner.shutdown(wait=True)
        store.close()


def test_runner_rejects_invalid_tool_or_client(tmp_path) -> None:
    store = Store(tmp_path / "runner_err.db")
    seed_demo_data(store)
    runner = ToolRunner(store, simulated_delay=0.0)
    try:
        with pytest.raises(ValueError, match="Unsupported tool"):
            runner.enqueue_job(client_id="acme-fin", tool="unknown-tool")
        with pytest.raises(ValueError, match="Unknown client"):
            runner.enqueue_job(client_id="missing-client", tool="msp-snap")
    finally:
        runner.shutdown(wait=True)
        store.close()
