from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import smtplib
import sys
import traceback
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from email.message import EmailMessage
from functools import wraps
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import psycopg
from flask import Flask, abort, g, jsonify, make_response, request, send_from_directory
from psycopg.rows import dict_row


BASE_DIR = Path(__file__).resolve().parent
FRONTEND_DIST_DIR = BASE_DIR / "frontend" / "dist"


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


def bool_env(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() == "true"


PORT = int(os.getenv("PORT", "4173"))
NODE_ENV = os.getenv("NODE_ENV", "development")
IS_PRODUCTION = NODE_ENV == "production"
SESSION_TTL_HOURS = int(os.getenv("SESSION_TTL_HOURS", "24"))
SESSION_TTL_SECONDS = SESSION_TTL_HOURS * 60 * 60
COOKIE_SECURE = bool_env("COOKIE_SECURE", IS_PRODUCTION)

DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
DB_CONFIG = {
    "url": DATABASE_URL or None,
    "host": os.getenv("DB_HOST", "127.0.0.1"),
    "port": int(os.getenv("DB_PORT", "5432")),
    "database": os.getenv("DB_NAME", "poojitha_botique"),
    "user": os.getenv("DB_USER", "postgres"),
    "password": os.getenv("DB_PASSWORD", ""),
    "sslmode": os.getenv("DB_SSLMODE", "prefer"),
}

SESSION_COOKIE_NAME = "pb_session"
CSRF_COOKIE_NAME = "pb_csrf"
ORDER_NOTIFICATION_EMAIL = os.getenv("ORDER_NOTIFICATION_EMAIL", "")
SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "465"))
SMTP_SECURE = bool_env("SMTP_SECURE", SMTP_PORT == 465)
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_APP_PASSWORD = os.getenv("SMTP_APP_PASSWORD", "")
RAZORPAY_KEY_ID = os.getenv("RAZORPAY_KEY_ID", "")
RAZORPAY_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET", "")
RAZORPAY_CURRENCY = os.getenv("RAZORPAY_CURRENCY", "INR").upper()
RAZORPAY_COMPANY_NAME = os.getenv("RAZORPAY_COMPANY_NAME", "Poojitha Botique")


def normalize_email(value: str | None) -> str:
    return str(value or "").strip().lower()


ADMIN_EMAILS = {
    normalize_email(email)
    for email in (os.getenv("ADMIN_EMAILS", ORDER_NOTIFICATION_EMAIL or "")).split(",")
    if normalize_email(email)
}

CONTENT_SECURITY_POLICY = "; ".join(
    [
        "default-src 'self'",
        "base-uri 'self'",
        "connect-src 'self' https://*.razorpay.com",
        "font-src 'self' https://fonts.gstatic.com",
        "form-action 'self'",
        "frame-src 'self' https://*.razorpay.com",
        "frame-ancestors 'none'",
        "img-src 'self' data: https://*.razorpay.com",
        "object-src 'none'",
        "script-src 'self' https://checkout.razorpay.com",
        "style-src 'self' https://fonts.googleapis.com",
    ]
)

USER_ORDER_SELECT_FIELDS = """
  id,
  order_type AS orderType,
  collection_name AS collectionName,
  outfit_type AS outfitType,
  design_title AS designTitle,
  design_notes AS designNotes,
  size_details AS sizeDetails,
  occasion,
  contact_phone AS contactPhone,
  address_line1 AS addressLine1,
  address_line2 AS addressLine2,
  city,
  state_name AS stateName,
  postal_code AS postalCode,
  country,
  order_total AS orderTotal,
  currency,
  payment_method AS paymentMethod,
  payment_status AS paymentStatus,
  quoted_amount AS quotedAmount,
  quoted_advance_amount AS quotedAdvanceAmount,
  quoted_currency AS quotedCurrency,
  estimated_delivery_days AS estimatedDeliveryDays,
  quotation_notes AS quotationNotes,
  quotation_sent_at AS quotationSentAt,
  quotation_accepted_at AS quotationAcceptedAt,
  approved_at AS approvedAt,
  payment_verified_at AS paymentVerifiedAt,
  status,
  created_at AS createdAt
"""

ADMIN_ORDER_SELECT_FIELDS = """
  orders.id,
  orders.order_type AS orderType,
  orders.collection_name AS collectionName,
  orders.outfit_type AS outfitType,
  orders.design_title AS designTitle,
  orders.design_notes AS designNotes,
  orders.size_details AS sizeDetails,
  orders.occasion,
  orders.contact_phone AS contactPhone,
  orders.address_line1 AS addressLine1,
  orders.address_line2 AS addressLine2,
  orders.city,
  orders.state_name AS stateName,
  orders.postal_code AS postalCode,
  orders.country,
  orders.order_total AS orderTotal,
  orders.currency,
  orders.payment_method AS paymentMethod,
  orders.payment_status AS paymentStatus,
  orders.quoted_amount AS quotedAmount,
  orders.quoted_advance_amount AS quotedAdvanceAmount,
  orders.quoted_currency AS quotedCurrency,
  orders.estimated_delivery_days AS estimatedDeliveryDays,
  orders.quotation_notes AS quotationNotes,
  orders.quotation_sent_at AS quotationSentAt,
  orders.quotation_accepted_at AS quotationAcceptedAt,
  orders.approved_at AS approvedAt,
  orders.payment_verified_at AS paymentVerifiedAt,
  orders.status,
  orders.created_at AS createdAt,
  orders.updated_at AS updatedAt,
  users.id AS userId,
  users.full_name AS customerName,
  users.email AS customerEmail
"""

RATE_LIMIT_STORE: dict[str, dict[str, float | int]] = {}


class HttpError(Exception):
    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message


app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 20 * 1024
app.config["JSON_SORT_KEYS"] = False


def get_db_connection():
    if DB_CONFIG["url"]:
        connection = psycopg.connect(DB_CONFIG["url"], autocommit=True, row_factory=dict_row)
    else:
        connection = psycopg.connect(
            host=DB_CONFIG["host"],
            port=DB_CONFIG["port"],
            dbname=DB_CONFIG["database"],
            user=DB_CONFIG["user"],
            password=DB_CONFIG["password"],
            sslmode=DB_CONFIG["sslmode"],
            autocommit=True,
            row_factory=dict_row,
        )

    connection.execute("SET TIME ZONE 'UTC'")
    return connection


def serialize_value(value):
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        else:
            value = value.astimezone(timezone.utc)
        return value.isoformat().replace("+00:00", "Z")
    return value


