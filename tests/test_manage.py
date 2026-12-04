"""Консольные команды запускаются в новом процессе, без импортов веб-приложения."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from busyer.core.database import create_db_engine
from busyer.models import Item, User


def run_command(settings, directory, command, edition="personal", *args, input=None):
    env = {**os.environ, "BUSYER_DATABASE_URL": settings.database_url, "BUSYER_EDITION": edition}
    return subprocess.run(
        [str(Path(sys.executable).with_name("busyer")), command, *args],
        cwd=directory,
        env=env,
        input=input,
        text=True,
        capture_output=True,
        timeout=30,
    )


def test_init_and_seed_work_in_separate_processes(settings, tmp_path):
    for command in ("init-db", "seed-demo", "seed-demo"):
        result = run_command(settings, tmp_path, command)
        assert result.returncode == 0, result.stderr
    engine = create_db_engine(settings.database_url)
    try:
        with Session(engine) as session:
            assert len(list(session.scalars(select(Item)))) == 4
    finally:
        engine.dispose()


def test_enterprise_admin_bootstrap_in_separate_process(settings, tmp_path):
    if not settings.database_url.startswith("postgresql"):
        pytest.skip("Enterprise CLI требует PostgreSQL")
    result = run_command(settings, tmp_path, "init-db", "enterprise")
    assert result.returncode == 0, result.stderr
    result = run_command(
        settings,
        tmp_path,
        "create-admin",
        "enterprise",
        "--username",
        "test-admin",
        "--password-stdin",
        input="test-admin-password\n",
    )
    assert result.returncode == 0, result.stderr
    engine = create_db_engine(settings.database_url)
    try:
        with Session(engine) as session:
            user = session.scalar(select(User).where(User.username == "test-admin"))
            assert user.role == "admin" and user.password_hash
    finally:
        engine.dispose()
    again = run_command(
        settings,
        tmp_path,
        "create-admin",
        "enterprise",
        "--username",
        "other-admin",
        "--password-stdin",
        input="another-admin-password\n",
    )
    assert again.returncode != 0 and "Администратор уже создан" in again.stderr
