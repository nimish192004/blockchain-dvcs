from __future__ import annotations

from dataclasses import dataclass


@dataclass
class User:
    wallet_address: str
    public_key: str = ""
    role: str = "developer"
    weight: int = 1
    display_name: str = ""
    auth_provider: str = "simulated"

    def to_dict(self) -> dict[str, object]:
        return {
            "wallet_address": self.wallet_address,
            "public_key": self.public_key,
            "role": self.role,
            "weight": self.weight,
            "display_name": self.display_name,
            "auth_provider": self.auth_provider,
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "User":
        return cls(
            wallet_address=str(data["wallet_address"]),
            public_key=str(data["public_key"]),
            role=str(data.get("role", "developer")),
            weight=int(data.get("weight", 1)),
            display_name=str(data.get("display_name", "")),
            auth_provider=str(data.get("auth_provider", "simulated")),
        )
