#!/usr/bin/env python3
"""Browser-Prüfung des Supabase-Direktmodus (GitHub-Pages-Betrieb).

Startet einen lokalen Mock-Server, der
  * die statische Website ausliefert, aber ``assets/js/supabase-config.js``
    mit einer Test-Projekt-URL und einem Test-Publishable-Key überschreibt,
  * Supabase Auth (``/auth/v1/*``) und PostgREST (``/rest/v1/*``) nachbildet
    (Signup mit/ohne E-Mail-Bestätigung, Login, Refresh-Rotation, Logout-Scopes,
    Recovery mit PKCE/Implicit/token_hash, Passwort- und Profiländerung,
    Tabellen mit RLS-Semantik),
  * ``/api`` bewusst NICHT anbietet – die App darf im Supabase-Modus nie dort landen.

Danach wird die echte App mit Playwright bedient und durch sämtliche Konten-,
Sammlungs-, Wunschlisten- und Recovery-Flows geführt.

Voraussetzungen: Playwright für Python + Chrome/Chromium (siehe tests/e2e_check.py).

Aufruf:
  python tests/supabase_browser_check.py
  python tests/supabase_browser_check.py --headed
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import secrets
import sys
import threading
import time
import traceback
import urllib.parse
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

try:
    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import sync_playwright
except ModuleNotFoundError:  # pragma: no cover
    print("Playwright fehlt. Bitte zuerst installieren: pip install playwright", file=sys.stderr)
    raise SystemExit(2)

ROOT = Path(__file__).resolve().parent.parent
CATALOG = json.loads((ROOT / "data" / "products.json").read_text(encoding="utf-8"))
PRODUCTS: list[dict] = CATALOG["products"]

PUBLISHABLE_KEY = "sb_publishable_test_browsercheck_0123456789abcdef"
SESSION_KEY = "kknekki.supabase.session.v1"
PKCE_KEY = "kknekki.supabase.pkce.v1"

PRODUCT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")

CHROME_CANDIDATES = [
    os.environ.get("KKNEKKI_BROWSER", ""),
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
]


# --------------------------------------------------------------------------- Zeit


def iso(ts: float | None = None) -> str:
    return datetime.fromtimestamp(time.time() if ts is None else ts, tz=timezone.utc).isoformat(
        timespec="microseconds"
    )


def parse_ts(value) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return time.time()


def b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def pkce_challenge(verifier: str) -> str:
    return b64url(hashlib.sha256(verifier.encode("ascii")).digest())


# ------------------------------------------------------------------ Mock-Zustand


class MockState:
    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.confirm_email = True
        self.base_url = ""
        self.users: dict[str, dict] = {}
        self.email_index: dict[str, str] = {}
        self.sessions: dict[str, dict] = {}          # access_token -> {user_id, refresh_token}
        self.refresh_tokens: dict[str, dict] = {}    # refresh_token -> {user_id, access_token}
        self.recoveries: dict[str, dict] = {}        # code -> {user_id, used, challenge}
        self.token_hashes: dict[str, dict] = {}      # token_hash -> {user_id, type, used}
        self.last_recover: dict[str, dict] = {}
        self.collections: dict[str, dict[str, float]] = defaultdict(dict)
        self.wishlists: dict[str, dict[str, float]] = defaultdict(dict)
        self.requests: list[dict] = []
        self.logout_scopes: list[str] = []

    # --- Requests/Diagnose
    def record(self, method: str, path: str, query: dict, headers: dict, body) -> None:
        with self.lock:
            self.requests.append(
                {
                    "method": method,
                    "path": path,
                    "query": query,
                    "headers": {str(k).lower(): str(v) for k, v in headers.items()},
                    "body": body,
                }
            )

    def requests_for(self, method: str, path: str) -> list[dict]:
        with self.lock:
            return [r for r in self.requests if r["method"] == method and r["path"] == path]

    # --- Nutzer/Sessions
    def find_user_by_email(self, email) -> dict | None:
        key = str(email or "").strip().lower()
        return self.users.get(self.email_index.get(key, ""))

    def create_user(self, email: str, password: str, username: str, *, confirmed: bool) -> dict:
        uid = str(uuid.uuid4())
        user = {
            "id": uid,
            "email": email.strip().lower(),
            "password": password,
            "username": username.strip(),
            "confirmed": confirmed,
            "created_at": iso(),
        }
        self.users[uid] = user
        self.email_index[user["email"]] = uid
        self.collections[uid] = {}
        self.wishlists[uid] = {}
        return user

    def confirm_user(self, email: str) -> dict | None:
        with self.lock:
            user = self.find_user_by_email(email)
            if user:
                user["confirmed"] = True
            return user

    def raw_user(self, user: dict) -> dict:
        return {
            "id": user["id"],
            "aud": "authenticated",
            "role": "authenticated",
            "email": user["email"],
            "created_at": user["created_at"],
            "updated_at": user["created_at"],
            "user_metadata": {"username": user["username"]},
            "app_metadata": {"provider": "email", "providers": ["email"]},
        }

    def create_session(self, user_id: str) -> dict:
        access = "at_" + secrets.token_urlsafe(24)
        refresh = "rt_" + secrets.token_urlsafe(24)
        self.sessions[access] = {"user_id": user_id, "refresh_token": refresh}
        self.refresh_tokens[refresh] = {"user_id": user_id, "access_token": access}
        now = int(time.time())
        return {
            "access_token": access,
            "token_type": "bearer",
            "expires_in": 3600,
            "expires_at": now + 3600,
            "refresh_token": refresh,
            "user": self.raw_user(self.users[user_id]),
        }

    def remove_session(self, access: str) -> None:
        info = self.sessions.pop(access, None)
        if info:
            self.refresh_tokens.pop(info["refresh_token"], None)

    def expire_access_tokens(self, user_id: str) -> int:
        """Macht Access-Tokens ungültig, lässt Refresh-Tokens aber bestehen (abgelaufenes JWT)."""
        count = 0
        for access, info in list(self.sessions.items()):
            if info["user_id"] == user_id:
                del self.sessions[access]
                self.refresh_tokens[info["refresh_token"]]["access_token"] = None
                count += 1
        return count

    def active_sessions(self, user_id: str) -> list[str]:
        return [access for access, info in self.sessions.items() if info["user_id"] == user_id]


# ------------------------------------------------------------------ Mock-Server


class MockHandler(BaseHTTPRequestHandler):
    server_version = "MockSupabase/1.0"
    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".js": "text/javascript; charset=utf-8",
        ".mjs": "text/javascript; charset=utf-8",
        ".json": "application/json; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".html": "text/html; charset=utf-8",
        ".svg": "image/svg+xml",
        ".woff2": "font/woff2",
    }

    def log_message(self, format, *args) -> None:  # noqa: A002
        return

    @property
    def state(self) -> MockState:
        return self.server.state  # type: ignore[attr-defined]

    # ------------------------------------------------------------- Antworten
    def _send_bytes(self, status: int, body: bytes, content_type: str | None, extra: dict | None = None) -> None:
        self.send_response(status)
        if content_type:
            self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if body and self.command != "HEAD":
            self.wfile.write(body)

    def _send_json(self, status: int, payload, extra: dict | None = None) -> None:
        if payload is None:
            self._send_bytes(status, b"", None, extra)
            return
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send_bytes(status, body, "application/json; charset=utf-8", extra)

    def _send_text(self, status: int, text: str) -> None:
        self._send_bytes(status, text.encode("utf-8"), "text/plain; charset=utf-8")

    # ------------------------------------------------------------- HTTP-Methoden
    def do_GET(self) -> None:  # noqa: N802
        self._dispatch("GET")

    def do_HEAD(self) -> None:  # noqa: N802
        self._dispatch("HEAD")

    def do_POST(self) -> None:  # noqa: N802
        self._dispatch("POST")

    def do_PUT(self) -> None:  # noqa: N802
        self._dispatch("PUT")

    def do_PATCH(self) -> None:  # noqa: N802
        self._dispatch("PATCH")

    def do_DELETE(self) -> None:  # noqa: N802
        self._dispatch("DELETE")

    def _dispatch(self, method: str) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)

        if path.startswith("/auth/v1") or path.startswith("/rest/v1") or path.startswith("/api"):
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b""
            try:
                body = json.loads(raw.decode("utf-8")) if raw else {}
            except (UnicodeDecodeError, ValueError):
                body = None
            self.state.record(method, path, query, dict(self.headers), body)
            if path.startswith("/api"):
                return self._send_json(405, {"error": {"code": "method_not_allowed", "message": "GitHub Pages erlaubt kein /api."}})
            if path.startswith("/auth/v1/"):
                return self._handle_auth(method, path[len("/auth/v1/"):], query, body)
            return self._handle_rest(method, path[len("/rest/v1/"):], query, body)

        if method in ("GET", "HEAD"):
            return self._serve_get(path)
        return self._send_text(405, "Method Not Allowed")

    # ------------------------------------------------------------- Statik
    def _serve_get(self, path: str) -> None:
        if path == "/assets/js/supabase-config.js":
            return self._serve_config()
        rel = "index.html" if path in ("", "/") else urllib.parse.unquote(path).lstrip("/")
        parts = [part for part in rel.split("/") if part]
        blocked_roots = {"api", "server", "scripts", "tests", "config", "supabase"}
        if parts and parts[0] in blocked_roots:
            return self._send_text(404, "Not Found")
        if any(part.startswith(".") for part in parts):
            return self._send_text(404, "Not Found")
        if rel.lower().endswith((".py", ".sql", ".pyc", ".log", ".sqlite", ".sqlite3", ".db")):
            return self._send_text(404, "Not Found")
        target = (ROOT / rel).resolve()
        try:
            target.relative_to(ROOT)
        except ValueError:
            return self._send_text(404, "Not Found")
        if not target.is_file():
            return self._send_text(404, "Not Found")
        content_type = self.extensions_map.get(Path(rel).suffix, "application/octet-stream")
        self._send_bytes(200, target.read_bytes(), content_type)

    def _serve_config(self) -> None:
        source = (ROOT / "assets" / "js" / "supabase-config.js").read_text(encoding="utf-8")
        base = self.state.base_url
        patched = source.replace("https://DEIN-PROJEKT.supabase.co", base).replace(
            "'DEIN_PUBLISHABLE_KEY'", f"'{PUBLISHABLE_KEY}'"
        )
        assert patched != source and base in patched and PUBLISHABLE_KEY in patched, (
            "Platzhalter in assets/js/supabase-config.js nicht gefunden – Testanpassung nötig."
        )
        self._send_bytes(200, patched.encode("utf-8"), "text/javascript; charset=utf-8")

    # ------------------------------------------------------------- Auth-Mock
    def _bearer(self) -> tuple[str | None, str | None]:
        header = self.headers.get("Authorization") or ""
        if not header.startswith("Bearer "):
            return None, None
        token = header[len("Bearer "):].strip()
        info = self.state.sessions.get(token)
        if not info:
            return None, None
        return info["user_id"], token

    def _handle_auth(self, method: str, endpoint: str, query: dict, body) -> None:
        state = self.state
        if (self.headers.get("apikey") or "") != PUBLISHABLE_KEY:
            return self._send_json(401, {"message": "Invalid API key", "code": "PGRST301"})
        auth_header = self.headers.get("Authorization") or ""
        if auth_header == f"Bearer {PUBLISHABLE_KEY}":
            return self._send_json(401, {"message": "Invalid JWT", "code": "PGRST301"})

        if endpoint == "signup" and method == "POST":
            if not isinstance(body, dict):
                return self._send_json(400, {"msg": "invalid JSON"})
            email = str(body.get("email") or "").strip().lower()
            password = str(body.get("password") or "")
            data = body.get("data") if isinstance(body.get("data"), dict) else {}
            username = str(data.get("username") or "").strip()
            with state.lock:
                existing = state.find_user_by_email(email)
                if existing and existing["confirmed"]:
                    if state.confirm_email:
                        # Supabase verschleiert bestehende Konten bei aktiver Bestätigung.
                        return self._send_json(
                            200,
                            {
                                "id": str(uuid.uuid4()),
                                "aud": "authenticated",
                                "email": email,
                                "created_at": iso(),
                                "user_metadata": {},
                                "identities": [],
                            },
                        )
                    return self._send_json(
                        422, {"code": 422, "error_code": "user_already_exists", "msg": "User already registered"}
                    )
                if existing:
                    existing["password"] = password
                    existing["username"] = username or existing["username"]
                    user = existing
                else:
                    user = state.create_user(email, password, username, confirmed=not state.confirm_email)
                if not user["confirmed"]:
                    return self._send_json(200, state.raw_user(user))
                return self._send_json(200, state.create_session(user["id"]))

        if endpoint == "token" and method == "POST":
            grant = (query.get("grant_type") or [""])[0]
            if not isinstance(body, dict):
                return self._send_json(400, {"error": "invalid_request", "error_description": "invalid JSON"})
            with state.lock:
                if grant == "password":
                    user = state.find_user_by_email(body.get("email"))
                    if not user or user["password"] != body.get("password"):
                        return self._send_json(
                            400,
                            {
                                "code": 400,
                                "error_code": "invalid_credentials",
                                "msg": "Invalid login credentials",
                                "error": "invalid_grant",
                                "error_description": "Invalid login credentials",
                            },
                        )
                    if not user["confirmed"]:
                        return self._send_json(
                            400,
                            {
                                "code": 400,
                                "error_code": "email_not_confirmed",
                                "msg": "Email not confirmed",
                                "error": "invalid_grant",
                                "error_description": "Email not confirmed",
                            },
                        )
                    return self._send_json(200, state.create_session(user["id"]))

                if grant == "refresh_token":
                    rt = str(body.get("refresh_token") or "")
                    info = state.refresh_tokens.get(rt)
                    if not info or info["user_id"] not in state.users:
                        return self._send_json(
                            400,
                            {
                                "code": 400,
                                "error_code": "refresh_token_not_found",
                                "msg": "Invalid Refresh Token: Refresh Token Not Found",
                                "error": "invalid_grant",
                                "error_description": "Invalid Refresh Token: Refresh Token Not Found",
                            },
                        )
                    # Refresh-Token-Rotation: alte Session und altes Refresh-Token verfallen.
                    old_access = info.get("access_token")
                    if old_access:
                        state.sessions.pop(old_access, None)
                    state.refresh_tokens.pop(rt, None)
                    return self._send_json(200, state.create_session(info["user_id"]))

                if grant == "pkce":
                    code = str(body.get("auth_code") or "")
                    verifier = str(body.get("code_verifier") or "")
                    recovery = state.recoveries.get(code)
                    valid = (
                        recovery is not None
                        and not recovery["used"]
                        and verifier
                        and recovery.get("challenge") == pkce_challenge(verifier)
                    )
                    if not valid:
                        return self._send_json(
                            400,
                            {
                                "code": 400,
                                "error_code": "flow_state_not_found",
                                "msg": "invalid flow state, no valid flow state",
                                "error": "invalid_grant",
                                "error_description": "invalid flow state, no valid flow state",
                            },
                        )
                    recovery["used"] = True
                    return self._send_json(200, state.create_session(recovery["user_id"]))

                return self._send_json(400, {"error": "unsupported_grant_type", "error_description": "Unsupported"})

        if endpoint == "recover" and method == "POST":
            if not isinstance(body, dict):
                return self._send_json(400, {"msg": "invalid JSON"})
            email = str(body.get("email") or "").strip().lower()
            redirect_to = str((query.get("redirect_to") or [""])[0] or "").strip() or (state.base_url + "/")
            if not redirect_to.endswith("/"):
                redirect_to += "/"
            challenge = body.get("code_challenge")
            with state.lock:
                user = state.find_user_by_email(email)
                if user:
                    code = "rc_" + secrets.token_urlsafe(18)
                    state.recoveries[code] = {
                        "user_id": user["id"],
                        "used": False,
                        "challenge": str(challenge) if challenge else None,
                    }
                    if challenge:
                        link = f"{redirect_to}?code={urllib.parse.quote(code)}"
                    else:
                        session = state.create_session(user["id"])
                        link = (
                            f"{redirect_to}#access_token={session['access_token']}"
                            f"&refresh_token={session['refresh_token']}&expires_in=3600"
                            "&token_type=bearer&type=recovery"
                        )
                    state.last_recover[email] = {"body": body, "query": query, "link": link}
            # Immer 200 – keine Auskunft darüber, ob die Adresse existiert.
            return self._send_json(200, {})

        if endpoint == "verify" and method == "POST":
            if not isinstance(body, dict):
                return self._send_json(400, {"msg": "invalid JSON"})
            token_hash = str(body.get("token_hash") or "")
            typ = str(body.get("type") or "")
            with state.lock:
                info = state.token_hashes.get(token_hash)
                if not info or info["type"] != typ or info["used"]:
                    return self._send_json(
                        403, {"code": 403, "error_code": "otp_expired", "msg": "Email link is invalid or has expired"}
                    )
                info["used"] = True
                return self._send_json(200, state.create_session(info["user_id"]))

        if endpoint == "user":
            uid, access = self._bearer()
            if not uid:
                return self._send_json(
                    401, {"code": 401, "error_code": "bad_jwt", "msg": "invalid JWT: unable to parse or verify signature"}
                )
            if method == "GET":
                return self._send_json(200, state.raw_user(state.users[uid]))
            if method == "PUT":
                if not isinstance(body, dict):
                    return self._send_json(400, {"msg": "invalid JSON"})
                with state.lock:
                    user = state.users[uid]
                    data = body.get("data")
                    if isinstance(data, dict) and data.get("username"):
                        user["username"] = str(data["username"]).strip()
                    if body.get("password") is not None:
                        new_password = str(body["password"])
                        if new_password == user["password"]:
                            return self._send_json(
                                422,
                                {
                                    "code": 422,
                                    "error_code": "same_password",
                                    "msg": "New password should be different from the old password.",
                                },
                            )
                        if len(new_password) < 8:
                            return self._send_json(
                                422,
                                {"code": 422, "error_code": "weak_password", "msg": "Password should be at least 8 characters."},
                            )
                        user["password"] = new_password
                    return self._send_json(200, state.raw_user(user))
            return self._send_json(405, {"msg": "method not allowed"})

        if endpoint == "logout" and method == "POST":
            uid, access = self._bearer()
            if not uid or not access:
                return self._send_json(401, {"code": 401, "error_code": "bad_jwt", "msg": "invalid JWT"})
            scope = (query.get("scope") or ["global"])[0]
            with state.lock:
                state.logout_scopes.append(scope)
                if scope == "local":
                    state.remove_session(access)
                elif scope == "others":
                    for other in [a for a in state.active_sessions(uid) if a != access]:
                        state.remove_session(other)
                else:
                    for other in state.active_sessions(uid):
                        state.remove_session(other)
            return self._send_json(204, None)

        return self._send_json(404, {"msg": f"unknown auth endpoint {endpoint}"})

    # ------------------------------------------------------------- PostgREST-Mock
    def _handle_rest(self, method: str, table: str, query: dict, body) -> None:
        state = self.state
        if (self.headers.get("apikey") or "") != PUBLISHABLE_KEY:
            return self._send_json(401, {"message": "Invalid API key", "code": "PGRST301"})
        if (self.headers.get("Authorization") or "") == f"Bearer {PUBLISHABLE_KEY}":
            return self._send_json(401, {"message": "Invalid JWT", "code": "PGRST301"})
        uid, _access = self._bearer()
        if not uid:
            return self._send_json(401, {"code": "PGRST301", "message": "JWT expired"})
        if table not in ("collection_items", "wishlist_items"):
            return self._send_json(404, {"code": "42P01", "message": f'relation "public.{table}" does not exist'})
        store = state.collections if table == "collection_items" else state.wishlists
        prefer = self.headers.get("Prefer") or ""
        first = lambda name: (query.get(name) or [None])[0]  # noqa: E731
        eq_value = lambda expr: expr[3:] if isinstance(expr, str) and expr.startswith("eq.") else None  # noqa: E731

        if method == "GET":
            user_filter = eq_value(first("user_id"))
            product_filter = eq_value(first("product_id"))
            columns = [c.strip() for c in (first("select") or "user_id,product_id,added_at,created_at").split(",") if c.strip()]
            with state.lock:
                rows: list[dict] = []
                if user_filter is None or user_filter == uid:
                    for pid, added in store[uid].items():
                        if product_filter is not None and product_filter != pid:
                            continue
                        rows.append({"user_id": uid, "product_id": pid, "added_at": iso(added), "created_at": iso(added), "_ts": added})
                order = first("order") or ""
                if order.startswith("added_at.desc"):
                    rows.sort(key=lambda row: row["product_id"])
                    rows.sort(key=lambda row: row["_ts"], reverse=True)
                total = len(rows)
                limit = first("limit")
                if limit and str(limit).isdigit():
                    rows = rows[: int(limit)]
                payload = [{col: row[col] for col in columns if col in row} for row in rows]
            content_range = f"0-{len(payload) - 1}/{total}" if payload else f"*/{total}"
            return self._send_json(200, payload, {"Content-Range": content_range})

        if method == "POST":
            entries = body if isinstance(body, list) else [body]
            ignore_duplicates = "resolution=ignore-duplicates" in prefer
            inserted: list[dict] = []
            with state.lock:
                for entry in entries:
                    if not isinstance(entry, dict):
                        return self._send_json(400, {"code": "PGRST102", "message": "invalid JSON body"})
                    if str(entry.get("user_id") or "") != uid:
                        return self._send_json(
                            403,
                            {"code": "42501", "message": f'new row violates row-level security policy for table "{table}"'},
                        )
                    pid = entry.get("product_id")
                    if not isinstance(pid, str) or not PRODUCT_ID_RE.fullmatch(pid):
                        return self._send_json(400, {"code": "23514", "message": "new row violates check constraint"})
                    target = store[uid]
                    if pid in target:
                        if ignore_duplicates:
                            continue
                        return self._send_json(409, {"code": "23505", "message": "duplicate key value violates unique constraint"})
                    added = parse_ts(entry["added_at"]) if entry.get("added_at") is not None else time.time()
                    target[pid] = added
                    inserted.append({"user_id": uid, "product_id": pid, "added_at": iso(added), "created_at": iso(added)})
            return self._send_json(201, inserted)

        if method == "DELETE":
            user_filter = eq_value(first("user_id"))
            product_filter = eq_value(first("product_id"))
            deleted: list[dict] = []
            with state.lock:
                if user_filter is not None and user_filter != uid:
                    return self._send_json(200, [], {"Content-Range": "*/0"})
                target = store[uid]
                candidates = [product_filter] if product_filter is not None else list(target.keys())
                for pid in candidates:
                    if pid in target:
                        added = target.pop(pid)
                        deleted.append({"user_id": uid, "product_id": pid, "added_at": iso(added), "created_at": iso(added)})
            content_range = f"0-{len(deleted) - 1}/{len(deleted)}" if deleted else "*/0"
            return self._send_json(200, deleted, {"Content-Range": content_range})

        return self._send_json(405, {"code": "PGRST117", "message": "Unsupported method"})


# ------------------------------------------------------------------ Browser-Helfer


def norm(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def open_page(browser):
    context = browser.new_context(viewport={"width": 1360, "height": 950}, locale="de-DE", bypass_csp=True)
    page = context.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(f"pageerror: {error}"))

    def on_console(message):
        if message.type == "error" and "Failed to load resource" not in message.text:
            errors.append(f"console.error: {message.text}")

    page.on("console", on_console)
    return context, page, errors


def assert_clean(errors: list[str], label: str) -> None:
    if errors:
        raise AssertionError(f"{label}: unerwartete Fehler: {errors}")


def wait_view(page, name: str, timeout: int = 12000) -> None:
    page.wait_for_function("(n) => document.querySelector('#main-content')?.dataset.view === n", arg=name, timeout=timeout)


def wait_authenticated(page, username: str, timeout: int = 10000) -> None:
    page.wait_for_selector("[data-account-user]", timeout=timeout)
    page.wait_for_function(
        "(name) => document.querySelector('[data-account-username]')?.textContent.trim() === name",
        arg=username,
        timeout=timeout,
    )


def wait_guest(page, timeout: int = 10000) -> None:
    page.wait_for_selector("[data-account-guest]", timeout=timeout)


def wait_text(page, selector: str, count: int, timeout: int = 10000) -> None:
    page.wait_for_function(
        "([sel, c]) => document.querySelector(sel)?.textContent.trim() === String(c)",
        arg=[selector, count],
        timeout=timeout,
    )


def wait_owned(page, product_id: str, owned: bool, timeout: int = 10000) -> None:
    page.wait_for_function(
        """([id, owned]) => {
            const btn = document.querySelector(`[data-product-card][data-product-id="${id}"] [data-action="toggle-owned"]`);
            return btn && btn.getAttribute('aria-pressed') === String(owned);
        }""",
        arg=[product_id, owned],
        timeout=timeout,
    )


def wait_wishlisted(page, product_id: str, wishlisted: bool, timeout: int = 10000) -> None:
    page.wait_for_function(
        """([id, wished]) => {
            const btn = document.querySelector(`[data-product-card][data-product-id="${id}"] .wish-button[data-action="toggle-wishlist"]`);
            return btn && btn.getAttribute('aria-pressed') === String(wished);
        }""",
        arg=[product_id, wishlisted],
        timeout=timeout,
    )


def goto_products(page, base: str) -> None:
    page.goto(f"{base}/#/produkte", wait_until="domcontentloaded")
    page.wait_for_selector("[data-product-grid]")
    wait_view(page, "products")


def goto_library(page, base: str) -> None:
    page.goto(f"{base}/#/bibliothek", wait_until="domcontentloaded")
    wait_view(page, "library")


def click_owned(page, product_id: str) -> None:
    page.locator(f'[data-product-card][data-product-id="{product_id}"] [data-action="toggle-owned"]').click()


def click_wish(page, product_id: str) -> None:
    page.locator(f'[data-product-card][data-product-id="{product_id}"] .wish-button[data-action="toggle-wishlist"]').click()


def stored_session(page) -> dict | None:
    raw = page.evaluate("(key) => localStorage.getItem(key)", SESSION_KEY)
    return json.loads(raw) if raw else None


def stored_pkce(page):
    raw = page.evaluate("(key) => localStorage.getItem(key)", PKCE_KEY)
    return json.loads(raw) if raw else None


def submit_login(page, email: str, password: str) -> None:
    page.wait_for_selector('[data-auth-form="login"]')
    page.fill("#login-email", email)
    page.fill("#login-password", password)
    page.locator('[data-auth-form="login"] [data-submit]').click()


def logout_via_menu(page) -> None:
    page.locator("[data-account-toggle]").click()
    page.wait_for_selector("[data-account-menu]:not([hidden])")
    page.locator('[data-action="account-logout"]').click()
    page.wait_for_selector("[data-account-guest]")


def new_identity(tag: str) -> dict:
    suffix = uuid.uuid4().hex[:6]
    return {
        "username": f"Test {suffix}",
        "email": f"supa-{tag}-{suffix}@example.com",
        "password": "Geheim1234",
    }


# ------------------------------------------------------------------ Prüfgruppen


def check_config_and_module_guards(page, base: str) -> None:
    result = page.evaluate(
        """async () => {
            const cfg = await import('/assets/js/supabase-config.js');
            const client = await import('/assets/js/services/supabase-client.js');
            const out = {};
            out.placeholder = cfg.resolveSupabaseBrowserConfig({
                url: 'https://DEIN-PROJEKT.supabase.co',
                publishableKey: 'DEIN_PUBLISHABLE_KEY',
            });
            out.secret = cfg.resolveSupabaseBrowserConfig({
                url: 'https://demo.supabase.co',
                publishableKey: 'sb_secret_' + 'Ab3dEf6hIj9kLm2nOp5qRs8tUv1wXy4z',
            });
            out.badUrl = cfg.resolveSupabaseBrowserConfig({
                url: 'https://demo.supabase.co/rest/v1',
                publishableKey: 'sb_publishable_' + 'Ab3dEf6hIj9kLm2nOp5qRs8tUv1wXy4z',
            });
            const part = (obj) => btoa(JSON.stringify(obj)).replace(/=+$/, '').replace(/\\+/g, '-').replace(/\\//g, '_');
            const header = part({ alg: 'HS256', typ: 'JWT' });
            out.anonJwt = cfg.classifySupabaseKey(header + '.' + part({ role: 'anon' }) + '.sig');
            out.serviceJwt = cfg.classifySupabaseKey(header + '.' + part({ role: 'service_role' }) + '.sig');
            try {
                client.createSupabaseApiClient({ url: location.origin, publishableKey: 'sb_secret_' + 'y'.repeat(24) });
                out.clientRejectsSecret = false;
            } catch (error) {
                out.clientRejectsSecret = true;
            }
            try {
                client.createSupabaseApiClient({ url: location.origin, publishableKey: 'sb_publishable_' + 'y'.repeat(24) });
                out.clientAcceptsPublishable = true;
            } catch (error) {
                out.clientAcceptsPublishable = false;
            }
            return out;
        }"""
    )
    assert result["placeholder"]["mode"] == "local" and result["placeholder"]["problem"] == "", result["placeholder"]
    assert result["secret"]["mode"] == "local" and result["secret"]["problem"] == "secret_key", result["secret"]
    assert result["badUrl"]["problem"] == "invalid_url", result["badUrl"]
    assert result["anonJwt"] == "publishable" and result["serviceJwt"] == "secret", result
    assert result["clientRejectsSecret"] is True and result["clientAcceptsPublishable"] is True, result
    assert stored_session(page) is None
    print("PASS  Konfigurationsschutz: Platzhalter, Secret-Key-Ablehnung, anon/service_role-Erkennung")


def run_checks(browser, base: str, state: MockState) -> None:
    first_id = PRODUCTS[0]["id"]
    second_id = PRODUCTS[1]["id"]
    third_id = PRODUCTS[2]["id"]

    # ---------------------------------------------------------------- 1. Start/Modul
    context, page, errors = open_page(browser)
    page.goto(f"{base}/", wait_until="domcontentloaded")
    page.wait_for_selector("#hero-title")
    wait_view(page, "home")
    wait_guest(page)
    check_config_and_module_guards(page, base)
    assert not [r for r in state.requests if r["path"].startswith("/api")], "App darf im Supabase-Modus kein /api aufrufen"
    assert state.requests_for("GET", "/api/auth/me") == []

    # ---------------------------------------------------------------- 2. Registrierung + Bestätigung
    identity = new_identity("eins")
    email, password, username = identity["email"], identity["password"], identity["username"]
    page.goto(f"{base}/#/registrieren", wait_until="domcontentloaded")
    wait_view(page, "register")
    page.wait_for_selector('[data-auth-form="register"]')

    # Clientseitige Validierung (kein Request an Supabase)
    page.fill("#register-username", username)
    page.fill("#register-email", email)
    page.fill("#register-password", "kurz1")
    page.fill("#register-password-confirm", "anders1")
    page.locator('[data-auth-form="register"] [data-submit]').click()
    page.wait_for_function(
        "() => { const e = document.querySelector('[data-field-error=\"passwordConfirm\"]'); return e && !e.hidden && e.textContent.includes('stimmen nicht'); }"
    )
    page.fill("#register-password-confirm", "kurz1")
    page.locator('[data-auth-form="register"] [data-submit]').click()
    page.wait_for_function(
        "() => { const e = document.querySelector('[data-field-error=\"password\"]'); return e && !e.hidden && e.textContent.includes('mindestens 8'); }"
    )
    assert state.requests_for("POST", "/auth/v1/signup") == [], "Ungültige Eingaben dürfen nicht an Supabase gehen"
    page.fill("#register-password", password)
    page.fill("#register-password-confirm", password)
    page.locator('[data-auth-form="register"] [data-submit]').click()
    page.wait_for_selector("[data-auth-result]")
    pending_text = norm(page.locator("[data-auth-result]").inner_text())
    assert "bestätige deine E-Mail-Adresse" in pending_text and email in pending_text, pending_text
    assert stored_session(page) is None, "Ohne bestätigte E-Mail darf keine Sitzung entstehen"
    signup_body = state.requests_for("POST", "/auth/v1/signup")[-1]["body"]
    assert signup_body["data"]["username"] == username and signup_body["email"] == email, signup_body
    user = state.find_user_by_email(email)
    assert user and not user["confirmed"], user

    # Anmeldung vor Bestätigung -> Hinweis
    page.goto(f"{base}/#/anmelden", wait_until="domcontentloaded")
    submit_login(page, email, password)
    page.wait_for_function(
        "() => { const e = document.querySelector('[data-auth-form=\"login\"] [data-form-alert]'); return e && !e.hidden && e.textContent.trim().length > 0; }"
    )
    alert = norm(page.locator('[data-auth-form="login"] [data-form-alert]').inner_text())
    assert "bestätige zuerst deine E-Mail-Adresse" in alert, alert

    # Bestätigen (simuliert Klick auf den Bestätigungslink) und anmelden
    state.confirm_user(email)
    page.locator('[data-auth-form="login"] [data-submit]').click()
    wait_view(page, "library")
    wait_authenticated(page, username)
    wait_text(page, "[data-library-count]", 0)
    session = stored_session(page)
    assert session and session["user"]["username"] == username and session["user"]["email"] == email, session
    assert session["access_token"] in state.sessions
    print("PASS  Registrierung mit E-Mail-Bestätigung, Validierung, Login")

    # ---------------------------------------------------------------- 3. Sammlung & Wunschliste über die UI
    goto_products(page, base)
    wait_authenticated(page, username)
    click_owned(page, first_id)
    wait_owned(page, first_id, True)
    wait_text(page, "[data-library-count]", 1)
    assert first_id in state.collections[user["id"]], state.collections[user["id"]]
    add_request = [r for r in state.requests_for("POST", "/rest/v1/collection_items")][-1]
    assert add_request["query"].get("on_conflict") == ["user_id,product_id"], add_request
    assert "resolution=ignore-duplicates" in add_request["headers"].get("prefer", ""), add_request["headers"]
    assert add_request["body"]["user_id"] == user["id"], add_request["body"]
    assert add_request["headers"].get("authorization") == f"Bearer {session['access_token']}", add_request["headers"]
    assert add_request["headers"].get("apikey") == PUBLISHABLE_KEY

    # Entfernen + Rückgängig
    click_owned(page, first_id)
    wait_owned(page, first_id, False)
    wait_text(page, "[data-library-count]", 0)
    assert first_id not in state.collections[user["id"]]
    page.wait_for_function(
        "() => { const t = document.querySelector('.toast'); return t && t.textContent.includes('wurde aus deiner Sammlung entfernt'); }"
    )
    page.locator(".toast .toast__action").click()
    wait_owned(page, first_id, True)
    wait_text(page, "[data-library-count]", 1)
    assert first_id in state.collections[user["id"]]

    # Wunschliste
    click_wish(page, second_id)
    wait_wishlisted(page, second_id, True)
    wait_text(page, "[data-wishlist-count]", 1)
    assert second_id in state.wishlists[user["id"]] and first_id not in state.wishlists[user["id"]]
    page.goto(f"{base}/#/wunschliste", wait_until="domcontentloaded")
    wait_view(page, "wishlist")
    page.wait_for_selector("[data-product-grid]")
    wishlist_ids = page.locator("[data-product-card]").evaluate_all("els => els.map(el => el.dataset.productId)")
    assert wishlist_ids == [second_id], wishlist_ids
    goto_library(page, base)
    page.wait_for_selector("[data-product-grid]")
    library_ids = page.locator("[data-product-card]").evaluate_all("els => els.map(el => el.dataset.productId)")
    assert library_ids == [first_id], library_ids
    print("PASS  Sammlung/Wunschliste über PostgREST: Hinzufügen, Entfernen, Rückgängig, getrennte Tabellen")

    # ---------------------------------------------------------------- 4. Neuladen + Token-Refresh
    page.reload(wait_until="domcontentloaded")
    wait_view(page, "library")
    wait_authenticated(page, username)
    wait_text(page, "[data-library-count]", 1)
    old_access = stored_session(page)["access_token"]

    expired = state.expire_access_tokens(user["id"])
    assert expired >= 1
    goto_products(page, base)
    wait_authenticated(page, username)
    wait_text(page, "[data-library-count]", 1)
    click_owned(page, second_id)
    wait_owned(page, second_id, True)
    wait_text(page, "[data-library-count]", 2)
    refreshed = stored_session(page)
    assert refreshed["access_token"] != old_access and refreshed["access_token"] in state.sessions, "Access-Token nicht erneuert"
    assert any(
        r["query"].get("grant_type") == ["refresh_token"] for r in state.requests_for("POST", "/auth/v1/token")
    ), "Kein Refresh-Aufruf erfolgt"
    assert second_id in state.collections[user["id"]]
    print("PASS  Persistenz über Neuladen und automatischer Token-Refresh bei abgelaufenem Access-Token")

    # ---------------------------------------------------------------- 5. Tab-Sync
    page2 = context.new_page()
    errors2: list[str] = []
    page2.on("pageerror", lambda error: errors2.append(f"pageerror: {error}"))
    page2.on(
        "console",
        lambda m: errors2.append(f"console.error: {m.text}")
        if m.type == "error" and "Failed to load resource" not in m.text
        else None,
    )
    goto_library(page2, base)
    wait_authenticated(page2, username)
    wait_text(page2, "[data-library-count]", 2)

    # Tab 2 fügt ein Wunschlisten-Produkt hinzu -> Tab 1 gleicht per BroadcastChannel ab.
    goto_products(page2, base)
    click_wish(page2, third_id)
    wait_wishlisted(page2, third_id, True)
    wait_text(page2, "[data-wishlist-count]", 2)
    page.wait_for_function(
        "() => document.querySelector('[data-wishlist-count]')?.textContent.trim() === '2'", timeout=10000
    )
    assert third_id in state.wishlists[user["id"]]

    # Tab 2 meldet sich ab -> Tab 1 folgt über das storage-Event.
    page2.locator("[data-account-toggle]").click()
    page2.wait_for_selector("[data-account-menu]:not([hidden])")
    page2.locator('[data-action="account-logout"]').click()
    page2.wait_for_selector("[data-account-guest]")
    page.wait_for_selector("[data-account-guest]", timeout=10000)
    wait_text(page, "[data-library-count]", 0)
    wait_text(page, "[data-wishlist-count]", 0)
    assert stored_session(page) is None and stored_session(page2) is None
    assert state.active_sessions(user["id"]) == [] or all(
        tok not in state.sessions for tok in [stored_session(page2)]
    )
    assert_clean(errors2, "Tab 2")
    page2.close()
    print("PASS  Tab-Sync: BroadcastChannel für Wunschliste, storage-Event für Abmeldung")

    # ---------------------------------------------------------------- 6. Anmelden, Konto, Passwort ändern
    page.goto(f"{base}/#/anmelden", wait_until="domcontentloaded")
    submit_login(page, email, password)
    wait_view(page, "library")
    wait_authenticated(page, username)
    wait_text(page, "[data-library-count]", 2)

    page.goto(f"{base}/#/konto", wait_until="domcontentloaded")
    wait_view(page, "account")
    page.wait_for_selector("#account-title")
    assert norm(page.locator("#account-title").inner_text()) == "Kontoeinstellungen"
    assert email in norm(page.locator(".account-head").inner_text())
    new_username = f"Neu {uuid.uuid4().hex[:4]}"
    page.fill("#account-username", new_username)
    page.locator('[data-account-form="profile"] [data-submit]').click()
    page.wait_for_function(
        "(name) => document.querySelector('[data-account-name]')?.textContent.trim() === name", arg=new_username
    )
    wait_authenticated(page, new_username)
    page.wait_for_function(
        "() => { const e = document.querySelector('[data-account-form=\"profile\"] [data-form-success]'); return e && !e.hidden && e.textContent.trim().length > 0; }"
    )
    assert state.users[user["id"]]["username"] == new_username
    updated_request = state.requests_for("PUT", "/auth/v1/user")[-1]
    assert updated_request["body"]["data"]["username"] == new_username, updated_request

    # Falsches aktuelles Passwort
    page.fill("#account-current-password", "FalschPass999")
    page.fill("#account-new-password", "NeuesPass123")
    page.fill("#account-new-password-confirm", "NeuesPass123")
    page.locator('[data-account-form="password"] [data-submit]').click()
    page.wait_for_function(
        "() => { const e = document.querySelector('[data-field-error=\"currentPassword\"]'); return e && !e.hidden && e.textContent.trim().length > 0; }"
    )
    assert "nicht korrekt" in page.locator('[data-field-error="currentPassword"]').inner_text()

    # Zweite Sitzung (anderes Gerät) anlegen: muss nach Passwortänderung beendet sein.
    other_device = state.create_session(user["id"])
    current_before = stored_session(page)["access_token"]
    page.fill("#account-current-password", password)
    page.locator('[data-account-form="password"] [data-submit]').click()
    page.wait_for_function(
        "() => { const e = document.querySelector('[data-account-form=\"password\"] [data-form-success]'); return e && !e.hidden && e.textContent.trim().length > 0; }"
    )
    new_password = "NeuesPass123"
    assert other_device["access_token"] not in state.sessions, "Andere Sitzung wurde nicht beendet"
    assert current_before not in state.sessions, "Alte Sitzung dieses Geräts sollte durch die Re-Authentifizierung ersetzt sein"
    assert "others" in state.logout_scopes, state.logout_scopes
    current_session = stored_session(page)
    assert current_session["access_token"] in state.sessions, "Dieses Gerät muss angemeldet bleiben"
    assert state.users[user["id"]]["password"] == new_password
    page.reload(wait_until="domcontentloaded")
    wait_view(page, "account")
    wait_authenticated(page, new_username)
    print("PASS  Konto: Benutzername ändern, Passwort ändern mit Re-Authentifizierung und Sitzungs-Revoke")

    # ---------------------------------------------------------------- 7. Abmelden + Loginprüfung
    logout_via_menu(page)
    wait_guest(page)
    assert stored_session(page) is None
    page.goto(f"{base}/#/anmelden", wait_until="domcontentloaded")
    submit_login(page, email, password)
    page.wait_for_function(
        "() => { const e = document.querySelector('[data-auth-form=\"login\"] [data-form-alert]'); return e && !e.hidden && e.textContent.trim().length > 0; }"
    )
    assert "nicht korrekt" in page.locator('[data-auth-form="login"] [data-form-alert]').inner_text()
    page.fill("#login-password", new_password)
    page.locator('[data-auth-form="login"] [data-submit]').click()
    wait_view(page, "library")
    wait_authenticated(page, new_username)
    wait_text(page, "[data-library-count]", 2)
    wait_text(page, "[data-wishlist-count]", 2)
    print("PASS  Abmelden und Anmeldung mit neuem Passwort")

    # ---------------------------------------------------------------- 8. Passwort vergessen + PKCE-Reset
    logout_via_menu(page)
    page.goto(f"{base}/#/passwort-vergessen", wait_until="domcontentloaded")
    wait_view(page, "forgotPassword")
    page.fill("#forgot-email", email)
    page.locator('[data-auth-form="forgot"] [data-submit]').click()
    page.wait_for_selector("[data-auth-result]")
    assert "Prüfe deine E-Mail-Adresse" in norm(page.locator("[data-auth-result]").inner_text())
    recover = state.last_recover.get(email)
    assert recover, "Kein Recovery-Link erzeugt"
    assert recover["body"].get("code_challenge") and recover["body"].get("code_challenge_method") == "s256", recover["body"]
    assert recover["query"].get("redirect_to") == [f"{base}/"], recover["query"]
    assert stored_pkce(page) and stored_pkce(page)["intent"] == "recovery"
    assert "?code=" in recover["link"], recover["link"]

    page.goto(recover["link"], wait_until="domcontentloaded")
    wait_view(page, "resetPassword")
    page.wait_for_selector('[data-auth-form="reset"]')
    assert page.url.endswith("#/passwort-zuruecksetzen"), page.url
    assert "code=" not in page.url, page.url
    recovery_session = stored_session(page)
    assert recovery_session and recovery_session.get("recovery") is True, recovery_session
    assert stored_pkce(page) is None, "PKCE-Verifier muss nach dem Einlösen gelöscht sein"

    # Passwort-Validierung + unterschiedliche Passwörter
    page.fill("#reset-password", "kurz")
    page.fill("#reset-password-confirm", "anders")
    page.locator('[data-auth-form="reset"] [data-submit]').click()
    page.wait_for_function(
        "() => { const e = document.querySelector('[data-field-error=\"passwordConfirm\"]'); return e && !e.hidden && e.textContent.includes('stimmen nicht'); }"
    )
    reset_password = "ResetPass1234"
    page.fill("#reset-password", reset_password)
    page.fill("#reset-password-confirm", reset_password)
    page.locator('[data-auth-form="reset"] [data-submit]').click()
    page.wait_for_selector("#reset-success-title")
    assert norm(page.locator("#reset-success-title").inner_text()) == "Passwort geändert"
    assert stored_session(page) is None, "Nach Passwort-Reset darf lokal keine Sitzung bleiben"
    assert state.active_sessions(user["id"]) == [], "Global-Logout muss alle Sitzungen beenden"
    assert "global" in state.logout_scopes
    assert state.users[user["id"]]["password"] == reset_password
    assert_clean(errors, "Hauptkontext")
    print("PASS  Passwort-Reset per PKCE-Code-Link inkl. globalem Logout")

    # ---------------------------------------------------------------- 9. Ungültige/abgelaufene Links
    page.goto(f"{base}/?code=ungueltig-code", wait_until="domcontentloaded")
    page.wait_for_selector("#reset-invalid-title")
    assert "ungültig" in norm(page.locator("#reset-invalid-title").inner_text()).lower()
    assert page.url.endswith("#/passwort-zuruecksetzen") and "code=" not in page.url, page.url

    page.goto(
        f"{base}/?error=access_denied&error_code=otp_expired&error_description=Email+link+is+invalid+or+has+expired",
        wait_until="domcontentloaded",
    )
    page.wait_for_selector("#reset-invalid-title")
    assert "error=" not in page.url and page.url.endswith("#/passwort-zuruecksetzen"), page.url
    print("PASS  Ungültige und abgelaufene Recovery-Links zeigen die Fehlermeldung")

    # ---------------------------------------------------------------- 10. Implicit-Fragment + Abbruch
    page.goto(f"{base}/#/anmelden", wait_until="domcontentloaded")
    submit_login(page, email, reset_password)
    wait_view(page, "library")
    wait_authenticated(page, new_username)
    logout_via_menu(page)

    implicit = state.create_session(user["id"])
    fragment_url = (
        f"{base}/#access_token={implicit['access_token']}&refresh_token={implicit['refresh_token']}"
        "&expires_in=3600&token_type=bearer&type=recovery"
    )
    page.goto("about:blank")
    page.goto(fragment_url, wait_until="domcontentloaded")
    wait_view(page, "resetPassword")
    page.wait_for_selector('[data-auth-form="reset"]')
    assert stored_session(page)["recovery"] is True
    # "Zurück zur Anmeldung": Recovery-Sitzung wird verworfen, kein Redirect in die Bibliothek.
    page.locator('[data-auth-form="reset"] ~ .auth-card__switch a, .auth-card__switch a').first.click()
    wait_view(page, "login")
    page.wait_for_selector('[data-auth-form="login"]')
    wait_guest(page)
    assert stored_session(page) is None, "Recovery-Sitzung muss beim Abbruch verworfen werden"
    assert implicit["access_token"] not in state.sessions
    print("PASS  Implicit-Fragment-Link und Abbruch der Recovery-Sitzung")

    # ---------------------------------------------------------------- 11. token_hash-Link
    token_hash = "th_" + secrets.token_urlsafe(16)
    state.token_hashes[token_hash] = {"user_id": user["id"], "type": "recovery", "used": False}
    page.goto(f"{base}/?token_hash={token_hash}&type=recovery", wait_until="domcontentloaded")
    wait_view(page, "resetPassword")
    page.wait_for_selector('[data-auth-form="reset"]')
    assert page.url.endswith("#/passwort-zuruecksetzen")
    assert stored_session(page)["recovery"] is True
    # Zweite Verwendung desselben Links muss scheitern.
    logout_via_menu_reset = page.goto(f"{base}/?token_hash={token_hash}&type=recovery", wait_until="domcontentloaded")
    assert logout_via_menu_reset is not None
    page.wait_for_selector("#reset-invalid-title")
    print("PASS  token_hash-Link (verify) inkl. Einmal-Verwendung")

    # ------------------------------------------------------------------ 12. Zweites Konto, sofortige Anmeldung, Isolation
    state.confirm_email = False
    context2, page_b, errors_b = open_page(browser)
    identity_b = new_identity("zwei")
    page_b.goto(f"{base}/#/registrieren", wait_until="domcontentloaded")
    page_b.wait_for_selector('[data-auth-form="register"]')
    page_b.fill("#register-username", identity_b["username"])
    page_b.fill("#register-email", identity_b["email"])
    page_b.fill("#register-password", identity_b["password"])
    page_b.fill("#register-password-confirm", identity_b["password"])
    page_b.locator('[data-auth-form="register"] [data-submit]').click()
    wait_view(page_b, "library")
    wait_authenticated(page_b, identity_b["username"])
    wait_text(page_b, "[data-library-count]", 0)
    wait_text(page_b, "[data-wishlist-count]", 0)
    user_b = state.find_user_by_email(identity_b["email"])
    assert user_b and user_b["confirmed"]

    goto_products(page_b, base)
    click_owned(page_b, first_id)
    wait_owned(page_b, first_id, True)
    wait_text(page_b, "[data-library-count]", 1)
    # Konto 1 ist unberührt (2 eigene Produkte) und Konto 2 sieht nur sein eigenes.
    assert sorted(state.collections[user["id"]].keys()) == sorted([first_id, second_id])
    assert list(state.collections[user_b["id"]].keys()) == [first_id]
    goto_library(page_b, base)
    page_b.wait_for_selector("[data-product-grid]")
    ids_b = page_b.locator("[data-product-card]").evaluate_all("els => els.map(el => el.dataset.productId)")
    assert ids_b == [first_id], ids_b

    # RLS-Gegenprobe direkt gegen den Mock: fremde user_id wird abgelehnt bzw. liefert nichts.
    def raw_rest(method: str, path: str, token: str, payload=None, prefer: str = ""):
        import urllib.error
        import urllib.request

        headers = {
            "apikey": PUBLISHABLE_KEY,
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        }
        data = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(payload).encode("utf-8")
        if prefer:
            headers["Prefer"] = prefer
        request = urllib.request.Request(f"{base}{path}", data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                body = response.read().decode("utf-8")
                return response.status, (json.loads(body) if body else None)
        except urllib.error.HTTPError as error:
            body = error.read().decode("utf-8")
            return error.code, (json.loads(body) if body else None)

    token_b = stored_session(page_b)["access_token"]
    status, rows = raw_rest(
        "GET", f"/rest/v1/collection_items?select=product_id&user_id=eq.{user['id']}", token_b
    )
    assert status == 200 and rows == [], (status, rows)
    status, rows = raw_rest(
        "POST",
        "/rest/v1/collection_items?on_conflict=user_id,product_id",
        token_b,
        payload={"user_id": user["id"], "product_id": third_id},
        prefer="resolution=ignore-duplicates,return=representation",
    )
    assert status == 403 and rows and rows.get("code") == "42501", (status, rows)
    assert_clean(errors_b, "Kontext 2")
    print("PASS  Zweites Konto mit Sofort-Login, Datenisolation und RLS-Gegenprobe")
    context2.close()

    # ---------------------------------------------------------------- 13. Kein /api-Zugriff, Fehlerfreiheit
    api_calls = [r for r in state.requests if r["path"].startswith("/api")]
    assert not api_calls, f"Unerwartete /api-Aufrufe im Supabase-Modus: {api_calls[:3]}"
    context.close()


# ------------------------------------------------------------------ Hauptprogramm


def find_browser() -> str | None:
    for candidate in CHROME_CANDIDATES:
        if candidate and Path(candidate).is_file():
            return candidate
    return None


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass
    parser = argparse.ArgumentParser(description="Browser-Prüfung des Supabase-Direktmodus (Mock)")
    parser.add_argument("--headed", action="store_true", help="Browser sichtbar starten")
    args = parser.parse_args(argv)

    state = MockState()
    server = ThreadingHTTPServer(("127.0.0.1", 0), MockHandler)
    server.daemon_threads = True
    server.state = state  # type: ignore[attr-defined]
    base = f"http://127.0.0.1:{server.server_address[1]}"
    state.base_url = base
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    print(f"Mock-Supabase läuft auf {base}")

    executable = find_browser()
    failures = 0
    started = time.time()
    try:
        with sync_playwright() as playwright:
            launch_kwargs = {"headless": not args.headed}
            if executable:
                launch_kwargs["executable_path"] = executable
                launch_kwargs["args"] = ["--disable-gpu"]
                print(f"Browser: {executable}")
            else:
                launch_kwargs["channel"] = "chrome"
                print("Browser: Playwright/Chrome (Standard)")
            browser = playwright.chromium.launch(**launch_kwargs)
            try:
                run_checks(browser, base, state)
            except (AssertionError, PlaywrightError) as error:
                failures += 1
                print(f"FAIL  {error}", file=sys.stderr)
                frames = [f for f in traceback.extract_tb(error.__traceback__) if Path(f.filename).name == "supabase_browser_check.py"]
                for frame in frames[-4:]:
                    print(f"      {Path(frame.filename).name}:{frame.lineno} in {frame.name}: {frame.line}", file=sys.stderr)
            finally:
                browser.close()
    finally:
        server.shutdown()
        server.server_close()

    duration = time.time() - started
    if failures:
        print(f"\nSupabase-Browser-Prüfung fehlgeschlagen ({duration:.1f} s).", file=sys.stderr)
        return 1
    print(f"\nSupabase-Browser-Prüfung vollständig bestanden ({duration:.1f} s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
