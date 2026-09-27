"""Asynchronous tool runner and simulation adapters for the 7 MSP toolkit CLIs."""

from __future__ import annotations

import json
import shlex
import shutil
import subprocess
import time
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any

from msp_command_center.store import Store, utc_now_iso


TOOL_CATALOG: list[dict[str, str]] = [
    {
        "id": "msp-snap",
        "name": "MSP Snap",
        "category": "Diagnostics",
        "description": "Ticket-ready endpoint & network flight recorder",
        "default_args": "capture --quick",
    },
    {
        "id": "dns-flightcheck",
        "name": "DNS Flightcheck",
        "category": "DNS & Email",
        "description": "Multi-client DNS, recursive SPF analyzer & cutover validator",
        "default_args": "audit --json",
    },
    {
        "id": "iam-blast",
        "name": "IAM Blast",
        "category": "Identity & Security",
        "description": "Entra ID / M365 & AD identity blast-radius graph explorer",
        "default_args": "analyze --blast-radius",
    },
    {
        "id": "restore-prove",
        "name": "Restore Prove",
        "category": "Resilience",
        "description": "Sandboxed backup verification with RTO & Ed25519 proof",
        "default_args": "verify --sign",
    },
    {
        "id": "cutover-ops",
        "name": "Cutover Ops",
        "category": "Network & Cutover",
        "description": "Declarative network & firewall cutover pre-flight & live validator",
        "default_args": "validate --all",
    },
    {
        "id": "runbook-ops",
        "name": "Runbook Ops",
        "category": "Automation",
        "description": "Idempotent runbook-as-code engine with dry-run & approval gates",
        "default_args": "plan --dry-run",
    },
    {
        "id": "msp-evidence",
        "name": "MSP Evidence",
        "category": "Compliance",
        "description": "Cross-vendor compliance evidence collector (CIS IG1 / HIPAA / NIST)",
        "default_args": "collect --framework cis-ig1",
    },
]

TOOL_IDS = {t["id"] for t in TOOL_CATALOG}


def get_tool_catalog() -> list[dict[str, Any]]:
    """Return tool catalog enriched with local CLI PATH availability."""
    return [
        {**tool, "cli_available": shutil.which(tool["id"]) is not None}
        for tool in TOOL_CATALOG
    ]


