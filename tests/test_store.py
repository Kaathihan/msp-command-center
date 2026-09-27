"""Tests for SQLite Store and demo fixture seeding."""

from __future__ import annotations

from msp_command_center.fixtures import seed_demo_data
from msp_command_center.store import Store


def test_store_client_crud_and_cascades(tmp_path) -> None:
    store = Store(tmp_path / "test.db")
    try:
        created = store.create_client(
            name="Horizon Biotech",
            domain="horizonbio.example",
            tier="regulated",
            tags=["HIPAA", "SOC2"],
        )
        assert created["id"] == "horizon-biotech"
        assert created["tags"] == ["HIPAA", "SOC2"]

        fetched = store.get_client("horizon-biotech")
        assert fetched is not None
        assert fetched["domain"] == "horizonbio.example"

        updated = store.update_client("horizon-biotech", notes="Updated note", health_score=82)
        assert updated is not None
        assert updated["notes"] == "Updated note"
        assert updated["health_score"] == 82

        assert store.delete_client("horizon-biotech") is True
        assert store.get_client("horizon-biotech") is None
    finally:
        store.close()


def test_seed_demo_data_and_health_recompute(tmp_path) -> None:
    store = Store(tmp_path / "demo.db")
    try:
        counts = seed_demo_data(store)
        assert counts["clients"] == 4
        assert counts["jobs"] >= 7
        assert counts["iam_graphs"] == 4
        assert counts["cutover_checks"] > 10

        # Idempotent second call without reset
        counts_again = seed_demo_data(store, reset=False)
        assert counts_again["clients"] == 0

        summary = store.get_dashboard_summary()
        assert summary["total_clients"] == 4
        assert 0 < summary["avg_health_score"] <= 100
        assert summary["cutover_counts"]["fail"] >= 1

        # Reset works cleanly
        counts_reset = seed_demo_data(store, reset=True)
        assert counts_reset["clients"] == 4
    finally:
        store.close()
