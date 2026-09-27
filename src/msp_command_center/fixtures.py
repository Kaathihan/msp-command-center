"""Realistic MSP demo fixtures for clients, jobs, IAM graphs, and cutover boards."""

from __future__ import annotations

from typing import Any

from msp_command_center.store import Store


DEMO_CLIENTS: list[dict[str, Any]] = [
    {
        "id": "acme-fin",
        "name": "Acme Financial Group",
        "domain": "acmefinancial.example",
        "tier": "regulated",
        "primary_contact": "Elena Vance <evance@acmefinancial.example>",
        "tags": ["SOC2", "M365-E5", "Azure-Hybrid"],
        "notes": "Quarterly firewall & SPF cutover scheduled; payroll service principal under review.",
    },
    {
        "id": "northstar-med",
        "name": "Northstar Medical Clinic",
        "domain": "northstarmed.example",
        "tier": "regulated",
        "primary_contact": "Dr. Marcus Chen <mchen@northstarmed.example>",
        "tags": ["HIPAA", "CIS-IG1", "Intune"],
        "notes": "All backup restore proofs verified with Ed25519 signatures.",
    },
    {
        "id": "vanguard-mfg",
        "name": "Vanguard Manufacturing",
        "domain": "vanguardmfg.example",
        "tier": "midmarket",
        "primary_contact": "Sonia Patel <spatel@vanguardmfg.example>",
        "tags": ["SD-WAN", "OT-Segregation", "Cutover-Active"],
        "notes": "Active WAN2 cutover in progress; stale contractor permissions flagged by iam-blast.",
    },
    {
        "id": "cobalt-logistics",
        "name": "Cobalt Logistics",
        "domain": "cobaltlogistics.example",
        "tier": "enterprise",
        "primary_contact": "Devon Brooks <dbrooks@cobaltlogistics.example>",
        "tags": ["Multi-Site", "BGP", "Zero-Trust"],
        "notes": "Multi-region fleet healthy; routine msp-snap and runbook-ops validation.",
    },
]


