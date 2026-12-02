# msp-command-center

[![CI](https://github.com/Kaathihan/msp-command-center/actions/workflows/ci.yml/badge.svg)](https://github.com/Kaathihan/msp-command-center/actions/workflows/ci.yml)
[![CodeQL](https://github.com/Kaathihan/msp-command-center/actions/workflows/codeql.yml/badge.svg)](https://github.com/Kaathihan/msp-command-center/actions/workflows/codeql.yml)

Local web UI and REST API that brings the seven MSP toolkit CLIs (`msp-snap`, `dns-flightcheck`, `iam-blast`, `restore-prove`, `cutover-ops`, `runbook-ops`, `msp-evidence`) into one dashboard. Built on the Python 3.11+ standard library with SQLite state and deterministic fallback adapters, so it runs on air-gapped jump boxes without third-party runtime packages.

![msp-command-center UI](assets/ui-preview.png)

## What it covers

- Multi-client fleet view tracking health scores, tiers, tags, open cutover failures, and recent tool runs.
- Async job queue (`ThreadPoolExecutor`) running sibling CLIs on `PATH` or built-in fallback adapters, saving `stdout`, `stderr`, and JSON output to SQLite.
- Layered SVG IAM blast-radius graph (`Principals -> Groups -> Roles -> Apps/Resources`) showing privilege-escalation paths.
- Phase-grouped cutover board (`pre-flight`, `dns-mx`, `firewall-nat`, `validation`) and downloadable HTML/Markdown client reports.

## Setup

Requires Python 3.11 or newer.

```bash
# macOS / Linux
git clone https://github.com/Kaathihan/msp-command-center.git && cd msp-command-center
python3 -m venv .venv
.venv/bin/pip install -e .
```

```powershell
# Windows (PowerShell)
git clone https://github.com/Kaathihan/msp-command-center.git; cd msp-command-center
python -m venv .venv
.venv\Scripts\pip install -e .
```

## Usage

Seed demo clients, IAM graphs, jobs, and cutover checks, then start the server on `http://127.0.0.1:8080`:

```bash
.venv/bin/msp-command-center serve --init-demo --db msp.db
```

CLI subcommands:

- `msp-command-center init-demo [--db msp.db] [--reset]` (seed demo fixtures; `--reset` clears existing data first)
- `msp-command-center serve [--host 127.0.0.1] [--port 8080] [--db msp.db] [--init-demo] [--quiet]`

REST API endpoints:

- `GET /api/health` and `GET /api/summary` (server status, fleet KPIs, tool catalog, recent jobs)
- `GET` / `POST /api/clients` and `GET` / `PATCH` / `DELETE /api/clients/<id>`
- `GET /api/clients/<id>/iam` (IAM blast-radius graph JSON)
- `GET` / `POST /api/clients/<id>/cutover` and `PATCH /api/clients/<id>/cutover/<check_id>`
- `GET /api/clients/<id>/report?format=html|md` (download client report)
- `GET` / `POST /api/jobs` (`202 Accepted`) and `GET /api/jobs/<id>`

Runnable examples: [examples/demo.sh](examples/demo.sh), [examples/demo.ps1](examples/demo.ps1), and [examples/sample-report.md](examples/sample-report.md).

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

## Tests

```bash
.venv/bin/pip install -e ".[dev]"
.venv/bin/pytest -v
```

Currently 12 tests pass (`pytest -q`).

## Security

See [SECURITY.md](SECURITY.md) for the threat model, security controls, known limits, and vulnerability reporting.
