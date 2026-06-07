from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Branch:
    name: str
    head_commit_id: str | None = None
    description: str = ""
    consensus_type: str = "simple"
    required_votes: int | None = 1
    threshold: int | None = None
    vote_window_seconds: int = 300
    eligible_voters: list[str] = field(
        default_factory=lambda: ["developer", "maintainer", "admin"]
    )

    def to_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "head_commit_id": self.head_commit_id,
            "description": self.description,
            "consensus_type": self.consensus_type,
            "required_votes": self.required_votes,
            "threshold": self.threshold,
            "vote_window_seconds": self.vote_window_seconds,
            "eligible_voters": self.eligible_voters,
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "Branch":
        return cls(
            name=str(data["name"]),
            head_commit_id=data.get("head_commit_id"),
            description=str(data.get("description", "")),
            consensus_type=str(data.get("consensus_type", "simple")),
            required_votes=(
                int(data["required_votes"]) if data.get("required_votes") is not None else None
            ),
            threshold=int(data["threshold"]) if data.get("threshold") is not None else None,
            vote_window_seconds=int(data.get("vote_window_seconds", 300)),
            eligible_voters=[str(role) for role in data.get("eligible_voters", [])],
        )
