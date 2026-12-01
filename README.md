# MSP Command Center

[![CI](https://github.com/Kaathihan/msp-command-center/actions/workflows/ci.yml/badge.svg)](https://github.com/Kaathihan/msp-command-center/actions/workflows/ci.yml)
[![CodeQL](https://github.com/Kaathihan/msp-command-center/actions/workflows/codeql.yml/badge.svg)](https://github.com/Kaathihan/msp-command-center/actions/workflows/codeql.yml)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/hero-dark.svg">
  <img alt="msp-command-center preview" src="assets/hero-light.svg" width="100%">
</picture>

A self-hosted, zero-dependency, single-command web application and REST API that unifies the MSP operational toolkit (`msp-snap`, `dns-flightcheck`, `iam-blast`, `restore-prove`, `cutover-ops`, `runbook-ops`, `msp-evidence`) into a multi-client operations dashboard with live job execution, interactive IAM blast-radius visualization, cutover status boards, and downloadable client HTML/Markdown reports.

## Why It Exists

Managed Service Providers (MSPs) routinely juggle fragmented point scripts for tenant diagnostics, DNS/MX pre-checks, IAM privilege audits, backup restore proofs, and migration cutovers. **MSP Command Center** consolidates those workflows into a single, air-gap-friendly local control plane with persistent SQLite state, asynchronous job tracking, and executive-ready client reporting—requiring zero third-party runtime packages.

## Architecture

```mermaid
flowchart LR
    UI["Offline Dark-Mode Web UI<br/>(index.html, app.js, styles.css)"] -->|HTTP / JSON| Server["ThreadingHTTPServer<br/>(server.py + api.py)"]
    Server --> Store["SQLite Store<br/>(clients, jobs, iam_graphs, cutover_checks)"]
    Server --> Runner["Async ToolRunner<br/>(ThreadPoolExecutor)"]
    Runner -->|CLI on PATH| CLIs["Sibling MSP CLIs<br/>(msp-snap, dns-flightcheck, iam-blast, ...)"]
    Runner -->|Fallback| Adapters["Built-in Deterministic<br/>Simulation Adapters"]
    Server --> Reports["Report Engine<br/>(HTML & Markdown Exports)"]
```

## Core Capabilities

- **Multi-Client Fleet Dashboard**: Track health scores, tiers, tags, open cutover failures, and recent tool runs across all managed clients.
- **Asynchronous Tool Runner & Job Queue**: Execute any of the 7 MSP toolkit modules via local CLI binaries (when available on `PATH`) or built-in deterministic adapters, with live `stdout`, `stderr`, and structured JSON inspection stored in SQLite.
- **Interactive IAM Blast-Radius Graph**: Layered SVG visualization (`Principals -> Groups -> Roles -> Apps/Resources`) highlighting critical privilege-escalation paths and remediation guidance.
- **Cutover Live-Status Board**: Phase-grouped (`pre-flight`, `dns-mx`, `firewall-nat`, `validation`) check board with interactive status updates and automatic client health recomputation.
- **Executive Client Reports**: Downloadable, self-contained HTML and Markdown reports via `/api/clients/<id>/report?format=html|md`.

## Field Use Cases

1. **Weekend M365 / DNS Cutover War Room**
   - **Problem**: During a multi-client email and firewall cutover, engineers track MX pre-checks, NAT rules, and post-cutover validation across spreadsheets while leadership asks for live status.
   - **Command**: Launch `.venv/bin/msp-command-center serve --init-demo --db msp.db`, open the client's Cutover Live-Status Board, or query/update checks via `PATCH /api/clients/<id>/cutover/<check_id>`.
   - **Outcome**: Phase-grouped checks (`pre-flight`, `dns-mx`, `firewall-nat`, `validation`) update client health scores automatically and export an executive HTML/Markdown report in one click.

2. **Pre-Audit IAM Blast-Radius Triage**
   - **Problem**: A client security review flags over-privileged service principals, but raw JSON role dumps make it hard to explain lateral escalation paths to non-technical stakeholders.
   - **Command**: Enqueue an `iam-blast` run via `POST /api/jobs` (or the UI runner) and inspect `GET /api/clients/<id>/iam`.
   - **Outcome**: The interactive layered SVG graph (`Principals -> Groups -> Roles -> Apps/Resources`) pinpoints critical privilege-escalation paths and surfaces actionable remediation guidance.

3. **Air-Gapped Client Onboarding & Evidence Packaging**
   - **Problem**: Regulated clients require repeatable baseline diagnostics (`msp-snap`, `dns-flightcheck`, `restore-prove`) on an isolated jump box without installing external Python packages.
   - **Command**: Run `.venv/bin/msp-command-center serve --host 127.0.0.1 --port 8080 --db client-audit.db` and export `/api/clients/<id>/report?format=md`.
   - **Outcome**: All job `stdout`/`stderr` and structured JSON outputs persist in local SQLite (`client-audit.db`) with a downloadable Markdown/HTML evidence bundle.

## Installation

Requires Python 3.11 or newer.

### Linux / macOS

```bash
git clone https://github.com/Kaathihan/msp-command-center.git && cd msp-command-center
python3 -m venv .venv
.venv/bin/pip install -e .
```

### Windows (PowerShell)

```powershell
git clone https://github.com/Kaathihan/msp-command-center.git; cd msp-command-center
python -m venv .venv
.venv\Scripts\pip install -e .
```

## Quickstart & Usage

### 1. Seed the Demo Database & Launch the Dashboard

```bash
# Seed 4 realistic MSP clients, IAM graphs, jobs, and cutover checks
.venv/bin/msp-command-center init-demo --db msp.db

# Start the web UI and REST API
.venv/bin/msp-command-center serve --host 127.0.0.1 --port 8080 --db msp.db
```

Or initialize and serve in a single command:

```bash
.venv/bin/msp-command-center serve --init-demo --db msp.db
```

Then open `http://127.0.0.1:8080` in your browser.

### Sample CLI Output

```text
$ .venv/bin/msp-command-center init-demo --db msp.db
Seeded 'msp.db': 4 clients, 7 jobs, 4 IAM graphs, 18 cutover checks.
```

### CLI Reference

- `msp-command-center init-demo [--db msp.db] [--reset]` — Seed SQLite database with realistic MSP demo fixtures (`--reset` clears existing data first).
- `msp-command-center serve [--host 127.0.0.1] [--port 8080] [--db msp.db] [--init-demo] [--quiet]` — Start the local web UI and REST API server.

## REST API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Server health & SQLite path |
| `GET` | `/api/summary` | Fleet KPIs, tool catalog, recent jobs |
| `GET` / `POST` | `/api/clients` | List or create managed clients |
| `GET` / `PATCH` / `DELETE` | `/api/clients/<id>` | Client detail, update, or delete |
| `GET` | `/api/clients/<id>/iam` | IAM blast-radius graph JSON |
| `GET` / `POST` | `/api/clients/<id>/cutover` | List or add cutover checks |
| `PATCH` | `/api/clients/<id>/cutover/<check_id>` | Update cutover check status |
| `GET` | `/api/clients/<id>/report?format=html\|md` | Download client report |
| `GET` / `POST` | `/api/jobs` | List or enqueue tool runs (`202 Accepted`) |
| `GET` | `/api/jobs/<id>` | Inspect job status, logs, and JSON result |

## Live UI Screenshot

![msp-command-center UI](assets/ui-preview.png)

## Runnable Examples

- [examples/demo.sh](examples/demo.sh) — Executable bash script to seed demo data, start the local server, check `/api/health`, and export a client report.
- [examples/demo.ps1](examples/demo.ps1) — Windows PowerShell equivalent.
- [examples/sample-report.md](examples/sample-report.md) — Sample executive Markdown report generated from `/api/clients/acme-fin/report?format=md`.

## Testing

Install development dependencies and run the test suite:

```bash
.venv/bin/pip install -e ".[dev]"
.venv/bin/pytest -v
```

## Security

See [SECURITY.md](SECURITY.md) for the threat model, security controls, known limits, and private vulnerability reporting.
