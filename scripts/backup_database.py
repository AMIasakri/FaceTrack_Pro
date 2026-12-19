"""Create an encrypted PostgreSQL and registration-photo backup using Docker Compose."""

import argparse
import datetime as dt
import os
import subprocess
import tarfile
import tempfile
from pathlib import Path
from typing import BinaryIO, cast
from urllib.parse import parse_qs, unquote, urlsplit

from scripts.backup_encryption import EncryptedWriter, load_key

ROOT = Path(__file__).resolve().parent.parent
COMPOSE_FILE = ROOT / "docker" / "docker-compose.yml"
ENV_FILE = ROOT / ".env"
BACKUP_DIR = ROOT / "backups"
DEFAULT_PHOTOS_DIR = ROOT / "data" / "faces"


def compose_command() -> list[str]:
    command = ["docker", "compose", "-f", str(COMPOSE_FILE)]
    if ENV_FILE.is_file():
        command.extend(["--env-file", str(ENV_FILE)])
    return command


def _add_photos(archive: tarfile.TarFile, photos_dir: Path) -> None:
    photos_root = tarfile.TarInfo("photos")
    photos_root.type = tarfile.DIRTYPE
    archive.addfile(photos_root)
    if photos_dir.is_symlink():
        raise ValueError(f"Photo path must not be a symbolic link: {photos_dir}")
    if not photos_dir.exists():
        return
    if not photos_dir.is_dir():
        raise ValueError(f"Photo path must be a regular directory: {photos_dir}")
    for path in sorted(photos_dir.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"Symbolic links are not supported in photo backups: {path}")
        if path.is_dir() or path.is_file():
            archive.add(
                path, arcname=f"photos/{path.relative_to(photos_dir).as_posix()}", recursive=False
            )
        else:
            raise ValueError(f"Unsupported file in photo directory: {path}")


def _prune_backups(keep_days: int, now: dt.datetime) -> None:
    cutoff = (now - dt.timedelta(days=keep_days)).timestamp()
    for path in BACKUP_DIR.glob("facetrack-*.ftbak"):
        if path.stat().st_mtime < cutoff:
            path.unlink()


def _pg_dump_command(database_url: str) -> tuple[list[str], dict[str, str]]:
    parsed = urlsplit(database_url)
    if parsed.scheme not in {"postgres", "postgresql", "postgresql+psycopg"}:
        raise ValueError("DATABASE_URL must use PostgreSQL")
    if not parsed.hostname or not parsed.path.lstrip("/"):
        raise ValueError("DATABASE_URL must include a PostgreSQL host and database name")
    command = [
        "pg_dump",
        "--host",
        parsed.hostname,
        "--port",
        str(parsed.port or 5432),
        "--username",
        unquote(parsed.username or "postgres"),
        "--dbname",
        unquote(parsed.path.lstrip("/")),
        "--format=custom",
        "--no-owner",
        "--no-acl",
    ]
    environment = os.environ.copy()
    environment.pop("PGPASSWORD", None)
    environment.pop("PGSSLMODE", None)
    if parsed.password is not None:
        environment["PGPASSWORD"] = unquote(parsed.password)
    query = parse_qs(parsed.query)
    if "sslmode" in query:
        environment["PGSSLMODE"] = query["sslmode"][-1]
    return command, environment


def create_backup(
    key_file: Path,
    keep_days: int = 90,
    photos_dir: Path = DEFAULT_PHOTOS_DIR,
    database_url: str | None = None,
) -> Path:
    if keep_days < 1:
        raise ValueError("Retention days must be at least one")
    key = load_key(key_file)
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)

    now = dt.datetime.now(dt.UTC)
    timestamp = now.strftime("%Y%m%d-%H%M%S-%f")
    destination = BACKUP_DIR / f"facetrack-{timestamp}.ftbak"
    temporary_output = BACKUP_DIR / f".facetrack-{timestamp}.tmp"
    try:
        with tempfile.TemporaryDirectory(prefix="facetrack-backup-") as temp_name:
            temp_dir = Path(temp_name)
            if os.name != "nt":
                temp_dir.chmod(0o700)
            database_dump = temp_dir / "database.dump"
            with database_dump.open("wb") as output:
                if database_url:
                    command, environment = _pg_dump_command(database_url)
                    subprocess.run(
                        command,
                        stdout=output,
                        stderr=subprocess.PIPE,
                        check=True,
                        env=environment,
                    )
                else:
                    command = compose_command() + [
                        "exec",
                        "-T",
                        "db",
                        "pg_dump",
                        "-U",
                        "facetrack",
                        "-d",
                        "facetrack",
                        "--format=custom",
                        "--no-owner",
                        "--no-acl",
                    ]
                    subprocess.run(command, stdout=output, stderr=subprocess.PIPE, check=True)
            if os.name != "nt":
                database_dump.chmod(0o600)

            with temporary_output.open("xb") as output:
                if os.name != "nt":
                    temporary_output.chmod(0o600)
                encrypted = EncryptedWriter(output, key)
                with tarfile.open(fileobj=cast(BinaryIO, encrypted), mode="w|gz") as archive:
                    archive.add(database_dump, arcname="database.dump", recursive=False)
                    _add_photos(archive, photos_dir)
                encrypted.finish()
        os.replace(temporary_output, destination)
    finally:
        temporary_output.unlink(missing_ok=True)

    _prune_backups(keep_days, now)
    return destination


def main() -> int:
    parser = argparse.ArgumentParser(description="Create an encrypted PostgreSQL and photo backup.")
    parser.add_argument("--key-file", type=Path, required=True, help="Path to the 32-byte key file")
    parser.add_argument(
        "--database-url",
        default=os.environ.get("DATABASE_URL"),
        help="PostgreSQL connection URL (defaults to DATABASE_URL, or Docker Compose when unset)",
    )
    parser.add_argument(
        "--photos-dir",
        type=Path,
        default=DEFAULT_PHOTOS_DIR,
        help=f"Registration photo directory (default: {DEFAULT_PHOTOS_DIR})",
    )
    parser.add_argument(
        "--retention-days", type=int, default=90, help="Keep encrypted backups for this many days"
    )
    args = parser.parse_args()
    if args.retention_days < 1:
        parser.error("--retention-days must be at least one")
    try:
        backup = create_backup(
            args.key_file, args.retention_days, args.photos_dir, args.database_url
        )
    except FileNotFoundError as error:
        print(f"Required file or executable was not found: {error}")
        return 1
    except subprocess.CalledProcessError as error:
        print(error.stderr.decode(errors="replace").strip() or "Database backup failed.")
        return 1
    except (OSError, ValueError, tarfile.TarError) as error:
        print(f"Backup failed: {error}")
        return 1
    print(f"Encrypted backup created: {backup}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
