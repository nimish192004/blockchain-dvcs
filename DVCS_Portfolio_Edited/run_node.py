from __future__ import annotations

import argparse

from dvcs.node.server import run_server


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a DVCS node server.")
    parser.add_argument("--repo", default="node_repo", help="Path to the node repository directory")
    parser.add_argument("--host", default="0.0.0.0", help="Host to bind")
    parser.add_argument("--port", type=int, default=8000, help="Port to bind")
    parser.add_argument(
        "--peer",
        action="append",
        default=[],
        help="Peer base URL, for example http://127.0.0.1:8001",
    )
    args = parser.parse_args()

    run_server(
        repo_path=args.repo,
        host=args.host,
        port=args.port,
        peers=args.peer,
    )


if __name__ == "__main__":
    main()
