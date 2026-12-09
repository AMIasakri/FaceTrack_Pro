"""Restore a PostgreSQL backup only after explicit confirmation."""

import argparse
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COMPOSE_FILE = ROOT / "docker" / "docker-compose.yml"
ENV_FILE = ROOT / ".env"


def compose_command() -> list[str]:
    command = ["docker", "compose", "-f", str(COMPOSE_FILE)]
    if ENV_FILE.is_file():
        command.extend(["--env-file", str(ENV_FILE)])
    return command


def restore_backup(backup: Path) -> None:
    if not backup.is_file():
        raise FileNotFoundError(f"Backup not found: {backup}")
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
    with backup.open("rb") as input_file:
        subprocess.run(command, stdin=input_file, stderr=subprocess.PIPE, check=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Restore a FaceTrack PostgreSQL backup.")
    parser.add_argument("backup", type=Path)
    parser.add_argument(
        "--confirm",
        required=True,
        help="Use --confirm RESTORE to replace the current database",
    )
    args = parser.parse_args()
    if args.confirm != "RESTORE":
        parser.error("--confirm must be exactly RESTORE")
    try:
        restore_backup(args.backup)
    except FileNotFoundError as error:
        print(error)
        return 1
    except subprocess.CalledProcessError as error:
        print(error.stderr.decode(errors="replace").strip() or "Database restore failed.")
        return 1
    print("Database restore completed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
