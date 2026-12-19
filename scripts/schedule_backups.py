"""Run encrypted database and photo backups at local midnight."""

import argparse
import datetime as dt
import logging
import os
import subprocess
import tarfile
import time
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from scripts.backup_database import DEFAULT_PHOTOS_DIR, create_backup

logger = logging.getLogger("facetrack.backup")


def seconds_until_midnight(now: dt.datetime, timezone: ZoneInfo) -> float:
    local_now = now.astimezone(timezone)
    tomorrow = local_now.date() + dt.timedelta(days=1)
    next_midnight = dt.datetime.combine(tomorrow, dt.time.min, tzinfo=timezone)
    return max(0.0, (next_midnight - now).total_seconds())


def run_scheduler(
    key_file: Path,
    photos_dir: Path,
    retention_days: int,
    timezone: ZoneInfo,
) -> None:
    while True:
        delay = seconds_until_midnight(dt.datetime.now(dt.UTC), timezone)
        logger.info("Next encrypted backup scheduled in %.0f seconds", delay)
        time.sleep(delay)
        try:
            backup = create_backup(
                key_file=key_file,
                keep_days=retention_days,
                photos_dir=photos_dir,
                database_url=os.environ.get("DATABASE_URL"),
            )
        except (OSError, ValueError, subprocess.CalledProcessError, tarfile.TarError) as error:
            logger.exception("Scheduled backup failed: %s", error)
            continue
        logger.info("Encrypted database and photo backup created: %s", backup)


def main() -> int:
    parser = argparse.ArgumentParser(description="Schedule encrypted backups at company midnight.")
    parser.add_argument("--key-file", type=Path, required=True)
    parser.add_argument("--photos-dir", type=Path, default=DEFAULT_PHOTOS_DIR)
    parser.add_argument("--retention-days", type=int, default=90)
    parser.add_argument("--timezone", default=os.environ.get("TIMEZONE", "Asia/Tehran"))
    args = parser.parse_args()
    if args.retention_days < 1:
        parser.error("--retention-days must be at least one")
    try:
        timezone = ZoneInfo(args.timezone)
    except ZoneInfoNotFoundError:
        parser.error(f"Unknown IANA timezone: {args.timezone}")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        run_scheduler(args.key_file, args.photos_dir, args.retention_days, timezone)
    except KeyboardInterrupt:
        logger.info("Backup scheduler stopped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
