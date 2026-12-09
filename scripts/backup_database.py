"""Create a PostgreSQL backup using the Docker Compose database container."""

import argparse
import datetime as dt
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COMPOSE_FILE = ROOT / "docker" / "docker-compose.yml"
ENV_FILE = ROOT / ".env"
BACKUP_DIR = ROOT / "backups"


def compose_command() -> list[str]:
    command = ["docker", "compose", "-f", str(COMPOSE_FILE)]
    if ENV_FILE.is_file():
        command.extend(["--env-file", str(ENV_FILE)])
    return command


def create_backup(keep: int) -> Path:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = dt.datetime.now(tz=dt.UTC).strftime("%Y%m%d-%H%M%S")
    destination = BACKUP_DIR / f"facetrack-{timestamp}.dump"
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
    with destination.open("wb") as output:
        subprocess.run(command, stdout=output, stderr=subprocess.PIPE, check=True)

    if keep > 0:
        old_backups = sorted(
            BACKUP_DIR.glob("facetrack-*.dump"), key=lambda path: path.stat().st_mtime
        )
        for old_backup in old_backups[:-keep]:
            old_backup.unlink()
    return destination


def main() -> int:
    parser = argparse.ArgumentParser(description="Back up the FaceTrack PostgreSQL database.")
    parser.add_argument("--keep", type=int, default=14, help="Number of recent backups to retain")
    args = parser.parse_args()
    if args.keep < 0:
        parser.error("--keep cannot be negative")
    try:
        backup = create_backup(args.keep)
    except FileNotFoundError:
        print("Docker is not available.")
        return 1
    except subprocess.CalledProcessError as error:
        print(error.stderr.decode(errors="replace").strip() or "Database backup failed.")
        return 1
    print(f"Backup created: {backup}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
