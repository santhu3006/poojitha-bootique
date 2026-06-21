from __future__ import annotations

import os
from pathlib import Path

import psycopg
import pytest


ROOT_DIR = Path(__file__).resolve().parents[1]


def load_env(file_path: Path) -> None:
    if not file_path.exists():
        return

    for line in file_path.read_text(encoding="utf-8").splitlines():
        trimmed = line.strip()
        if not trimmed or trimmed.startswith("#") or "=" not in trimmed:
            continue

        key, raw_value = trimmed.split("=", 1)
        value = raw_value.strip().strip("'").strip('"')
        os.environ.setdefault(key.strip(), value)


def split_sql_statements(sql: str) -> list[str]:
    statements: list[str] = []
    buffer: list[str] = []
    in_single_quote = False
    in_double_quote = False
    in_dollar_quote = False
    escape_next = False
    index = 0

    while index < len(sql):
        character = sql[index]
        next_two = sql[index : index + 2]
        buffer.append(character)

        if escape_next:
            escape_next = False
            index += 1
            continue

        if in_dollar_quote:
            if next_two == "$$":
                buffer.append("$")
                index += 2
                in_dollar_quote = False
                continue
            index += 1
            continue

        if character == "\\":
            escape_next = True
            index += 1
            continue

        if next_two == "$$" and not in_single_quote and not in_double_quote:
            buffer.append("$")
            index += 2
            in_dollar_quote = True
            continue

        if character == "'" and not in_double_quote:
            in_single_quote = not in_single_quote
            index += 1
            continue

        if character == '"' and not in_single_quote:
            in_double_quote = not in_double_quote
            index += 1
            continue

        if character == ";" and not in_single_quote and not in_double_quote:
            statement = "".join(buffer).strip()
            if statement:
                statements.append(statement[:-1].strip())
            buffer = []

        index += 1

    trailing = "".join(buffer).strip()
    if trailing:
        statements.append(trailing)

    return statements


def execute_schema(connection, database_name: str) -> None:
    schema_template = (ROOT_DIR / "db" / "schema.sql").read_text(encoding="utf-8")

    with connection.cursor() as cursor:
        for statement in split_sql_statements(schema_template):
            cursor.execute(statement)


def create_root_connection(database: str | None = None):
    return psycopg.connect(
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", "5432")),
        user=os.getenv("DB_ADMIN_USER", os.getenv("DB_USER", "postgres")),
        password=os.getenv("DB_ADMIN_PASSWORD", os.getenv("DB_PASSWORD", "")),
        dbname=database or os.getenv("DB_ADMIN_DATABASE", "postgres"),
        sslmode=os.getenv("DB_ADMIN_SSLMODE", os.getenv("DB_SSLMODE", "prefer")),
        connect_timeout=5,
        autocommit=True,
    )


load_env(ROOT_DIR / ".env")


@pytest.fixture(scope="session")
def app_server():
    import server

    test_database_name = f"{server.DB_CONFIG['database']}_pytest"
    original_db_config = dict(server.DB_CONFIG)
    original_admin_emails = set(server.ADMIN_EMAILS)
    original_testing = server.app.config.get("TESTING", False)

    try:
        with create_root_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(f'DROP DATABASE IF EXISTS "{test_database_name}"')
                cursor.execute(f'CREATE DATABASE "{test_database_name}"')

        with create_root_connection(test_database_name) as connection:
            execute_schema(connection, test_database_name)
    except Exception as error:  # noqa: BLE001
        pytest.skip(f"Postgres test database is not available: {error}")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setitem(server.DB_CONFIG, "database", test_database_name)
    monkeypatch.setitem(server.DB_CONFIG, "url", None)
    monkeypatch.setitem(server.DB_CONFIG, "user", os.getenv("DB_ADMIN_USER", os.getenv("DB_USER", "postgres")))
    monkeypatch.setitem(server.DB_CONFIG, "password", os.getenv("DB_ADMIN_PASSWORD", os.getenv("DB_PASSWORD", "")))
    monkeypatch.setitem(server.DB_CONFIG, "host", os.getenv("DB_HOST", "127.0.0.1"))
    monkeypatch.setitem(server.DB_CONFIG, "port", int(os.getenv("DB_PORT", "5432")))
    monkeypatch.setitem(server.DB_CONFIG, "sslmode", os.getenv("DB_ADMIN_SSLMODE", os.getenv("DB_SSLMODE", "prefer")))
    monkeypatch.setattr(server, "ADMIN_EMAILS", {"admin@example.com"})
    monkeypatch.setattr(
        server,
        "send_order_notification_email",
        lambda *_args, **_kwargs: {"sent": True, "reason": "sent"},
    )
    monkeypatch.setattr(
        server,
        "send_quotation_email",
        lambda *_args, **_kwargs: {"sent": True, "reason": "sent"},
    )
    monkeypatch.setattr(
        server,
        "send_order_placement_confirmation_email",
        lambda *_args, **_kwargs: {"sent": True, "reason": "sent"},
    )
    server.app.config["TESTING"] = True

    try:
        yield server
    finally:
        server.RATE_LIMIT_STORE.clear()
        server.app.config["TESTING"] = original_testing
        server.ADMIN_EMAILS = original_admin_emails
        server.DB_CONFIG.clear()
        server.DB_CONFIG.update(original_db_config)
        monkeypatch.undo()

        with create_root_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(f'DROP DATABASE IF EXISTS "{test_database_name}"')


@pytest.fixture(autouse=True)
def reset_test_database(app_server):
    app_server.RATE_LIMIT_STORE.clear()

    with create_root_connection(app_server.DB_CONFIG["database"]) as connection:
        with connection.cursor() as cursor:
            cursor.execute("TRUNCATE TABLE orders, user_sessions, users RESTART IDENTITY CASCADE")

    yield

    app_server.RATE_LIMIT_STORE.clear()


@pytest.fixture
def client(app_server):
    with app_server.app.test_client() as test_client:
        yield test_client
