from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field

from dvcs.models.commit import Commit


@dataclass
class CommitDAG:
    commits: dict[str, Commit] = field(default_factory=dict)
    children: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))

    def add_commit(self, commit: Commit) -> None:
        if commit.id in self.commits:
            raise ValueError(f"Commit {commit.id} already exists in the DAG.")

        for parent_id in commit.parent_ids:
            if parent_id not in self.commits:
                raise ValueError(
                    f"Parent commit {parent_id} does not exist for commit {commit.id}."
                )

        self.commits[commit.id] = commit
        for parent_id in commit.parent_ids:
            self.children[parent_id].add(commit.id)

    def has_commit(self, commit_id: str) -> bool:
        return commit_id in self.commits

    def get_commit(self, commit_id: str) -> Commit:
        try:
            return self.commits[commit_id]
        except KeyError as exc:
            raise KeyError(f"Unknown commit: {commit_id}") from exc

    def get_children(self, commit_id: str) -> list[Commit]:
        child_ids = sorted(self.children.get(commit_id, set()))
        return [self.commits[child_id] for child_id in child_ids]

    def get_ancestors(self, commit_id: str) -> list[Commit]:
        if commit_id not in self.commits:
            raise KeyError(f"Unknown commit: {commit_id}")

        visited: set[str] = set()
        ordered: list[Commit] = []
        queue = deque(self.commits[commit_id].parent_ids)

        while queue:
            current_id = queue.popleft()
            if current_id in visited:
                continue

            visited.add(current_id)
            commit = self.commits[current_id]
            ordered.append(commit)
            queue.extend(commit.parent_ids)

        return ordered

    def walk_branch(self, head_commit_id: str | None) -> list[Commit]:
        if head_commit_id is None:
            return []
        if head_commit_id not in self.commits:
            raise KeyError(f"Unknown branch head: {head_commit_id}")

        ordered: list[Commit] = []
        current = self.commits[head_commit_id]

        while True:
            ordered.append(current)
            if not current.parent_ids:
                break
            current = self.commits[current.parent_ids[0]]

        return ordered