def _build_iam_graphs() -> dict[str, dict[str, Any]]:
    return {
        "acme-fin": {
            "nodes": [
                {"id": "usr-svc-payroll", "label": "svc-payroll-sync", "type": "user", "risk": "critical", "tier": 0, "detail": "Service principal with non-expiring secret"},
                {"id": "usr-jdoe", "label": "j.doe@acme", "type": "user", "risk": "medium", "tier": 0, "detail": "Finance IT Specialist"},
                {"id": "grp-fin-ops", "label": "SG-Finance-Ops", "type": "group", "risk": "high", "tier": 1, "detail": "Nested group with legacy Azure AD sync"},
                {"id": "grp-it-admins", "label": "SG-Tier2-Admins", "type": "group", "risk": "high", "tier": 1, "detail": "Eligible PIM group"},
                {"id": "role-ga", "label": "Global Administrator", "type": "role", "risk": "critical", "tier": 2, "detail": "Full tenant control"},
                {"id": "role-sec", "label": "Security Reader", "type": "role", "risk": "low", "tier": 2, "detail": "Read-only posture visibility"},
                {"id": "app-erp", "label": "NetSuite ERP SSO", "type": "app", "risk": "critical", "tier": 3, "detail": "Payroll & GL production app"},
                {"id": "res-kv", "label": "kv-acme-prod", "type": "resource", "risk": "high", "tier": 3, "detail": "Azure Key Vault storing signing keys"},
            ],
            "edges": [
                {"source": "usr-svc-payroll", "target": "grp-fin-ops", "relation": "member_of", "critical": True},
                {"source": "grp-fin-ops", "target": "grp-it-admins", "relation": "nested_in", "critical": True},
                {"source": "grp-it-admins", "target": "role-ga", "relation": "assigned_role", "critical": True},
                {"source": "role-ga", "target": "app-erp", "relation": "owns", "critical": True},
                {"source": "role-ga", "target": "res-kv", "relation": "owns", "critical": True},
                {"source": "usr-jdoe", "target": "role-sec", "relation": "assigned_role", "critical": False},
                {"source": "role-sec", "target": "app-erp", "relation": "reads", "critical": False},
            ],
            "blast_paths": [
                {
                    "id": "bp-acme-1",
                    "severity": "critical",
                    "title": "svc-payroll-sync -> Global Administrator -> NetSuite ERP & Key Vault",
                    "hops": ["svc-payroll-sync", "SG-Finance-Ops", "SG-Tier2-Admins", "Global Administrator", "kv-acme-prod"],
                    "remediation": "Remove SG-Finance-Ops nesting from SG-Tier2-Admins and migrate svc-payroll-sync to managed identity.",
                }
            ],
        },
        "northstar-med": {
            "nodes": [
                {"id": "usr-mchen", "label": "m.chen@northstar", "type": "user", "risk": "low", "tier": 0, "detail": "Medical Director (MFA Enforced)"},
                {"id": "usr-breakglass", "label": "bg-admin-01", "type": "user", "risk": "medium", "tier": 0, "detail": "FIDO2 hardware key break-glass account"},
                {"id": "grp-hipaa", "label": "SG-HIPAA-Operators", "type": "group", "risk": "low", "tier": 1, "detail": "Conditional Access enforced"},
                {"id": "role-intune", "label": "Intune Administrator", "type": "role", "risk": "medium", "tier": 2, "detail": "Endpoint compliance management"},
                {"id": "role-ga-ns", "label": "Global Administrator", "type": "role", "risk": "medium", "tier": 2, "detail": "Break-glass only"},
                {"id": "app-ehr", "label": "EHR Cloud Portal", "type": "app", "risk": "low", "tier": 3, "detail": "HIPAA-audited clinical portal"},
            ],
            "edges": [
                {"source": "usr-mchen", "target": "grp-hipaa", "relation": "member_of", "critical": False},
                {"source": "grp-hipaa", "target": "role-intune", "relation": "assigned_role", "critical": False},
                {"source": "role-intune", "target": "app-ehr", "relation": "manages_devices", "critical": False},
                {"source": "usr-breakglass", "target": "role-ga-ns", "relation": "assigned_role", "critical": False},
            ],
            "blast_paths": [
                {
                    "id": "bp-ns-1",
                    "severity": "low",
                    "title": "Minimal Blast Radius (FIDO2 + PIM enforced)",
                    "hops": ["SG-HIPAA-Operators", "Intune Administrator", "EHR Cloud Portal"],
                    "remediation": "Maintain quarterly FIDO2 break-glass test.",
                }
            ],
        },
        "vanguard-mfg": {
            "nodes": [
                {"id": "usr-contractor", "label": "ext-vendor-hvac", "type": "user", "risk": "critical", "tier": 0, "detail": "Stale external contractor (last login 94d ago)"},
                {"id": "usr-spatel", "label": "s.patel@vanguard", "type": "user", "risk": "low", "tier": 0, "detail": "IT Manager"},
                {"id": "grp-vendor", "label": "SG-Vendor-Access", "type": "group", "risk": "high", "tier": 1, "detail": "Over-permissioned vendor group"},
                {"id": "grp-m365", "label": "SG-M365-Admins", "type": "group", "risk": "critical", "tier": 1, "detail": "Direct role assignment without PIM"},
                {"id": "role-exch", "label": "Exchange Administrator", "type": "role", "risk": "critical", "tier": 2, "detail": "Mail flow & transport rules"},
                {"id": "role-spo", "label": "SharePoint Administrator", "type": "role", "risk": 2 if False else "high", "tier": 2, "detail": "All CAD & IP repositories"},
                {"id": "res-cad", "label": "SPO-Engineering-CAD", "type": "resource", "risk": "critical", "tier": 3, "detail": "Proprietary manufacturing schematics"},
                {"id": "app-mail", "label": "M365 Exchange Online", "type": "app", "risk": "high", "tier": 3, "detail": "Corporate email & vendor invoicing"},
            ],
            "edges": [
                {"source": "usr-contractor", "target": "grp-vendor", "relation": "member_of", "critical": True},
                {"source": "grp-vendor", "target": "grp-m365", "relation": "nested_in", "critical": True},
                {"source": "grp-m365", "target": "role-exch", "relation": "assigned_role", "critical": True},
                {"source": "grp-m365", "target": "role-spo", "relation": "assigned_role", "critical": True},
                {"source": "role-exch", "target": "app-mail", "relation": "owns", "critical": True},
                {"source": "role-spo", "target": "res-cad", "relation": "owns", "critical": True},
                {"source": "usr-spatel", "target": "grp-m365", "relation": "member_of", "critical": False},
            ],
            "blast_paths": [
                {
                    "id": "bp-vg-1",
                    "severity": "critical",
                    "title": "ext-vendor-hvac -> Exchange & SharePoint Admin -> Engineering CAD",
                    "hops": ["ext-vendor-hvac", "SG-Vendor-Access", "SG-M365-Admins", "SharePoint Administrator", "SPO-Engineering-CAD"],
                    "remediation": "Disable ext-vendor-hvac immediately and decouple SG-Vendor-Access from SG-M365-Admins.",
                }
            ],
        },
        "cobalt-logistics": {
            "nodes": [
                {"id": "usr-dbrooks", "label": "d.brooks@cobalt", "type": "user", "risk": "low", "tier": 0, "detail": "Principal NetOps"},
                {"id": "grp-netops", "label": "SG-NetOps-ZeroTrust", "type": "group", "risk": "low", "tier": 1, "detail": "Hardware-token protected"},
                {"id": "role-net", "label": "Network Administrator", "type": "role", "risk": "medium", "tier": 2, "detail": "SD-WAN & BGP policy control"},
                {"id": "res-sdwan", "label": "SDWAN-Global-Fabric", "type": "resource", "risk": "medium", "tier": 3, "detail": "14 distribution hubs"},
            ],
            "edges": [
                {"source": "usr-dbrooks", "target": "grp-netops", "relation": "member_of", "critical": False},
                {"source": "grp-netops", "target": "role-net", "relation": "assigned_role", "critical": False},
                {"source": "role-net", "target": "res-sdwan", "relation": "manages", "critical": False},
            ],
            "blast_paths": [
                {
                    "id": "bp-cb-1",
                    "severity": "low",
                    "title": "Scoped NetOps RBAC",
                    "hops": ["d.brooks@cobalt", "SG-NetOps-ZeroTrust", "Network Administrator", "SDWAN-Global-Fabric"],
                    "remediation": "No action required; PIM approval active.",
                }
            ],
        },
    }


