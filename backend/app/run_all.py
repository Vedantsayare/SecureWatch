"""Run database setup, the detector and the API in one container (for single-service hosts).

Reads OWNER_DATABASE_URL, the database owner's connection string. Setup runs with it; the
API and the detector get the same address with the restricted APP_DB_USER login, so they
never hold the owner's password. If either long-running process stops, the others are
stopped too and the container exits, so the host restarts it.
"""

import os
import signal
import subprocess
import sys
import time
from urllib.parse import quote, unquote, urlsplit, urlunsplit


def _with_login(url: str, user: str, password: str) -> str:
    parts = urlsplit(url)
    host = parts.hostname or ""
    # LISTEN/NOTIFY needs a direct connection; a transaction pooler would drop it.
    host = host.replace("-pooler.", ".")
    if parts.port:
        host = f"{host}:{parts.port}"
    login = f"{quote(user, safe='')}:{quote(password, safe='')}@{host}"
    return urlunsplit(("postgresql+psycopg", login, parts.path, parts.query, ""))


def _env(**overrides: str) -> dict[str, str]:
    env = {
        k: v for k, v in os.environ.items() if k not in ("OWNER_DATABASE_URL", "POSTGRES_PASSWORD")
    }
    env.update(overrides)
    return env


def main() -> None:
    owner = os.environ.get("OWNER_DATABASE_URL", "")
    if not owner:
        sys.exit("OWNER_DATABASE_URL is required but not set")
    parts = urlsplit(owner)
    owner_url = _with_login(owner, unquote(parts.username or ""), unquote(parts.password or ""))
    app_url = _with_login(
        owner, os.environ.get("APP_DB_USER", ""), os.environ.get("APP_DB_PASSWORD", "")
    )

    # Fail with a message instead of waiting forever on an unreachable database or a held lock.
    setup_env = _env(
        DATABASE_URL=owner_url,
        PGCONNECT_TIMEOUT="20",
    )
    try:
        setup = subprocess.run(
            [sys.executable, "-m", "app.bootstrap"], env=setup_env, check=False, timeout=300
        )
    except subprocess.TimeoutExpired:
        sys.exit("Database setup did not finish within 5 minutes.")
    if setup.returncode:
        sys.exit(setup.returncode)
    sys.stdout.write("Starting the detector and the API.\n")
    sys.stdout.flush()

    port = int(os.environ.get("PORT", "8000"))
    env = _env(DATABASE_URL=app_url)
    children = [
        subprocess.Popen([sys.executable, "-m", "app.detector.main"], env=env),
        subprocess.Popen(  # noqa: S603 - fixed arguments; the port is an integer
            [
                sys.executable,
                "-m",
                "gunicorn",
                "app.main:app",
                "-c",
                "gunicorn.conf.py",
                "--bind",
                f"0.0.0.0:{port}",
            ],
            env=env,
        ),
    ]

    def stop(*_: object) -> None:
        for child in children:
            if child.poll() is None:
                child.terminate()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    while all(child.poll() is None for child in children):
        time.sleep(1)
    stop()
    for child in children:
        try:
            child.wait(timeout=15)
        except subprocess.TimeoutExpired:
            child.kill()
    sys.exit(1)


if __name__ == "__main__":
    main()
