"""Authenticated, chunked encryption for backup archives."""

import os
import struct
from typing import BinaryIO

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGIC = b"FTBK01"
KEY_BYTES = 32
NONCE_PREFIX_BYTES = 8
NONCE_BYTES = 12
TAG_BYTES = 16
CHUNK_BYTES = 1024 * 1024
_LENGTH = struct.Struct(">I")


def load_key(path: str | os.PathLike[str]) -> bytes:
    key_path = os.fspath(path)
    if os.path.islink(key_path):
        raise ValueError("The backup encryption key must not be a symbolic link")
    try:
        mode = os.stat(key_path).st_mode
    except OSError as error:
        raise OSError(f"Cannot access backup encryption key: {key_path}") from error
    if os.name != "nt" and mode & 0o077:
        raise ValueError("Backup encryption key permissions must be restricted to its owner")
    with open(key_path, "rb") as key_file:
        key = key_file.read(KEY_BYTES + 1)
    if len(key) != KEY_BYTES:
        raise ValueError("Backup encryption key must contain exactly 32 random bytes")
    return key


class EncryptedWriter:
    """Write length-prefixed AES-GCM chunks with an authenticated end marker."""

    def __init__(self, output: BinaryIO, key: bytes):
        if len(key) != KEY_BYTES:
            raise ValueError("Backup encryption key must contain exactly 32 bytes")
        self._output = output
        self._cipher = AESGCM(key)
        self._prefix = os.urandom(NONCE_PREFIX_BYTES)
        self._header = MAGIC + self._prefix
        self._output.write(self._header)
        self._buffer = bytearray()
        self._counter = 0
        self._total = 0
        self._finished = False

    def writable(self) -> bool:
        return True

    def write(self, data: bytes) -> int:
        if self._finished:
            raise ValueError("Cannot write to a finished encrypted stream")
        view = memoryview(data)
        self._buffer.extend(view)
        self._total += len(view)
        while len(self._buffer) >= CHUNK_BYTES:
            self._write_chunk(bytes(self._buffer[:CHUNK_BYTES]))
            del self._buffer[:CHUNK_BYTES]
        return len(view)

    def flush(self) -> None:
        self._output.flush()

    def finish(self) -> None:
        if self._finished:
            return
        if self._buffer:
            self._write_chunk(bytes(self._buffer))
            self._buffer.clear()
        final_aad = (
            self._header
            + b"FINAL"
            + self._counter.to_bytes(4, "big")
            + self._total.to_bytes(8, "big")
        )
        final_tag = self._cipher.encrypt(self._nonce(self._counter), b"", final_aad)
        self._output.write(_LENGTH.pack(0))
        self._output.write(final_tag)
        self._output.flush()
        self._finished = True

    def _nonce(self, counter: int) -> bytes:
        return self._prefix + counter.to_bytes(4, "big")

    def _write_chunk(self, plaintext: bytes) -> None:
        if self._counter >= 2**32:
            raise ValueError("Encrypted backup exceeds the supported chunk count")
        aad = self._header + self._counter.to_bytes(4, "big")
        ciphertext = self._cipher.encrypt(self._nonce(self._counter), plaintext, aad)
        self._output.write(_LENGTH.pack(len(ciphertext)))
        self._output.write(ciphertext)
        self._counter += 1


def decrypt_stream(source: BinaryIO, destination: BinaryIO, key: bytes) -> None:
    """Authenticate and decrypt a complete backup stream to a file."""
    header = _read_exact(source, len(MAGIC) + NONCE_PREFIX_BYTES)
    if header[: len(MAGIC)] != MAGIC:
        raise ValueError("Not a supported FaceTrack encrypted backup")
    prefix = header[len(MAGIC) :]
    if len(key) != KEY_BYTES:
        raise ValueError("Backup encryption key must contain exactly 32 bytes")
    cipher = AESGCM(key)
    counter = 0
    total = 0
    while True:
        length = _LENGTH.unpack(_read_exact(source, _LENGTH.size))[0]
        if length == 0:
            final_tag = _read_exact(source, TAG_BYTES)
            final_aad = header + b"FINAL" + counter.to_bytes(4, "big") + total.to_bytes(8, "big")
            try:
                cipher.decrypt(prefix + counter.to_bytes(4, "big"), final_tag, final_aad)
            except InvalidTag as error:
                raise ValueError("Encrypted backup authentication failed") from error
            if source.read(1):
                raise ValueError("Unexpected data follows the encrypted backup")
            return
        if length < TAG_BYTES or length > CHUNK_BYTES + TAG_BYTES:
            raise ValueError("Encrypted backup contains an invalid chunk length")
        ciphertext = _read_exact(source, length)
        if counter >= 2**32:
            raise ValueError("Encrypted backup exceeds the supported chunk count")
        aad = header + counter.to_bytes(4, "big")
        try:
            plaintext = cipher.decrypt(prefix + counter.to_bytes(4, "big"), ciphertext, aad)
        except InvalidTag as error:
            raise ValueError("Encrypted backup authentication failed") from error
        destination.write(plaintext)
        total += len(plaintext)
        counter += 1


def _read_exact(source: BinaryIO, count: int) -> bytes:
    chunks = bytearray()
    while len(chunks) < count:
        part = source.read(count - len(chunks))
        if not part:
            raise ValueError("Encrypted backup is truncated")
        chunks.extend(part)
    return bytes(chunks)
