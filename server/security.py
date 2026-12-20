"""Passwort-Hashing, Tokens und Eingabevalidierung."""

from __future__ import annotations

import base64
import hashlib
import hmac
import math
import re
import secrets
from datetime import datetime, timezone

# --- Passwort-Hashing (scrypt, Standardbibliothek/OpenSSL) -------------------

SCRYPT_N = 2**15  # 32768
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 32
SCRYPT_MAXMEM = 96 * 1024 * 1024
_SALT_BYTES = 16


def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64d(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + padding)


def _derive_scrypt(password: str, salt: bytes, n: int, r: int, p: int, dklen: int = SCRYPT_DKLEN) -> bytes:
    return hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=n,
        r=r,
        p=p,
        maxmem=SCRYPT_MAXMEM,
        dklen=dklen,
    )


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(_SALT_BYTES)
    derived = _derive_scrypt(password, salt, SCRYPT_N, SCRYPT_R, SCRYPT_P)
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${_b64e(salt)}${_b64e(derived)}"


def verify_password(password: str, stored: str) -> bool:
    if not isinstance(stored, str):
        return False
    parts = stored.split("$")
    if len(parts) != 6 or parts[0] != "scrypt":
        return False
    try:
        n, r, p = int(parts[1]), int(parts[2]), int(parts[3])
        salt = _b64d(parts[4])
        expected = _b64d(parts[5])
        if n <= 1 or (n & (n - 1)) != 0 or n > 2**20 or r < 1 or r > 32 or p < 1 or p > 16:
            return False
        if len(salt) < 8 or len(expected) < 16:
            return False
        actual = _derive_scrypt(password, salt, n, r, p, len(expected))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)


def needs_rehash(stored: str) -> bool:
    parts = stored.split("$") if isinstance(stored, str) else []
    if len(parts) != 6 or parts[0] != "scrypt":
        return True
    try:
        return (int(parts[1]), int(parts[2]), int(parts[3])) != (SCRYPT_N, SCRYPT_R, SCRYPT_P)
    except ValueError:
        return True


def generate_token(num_bytes: int = 32) -> str:
    return secrets.token_urlsafe(num_bytes)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def constant_time_equals(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


# --- Zeit-Helfer (einheitliches ISO-UTC-Format, lexikografisch sortierbar) ---

def iso_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def iso_from_timestamp(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, tz=timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def parse_iso(value: str | None) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except ValueError:
        return None


def iso_is_future(value: str | None, now: datetime | None = None) -> bool:
    parsed = parse_iso(value)
    if parsed is None:
        return False
    current = now or datetime.now(timezone.utc)
    return parsed > current


# --- Eingabevalidierung ------------------------------------------------------

_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]{2,}$")
_USERNAME_RE = re.compile(r"^[A-Za-zÀ-ÖØ-öø-ÿ0-9](?:[A-Za-zÀ-ÖØ-öø-ÿ0-9 ._-]{1,28}[A-Za-zÀ-ÖØ-öø-ÿ0-9])$")
_PRODUCT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_LETTER_RE = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ]")
_DIGIT_RE = re.compile(r"\d")

USERNAME_MIN = 3
USERNAME_MAX = 30
PASSWORD_MIN = 8
PASSWORD_MAX = 200
EMAIL_MAX = 254


def clean_text(value: object) -> str:
    return value if isinstance(value, str) else ""


def normalize_email(value: object) -> str:
    return clean_text(value).strip().lower()


def normalize_username(value: object) -> str:
    return re.sub(r"\s+", " ", clean_text(value)).strip()


def username_key(value: object) -> str:
    return normalize_username(value).casefold()


def validate_username(value: object) -> tuple[str, str | None]:
    username = normalize_username(value)
    if not username:
        return username, "Bitte gib einen Benutzernamen ein."
    if not (USERNAME_MIN <= len(username) <= USERNAME_MAX):
        return username, f"Der Benutzername muss zwischen {USERNAME_MIN} und {USERNAME_MAX} Zeichen lang sein."
    if not _USERNAME_RE.fullmatch(username):
        return (
            username,
            "Erlaubt sind Buchstaben, Zahlen, Leerzeichen sowie . _ - (nicht am Anfang oder Ende).",
        )
    return username, None


def validate_email(value: object) -> tuple[str, str | None]:
    email = normalize_email(value)
    if not email:
        return email, "Bitte gib deine E-Mail-Adresse ein."
    if len(email) > EMAIL_MAX or "@" not in email or email.startswith("@") or email.endswith("@"):
        return email, "Bitte gib eine gültige E-Mail-Adresse ein."
    local, _, domain = email.partition("@")
    if len(local) > 64 or ".." in email or not _EMAIL_RE.fullmatch(email):
        return email, "Bitte gib eine gültige E-Mail-Adresse ein."
    if domain.startswith(".") or domain.endswith("."):
        return email, "Bitte gib eine gültige E-Mail-Adresse ein."
    return email, None


def validate_password(value: object) -> tuple[str, str | None]:
    password = value if isinstance(value, str) else ""
    if not password:
        return password, "Bitte gib ein Passwort ein."
    if len(password) < PASSWORD_MIN:
        return password, f"Das Passwort muss mindestens {PASSWORD_MIN} Zeichen lang sein."
    if len(password) > PASSWORD_MAX:
        return password, f"Das Passwort darf höchstens {PASSWORD_MAX} Zeichen lang sein."
    if password.strip() != password and len(password.strip()) < PASSWORD_MIN:
        return password, f"Das Passwort muss mindestens {PASSWORD_MIN} Zeichen lang sein."
    if not _LETTER_RE.search(password) or not _DIGIT_RE.search(password):
        return password, "Das Passwort muss mindestens einen Buchstaben und eine Zahl enthalten."
    return password, None


def is_valid_product_id(value: object) -> bool:
    return isinstance(value, str) and bool(_PRODUCT_ID_RE.fullmatch(value))


def normalize_added_at(value: object) -> str:
    parsed = parse_iso(value if isinstance(value, str) else None)
    if parsed is None:
        return iso_now()
    # Zukunftswerte nicht akzeptieren (max. 5 Minuten Toleranz fuer Uhrabweichungen).
    now = datetime.now(timezone.utc)
    if (parsed - now).total_seconds() > 300:
        return iso_now()
    if parsed.year < 2000:
        return iso_now()
    return parsed.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def seconds_label(seconds: float) -> str:
    seconds = max(1, math.ceil(seconds))
    if seconds < 60:
        return f"{seconds} Sekunden"
    minutes = math.ceil(seconds / 60)
    if minutes == 1:
        return "1 Minute"
    if minutes < 60:
        return f"{minutes} Minuten"
    hours = math.ceil(minutes / 60)
    return "1 Stunde" if hours == 1 else f"{hours} Stunden"
