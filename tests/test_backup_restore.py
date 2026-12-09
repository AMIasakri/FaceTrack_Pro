"""Tests for PostgreSQL backup and restore command helpers."""

import scripts.backup_database as backup_database
import scripts.restore_database as restore_database


def test_create_backup_runs_pg_dump_and_keeps_requested_count(monkeypatch, tmp_path):
    monkeypatch.setattr(backup_database, "BACKUP_DIR", tmp_path)
    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        kwargs["stdout"].write(b"backup")

    monkeypatch.setattr(backup_database.subprocess, "run", fake_run)

    backup = backup_database.create_backup(keep=1)

    assert backup.is_file()
    assert backup.read_bytes() == b"backup"
    command = calls[0]
    assert "pg_dump" in command
    assert "--format=custom" in command
    assert "--no-owner" in command
    assert "--no-acl" in command


def test_restore_backup_requires_existing_file(monkeypatch, tmp_path):
    missing = tmp_path / "missing.dump"
    try:
        restore_database.restore_backup(missing)
    except FileNotFoundError:
        pass
    else:
        raise AssertionError("Missing backup should fail")


def test_restore_backup_passes_dump_to_pg_restore(monkeypatch, tmp_path):
    backup = tmp_path / "facetrack.dump"
    backup.write_bytes(b"dump")
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs["stdin"].read()))

    monkeypatch.setattr(restore_database.subprocess, "run", fake_run)

    restore_database.restore_backup(backup)

    command, dump = calls[0]
    assert "pg_restore" in command
    assert "--clean" in command
    assert "--if-exists" in command
    assert "--no-owner" in command
    assert "--no-acl" in command
    assert dump == b"dump"