def serialize_row(row: dict | None):
    if row is None:
        return None
    return {key: serialize_value(value) for key, value in row.items()}


def serialize_rows(rows: list[dict]):
    return [serialize_row(row) for row in rows]


def query_all(sql: str, params: tuple | list | None = None) -> list[dict]:
    connection = get_db_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute(sql, params or [])
            return serialize_rows(cursor.fetchall())
    finally:
        connection.close()


def query_one(sql: str, params: tuple | list | None = None):
    rows = query_all(sql, params)
    return rows[0] if rows else None


def execute_sql(sql: str, params: tuple | list | None = None):
    connection = get_db_connection()
    try:
        with connection.cursor() as cursor:
            cursor.execute(sql, params or [])
            row = serialize_row(cursor.fetchone()) if cursor.description else None
            return {"rowcount": cursor.rowcount, "row": row}
    finally:
        connection.close()


def collapse_whitespace(value: str | None) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip())


def truncate(value: str | None, max_length: int):
    normalized = str(value or "").strip()
    if not normalized:
        return None
    return normalized[:max_length]


def get_client_ip() -> str:
    forwarded_for = request.headers.get("X-Forwarded-For", "")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return request.remote_addr or "unknown"


def create_http_error(status_code: int, message: str):
    raise HttpError(status_code, message)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_session_token() -> str:
    return base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode("ascii")


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    derived_key = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=16384,
        r=8,
        p=1,
        dklen=64,
    )
    return f"scrypt${salt.hex()}${derived_key.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    parts = str(stored_hash or "").split("$")
    if len(parts) != 3 or parts[0] != "scrypt":
        return False

    _, salt_hex, hash_hex = parts
    try:
        derived_key = hashlib.scrypt(
            password.encode("utf-8"),
            salt=bytes.fromhex(salt_hex),
            n=16384,
            r=8,
            p=1,
            dklen=64,
        )
        stored_key = bytes.fromhex(hash_hex)
    except ValueError:
        return False

    return hmac.compare_digest(derived_key, stored_key)


def is_admin_user(email: str | None) -> bool:
    return normalize_email(email) in ADMIN_EMAILS


def serialize_user(user: dict):
    return {
        "id": user["id"],
        "fullName": user["fullName"],
        "email": user["email"],
        "isAdmin": is_admin_user(user["email"]),
    }


def parse_positive_integer(value, label: str) -> int:
    try:
        parsed = int(str(value or "").strip())
    except ValueError:
        create_http_error(400, f"Please provide a valid {label} id.")

    if parsed < 1:
        create_http_error(400, f"Please provide a valid {label} id.")

    return parsed


def request_json() -> dict:
    payload = request.get_json(silent=True)
    return payload if isinstance(payload, dict) else {}


def ensure_ratelimit(key_prefix: str, window_ms: int, max_requests: int) -> None:
    now = int(datetime.now(tz=timezone.utc).timestamp() * 1000)
    key = f"{key_prefix}:{get_client_ip()}"
    entry = RATE_LIMIT_STORE.get(key)

    if not entry or entry["reset_at"] <= now:
        RATE_LIMIT_STORE[key] = {"count": 1, "reset_at": now + window_ms}
        return

    if entry["count"] >= max_requests:
        retry_after = max(1, int((entry["reset_at"] - now + 999) / 1000))
        response = jsonify({"message": "Too many requests. Please try again later."})
        response.status_code = 429
        response.headers["Retry-After"] = str(retry_after)
        raise HttpError(429, response.get_json()["message"])

    entry["count"] += 1


def rate_limited(key_prefix: str, window_ms: int, max_requests: int):
    def decorator(handler):
        @wraps(handler)
        def wrapped(*args, **kwargs):
            ensure_ratelimit(key_prefix, window_ms, max_requests)
            return handler(*args, **kwargs)

        return wrapped

    return decorator


def require_csrf(handler):
    @wraps(handler)
    def wrapped(*args, **kwargs):
        cookie_token = request.cookies.get(CSRF_COOKIE_NAME)
        header_token = request.headers.get("x-csrf-token", "")
        if not cookie_token or not header_token or cookie_token != header_token:
            create_http_error(403, "Invalid CSRF token.")
        return handler(*args, **kwargs)

    return wrapped


def require_auth(handler):
    @wraps(handler)
    def wrapped(*args, **kwargs):
        if not getattr(g, "user", None):
            create_http_error(401, "Please sign in to continue.")
        return handler(*args, **kwargs)

    return wrapped


def require_admin(handler):
    @wraps(handler)
    def wrapped(*args, **kwargs):
        if not getattr(g, "user", None) or not is_admin_user(g.user["email"]):
            create_http_error(403, "Admin access is required.")
        return handler(*args, **kwargs)

    return wrapped


def find_user_by_email(email: str):
    return query_one(
        """
        SELECT id, full_name AS fullName, email, password_hash AS passwordHash
        FROM users
        WHERE email = %s
        LIMIT 1
        """,
        [email],
    )


def get_user_order_record(user_id: int, order_id: int):
    return query_one(
        f"""
        SELECT
          {USER_ORDER_SELECT_FIELDS},
          gateway_order_id AS gatewayOrderId
        FROM orders
        WHERE id = %s AND user_id = %s
        LIMIT 1
        """,
        [order_id, user_id],
    )


def get_admin_order_record(order_id: int):
    return query_one(
        f"""
        SELECT
          {ADMIN_ORDER_SELECT_FIELDS}
        FROM orders
        INNER JOIN users ON users.id = orders.user_id
        WHERE orders.id = %s
        LIMIT 1
        """,
        [order_id],
    )


def create_session(user_id: int, ip_address: str | None, user_agent: str | None):
    token = generate_session_token()
    token_hash = hash_token(token)
    expires_at = datetime.now(tz=timezone.utc) + timedelta(seconds=SESSION_TTL_SECONDS)

    execute_sql(
        """
        INSERT INTO user_sessions (user_id, token_hash, ip_address, user_agent, expires_at)
        VALUES (%s, %s, %s, %s, %s)
        """,
        [user_id, token_hash, truncate(ip_address, 45), truncate(user_agent, 255), expires_at],
    )

    execute_sql(
        """
        DELETE FROM user_sessions
        WHERE user_id = %s
          AND id NOT IN (
            SELECT id
            FROM (
              SELECT id
              FROM user_sessions
              WHERE user_id = %s
              ORDER BY created_at DESC
              LIMIT 5
            ) AS recent_sessions
          )
        """,
        [user_id, user_id],
    )

    return {"token": token, "expires_at": expires_at}


