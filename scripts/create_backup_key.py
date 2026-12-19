"""Generate a new random key for encrypted FaceTrack backups."""

import argparse
import os
import secrets
from pathlib import Path

from scripts.backup_encryption import KEY_BYTES


def create_key(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    descriptor = os.open(path, flags, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as key_file:
            key_file.write(secrets.token_bytes(KEY_BYTES))
    except OSError:
        path.unlink(missing_ok=True)
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description="Create a random 256-bit backup encryption key.")
    parser.add_argument("key_file", type=Path)
    args = parser.parse_args()
    try:
        create_key(args.key_file)
    except FileExistsError:
        parser.error(f"Refusing to overwrite existing key file: {args.key_file}")
    except OSError as error:
        parser.error(f"Could not create key file: {error}")
    print(f"Backup encryption key created: {args.key_file}")
    print("Store a protected offline copy. Restoring backups requires this exact key.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
