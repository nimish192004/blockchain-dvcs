from __future__ import annotations

import json
from pathlib import Path


class JSONStore:
    def __init__(self, metadata_dir: str | Path) -> None:
        self.metadata_dir = Path(metadata_dir)
        self.metadata_dir.mkdir(parents=True, exist_ok=True)
        self.repository_file = self.metadata_dir / "repository.json"
        self.branches_file = self.metadata_dir / "branches.json"
        self.commits_file = self.metadata_dir / "commits.json"
        self.users_file = self.metadata_dir / "users.json"

    def read_repository(self) -> dict[str, object]:
        return self._read_json(self.repository_file, default={})

    def write_repository(self, data: dict[str, object]) -> None:
        self._write_json(self.repository_file, data)

    def read_branches(self) -> list[dict[str, object]]:
        return self._read_json(self.branches_file, default=[])

    def write_branches(self, data: list[dict[str, object]]) -> None:
        self._write_json(self.branches_file, data)

    def read_commits(self) -> list[dict[str, object]]:
        return self._read_json(self.commits_file, default=[])

    def write_commits(self, data: list[dict[str, object]]) -> None:
        self._write_json(self.commits_file, data)

    def read_users(self) -> list[dict[str, object]]:
        return self._read_json(self.users_file, default=[])

    def write_users(self, data: list[dict[str, object]]) -> None:
        self._write_json(self.users_file, data)

    def _read_json(self, path: Path, default: object) -> object:
        if not path.exists():
            return default
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)

    def _write_json(self, path: Path, data: object) -> None:
        with path.open("w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, sort_keys=True)