def apply_session_cookie(response, session: dict) -> None:
    response.set_cookie(
        SESSION_COOKIE_NAME,
        session["token"],
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="Strict",
        path="/",
    )


def clear_auth_cookies(response) -> None:
    response.set_cookie(
        SESSION_COOKIE_NAME,
        "",
        max_age=0,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="Strict",
        path="/",
    )
    response.set_cookie(
        CSRF_COOKIE_NAME,
        "",
        max_age=0,
        httponly=False,
        secure=COOKIE_SECURE,
        samesite="Strict",
        path="/",
    )


def is_strong_password(password: str) -> bool:
    return (
        isinstance(password, str)
        and len(password) >= 10
        and re.search(r"[a-z]", password)
        and re.search(r"[A-Z]", password)
        and re.search(r"\d", password)
        and re.search(r"[^A-Za-z0-9]", password)
    )


def validate_registration(body: dict):
    full_name = collapse_whitespace(body.get("fullName"))
    email = normalize_email(body.get("email"))
    password = str(body.get("password", ""))

    if len(full_name) < 2 or len(full_name) > 120:
        create_http_error(400, "Please enter a valid full name.")

    if not re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]+$", email) or len(email) > 190:
        create_http_error(400, "Please enter a valid email address.")

    if not is_strong_password(password):
        create_http_error(
            400,
            "Password must be at least 10 characters and include uppercase, lowercase, number, and symbol.",
        )

    return {"fullName": full_name, "email": email, "password": password}


def is_razorpay_configured() -> bool:
    return bool(RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET)


def ensure_razorpay_configured() -> None:
    if not is_razorpay_configured():
        create_http_error(503, "Online payments are not configured yet. Please use pay later for now.")


def validate_order(body: dict):
    order_type = "custom" if body.get("orderType") == "custom" else "boutique"
    size_details = collapse_whitespace(body.get("sizeDetails"))
    collection_name = collapse_whitespace(body.get("collectionName", ""))
    outfit_type = collapse_whitespace(body.get("outfitType", ""))
    design_title = collapse_whitespace(body.get("designTitle", ""))
    design_notes = collapse_whitespace(body.get("designNotes", ""))
    occasion = collapse_whitespace(body.get("occasion", ""))
    contact_phone = collapse_whitespace(body.get("contactPhone", ""))
    address_line1 = collapse_whitespace(body.get("addressLine1", ""))
    address_line2 = collapse_whitespace(body.get("addressLine2", ""))
    city = collapse_whitespace(body.get("city", ""))
    state_name = collapse_whitespace(body.get("stateName", ""))
    postal_code = collapse_whitespace(body.get("postalCode", ""))
    country = collapse_whitespace(body.get("country", "India"))
    payment_method = "razorpay" if body.get("paymentMethod") == "razorpay" else "pay_later"
    amount_value = body.get("orderTotal")

    if amount_value is None or str(amount_value).strip() == "":
        parsed_amount = None
    else:
        try:
            parsed_amount = float(str(amount_value))
        except ValueError:
            parsed_amount = None

    if len(size_details) < 1 or len(size_details) > 255:
        create_http_error(400, "Please provide size or measurement details.")

    if contact_phone and not re.match(r"^[0-9+\-()\s]{7,30}$", contact_phone):
        create_http_error(400, "Please enter a valid phone number.")

    if order_type == "boutique" and (not collection_name or len(collection_name) > 80):
        create_http_error(400, "Please select one of our collections.")

    if order_type == "custom":
        if not design_title or len(design_title) > 120:
            create_http_error(400, "Please add a short title for your custom design.")
        if not design_notes or len(design_notes) > 2000:
            create_http_error(400, "Please describe your custom design in a little more detail.")

    if len(outfit_type) > 120 or len(occasion) > 120 or len(design_notes) > 2000:
        create_http_error(400, "One or more order details are too long.")

    if len(address_line1) < 5 or len(address_line1) > 160:
        create_http_error(400, "Please enter your full address line 1.")

    if len(address_line2) > 160:
        create_http_error(400, "Address line 2 is too long.")

    if len(city) < 2 or len(city) > 80 or len(state_name) < 2 or len(state_name) > 80:
        create_http_error(400, "Please enter a valid city and state.")

    if not re.match(r"^[A-Za-z0-9\s-]{4,20}$", postal_code):
        create_http_error(400, "Please enter a valid postal code.")

    if len(country) < 2 or len(country) > 80:
        create_http_error(400, "Please enter a valid country.")

    if parsed_amount is not None and (
        not isinstance(parsed_amount, float) or parsed_amount <= 0 or parsed_amount > 500000
    ):
        create_http_error(400, "Please enter a valid payment amount.")

    if payment_method == "razorpay":
        ensure_razorpay_configured()
        if parsed_amount is None:
            create_http_error(400, "Please enter the advance amount for online payment.")

    return {
        "orderType": order_type,
        "collectionName": collection_name or None,
        "outfitType": outfit_type or None,
        "designTitle": design_title or None,
        "designNotes": design_notes or None,
        "sizeDetails": size_details,
        "occasion": occasion or None,
        "contactPhone": contact_phone or None,
        "addressLine1": address_line1,
        "addressLine2": address_line2 or None,
        "city": city,
        "stateName": state_name,
        "postalCode": postal_code,
        "country": country,
        "orderTotal": None if parsed_amount is None else round(parsed_amount, 2),
        "currency": RAZORPAY_CURRENCY,
        "paymentMethod": payment_method,
        "paymentStatus": "pending" if payment_method == "razorpay" else "not_required",
    }


def validate_razorpay_verification(body: dict):
    order_id = parse_positive_integer(body.get("orderId"), "order")
    gateway_order_id = collapse_whitespace(body.get("razorpayOrderId", ""))
    payment_id = collapse_whitespace(body.get("razorpayPaymentId", ""))
    signature = collapse_whitespace(body.get("razorpaySignature", ""))

    if not gateway_order_id or not payment_id or not signature:
        create_http_error(400, "Razorpay payment verification details are incomplete.")

    return {
        "orderId": order_id,
        "gatewayOrderId": gateway_order_id,
        "paymentId": payment_id,
        "signature": signature,
    }


def validate_admin_order_status(value):
    status = str(value or "").strip().lower()
    allowed = {"pending", "reviewing", "confirmed", "completed", "cancelled"}
    if status not in allowed:
        create_http_error(400, "Please choose a valid order status.")
    return status


