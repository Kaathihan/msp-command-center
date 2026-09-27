"""Client-ready HTML and Markdown report generation."""

from __future__ import annotations

import html
from typing import Any

from msp_command_center.store import utc_now_iso


def generate_markdown_report(
    client: dict[str, Any],
    jobs: list[dict[str, Any]],
    iam_graph: dict[str, Any],
    cutover_checks: list[dict[str, Any]],
) -> str:
    """Generate a clean Markdown executive summary report for a client."""
    generated_at = utc_now_iso()
    nodes = iam_graph.get("nodes", [])
    blast_paths = iam_graph.get("blast_paths", [])
    pass_cnt = sum(1 for c in cutover_checks if c["status"] == "pass")
    warn_cnt = sum(1 for c in cutover_checks if c["status"] == "warn")
    fail_cnt = sum(1 for c in cutover_checks if c["status"] == "fail")

    lines = [
        f"# MSP Executive Operations Report — {client['name']}",
        "",
        f"- **Client ID:** `{client['id']}`",
        f"- **Domain:** `{client['domain']}`",
        f"- **Tier:** `{client['tier']}`",
        f"- **Health Score:** **{client['health_score']}/100** (`{client['status'].upper()}`)",
        f"- **Primary Contact:** {client.get('primary_contact') or 'N/A'}",
        f"- **Generated:** {generated_at}",
        "",
        "## 1. Cutover Readiness Summary",
        "",
        f"- **Pass:** {pass_cnt} | **Warn:** {warn_cnt} | **Fail:** {fail_cnt} | **Total Checks:** {len(cutover_checks)}",
        "",
    ]

    if cutover_checks:
        lines.extend(
            [
                "| Phase | Check | Target | Status | Latency | Detail |",
                "| :--- | :--- | :--- | :--- | ---: | :--- |",
            ]
        )
        for chk in cutover_checks:
            lines.append(
                f"| {chk['phase']} | {chk['name']} | `{chk['target']}` | "
                f"**{chk['status'].upper()}** | {chk['latency_ms']} ms | {chk['detail']} |"
            )
        lines.append("")

    lines.extend(
        [
            "## 2. IAM Blast-Radius Analysis",
            "",
            f"- **Graph Nodes:** {len(nodes)} | **Critical Nodes:** "
            f"{sum(1 for n in nodes if n.get('risk') == 'critical')}",
            "",
        ]
    )

    if blast_paths:
        for bp in blast_paths:
            hops = " -> ".join(bp.get("hops", []))
            lines.append(f"### [{bp.get('severity', 'info').upper()}] {bp.get('title', 'Blast Path')}")
            lines.append(f"- **Path:** `{hops}`")
            lines.append(f"- **Remediation:** {bp.get('remediation', 'Review privileges.')}")
            lines.append("")
    else:
        lines.append("_No high-risk blast paths recorded._\n")

    lines.extend(["## 3. Recent Tool Runs", ""])
    if jobs:
        lines.extend(
            [
                "| Timestamp | Tool | Mode | Status | Summary |",
                "| :--- | :--- | :--- | :--- | :--- |",
            ]
        )
        for job in jobs[:15]:
            lines.append(
                f"| {job['created_at']} | `{job['tool']}` | {job['mode']} | "
                f"**{job['status'].upper()}** | {job['summary']} |"
            )
    else:
        lines.append("_No tool runs recorded yet._")

    lines.append("")
    return "\n".join(lines)


