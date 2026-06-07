from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass
class Vote:
    voter_id: str
    commit_id: str
    vote: str
    signature: str
    timestamp: str

    @classmethod
    def create(
        cls,
        voter_id: str,
        commit_id: str,
        vote: str,
        signature: str,
        timestamp: str | None = None,
    ) -> "Vote":
        resolved_timestamp = timestamp or datetime.now(timezone.utc).isoformat()
        return cls(
            voter_id=voter_id,
            commit_id=commit_id,
            vote=vote,
            signature=signature,
            timestamp=resolved_timestamp,
        )

    def to_dict(self) -> dict[str, str]:
        return {
            "voter_id": self.voter_id,
            "commit_id": self.commit_id,
            "vote": self.vote,
            "signature": self.signature,
            "timestamp": self.timestamp,
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "Vote":
        return cls(
            voter_id=str(data["voter_id"]),
            commit_id=str(data["commit_id"]),
            vote=str(data["vote"]),
            signature=str(data["signature"]),
            timestamp=str(data["timestamp"]),
        )