def validate_quotation(body: dict):
    try:
        quoted_amount = float(str(body.get("quotedAmount", "")))
    except ValueError:
        quoted_amount = None

    quoted_advance_amount_raw = str(body.get("quotedAdvanceAmount", "")).strip()
    if quoted_advance_amount_raw == "":
        quoted_advance_amount = None
    else:
        try:
            quoted_advance_amount = float(quoted_advance_amount_raw)
        except ValueError:
            quoted_advance_amount = None

    try:
        estimated_delivery_days = int(str(body.get("estimatedDeliveryDays", "")))
    except ValueError:
        estimated_delivery_days = None

    quotation_notes = collapse_whitespace(body.get("quotationNotes", ""))
    quoted_currency = str(body.get("quotedCurrency", RAZORPAY_CURRENCY or "INR")).strip().upper()

    if quoted_amount is None or quoted_amount <= 0 or quoted_amount > 500000:
        create_http_error(400, "Please enter a valid quotation amount.")

    if quoted_advance_amount is not None and (
        quoted_advance_amount < 0 or quoted_advance_amount > quoted_amount
    ):
        create_http_error(400, "Advance amount must be valid and not exceed the full quotation.")

    if quoted_advance_amount is not None and 0 < quoted_advance_amount < 1:
        create_http_error(400, "Advance amount must be at least 1.00.")

    if estimated_delivery_days is None or estimated_delivery_days < 1 or estimated_delivery_days > 365:
        create_http_error(400, "Please enter a valid estimated delivery time in days.")

    if len(quotation_notes) > 2000:
        create_http_error(400, "Quotation notes are too long.")

    if not re.match(r"^[A-Z]{3}$", quoted_currency):
        create_http_error(400, "Please use a valid 3-letter currency code.")

    return {
        "quotedAmount": round(quoted_amount, 2),
        "quotedAdvanceAmount": None if quoted_advance_amount is None else round(quoted_advance_amount, 2),
        "quotedCurrency": quoted_currency,
        "estimatedDeliveryDays": estimated_delivery_days,
        "quotationNotes": quotation_notes or None,
    }


def get_public_payment_config():
    return {
        "razorpay": {
            "enabled": is_razorpay_configured(),
            "keyId": RAZORPAY_KEY_ID or None,
            "currency": RAZORPAY_CURRENCY,
            "merchantName": RAZORPAY_COMPANY_NAME,
        }
    }


def verify_razorpay_signature(gateway_order_id: str, payment_id: str, signature: str) -> None:
    expected = hmac.new(
        RAZORPAY_KEY_SECRET.encode("utf-8"),
        f"{gateway_order_id}|{payment_id}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()

    if not hmac.compare_digest(expected, signature):
        create_http_error(400, "Payment verification failed.")


def send_https_json_request(hostname: str, request_path: str, method: str, headers: dict, body: dict | None = None):
    payload = json.dumps(body or {}).encode("utf-8")
    request_object = Request(
        url=f"https://{hostname}{request_path}",
        data=payload if body is not None else None,
        method=method,
        headers={"Accept": "application/json", **headers},
    )

    try:
        with urlopen(request_object, timeout=20) as response:
            response_body = response.read().decode("utf-8")
            return json.loads(response_body) if response_body else None
    except HTTPError as error:
        raw_body = error.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(raw_body) if raw_body else {}
        except json.JSONDecodeError:
            parsed = {}
        provider_message = (
            parsed.get("error", {}).get("description")
            or parsed.get("message")
            or "The payment service request failed."
        )
        create_http_error(502, provider_message)
    except URLError:
        create_http_error(502, "Could not reach the payment service.")


def create_razorpay_gateway_order(
    local_order_id: int,
    amount: float,
    customer: dict,
    currency: str = RAZORPAY_CURRENCY,
    receipt_label: str = "pb-order",
    notes: dict | None = None,
):
    amount_paise = round(float(amount) * 100)
    if amount_paise < 100:
        create_http_error(400, "Online payment amount must be at least ₹1.")

    authorization = base64.b64encode(f"{RAZORPAY_KEY_ID}:{RAZORPAY_KEY_SECRET}".encode("utf-8")).decode("ascii")
    payload = {
        "amount": amount_paise,
        "currency": str(currency or RAZORPAY_CURRENCY).upper(),
        "receipt": f"{receipt_label}-{local_order_id}",
        "notes": {
            "localOrderId": str(local_order_id),
            "customerEmail": customer["email"],
            **(notes or {}),
        },
    }

    response = send_https_json_request(
        hostname="api.razorpay.com",
        request_path="/v1/orders",
        method="POST",
        headers={
            "Authorization": f"Basic {authorization}",
            "Content-Type": "application/json",
        },
        body=payload,
    )

    if not response or not response.get("id"):
        create_http_error(502, "Could not create the Razorpay payment order.")

    return response


def send_email_message(message: EmailMessage):
    if not SMTP_USER or not SMTP_APP_PASSWORD:
        return {"sent": False, "reason": "smtp_not_configured"}

    try:
        if SMTP_SECURE:
            with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=20) as client:
                client.login(SMTP_USER, SMTP_APP_PASSWORD)
                client.send_message(message)
        else:
            with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=20) as client:
                client.ehlo()
                client.starttls()
                client.login(SMTP_USER, SMTP_APP_PASSWORD)
                client.send_message(message)
        return {"sent": True, "reason": "sent"}
    except Exception as error:  # noqa: BLE001
        print(error, file=sys.stderr)
        return {"sent": False, "reason": "email_send_failed"}


def build_address(order: dict) -> str:
    return ", ".join(
        [part for part in [
            order.get("addressLine1"),
            order.get("addressLine2"),
            order.get("city"),
            order.get("stateName"),
            order.get("postalCode"),
            order.get("country"),
        ] if part]
    ) or "Not provided"


