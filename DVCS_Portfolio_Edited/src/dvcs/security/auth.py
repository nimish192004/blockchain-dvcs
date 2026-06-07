from __future__ import annotations

import secrets

from dvcs.security.wallet import Wallet


class AuthService:
    @staticmethod
    def issue_challenge(wallet_address: str) -> str:
        nonce = secrets.token_hex(16)
        return f"dvcs-login:{wallet_address}:{nonce}"

    @staticmethod
    def verify_login(wallet: Wallet, challenge: str, signature: str) -> bool:
        return wallet.verify_message(challenge, signature)
