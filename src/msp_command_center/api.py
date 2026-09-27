"""REST API router for MSP Command Center."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs, urlparse

from msp_command_center import __version__
from msp_command_center.reports import generate_html_report, generate_markdown_report
from msp_command_center.runner import TOOL_IDS, ToolRunner, get_tool_catalog
from msp_command_center.store import Store


@dataclass
class APIResponse:
    """Structured HTTP response returned by API route handlers."""

    status: int
    body: bytes
    content_type: str = "application/json; charset=utf-8"
    headers: dict[str, str] | None = None


def _json_response(status: int, payload: Any) -> APIResponse:
    return APIResponse(
        status=status,
        body=json.dumps(payload, indent=2).encode("utf-8"),
        content_type="application/json; charset=utf-8",
    )


def _error(status: int, message: str) -> APIResponse:
    return _json_response(status, {"error": message})


def handle_api_request(
    *,
    method: str,
    raw_path: str,
    body_bytes: bytes,
    store: Store,
    runner: ToolRunner,
) -> APIResponse:
    """Dispatch an /api/* HTTP request and return an APIResponse."""
    parsed = urlparse(raw_path)
    path = parsed.path.rstrip("/") or "/"
    query = parse_qs(parsed.query)
    parts = [p for p in path.split("/") if p]

    payload: dict[str, Any] = {}
    if body_bytes:
        try:
            decoded = json.loads(body_bytes.decode("utf-8"))
            if not isinstance(decoded, dict):
                return _error(400, "JSON body must be an object.")
            payload = decoded
        except (UnicodeDecodeError, json.JSONDecodeError):
            return _error(400, "Invalid JSON request body.")

    # GET /api/health
    if parts == ["api", "health"]:
        if method != "GET":
            return _error(405, "Method not allowed.")
        return _json_response(
            200,
            {"status": "ok", "version": __version__, "db_path": store.db_path},
        )

    # GET /api/summary
    if parts == ["api", "summary"]:
        if method != "GET":
            return _error(405, "Method not allowed.")
        summary = store.get_dashboard_summary()
        summary["tools"] = get_tool_catalog()
        return _json_response(200, summary)

    # GET /api/tools
    if parts == ["api", "tools"]:
        if method != "GET":
            return _error(405, "Method not allowed.")
        return _json_response(200, {"tools": get_tool_catalog()})

    # /api/clients
    if parts == ["api", "clients"]:
        if method == "GET":
            return _json_response(200, {"clients": store.list_clients()})
        if method == "POST":
            name = str(payload.get("name", "")).strip()
            domain = str(payload.get("domain", "")).strip()
            if not name or not domain:
                return _error(400, "Fields 'name' and 'domain' are required.")
            client = store.create_client(
                name=name,
                domain=domain,
                tier=str(payload.get("tier", "midmarket")).strip() or "midmarket",
                primary_contact=str(payload.get("primary_contact", "")).strip(),
                tags=payload.get("tags") if isinstance(payload.get("tags"), list) else [],
                notes=str(payload.get("notes", "")).strip(),
            )
            return _json_response(201, {"client": client})
        return _error(405, "Method not allowed.")

    # /api/clients/<id>...
    if len(parts) >= 3 and parts[0] == "api" and parts[1] == "clients":
        client_id = parts[2]
        client = store.get_client(client_id)
        if not client:
            return _error(404, f"Client '{client_id}' not found.")

        # /api/clients/<id>
        if len(parts) == 3:
            if method == "GET":
                return _json_response(
                    200,
                    {
                        "client": client,
                        "jobs": store.list_jobs(client_id=client_id, limit=30),
                        "iam_graph": store.get_iam_graph(client_id),
                        "cutover_checks": store.list_cutover_checks(client_id),
                    },
                )
            if method == "PATCH":
                updated = store.update_client(client_id, **payload)
                return _json_response(200, {"client": updated})
            if method == "DELETE":
                store.delete_client(client_id)
                return _json_response(200, {"deleted": client_id})
            return _error(405, "Method not allowed.")

        # /api/clients/<id>/iam
        if len(parts) == 4 and parts[3] == "iam":
            if method != "GET":
                return _error(405, "Method not allowed.")
            return _json_response(200, store.get_iam_graph(client_id))

        # /api/clients/<id>/cutover
        if len(parts) == 4 and parts[3] == "cutover":
            if method == "GET":
                return _json_response(200, {"checks": store.list_cutover_checks(client_id)})
            if method == "POST":
                name = str(payload.get("name", "")).strip()
                phase = str(payload.get("phase", "pre-flight")).strip()
                target = str(payload.get("target", client["domain"])).strip()
                if not name:
                    return _error(400, "Field 'name' is required.")
                chk = store.upsert_cutover_check(
                    client_id=client_id,
                    phase=phase,
                    name=name,
                    target=target,
                    status=str(payload.get("status", "pending")),
                    latency_ms=int(payload.get("latency_ms", 0)),
                    detail=str(payload.get("detail", "")),
                )
                store.recompute_client_health(client_id)
                return _json_response(201, {"check": chk})
            return _error(405, "Method not allowed.")

        # /api/clients/<id>/cutover/<check_id>
        if len(parts) == 5 and parts[3] == "cutover":
            if method != "PATCH":
                return _error(405, "Method not allowed.")
            check_id = parts[4]
            status = str(payload.get("status", "")).strip()
            if status not in {"pass", "warn", "fail", "pending"}:
                return _error(400, "Status must be one of: pass, warn, fail, pending.")
            updated_chk = store.update_cutover_check_status(
                client_id,
                check_id,
                status=status,
                detail=payload.get("detail"),
                latency_ms=payload.get("latency_ms"),
            )
            if not updated_chk:
                return _error(404, f"Cutover check '{check_id}' not found.")
            return _json_response(200, {"check": updated_chk})

        # /api/clients/<id>/report?format=html|md
        if len(parts) == 4 and parts[3] == "report":
            if method != "GET":
                return _error(405, "Method not allowed.")
            fmt = (query.get("format", ["html"])[0] or "html").lower()
            jobs = store.list_jobs(client_id=client_id, limit=30)
            iam_graph = store.get_iam_graph(client_id)
            checks = store.list_cutover_checks(client_id)

            if fmt in {"md", "markdown"}:
                md = generate_markdown_report(client, jobs, iam_graph, checks)
                return APIResponse(
                    status=200,
                    body=md.encode("utf-8"),
                    content_type="text/markdown; charset=utf-8",
                    headers={
                        "Content-Disposition": f'attachment; filename="{client_id}-report.md"'
                    },
                )
            if fmt == "html":
                html_doc = generate_html_report(client, jobs, iam_graph, checks)
                return APIResponse(
                    status=200,
                    body=html_doc.encode("utf-8"),
                    content_type="text/html; charset=utf-8",
                    headers={
                        "Content-Disposition": f'attachment; filename="{client_id}-report.html"'
                    },
                )
            return _error(400, "Unsupported report format. Use 'html' or 'md'.")

    # /api/jobs
    if parts == ["api", "jobs"]:
        if method == "GET":
            client_id = query.get("client_id", [None])[0]
            tool = query.get("tool", [None])[0]
            status = query.get("status", [None])[0]
            limit = int(query.get("limit", ["50"])[0])
            return _json_response(
                200,
                {
                    "jobs": store.list_jobs(
                        client_id=client_id, tool=tool, status=status, limit=limit
                    )
                },
            )
        if method == "POST":
            client_id = str(payload.get("client_id", "")).strip()
            tool = str(payload.get("tool", "")).strip()
            args = str(payload.get("args", "")).strip()
            mode = str(payload.get("mode", "auto")).strip() or "auto"
            if not client_id or not tool:
                return _error(400, "Fields 'client_id' and 'tool' are required.")
            if tool not in TOOL_IDS:
                return _error(400, f"Unknown tool '{tool}'.")
            if not store.get_client(client_id):
                return _error(404, f"Client '{client_id}' not found.")
            job = runner.enqueue_job(client_id=client_id, tool=tool, args=args, mode=mode)
            return _json_response(202, {"job": job})
        return _error(405, "Method not allowed.")

    # /api/jobs/<id>
    if len(parts) == 3 and parts[0] == "api" and parts[1] == "jobs":
        if method != "GET":
            return _error(405, "Method not allowed.")
        job = store.get_job(parts[2])
        if not job:
            return _error(404, f"Job '{parts[2]}' not found.")
        return _json_response(200, {"job": job})

    return _error(404, f"API endpoint '{path}' not found.")
