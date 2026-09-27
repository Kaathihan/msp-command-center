"""Tests for HTML and Markdown report generation."""

from __future__ import annotations

from msp_command_center.fixtures import seed_demo_data
from msp_command_center.reports import generate_html_report, generate_markdown_report
from msp_command_center.store import Store


def test_generate_markdown_and_html_reports(tmp_path) -> None:
    store = Store(tmp_path / "reports.db")
    seed_demo_data(store)
    try:
        client = store.get_client("acme-fin")
        assert client is not None
        jobs = store.list_jobs(client_id="acme-fin")
        iam = store.get_iam_graph("acme-fin")
        checks = store.list_cutover_checks("acme-fin")

        md = generate_markdown_report(client, jobs, iam, checks)
        assert "# MSP Executive Operations Report — Acme Financial Group" in md
        assert "svc-payroll-sync" in md
        assert "SPF Lookup Budget" in md

        html_doc = generate_html_report(client, jobs, iam, checks)
        assert "<!DOCTYPE html>" in html_doc
        assert "Acme Financial Group" in html_doc
        assert "svc-payroll-sync" in html_doc
    finally:
        store.close()


def test_html_report_escapes_untrusted_input(tmp_path) -> None:
    store = Store(tmp_path / "xss.db")
    try:
        client = store.create_client(
            name='<script>alert("xss")</script>',
            domain="evil.example",
            notes="<b>bold</b>",
        )
        html_doc = generate_html_report(client, [], {"nodes": [], "blast_paths": []}, [])
        assert "<script>alert" not in html_doc
        assert "&lt;script&gt;alert" in html_doc
    finally:
        store.close()