def send_order_notification_email(user: dict, order: dict):
    if not ORDER_NOTIFICATION_EMAIL:
        return {"sent": False, "reason": "recipient_not_configured"}
    if not SMTP_USER or not SMTP_APP_PASSWORD:
        return {"sent": False, "reason": "smtp_not_configured"}

    order_type_label = "Customer Custom Design" if order.get("orderType") == "custom" else "Boutique Design"
    amount_text = (
        f"{order.get('currency') or RAZORPAY_CURRENCY} {float(order.get('orderTotal')):.2f}"
        if order.get("orderTotal") not in (None, "")
        else "Not set"
    )
    lines = [
        "New order received from Poojitha Botique website.",
        "",
        f"Order ID: {order.get('id')}",
        f"Status: {order.get('status')}",
        f"Order Type: {order_type_label}",
        f"Payment Method: {'Razorpay' if order.get('paymentMethod') == 'razorpay' else 'Pay Later'}",
        f"Payment Status: {order.get('paymentStatus') or 'Not required'}",
        f"Amount: {amount_text}",
        "",
        "Customer Details",
        f"Name: {user.get('fullName')}",
        f"Email: {user.get('email')}",
        f"Phone: {order.get('contactPhone') or 'Not provided'}",
        f"Address Line 1: {order.get('addressLine1') or 'Not provided'}",
        f"Address Line 2: {order.get('addressLine2') or 'Not provided'}",
        f"City: {order.get('city') or 'Not provided'}",
        f"State: {order.get('stateName') or 'Not provided'}",
        f"Postal Code: {order.get('postalCode') or 'Not provided'}",
        f"Country: {order.get('country') or 'Not provided'}",
        "",
        "Order Details",
        f"Collection: {order.get('collectionName') or 'Not selected'}",
        f"Outfit Type: {order.get('outfitType') or 'Not provided'}",
        f"Design Title: {order.get('designTitle') or 'Not provided'}",
        f"Design Notes: {order.get('designNotes') or 'Not provided'}",
        f"Size / Measurements: {order.get('sizeDetails')}",
        f"Occasion: {order.get('occasion') or 'Not provided'}",
    ]

    message = EmailMessage()
    message["From"] = f"Poojitha Botique Orders <{SMTP_USER}>"
    message["To"] = ORDER_NOTIFICATION_EMAIL
    message["Reply-To"] = user.get("email", "")
    message["Subject"] = f"New Poojitha Botique Order #{order.get('id')} - {order_type_label}"
    message.set_content("\n".join(lines))
    return send_email_message(message)


def send_quotation_email(user: dict, order: dict):
    if not user.get("email"):
        return {"sent": False, "reason": "customer_email_missing"}
    if not SMTP_USER or not SMTP_APP_PASSWORD:
        return {"sent": False, "reason": "smtp_not_configured"}

    order_type_label = "Customer Custom Design" if order.get("orderType") == "custom" else "Boutique Design"
    advance_text = (
        f"{order.get('quotedCurrency') or RAZORPAY_CURRENCY} {float(order.get('quotedAdvanceAmount')):.2f}"
        if order.get("quotedAdvanceAmount") not in (None, "")
        else "Not required"
    )
    lines = [
        f"Hello {user.get('fullName') or 'Customer'},",
        "",
        "Your Poojitha Botique quotation is ready.",
        "Sign in to your account to accept this quotation and complete payment if an advance is required.",
        "",
        f"Order ID: {order.get('id')}",
        f"Order Type: {order_type_label}",
        f"Quotation Amount: {order.get('quotedCurrency') or RAZORPAY_CURRENCY} {float(order.get('quotedAmount') or 0):.2f}",
        f"Advance Amount: {advance_text}",
        f"Estimated Delivery: {order.get('estimatedDeliveryDays') or 'Not shared'} day(s)",
        "",
        "Quotation Notes",
        order.get("quotationNotes") or "No additional notes shared.",
        "",
        "Order Summary",
        f"Collection: {order.get('collectionName') or 'Not selected'}",
        f"Outfit Type: {order.get('outfitType') or 'Not provided'}",
        f"Design Title: {order.get('designTitle') or 'Not provided'}",
        f"Measurements: {order.get('sizeDetails') or 'Not provided'}",
        f"Address: {build_address(order)}",
    ]

    message = EmailMessage()
    message["From"] = f"Poojitha Botique <{SMTP_USER}>"
    message["To"] = user["email"]
    if ORDER_NOTIFICATION_EMAIL:
        message["Cc"] = ORDER_NOTIFICATION_EMAIL
    message["Subject"] = f"Quotation for your Poojitha Botique order #{order.get('id')}"
    message.set_content("\n".join(lines))
    return send_email_message(message)


def send_order_placement_confirmation_email(user: dict, order: dict, payment_received: bool):
    if not user.get("email"):
        return {"sent": False, "reason": "customer_email_missing"}
    if not SMTP_USER or not SMTP_APP_PASSWORD:
        return {"sent": False, "reason": "smtp_not_configured"}

    order_type_label = "Customer Custom Design" if order.get("orderType") == "custom" else "Boutique Design"
    advance_text = (
        f"{order.get('quotedCurrency') or order.get('currency') or RAZORPAY_CURRENCY} {float(order.get('quotedAdvanceAmount')):.2f}"
        if order.get("quotedAdvanceAmount") not in (None, "")
        else "No advance payment required"
    )
    subject = (
        f"Payment received for your Poojitha Botique order #{order.get('id')}"
        if payment_received
        else f"Order placed successfully for Poojitha Botique order #{order.get('id')}"
    )
    lines = [
        f"Hello {user.get('fullName') or 'Customer'},",
        "",
        (
            "We have received your payment and your order has been placed successfully."
            if payment_received
            else "Your quotation has been accepted and your order has been placed successfully."
        ),
        "",
        f"Order ID: {order.get('id')}",
        f"Order Type: {order_type_label}",
        f"Quotation Amount: {order.get('quotedCurrency') or order.get('currency') or RAZORPAY_CURRENCY} {float(order.get('quotedAmount') or 0):.2f}",
        f"Advance Payment: {advance_text}",
        f"Payment Status: {'Received' if payment_received else 'Not required'}",
        f"Estimated Delivery: {order.get('estimatedDeliveryDays') or 'Not shared'} day(s)",
        "",
        "Order Notes",
        order.get("quotationNotes") or order.get("designNotes") or "No additional notes shared.",
        "",
        "Delivery Address",
        build_address(order),
        "",
        "Thank you for choosing Poojitha Botique.",
    ]

    message = EmailMessage()
    message["From"] = f"Poojitha Botique <{SMTP_USER}>"
    message["To"] = user["email"]
    if ORDER_NOTIFICATION_EMAIL:
        message["Cc"] = ORDER_NOTIFICATION_EMAIL
    message["Subject"] = subject
    message.set_content("\n".join(lines))
    return send_email_message(message)


@app.before_request
def attach_user():
    g.user = None

    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        return

    row = query_one(
        """
        SELECT
          user_sessions.id AS sessionId,
          users.id,
          users.full_name AS fullName,
          users.email
        FROM user_sessions
        INNER JOIN users ON users.id = user_sessions.user_id
        WHERE user_sessions.token_hash = %s
          AND user_sessions.expires_at > CURRENT_TIMESTAMP
        LIMIT 1
        """,
        [hash_token(token)],
    )

    if not row:
        return

    g.user = row
    execute_sql("UPDATE user_sessions SET last_seen_at = CURRENT_TIMESTAMP WHERE id = %s", [row["sessionId"]])


