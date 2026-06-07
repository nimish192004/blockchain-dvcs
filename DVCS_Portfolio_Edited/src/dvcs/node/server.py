from __future__ import annotations

import json
import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from dvcs.node.service import NodeService


class DVCSHTTPServer(ThreadingHTTPServer):
    def server_bind(self) -> None:
        self.socket.bind(self.server_address)
        self.server_address = self.socket.getsockname()
        self.server_name = self.server_address[0] or socket.gethostname()
        self.server_port = self.server_address[1]


def run_server(
    *,
    repo_path: str | Path,
    host: str = "127.0.0.1",
    port: int = 8000,
    peers: list[str] | None = None,
) -> None:
    service = NodeService(repo_path=repo_path, host=host, port=port, peers=peers)
    web_root = Path(__file__).resolve().parents[3] / "web"

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            try:
                parsed = urlparse(self.path)
                if parsed.path == "/":
                    self._serve_static(web_root / "index.html", "text/html; charset=utf-8")
                    return
                if parsed.path == "/app.js":
                    self._serve_static(web_root / "app.js", "application/javascript; charset=utf-8")
                    return
                if parsed.path == "/styles.css":
                    self._serve_static(web_root / "styles.css", "text/css; charset=utf-8")
                    return
                if parsed.path == "/api/state":
                    self._send_json(service.node_summary())
                    return
                if parsed.path == "/api/users":
                    self._send_json({"users": service.list_users()})
                    return
                if parsed.path == "/api/branches":
                    self._send_json({"branches": service.list_branches()})
                    return
                if parsed.path == "/api/commits":
                    query = parse_qs(parsed.query)
                    branch_name = query.get("branch", [None])[0]
                    status = query.get("status", [None])[0]
                    self._send_json(
                        {
                            "commits": service.list_commits(
                                branch_name=branch_name,
                                status=status,
                            )
                        }
                    )
                    return
                if parsed.path.startswith("/api/content/"):
                    object_hash = parsed.path.split("/")[-1]
                    self._send_json(
                        {
                            "hash": object_hash,
                            "content": service.get_content(object_hash),
                            "metadata": service.get_content_metadata(object_hash),
                        }
                    )
                    return
                if parsed.path == "/api/peers":
                    self._send_json(service.list_peers())
                    return
                if parsed.path == "/api/network/snapshot":
                    self._send_json(service.network_snapshot())
                    return
                self._send_error(404, "Not found")
            except Exception as exc:
                self._send_error(400, str(exc))

        def do_POST(self) -> None:
            try:
                payload = self._read_json()
                path = urlparse(self.path).path
                if path == "/api/wallets/create":
                    self._send_error(410, "Local wallet mode has been removed. Use MetaMask.")
                    return
                if path == "/api/auth/challenge":
                    self._send_json(service.issue_challenge(str(payload["wallet_address"])))
                    return
                if path == "/api/auth/login":
                    self._send_error(410, "Local wallet login has been removed. Use MetaMask.")
                    return
                if path == "/api/auth/login-metamask":
                    self._send_json(
                        service.login_metamask(
                            wallet_address=str(payload["wallet_address"]),
                            challenge=str(payload["challenge"]),
                            signature=str(payload["signature"]),
                            recovered_address=str(payload["recovered_address"]),
                        )
                    )
                    return
                if path == "/api/users/register":
                    self._send_error(410, "Local wallet registration has been removed. Use MetaMask.")
                    return
                if path == "/api/users/register-metamask":
                    self._send_json(
                        service.register_metamask_user(
                            wallet_address=str(payload["wallet_address"]),
                            role=str(payload.get("role", "developer")),
                            weight=int(payload.get("weight", 1)),
                            display_name=str(payload.get("display_name", "")),
                            broadcast=True,
                        )
                    )
                    return
                if path == "/api/branches":
                    self._send_json(
                        service.create_branch(
                            name=str(payload["name"]),
                            from_branch=payload.get("from_branch"),
                            description=str(payload.get("description", "")),
                            consensus_type=str(payload.get("consensus_type", "simple")),
                            required_votes=(
                                int(payload["required_votes"])
                                if payload.get("required_votes") is not None
                                else None
                            ),
                            threshold=(
                                int(payload["threshold"])
                                if payload.get("threshold") is not None
                                else None
                            ),
                            vote_window_seconds=int(payload.get("vote_window_seconds", 300)),
                            eligible_voters=[
                                str(role) for role in payload.get("eligible_voters", [])
                            ],
                            broadcast=True,
                        )
                    )
                    return
                if path == "/api/commits/propose":
                    if not payload.get("wallet_address") or not payload.get("signature"):
                        self._send_error(
                            400,
                            "MetaMask commit request is missing wallet_address or signature. Refresh the page and reconnect MetaMask.",
                        )
                        return
                    self._send_json(
                        service.propose_commit_metamask(
                            wallet_address=str(payload["wallet_address"]),
                            branch_name=str(payload["branch_name"]),
                            message=str(payload["message"]),
                            content=payload.get("content", {}),
                            signature=str(payload["signature"]),
                            recovered_address=str(payload.get("recovered_address", payload["wallet_address"])),
                            timestamp=str(payload.get("timestamp", "")),
                            broadcast=True,
                        )
                    )
                    return
                if path == "/api/votes/cast":
                    if not payload.get("wallet_address") or not payload.get("signature"):
                        self._send_error(
                            400,
                            "MetaMask vote request is missing wallet_address or signature. Refresh the page and reconnect MetaMask.",
                        )
                        return
                    self._send_json(
                        service.cast_vote_metamask(
                            wallet_address=str(payload["wallet_address"]),
                            commit_id=str(payload["commit_id"]),
                            vote_choice=str(payload["vote"]),
                            signature=str(payload["signature"]),
                            recovered_address=str(payload.get("recovered_address", payload["wallet_address"])),
                            timestamp=str(payload.get("timestamp", "")),
                            broadcast=True,
                        )
                    )
                    return
                if path == "/api/peers/add":
                    self._send_json(service.add_peer(str(payload["peer_url"])))
                    return
                if path == "/api/network/sync":
                    self._send_json(service.sync_from_peer(str(payload["peer_url"])))
                    return
                if path == "/internal/users/upsert":
                    self._send_json(service.merge_user(payload))
                    return
                if path == "/internal/branches/upsert":
                    self._send_json(service.merge_branch(payload))
                    return
                if path == "/internal/commits/merge":
                    self._send_json(service.merge_commit(payload))
                    return
                if path == "/internal/votes/merge":
                    self._send_json(service.merge_vote(payload))
                    return
                self._send_error(404, "Not found")
            except Exception as exc:
                self._send_error(400, str(exc))

        def log_message(self, format: str, *args: object) -> None:
            return

        def _read_json(self) -> dict[str, object]:
            content_length = int(self.headers.get("Content-Length", "0"))
            if content_length == 0:
                return {}
            raw = self.rfile.read(content_length).decode("utf-8")
            return json.loads(raw)

        def _send_json(self, payload: dict[str, object], status: int = 200) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _send_error(self, status: int, message: str) -> None:
            self._send_json({"error": message}, status=status)

        def _serve_static(self, path: Path, content_type: str) -> None:
            if not path.exists():
                self._send_error(404, "Static file not found")
                return
            body = path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

    server = DVCSHTTPServer((host, port), Handler)
    print(f"DVCS node running at http://{host}:{port}")
    print(f"Repository path: {service.repo_path}")
    print("Access URLs:")
    for url in service.access_urls():
        print(f"  {url}")
    if service.peers:
        print(f"Peers: {', '.join(service.peers)}")
    server.serve_forever()
