"""Tests for authenticated encryption and complete database/photo backup handling."""

import datetime as dt
import io
import os
import tarfile
from zoneinfo import ZoneInfo

import pytest

import scripts.backup_database as backup_database
import scripts.backup_encryption as backup_encryption
import scripts.restore_database as restore_database
from scripts.backup_encryption import EncryptedWriter, decrypt_stream, load_key
from scripts.create_backup_key import create_key
from scripts.schedule_backups import seconds_until_midnight


def _write_key(path, key=b"K" * 32):
    path.write_bytes(key)
    if os.name != "nt":
        path.chmod(0o600)
    return path


def _make_backup(path, key, photos=None, database=b"database dump", extra_entry=None):
    output = io.BytesIO()
    encrypted = EncryptedWriter(output, key)
    with tarfile.open(fileobj=encrypted, mode="w|gz") as archive:
        dump = tarfile.TarInfo("database.dump")
        dump.size = len(database)
        archive.addfile(dump, io.BytesIO(database))
        root = tarfile.TarInfo("photos")
        root.type = tarfile.DIRTYPE
        archive.addfile(root)
        for name, contents in (photos or {}).items():
            photo = tarfile.TarInfo(f"photos/{name}")
            photo.size = len(contents)
            archive.addfile(photo, io.BytesIO(contents))
        if extra_entry:
            member = tarfile.TarInfo(extra_entry)
            member.size = 3
            archive.addfile(member, io.BytesIO(b"bad"))
    encrypted.finish()
    path.write_bytes(output.getvalue())


def test_encrypted_stream_authenticates_all_chunks_and_final_marker():
    key = b"K" * 32
    plaintext = b"a" * backup_encryption.CHUNK_BYTES + b"private photo data"
    encrypted = io.BytesIO()
    writer = EncryptedWriter(encrypted, key)
    writer.write(plaintext)
    writer.finish()
    restored = io.BytesIO()

    decrypt_stream(io.BytesIO(encrypted.getvalue()), restored, key)

    assert restored.getvalue() == plaintext

    tampered = bytearray(encrypted.getvalue())
    tampered[-1] ^= 1
    with pytest.raises(ValueError, match="authentication failed"):
        decrypt_stream(io.BytesIO(tampered), io.BytesIO(), key)
    with pytest.raises(ValueError, match="authentication failed"):
        decrypt_stream(io.BytesIO(encrypted.getvalue()), io.BytesIO(), b"X" * 32)
    with pytest.raises(ValueError, match="truncated"):
        decrypt_stream(io.BytesIO(encrypted.getvalue()[:-1]), io.BytesIO(), key)


def test_load_key_requires_owner_only_permissions_and_exact_key_size(tmp_path):
    key_path = _write_key(tmp_path / "backup.key")
    assert load_key(key_path) == b"K" * 32
    key_path.write_bytes(b"short")
    with pytest.raises(ValueError, match="exactly 32"):
        load_key(key_path)
    if os.name != "nt":
        key_path.write_bytes(b"K" * 32)
        key_path.chmod(0o644)
        with pytest.raises(ValueError, match="permissions"):
            load_key(key_path)


def test_create_key_will_not_overwrite_existing_key(tmp_path):
    key_path = tmp_path / "new.key"

    create_key(key_path)

    assert len(key_path.read_bytes()) == 32
    with pytest.raises(FileExistsError):
        create_key(key_path)
    assert len(key_path.read_bytes()) == 32


