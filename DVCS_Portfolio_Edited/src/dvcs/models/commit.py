from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from dvcs.models.vote import Vote
from dvcs.utils.hashing import stable_commit_hash


@dataclass
class Commit:
    id: str
    parent_ids: list[str]
    author: str
    branch: str
    timestamp: str
    file_hash: str
    message: str
    signature: str = ""
    status: str = "pending"
    voting_deadline: str = ""
    votes: list[Vote] = field(default_factory=list)

    @classmethod
    def create(
        cls,
        parent_ids: list[str],
        author: str,
        branch: str,
        file_hash: str,
        message: str,
    ) -> "Commit":
        timestamp = datetime.now(timezone.utc).isoformat()
        payload = {
            "parent_ids": parent_ids,
            "author": author,
            "branch": branch,
            "timestamp": timestamp,
            "file_hash": file_hash,
            "message": message,
        }
        commit_id = stable_commit_hash(payload)
        return cls(
            id=commit_id,
            parent_ids=parent_ids,
            author=author,
            branch=branch,
            timestamp=timestamp,
            file_hash=file_hash,
            message=message,
        )

    def has_vote_from(self, voter_id: str) -> bool:
        return any(vote.voter_id == voter_id for vote in self.votes)

    def add_vote(self, vote: Vote) -> None:
        if self.has_vote_from(vote.voter_id):
            raise ValueError(f"Duplicate vote from {vote.voter_id} for commit {self.id}.")
        self.votes.append(vote)

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "parent_ids": self.parent_ids,
            "author": self.author,
            "branch": self.branch,
            "timestamp": self.timestamp,
            "file_hash": self.file_hash,
            "message": self.message,
            "signature": self.signature,
            "status": self.status,
            "voting_deadline": self.voting_deadline,
            "votes": [vote.to_dict() for vote in self.votes],
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "Commit":
        return cls(
            id=str(data["id"]),
            parent_ids=[str(parent_id) for parent_id in data.get("parent_ids", [])],
            author=str(data["author"]),
            branch=str(data["branch"]),
            timestamp=str(data["timestamp"]),
            file_hash=str(data["file_hash"]),
            message=str(data.get("message", "")),
            signature=str(data.get("signature", "")),
            status=str(data.get("status", "pending")),
            voting_deadline=str(data.get("voting_deadline", "")),
            votes=[Vote.from_dict(vote) for vote in data.get("votes", [])],
        )