class ToolRunner:
    """Executes MSP tools asynchronously via local CLI or built-in adapters."""

    def __init__(self, store: Store, *, max_workers: int = 4, simulated_delay: float = 0.05) -> None:
        self.store = store
        self.simulated_delay = simulated_delay
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="msp-runner")
        self._futures: dict[str, Future[Any]] = {}

    def shutdown(self, wait: bool = True) -> None:
        self._executor.shutdown(wait=wait)

    def enqueue_job(
        self,
        *,
        client_id: str,
        tool: str,
        args: str = "",
        mode: str = "auto",
    ) -> dict[str, Any]:
        """Create a queued job and submit it for asynchronous execution."""
        if tool not in TOOL_IDS:
            raise ValueError(f"Unsupported tool: {tool}")
        client = self.store.get_client(client_id)
        if not client:
            raise ValueError(f"Unknown client: {client_id}")

        default_args = next((t["default_args"] for t in TOOL_CATALOG if t["id"] == tool), "")
        arg_str = args.strip() or default_args
        command = f"{tool} {arg_str}".strip()

        cli_path = shutil.which(tool)
        resolved_mode = "cli" if (mode == "cli" or (mode == "auto" and cli_path and args.strip())) else "adapter"

        job = self.store.create_job(
            client_id=client_id,
            tool=tool,
            command=command,
            mode=resolved_mode,
            status="queued",
        )
        future = self._executor.submit(self.run_job_sync, job["id"], arg_str, resolved_mode)
        self._futures[job["id"]] = future
        return job

    def wait_for_job(self, job_id: str, timeout: float = 5.0) -> dict[str, Any] | None:
        """Wait for a submitted job future to complete (primarily for tests)."""
        fut = self._futures.get(job_id)
        if fut:
            fut.result(timeout=timeout)
        return self.store.get_job(job_id)

    def run_job_sync(self, job_id: str, arg_str: str = "", mode: str = "adapter") -> dict[str, Any]:
        """Execute a job synchronously and persist results to SQLite."""
        job = self.store.get_job(job_id)
        if not job:
            raise ValueError(f"Job not found: {job_id}")

        client = self.store.get_client(job["client_id"])
        if not client:
            self.store.update_job(
                job_id,
                status="failed",
                exit_code=1,
                stderr="Client record no longer exists.",
                finished_at=utc_now_iso(),
            )
            return self.store.get_job(job_id)  # type: ignore[return-value]

        self.store.update_job(job_id, status="running", started_at=utc_now_iso())

        if mode == "cli":
            cli_path = shutil.which(job["tool"])
            if cli_path:
                try:
                    parsed_args = shlex.split(arg_str) if arg_str else []
                    proc = subprocess.run(
                        [cli_path, *parsed_args],
                        capture_output=True,
                        text=True,
                        timeout=20,
                        check=False,
                    )
                    parsed_json: dict[str, Any] = {}
                    try:
                        parsed_json = json.loads(proc.stdout)
                        if not isinstance(parsed_json, dict):
                            parsed_json = {"output": parsed_json}
                    except json.JSONDecodeError:
                        parsed_json = {"raw_lines": len(proc.stdout.splitlines())}

                    status = "succeeded" if proc.returncode == 0 else "failed"
                    summary = (
                        f"{job['tool']} CLI exited with code {proc.returncode}"
                        if proc.stdout.strip() or proc.stderr.strip()
                        else f"{job['tool']} CLI completed ({status})"
                    )
                    self.store.update_job(
                        job_id,
                        mode="cli",
                        status=status,
                        exit_code=proc.returncode,
                        summary=summary,
                        stdout=proc.stdout,
                        stderr=proc.stderr,
                        result=parsed_json,
                        finished_at=utc_now_iso(),
                    )
                    self.store.recompute_client_health(client["id"])
                    return self.store.get_job(job_id)  # type: ignore[return-value]
                except Exception as exc:  # pragma: no cover - defensive fallback
                    self.store.update_job(
                        job_id,
                        mode="cli",
                        status="failed",
                        exit_code=1,
                        summary=f"CLI execution error: {exc}",
                        stderr=str(exc),
                        finished_at=utc_now_iso(),
                    )
                    return self.store.get_job(job_id)  # type: ignore[return-value]

        # Built-in simulation adapter
        if self.simulated_delay > 0:
            time.sleep(self.simulated_delay)

        outcome = self._run_adapter(client, job["tool"], arg_str)
        self.store.update_job(
            job_id,
            mode="adapter",
            status=outcome["status"],
            exit_code=outcome["exit_code"],
            summary=outcome["summary"],
            stdout=outcome["stdout"],
            stderr=outcome.get("stderr", ""),
            result=outcome["result"],
            finished_at=utc_now_iso(),
        )
        self.store.recompute_client_health(client["id"])
        return self.store.get_job(job_id)  # type: ignore[return-value]

    def _run_adapter(self, client: dict[str, Any], tool: str, arg_str: str) -> dict[str, Any]:
        domain = client["domain"]
        cid = client["id"]

        if tool == "msp-snap":
            return {
                "status": "succeeded",
                "exit_code": 0,
                "summary": f"Captured endpoint & network flight record for {domain} (0.0% loss, 16ms p95).",
                "stdout": (
                    f"[msp-snap] Target: {domain} ({arg_str})\n"
                    f"  DNS Resolve: 14ms | Gateway RTT: 8.2ms | TLS Handshake: 24ms\n"
                    f"  Packet Loss: 0.00% | Active Sockets: 42 | Snapshot saved."
                ),
                "result": {"domain": domain, "rtt_ms": 8.2, "packet_loss_pct": 0.0, "tls_ms": 24},
            }

        if tool == "dns-flightcheck":
            checks = self.store.list_cutover_checks(cid)
            for chk in checks:
                if chk["phase"] == "dns-mx" and chk["status"] == "pending":
                    self.store.update_cutover_check_status(
                        cid, chk["id"], status="pass", latency_ms=24, detail="Verified by dns-flightcheck"
                    )
            return {
                "status": "succeeded",
                "exit_code": 0,
                "summary": f"DNS flightcheck complete for {domain}: MX, DKIM, and DMARC verified.",
                "stdout": (
                    f"[dns-flightcheck] Domain: {domain}\n"
                    f"  MX: mail.{domain} -> PASS (21ms)\n"
                    f"  SPF: v=spf1 include:_spf.{domain} -all -> PASS\n"
                    f"  DMARC: p=reject; pct=100 -> PASS"
                ),
                "result": {"domain": domain, "mx": "pass", "spf": "pass", "dmarc": "reject"},
            }

        if tool == "iam-blast":
            graph = self.store.get_iam_graph(cid)
            nodes = graph.get("nodes", [])
            if not nodes:
                graph = {
                    "nodes": [
                        {"id": "usr-admin", "label": f"admin@{domain}", "type": "user", "risk": "medium", "tier": 0, "detail": "Tenant admin"},
                        {"id": "grp-admins", "label": "SG-Tenant-Admins", "type": "group", "risk": "medium", "tier": 1, "detail": "PIM-protected group"},
                        {"id": "role-ga", "label": "Global Administrator", "type": "role", "risk": "high", "tier": 2, "detail": "Full tenant control"},
                        {"id": "app-m365", "label": "M365 Tenant", "type": "app", "risk": "medium", "tier": 3, "detail": "Core SaaS suite"},
                    ],
                    "edges": [
                        {"source": "usr-admin", "target": "grp-admins", "relation": "member_of", "critical": False},
                        {"source": "grp-admins", "target": "role-ga", "relation": "assigned_role", "critical": True},
                        {"source": "role-ga", "target": "app-m365", "relation": "owns", "critical": True},
                    ],
                    "blast_paths": [
                        {
                            "id": f"bp-{cid}-1",
                            "severity": "medium",
                            "title": f"admin@{domain} -> Global Administrator -> M365 Tenant",
                            "hops": [f"admin@{domain}", "SG-Tenant-Admins", "Global Administrator", "M365 Tenant"],
                            "remediation": "Enforce FIDO2 + PIM just-in-time activation.",
                        }
                    ],
                }
                self.store.upsert_iam_graph(cid, graph)
            crit_count = sum(1 for n in graph["nodes"] if n.get("risk") == "critical")
            return {
                "status": "succeeded",
                "exit_code": 0,
                "summary": f"IAM blast-radius scan complete: {len(graph['nodes'])} nodes, {crit_count} critical principals.",
                "stdout": (
                    f"[iam-blast] Tenant: {domain}\n"
                    f"  Nodes: {len(graph['nodes'])} | Edges: {len(graph['edges'])}\n"
                    f"  Critical Principals: {crit_count} | Blast Paths: {len(graph.get('blast_paths', []))}"
                ),
                "result": {
                    "domain": domain,
                    "nodes": len(graph["nodes"]),
                    "edges": len(graph["edges"]),
                    "critical_nodes": crit_count,
                },
            }

        if tool == "restore-prove":
            return {
                "status": "succeeded",
                "exit_code": 0,
                "summary": f"Backup restore proof verified for {domain} (RTO 198s, Ed25519 signature valid).",
                "stdout": (
                    f"[restore-prove] Client: {client['name']}\n"
                    f"  Snapshot: snap-latest-{cid} | Checksum: SHA256 OK\n"
                    f"  Measured RTO: 198s (SLA <= 600s) | Signature: Ed25519 VALID"
                ),
                "result": {"rto_seconds": 198, "sla_seconds": 600, "signature_valid": True},
            }

        if tool == "cutover-ops":
            checks = self.store.list_cutover_checks(cid)
            if not checks:
                self.store.upsert_cutover_check(
                    client_id=cid,
                    phase="pre-flight",
                    name="Baseline Config Snapshot",
                    target=domain,
                    status="pass",
                    latency_ms=19,
                    detail="Initial snapshot captured",
                )
                checks = self.store.list_cutover_checks(cid)
            fail_count = sum(1 for c in checks if c["status"] == "fail")
            warn_count = sum(1 for c in checks if c["status"] == "warn")
            pass_count = sum(1 for c in checks if c["status"] == "pass")
            status = "failed" if fail_count > 0 else "succeeded"
            exit_code = 2 if fail_count > 0 else 0
            return {
                "status": status,
                "exit_code": exit_code,
                "summary": f"Cutover validation: {pass_count} pass, {warn_count} warn, {fail_count} fail.",
                "stdout": (
                    f"[cutover-ops] Validated {len(checks)} cutover probes for {domain}\n"
                    f"  PASS: {pass_count} | WARN: {warn_count} | FAIL: {fail_count}"
                ),
                "stderr": f"{fail_count} cutover probe(s) failing." if fail_count > 0 else "",
                "result": {"pass": pass_count, "warn": warn_count, "fail": fail_count},
            }

        if tool == "runbook-ops":
            return {
                "status": "succeeded",
                "exit_code": 0,
                "summary": f"Runbook dry-run plan complete for {domain}: 5 idempotent steps, 0 drift.",
                "stdout": (
                    f"[runbook-ops] Playbook dry-run for {domain}\n"
                    f"  1. Assert TLS 1.3 baseline -> NO-OP\n"
                    f"  2. Verify break-glass FIDO2 -> NO-OP\n"
                    f"  3. Sync PSA ticket note -> READY"
                ),
                "result": {"steps": 5, "drift": 0, "dry_run": True},
            }

        # msp-evidence
        return {
            "status": "succeeded",
            "exit_code": 0,
            "summary": f"Compliance evidence bundle collected for {domain} (CIS v8 IG1: 89% coverage).",
            "stdout": (
                f"[msp-evidence] Collecting controls for {client['name']} ({domain})\n"
                f"  CIS v8 IG1: 50/56 controls passing (89%)\n"
                f"  Evidence bundle signed and archived."
            ),
            "result": {"framework": "CIS v8 IG1", "passed": 50, "total": 56, "score_pct": 89},
        }