def test_create_backup_encrypts_dump_and_photos_and_prunes_by_age(monkeypatch, tmp_path):
    key_path = _write_key(tmp_path / "backup.key")
    photo_dir = tmp_path / "photos"
    photo_dir.mkdir()
    (photo_dir / "7.jpg").write_bytes(b"private photo")
    backup_dir = tmp_path / "backups"
    backup_dir.mkdir()
    expired = backup_dir / "facetrack-expired.ftbak"
    retained = backup_dir / "facetrack-retained.ftbak"
    expired.write_bytes(b"old")
    retained.write_bytes(b"recent")
    now = dt.datetime.now(dt.UTC).timestamp()
    os.utime(expired, (now - 91 * 86400, now - 91 * 86400))
    os.utime(retained, (now - 20 * 86400, now - 20 * 86400))
    monkeypatch.setattr(backup_database, "BACKUP_DIR", backup_dir)
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs.get("env")))
        kwargs["stdout"].write(b"database dump")

    monkeypatch.setattr(backup_database.subprocess, "run", fake_run)

    backup = backup_database.create_backup(
        key_path,
        keep_days=90,
        photos_dir=photo_dir,
        database_url="postgresql+psycopg://user:secret%21@db:5432/attendance",
    )

    assert backup.suffix == ".ftbak"
    assert b"database dump" not in backup.read_bytes()
    assert b"private photo" not in backup.read_bytes()
    assert expired.exists() is False
    assert retained.exists()
    command, environment = calls[0]
    assert command[0] == "pg_dump"
    assert "--format=custom" in command
    assert "secret!" not in command
    assert environment["PGPASSWORD"] == "secret!"

    plaintext = io.BytesIO()
    with backup.open("rb") as source:
        decrypt_stream(source, plaintext, load_key(key_path))
    with tarfile.open(fileobj=io.BytesIO(plaintext.getvalue()), mode="r:gz") as archive:
        assert set(archive.getnames()) == {"database.dump", "photos", "photos/7.jpg"}
        assert archive.extractfile("photos/7.jpg").read() == b"private photo"


def test_create_backup_rejects_symbolic_photo_links(monkeypatch, tmp_path):
    key_path = _write_key(tmp_path / "backup.key")
    photo_dir = tmp_path / "photos"
    photo_dir.mkdir()
    target = tmp_path / "outside.jpg"
    target.write_bytes(b"not to include")
    try:
        (photo_dir / "link.jpg").symlink_to(target)
    except OSError as error:
        pytest.skip(f"Symlink creation is not supported on this host: {error}")
    monkeypatch.setattr(backup_database, "BACKUP_DIR", tmp_path / "backups")
    monkeypatch.setattr(
        backup_database.subprocess, "run", lambda *args, **kwargs: kwargs["stdout"].write(b"dump")
    )

    with pytest.raises(ValueError, match="Symbolic links"):
        backup_database.create_backup(
            key_path, photos_dir=photo_dir, database_url="postgresql://db/app"
        )
    assert list((tmp_path / "backups").glob("*.ftbak")) == []


def test_restore_backup_restores_database_and_replaces_photos(monkeypatch, tmp_path):
    key = b"K" * 32
    key_path = _write_key(tmp_path / "backup.key", key)
    backup = tmp_path / "facetrack.ftbak"
    _make_backup(backup, key, {"7.jpg": b"restored photo"})
    photos_dir = tmp_path / "live-photos"
    photos_dir.mkdir()
    (photos_dir / "old.jpg").write_bytes(b"old photo")
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs["stdin"].read()))

    monkeypatch.setattr(restore_database.subprocess, "run", fake_run)

    restore_database.restore_backup(backup, key_path, photos_dir)

    command, dump = calls[0]
    assert "pg_restore" in command
    assert "--clean" in command
    assert "--if-exists" in command
    assert dump == b"database dump"
    assert sorted(path.name for path in photos_dir.iterdir()) == ["7.jpg"]
    assert (photos_dir / "7.jpg").read_bytes() == b"restored photo"


def test_restore_uses_database_url_without_exposing_password(monkeypatch, tmp_path):
    key_path = _write_key(tmp_path / "backup.key")
    backup = tmp_path / "facetrack.ftbak"
    _make_backup(backup, b"K" * 32, {"7.jpg": b"photo"})
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs["env"], kwargs["stdin"].read()))

    monkeypatch.setattr(restore_database.subprocess, "run", fake_run)

    restore_database.restore_backup(
        backup,
        key_path,
        tmp_path / "live-photos",
        "postgresql+psycopg://user:secret%21@db:5432/attendance",
    )

    command, environment, dump = calls[0]
    assert command[0] == "pg_restore"
    assert "--clean" in command
    assert "secret!" not in command
    assert environment["PGPASSWORD"] == "secret!"
    assert dump == b"database dump"