def _build_cutover_checks() -> list[dict[str, Any]]:
    return [
        # Acme Financial
        {"client_id": "acme-fin", "phase": "pre-flight", "name": "Config Snapshot Backup", "target": "fw-acme-edge-01", "status": "pass", "latency_ms": 42, "detail": "Pre-cutover config archived to vault"},
        {"client_id": "acme-fin", "phase": "dns-mx", "name": "SPF Lookup Budget", "target": "acmefinancial.example", "status": "warn", "latency_ms": 118, "detail": "9 of 10 recursive DNS lookups used"},
        {"client_id": "acme-fin", "phase": "dns-mx", "name": "DMARC Enforcement", "target": "_dmarc.acmefinancial.example", "status": "pass", "latency_ms": 34, "detail": "p=reject; pct=100"},
        {"client_id": "acme-fin", "phase": "firewall-nat", "name": "IPsec Tunnel Primary", "target": "203.0.113.10", "status": "pass", "latency_ms": 19, "detail": "IKEv2 SA established"},
        {"client_id": "acme-fin", "phase": "validation", "name": "SQL-PROD-02 Restore Proof", "target": "restore-prove", "status": "warn", "latency_ms": 340, "detail": "RTO 14m20s exceeds 10m SLA target"},

        # Northstar Medical
        {"client_id": "northstar-med", "phase": "pre-flight", "name": "HIPAA Backup Snapshot", "target": "ehr-db-01", "status": "pass", "latency_ms": 28, "detail": "Ed25519 proof signature valid"},
        {"client_id": "northstar-med", "phase": "dns-mx", "name": "MX & MTA-STS", "target": "northstarmed.example", "status": "pass", "latency_ms": 22, "detail": "TLS 1.3 enforced on inbound MX"},
        {"client_id": "northstar-med", "phase": "firewall-nat", "name": "Clinic VPN Failover", "target": "198.51.100.44", "status": "pass", "latency_ms": 14, "detail": "Failover < 2.1s"},
        {"client_id": "northstar-med", "phase": "validation", "name": "EHR Latency Probe", "target": "ehr.northstarmed.example", "status": "pass", "latency_ms": 31, "detail": "HTTP 200 OK"},

        # Vanguard Manufacturing
        {"client_id": "vanguard-mfg", "phase": "pre-flight", "name": "Core Switch Rollback Plan", "target": "sw-plant-core-01", "status": "pass", "latency_ms": 15, "detail": "Rollback checkpoint staged"},
        {"client_id": "vanguard-mfg", "phase": "dns-mx", "name": "Internal Split-DNS", "target": "plant.vanguardmfg.example", "status": "pass", "latency_ms": 11, "detail": "Zone serial 2026120102 synced"},
        {"client_id": "vanguard-mfg", "phase": "firewall-nat", "name": "WAN2 NAT Hairpin", "target": "192.0.2.88", "status": "fail", "latency_ms": 490, "detail": "Packet drop on TCP/443 hairpin from OT VLAN"},
        {"client_id": "vanguard-mfg", "phase": "firewall-nat", "name": "BGP Peer Hold-Time", "target": "AS65102", "status": "warn", "latency_ms": 87, "detail": "Flap detected 12m ago; prefix count nominal"},
        {"client_id": "vanguard-mfg", "phase": "validation", "name": "ERP MES Reachability", "target": "mes.vanguardmfg.example", "status": "pending", "latency_ms": 0, "detail": "Awaiting WAN2 NAT fix"},

        # Cobalt Logistics
        {"client_id": "cobalt-logistics", "phase": "pre-flight", "name": "SD-WAN Policy Diff", "target": "hub-us-east", "status": "pass", "latency_ms": 21, "detail": "0 unintended ACL changes"},
        {"client_id": "cobalt-logistics", "phase": "dns-mx", "name": "DNSSEC Chain", "target": "cobaltlogistics.example", "status": "pass", "latency_ms": 18, "detail": "DS + RRSIG valid"},
        {"client_id": "cobalt-logistics", "phase": "firewall-nat", "name": "Hub-to-Hub Mesh", "target": "10.240.0.1", "status": "pass", "latency_ms": 12, "detail": "All 14 hubs green"},
        {"client_id": "cobalt-logistics", "phase": "validation", "name": "WMS API Synthetic", "target": "wms.cobaltlogistics.example", "status": "pass", "latency_ms": 27, "detail": "99.98% 24h availability"},
    ]


