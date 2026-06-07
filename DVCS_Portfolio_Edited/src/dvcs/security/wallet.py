from __future__ import annotations

import base64
import hashlib
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path


def _run_openssl(args: list[str], *, input_text: str | None = None) -> str:
    completed = subprocess.run(
        ["openssl", *args],
        input=input_text,
        text=True,
        capture_output=True,
        check=True,
    )
    return completed.stdout


@dataclass
class Wallet:
    wallet_address: str
    private_key_pem: str
    public_key_pem: str

    @classmethod
    def create(cls) -> "Wallet":
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            private_key_path = temp_path / "private.pem"
            public_key_path = temp_path / "public.pem"

            _run_openssl(
                ["ecparam", "-name", "prime256v1", "-genkey", "-noout", "-out", str(private_key_path)]
            )
            _run_openssl(
                ["ec", "-in", str(private_key_path), "-pubout", "-out", str(public_key_path)]
            )

            private_key_pem = private_key_path.read_text(encoding="utf-8")
            public_key_pem = public_key_path.read_text(encoding="utf-8")

        wallet_address = cls._derive_wallet_address(public_key_pem)
        return cls(
            wallet_address=wallet_address,
            private_key_pem=private_key_pem,
            public_key_pem=public_key_pem,
        )

    @classmethod
    def from_private_key(cls, private_key_pem: str) -> "Wallet":
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            private_key_path = temp_path / "private.pem"
            public_key_path = temp_path / "public.pem"
            private_key_path.write_text(private_key_pem, encoding="utf-8")
            _run_openssl(
                ["ec", "-in", str(private_key_path), "-pubout", "-out", str(public_key_path)]
            )
            public_key_pem = public_key_path.read_text(encoding="utf-8")

        return cls(
            wallet_address=cls._derive_wallet_address(public_key_pem),
            private_key_pem=private_key_pem,
            public_key_pem=public_key_pem,
        )

    @staticmethod
    def _derive_wallet_address(public_key_pem: str) -> str:
        digest = hashlib.sha256(public_key_pem.encode("utf-8")).hexdigest()
        return f"0x{digest[-40:]}"

    def sign_message(self, message: str) -> str:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            private_key_path = temp_path / "private.pem"
            payload_path = temp_path / "payload.txt"
            signature_path = temp_path / "signature.bin"

            private_key_path.write_text(self.private_key_pem, encoding="utf-8")
            payload_path.write_text(message, encoding="utf-8")

            _run_openssl(
                [
                    "dgst",
                    "-sha256",
                    "-sign",
                    str(private_key_path),
                    "-out",
                    str(signature_path),
                    str(payload_path),
                ]
            )
            signature_bytes = signature_path.read_bytes()

        return base64.b64encode(signature_bytes).decode("utf-8")

    def verify_message(self, message: str, signature: str) -> bool:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            public_key_path = temp_path / "public.pem"
            payload_path = temp_path / "payload.txt"
            signature_path = temp_path / "signature.bin"

            public_key_path.write_text(self.public_key_pem, encoding="utf-8")
            payload_path.write_text(message, encoding="utf-8")
            signature_path.write_bytes(base64.b64decode(signature.encode("utf-8")))

            completed = subprocess.run(
                [
                    "openssl",
                    "dgst",
                    "-sha256",
                    "-verify",
                    str(public_key_path),
                    "-signature",
                    str(signature_path),
                    str(payload_path),
                ],
                capture_output=True,
                text=True,
            )
            return completed.returncode == 0
