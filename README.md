# MSP Command Center

A self-hosted, zero-dependency, single-command web application and REST API that unifies the MSP operational toolkit (`msp-snap`, `dns-flightcheck`, `iam-blast`, `restore-prove`, `cutover-ops`, `runbook-ops`, `msp-evidence`) into a multi-client operations dashboard with live job execution, interactive IAM blast-radius visualization, cutover status boards, and downloadable client HTML/Markdown reports.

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

## Quickstart

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"

# Initialize demo database with 4 realistic MSP clients
.venv/bin/msp-command-center init-demo --db msp.db

# Start the web UI and REST API
.venv/bin/msp-command-center serve --host 127.0.0.1 --port 8080 --db msp.db
```

Or initialize and serve in one command:

```bash
.venv/bin/msp-command-center serve --init-demo --db msp.db
```

Then open `http://127.0.0.1:8080` in your browser.

## Core Capabilities

- **Multi-Client Fleet Dashboard**: Track health scores, tiers, tags, open cutover failures, and recent tool runs across all managed clients.
- **Asynchronous Tool Runner & Job Queue**: Execute any of the 7 MSP toolkit modules via local CLI binaries (when available on `PATH`) or built-in deterministic adapters, with live `stdout`, `stderr`, and structured JSON inspection stored in SQLite.
- **Interactive IAM Blast-Radius Graph**: Layered SVG visualization (`Principals -> Groups -> Roles -> Apps/Resources`) highlighting critical privilege-escalation paths and remediation guidance.
- **Cutover Live-Status Board**: Phase-grouped (`pre-flight`, `dns-mx`, `firewall-nat`, `validation`) check board with interactive status updates and automatic client health recomputation.
- **Executive Client Reports**: Downloadable, self-contained HTML and Markdown reports via `/api/clients/<id>/report?format=html|md`.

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

## Development & Testing

```bash
.venv/bin/pytest -v
```

## Security

See [SECURITY.md](SECURITY.md) for the threat model, security controls, known limits, and private vulnerability reporting.
