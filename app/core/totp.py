"""TOTP helpers for privileged administrator MFA."""

import base64
import binascii
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.config import settings

_PREFIX = b"FTOTP1"


def generate_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def provisioning_uri(secret: str, account_name: str) -> str:
    return (
        "otpauth://totp/"
        + quote(f"FaceTrack Pro:{account_name}")
        + "?secret="
        + secret
        + "&issuer="
        + quote(settings.APP_NAME)
        + "&digits=6&period=30"
    )


def _decode_secret(secret: str) -> bytes:
    padding = "=" * ((8 - len(secret) % 8) % 8)
    return base64.b32decode(secret.upper() + padding)


def verify_totp(secret: str, code: str, now: float | None = None) -> bool:
    if not code.isdigit() or len(code) != 6:
        return False
    try:
        key = _decode_secret(secret)
    except (binascii.Error, ValueError):
        return False
    timestamp = time.time() if now is None else now
    counter = int(timestamp) // 30
    for offset in (-1, 0, 1):
        value = counter + offset
        message = struct.pack(">Q", value)
        digest = hmac.new(key, message, hashlib.sha1).digest()
        offset_byte = digest[-1] & 0x0F
        binary = struct.unpack(">I", digest[offset_byte : offset_byte + 4])[0] & 0x7FFFFFFF
        candidate = f"{binary % 1_000_000:06d}"
        if hmac.compare_digest(candidate, code):
            return True
    return False


def _encryption_key() -> bytes:
    return hashlib.sha256(("facetrack-mfa:" + settings.JWT_SECRET_KEY).encode()).digest()


def encrypt_secret(secret: str) -> str:
    nonce = secrets.token_bytes(12)
    ciphertext = AESGCM(_encryption_key()).encrypt(nonce, secret.encode("ascii"), _PREFIX)
    return (_PREFIX + nonce + ciphertext).hex()


def decrypt_secret(encoded: str) -> str | None:
    try:
        payload = bytes.fromhex(encoded)
        if not payload.startswith(_PREFIX) or len(payload) < len(_PREFIX) + 12 + 16:
            return None
        nonce = payload[len(_PREFIX) : len(_PREFIX) + 12]
        ciphertext = payload[len(_PREFIX) + 12 :]
        plain = AESGCM(_encryption_key()).decrypt(nonce, ciphertext, _PREFIX)
        return plain.decode("ascii")
    except (InvalidTag, ValueError, UnicodeDecodeError):
        return None
