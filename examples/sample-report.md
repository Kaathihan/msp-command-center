# MSP Executive Operations Report — Acme Financial Group

- **Client ID:** `acme-fin`
- **Domain:** `acmefinancial.example`
- **Tier:** `regulated`
- **Health Score:** **54/100** (`CRITICAL`)
- **Primary Contact:** Elena Vance <evance@acmefinancial.example>
- **Generated:** 2026-12-01T19:36:18Z

## 1. Cutover Readiness Summary

- **Pass:** 3 | **Warn:** 2 | **Fail:** 0 | **Total Checks:** 5

| Phase | Check | Target | Status | Latency | Detail |
| :--- | :--- | :--- | :--- | ---: | :--- |
| dns-mx | DMARC Enforcement | `_dmarc.acmefinancial.example` | **PASS** | 34 ms | p=reject; pct=100 |
| dns-mx | SPF Lookup Budget | `acmefinancial.example` | **WARN** | 118 ms | 9 of 10 recursive DNS lookups used |
| firewall-nat | IPsec Tunnel Primary | `203.0.113.10` | **PASS** | 19 ms | IKEv2 SA established |
| pre-flight | Config Snapshot Backup | `fw-acme-edge-01` | **PASS** | 42 ms | Pre-cutover config archived to vault |
| validation | SQL-PROD-02 Restore Proof | `restore-prove` | **WARN** | 340 ms | RTO 14m20s exceeds 10m SLA target |

## 2. IAM Blast-Radius Analysis

- **Graph Nodes:** 8 | **Critical Nodes:** 3

### [CRITICAL] svc-payroll-sync -> Global Administrator -> NetSuite ERP & Key Vault
- **Path:** `svc-payroll-sync -> SG-Finance-Ops -> SG-Tier2-Admins -> Global Administrator -> kv-acme-prod`
- **Remediation:** Remove SG-Finance-Ops nesting from SG-Tier2-Admins and migrate svc-payroll-sync to managed identity.

## 3. Recent Tool Runs

| Timestamp | Tool | Mode | Status | Summary |
| :--- | :--- | :--- | :--- | :--- |
| 2026-12-01T10:20:00Z | `iam-blast` | adapter | **SUCCEEDED** | 1 critical blast-radius path via svc-payroll-sync -> Global Administrator. |
| 2026-12-01T10:15:00Z | `dns-flightcheck` | adapter | **SUCCEEDED** | SPF lookup count at 9/10 (warn); DMARC p=reject verified. |
