# Security Policy — msp-command-center

## What needs protecting

`msp-command-center` is a self-hosted web application and REST API (`ThreadingHTTPServer`) that orchestrates sibling MSP CLIs (`msp-snap`, `dns-flightcheck`, `iam-blast`, etc.) via `ThreadPoolExecutor`, stores client/job data in SQLite, and serves an interactive web dashboard and downloadable reports.

- **Assets at risk:** Local host execution (via `runner.py` CLI dispatch), client records and job outputs in SQLite, browser session/DOM integrity, and local network exposure.
- **Threat actors & vectors:** Command injection through API job parameters passed to sibling CLIs; Cross-Site Scripting (XSS) in the dashboard UI or HTML reports; Cross-Site Request Forgery (CSRF) / DNS rebinding if bound beyond loopback; SQL injection in `store.py`; unauthenticated API access if exposed on `0.0.0.0`.

## Security controls

| Control | How it works | Framework mapping |
|---|---|---|
| Strict CLI tool allowlist & no `shell=True` (`runner.py`) | Dispatches only known sibling MSP CLI commands using argument arrays, preventing arbitrary shell execution. | OWASP A03 (Command Injection) |
| Parameterized SQLite queries (`store.py`) | All client, job, IAM graph, and cutover persistence uses parameterized queries. | OWASP A03 (SQL Injection) |
| Security headers & safe DOM rendering (`server.py`, UI) | Applies defensive HTTP headers (CSP, `X-Content-Type-Options`) and avoids unsafe HTML injection in the web UI. | OWASP A03 (XSS), A05 |
| Zero external runtime dependencies | Built on Python 3.11+ standard library only. | OWASP A06, SLSA |
| CI/CD & supply-chain hardening | SHA-pinned GitHub Actions, `permissions: {}` default-deny, `persist-credentials: false`, CodeQL (`security-extended`), and Dependabot 7-day cooldown. | SLSA, OWASP A05 / A06 |

## Secrets & credentials handling

`msp-command-center` has no built-in user authentication. Bind only to `127.0.0.1` (loopback) for local use, or place it behind an authenticating reverse proxy (e.g., mTLS or OIDC/SSO) if accessed over a network.

## Known limits

- No built-in multi-user authentication or RBAC — anyone able to reach the bound HTTP port can view client data and enqueue jobs.
- SQLite database and job artifacts are stored unencrypted on local disk.
- Intended for single-operator / trusted-host local operations.

## Reporting a vulnerability

Please report security vulnerabilities privately via GitHub Security Advisories rather than opening a public issue:

- **Private advisory:** https://github.com/Kaathihan/msp-command-center/security/advisories/new
