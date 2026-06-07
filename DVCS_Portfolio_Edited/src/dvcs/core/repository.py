from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
import shutil

from dvcs.core.dag import CommitDAG
from dvcs.models.branch import Branch
from dvcs.models.commit import Commit
from dvcs.models.user import User
from dvcs.models.vote import Vote
from dvcs.security.wallet import Wallet
from dvcs.storage.content_store import ContentStore
from dvcs.storage.json_store import JSONStore
from dvcs.utils.serialization import canonical_json


@dataclass
class Repository:
    root_path: Path
    store: JSONStore
    content_store: ContentStore
    dag: CommitDAG
    branches: dict[str, Branch]
    users: dict[str, User]
    default_branch: str

    @classmethod
    def init(cls, root_path: str | Path, default_branch: str = "main") -> "Repository":
        root = Path(root_path).resolve()
        root.mkdir(parents=True, exist_ok=True)

        metadata_dir = root / ".dvcs"
        if metadata_dir.exists():
            raise ValueError(f"Repository already initialized at {root}")

        store = JSONStore(metadata_dir)
        content_store = ContentStore(metadata_dir)
        branches = {
            default_branch: Branch(
                name=default_branch,
                head_commit_id=None,
                description="Protected default branch",
                consensus_type="peer_majority",
                threshold=None,
                required_votes=None,
                vote_window_seconds=60,
                eligible_voters=["developer", "maintainer", "admin", "reviewer"],
            )
        }
        repo = cls(
            root_path=root,
            store=store,
            content_store=content_store,
            dag=CommitDAG(),
            branches=branches,
            users={},
            default_branch=default_branch,
        )
        repo._persist()
        return repo

    @classmethod
    def load(cls, root_path: str | Path) -> "Repository":
        root = Path(root_path).resolve()
        metadata_dir = root / ".dvcs"
        if not metadata_dir.exists():
            raise ValueError(f"No DVCS repository found at {root}")

        store = JSONStore(metadata_dir)
        content_store = ContentStore(metadata_dir)
        repo_state = store.read_repository()
        branch_records = store.read_branches()
        commit_records = store.read_commits()
        user_records = store.read_users()

        branches = {
            str(record["name"]): Branch.from_dict(record) for record in branch_records
        }

        dag = CommitDAG()
        for record in commit_records:
            dag.add_commit(Commit.from_dict(record))

        users = {
            str(record["wallet_address"]): User.from_dict(record)
            for record in user_records
        }

        repo = cls(
            root_path=root,
            store=store,
            content_store=content_store,
            dag=dag,
            branches=branches,
            users=users,
            default_branch=str(repo_state["default_branch"]),
        )
        repo._materialize_all_branch_heads()
        return repo

    def register_user(self, user: User) -> User:
        if user.wallet_address in self.users:
            raise ValueError(f"User {user.wallet_address} is already registered.")
        self.users[user.wallet_address] = user
        self._persist()
        return user

    def upsert_user(self, user: User) -> User:
        self.users[user.wallet_address] = user
        self._persist()
        return user

    def get_user(self, wallet_address: str) -> User:
        try:
            return self.users[wallet_address]
        except KeyError as exc:
            raise KeyError(f"Unknown user: {wallet_address}") from exc

    def create_branch(
        self,
        name: str,
        from_branch: str | None = None,
        description: str = "",
        consensus_type: str = "simple",
        required_votes: int | None = 1,
        threshold: int | None = None,
        vote_window_seconds: int = 60,
        eligible_voters: list[str] | None = None,
    ) -> Branch:
        if name in self.branches:
            raise ValueError(f"Branch {name} already exists.")

        source_branch_name = from_branch or self.default_branch
        source_branch = self.get_branch(source_branch_name)
        branch = Branch(
            name=name,
            head_commit_id=source_branch.head_commit_id,
            description=description,
            consensus_type=consensus_type,
            required_votes=required_votes,
            threshold=threshold,
            vote_window_seconds=vote_window_seconds,
            eligible_voters=eligible_voters
            or ["developer", "maintainer", "admin", "reviewer"],
        )
        self.branches[name] = branch
        self._persist()
        return branch

    def upsert_branch(self, branch: Branch) -> Branch:
        current = self.branches.get(branch.name)
        if current and current.head_commit_id and not branch.head_commit_id:
            branch.head_commit_id = current.head_commit_id
        self.branches[branch.name] = branch
        self._persist()
        return branch

    def store_content(self, content: object) -> str:
        return self.content_store.store(content)

    def get_content(self, file_hash: str) -> object:
        return self.content_store.read(file_hash)

    def get_content_metadata(self, file_hash: str) -> dict[str, str | None]:
        return self.content_store.metadata(file_hash)

    def propose_commit(
        self,
        branch_name: str,
        author: str,
        file_hash: str,
        message: str,
        signature: str,
        timestamp: str,
        parent_ids: list[str] | None = None,
    ) -> Commit:
        self.get_user(author)
        branch = self.get_branch(branch_name)
        resolved_parents = (
            list(parent_ids)
            if parent_ids is not None
            else ([branch.head_commit_id] if branch.head_commit_id else [])
        )

        commit = Commit(
            id=self._build_commit_id(
                parent_ids=resolved_parents,
                author=author,
                branch=branch_name,
                timestamp=timestamp,
                file_hash=file_hash,
                message=message,
            ),
            parent_ids=resolved_parents,
            author=author,
            branch=branch_name,
            timestamp=timestamp,
            file_hash=file_hash,
            message=message,
            signature=signature,
            status="pending",
            voting_deadline=self._build_voting_deadline(branch),
        )
        if not self.verify_commit_signature(commit):
            raise ValueError("Invalid commit signature.")
        self._merge_commit(commit)
        return commit

    def create_signed_commit(
        self,
        branch_name: str,
        wallet: Wallet,
        content: object,
        message: str,
        parent_ids: list[str] | None = None,
    ) -> Commit:
        branch = self.get_branch(branch_name)
        resolved_parents = (
            list(parent_ids)
            if parent_ids is not None
            else ([branch.head_commit_id] if branch.head_commit_id else [])
        )
        file_hash = self.store_content(content)
        commit = Commit.create(
            parent_ids=resolved_parents,
            author=wallet.wallet_address,
            branch=branch_name,
            file_hash=file_hash,
            message=message,
        )
        commit.signature = wallet.sign_message(self._commit_signing_payload(commit))
        commit.voting_deadline = self._build_voting_deadline(branch)
        if not self.verify_commit_signature(commit):
            raise ValueError("Invalid commit signature.")
        self._merge_commit(commit)
        return commit

    def merge_commit(self, commit: Commit) -> Commit:
        if not self.verify_commit_signature(commit):
            raise ValueError("Invalid commit signature.")
        self._merge_commit(commit)
        return commit

    def cast_vote(
        self,
        commit_id: str,
        voter_id: str,
        vote_choice: str,
        signature: str,
        timestamp: str,
        active_peer_count: int | None = None,
    ) -> Vote:
        commit = self.get_commit(commit_id)
        branch = self.get_branch(commit.branch)
        voter = self.get_user(voter_id)
        self._apply_commit_expiry(commit)

        if voter.role not in branch.eligible_voters:
            raise PermissionError(
                f"Role {voter.role} is not eligible to vote on branch {branch.name}."
            )
        if commit.status != "pending":
            raise ValueError(f"Commit {commit_id} is not open for voting.")
        if vote_choice not in {"approve", "reject"}:
            raise ValueError("Vote must be either 'approve' or 'reject'.")
        if commit.has_vote_from(voter_id):
            raise ValueError(f"User {voter_id} has already voted on commit {commit_id}.")

        vote = Vote.create(
            voter_id=voter_id,
            commit_id=commit_id,
            vote=vote_choice,
            signature=signature,
            timestamp=timestamp,
        )
        if not self.verify_vote_signature(vote):
            raise ValueError("Invalid vote signature.")

        commit.add_vote(vote)
        self._recompute_commit_status(commit, active_peer_count=active_peer_count)
        self._persist()
        return vote

    def create_signed_vote(
        self,
        commit_id: str,
        wallet: Wallet,
        vote_choice: str,
        active_peer_count: int | None = None,
    ) -> Vote:
        vote = Vote.create(
            voter_id=wallet.wallet_address,
            commit_id=commit_id,
            vote=vote_choice,
            signature="",
        )
        vote.signature = wallet.sign_message(self._vote_signing_payload(vote))
        return self.cast_vote(
            commit_id=commit_id,
            voter_id=vote.voter_id,
            vote_choice=vote.vote,
            signature=vote.signature,
            timestamp=vote.timestamp,
            active_peer_count=active_peer_count,
        )

    def merge_vote(self, vote: Vote, *, active_peer_count: int | None = None) -> Vote:
        return self.cast_vote(
            commit_id=vote.commit_id,
            voter_id=vote.voter_id,
            vote_choice=vote.vote,
            signature=vote.signature,
            timestamp=vote.timestamp,
            active_peer_count=active_peer_count,
        )

    def verify_commit_signature(self, commit: Commit) -> bool:
        resolved_user = self.get_user(commit.author)
        if resolved_user.auth_provider == "metamask":
            return bool(commit.signature)
        wallet = Wallet(
            wallet_address=resolved_user.wallet_address,
            private_key_pem="",
            public_key_pem=resolved_user.public_key,
        )
        return wallet.verify_message(
            self._commit_signing_payload(commit),
            commit.signature,
        )

    def verify_vote_signature(self, vote: Vote) -> bool:
        resolved_user = self.get_user(vote.voter_id)
        if resolved_user.auth_provider == "metamask":
            return bool(vote.signature)
        wallet = Wallet(
            wallet_address=resolved_user.wallet_address,
            private_key_pem="",
            public_key_pem=resolved_user.public_key,
        )
        return wallet.verify_message(
            self._vote_signing_payload(vote),
            vote.signature,
        )

    def list_users(self) -> list[User]:
        return [self.users[address] for address in sorted(self.users)]

    def get_branch(self, name: str) -> Branch:
        try:
            return self.branches[name]
        except KeyError as exc:
            raise KeyError(f"Unknown branch: {name}") from exc

    def get_commit(self, commit_id: str) -> Commit:
        return self.dag.get_commit(commit_id)

    def get_branch_history(self, branch_name: str) -> list[Commit]:
        branch = self.get_branch(branch_name)
        return self.dag.walk_branch(branch.head_commit_id)

    def list_branches(self) -> list[Branch]:
        return [self.branches[name] for name in sorted(self.branches)]

    def list_commits(
        self,
        *,
        branch_name: str | None = None,
        status: str | None = None,
        active_peer_count: int | None = None,
    ) -> list[Commit]:
        self.refresh_commit_statuses(active_peer_count=active_peer_count)
        commits = list(self.dag.commits.values())
        if branch_name is not None:
            commits = [commit for commit in commits if commit.branch == branch_name]
        if status is not None:
            commits = [commit for commit in commits if commit.status == status]
        return sorted(commits, key=lambda commit: commit.timestamp, reverse=True)

    def snapshot(self, *, active_peer_count: int | None = None) -> dict[str, object]:
        self.refresh_commit_statuses(active_peer_count=active_peer_count)
        return {
            "repository": {"default_branch": self.default_branch},
            "branches": [branch.to_dict() for branch in self.list_branches()],
            "users": [user.to_dict() for user in self.list_users()],
            "commits": [
                commit.to_dict()
                for commit in sorted(self.dag.commits.values(), key=lambda item: item.timestamp)
            ],
        }

    def _merge_commit(self, commit: Commit) -> None:
        if self.dag.has_commit(commit.id):
            existing = self.get_commit(commit.id)
            existing.status = commit.status
            existing.voting_deadline = commit.voting_deadline
            if existing.status == "approved":
                self.branches[existing.branch].head_commit_id = existing.id
                self._materialize_branch_head(existing.branch)
            self._persist()
            return
        self.dag.add_commit(commit)
        if commit.status == "approved":
            self.branches[commit.branch].head_commit_id = commit.id
            self._materialize_branch_head(commit.branch)
        self._persist()

    def _recompute_commit_status(
        self,
        commit: Commit,
        *,
        active_peer_count: int | None = None,
    ) -> None:
        branch = self.get_branch(commit.branch)
        eligible_votes = [
            vote
            for vote in commit.votes
            if self.get_user(vote.voter_id).role in branch.eligible_voters
        ]
        approve_votes = [vote for vote in eligible_votes if vote.vote == "approve"]
        reject_votes = [vote for vote in eligible_votes if vote.vote == "reject"]

        if branch.consensus_type == "peer_majority":
            peer_count = active_peer_count or max(1, len(self.users))
            required_votes = max(1, peer_count // 2 + (peer_count % 2))
            if len(approve_votes) >= required_votes:
                commit.status = "approved"
            elif len(reject_votes) >= required_votes:
                commit.status = "rejected"
            else:
                commit.status = "pending"
        elif branch.consensus_type == "weighted":
            approve_weight = sum(self.get_user(vote.voter_id).weight for vote in approve_votes)
            reject_weight = sum(self.get_user(vote.voter_id).weight for vote in reject_votes)
            threshold = branch.threshold or 0
            if approve_weight >= threshold:
                commit.status = "approved"
            elif reject_weight >= threshold:
                commit.status = "rejected"
            else:
                commit.status = "pending"
        else:
            required_votes = branch.required_votes or 1
            if len(approve_votes) >= required_votes:
                commit.status = "approved"
            elif len(reject_votes) >= required_votes:
                commit.status = "rejected"
            else:
                commit.status = "pending"

        if commit.status == "approved":
            self.branches[commit.branch].head_commit_id = commit.id
            self._materialize_branch_head(commit.branch)
        elif commit.status == "pending":
            self._apply_commit_expiry(commit)

    def refresh_commit_statuses(self, *, active_peer_count: int | None = None) -> None:
        dirty = False
        for commit in self.dag.commits.values():
            previous = commit.status
            self._apply_commit_expiry(commit)
            if commit.status == "pending":
                self._recompute_commit_status(commit, active_peer_count=active_peer_count)
            if previous != commit.status:
                dirty = True
        if dirty:
            self._persist()

    @staticmethod
    def _build_voting_deadline(branch: Branch) -> str:
        deadline = datetime.now(timezone.utc) + timedelta(seconds=branch.vote_window_seconds)
        return deadline.isoformat()

    @staticmethod
    def _is_expired(deadline: str) -> bool:
        if not deadline:
            return False
        return datetime.now(timezone.utc) >= datetime.fromisoformat(deadline)

    def _apply_commit_expiry(self, commit: Commit) -> None:
        if commit.status == "pending" and commit.voting_deadline and self._is_expired(commit.voting_deadline):
            commit.status = "rejected"

    def _persist(self) -> None:
        self.store.write_repository({"default_branch": self.default_branch})
        self.store.write_branches(
            [branch.to_dict() for branch in self.list_branches()]
        )
        self.store.write_users(
            [user.to_dict() for user in self.list_users()]
        )
        commit_records = [
            commit.to_dict()
            for commit in sorted(
                self.dag.commits.values(), key=lambda commit: commit.timestamp
            )
        ]
        self.store.write_commits(commit_records)

    def _materialize_branch_head(self, branch_name: str) -> None:
        branch = self.get_branch(branch_name)
        if not branch.head_commit_id:
            return

        commit = self.get_commit(branch.head_commit_id)
        content = self.get_content(commit.file_hash)
        worktree_root = self.root_path / "worktrees" / branch_name
        if worktree_root.exists():
            shutil.rmtree(worktree_root)
        worktree_root.mkdir(parents=True, exist_ok=True)

        files = {}
        if isinstance(content, dict):
            raw_files = content.get("files")
            if isinstance(raw_files, dict):
                files = {str(path): str(body) for path, body in raw_files.items()}
            elif "text" in content:
                files = {"content.txt": str(content["text"])}

        for relative_path, body in files.items():
            destination = worktree_root / relative_path
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(body, encoding="utf-8")

    def _materialize_all_branch_heads(self) -> None:
        for branch in self.list_branches():
            if branch.head_commit_id:
                self._materialize_branch_head(branch.name)

    @staticmethod
    def _build_commit_id(
        *,
        parent_ids: list[str],
        author: str,
        branch: str,
        timestamp: str,
        file_hash: str,
        message: str,
    ) -> str:
        from dvcs.utils.hashing import stable_commit_hash

        return stable_commit_hash(
            {
                "parent_ids": parent_ids,
                "author": author,
                "branch": branch,
                "timestamp": timestamp,
                "file_hash": file_hash,
                "message": message,
            }
        )

    @staticmethod
    def _commit_signing_payload(commit: Commit) -> str:
        return canonical_json(
            {
                "id": commit.id,
                "parent_ids": commit.parent_ids,
                "author": commit.author,
                "branch": commit.branch,
                "timestamp": commit.timestamp,
                "file_hash": commit.file_hash,
                "message": commit.message,
            }
        )

    @staticmethod
    def _vote_signing_payload(vote: Vote) -> str:
        return canonical_json(
            {
                "voter_id": vote.voter_id,
                "commit_id": vote.commit_id,
                "vote": vote.vote,
                "timestamp": vote.timestamp,
            }
        )