def generate_html_report(
    client: dict[str, Any],
    jobs: list[dict[str, Any]],
    iam_graph: dict[str, Any],
    cutover_checks: list[dict[str, Any]],
) -> str:
    """Generate a self-contained, print-friendly HTML executive report."""
    generated_at = html.escape(utc_now_iso())
    name = html.escape(client["name"])
    domain = html.escape(client["domain"])
    tier = html.escape(client["tier"])
    contact = html.escape(client.get("primary_contact") or "N/A")
    status = html.escape(client["status"].upper())
    score = int(client["health_score"])

    nodes = iam_graph.get("nodes", [])
    blast_paths = iam_graph.get("blast_paths", [])
    pass_cnt = sum(1 for c in cutover_checks if c["status"] == "pass")
    warn_cnt = sum(1 for c in cutover_checks if c["status"] == "warn")
    fail_cnt = sum(1 for c in cutover_checks if c["status"] == "fail")
    crit_iam = sum(1 for n in nodes if n.get("risk") == "critical")

    score_color = "#10b981" if score >= 85 else ("#f59e0b" if score >= 65 else "#ef4444")

    check_rows = "\n".join(
        f"<tr>"
        f"<td>{html.escape(c['phase'])}</td>"
        f"<td>{html.escape(c['name'])}</td>"
        f"<td><code>{html.escape(c['target'])}</code></td>"
        f"<td><span class='badge badge-{html.escape(c['status'])}'>{html.escape(c['status'].upper())}</span></td>"
        f"<td>{int(c['latency_ms'])} ms</td>"
        f"<td>{html.escape(c['detail'])}</td>"
        f"</tr>"
        for c in cutover_checks
    ) or "<tr><td colspan='6'>No cutover checks recorded.</td></tr>"

    blast_cards = "\n".join(
        f"<div class='card'>"
        f"<div class='card-title'><span class='badge badge-{html.escape(bp.get('severity', 'medium'))}'>"
        f"{html.escape(bp.get('severity', 'medium').upper())}</span> {html.escape(bp.get('title', ''))}</div>"
        f"<p><strong>Path:</strong> <code>{html.escape(' -> '.join(bp.get('hops', [])))}</code></p>"
        f"<p><strong>Remediation:</strong> {html.escape(bp.get('remediation', ''))}</p>"
        f"</div>"
        for bp in blast_paths
    ) or "<p class='muted'>No critical blast paths detected.</p>"

    job_rows = "\n".join(
        f"<tr>"
        f"<td>{html.escape(j['created_at'])}</td>"
        f"<td><code>{html.escape(j['tool'])}</code></td>"
        f"<td>{html.escape(j['mode'])}</td>"
        f"<td><span class='badge badge-{html.escape(j['status'])}'>{html.escape(j['status'].upper())}</span></td>"
        f"<td>{html.escape(j['summary'])}</td>"
        f"</tr>"
        for j in jobs[:15]
    ) or "<tr><td colspan='5'>No tool runs recorded.</td></tr>"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>MSP Operations Report — {name}</title>
  <style>
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      color: #0f172a;
      background: #f8fafc;
      margin: 0;
      padding: 32px;
      line-height: 1.5;
    }}
    .container {{
      max-width: 980px;
      margin: 0 auto;
      background: #ffffff;
      border: 1px solid #e2e8f0;
      border-radius: 12px;
      padding: 32px;
      box-shadow: 0 4px 20px rgba(15, 23, 42, 0.05);
    }}
    header {{
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      border-bottom: 2px solid #e2e8f0;
      padding-bottom: 20px;
      margin-bottom: 24px;
    }}
    h1 {{ margin: 0 0 6px 0; font-size: 24px; }}
    h2 {{ margin: 28px 0 12px 0; font-size: 18px; border-bottom: 1px solid #e2e8f0; padding-bottom: 6px; }}
    .meta {{ color: #475569; font-size: 14px; }}
    .score-box {{
      text-align: right;
      padding: 12px 18px;
      border-radius: 10px;
      background: #f1f5f9;
      border: 1px solid #cbd5e1;
    }}
    .score-num {{ font-size: 28px; font-weight: 700; color: {score_color}; }}
    .kpis {{
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      gap: 12px;
      margin-bottom: 20px;
    }}
    .kpi {{
      background: #f8fafc;
      border: 1px solid #e2e8f0;
      border-radius: 8px;
      padding: 12px 14px;
    }}
    .kpi-label {{ font-size: 12px; color: #64748b; text-transform: uppercase; letter-spacing: 0.04em; }}
    .kpi-value {{ font-size: 22px; font-weight: 700; margin-top: 4px; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
    th, td {{ text-align: left; padding: 10px 8px; border-bottom: 1px solid #e2e8f0; }}
    th {{ color: #475569; font-weight: 600; background: #f8fafc; }}
    code {{ background: #f1f5f9; padding: 2px 5px; border-radius: 4px; font-size: 12px; }}
    .badge {{
      display: inline-block;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 11px;
      font-weight: 700;
    }}
    .badge-pass, .badge-succeeded, .badge-low {{ background: #dcfce7; color: #166534; }}
    .badge-warn, .badge-medium, .badge-pending {{ background: #fef3c7; color: #92400e; }}
    .badge-fail, .badge-failed, .badge-critical, .badge-high {{ background: #fee2e2; color: #991b1b; }}
    .card {{
      border: 1px solid #e2e8f0;
      border-radius: 8px;
      padding: 14px;
      margin-bottom: 12px;
      background: #f8fafc;
    }}
    .card-title {{ font-weight: 600; margin-bottom: 6px; }}
    .muted {{ color: #64748b; }}
    @media print {{
      body {{ background: #fff; padding: 0; }}
      .container {{ border: none; box-shadow: none; padding: 0; }}
    }}
  </style>
</head>
<body>
  <div class="container">
    <header>
      <div>
        <h1>MSP Operations Report — {name}</h1>
        <div class="meta">Domain: <code>{domain}</code> &bull; Tier: <code>{tier}</code> &bull; Contact: {contact}</div>
        <div class="meta">Generated: {generated_at}</div>
      </div>
      <div class="score-box">
        <div class="kpi-label">Health Score</div>
        <div class="score-num">{score}/100</div>
        <div class="meta">{status}</div>
      </div>
    </header>

    <div class="kpis">
      <div class="kpi"><div class="kpi-label">Cutover Pass</div><div class="kpi-value">{pass_cnt}</div></div>
      <div class="kpi"><div class="kpi-label">Cutover Warn</div><div class="kpi-value">{warn_cnt}</div></div>
      <div class="kpi"><div class="kpi-label">Cutover Fail</div><div class="kpi-value">{fail_cnt}</div></div>
      <div class="kpi"><div class="kpi-label">Critical IAM Nodes</div><div class="kpi-value">{crit_iam}</div></div>
    </div>

    <h2>1. Cutover Readiness Board</h2>
    <table>
      <thead>
        <tr><th>Phase</th><th>Check</th><th>Target</th><th>Status</th><th>Latency</th><th>Detail</th></tr>
      </thead>
      <tbody>{check_rows}</tbody>
    </table>

    <h2>2. IAM Blast-Radius Findings</h2>
    {blast_cards}

    <h2>3. Recent Tool Executions</h2>
    <table>
      <thead>
        <tr><th>Timestamp</th><th>Tool</th><th>Mode</th><th>Status</th><th>Summary</th></tr>
      </thead>
      <tbody>{job_rows}</tbody>
    </table>
  </div>
</body>
</html>
"""
