from __future__ import annotations

import argparse
import json
from pathlib import Path

from dvcs import Repository, User, Wallet


def main() -> None:
    parser = argparse.ArgumentParser(description="DVCS local repository CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser("init", help="Initialize a repository")
    init_parser.add_argument("--repo", required=True)

    wallet_parser = subparsers.add_parser("wallet-create", help="Create a simulated wallet")
    wallet_parser.add_argument("--output", help="Optional output file for the wallet JSON")

    register_parser = subparsers.add_parser("register-user", help="Register a user in a repo")
    register_parser.add_argument("--repo", required=True)
    register_parser.add_argument("--private-key-file", required=True)
    register_parser.add_argument("--role", default="developer")
    register_parser.add_argument("--weight", type=int, default=1)
    register_parser.add_argument("--display-name", default="")

    branch_parser = subparsers.add_parser("create-branch", help="Create a branch")
    branch_parser.add_argument("--repo", required=True)
    branch_parser.add_argument("--name", required=True)
    branch_parser.add_argument("--from-branch")
    branch_parser.add_argument("--description", default="")
    branch_parser.add_argument("--consensus-type", default="simple")
    branch_parser.add_argument("--required-votes", type=int, default=1)
    branch_parser.add_argument("--threshold", type=int)
    branch_parser.add_argument(
        "--eligible-voters",
        default="developer,maintainer,admin",
        help="Comma-separated role list",
    )

    commit_parser = subparsers.add_parser("propose-commit", help="Create a signed commit proposal")
    commit_parser.add_argument("--repo", required=True)
    commit_parser.add_argument("--private-key-file", required=True)
    commit_parser.add_argument("--branch", required=True)
    commit_parser.add_argument("--message", required=True)
    commit_parser.add_argument("--content", required=True, help="Raw text or JSON content")

    vote_parser = subparsers.add_parser("vote", help="Cast a vote on a commit")
    vote_parser.add_argument("--repo", required=True)
    vote_parser.add_argument("--private-key-file", required=True)
    vote_parser.add_argument("--commit-id", required=True)
    vote_parser.add_argument("--vote", choices=["approve", "reject"], required=True)

    state_parser = subparsers.add_parser("show-state", help="Show repository state")
    state_parser.add_argument("--repo", required=True)

    args = parser.parse_args()

    if args.command == "init":
        repo = Repository.init(args.repo)
        print(json.dumps(repo.snapshot(), indent=2))
        return

    if args.command == "wallet-create":
        wallet = Wallet.create()
        payload = {
            "wallet_address": wallet.wallet_address,
            "public_key": wallet.public_key_pem,
            "private_key": wallet.private_key_pem,
        }
        if args.output:
            Path(args.output).write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(json.dumps(payload, indent=2))
        return

    repo = Repository.load(args.repo)

    if args.command == "register-user":
        wallet = Wallet.from_private_key(Path(args.private_key_file).read_text(encoding="utf-8"))
        user = repo.upsert_user(
            User(
                wallet_address=wallet.wallet_address,
                public_key=wallet.public_key_pem,
                role=args.role,
                weight=args.weight,
                display_name=args.display_name,
            )
        )
        print(json.dumps(user.to_dict(), indent=2))
        return

    if args.command == "create-branch":
        branch = repo.create_branch(
            name=args.name,
            from_branch=args.from_branch,
            description=args.description,
            consensus_type=args.consensus_type,
            required_votes=args.required_votes,
            threshold=args.threshold,
            eligible_voters=[role.strip() for role in args.eligible_voters.split(",") if role.strip()],
        )
        print(json.dumps(branch.to_dict(), indent=2))
        return

    if args.command == "propose-commit":
        wallet = Wallet.from_private_key(Path(args.private_key_file).read_text(encoding="utf-8"))
        try:
            content = json.loads(args.content)
        except json.JSONDecodeError:
            content = {"text": args.content}
        commit = repo.create_signed_commit(
            branch_name=args.branch,
            wallet=wallet,
            content=content,
            message=args.message,
        )
        print(json.dumps(commit.to_dict(), indent=2))
        return

    if args.command == "vote":
        wallet = Wallet.from_private_key(Path(args.private_key_file).read_text(encoding="utf-8"))
        vote = repo.create_signed_vote(args.commit_id, wallet, args.vote)
        print(json.dumps(vote.to_dict(), indent=2))
        return

    if args.command == "show-state":
        print(json.dumps(repo.snapshot(), indent=2))


if __name__ == "__main__":
    main()
