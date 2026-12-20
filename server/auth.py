"""Authentifizierung: Registrierung, Login, Sessions, Passwort-Reset, Kontoeinstellungen."""

from __future__ import annotations

import sqlite3
import time
import uuid
from typing import Any

from .config import Config
from .db import Database
from .errors import ApiError
from .mailer import Mailer
from .rate_limit import RateLimiter
from .security import (
    constant_time_equals,
    generate_token,
    hash_password,
    hash_token,
    iso_from_timestamp,
    iso_is_future,
    iso_now,
    needs_rehash,
    normalize_email,
    parse_iso,
    username_key,
    validate_email,
    validate_password,
    validate_username,
    verify_password,
)

GENERIC_RESET_MESSAGE = (
    "Wenn ein Konto mit dieser E-Mail-Adresse existiert, haben wir einen Link zum Zurücksetzen gesendet."
)
INVALID_CREDENTIALS_MESSAGE = "E-Mail-Adresse oder Passwort ist nicht korrekt."
INVALID_RESET_MESSAGE = "Der Link zum Zurücksetzen ist ungültig oder abgelaufen. Bitte fordere einen neuen Link an."


def public_user(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "username": row["username"],
        "email": row["email"],
        "createdAt": row["created_at"],
    }


class AuthService:
    def __init__(self, db: Database, config: Config, mailer: Mailer, limiter: RateLimiter) -> None:
        self.db = db
        self.config = config
        self.mailer = mailer
        self.limiter = limiter
        # Dummy-Hash fuer konstante Antwortzeiten bei unbekannten E-Mail-Adressen.
        self._dummy_hash = hash_password("nicht-vergebenes-konto-123")

    # ------------------------------------------------------------------ Register
    def register(self, username: Any, email: Any, password: Any, ip: str, user_agent: str = "") -> dict[str, Any]:
        self.limiter.check_and_hit(f"register:{ip}", self.config.register_max, self.config.register_window)

        field_errors: dict[str, str] = {}
        clean_username, username_error = validate_username(username)
        if username_error:
            field_errors["username"] = username_error
        clean_email, email_error = validate_email(email)
        if email_error:
            field_errors["email"] = email_error
        clean_password, password_error = validate_password(password)
        if password_error:
            field_errors["password"] = password_error
        if field_errors:
            raise ApiError(422, "validation_error", "Bitte prüfe deine Eingaben.", field_errors=field_errors)

        email_norm = normalize_email(clean_email)
        uname_norm = username_key(clean_username)
        password_hash = hash_password(clean_password)
        now = iso_now()
        user_id = uuid.uuid4().hex

        with self.db.transaction() as conn:
            existing_errors: dict[str, str] = {}
            if conn.execute("SELECT 1 FROM users WHERE email_norm = ?", (email_norm,)).fetchone():
                existing_errors["email"] = "Für diese E-Mail-Adresse gibt es bereits ein Konto. Melde dich stattdessen an."
            if conn.execute("SELECT 1 FROM users WHERE username_norm = ?", (uname_norm,)).fetchone():
                existing_errors["username"] = "Dieser Benutzername ist bereits vergeben."
            if existing_errors:
                raise ApiError(409, "account_exists", "Bitte prüfe deine Eingaben.", field_errors=existing_errors)

            conn.execute(
                """INSERT INTO users (id, username, username_norm, email, email_norm, password_hash, created_at, updated_at, password_changed_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (user_id, clean_username, uname_norm, clean_email, email_norm, password_hash, now, now, now),
            )
            session = self._insert_session(conn, user_id, ip, user_agent)
            user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()

        self._cleanup_expired()
        return {
            "user": public_user(user),
            "csrfToken": session["csrf_token"],
            "sessionToken": session["token"],
            "expiresIn": session["max_age"],
        }

    # --------------------------------------------------------------------- Login
    def login(self, email: Any, password: Any, ip: str, user_agent: str = "") -> dict[str, Any]:
        raw_email = email if isinstance(email, str) else ""
        raw_password = password if isinstance(password, str) else ""
        if not raw_email.strip() or not raw_password:
            field_errors = {}
            if not raw_email.strip():
                field_errors["email"] = "Bitte gib deine E-Mail-Adresse ein."
            if not raw_password:
                field_errors["password"] = "Bitte gib dein Passwort ein."
            raise ApiError(422, "validation_error", "Bitte prüfe deine Eingaben.", field_errors=field_errors)

        email_norm = normalize_email(raw_email)
        fail_key = f"login:fail:{ip}:{email_norm}"
        ip_key = f"login:ip:{ip}"
        window = self.config.login_fail_window
        self.limiter.check(fail_key, self.config.login_fail_max, window)
        self.limiter.check(ip_key, self.config.login_ip_max, window)

        with self.db.connection() as conn:
            user = conn.execute("SELECT * FROM users WHERE email_norm = ?", (email_norm,)).fetchone()

        stored_hash = user["password_hash"] if user else self._dummy_hash
        valid = verify_password(raw_password, stored_hash)
        if not user or not valid:
            self.limiter.hit(fail_key, window)
            self.limiter.hit(ip_key, window)
            raise ApiError(401, "invalid_credentials", INVALID_CREDENTIALS_MESSAGE)

        now = iso_now()
        with self.db.transaction() as conn:
            if needs_rehash(user["password_hash"]):
                new_hash = hash_password(raw_password)
                conn.execute(
                    "UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?",
                    (new_hash, now, user["id"]),
                )
            session = self._insert_session(conn, user["id"], ip, user_agent)

        self.limiter.reset(fail_key)
        self.limiter.reset(ip_key)
        self._cleanup_expired()
        return {
            "user": public_user(user),
            "csrfToken": session["csrf_token"],
            "sessionToken": session["token"],
            "expiresIn": session["max_age"],
        }

    # -------------------------------------------------------------------- Logout
    def logout(self, session_token: str | None) -> bool:
        if not session_token:
            return False
        token_hash = hash_token(session_token)
        with self.db.transaction() as conn:
            cursor = conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
            return cursor.rowcount > 0

    # ----------------------------------------------------------- Session-Lookup
    def authenticate(self, session_token: str | None) -> dict[str, Any] | None:
        if not session_token or not isinstance(session_token, str) or len(session_token) > 512:
            return None
        token_hash = hash_token(session_token)
        now = iso_now()
        with self.db.connection() as conn:
            row = conn.execute(
                """SELECT s.id AS session_id, s.csrf_token, s.expires_at, s.last_used_at,
                          u.id AS user_id, u.username, u.email, u.created_at, u.updated_at, u.password_changed_at
                   FROM sessions s JOIN users u ON u.id = s.user_id
                   WHERE s.token_hash = ?""",
                (token_hash,),
            ).fetchone()
            if row is None:
                return None
            if not iso_is_future(row["expires_at"]):
                conn.execute("DELETE FROM sessions WHERE id = ?", (row["session_id"],))
                return None

            # last_used_at hoechstens einmal pro Minute schreiben (spart Schreiblast).
            last_used = parse_iso(row["last_used_at"])
            if last_used is None or (parse_iso(now) - last_used).total_seconds() > 60:  # type: ignore[operator]
                conn.execute("UPDATE sessions SET last_used_at = ? WHERE id = ?", (now, row["session_id"]))

        user = {
            "id": row["user_id"],
            "username": row["username"],
            "email": row["email"],
            "createdAt": row["created_at"],
        }
        return {
            "sessionId": row["session_id"],
            "userId": row["user_id"],
            "tokenHash": token_hash,
            "csrfToken": row["csrf_token"],
            "expiresAt": row["expires_at"],
            "user": user,
        }

    def verify_csrf(self, session: dict[str, Any], csrf_header: str | None) -> None:
        if not csrf_header or not isinstance(csrf_header, str) or len(csrf_header) > 512:
            raise ApiError(403, "csrf_failed", "Die Sitzung konnte nicht bestätigt werden. Bitte lade die Seite neu.")
        if not constant_time_equals(session["csrfToken"], csrf_header):
            raise ApiError(403, "csrf_failed", "Die Sitzung konnte nicht bestätigt werden. Bitte lade die Seite neu.")

    # ----------------------------------------------------------- Passwort-Reset
    def forgot_password(self, email: Any, ip: str) -> dict[str, Any]:
        clean_email, email_error = validate_email(email)
        if email_error:
            raise ApiError(422, "validation_error", "Bitte prüfe deine Eingaben.", field_errors={"email": email_error})

        email_norm = normalize_email(clean_email)
        window = self.config.forgot_window
        self.limiter.check_and_hit(f"forgot:ip:{ip}", self.config.forgot_ip_max, window)
        self.limiter.check_and_hit(f"forgot:email:{hash_token(email_norm)}", self.config.forgot_email_max, window)

        with self.db.connection() as conn:
            user = conn.execute("SELECT id, username, email FROM users WHERE email_norm = ?", (email_norm,)).fetchone()

        payload: dict[str, Any] = {"message": GENERIC_RESET_MESSAGE}
        if user is None:
            return payload

        raw_token = generate_token()
        token_hash = hash_token(raw_token)
        now = iso_now()
        expires_at = iso_from_timestamp(time.time() + self.config.reset_ttl_seconds)
        with self.db.transaction() as conn:
            # Fruehere, noch nicht genutzte Links werden ungueltig.
            conn.execute(
                "UPDATE password_resets SET used_at = ? WHERE user_id = ? AND used_at IS NULL",
                (now, user["id"]),
            )
            conn.execute(
                "INSERT INTO password_resets (id, user_id, token_hash, created_at, expires_at, used_at) VALUES (?, ?, ?, ?, ?, NULL)",
                (uuid.uuid4().hex, user["id"], token_hash, now, expires_at),
            )

        from urllib.parse import quote

        reset_url = f"{self.config.base_url}/#/passwort-zuruecksetzen?token={quote(raw_token)}"
        self.mailer.send_password_reset(user["email"], user["username"], reset_url)

        if self.config.expose_reset_link:
            # Nur fuer lokale Entwicklung/Test: erlaubt den Reset ohne SMTP-Server.
            payload["devResetUrl"] = reset_url
            payload["devNote"] = "Nur im Entwicklungsmodus sichtbar – in Produktion wird der Link per E-Mail versendet."

        self._cleanup_expired()
        return payload

    def reset_password(self, token: Any, new_password: Any, ip: str) -> dict[str, Any]:
        window = self.config.reset_window
        self.limiter.check_and_hit(f"reset:ip:{ip}", self.config.reset_ip_max, window)

        clean_password, password_error = validate_password(new_password)
        if password_error:
            raise ApiError(422, "validation_error", "Bitte prüfe deine Eingaben.", field_errors={"password": password_error})

        if not isinstance(token, str) or not token.strip() or len(token) > 512:
            raise ApiError(400, "invalid_reset_token", INVALID_RESET_MESSAGE)
        token_hash = hash_token(token.strip())
        password_hash = hash_password(clean_password)
        now = iso_now()

        with self.db.transaction() as conn:
            reset = conn.execute("SELECT * FROM password_resets WHERE token_hash = ?", (token_hash,)).fetchone()
            if reset is None or reset["used_at"] is not None or not iso_is_future(reset["expires_at"]):
                raise ApiError(400, "invalid_reset_token", INVALID_RESET_MESSAGE)
            conn.execute(
                "UPDATE users SET password_hash = ?, password_changed_at = ?, updated_at = ? WHERE id = ?",
                (password_hash, now, now, reset["user_id"]),
            )
            conn.execute("UPDATE password_resets SET used_at = ? WHERE id = ?", (now, reset["id"]))
            conn.execute(
                "UPDATE password_resets SET used_at = ? WHERE user_id = ? AND used_at IS NULL",
                (now, reset["user_id"]),
            )
            # Alle bestehenden Sitzungen beenden (auch auf anderen Geraeten).
            conn.execute("DELETE FROM sessions WHERE user_id = ?", (reset["user_id"],))

        self._cleanup_expired()
        return {"message": "Dein Passwort wurde geändert. Du kannst dich jetzt mit dem neuen Passwort anmelden."}

    # ----------------------------------------------------------- Kontoeinstellungen
    def change_password(
        self, session: dict[str, Any], current_password: Any, new_password: Any
    ) -> dict[str, Any]:
        with self.db.connection() as conn:
            user = conn.execute("SELECT * FROM users WHERE id = ?", (session["userId"],)).fetchone()
        if user is None:
            raise ApiError(401, "authentication_required", "Bitte melde dich an, um diese Aktion auszuführen.")

        current = current_password if isinstance(current_password, str) else ""
        field_errors: dict[str, str] = {}
        if not current:
            field_errors["currentPassword"] = "Bitte gib dein aktuelles Passwort ein."
        elif not verify_password(current, user["password_hash"]):
            field_errors["currentPassword"] = "Das aktuelle Passwort ist nicht korrekt."

        clean_password, password_error = validate_password(new_password)
        if password_error:
            field_errors["newPassword"] = password_error
        elif not field_errors and verify_password(clean_password, user["password_hash"]):
            field_errors["newPassword"] = "Das neue Passwort muss sich vom aktuellen Passwort unterscheiden."

        if field_errors:
            message = (
                field_errors.get("currentPassword")
                or field_errors.get("newPassword")
                or "Bitte prüfe deine Eingaben."
            )
            raise ApiError(422, "validation_error", message, field_errors=field_errors)

        password_hash = hash_password(clean_password)
        now = iso_now()
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE users SET password_hash = ?, password_changed_at = ?, updated_at = ? WHERE id = ?",
                (password_hash, now, now, user["id"]),
            )
            conn.execute(
                "DELETE FROM sessions WHERE user_id = ? AND id <> ?",
                (user["id"], session["sessionId"]),
            )
            conn.execute(
                "UPDATE password_resets SET used_at = ? WHERE user_id = ? AND used_at IS NULL",
                (now, user["id"]),
            )

        return {
            "message": "Dein Passwort wurde geändert. Andere Geräte müssen sich neu anmelden.",
            "user": public_user(user),
        }

    def update_username(self, session: dict[str, Any], username: Any) -> dict[str, Any]:
        clean_username, username_error = validate_username(username)
        if username_error:
            raise ApiError(422, "validation_error", "Bitte prüfe deine Eingaben.", field_errors={"username": username_error})
        uname_norm = username_key(clean_username)
        now = iso_now()
        with self.db.transaction() as conn:
            conflict = conn.execute(
                "SELECT id FROM users WHERE username_norm = ? AND id <> ?",
                (uname_norm, session["userId"]),
            ).fetchone()
            if conflict is not None:
                raise ApiError(
                    409,
                    "username_taken",
                    "Bitte prüfe deine Eingaben.",
                    field_errors={"username": "Dieser Benutzername ist bereits vergeben."},
                )
            conn.execute(
                "UPDATE users SET username = ?, username_norm = ?, updated_at = ? WHERE id = ?",
                (clean_username, uname_norm, now, session["userId"]),
            )
            user = conn.execute("SELECT * FROM users WHERE id = ?", (session["userId"],)).fetchone()
        return {"user": public_user(user), "message": "Dein Benutzername wurde geändert."}

    # ----------------------------------------------------------------- Internes
    def _insert_session(self, conn: sqlite3.Connection, user_id: str, ip: str, user_agent: str) -> dict[str, Any]:
        token = generate_token()
        csrf_token = generate_token()
        now = iso_now()
        expires_in = max(300, int(self.config.session_ttl_seconds))
        expires_at = iso_from_timestamp(time.time() + expires_in)
        conn.execute(
            """INSERT INTO sessions (id, user_id, token_hash, csrf_token, created_at, last_used_at, expires_at, user_agent, ip)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                uuid.uuid4().hex,
                user_id,
                hash_token(token),
                csrf_token,
                now,
                now,
                expires_at,
                (user_agent or "")[:300],
                ip,
            ),
        )
        return {"token": token, "csrf_token": csrf_token, "max_age": expires_in}

    def _cleanup_expired(self) -> None:
        """Abgelaufene Sessions/Resets entfernen – Fehler sind hier unkritisch."""
        try:
            now = iso_now()
            with self.db.transaction() as conn:
                conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))
                conn.execute(
                    "DELETE FROM password_resets WHERE expires_at <= ? OR used_at IS NOT NULL",
                    (now,),
                )
        except sqlite3.Error:
            pass
