from __future__ import annotations

import json
import socket
from datetime import datetime, timezone
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from dvcs.core.repository import Repository
from dvcs.models.branch import Branch
from dvcs.models.commit import Commit
from dvcs.models.user import User
from dvcs.models.vote import Vote
from dvcs.security.auth import AuthService
from dvcs.security.wallet import Wallet


class NodeService:
    def __init__(
        self,
        repo_path: str | Path,
        *,
        host: str = "127.0.0.1",
        port: int = 8000,
        peers: list[str] | None = None,
    ) -> None:
        self.repo_path = Path(repo_path).resolve()
        self.host = host
        self.port = port
        self.base_url = f"http://{host}:{port}"
        self.peers = sorted(set(peers or []))
        self.repo = self._load_or_init_repository(self.repo_path)

    def active_peer_count(self) -> int:
        return 1 + len(self._active_peer_urls())

    def _load_or_init_repository(self, repo_path: Path) -> Repository:
        try:
            return Repository.load(repo_path)
        except ValueError:
            return Repository.init(repo_path)

    def node_summary(self) -> dict[str, object]:
        active_peers = self._active_peer_urls()
        commits = self.repo.list_commits(active_peer_count=1 + len(active_peers))
        return {
            "node": {
                "host": self.host,
                "port": self.port,
                "base_url": self.base_url,
                "peer_count": len(self.peers),
                "active_peer_count": 1 + len(active_peers),
                "active_peers": active_peers,
                "access_urls": self.access_urls(),
            },
            "repository": {
                "default_branch": self.repo.default_branch,
                "branch_count": len(self.repo.branches),
                "user_count": len(self.repo.users),
                "commit_count": len(commits),
                "pending_commit_count": len([commit for commit in commits if commit.status == "pending"]),
                "approved_commit_count": len([commit for commit in commits if commit.status == "approved"]),
            },
            "branches": [self._branch_summary(branch) for branch in self.repo.list_branches()],
            "pending_commits": [
                self._commit_summary(commit, active_peer_count=1 + len(active_peers))
                for commit in self.repo.list_commits(
                    status="pending",
                    active_peer_count=1 + len(active_peers),
                )
            ],
        }

    def list_users(self) -> list[dict[str, object]]:
        return [user.to_dict() for user in self.repo.list_users()]

    def list_branches(self) -> list[dict[str, object]]:
        return [self._branch_summary(branch) for branch in self.repo.list_branches()]

    def list_commits(
        self,
        *,
        branch_name: str | None = None,
        status: str | None = None,
    ) -> list[dict[str, object]]:
        return [
            self._commit_summary(commit, active_peer_count=self.active_peer_count())
            for commit in self.repo.list_commits(
                branch_name=branch_name,
                status=status,
                active_peer_count=self.active_peer_count(),
            )
        ]

    def create_wallet(self) -> dict[str, str]:
        wallet = Wallet.create()
        return {
            "wallet_address": wallet.wallet_address,
            "public_key": wallet.public_key_pem,
            "private_key": wallet.private_key_pem,
        }

    def issue_challenge(self, wallet_address: str) -> dict[str, str]:
        return {"challenge": AuthService.issue_challenge(wallet_address)}

    def login(self, private_key_pem: str, challenge: str) -> dict[str, object]:
        wallet = Wallet.from_private_key(private_key_pem)
        signature = wallet.sign_message(challenge)
        verified = AuthService.verify_login(wallet, challenge, signature)
        return {
            "verified": verified,
            "wallet_address": wallet.wallet_address,
            "public_key": wallet.public_key_pem,
            "signature": signature,
            "auth_provider": "simulated",
        }

    def login_metamask(
        self,
        *,
        wallet_address: str,
        challenge: str,
        signature: str,
        recovered_address: str,
    ) -> dict[str, object]:
        normalized_wallet = wallet_address.lower()
        normalized_recovered = recovered_address.lower()
        expected_prefix = f"dvcs-login:{normalized_wallet}:"
        verified = (
            normalized_wallet == normalized_recovered
            and challenge.lower().startswith(expected_prefix)
            and bool(signature)
        )
        return {
            "verified": verified,
            "wallet_address": wallet_address,
            "public_key": "",
            "signature": signature,
            "auth_provider": "metamask",
            "verification_mode": "client_recovered",
        }

    def ensure_metamask_user(
        self,
        *,
        wallet_address: str,
        display_name: str = "",
        role: str = "developer",
        weight: int = 1,
        broadcast: bool = True,
    ) -> dict[str, object]:
        existing = self.repo.users.get(wallet_address)
        if existing is not None:
            updated = User(
                wallet_address=existing.wallet_address,
                public_key=existing.public_key,
                role=existing.role or role,
                weight=existing.weight or weight,
                display_name=existing.display_name or display_name,
                auth_provider="metamask",
            )
        else:
            updated = User(
                wallet_address=wallet_address,
                public_key="",
                role=role,
                weight=weight,
                display_name=display_name,
                auth_provider="metamask",
            )
        self.repo.upsert_user(updated)
        if broadcast:
            self._broadcast("/internal/users/upsert", updated.to_dict())
        return updated.to_dict()

    def register_user(
        self,
        *,
        private_key_pem: str,
        role: str,
        weight: int,
        display_name: str,
        broadcast: bool = True,
    ) -> dict[str, object]:
        wallet = Wallet.from_private_key(private_key_pem)
        user = User(
            wallet_address=wallet.wallet_address,
            public_key=wallet.public_key_pem,
            role=role,
            weight=weight,
            display_name=display_name,
        )
        self.repo.upsert_user(user)
        if broadcast:
            self._broadcast("/internal/users/upsert", user.to_dict())
        return user.to_dict()

    def register_metamask_user(
        self,
        *,
        wallet_address: str,
        role: str,
        weight: int,
        display_name: str,
        broadcast: bool = True,
    ) -> dict[str, object]:
        user = User(
            wallet_address=wallet_address,
            public_key="",
            role=role,
            weight=weight,
            display_name=display_name,
            auth_provider="metamask",
        )
        self.repo.upsert_user(user)
        if broadcast:
            self._broadcast("/internal/users/upsert", user.to_dict())
        return user.to_dict()

    def propose_commit_metamask(
        self,
        *,
        wallet_address: str,
        branch_name: str,
        message: str,
        content: object,
        signature: str,
        recovered_address: str,
        timestamp: str,
        broadcast: bool = True,
    ) -> dict[str, object]:
        self._verify_metamask_identity(wallet_address, recovered_address, signature)
        self.ensure_metamask_user(
            wallet_address=wallet_address,
            display_name="",
            role="developer",
            weight=1,
            broadcast=broadcast,
        )
        resolved_timestamp = timestamp or datetime.now(timezone.utc).isoformat()
        file_hash = self.repo.store_content(content)
        commit = self.repo.propose_commit(
            branch_name=branch_name,
            author=wallet_address,
            file_hash=file_hash,
            message=message,
            signature=signature,
            timestamp=resolved_timestamp,
        )
        payload = {"commit": commit.to_dict(), "content": content}
        if broadcast:
            self._broadcast("/internal/commits/merge", payload)
        return self._commit_summary(commit, active_peer_count=self.active_peer_count())

    def merge_user(self, payload: dict[str, object]) -> dict[str, object]:
        user = User.from_dict(payload)
        self.repo.upsert_user(user)
        return user.to_dict()

    def create_branch(
        self,
        *,
        name: str,
        from_branch: str | None,
        description: str,
        consensus_type: str,
        required_votes: int | None,
        threshold: int | None,
        vote_window_seconds: int,
        eligible_voters: list[str],
        broadcast: bool = True,
    ) -> dict[str, object]:
        branch = self.repo.create_branch(
            name=name,
            from_branch=from_branch,
            description=description,
            consensus_type=consensus_type,
            required_votes=required_votes,
            threshold=threshold,
            vote_window_seconds=vote_window_seconds,
            eligible_voters=eligible_voters,
        )
        if broadcast:
            self._broadcast("/internal/branches/upsert", branch.to_dict())
        return self._branch_summary(branch)

    def merge_branch(self, payload: dict[str, object]) -> dict[str, object]:
        branch = Branch.from_dict(payload)
        self.repo.upsert_branch(branch)
        return self._branch_summary(branch)

    def propose_commit(
        self,
        *,
        private_key_pem: str,
        branch_name: str,
        message: str,
        content: object,
        broadcast: bool = True,
    ) -> dict[str, object]:
        wallet = Wallet.from_private_key(private_key_pem)
        commit = self.repo.create_signed_commit(
            branch_name=branch_name,
            wallet=wallet,
            content=content,
            message=message,
        )
        payload = {
            "commit": commit.to_dict(),
            "content": content,
        }
        if broadcast:
            self._broadcast("/internal/commits/merge", payload)
        return self._commit_summary(commit)

    def merge_commit(self, payload: dict[str, object]) -> dict[str, object]:
        commit_payload = dict(payload["commit"])
        content = payload["content"]
        file_hash = self.repo.store_content(content)
        if file_hash != commit_payload["file_hash"]:
            raise ValueError("Content hash does not match commit file hash.")
        commit = Commit.from_dict(commit_payload)
        self.repo.merge_commit(commit)
        return self._commit_summary(commit)

    def cast_vote(
        self,
        *,
        private_key_pem: str,
        commit_id: str,
        vote_choice: str,
        broadcast: bool = True,
    ) -> dict[str, object]:
        wallet = Wallet.from_private_key(private_key_pem)
        vote = self.repo.create_signed_vote(
            commit_id=commit_id,
            wallet=wallet,
            vote_choice=vote_choice,
            active_peer_count=self.active_peer_count(),
        )
        if broadcast:
            self._broadcast("/internal/votes/merge", vote.to_dict())
        return vote.to_dict()

    def cast_vote_metamask(
        self,
        *,
        wallet_address: str,
        commit_id: str,
        vote_choice: str,
        signature: str,
        recovered_address: str,
        timestamp: str,
        broadcast: bool = True,
    ) -> dict[str, object]:
        self._verify_metamask_identity(wallet_address, recovered_address, signature)
        self.ensure_metamask_user(
            wallet_address=wallet_address,
            display_name="",
            role="developer",
            weight=1,
            broadcast=broadcast,
        )
        resolved_timestamp = timestamp or datetime.now(timezone.utc).isoformat()
        vote = self.repo.cast_vote(
            commit_id=commit_id,
            voter_id=wallet_address,
            vote_choice=vote_choice,
            signature=signature,
            timestamp=resolved_timestamp,
            active_peer_count=self.active_peer_count(),
        )
        if broadcast:
            self._broadcast("/internal/votes/merge", vote.to_dict())
        return vote.to_dict()

    def merge_vote(self, payload: dict[str, object]) -> dict[str, object]:
        vote = Vote.from_dict(payload)
        self.repo.merge_vote(vote, active_peer_count=self.active_peer_count())
        return vote.to_dict()

    def get_content(self, object_hash: str) -> object:
        return self.repo.get_content(object_hash)

    def get_content_metadata(self, object_hash: str) -> dict[str, str | None]:
        return self.repo.get_content_metadata(object_hash)

    def add_peer(self, peer_url: str) -> dict[str, object]:
        normalized = peer_url.rstrip("/")
        if normalized != self.base_url and normalized not in self.peers:
            self.peers.append(normalized)
            self.peers.sort()
        return {"peers": self.peers}

    def list_peers(self) -> dict[str, object]:
        return {"peers": self.peers}

    def network_snapshot(self) -> dict[str, object]:
        active_peer_count = self.active_peer_count()
        commits = [
            commit.to_dict()
            for commit in self.repo.list_commits(status=None, active_peer_count=active_peer_count)
        ]
        contents = {
            commit["file_hash"]: {
                "content": self.repo.get_content(str(commit["file_hash"])),
                "metadata": self.repo.get_content_metadata(str(commit["file_hash"])),
            }
            for commit in commits
        }
        return {
            "snapshot": self.repo.snapshot(active_peer_count=active_peer_count),
            "contents": contents,
            "peers": self.peers,
        }

    def sync_from_peer(self, peer_url: str) -> dict[str, object]:
        snapshot = self._get_json(f"{peer_url.rstrip('/')}/api/network/snapshot")
        self.merge_snapshot(snapshot)
        self.add_peer(peer_url)
        return {"synced_from": peer_url}

    def merge_snapshot(self, payload: dict[str, object]) -> dict[str, object]:
        snapshot = payload["snapshot"]
        contents = payload.get("contents", {})

        for user_data in snapshot.get("users", []):
            self.repo.upsert_user(User.from_dict(user_data))

        for branch_data in snapshot.get("branches", []):
            self.repo.upsert_branch(Branch.from_dict(branch_data))

        for object_hash, content_payload in contents.items():
            content = (
                content_payload.get("content")
                if isinstance(content_payload, dict) and "content" in content_payload
                else content_payload
            )
            stored_hash = self.repo.store_content(content)
            if stored_hash != object_hash:
                raise ValueError("Snapshot content hash mismatch.")

        for commit_data in snapshot.get("commits", []):
            commit = Commit.from_dict(commit_data)
            if not self.repo.dag.has_commit(commit.id):
                self.repo.merge_commit(commit)
            else:
                existing = self.repo.get_commit(commit.id)
                for vote in commit.votes:
                    if not existing.has_vote_from(vote.voter_id):
                        self.repo.merge_vote(vote, active_peer_count=self.active_peer_count())

        for peer in payload.get("peers", []):
            self.add_peer(str(peer))

        return {"status": "ok"}

    def _broadcast(self, path: str, payload: dict[str, object]) -> None:
        for peer in list(self.peers):
            try:
                self._post_json(f"{peer}{path}", payload)
            except Exception:
                continue

    def _active_peer_urls(self) -> list[str]:
        active: list[str] = []
        for peer in self.peers:
            try:
                self._get_json(f"{peer}/api/state")
                active.append(peer)
            except Exception:
                continue
        return active

    def access_urls(self) -> list[str]:
        urls = [self.base_url]
        if self.host == "0.0.0.0":
            urls.append(f"http://127.0.0.1:{self.port}")
        if self.host == "0.0.0.0":
            lan_ip = self._detect_lan_ip()
            if lan_ip:
                urls.append(f"http://{lan_ip}:{self.port}")
        return list(dict.fromkeys(urls))

    @staticmethod
    def _detect_lan_ip() -> str:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.connect(("8.8.8.8", 80))
                return str(sock.getsockname()[0])
        except Exception:
            try:
                return socket.gethostbyname(socket.gethostname())
            except Exception:
                return ""

    @staticmethod
    def _verify_metamask_identity(
        wallet_address: str,
        recovered_address: str,
        signature: str,
    ) -> None:
        if not signature:
            raise ValueError("Missing MetaMask signature.")
        if wallet_address.lower() != recovered_address.lower():
            raise ValueError("Recovered MetaMask address does not match the wallet address.")

    def _post_json(self, url: str, payload: dict[str, object]) -> dict[str, object]:
        request = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=3) as response:
            body = response.read().decode("utf-8")
        return json.loads(body) if body else {}

    def _get_json(self, url: str) -> dict[str, object]:
        with urllib.request.urlopen(url, timeout=3) as response:
            body = response.read().decode("utf-8")
        return json.loads(body) if body else {}

    def _branch_summary(self, branch: Branch) -> dict[str, object]:
        branch_commits = self.repo.list_commits(branch_name=branch.name)
        return {
            **branch.to_dict(),
            "commit_count": len(branch_commits),
            "pending_count": len([commit for commit in branch_commits if commit.status == "pending"]),
        }

    def _commit_summary(
        self,
        commit: Commit,
        *,
        active_peer_count: int | None = None,
    ) -> dict[str, object]:
        try:
            content = self.repo.get_content(commit.file_hash)
        except Exception:
            content = None
        resolved_active_peers = active_peer_count or self.active_peer_count()
        approval_target = max(1, resolved_active_peers // 2 + (resolved_active_peers % 2))
        return {
            **commit.to_dict(),
            "vote_count": len(commit.votes),
            "approve_weight": self._vote_weight(commit, "approve"),
            "reject_weight": self._vote_weight(commit, "reject"),
            "approval_target": approval_target,
            "active_peer_count": resolved_active_peers,
            "content": content,
            "content_metadata": self.repo.get_content_metadata(commit.file_hash),
            "worktree_path": str(self.repo.root_path / "worktrees" / commit.branch),
        }

    def _vote_weight(self, commit: Commit, choice: str) -> int:
        total = 0
        for vote in commit.votes:
            if vote.vote == choice and vote.voter_id in self.repo.users:
                total += 1
        return total
