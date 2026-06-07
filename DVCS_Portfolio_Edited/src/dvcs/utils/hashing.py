from __future__ import annotations

import hashlib

from dvcs.utils.serialization import canonical_json


def stable_commit_hash(payload: dict[str, object]) -> str:
    canonical = canonical_json(payload)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
