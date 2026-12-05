"""A real Postgres for the tests, thrown away afterwards. Tests that need it are skipped where it isn't installed."""
import os
import shutil
import socket
import subprocess
from itertools import count
from pathlib import Path

import pytest

names = count(1)


@pytest.fixture(scope="session")
def postgres_server(tmp_path_factory):
    if not shutil.which("initdb"):
        pytest.skip("Postgres isn't installed")
    at, env = tmp_path_factory.mktemp("pg"), os.environ | {"LC_ALL": "C"}
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    subprocess.run(["initdb", "-D", at / "db", "-U", "tester", "-A", "trust"], check=True, env=env, stdout=subprocess.DEVNULL)
    subprocess.run(["pg_ctl", "-D", at / "db", "-l", at / "log", "-w", "-o", f"-p {port} -c listen_addresses=127.0.0.1 -c unix_socket_directories=''", "start"],
                   check=True, env=env, stdout=subprocess.DEVNULL)
    yield f"postgres://tester@127.0.0.1:{port}"
    subprocess.run(["pg_ctl", "-D", at / "db", "-m", "immediate", "stop"], env=env, stdout=subprocess.DEVNULL)


@pytest.fixture
def postgres(postgres_server):
    """The address of an empty database."""
    import psycopg
    name = f"t{next(names)}"
    with psycopg.connect(f"{postgres_server}/postgres", autocommit=True) as db:
        db.execute(f"CREATE DATABASE {name}")
    return f"{postgres_server}/{name}"


@pytest.fixture(params=["sqlite", "postgres"])
def database(request, tmp_path):
    """Where the line remembers things: a file on this Mac, Postgres on Heroku."""
    return tmp_path / "calls.db" if request.param == "sqlite" else request.getfixturevalue("postgres")