def _build_seed_jobs() -> list[dict[str, Any]]:
    return [
        {
            "id": "job-seed-acme-dns",
            "client_id": "acme-fin",
            "tool": "dns-flightcheck",
            "command": "dns-flightcheck audit --domain acmefinancial.example --json",
            "mode": "adapter",
            "status": "succeeded",
            "exit_code": 0,
            "summary": "SPF lookup count at 9/10 (warn); DMARC p=reject verified.",
            "stdout": "[dns-flightcheck] Auditing acmefinancial.example\n  MX: mail.acmefinancial.example (prio 10) PASS\n  SPF: 9/10 recursive lookups WARN\n  DMARC: v=DMARC1; p=reject; rua=mailto:sec@acmefinancial.example PASS",
            "result": {"domain": "acmefinancial.example", "spf_lookups": 9, "spf_limit": 10, "dmarc": "reject", "dkim": "valid"},
            "created_at": "2026-12-01T10:15:00Z",
            "started_at": "2026-12-01T10:15:01Z",
            "finished_at": "2026-12-01T10:15:02Z",
        },
        {
            "id": "job-seed-acme-iam",
            "client_id": "acme-fin",
            "tool": "iam-blast",
            "command": "iam-blast analyze --tenant acmefinancial.example",
            "mode": "adapter",
            "status": "succeeded",
            "exit_code": 0,
            "summary": "1 critical blast-radius path via svc-payroll-sync -> Global Administrator.",
            "stdout": "[iam-blast] Graph loaded: 8 nodes, 7 edges\n[CRITICAL] svc-payroll-sync -> SG-Finance-Ops -> SG-Tier2-Admins -> Global Administrator",
            "result": {"critical_paths": 1, "high_risk_nodes": 3, "total_nodes": 8},
            "created_at": "2026-12-01T10:20:00Z",
            "started_at": "2026-12-01T10:20:01Z",
            "finished_at": "2026-12-01T10:20:02Z",
        },
        {
            "id": "job-seed-ns-restore",
            "client_id": "northstar-med",
            "tool": "restore-prove",
            "command": "restore-prove verify --target ehr-db-01 --sign",
            "mode": "adapter",
            "status": "succeeded",
            "exit_code": 0,
            "summary": "Backup verified in 4m12s RTO; Ed25519 certificate issued.",
            "stdout": "[restore-prove] Mounting snapshot snap-20261201-ehr...\n[restore-prove] Checksum SHA256 verified. RTO: 252s\n[restore-prove] Ed25519 signature: ed25519:9f82c1...a4b0 VALID",
            "result": {"rto_seconds": 252, "sla_seconds": 600, "signature_valid": True, "framework": "HIPAA"},
            "created_at": "2026-12-01T09:40:00Z",
            "started_at": "2026-12-01T09:40:01Z",
            "finished_at": "2026-12-01T09:40:03Z",
        },
        {
            "id": "job-seed-vg-cutover",
            "client_id": "vanguard-mfg",
            "tool": "cutover-ops",
            "command": "cutover-ops validate --site plant-01",
            "mode": "adapter",
            "status": "failed",
            "exit_code": 2,
            "summary": "WAN2 NAT hairpin check failed (TCP/443 drop from OT VLAN).",
            "stdout": "[cutover-ops] Running 5 cutover probes for vanguardmfg.example...\n  PASS Core Switch Rollback Plan\n  PASS Internal Split-DNS\n  FAIL WAN2 NAT Hairpin (192.0.2.88:443 timeout)",
            "stderr": "ERROR: 1 critical cutover probe failed; rollback gate held.",
            "result": {"passed": 2, "warn": 1, "failed": 1, "pending": 1},
            "created_at": "2026-12-01T11:05:00Z",
            "started_at": "2026-12-01T11:05:01Z",
            "finished_at": "2026-12-01T11:05:03Z",
        },
        {
            "id": "job-seed-vg-evidence",
            "client_id": "vanguard-mfg",
            "tool": "msp-evidence",
            "command": "msp-evidence collect --framework cis-ig1",
            "mode": "adapter",
            "status": "succeeded",
            "exit_code": 0,
            "summary": "CIS v8 IG1 readiness 71% — 2 MFA & vendor offboarding gaps.",
            "stdout": "[msp-evidence] Collecting CIS v8 IG1 controls...\n  Controls Passed: 40/56 (71%)\n  Gap 1: Stale external vendor account (ext-vendor-hvac)\n  Gap 2: PIM not enforced on SG-M365-Admins",
            "result": {"framework": "CIS v8 IG1", "score_pct": 71, "gaps": 2},
            "created_at": "2026-12-01T11:10:00Z",
            "started_at": "2026-12-01T11:10:01Z",
            "finished_at": "2026-12-01T11:10:02Z",
        },
        {
            "id": "job-seed-cb-snap",
            "client_id": "cobalt-logistics",
            "tool": "msp-snap",
            "command": "msp-snap capture --hub hub-us-east",
            "mode": "adapter",
            "status": "succeeded",
            "exit_code": 0,
            "summary": "Endpoint & BGP telemetry captured; 0 packet loss across 14 hubs.",
            "stdout": "[msp-snap] Capturing network flight record for cobaltlogistics.example...\n  Latency p95: 12.4ms | Packet Loss: 0.00% | DNS: 18ms",
            "result": {"latency_p95_ms": 12.4, "packet_loss_pct": 0.0, "hubs_healthy": 14},
            "created_at": "2026-12-01T11:30:00Z",
            "started_at": "2026-12-01T11:30:01Z",
            "finished_at": "2026-12-01T11:30:02Z",
        },
        {
            "id": "job-seed-cb-runbook",
            "client_id": "cobalt-logistics",
            "tool": "runbook-ops",
            "command": "runbook-ops plan --playbook zero-trust-rotate.yaml",
            "mode": "adapter",
            "status": "succeeded",
            "exit_code": 0,
            "summary": "Dry-run plan verified (4 idempotent steps, 0 drift).",
            "stdout": "[runbook-ops] Dry-run plan for cobaltlogistics.example:\n  Step 1: Verify break-glass FIDO2 keys -> NO-OP\n  Step 2: Rotate SD-WAN API token -> PLANNED\n  Step 3: Export PSA ticket note -> READY",
            "result": {"steps": 4, "drift_detected": 0, "approval_required": False},
            "created_at": "2026-12-01T11:45:00Z",
            "started_at": "2026-12-01T11:45:01Z",
            "finished_at": "2026-12-01T11:45:02Z",
        },
    ]


