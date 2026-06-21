from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import psycopg
from psycopg.rows import dict_row
from psycopg.rows import dict_row

try:
    import pymysql
except ImportError as error:  # noqa: BLE001
    raise SystemExit(
        "PyMySQL is required for migration. Install it with "
        "`python -m pip install -r requirements-migration.txt`."
    ) from error

import setup_db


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


USER_FIELDS = [
    "id",
    "full_name",
    "email",
    "password_hash",
    "created_at",
    "updated_at",
]

SESSION_FIELDS = [
    "id",
    "user_id",
    "token_hash",
    "ip_address",
    "user_agent",
    "expires_at",
    "created_at",
    "last_seen_at",
]

ORDER_FIELDS = [
    "id",
    "user_id",
    "order_type",
    "collection_name",
    "outfit_type",
    "design_title",
    "design_notes",
    "size_details",
    "occasion",
    "contact_phone",
    "address_line1",
    "address_line2",
    "city",
    "state_name",
    "postal_code",
    "country",
    "order_total",
    "currency",
    "payment_method",
    "payment_status",
    "gateway_order_id",
    "gateway_payment_id",
    "gateway_signature",
    "payment_verified_at",
    "quoted_amount",
    "quoted_advance_amount",
    "quoted_currency",
    "estimated_delivery_days",
    "quotation_notes",
    "quotation_sent_at",
    "quotation_accepted_at",
    "approved_at",
    "status",
    "created_at",
    "updated_at",
]


def mysql_source_config() -> dict:
    mysql_url = os.getenv("MYSQL_SOURCE_URL", "").strip()
    if mysql_url:
        parsed = urlsplit(mysql_url)
        query = parse_qs(parsed.query)
        return {
            "host": parsed.hostname or "127.0.0.1",
            "port": parsed.port or 3306,
            "user": unquote(parsed.username or ""),
            "password": unquote(parsed.password or ""),
            "database": parsed.path.lstrip("/"),
            "charset": query.get("charset", ["utf8mb4"])[0],
            "autocommit": True,
            "cursorclass": pymysql.cursors.DictCursor,
        }

    return {
        "host": os.getenv("MYSQL_SOURCE_HOST", "127.0.0.1"),
        "port": int(os.getenv("MYSQL_SOURCE_PORT", "3306")),
        "user": os.getenv("MYSQL_SOURCE_USER", ""),
        "password": os.getenv("MYSQL_SOURCE_PASSWORD", ""),
        "database": os.getenv("MYSQL_SOURCE_DB", ""),
        "charset": "utf8mb4",
        "autocommit": True,
        "cursorclass": pymysql.cursors.DictCursor,
    }


def postgres_target_connection():
    return psycopg.connect(
        autocommit=False,
        row_factory=dict_row,
        **setup_db.get_app_connection_kwargs(),
    )


def normalize_datetime(value):
    if isinstance(value, datetime) and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def normalize_row(row: dict) -> dict:
    return {key: normalize_datetime(value) for key, value in row.items()}


def fetch_rows(connection, table_name: str, fields: list[str]) -> list[dict]:
    query = f"SELECT {', '.join(fields)} FROM {table_name} ORDER BY id ASC"
    with connection.cursor() as cursor:
        cursor.execute(query)
        return [normalize_row(row) for row in cursor.fetchall()]


def target_counts(connection) -> dict[str, int]:
    counts: dict[str, int] = {}
    with connection.cursor() as cursor:
        for table_name in ("users", "user_sessions", "orders"):
            cursor.execute(f"SELECT COUNT(*) AS count FROM {table_name}")
            counts[table_name] = cursor.fetchone()["count"]
    return counts


def truncate_target(connection) -> None:
    with connection.cursor() as cursor:
        cursor.execute("TRUNCATE TABLE orders, user_sessions, users RESTART IDENTITY CASCADE")


def insert_rows(connection, table_name: str, fields: list[str], rows: list[dict]) -> None:
    if not rows:
        return

    placeholders = ", ".join(["%s"] * len(fields))
    columns = ", ".join(fields)
    query = f"INSERT INTO {table_name} ({columns}) VALUES ({placeholders})"
    values = [[row[field] for field in fields] for row in rows]

    with connection.cursor() as cursor:
        cursor.executemany(query, values)


def reset_sequence(connection, table_name: str) -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            f"""
            SELECT setval(
              pg_get_serial_sequence(%s, 'id'),
              COALESCE((SELECT MAX(id) FROM {table_name}), 1),
              (SELECT COUNT(*) > 0 FROM {table_name})
            )
            """,
            [table_name],
        )


def migrate(*, truncate_existing: bool) -> dict[str, int]:
    setup_db.main()

    source_config = mysql_source_config()
    if not source_config["user"] or not source_config["database"]:
        raise RuntimeError("MYSQL_SOURCE_USER and MYSQL_SOURCE_DB must be configured before migration.")

    source_connection = pymysql.connect(**source_config)
    target_connection = postgres_target_connection()

    try:
        current_counts = target_counts(target_connection)
        if any(current_counts.values()) and not truncate_existing:
            raise RuntimeError(
                "Target Postgres database is not empty. Run again with --truncate-target if you want to replace it."
            )

        if truncate_existing:
            truncate_target(target_connection)

        users = fetch_rows(source_connection, "users", USER_FIELDS)
        sessions = fetch_rows(source_connection, "user_sessions", SESSION_FIELDS)
        orders = fetch_rows(source_connection, "orders", ORDER_FIELDS)

        with target_connection.transaction():
            insert_rows(target_connection, "users", USER_FIELDS, users)
            insert_rows(target_connection, "user_sessions", SESSION_FIELDS, sessions)
            insert_rows(target_connection, "orders", ORDER_FIELDS, orders)
            reset_sequence(target_connection, "users")
            reset_sequence(target_connection, "user_sessions")
            reset_sequence(target_connection, "orders")

        return {
            "users": len(users),
            "user_sessions": len(sessions),
            "orders": len(orders),
        }
    finally:
        source_connection.close()
        target_connection.close()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Migrate Poojitha Botique data from MySQL to Postgres.")
    parser.add_argument(
        "--truncate-target",
        action="store_true",
        help="Delete existing data in the Postgres target before importing MySQL data.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    result = migrate(truncate_existing=args.truncate_target)
    print(
        "Migration completed successfully. "
        f"Users: {result['users']}, Sessions: {result['user_sessions']}, Orders: {result['orders']}."
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as error:  # noqa: BLE001
        print(error, file=sys.stderr)
        sys.exit(1)
