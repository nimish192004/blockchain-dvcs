from __future__ import annotations

import shutil
from pathlib import Path

from dvcs import AuthService, Repository, User, Wallet


def main() -> None:
    demo_root = Path("demo_repo_phase2").resolve()
    if demo_root.exists():
        shutil.rmtree(demo_root)

    maintainer_wallet = Wallet.create()
    reviewer_wallet = Wallet.create()

    challenge = AuthService.issue_challenge(maintainer_wallet.wallet_address)
    login_signature = maintainer_wallet.sign_message(challenge)
    login_ok = AuthService.verify_login(maintainer_wallet, challenge, login_signature)

    repo = Repository.init(demo_root)
    repo.register_user(
        User(
            wallet_address=maintainer_wallet.wallet_address,
            public_key=maintainer_wallet.public_key_pem,
            role="maintainer",
            weight=3,
            display_name="Alice",
        )
    )
    repo.register_user(
        User(
            wallet_address=reviewer_wallet.wallet_address,
            public_key=reviewer_wallet.public_key_pem,
            role="reviewer",
            weight=1,
            display_name="Bob",
        )
    )

    first_commit = repo.create_signed_commit(
        branch_name="main",
        wallet=maintainer_wallet,
        content={"files": {"README.md": "signed bootstrap"}},
        message="Create signed repository bootstrap commit",
    )
    repo.create_signed_vote(first_commit.id, maintainer_wallet, "approve")

    repo.create_branch(
        "feature/governance",
        description="Consensus experiments",
        consensus_type="simple",
        required_votes=1,
        eligible_voters=["reviewer", "maintainer", "admin"],
    )
    feature_commit = repo.create_signed_commit(
        branch_name="feature/governance",
        wallet=reviewer_wallet,
        content={"files": {"governance.json": "{\"mode\":\"simple\"}"}},
        message="Draft branch governance metadata",
    )
    repo.create_signed_vote(feature_commit.id, reviewer_wallet, "approve")

    loaded_repo = Repository.load(demo_root)

    print("Maintainer login verified:", login_ok)
    print(
        "Registered users:",
        [(user.display_name, user.role, user.weight) for user in loaded_repo.list_users()],
    )
    print("Main commit verified:", loaded_repo.verify_commit_signature(first_commit))
    print("Feature commit verified:", loaded_repo.verify_commit_signature(feature_commit))
    print("Main history:", [commit.message for commit in loaded_repo.get_branch_history("main")])
    print(
        "Feature history:",
        [commit.message for commit in loaded_repo.get_branch_history("feature/governance")],
    )


if __name__ == "__main__":
    main()
