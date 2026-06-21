from __future__ import annotations

import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

import psycopg


BASE_DIR = Path(__file__).resolve().parent.parent


def load_env(file_path: Path) -> None:
    if not file_path.exists():
        return

    for line in file_path.read_text(encoding="utf-8").splitlines():
        trimmed = line.strip()
        if not trimmed or trimmed.startswith("#") or "=" not in trimmed:
            continue

        key, raw_value = trimmed.split("=", 1)
        key = key.strip()
        value = raw_value.strip().strip("'").strip('"')
        os.environ.setdefault(key, value)


load_env(BASE_DIR / ".env")

DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
HOST = os.getenv("DB_HOST", "127.0.0.1")
PORT = int(os.getenv("DB_PORT", "5432"))
DATABASE_NAME = os.getenv("DB_NAME", "poojitha_botique")
USER = os.getenv("DB_USER", "postgres")
PASSWORD = os.getenv("DB_PASSWORD", "")
SSLMODE = os.getenv("DB_SSLMODE", "prefer")

ADMIN_DATABASE_URL = os.getenv("DB_ADMIN_URL", "").strip()
ADMIN_HOST = os.getenv("DB_ADMIN_HOST", HOST)
ADMIN_PORT = int(os.getenv("DB_ADMIN_PORT", str(PORT)))
ADMIN_DATABASE = os.getenv("DB_ADMIN_DATABASE", "postgres")
ADMIN_USER = os.getenv("DB_ADMIN_USER", USER)
ADMIN_PASSWORD = os.getenv("DB_ADMIN_PASSWORD", PASSWORD)
ADMIN_SSLMODE = os.getenv("DB_ADMIN_SSLMODE", SSLMODE)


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


def get_app_connection_kwargs():
    if DATABASE_URL:
        return {"conninfo": DATABASE_URL}

    return {
        "host": HOST,
        "port": PORT,
        "dbname": DATABASE_NAME,
        "user": USER,
        "password": PASSWORD,
        "sslmode": SSLMODE,
    }


def get_admin_connection_kwargs():
    if ADMIN_DATABASE_URL:
        return {"conninfo": ADMIN_DATABASE_URL}

    return {
        "host": ADMIN_HOST,
        "port": ADMIN_PORT,
        "dbname": ADMIN_DATABASE,
        "user": ADMIN_USER,
        "password": ADMIN_PASSWORD,
        "sslmode": ADMIN_SSLMODE,
    }


def database_name_from_url(database_url: str) -> str:
    parsed = urlsplit(database_url)
    return parsed.path.lstrip("/") or DATABASE_NAME


def connect(connection_kwargs: dict):
    return psycopg.connect(autocommit=True, **connection_kwargs)


def database_exists(connection, database_name: str) -> bool:
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1 FROM pg_database WHERE datname = %s LIMIT 1", [database_name])
        return cursor.fetchone() is not None


def ensure_database_exists() -> None:
    target_database_name = database_name_from_url(DATABASE_URL) if DATABASE_URL else DATABASE_NAME

    try:
        with connect(get_app_connection_kwargs()) as connection:
            connection.execute("SELECT 1")
            return
    except Exception:
        pass

    admin_connection_kwargs = get_admin_connection_kwargs()

    try:
        with connect(admin_connection_kwargs) as connection:
            if not database_exists(connection, target_database_name):
                with connection.cursor() as cursor:
                    cursor.execute(f'CREATE DATABASE "{target_database_name}"')
    except Exception as error:  # noqa: BLE001
        raise RuntimeError(
            "Could not connect to the target Postgres database. "
            "Create the database first or set DB_ADMIN_URL / DB_ADMIN_* credentials."
        ) from error


def ensure_order_columns(connection) -> None:
    order_columns = [
        ("address_line1", "VARCHAR(160)"),
        ("address_line2", "VARCHAR(160)"),
        ("city", "VARCHAR(80)"),
        ("state_name", "VARCHAR(80)"),
        ("postal_code", "VARCHAR(20)"),
        ("country", "VARCHAR(80)"),
        ("order_total", "NUMERIC(10, 2)"),
        ("currency", "CHAR(3)"),
        ("payment_method", "VARCHAR(20) DEFAULT 'pay_later' CHECK (payment_method IN ('pay_later', 'razorpay'))"),
        ("payment_status", "VARCHAR(20) DEFAULT 'not_required' CHECK (payment_status IN ('not_required', 'pending', 'paid', 'failed'))"),
        ("gateway_order_id", "VARCHAR(80)"),
        ("gateway_payment_id", "VARCHAR(80)"),
        ("gateway_signature", "VARCHAR(255)"),
        ("payment_verified_at", "TIMESTAMPTZ"),
        ("quoted_amount", "NUMERIC(10, 2)"),
        ("quoted_advance_amount", "NUMERIC(10, 2)"),
        ("quoted_currency", "CHAR(3)"),
        ("estimated_delivery_days", "INT"),
        ("quotation_notes", "TEXT"),
        ("quotation_sent_at", "TIMESTAMPTZ"),
        ("quotation_accepted_at", "TIMESTAMPTZ"),
        ("approved_at", "TIMESTAMPTZ"),
    ]

    with connection.cursor() as cursor:
        for column_name, definition in order_columns:
            cursor.execute(f'ALTER TABLE orders ADD COLUMN IF NOT EXISTS "{column_name}" {definition}')


def main() -> None:
    ensure_database_exists()

    schema_sql = (BASE_DIR / "db" / "schema.sql").read_text(encoding="utf-8")

    with connect(get_app_connection_kwargs()) as connection:
        connection.execute("SET TIME ZONE 'UTC'")

        with connection.cursor() as cursor:
            for statement in split_sql_statements(schema_sql):
                if statement:
                    cursor.execute(statement)

        ensure_order_columns(connection)

    print(f"Database '{database_name_from_url(DATABASE_URL) if DATABASE_URL else DATABASE_NAME}' is ready.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # noqa: BLE001
        print(error, file=sys.stderr)
        sys.exit(1)
