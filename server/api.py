"""REST-API der KKNEKKI-Produktbibliothek (JSON, Session-Cookie + CSRF)."""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from http.cookies import CookieError, SimpleCookie
from typing import Any, Callable
from urllib.parse import unquote

from .auth import AuthService
from .collection import CollectionService
from .config import Config
from .db import Database
from .errors import ApiError
from .mailer import Mailer
from .rate_limit import RateLimiter
from .security import iso_now
from .wishlist import WishlistService

logger = logging.getLogger("kknekki.api")

MAX_BODY_BYTES = 512 * 1024
COOKIE_BASE = "kknekki_session"
COOKIE_HOST_PREFIX = "__Host-kknekki_session"


@dataclass
class ApiRequest:
    method: str
    path: str
    headers: dict[str, str] = field(default_factory=dict)
    body: bytes = b""
    client_ip: str = "127.0.0.1"
    scheme: str = "http"


@dataclass
class ApiResponse:
    status: int
    body: dict[str, Any] | None = None
    headers: dict[str, str] = field(default_factory=dict)
    cookies: list[str] = field(default_factory=list)


class ApiApp:
    def __init__(self, config: Config, db: Database | None = None) -> None:
        self.config = config
        self.db = db or Database(config.database_path)
        self.db.initialize()
        self.limiter = RateLimiter(disabled=config.rate_limit_disabled)
        self.mailer = Mailer(config)
        self.auth = AuthService(self.db, config, self.mailer, self.limiter)
        self.collection = CollectionService(self.db, config)
        self.wishlist = WishlistService(self.db, config)

        self._routes: list[tuple[str, re.Pattern[str], Callable[..., ApiResponse]]] = [
            ("GET", re.compile(r"^/api/health$"), self._health),
            ("GET", re.compile(r"^/api/auth/me$"), self._auth_me),
            ("POST", re.compile(r"^/api/auth/register$"), self._auth_register),
            ("POST", re.compile(r"^/api/auth/login$"), self._auth_login),
            ("POST", re.compile(r"^/api/auth/logout$"), self._auth_logout),
            ("POST", re.compile(r"^/api/auth/forgot-password$"), self._auth_forgot_password),
            ("POST", re.compile(r"^/api/auth/reset-password$"), self._auth_reset_password),
            ("POST", re.compile(r"^/api/auth/change-password$"), self._auth_change_password),
            ("PATCH", re.compile(r"^/api/account$"), self._account_update),
            ("GET", re.compile(r"^/api/collection$"), self._collection_list),
            ("POST", re.compile(r"^/api/collection/items$"), self._collection_add),
            ("DELETE", re.compile(r"^/api/collection/items/(?P<product_id>[^/]+)$"), self._collection_remove),
            ("POST", re.compile(r"^/api/collection/import$"), self._collection_import),
            ("GET", re.compile(r"^/api/wishlist$"), self._wishlist_list),
            ("POST", re.compile(r"^/api/wishlist/items$"), self._wishlist_add),
            ("DELETE", re.compile(r"^/api/wishlist/items/(?P<product_id>[^/]+)$"), self._wishlist_remove),
        ]

    # ------------------------------------------------------------- Entry point
    def handle(self, request: ApiRequest) -> ApiResponse:
        try:
            response = self._dispatch(request)
        except ApiError as error:
            response = ApiResponse(status=error.status, body=error.to_payload(), headers=dict(error.headers))
        except Exception:  # noqa: BLE001 - nie Stacktraces an den Client geben
            logger.exception("Unerwarteter Fehler bei %s %s", request.method, request.path)
            response = ApiResponse(
                status=500,
                body={
                    "error": {
                        "code": "internal_error",
                        "message": "Es ist ein unerwarteter Serverfehler aufgetreten. Bitte versuche es erneut.",
                    }
                },
            )
        response.headers.setdefault("Cache-Control", "no-store")
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        return response

    def _dispatch(self, request: ApiRequest) -> ApiResponse:
        method = (request.method or "GET").upper()
        raw_path = request.path or "/"
        path = raw_path.rstrip("/") or "/"
        context = self._context(request)

        allowed_methods: list[str] = []
        for route_method, pattern, handler in self._routes:
            match = pattern.match(path)
            if not match:
                continue
            if route_method == method:
                return handler(request, match, context)
            allowed_methods.append(route_method)

        if allowed_methods:
            raise ApiError(
                405,
                "method_not_allowed",
                "Diese Aktion ist für diese Adresse nicht erlaubt.",
                headers={"Allow": ", ".join(dict.fromkeys(allowed_methods))},
            )
        raise ApiError(404, "not_found", "Diese API-Adresse existiert nicht.")

    # ----------------------------------------------------------------- Helpers
    def _context(self, request: ApiRequest) -> dict[str, Any]:
        headers = {str(k).lower(): str(v) for k, v in (request.headers or {}).items()}
        ip = request.client_ip or "127.0.0.1"
        scheme = request.scheme or "http"
        if self.config.trust_proxy:
            forwarded_for = headers.get("x-forwarded-for", "").split(",")[0].strip()
            if forwarded_for:
                ip = forwarded_for[:64]
            forwarded_proto = headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
            if forwarded_proto in {"http", "https"}:
                scheme = forwarded_proto
        cookies: dict[str, str] = {}
        raw_cookie = headers.get("cookie")
        if raw_cookie:
            jar = SimpleCookie()
            try:
                jar.load(raw_cookie)
            except CookieError:
                jar = SimpleCookie()
            for name, morsel in jar.items():
                cookies[name] = morsel.value
        return {"headers": headers, "ip": ip, "scheme": scheme, "cookies": cookies}

    def _is_secure(self, context: dict[str, Any]) -> bool:
        if self.config.cookie_secure is not None:
            return self.config.cookie_secure
        return context["scheme"] == "https" or self.config.base_url.lower().startswith("https://")

    def _cookie_name(self, context: dict[str, Any]) -> str:
        return COOKIE_HOST_PREFIX if self._is_secure(context) else COOKIE_BASE

    def _session_cookie(self, token: str, max_age: int, context: dict[str, Any]) -> str:
        parts = [
            f"{self._cookie_name(context)}={token}",
            "Path=/",
            "HttpOnly",
            "SameSite=Lax",
            f"Max-Age={int(max_age)}",
        ]
        if self._is_secure(context):
            parts.append("Secure")
        return "; ".join(parts)

    def _clear_cookie(self, context: dict[str, Any]) -> str:
        parts = [
            f"{self._cookie_name(context)}=",
            "Path=/",
            "HttpOnly",
            "SameSite=Lax",
            "Max-Age=0",
            "Expires=Thu, 01 Jan 1970 00:00:00 GMT",
        ]
        if self._is_secure(context):
            parts.append("Secure")
        return "; ".join(parts)

    def _session_token(self, context: dict[str, Any]) -> str | None:
        return context["cookies"].get(self._cookie_name(context))

    def _current_session(self, context: dict[str, Any], *, required: bool = False) -> dict[str, Any] | None:
        token = self._session_token(context)
        session = self.auth.authenticate(token) if token else None
        if required and session is None:
            raise ApiError(401, "authentication_required", "Bitte melde dich an, um diese Aktion auszuführen.")
        return session

    def _require_session(self, context: dict[str, Any], *, csrf: bool = False) -> dict[str, Any]:
        session = self._current_session(context, required=True)
        assert session is not None
        if csrf:
            self.auth.verify_csrf(session, context["headers"].get("x-csrf-token"))
        return session

    def _json_body(self, request: ApiRequest, context: dict[str, Any]) -> dict[str, Any]:
        if len(request.body) > MAX_BODY_BYTES:
            raise ApiError(413, "payload_too_large", "Die Anfrage ist zu groß.")
        if not request.body:
            return {}
        content_type = context["headers"].get("content-type", "").split(";", 1)[0].strip().lower()
        if content_type != "application/json":
            raise ApiError(415, "unsupported_media_type", "Anfragen müssen als JSON gesendet werden.")
        try:
            decoded = request.body.decode("utf-8")
            parsed = json.loads(decoded)
        except (UnicodeDecodeError, ValueError):
            raise ApiError(400, "invalid_json", "Die Anfrage enthält ungültiges JSON.") from None
        if not isinstance(parsed, dict):
            raise ApiError(400, "invalid_json", "Die Anfrage muss ein JSON-Objekt enthalten.")
        return parsed

    @staticmethod
    def _user_agent(context: dict[str, Any]) -> str:
        return context["headers"].get("user-agent", "")[:300]

    # --------------------------------------------------------------- API-Routen
    def _health(self, request: ApiRequest, match: re.Match[str], context: dict[str, Any]) -> ApiResponse:
        return ApiResponse(200, {"status": "ok", "time": iso_now()})

    def _auth_me(self, request: ApiRequest, match: re.Match[str], context: dict[str, Any]) -> ApiResponse:
        session = self._current_session(context)
        if session is None:
            return ApiResponse(200, {"user": None})
        return ApiResponse(
            200,
            {"user": session["user"], "csrfToken": session["csrfToken"], "expiresAt": session["expiresAt"]},
        )

    def _auth_register(self, request: ApiRequest, match: re.Match[str], context: dict[str, Any]) -> ApiResponse:
        body = self._json_body(request, context)
        result = self.auth.register(
            body.get("username"),
            body.get("email"),
            body.get("password"),
            context["ip"],
            self._user_agent(context),
        )
        cookie = self._session_cookie(result["sessionToken"], result["expiresIn"], context)
        return ApiResponse(201, {"user": result["user"], "csrfToken": result["csrfToken"]}, cookies=[cookie])

    def _auth_login(self, request: ApiRequest, match: re.Match[str], context: dict[str, Any]) -> ApiResponse:
        body = self._json_body(request, context)
        result = self.auth.login(body.get("email"), body.get("password"), context["ip"], self._user_agent(context))
        cookie = self._session_cookie(result["sessionToken"], result["expiresIn"], context)
        return ApiResponse(200, {"user": result["user"], "csrfToken": result["csrfToken"]}, cookies=[cookie])

    def _auth_logout(self, request: ApiRequest, match: re.Match[str], context: dict[str, Any]) -> ApiResponse:
        session = self._current_session(context)
        if session is not None:
            self._require_session(context, csrf=True)
            self.auth.logout(self._session_token(context))
        return ApiResponse(200, {"ok": True}, cookies=[self._clear_cookie(context)])

    def _auth_forgot_password(self, request: ApiRequest, match: re.Match[str], context: dict[str, Any]) -> ApiResponse:
        body = self._json_body(request, context)
        result = self.auth.forgot_password(body.get("email"), context["ip"])
        return ApiResponse(200, result)

    def _auth_reset_password(self, request: ApiRequest, match: re.Match[str], context: dict[str, Any]) -> ApiResponse:
        body = self._json_body(request, context)
        result = self.auth.reset_password(body.get("token"), body.get("password"), context["ip"])
        return ApiResponse(200, result, cookies=[self._clear_cookie(context)])

    def _auth_change_password(self, request: ApiRequest, match: re.Match[str], context: dict[str, Any]) -> ApiResponse:
        session = self._require_session(context, csrf=True)
        body = self._json_body(request, context)
        result = self.auth.change_password(session, body.get("currentPassword"), body.get("newPassword"))
        return ApiResponse(200, result)

    def _account_update(self, request: ApiRequest, match: re.Match[str], context: dict[str, Any]) -> ApiResponse:
        session = self._require_session(context, csrf=True)
        body = self._json_body(request, context)
        result = self.auth.update_username(session, body.get("username"))
        return ApiResponse(200, result)

    def _collection_list(self, request: ApiRequest, match: re.Match[str], context: dict[str, Any]) -> ApiResponse:
        session = self._require_session(context)
        return ApiResponse(200, self.collection.list_items(session["userId"]))

    def _collection_add(self, request: ApiRequest, match: re.Match[str], context: dict[str, Any]) -> ApiResponse:
        session = self._require_session(context, csrf=True)
        body = self._json_body(request, context)
        result = self.collection.add_item(session["userId"], body.get("productId"), body.get("addedAt"))
        return ApiResponse(201 if result["created"] else 200, result)

    def _collection_remove(self, request: ApiRequest, match: re.Match[str], context: dict[str, Any]) -> ApiResponse:
        session = self._require_session(context, csrf=True)
        product_id = unquote(match.group("product_id"))
        result = self.collection.remove_item(session["userId"], product_id)
        return ApiResponse(200, result)

    def _collection_import(self, request: ApiRequest, match: re.Match[str], context: dict[str, Any]) -> ApiResponse:
        session = self._require_session(context, csrf=True)
        body = self._json_body(request, context)
        result = self.collection.import_items(session["userId"], body.get("items"))
        return ApiResponse(200, result)

    def _wishlist_list(self, request: ApiRequest, match: re.Match[str], context: dict[str, Any]) -> ApiResponse:
        session = self._require_session(context)
        return ApiResponse(200, self.wishlist.list_items(session["userId"]))

    def _wishlist_add(self, request: ApiRequest, match: re.Match[str], context: dict[str, Any]) -> ApiResponse:
        session = self._require_session(context, csrf=True)
        body = self._json_body(request, context)
        result = self.wishlist.add_item(session["userId"], body.get("productId"), body.get("addedAt"))
        return ApiResponse(201 if result["created"] else 200, result)

    def _wishlist_remove(self, request: ApiRequest, match: re.Match[str], context: dict[str, Any]) -> ApiResponse:
        session = self._require_session(context, csrf=True)
        product_id = unquote(match.group("product_id"))
        result = self.wishlist.remove_item(session["userId"], product_id)
        return ApiResponse(200, result)