def test_restore_rejects_tampered_backup_without_changing_live_data(monkeypatch, tmp_path):
    key = b"K" * 32
    key_path = _write_key(tmp_path / "backup.key", key)
    backup = tmp_path / "tampered.ftbak"
    _make_backup(backup, key, {"7.jpg": b"photo"})
    content = bytearray(backup.read_bytes())
    content[-1] ^= 1
    backup.write_bytes(content)
    photos_dir = tmp_path / "live-photos"
    photos_dir.mkdir()
    (photos_dir / "old.jpg").write_bytes(b"preserve")
    monkeypatch.setattr(
        restore_database.subprocess,
        "run",
        lambda *args, **kwargs: pytest.fail("Database restore must not run for invalid backup"),
    )

    with pytest.raises(ValueError, match="authentication failed"):
        restore_database.restore_backup(backup, key_path, photos_dir)
    assert (photos_dir / "old.jpg").read_bytes() == b"preserve"


def test_restore_rejects_unsafe_archive_paths_before_database_restore(monkeypatch, tmp_path):
    key = b"K" * 32
    key_path = _write_key(tmp_path / "backup.key", key)
    backup = tmp_path / "unsafe.ftbak"
    _make_backup(backup, key, extra_entry="../outside.txt")
    monkeypatch.setattr(
        restore_database.subprocess,
        "run",
        lambda *args, **kwargs: pytest.fail("Database restore must not run for unsafe archive"),
    )

    with pytest.raises(ValueError, match="Unsafe path"):
        restore_database.restore_backup(backup, key_path, tmp_path / "live-photos")


def test_restore_failure_preserves_existing_photos(monkeypatch, tmp_path):
    key_path = _write_key(tmp_path / "backup.key")
    backup = tmp_path / "facetrack.ftbak"
    _make_backup(backup, b"K" * 32, {"7.jpg": b"new photo"})
    photos_dir = tmp_path / "live-photos"
    photos_dir.mkdir()
    (photos_dir / "old.jpg").write_bytes(b"preserve")
    monkeypatch.setattr(
        restore_database.subprocess,
        "run",
        lambda *args, **kwargs: (_ for _ in ()).throw(OSError("database unavailable")),
    )

    with pytest.raises(OSError, match="database unavailable"):
        restore_database.restore_backup(backup, key_path, photos_dir)
    assert (photos_dir / "old.jpg").read_bytes() == b"preserve"


def test_photo_swap_failure_rolls_back_old_files(monkeypatch, tmp_path):
    photos_dir = tmp_path / "live-photos"
    photos_dir.mkdir()
    (photos_dir / "old.jpg").write_bytes(b"preserve")
    staging_photos = tmp_path / "staging"
    staging_photos.mkdir()
    (staging_photos / "new.jpg").write_bytes(b"new")
    actual_replace = restore_database.os.replace
    calls = 0

    def fail_second_replace(source, destination):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("photo volume unavailable")
        actual_replace(source, destination)

    monkeypatch.setattr(restore_database.os, "replace", fail_second_replace)

    with pytest.raises(OSError, match="photo volume unavailable"):
        restore_database._replace_photos(staging_photos, photos_dir)

    assert (photos_dir / "old.jpg").read_bytes() == b"preserve"
    assert list(photos_dir.iterdir()) == [photos_dir / "old.jpg"]
    assert not list(tmp_path.glob(".live-photos.before-restore-*"))


def test_restore_backup_requires_existing_file(tmp_path):
    key_path = _write_key(tmp_path / "backup.key")
    with pytest.raises(FileNotFoundError):
        restore_database.restore_backup(tmp_path / "missing.ftbak", key_path)


def test_seconds_until_midnight_uses_company_timezone():
    timezone = dt.timezone(dt.timedelta(hours=3, minutes=30))
    now = dt.datetime(2026, 12, 13, 20, 0, tzinfo=dt.UTC)
    assert seconds_until_midnight(now, timezone) == 30 * 60


def test_seconds_until_midnight_respects_daylight_saving_transition():
    timezone = ZoneInfo("America/New_York")
    now = dt.datetime(2026, 3, 8, 5, 0, tzinfo=dt.UTC)
    assert seconds_until_midnight(now, timezone) == 23 * 60 * 60
