"""Restore a complete encrypted PostgreSQL and registration-photo backup."""

import argparse
import os
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path, PurePosixPath
from urllib.parse import parse_qs, unquote, urlsplit

from scripts.backup_encryption import decrypt_stream, load_key

ROOT = Path(__file__).resolve().parent.parent
COMPOSE_FILE = ROOT / "docker" / "docker-compose.yml"
ENV_FILE = ROOT / ".env"
DEFAULT_PHOTOS_DIR = ROOT / "data" / "faces"


def compose_command() -> list[str]:
    command = ["docker", "compose", "-f", str(COMPOSE_FILE)]
    if ENV_FILE.is_file():
        command.extend(["--env-file", str(ENV_FILE)])
    return command


def _extract_backup(archive_path: Path, database_dump: Path, staging_photos: Path) -> None:
    with tarfile.open(archive_path, mode="r:gz") as archive:
        members = archive.getmembers()
        names: set[str] = set()
        database_found = False
        photos_root_found = False
        for member in members:
            name = PurePosixPath(member.name)
            if (
                name.is_absolute()
                or not name.parts
                or any(
                    part in {"", ".", ".."} or ":" in part or "\\" in part for part in name.parts
                )
            ):
                raise ValueError(f"Unsafe path in backup archive: {member.name}")
            if member.name in names:
                raise ValueError(f"Duplicate path in backup archive: {member.name}")
            names.add(member.name)
            if member.name == "database.dump":
                if not member.isfile():
                    raise ValueError("Database dump entry is not a regular file")
                database_found = True
            elif member.name == "photos":
                if not member.isdir():
                    raise ValueError("Photos entry is not a directory")
                photos_root_found = True
            elif member.name.startswith("photos/"):
                if not (member.isfile() or member.isdir()):
                    raise ValueError(f"Unsupported entry in photo backup: {member.name}")
            else:
                raise ValueError(f"Unexpected path in backup archive: {member.name}")

        if not database_found or not photos_root_found:
            raise ValueError("Backup archive must contain database.dump and photos/")

        for member in members:
            if member.name == "database.dump":
                source = archive.extractfile(member)
                if source is None:
                    raise ValueError("Database dump could not be read")
                with source, database_dump.open("xb") as dump_output:
                    shutil.copyfileobj(source, dump_output)
                if os.name != "nt":
                    database_dump.chmod(0o600)
            elif member.name.startswith("photos/"):
                relative_parts = PurePosixPath(member.name).parts[1:]
                destination = staging_photos.joinpath(*relative_parts)
                if member.isdir():
                    destination.mkdir(parents=True, exist_ok=True)
                else:
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    source = archive.extractfile(member)
                    if source is None:
                        raise ValueError(f"Photo could not be read: {member.name}")
                    with source, destination.open("xb") as output:
                        shutil.copyfileobj(source, output)


def _pg_restore_command(database_url: str) -> tuple[list[str], dict[str, str]]:
    parsed = urlsplit(database_url)
    if parsed.scheme not in {"postgres", "postgresql", "postgresql+psycopg"}:
        raise ValueError("DATABASE_URL must use PostgreSQL")
    if not parsed.hostname or not parsed.path.lstrip("/"):
        raise ValueError("DATABASE_URL must include a PostgreSQL host and database name")
    command = [
        "pg_restore",
        "--host",
        parsed.hostname,
        "--port",
        str(parsed.port or 5432),
        "--username",
        unquote(parsed.username or "postgres"),
        "--dbname",
        unquote(parsed.path.lstrip("/")),
        "--clean",
        "--if-exists",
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


def _restore_database(database_dump: Path, database_url: str | None = None) -> None:
    if database_url:
        command, environment = _pg_restore_command(database_url)
    else:
        command = compose_command() + [
            "exec",
            "-T",
            "db",
            "pg_restore",
            "--clean",
            "--if-exists",
            "--no-owner",
            "--no-acl",
            "-U",
            "facetrack",
            "-d",
            "facetrack",
        ]
        environment = None
    with database_dump.open("rb") as input_file:
        subprocess.run(
            command, stdin=input_file, stderr=subprocess.PIPE, check=True, env=environment
        )


def _replace_photos(staging_photos: Path, photos_dir: Path) -> None:
    if photos_dir.is_symlink():
        raise ValueError(f"Photo directory must not be a symbolic link: {photos_dir}")
    if photos_dir.exists() and not photos_dir.is_dir():
        raise ValueError(f"Photo path must be a directory: {photos_dir}")
    photos_dir.parent.mkdir(parents=True, exist_ok=True)
    photos_dir.mkdir(parents=True, exist_ok=True)
    previous_photos = Path(
        tempfile.mkdtemp(prefix=f".{photos_dir.name}.before-restore-", dir=photos_dir.parent)
    )
    existing_moved: list[Path] = []
    restored_moved: list[Path] = []
    try:
        for path in list(photos_dir.iterdir()):
            os.replace(path, previous_photos / path.name)
            existing_moved.append(previous_photos / path.name)
        for path in list(staging_photos.iterdir()):
            os.replace(path, photos_dir / path.name)
            restored_moved.append(photos_dir / path.name)
    except OSError:
        for path in restored_moved:
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path)
            else:
                path.unlink(missing_ok=True)
        for path in existing_moved:
            os.replace(path, photos_dir / path.name)
        shutil.rmtree(previous_photos)
        raise
    else:
        shutil.rmtree(previous_photos)


def restore_backup(
    backup: Path,
    key_file: Path,
    photos_dir: Path = DEFAULT_PHOTOS_DIR,
    database_url: str | None = None,
) -> None:
    if not backup.is_file():
        raise FileNotFoundError(f"Backup not found: {backup}")
    key = load_key(key_file)
    photos_dir = Path(os.path.abspath(photos_dir))
    photos_dir.parent.mkdir(parents=True, exist_ok=True)
    staging_photos = Path(
        tempfile.mkdtemp(prefix=f".{photos_dir.name}.restore-", dir=photos_dir.parent)
    )
    if os.name != "nt":
        staging_photos.chmod(0o700)
    try:
        with tempfile.TemporaryDirectory(prefix="facetrack-restore-") as temp_name:
            temp_dir = Path(temp_name)
            if os.name != "nt":
                temp_dir.chmod(0o700)
            archive_path = temp_dir / "backup.tar.gz"
            database_dump = temp_dir / "database.dump"
            with backup.open("rb") as source, archive_path.open("xb") as destination:
                decrypt_stream(source, destination, key)
            if os.name != "nt":
                archive_path.chmod(0o600)
            _extract_backup(archive_path, database_dump, staging_photos)
            _restore_database(database_dump, database_url)
        _replace_photos(staging_photos, photos_dir)
    finally:
        if staging_photos.exists():
            shutil.rmtree(staging_photos)


def main() -> int:
    parser = argparse.ArgumentParser(description="Restore a complete encrypted FaceTrack backup.")
    parser.add_argument("backup", type=Path)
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
        "--confirm",
        required=True,
        help="Use --confirm RESTORE to replace the current database and photo directory",
    )
    args = parser.parse_args()
    if args.confirm != "RESTORE":
        parser.error("--confirm must be exactly RESTORE")
    try:
        restore_backup(args.backup, args.key_file, args.photos_dir, args.database_url)
    except FileNotFoundError as error:
        print(error)
        return 1
    except subprocess.CalledProcessError as error:
        print(error.stderr.decode(errors="replace").strip() or "Database restore failed.")
        return 1
    except (OSError, ValueError, tarfile.TarError) as error:
        print(f"Restore failed: {error}")
        return 1
    print("Database and registration photos restored.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
