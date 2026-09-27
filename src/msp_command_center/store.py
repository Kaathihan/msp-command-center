"""SQLite persistence layer for MSP Command Center."""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now_iso() -> str:
    """Return an ISO-8601 UTC timestamp string."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _slugify(value: str) -> str:
    cleaned = "".join(ch.lower() if ch.isalnum() else "-" for ch in value.strip())
    parts = [part for part in cleaned.split("-") if part]
    return "-".join(parts) or f"client-{uuid.uuid4().hex[:6]}"


class Store:
    """Thread-safe SQLite store for clients, jobs, IAM graphs, and cutover checks."""

    def __init__(self, db_path: str | Path = "msp.db") -> None:
        self.db_path = str(db_path)
        self._lock = threading.RLock()
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA foreign_keys = ON;")
            if self.db_path != ":memory:":
                self._conn.execute("PRAGMA journal_mode = WAL;")
        self.init_schema()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def init_schema(self) -> None:
        """Create database tables and indexes if they do not exist."""
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS clients (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    domain TEXT NOT NULL,
                    tier TEXT NOT NULL DEFAULT 'midmarket',
                    primary_contact TEXT NOT NULL DEFAULT '',
                    health_score INTEGER NOT NULL DEFAULT 100,
                    status TEXT NOT NULL DEFAULT 'healthy',
                    tags_json TEXT NOT NULL DEFAULT '[]',
                    notes TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    client_id TEXT NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
                    tool TEXT NOT NULL,
                    command TEXT NOT NULL,
                    mode TEXT NOT NULL DEFAULT 'adapter',
                    status TEXT NOT NULL DEFAULT 'queued',
                    exit_code INTEGER,
                    summary TEXT NOT NULL DEFAULT '',
                    stdout TEXT NOT NULL DEFAULT '',
                    stderr TEXT NOT NULL DEFAULT '',
                    result_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    started_at TEXT,
                    finished_at TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_jobs_client_created
                    ON jobs(client_id, created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_jobs_status
                    ON jobs(status);

                CREATE TABLE IF NOT EXISTS iam_graphs (
                    client_id TEXT PRIMARY KEY REFERENCES clients(id) ON DELETE CASCADE,
                    graph_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS cutover_checks (
                    id TEXT PRIMARY KEY,
                    client_id TEXT NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
                    phase TEXT NOT NULL,
                    name TEXT NOT NULL,
                    target TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    latency_ms INTEGER NOT NULL DEFAULT 0,
                    detail TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_cutover_client
                    ON cutover_checks(client_id, phase);
                """
            )
            self._conn.commit()

    def clear_all(self) -> None:
        """Remove all rows from all tables (used for demo resets and tests)."""
        with self._lock:
            self._conn.executescript(
                """
                DELETE FROM cutover_checks;
                DELETE FROM iam_graphs;
                DELETE FROM jobs;
                DELETE FROM clients;
                """
            )
            self._conn.commit()

    # ------------------------------------------------------------------
    # Clients
    # ------------------------------------------------------------------

    def _row_to_client(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "name": row["name"],
            "domain": row["domain"],
            "tier": row["tier"],
            "primary_contact": row["primary_contact"],
            "health_score": row["health_score"],
            "status": row["status"],
            "tags": json.loads(row["tags_json"] or "[]"),
            "notes": row["notes"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def list_clients(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM clients ORDER BY health_score ASC, name ASC"
            ).fetchall()
            clients = [self._row_to_client(r) for r in rows]
            for client in clients:
                cid = client["id"]
                job_row = self._conn.execute(
                    "SELECT COUNT(*) AS cnt FROM jobs WHERE client_id = ?", (cid,)
                ).fetchone()
                fail_row = self._conn.execute(
                    "SELECT COUNT(*) AS cnt FROM cutover_checks WHERE client_id = ? AND status = 'fail'",
                    (cid,),
                ).fetchone()
                client["job_count"] = job_row["cnt"] if job_row else 0
                client["failed_cutover_checks"] = fail_row["cnt"] if fail_row else 0
            return clients

    def get_client(self, client_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM clients WHERE id = ?", (client_id,)
            ).fetchone()
            return self._row_to_client(row) if row else None

    def create_client(
        self,
        *,
        name: str,
        domain: str,
        tier: str = "midmarket",
        primary_contact: str = "",
        health_score: int = 100,
        status: str = "healthy",
        tags: list[str] | None = None,
        notes: str = "",
        client_id: str | None = None,
    ) -> dict[str, Any]:
        now = utc_now_iso()
        cid = client_id or _slugify(name)
        with self._lock:
            existing = self._conn.execute(
                "SELECT id FROM clients WHERE id = ?", (cid,)
            ).fetchone()
            if existing:
                cid = f"{cid}-{uuid.uuid4().hex[:4]}"
            self._conn.execute(
                """
                INSERT INTO clients (
                    id, name, domain, tier, primary_contact,
                    health_score, status, tags_json, notes, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cid,
                    name.strip(),
                    domain.strip(),
                    tier.strip() or "midmarket",
                    primary_contact.strip(),
                    max(0, min(100, int(health_score))),
                    status,
                    json.dumps(tags or []),
                    notes.strip(),
                    now,
                    now,
                ),
            )
            self._conn.commit()
            return self.get_client(cid)  # type: ignore[return-value]

    def update_client(self, client_id: str, **fields: Any) -> dict[str, Any] | None:
        allowed = {
            "name",
            "domain",
            "tier",
            "primary_contact",
            "health_score",
            "status",
            "tags",
            "notes",
        }
        updates: list[str] = []
        params: list[Any] = []
        for key, value in fields.items():
            if key not in allowed or value is None:
                continue
            if key == "tags":
                updates.append("tags_json = ?")
                params.append(json.dumps(list(value)))
            elif key == "health_score":
                updates.append("health_score = ?")
                params.append(max(0, min(100, int(value))))
            else:
                updates.append(f"{key} = ?")
                params.append(value)

        if not updates:
            return self.get_client(client_id)

        updates.append("updated_at = ?")
        params.append(utc_now_iso())
        params.append(client_id)

        with self._lock:
            cur = self._conn.execute(
                f"UPDATE clients SET {', '.join(updates)} WHERE id = ?",
                params,
            )
            self._conn.commit()
            if cur.rowcount == 0:
                return None
            return self.get_client(client_id)

    def delete_client(self, client_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM clients WHERE id = ?", (client_id,))
            self._conn.commit()
            return cur.rowcount > 0

    # ------------------------------------------------------------------
    # Jobs
    # ------------------------------------------------------------------

    def _row_to_job(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "client_id": row["client_id"],
            "tool": row["tool"],
            "command": row["command"],
            "mode": row["mode"],
            "status": row["status"],
            "exit_code": row["exit_code"],
            "summary": row["summary"],
            "stdout": row["stdout"],
            "stderr": row["stderr"],
            "result": json.loads(row["result_json"] or "{}"),
            "created_at": row["created_at"],
            "started_at": row["started_at"],
            "finished_at": row["finished_at"],
        }

    def list_jobs(
        self,
        *,
        client_id: str | None = None,
        tool: str | None = None,
        status: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if client_id:
            clauses.append("client_id = ?")
            params.append(client_id)
        if tool:
            clauses.append("tool = ?")
            params.append(tool)
        if status:
            clauses.append("status = ?")
            params.append(status)

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(max(1, min(200, int(limit))))

        with self._lock:
            rows = self._conn.execute(
                f"SELECT * FROM jobs {where} ORDER BY created_at DESC, rowid DESC LIMIT ?",
                params,
            ).fetchall()
            return [self._row_to_job(r) for r in rows]

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            return self._row_to_job(row) if row else None

    def create_job(
        self,
        *,
        client_id: str,
        tool: str,
        command: str,
        mode: str = "adapter",
        status: str = "queued",
        exit_code: int | None = None,
        summary: str = "",
        stdout: str = "",
        stderr: str = "",
        result: dict[str, Any] | None = None,
        job_id: str | None = None,
        created_at: str | None = None,
        started_at: str | None = None,
        finished_at: str | None = None,
    ) -> dict[str, Any]:
        jid = job_id or f"job-{uuid.uuid4().hex[:10]}"
        now = created_at or utc_now_iso()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO jobs (
                    id, client_id, tool, command, mode, status, exit_code,
                    summary, stdout, stderr, result_json, created_at, started_at, finished_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    jid,
                    client_id,
                    tool,
                    command,
                    mode,
                    status,
                    exit_code,
                    summary,
                    stdout,
                    stderr,
                    json.dumps(result or {}),
                    now,
                    started_at,
                    finished_at,
                ),
            )
            self._conn.commit()
            return self.get_job(jid)  # type: ignore[return-value]

    def update_job(self, job_id: str, **fields: Any) -> dict[str, Any] | None:
        allowed = {
            "mode",
            "status",
            "exit_code",
            "summary",
            "stdout",
            "stderr",
            "result",
            "started_at",
            "finished_at",
        }
        updates: list[str] = []
        params: list[Any] = []
        for key, value in fields.items():
            if key not in allowed:
                continue
            if key == "result":
                updates.append("result_json = ?")
                params.append(json.dumps(value or {}))
            else:
                updates.append(f"{key} = ?")
                params.append(value)
        if not updates:
            return self.get_job(job_id)
        params.append(job_id)
        with self._lock:
            cur = self._conn.execute(
                f"UPDATE jobs SET {', '.join(updates)} WHERE id = ?",
                params,
            )
            self._conn.commit()
            if cur.rowcount == 0:
                return None
            return self.get_job(job_id)

    # ------------------------------------------------------------------
    # IAM Graph
    # ------------------------------------------------------------------

    def get_iam_graph(self, client_id: str) -> dict[str, Any]:
        with self._lock:
            row = self._conn.execute(
                "SELECT graph_json, updated_at FROM iam_graphs WHERE client_id = ?",
                (client_id,),
            ).fetchone()
            if not row:
                return {"nodes": [], "edges": [], "blast_paths": [], "updated_at": None}
            data = json.loads(row["graph_json"])
            data["updated_at"] = row["updated_at"]
            return data

    def upsert_iam_graph(self, client_id: str, graph: dict[str, Any]) -> dict[str, Any]:
        now = utc_now_iso()
        payload = {
            "nodes": graph.get("nodes", []),
            "edges": graph.get("edges", []),
            "blast_paths": graph.get("blast_paths", []),
        }
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO iam_graphs (client_id, graph_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(client_id) DO UPDATE SET
                    graph_json = excluded.graph_json,
                    updated_at = excluded.updated_at
                """,
                (client_id, json.dumps(payload), now),
            )
            self._conn.commit()
        return self.get_iam_graph(client_id)

    # ------------------------------------------------------------------
    # Cutover Checks
    # ------------------------------------------------------------------

    def _row_to_check(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "client_id": row["client_id"],
            "phase": row["phase"],
            "name": row["name"],
            "target": row["target"],
            "status": row["status"],
            "latency_ms": row["latency_ms"],
            "detail": row["detail"],
            "updated_at": row["updated_at"],
        }

    def list_cutover_checks(self, client_id: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT * FROM cutover_checks
                WHERE client_id = ?
                ORDER BY phase ASC, name ASC
                """,
                (client_id,),
            ).fetchall()
            return [self._row_to_check(r) for r in rows]

    def upsert_cutover_check(
        self,
        *,
        client_id: str,
        phase: str,
        name: str,
        target: str,
        status: str = "pending",
        latency_ms: int = 0,
        detail: str = "",
        check_id: str | None = None,
    ) -> dict[str, Any]:
        cid = check_id or f"chk-{_slugify(client_id)}-{_slugify(name)}"
        now = utc_now_iso()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO cutover_checks (
                    id, client_id, phase, name, target, status, latency_ms, detail, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    phase = excluded.phase,
                    name = excluded.name,
                    target = excluded.target,
                    status = excluded.status,
                    latency_ms = excluded.latency_ms,
                    detail = excluded.detail,
                    updated_at = excluded.updated_at
                """,
                (cid, client_id, phase, name, target, status, int(latency_ms), detail, now),
            )
            self._conn.commit()
            row = self._conn.execute(
                "SELECT * FROM cutover_checks WHERE id = ?", (cid,)
            ).fetchone()
            return self._row_to_check(row)  # type: ignore[arg-type]

    def update_cutover_check_status(
        self,
        client_id: str,
        check_id: str,
        *,
        status: str,
        detail: str | None = None,
        latency_ms: int | None = None,
    ) -> dict[str, Any] | None:
        now = utc_now_iso()
        updates = ["status = ?", "updated_at = ?"]
        params: list[Any] = [status, now]
        if detail is not None:
            updates.append("detail = ?")
            params.append(detail)
        if latency_ms is not None:
            updates.append("latency_ms = ?")
            params.append(int(latency_ms))
        params.extend([check_id, client_id])

        with self._lock:
            cur = self._conn.execute(
                f"UPDATE cutover_checks SET {', '.join(updates)} WHERE id = ? AND client_id = ?",
                params,
            )
            self._conn.commit()
            if cur.rowcount == 0:
                return None
            row = self._conn.execute(
                "SELECT * FROM cutover_checks WHERE id = ?", (check_id,)
            ).fetchone()
            self.recompute_client_health(client_id)
            return self._row_to_check(row) if row else None

    # ------------------------------------------------------------------
    # Health & Summary Aggregation
    # ------------------------------------------------------------------

    def recompute_client_health(self, client_id: str) -> dict[str, Any] | None:
        """Recompute client health score and status from checks, IAM graph, and recent jobs."""
        client = self.get_client(client_id)
        if not client:
            return None

        score = 100
        checks = self.list_cutover_checks(client_id)
        for chk in checks:
            if chk["status"] == "fail":
                score -= 14
            elif chk["status"] == "warn":
                score -= 5
            elif chk["status"] == "pending":
                score -= 2

        iam = self.get_iam_graph(client_id)
        for node in iam.get("nodes", []):
            if node.get("risk") == "critical":
                score -= 8
            elif node.get("risk") == "high":
                score -= 4

        recent_jobs = self.list_jobs(client_id=client_id, limit=10)
        for job in recent_jobs:
            if job["status"] == "failed":
                score -= 10

        score = max(15, min(100, score))
        if score >= 85:
            status = "healthy"
        elif score >= 65:
            status = "degraded"
        else:
            status = "critical"

        return self.update_client(client_id, health_score=score, status=status)

    def get_dashboard_summary(self) -> dict[str, Any]:
        clients = self.list_clients()
        jobs = self.list_jobs(limit=25)
        with self._lock:
            cutover_rows = self._conn.execute(
                "SELECT status, COUNT(*) AS cnt FROM cutover_checks GROUP BY status"
            ).fetchall()
            job_rows = self._conn.execute(
                "SELECT status, COUNT(*) AS cnt FROM jobs GROUP BY status"
            ).fetchall()

        cutover_counts = {"pass": 0, "warn": 0, "fail": 0, "pending": 0}
        for r in cutover_rows:
            if r["status"] in cutover_counts:
                cutover_counts[r["status"]] = r["cnt"]

        job_counts = {"queued": 0, "running": 0, "succeeded": 0, "failed": 0}
        for r in job_rows:
            if r["status"] in job_counts:
                job_counts[r["status"]] = r["cnt"]

        avg_health = (
            round(sum(c["health_score"] for c in clients) / len(clients))
            if clients
            else 100
        )

        return {
            "total_clients": len(clients),
            "avg_health_score": avg_health,
            "critical_clients": sum(1 for c in clients if c["status"] == "critical"),
            "degraded_clients": sum(1 for c in clients if c["status"] == "degraded"),
            "healthy_clients": sum(1 for c in clients if c["status"] == "healthy"),
            "job_counts": job_counts,
            "cutover_counts": cutover_counts,
            "recent_jobs": jobs[:10],
        }
