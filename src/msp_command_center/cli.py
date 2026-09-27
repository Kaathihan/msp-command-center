"""CLI entrypoint for MSP Command Center."""

from __future__ import annotations

import argparse
import sys

from msp_command_center import __version__
from msp_command_center.fixtures import seed_demo_data
from msp_command_center.server import run_server
from msp_command_center.store import Store


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="msp-command-center",
        description="Self-hosted multi-client MSP Command Center web app and REST API.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    subparsers = parser.add_subparsers(dest="command", required=True)

    init_p = subparsers.add_parser("init-demo", help="Initialize SQLite database with realistic MSP demo data.")
    init_p.add_argument("--db", default="msp.db", help="Path to SQLite database file (default: msp.db)")
    init_p.add_argument("--reset", action="store_true", help="Clear existing data before seeding demo fixtures.")

    serve_p = subparsers.add_parser("serve", help="Start the MSP Command Center web server.")
    serve_p.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    serve_p.add_argument("--port", type=int, default=8080, help="Bind port (default: 8080)")
    serve_p.add_argument("--db", default="msp.db", help="Path to SQLite database file (default: msp.db)")
    serve_p.add_argument("--init-demo", action="store_true", help="Seed demo data if the database is empty.")
    serve_p.add_argument("--quiet", action="store_true", help="Suppress HTTP access logs.")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "init-demo":
        store = Store(args.db)
        try:
            counts = seed_demo_data(store, reset=args.reset)
        finally:
            store.close()
        if counts["clients"] == 0:
            print(f"Database '{args.db}' already contains clients (use --reset to overwrite).")
        else:
            print(
                f"Seeded '{args.db}': {counts['clients']} clients, {counts['jobs']} jobs, "
                f"{counts['iam_graphs']} IAM graphs, {counts['cutover_checks']} cutover checks."
            )
        return 0

    if args.command == "serve":
        if args.init_demo:
            store = Store(args.db)
            try:
                seed_demo_data(store, reset=False)
            finally:
                store.close()
        run_server(host=args.host, port=args.port, db_path=args.db, quiet=args.quiet)
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
