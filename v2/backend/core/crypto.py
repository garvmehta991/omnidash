"""
Fernet symmetric encryption helpers for OmniDash v2 secrets at rest.

Supports idempotent encryption (`enc:v1:` prefix), dynamic key resolution
(`os.environ` first, then `OMNIDASH_V2_ENV_FILE` or `v2/.env`), and safe
passthrough for legacy unencrypted strings during decryption.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from cryptography.fernet import Fernet, InvalidToken
from dotenv import dotenv_values

SECRET_PREFIX = "enc:v1:"
ENC_PREFIX = SECRET_PREFIX

_DEFAULT_ENV_FILE = Path(__file__).resolve().parent.parent.parent / ".env"


def generate_fernet_key() -> str:
    """Generate a new URL-safe base64-encoded 32-byte Fernet key."""
    return Fernet.generate_key().decode("ascii")


def _resolve_env_file() -> Path:
    override = os.environ.get("OMNIDASH_V2_ENV_FILE", "").strip()
    return Path(override) if override else _DEFAULT_ENV_FILE


def _read_key_from_env_file(env_path: Path) -> str:
    if not env_path.is_file():
        return ""
    values = dotenv_values(env_path)
    raw = values.get("OMNIDASH_V2_FERNET_KEY")
    return raw.strip() if isinstance(raw, str) else ""


def _get_fernet() -> Fernet:
    """Resolve OMNIDASH_V2_FERNET_KEY dynamically without caching or leaking secrets."""
    if "OMNIDASH_V2_FERNET_KEY" in os.environ:
        raw_key = os.environ["OMNIDASH_V2_FERNET_KEY"].strip()
        if not raw_key:
            raise ValueError("OMNIDASH_V2_FERNET_KEY is not configured")
    else:
        raw_key = _read_key_from_env_file(_resolve_env_file())
        if not raw_key:
            raise ValueError("OMNIDASH_V2_FERNET_KEY is not configured")

    try:
        return Fernet(raw_key.encode("utf-8"))
    except Exception as exc:
        raise ValueError("Invalid OMNIDASH_V2_FERNET_KEY") from exc


def is_encrypted_secret(value: Optional[str]) -> bool:
    """Return True if value carries a non-empty enc:v1: encrypted payload."""
    return (
        isinstance(value, str)
        and value.startswith(SECRET_PREFIX)
        and len(value) > len(SECRET_PREFIX)
    )


def encrypt_secret(plaintext: Optional[str]) -> str:
    """
    Encrypt a plaintext secret with Fernet and prefix with `enc:v1:`.
    Idempotent: values already encrypted with `enc:v1:` are returned unchanged.
    """
    if plaintext is None or plaintext == "":
        return ""
    if not isinstance(plaintext, str):
        raise TypeError("Secret value must be a string")
    if plaintext == SECRET_PREFIX:
        raise ValueError("Invalid secret payload")
    if is_encrypted_secret(plaintext):
        return plaintext

    token = _get_fernet().encrypt(plaintext.encode("utf-8")).decode("ascii")
    return f"{SECRET_PREFIX}{token}"


def decrypt_secret(token: Optional[str]) -> str:
    """
    Decrypt an `enc:v1:` Fernet token.
    Legacy values without the `enc:v1:` prefix pass through unchanged.
    """
    if token is None or token == "":
        return ""
    if not isinstance(token, str):
        raise TypeError("Encrypted secret must be a string")
    if not token.startswith(SECRET_PREFIX):
        return token
    if token == SECRET_PREFIX:
        raise ValueError("Invalid encrypted secret payload")

    raw_token = token[len(SECRET_PREFIX):]
    try:
        return _get_fernet().decrypt(raw_token.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError, UnicodeDecodeError) as exc:
        raise ValueError("Failed to decrypt secret") from exc