def seed_demo_data(store: Store, *, reset: bool = False) -> dict[str, int]:
    """Populate the SQLite store with realistic multi-client MSP demo data."""
    if reset:
        store.clear_all()
    elif store.list_clients():
        return {"clients": 0, "jobs": 0, "iam_graphs": 0, "cutover_checks": 0}

    for client in DEMO_CLIENTS:
        store.create_client(
            client_id=client["id"],
            name=client["name"],
            domain=client["domain"],
            tier=client["tier"],
            primary_contact=client["primary_contact"],
            tags=client["tags"],
            notes=client["notes"],
        )

    iam_graphs = _build_iam_graphs()
    for cid, graph in iam_graphs.items():
        store.upsert_iam_graph(cid, graph)

    checks = _build_cutover_checks()
    for chk in checks:
        store.upsert_cutover_check(**chk)

    jobs = _build_seed_jobs()
    for job in jobs:
        store.create_job(
            job_id=job["id"],
            client_id=job["client_id"],
            tool=job["tool"],
            command=job["command"],
            mode=job["mode"],
            status=job["status"],
            exit_code=job["exit_code"],
            summary=job["summary"],
            stdout=job["stdout"],
            stderr=job.get("stderr", ""),
            result=job["result"],
            created_at=job["created_at"],
            started_at=job["started_at"],
            finished_at=job["finished_at"],
        )

    for client in DEMO_CLIENTS:
        store.recompute_client_health(client["id"])

    return {
        "clients": len(DEMO_CLIENTS),
        "jobs": len(jobs),
        "iam_graphs": len(iam_graphs),
        "cutover_checks": len(checks),
    }
