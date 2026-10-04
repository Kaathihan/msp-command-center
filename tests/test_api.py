"""End-to-end HTTP API and static UI tests against live ThreadingHTTPServer."""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from typing import Any

import pytest

from msp_command_center.fixtures import seed_demo_data
from msp_command_center.server import create_server


@pytest.fixture()
def live_server(tmp_path):
    db_path = tmp_path / "api.db"
    server = create_server(
        host="127.0.0.1",
        port=0,
        db_path=db_path,
        quiet=True,
        simulated_delay=0.0,
    )
    seed_demo_data(server.store)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address[:2]
    base_url = f"http://{host}:{port}"
    try:
        yield base_url
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)


def _req(url: str, method: str = "GET", payload: dict[str, Any] | None = None) -> tuple[int, dict[str, str], bytes]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as err:
        return err.code, dict(err.headers), err.read()


def test_static_ui_and_health(live_server: str) -> None:
    status, headers, body = _req(f"{live_server}/")
    assert status == 200
    assert "MSP Command Center" in body.decode("utf-8")
    assert "text/html" in headers.get("Content-Type", "")

    for asset in ["/styles.css", "/app.js"]:
        st, _, data = _req(f"{live_server}{asset}")
        assert st == 200
        assert len(data) > 100

    st, _, data = _req(f"{live_server}/api/health")
    assert st == 200
    assert json.loads(data)["status"] == "ok"


def test_clients_crud_and_summary(live_server: str) -> None:
    st, _, data = _req(f"{live_server}/api/summary")
    assert st == 200
    summary = json.loads(data)
    assert summary["total_clients"] == 4
    assert len(summary["tools"]) == 7

    st, _, data = _req(
        f"{live_server}/api/clients",
        method="POST",
        payload={"name": "Apex Legal", "domain": "apexlegal.example", "tier": "regulated"},
    )
    assert st == 201
    created = json.loads(data)["client"]
    assert created["id"] == "apex-legal"

    st, _, data = _req(f"{live_server}/api/clients/apex-legal")
    assert st == 200
    assert json.loads(data)["client"]["domain"] == "apexlegal.example"

    st, _, _ = _req(f"{live_server}/api/clients/apex-legal", method="DELETE")
    assert st == 200

    st, _, _ = _req(f"{live_server}/api/clients/apex-legal")
    assert st == 404


def test_async_job_execution_and_cutover_update(live_server: str) -> None:
    st, _, data = _req(
        f"{live_server}/api/jobs",
        method="POST",
        payload={"client_id": "acme-fin", "tool": "restore-prove", "mode": "adapter"},
    )
    assert st == 202
    job_id = json.loads(data)["job"]["id"]

    # Poll until finished
    final_job = None
    for _ in range(30):
        st, _, jdata = _req(f"{live_server}/api/jobs/{job_id}")
        assert st == 200
        job = json.loads(jdata)["job"]
        if job["status"] in {"succeeded", "failed"}:
            final_job = job
            break
        time.sleep(0.05)

    assert final_job is not None
    assert final_job["status"] == "succeeded"
    assert "Ed25519" in final_job["stdout"]

    # Cutover check status update
    st, _, cdata = _req(f"{live_server}/api/clients/vanguard-mfg/cutover")
    assert st == 200
    checks = json.loads(cdata)["checks"]
    fail_chk = next(c for c in checks if c["status"] == "fail")

    st, _, udata = _req(
        f"{live_server}/api/clients/vanguard-mfg/cutover/{fail_chk['id']}",
        method="PATCH",
        payload={"status": "pass", "detail": "NAT hairpin rule fixed"},
    )
    assert st == 200
    assert json.loads(udata)["check"]["status"] == "pass"


def test_report_downloads_and_validation_errors(live_server: str) -> None:
    st, headers, body = _req(f"{live_server}/api/clients/northstar-med/report?format=html")
    assert st == 200
    assert "text/html" in headers.get("Content-Type", "")
    assert "northstar-med-report.html" in headers.get("Content-Disposition", "")
    assert "Northstar Medical Clinic" in body.decode("utf-8")

    st, headers, body = _req(f"{live_server}/api/clients/northstar-med/report?format=md")
    assert st == 200
    assert "text/markdown" in headers.get("Content-Type", "")
    assert "northstar-med-report.md" in headers.get("Content-Disposition", "")
    assert "# MSP Executive Operations Report" in body.decode("utf-8")

    st, _, _ = _req(f"{live_server}/api/clients/northstar-med/report?format=pdf")
    assert st == 400


def test_security_headers(live_server: str) -> None:
    expected_csp = (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
    )

    for path in ["/", "/api/health", "/api/clients/northstar-med/report?format=html"]:
        st, headers, _ = _req(f"{live_server}{path}")
        assert st == 200
        lowered = {k.lower(): v for k, v in headers.items()}
        assert lowered.get("content-security-policy") == expected_csp
        assert lowered.get("x-content-type-options") == "nosniff"
        assert lowered.get("x-frame-options") == "DENY"
        assert lowered.get("referrer-policy") == "no-referrer"
