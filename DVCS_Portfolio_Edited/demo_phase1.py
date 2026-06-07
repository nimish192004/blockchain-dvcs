from __future__ import annotations

import shutil
from pathlib import Path

from dvcs import Repository, User, Wallet


def main() -> None:
    demo_root = Path("demo_repo").resolve()
    if demo_root.exists():
        shutil.rmtree(demo_root)

    author_wallet = Wallet.create()
    repo = Repository.init(demo_root)
    repo.register_user(
        User(
            wallet_address=author_wallet.wallet_address,
            public_key=author_wallet.public_key_pem,
            role="maintainer",
            weight=2,
            display_name="Phase1 Demo Maintainer",
        )
    )

    first_commit = repo.create_signed_commit(
        branch_name="main",
        wallet=author_wallet,
        content={"files": {"README.md": "# Phase 1 repo"}},
        message="Initialize distributed repository",
    )
    repo.create_signed_vote(first_commit.id, author_wallet, "approve")

    repo.create_branch(
        "feature/auth",
        description="Prototype wallet login branch",
        consensus_type="simple",
        required_votes=1,
        eligible_voters=["developer", "maintainer", "admin"],
    )
    feature_commit = repo.create_signed_commit(
        branch_name="feature/auth",
        wallet=author_wallet,
        content={"files": {"auth.txt": "wallet flow"}},
        message="Start wallet auth experiment",
    )
    repo.create_signed_vote(feature_commit.id, author_wallet, "approve")

    loaded_repo = Repository.load(demo_root)

    print("Repository initialized at:", loaded_repo.root_path)
    print("Default branch:", loaded_repo.default_branch)
    print("Branches:", [branch.name for branch in loaded_repo.list_branches()])
    print("Main head:", loaded_repo.get_branch("main").head_commit_id)
    print("Feature head:", loaded_repo.get_branch("feature/auth").head_commit_id)
    print("Main history:", [commit.id[:10] for commit in loaded_repo.get_branch_history("main")])
    print("First commit message:", loaded_repo.get_commit(first_commit.id).message)


if __name__ == "__main__":
    main()
