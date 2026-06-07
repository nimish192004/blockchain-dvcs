from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

from dvcs.utils.serialization import canonical_json


class ContentStore:
    def __init__(self, metadata_dir: str | Path) -> None:
        self.metadata_dir = Path(metadata_dir)
        self.object_dir = self.metadata_dir / "objects"
        self.index_path = self.metadata_dir / "object_index.json"
        self.object_dir.mkdir(parents=True, exist_ok=True)

    def store(self, content: object) -> str:
        serialized = canonical_json(content)
        sha256_hash = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
        object_path = self.object_dir / f"{sha256_hash}.json"
        if not object_path.exists():
            object_path.write_text(serialized, encoding="utf-8")

        ipfs_cid = self._try_ipfs_add(object_path)
        object_id = f"sha256:{sha256_hash}"

        index = self._read_index()
        record = index.get(object_id, {})
        index[object_id] = {
            "sha256": sha256_hash,
            "cid": ipfs_cid or record.get("cid"),
            "path": str(object_path),
        }
        self._write_index(index)
        return object_id

    def read(self, object_id: str) -> object:
        record = self._resolve_record(object_id)
        object_path = Path(record["path"])
        if not object_path.exists():
            raise KeyError(f"Missing content object for hash: {object_id}")
        return json.loads(object_path.read_text(encoding="utf-8"))

    def metadata(self, object_id: str) -> dict[str, str | None]:
        try:
            return dict(self._resolve_record(object_id))
        except KeyError as exc:
            raise KeyError(f"Unknown content hash: {object_id}") from exc

    def _read_index(self) -> dict[str, dict[str, str | None]]:
        if not self.index_path.exists():
            return {}
        return json.loads(self.index_path.read_text(encoding="utf-8"))

    def _write_index(self, index: dict[str, dict[str, str | None]]) -> None:
        self.index_path.write_text(
            json.dumps(index, indent=2, sort_keys=True),
            encoding="utf-8",
        )

    def _resolve_record(self, object_id: str) -> dict[str, str | None]:
        index = self._read_index()
        normalized_ids = self._candidate_ids(object_id)
        for candidate in normalized_ids:
            record = index.get(candidate)
            if record:
                return record

        sha256_hash = self._extract_sha256(object_id)
        if sha256_hash:
            object_path = self.object_dir / f"{sha256_hash}.json"
            if object_path.exists():
                record = {
                    "sha256": sha256_hash,
                    "cid": None,
                    "path": str(object_path),
                }
                canonical_id = f"sha256:{sha256_hash}"
                index[canonical_id] = record
                self._write_index(index)
                return record

        raise KeyError(f"Unknown content hash: {object_id}")

    @staticmethod
    def _candidate_ids(object_id: str) -> list[str]:
        sha256_hash = ContentStore._extract_sha256(object_id)
        candidates = [object_id]
        if sha256_hash:
            candidates.append(f"sha256:{sha256_hash}")
            candidates.append(sha256_hash)
        return list(dict.fromkeys(candidates))

    @staticmethod
    def _extract_sha256(object_id: str) -> str | None:
        if object_id.startswith("sha256:"):
            return object_id.split(":", 1)[1]
        if len(object_id) == 64 and all(char in "0123456789abcdef" for char in object_id.lower()):
            return object_id.lower()
        return None

    def _try_ipfs_add(self, object_path: Path) -> str | None:
        if shutil.which("ipfs") is None:
            return None
        try:
            subprocess.run(
                ["ipfs", "repo", "stat"],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5,
            )
        except Exception:
            return None

        try:
            completed = subprocess.run(
                ["ipfs", "add", "-Q", str(object_path)],
                check=True,
                capture_output=True,
                text=True,
                timeout=15,
            )
            cid = completed.stdout.strip()
            return cid or None
        except Exception:
            return None