@app.after_request
def apply_security_headers(response):
    response.headers["Cross-Origin-Resource-Policy"] = "cross-origin"
    response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    if IS_PRODUCTION:
        response.headers["Strict-Transport-Security"] = "max-age=15552000; includeSubDomains; preload"
    if request.path.startswith("/api"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.errorhandler(HttpError)
def handle_http_error(error: HttpError):
    return jsonify({"message": error.message}), error.status_code


@app.errorhandler(404)
def handle_not_found(_error):
    if request.path.startswith("/api"):
        return jsonify({"message": "API route not found."}), 404
    return "Not found.", 404


@app.errorhandler(Exception)
def handle_unexpected_error(error: Exception):
    traceback.print_exception(error, file=sys.stderr)
    if isinstance(error, HttpError):
        return jsonify({"message": error.message}), error.status_code
    if request.path.startswith("/api"):
        return jsonify({"message": "Something went wrong on the server."}), 500
    return "Something went wrong on the server.", 500


@app.route("/api/health", methods=["GET"])
def health():
    query_one("SELECT 1")
    return jsonify({"ok": True})


@app.route("/api/csrf-token", methods=["GET"])
def csrf_token():
    csrf_value = secrets.token_hex(24)
    response = jsonify({"csrfToken": csrf_value})
    response.set_cookie(
        CSRF_COOKIE_NAME,
        csrf_value,
        max_age=SESSION_TTL_SECONDS,
        httponly=False,
        secure=COOKIE_SECURE,
        samesite="Strict",
        path="/",
    )
    return response


@app.route("/api/payments/config", methods=["GET"])
def payments_config():
    return jsonify({"payment": get_public_payment_config()})


@app.route("/api/auth/me", methods=["GET"])
def auth_me():
    if not g.user:
        return jsonify({"message": "Not signed in."}), 401
    return jsonify({"user": serialize_user(g.user)})


@app.route("/api/auth/register", methods=["POST"])
@rate_limited("auth-register", 10 * 60 * 1000, 5)
@require_csrf
def auth_register():
    payload = validate_registration(request_json())
    existing_user = find_user_by_email(payload["email"])
    if existing_user:
        return jsonify({"message": "An account with that email already exists."}), 409

    password_hash = hash_password(payload["password"])
    result = execute_sql(
        "INSERT INTO users (full_name, email, password_hash) VALUES (%s, %s, %s) RETURNING id",
        [payload["fullName"], payload["email"], password_hash],
    )
    created_user_id = result["row"]["id"]

    session = create_session(
        user_id=created_user_id,
        ip_address=get_client_ip(),
        user_agent=request.headers.get("User-Agent", ""),
    )

    response = jsonify(
        {
            "message": "Account created successfully.",
            "user": {
                "id": created_user_id,
                "fullName": payload["fullName"],
                "email": payload["email"],
                "isAdmin": is_admin_user(payload["email"]),
            },
        }
    )
    response.status_code = 201
    apply_session_cookie(response, session)
    return response


@app.route("/api/auth/login", methods=["POST"])
@rate_limited("auth-login", 15 * 60 * 1000, 7)
@require_csrf
def auth_login():
    body = request_json()
    email = normalize_email(body.get("email"))
    password = str(body.get("password", ""))

    if not email or not password:
        create_http_error(400, "Email and password are required.")

    user = find_user_by_email(email)
    if not user or not verify_password(password, user.get("passwordHash", "")):
        return jsonify({"message": "Invalid email or password."}), 401

    session = create_session(
        user_id=user["id"],
        ip_address=get_client_ip(),
        user_agent=request.headers.get("User-Agent", ""),
    )
    response = jsonify({"message": "Signed in successfully.", "user": serialize_user(user)})
    apply_session_cookie(response, session)
    return response


@app.route("/api/auth/logout", methods=["POST"])
@require_csrf
def auth_logout():
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if token:
        execute_sql("DELETE FROM user_sessions WHERE token_hash = %s", [hash_token(token)])

    response = jsonify({"message": "Signed out."})
    clear_auth_cookies(response)
    return response


@app.route("/api/orders", methods=["GET"])
@require_auth
def get_orders():
    rows = query_all(
        f"""
        SELECT
          {USER_ORDER_SELECT_FIELDS}
        FROM orders
        WHERE user_id = %s
        ORDER BY created_at DESC
        LIMIT 10
        """,
        [g.user["id"]],
    )
    return jsonify({"orders": rows})


@app.route("/api/orders", methods=["POST"])
@require_auth
@rate_limited("orders-create", 10 * 60 * 1000, 10)
@require_csrf
def create_order():
    order = validate_order(request_json())
    gateway_order = None

    result = execute_sql(
        """
        INSERT INTO orders (
          user_id,
          order_type,
          collection_name,
          outfit_type,
          design_title,
          design_notes,
          size_details,
          occasion,
          contact_phone,
          address_line1,
          address_line2,
          city,
          state_name,
          postal_code,
          country,
          order_total,
          currency,
          payment_method,
          payment_status
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING id
        """,
        [
            g.user["id"],
            order["orderType"],
            order["collectionName"],
            order["outfitType"],
            order["designTitle"],
            order["designNotes"],
            order["sizeDetails"],
            order["occasion"],
            order["contactPhone"],
            order["addressLine1"],
            order["addressLine2"],
            order["city"],
            order["stateName"],
            order["postalCode"],
            order["country"],
            order["orderTotal"],
            order["currency"],
            order["paymentMethod"],
            order["paymentStatus"],
        ],
    )

    created_order = {"id": result["row"]["id"], **order, "status": "pending"}

    if order["paymentMethod"] == "razorpay":
        ensure_razorpay_configured()
        gateway_order = create_razorpay_gateway_order(
            local_order_id=created_order["id"],
            amount=order["orderTotal"],
            customer=g.user,
        )
        execute_sql(
            """
            UPDATE orders
            SET gateway_order_id = %s, currency = %s, payment_status = 'pending'
            WHERE id = %s AND user_id = %s
            """,
            [gateway_order["id"], gateway_order["currency"], created_order["id"], g.user["id"]],
        )
        created_order["paymentStatus"] = "pending"
        created_order["gatewayOrderId"] = gateway_order["id"]

    email_delivery = send_order_notification_email(serialize_user(g.user), created_order)

    if order["paymentMethod"] == "razorpay":
        return (
            jsonify(
                {
                    "message": "Order saved. Complete the payment to finish your request.",
                    "notification": "sent" if email_delivery["sent"] else email_delivery["reason"],
                    "paymentFlow": "razorpay",
                    "order": created_order,
                    "checkout": {
                        "keyId": RAZORPAY_KEY_ID,
                        "amount": gateway_order["amount"],
                        "currency": gateway_order["currency"],
                        "gatewayOrderId": gateway_order["id"],
                        "merchantName": RAZORPAY_COMPANY_NAME,
                        "description": f"Poojitha Botique order #{created_order['id']}",
                        "customerName": g.user["fullName"],
                        "customerEmail": g.user["email"],
                        "customerPhone": order["contactPhone"] or "",
                        "notes": {
                            "localOrderId": str(created_order["id"]),
                            "orderType": order["orderType"],
                        },
                    },
                }
            ),
            201,
        )

    return (
        jsonify(
            {
                "message": (
                    "Order request submitted and emailed successfully."
                    if email_delivery["sent"]
                    else "Order request submitted."
                ),
                "notification": "sent" if email_delivery["sent"] else email_delivery["reason"],
                "paymentFlow": "none",
                "order": created_order,
            }
        ),
        201,
    )


@app.route("/api/orders/<order_id>/accept-quotation", methods=["POST"])
@require_auth
@rate_limited("orders-accept-quotation", 10 * 60 * 1000, 20)
@require_csrf
def accept_quotation(order_id: str):
    parsed_order_id = parse_positive_integer(order_id, "order")
    order_record = get_user_order_record(g.user["id"], parsed_order_id)
    if not order_record:
        create_http_error(404, "Order not found.")

    if order_record["status"] == "cancelled":
        create_http_error(400, "This order has already been cancelled.")

    if order_record.get("quotedAmount") is None or not order_record.get("quotationSentAt"):
        create_http_error(400, "Quotation is not ready yet for this order.")

    if order_record.get("quotationAcceptedAt"):
        return jsonify(
            {
                "message": (
                    "Payment already received. Your order has been placed successfully."
                    if order_record.get("paymentStatus") == "paid"
                    else "Quotation already accepted for this order."
                ),
                "paymentFlow": "none",
                "order": order_record,
            }
        )

    advance_amount = float(order_record.get("quotedAdvanceAmount") or 0)
    quoted_currency = order_record.get("quotedCurrency") or order_record.get("currency") or RAZORPAY_CURRENCY

    if advance_amount < 0:
        create_http_error(400, "Quoted advance amount is invalid.")

    if 0 < advance_amount < 1:
        create_http_error(400, "Quoted advance amount must be at least 1.00.")

    if advance_amount == 0:
        execute_sql(
            """
            UPDATE orders
            SET
              quotation_accepted_at = COALESCE(quotation_accepted_at, CURRENT_TIMESTAMP),
              payment_method = 'pay_later',
              payment_status = 'not_required'
            WHERE id = %s AND user_id = %s
            """,
            [parsed_order_id, g.user["id"]],
        )

        accepted_order = get_user_order_record(g.user["id"], parsed_order_id)
        email_delivery = send_order_placement_confirmation_email(serialize_user(g.user), accepted_order, False)
        return jsonify(
            {
                "message": "Quotation accepted. Your order has been placed successfully.",
                "notification": "sent" if email_delivery["sent"] else email_delivery["reason"],
                "paymentFlow": "none",
                "order": accepted_order,
            }
        )

    if not is_razorpay_configured():
        create_http_error(
            503,
            "Online quotation payment is not configured yet. Add Razorpay keys or send the quotation with 0 advance amount.",
        )

    if (
        order_record.get("paymentStatus") == "pending"
        and order_record.get("paymentMethod") == "razorpay"
        and order_record.get("gatewayOrderId")
    ):
        gateway_order = {
            "id": order_record["gatewayOrderId"],
            "amount": round(advance_amount * 100),
            "currency": quoted_currency,
        }
    else:
        gateway_order = create_razorpay_gateway_order(
            local_order_id=order_record["id"],
            amount=advance_amount,
            currency=quoted_currency,
            customer=g.user,
            receipt_label="pb-quote",
            notes={
                "paymentStage": "quotation_advance",
                "quotedAmount": str(order_record.get("quotedAmount")),
            },
        )
        execute_sql(
            """
            UPDATE orders
            SET
              payment_method = 'razorpay',
              payment_status = 'pending',
              gateway_order_id = %s,
              gateway_payment_id = NULL,
              gateway_signature = NULL,
              payment_verified_at = NULL,
              currency = %s
            WHERE id = %s AND user_id = %s
            """,
            [gateway_order["id"], quoted_currency, parsed_order_id, g.user["id"]],
        )

    refreshed_order = get_user_order_record(g.user["id"], parsed_order_id)
    return jsonify(
        {
            "message": "Quotation accepted. Complete the payment to place your order.",
            "paymentFlow": "razorpay",
            "order": refreshed_order,
            "checkout": {
                "keyId": RAZORPAY_KEY_ID,
                "amount": gateway_order["amount"],
                "currency": gateway_order["currency"],
                "gatewayOrderId": gateway_order["id"],
                "merchantName": RAZORPAY_COMPANY_NAME,
                "description": f"Poojitha Botique quotation #{order_record['id']}",
                "customerName": g.user["fullName"],
                "customerEmail": g.user["email"],
                "customerPhone": order_record.get("contactPhone") or "",
                "notes": {
                    "localOrderId": str(order_record["id"]),
                    "paymentStage": "quotation_advance",
                },
            },
        }
    )


@app.route("/api/payments/razorpay/verify", methods=["POST"])
@require_auth
@require_csrf
def verify_razorpay_payment():
    ensure_razorpay_configured()
    payment = validate_razorpay_verification(request_json())
    order_record = get_user_order_record(g.user["id"], payment["orderId"])

    if not order_record:
        create_http_error(404, "Order not found.")

    if order_record.get("paymentMethod") != "razorpay" or not order_record.get("gatewayOrderId"):
        create_http_error(400, "This order is not waiting for an online payment.")

    if order_record.get("gatewayOrderId") != payment["gatewayOrderId"]:
        create_http_error(400, "Payment order mismatch.")

    verify_razorpay_signature(payment["gatewayOrderId"], payment["paymentId"], payment["signature"])

    execute_sql(
        """
        UPDATE orders
        SET
          payment_status = 'paid',
          gateway_payment_id = %s,
          gateway_signature = %s,
          payment_verified_at = CURRENT_TIMESTAMP,
          quotation_accepted_at = CASE
            WHEN quoted_amount IS NOT NULL THEN COALESCE(quotation_accepted_at, CURRENT_TIMESTAMP)
            ELSE quotation_accepted_at
          END
        WHERE id = %s AND user_id = %s
        """,
        [payment["paymentId"], payment["signature"], payment["orderId"], g.user["id"]],
    )

    updated_order = get_user_order_record(g.user["id"], payment["orderId"])
    email_delivery = {"sent": False, "reason": "not_required"}

    if updated_order.get("quotedAmount") is not None:
        email_delivery = send_order_placement_confirmation_email(serialize_user(g.user), updated_order, True)

    return jsonify(
        {
            "message": (
                "Payment received. Your order has been placed successfully."
                if updated_order.get("quotedAmount") is not None
                else "Payment verified and order submitted successfully."
            ),
            "notification": "sent" if email_delivery["sent"] else email_delivery["reason"],
            "order": updated_order,
        }
    )


@app.route("/api/admin/orders", methods=["GET"])
@require_auth
@require_admin
def admin_orders():
    rows = query_all(
        f"""
        SELECT
          {ADMIN_ORDER_SELECT_FIELDS}
        FROM orders
        INNER JOIN users ON users.id = orders.user_id
        ORDER BY orders.created_at DESC
        LIMIT 100
        """
    )
    return jsonify({"orders": rows})


@app.route("/api/admin/orders/<order_id>/status", methods=["PATCH"])
@require_auth
@require_admin
@rate_limited("orders-admin-update", 10 * 60 * 1000, 40)
@require_csrf
def admin_update_order_status(order_id: str):
    parsed_order_id = parse_positive_integer(order_id, "order")
    next_status = validate_admin_order_status(request_json().get("status"))
    result = execute_sql("UPDATE orders SET status = %s WHERE id = %s", [next_status, parsed_order_id])

    if result["rowcount"] == 0:
        create_http_error(404, "Order not found.")

    order = get_admin_order_record(parsed_order_id)
    return jsonify({"message": f"Order status updated to {next_status}.", "order": order})


@app.route("/api/admin/orders/<order_id>/quotation", methods=["POST"])
@require_auth
@require_admin
@rate_limited("orders-admin-quotation", 10 * 60 * 1000, 25)
@require_csrf
def admin_send_quotation(order_id: str):
    parsed_order_id = parse_positive_integer(order_id, "order")
    quotation = validate_quotation(request_json())
    order_record = get_admin_order_record(parsed_order_id)

    if not order_record:
        create_http_error(404, "Order not found.")

    execute_sql(
        """
        UPDATE orders
        SET
          status = 'confirmed',
          quoted_amount = %s,
          quoted_advance_amount = %s,
          quoted_currency = %s,
          estimated_delivery_days = %s,
          quotation_notes = %s,
          quotation_sent_at = CURRENT_TIMESTAMP,
          quotation_accepted_at = NULL,
          gateway_order_id = NULL,
          gateway_payment_id = NULL,
          gateway_signature = NULL,
          payment_verified_at = NULL,
          approved_at = CURRENT_TIMESTAMP
        WHERE id = %s
        """,
        [
            quotation["quotedAmount"],
            quotation["quotedAdvanceAmount"],
            quotation["quotedCurrency"],
            quotation["estimatedDeliveryDays"],
            quotation["quotationNotes"],
            parsed_order_id,
        ],
    )

    updated_order = {
        **order_record,
        "status": "confirmed",
        "quotedAmount": quotation["quotedAmount"],
        "quotedAdvanceAmount": quotation["quotedAdvanceAmount"],
        "quotedCurrency": quotation["quotedCurrency"],
        "estimatedDeliveryDays": quotation["estimatedDeliveryDays"],
        "quotationNotes": quotation["quotationNotes"],
        "quotationSentAt": datetime.now(tz=timezone.utc).isoformat().replace("+00:00", "Z"),
        "quotationAcceptedAt": None,
        "paymentVerifiedAt": None,
        "approvedAt": datetime.now(tz=timezone.utc).isoformat().replace("+00:00", "Z"),
    }

    email_delivery = send_quotation_email(
        {"fullName": order_record["customerName"], "email": order_record["customerEmail"]},
        updated_order,
    )

    return jsonify(
        {
            "message": (
                "Quotation sent and order approved successfully."
                if email_delivery["sent"]
                else "Order approved, but quotation email could not be sent."
            ),
            "notification": "sent" if email_delivery["sent"] else email_delivery["reason"],
            "order": updated_order,
        }
    )


@app.route("/", methods=["GET"])
def serve_index():
    if not (FRONTEND_DIST_DIR / "index.html").exists():
        return (
            "React frontend build is missing. Run `npm run client:build` and refresh.",
            503,
            {"Content-Type": "text/plain; charset=utf-8"},
        )

    return send_from_directory(FRONTEND_DIST_DIR, "index.html")


@app.route("/assets/<path:filename>", methods=["GET"])
def serve_assets(filename: str):
    return send_from_directory(BASE_DIR / "assets", filename)


@app.route("/<path:filename>", methods=["GET"])
def serve_public_file(filename: str):
    if not (FRONTEND_DIST_DIR / "index.html").exists():
        if filename in {"index.html", "signin", "signin.html", "orders", "orders.html", "admin", "admin.html"}:
            return (
                "React frontend build is missing. Run `npm run client:build` and refresh.",
                503,
                {"Content-Type": "text/plain; charset=utf-8"},
            )
        abort(404)

    frontend_file = FRONTEND_DIST_DIR / filename
    if frontend_file.is_file():
        return send_from_directory(FRONTEND_DIST_DIR, filename)

    if filename in {"index.html", "signin", "signin.html", "orders", "orders.html", "admin", "admin.html"} or "." not in Path(
        filename
    ).name:
        return send_from_directory(FRONTEND_DIST_DIR, "index.html")

    abort(404)


def ensure_startup() -> None:
    if not DB_CONFIG["url"] and not DB_CONFIG["password"]:
        raise RuntimeError(
            "Set DATABASE_URL or DB_PASSWORD in .env before starting the Postgres-backed app."
        )
    query_one("SELECT 1")


if __name__ == "__main__":
    try:
        ensure_startup()
    except Exception as error:  # noqa: BLE001
        print(error, file=sys.stderr)
        sys.exit(1)

    print(f"Poojitha Botique is running on http://127.0.0.1:{PORT}")
    app.run(host="127.0.0.1", port=PORT, debug=False, use_reloader=False, load_dotenv=False)
