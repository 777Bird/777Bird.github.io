"""Supabase-Anbindung für das Backend (nur Python-Standardbibliothek).

Das Modul kapselt Konfiguration und REST-Zugriff auf eine Supabase-Datenbank
(PostgREST unter ``/rest/v1``). Der API-Schlüssel bleibt ausschließlich auf dem
Server: Die Konfigurationsdatei ``config/supabase.local.json`` ist per
``.gitignore`` vom Repository ausgeschlossen. Alternativ können
``SUPABASE_URL`` und ``SUPABASE_SERVICE_ROLE_KEY`` als Umgebungsvariablen
gesetzt werden.

Auflösungsreihenfolge der Konfiguration:
  1. expliziter Pfad (``config_path``)
  2. Umgebungsvariable ``KKNEKKI_SUPABASE_CONFIG`` (Pfad zur JSON-Datei)
  3. Umgebungsvariablen ``SUPABASE_URL`` + ``SUPABASE_SERVICE_ROLE_KEY``
     (oder ``SUPABASE_ANON_KEY``)
  4. Standarddatei ``config/supabase.local.json``
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = ROOT / "config" / "supabase.local.json"
CONFIG_ENV = "KKNEKKI_SUPABASE_CONFIG"
URL_ENVS = ("SUPABASE_URL",)
KEY_ENVS = ("SUPABASE_SERVICE_ROLE_KEY", "SUPABASE_ANON_KEY", "SUPABASE_KEY")

_PLACEHOLDER_RE = re.compile(r"(DEIN[-_ ]|YOUR[-_ ]|PLACEHOLDER|CHANGE[-_ ]?ME|HIER[-_ ]|BEISPIEL)", re.IGNORECASE)
_TABLE_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_COLUMN_RE = re.compile(r"^(?:[A-Za-z_][A-Za-z0-9_]*|[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*|\*)$")
_ORDER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.]*(?:\.(?:asc|desc))?(?:\.nulls(?:first|last))?$", re.IGNORECASE)
_CONFLICT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(?:,[A-Za-z_][A-Za-z0-9_]*)*$")
_OPERATORS = frozenset({"eq", "neq", "gt", "gte", "lt", "lte", "like", "ilike", "is", "in", "cs", "cd", "ov"})


class SupabaseConfigError(RuntimeError):
    """Die Supabase-Konfiguration fehlt oder ist ungültig."""


class SupabaseError(RuntimeError):
    """Fehler bei einer Supabase-Anfrage (HTTP, PostgREST oder Netzwerk)."""

    def __init__(
        self,
        message: str,
        *,
        status: int = 0,
        code: str = "",
        details: str = "",
        hint: str = "",
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code
        self.details = details
        self.hint = hint

    def __str__(self) -> str:
        parts = [f"Supabase-Fehler ({self.status}): {self.message}" if self.status else f"Supabase-Fehler: {self.message}"]
        if self.code:
            parts.append(f"Code: {self.code}")
        if self.details:
            parts.append(f"Details: {self.details}")
        if self.hint:
            parts.append(f"Hinweis: {self.hint}")
        return " | ".join(parts)


@dataclass(frozen=True)
class SupabaseConfig:
    """Aufgelöste Supabase-Konfiguration (Schlüssel wird nie in repr/Logs gezeigt)."""

    url: str
    key: str = field(repr=False)
    schema: str = "public"
    timeout: float = 15.0
    source: str = field(default="", repr=False)

    @property
    def rest_url(self) -> str:
        return f"{self.url}/rest/v1"

    @property
    def masked_key(self) -> str:
        return mask_secret(self.key)


def mask_secret(value: str) -> str:
    text = str(value or "")
    if len(text) <= 10:
        return "…"
    return f"{text[:6]}…{text[-4:]}"


def _validate_url(raw: Any) -> str:
    url = str(raw or "").strip().rstrip("/")
    if not url:
        raise SupabaseConfigError("In der Supabase-Konfiguration fehlt die Projekt-URL (Feld 'url').")
    if _PLACEHOLDER_RE.search(url):
        raise SupabaseConfigError(
            "Die Supabase-Konfiguration enthält noch Platzhalter. Bitte in config/supabase.local.json "
            "die echte Projekt-URL und den Service-Role-Schlüssel eintragen."
        )
    if url.endswith("/rest/v1"):
        url = url[: -len("/rest/v1")]
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise SupabaseConfigError("Die Supabase-Projekt-URL muss mit https:// beginnen (z. B. https://<ref>.supabase.co).")
    if parsed.scheme == "http" and parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
        raise SupabaseConfigError("Die Supabase-Projekt-URL muss HTTPS verwenden (HTTP ist nur für lokale Entwicklung erlaubt).")
    if parsed.path not in {"", "/"}:
        raise SupabaseConfigError("Die Supabase-Projekt-URL darf keinen Pfad enthalten (nur z. B. https://<ref>.supabase.co).")
    return url


def _validate_key(raw: Any) -> str:
    key = str(raw or "").strip()
    if not key:
        raise SupabaseConfigError(
            "In der Supabase-Konfiguration fehlt der API-Schlüssel (Feld 'service_role_key')."
        )
    if _PLACEHOLDER_RE.search(key):
        raise SupabaseConfigError(
            "Die Supabase-Konfiguration enthält noch Platzhalter. Bitte den echten Service-Role-Schlüssel "
            "in config/supabase.local.json eintragen (Supabase Dashboard → Project Settings → API)."
        )
    if any(char.isspace() for char in key):
        raise SupabaseConfigError("Der Supabase-Schlüssel darf keine Leerzeichen oder Zeilenumbrüche enthalten.")
    return key


def _validate_schema(raw: Any) -> str:
    schema = str(raw or "public").strip() or "public"
    if not _TABLE_RE.match(schema):
        raise SupabaseConfigError("Ungültiges Supabase-Schema (erlaubt: Buchstaben, Ziffern, Unterstrich).")
    return schema


def _validate_timeout(raw: Any) -> float:
    if raw is None or raw == "":
        return 15.0
    try:
        timeout = float(raw)
    except (TypeError, ValueError) as exc:
        raise SupabaseConfigError("Ungültiges Timeout in der Supabase-Konfiguration (Sekunden als Zahl).") from exc
    if not 1 <= timeout <= 120:
        raise SupabaseConfigError("Das Supabase-Timeout muss zwischen 1 und 120 Sekunden liegen.")
    return timeout


def _build_config(data: Mapping[str, Any], *, source: str) -> SupabaseConfig:
    if not isinstance(data, Mapping):
        raise SupabaseConfigError("Die Supabase-Konfiguration muss ein JSON-Objekt sein.")
    raw_key = (
        data.get("service_role_key")
        or data.get("secret_key")
        or data.get("anon_key")
        or data.get("key")
    )
    return SupabaseConfig(
        url=_validate_url(data.get("url")),
        key=_validate_key(raw_key),
        schema=_validate_schema(data.get("schema")),
        timeout=_validate_timeout(data.get("timeout")),
        source=source,
    )


def _load_file(path: Path) -> SupabaseConfig:
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise SupabaseConfigError(
            f"Supabase-Konfigurationsdatei nicht gefunden: {path}. "
            "Vorlage: config/supabase.example.json → nach config/supabase.local.json kopieren."
        ) from exc
    except OSError as exc:
        raise SupabaseConfigError(f"Supabase-Konfigurationsdatei konnte nicht gelesen werden ({path}): {exc}") from exc
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise SupabaseConfigError(
            f"Supabase-Konfigurationsdatei enthält kein gültiges JSON ({path}, Zeile {exc.lineno}, Spalte {exc.colno})."
        ) from exc
    return _build_config(data, source=str(path))


def _first_env(names: tuple[str, ...]) -> str:
    for name in names:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    return ""


def load_supabase_config(path: str | os.PathLike[str] | None = None) -> SupabaseConfig:
    """Lädt und validiert die Supabase-Konfiguration (Datei oder Umgebungsvariablen)."""
    if path is not None:
        return _load_file(Path(path))

    env_path = os.environ.get(CONFIG_ENV, "").strip()
    if env_path:
        return _load_file(Path(env_path))

    env_url = _first_env(URL_ENVS)
    env_key = _first_env(KEY_ENVS)
    if env_url or env_key:
        if not env_url or not env_key:
            raise SupabaseConfigError(
                "SUPABASE_URL und SUPABASE_SERVICE_ROLE_KEY müssen gemeinsam gesetzt sein "
                "(oder alternativ config/supabase.local.json verwenden)."
            )
        return _build_config(
            {
                "url": env_url,
                "service_role_key": env_key,
                "schema": os.environ.get("SUPABASE_SCHEMA", "public"),
                "timeout": os.environ.get("SUPABASE_TIMEOUT", ""),
            },
            source="Umgebungsvariablen",
        )

    if DEFAULT_CONFIG_PATH.is_file():
        return _load_file(DEFAULT_CONFIG_PATH)

    raise SupabaseConfigError(
        "Supabase ist nicht konfiguriert. Lege config/supabase.local.json an "
        "(Vorlage: config/supabase.example.json) oder setze SUPABASE_URL und SUPABASE_SERVICE_ROLE_KEY."
    )


def _validate_table(table: Any) -> str:
    if not isinstance(table, str) or not _TABLE_RE.match(table):
        raise ValueError(f"Ungültiger Tabellenname: {table!r}")
    return table


def _validate_column(column: Any) -> str:
    if not isinstance(column, str) or not _TABLE_RE.match(column):
        raise ValueError(f"Ungültiger Spaltenname: {column!r}")
    return column


def _quote_in_item(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    text = str(value)
    if any(char in text for char in ',()"\\') or any(char.isspace() for char in text):
        escaped = text.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return text


class SupabaseClient:
    """Schlanker REST-Client für Supabase/PostgREST (nur Standardbibliothek).

    Der Client ist für den Einsatz im Backend gedacht. Der Service-Role-Schlüssel
    umgeht Row Level Security und darf daher niemals an den Browser ausgeliefert
    oder in Logs geschrieben werden.
    """

    def __init__(
        self,
        config: SupabaseConfig | None = None,
        *,
        config_path: str | os.PathLike[str] | None = None,
    ) -> None:
        if config is not None and not isinstance(config, SupabaseConfig):
            raise TypeError("config muss eine SupabaseConfig-Instanz sein.")
        self.config = config or load_supabase_config(config_path)

    # ------------------------------------------------------------------ Request

    def _headers(self, *, json_body: bool = False, prefer: str = "") -> dict[str, str]:
        headers = {
            "apikey": self.config.key,
            "Accept": "application/json",
        }
        # Neue Supabase-Keys (sb_secret_… / sb_publishable_…) sind keine JWTs und dürfen
        # nur im apikey-Header stehen; als Authorization-Bearer lehnt Supabase sie mit
        # „Invalid JWT“ (401) ab. Legacy-Keys (service_role/anon als JWT) brauchen beides.
        if not self.config.key.startswith(("sb_secret_", "sb_publishable_")):
            headers["Authorization"] = f"Bearer {self.config.key}"
        if json_body:
            headers["Content-Type"] = "application/json; charset=utf-8"
        if self.config.schema != "public":
            headers["Accept-Profile"] = self.config.schema
            headers["Content-Profile"] = self.config.schema
        if prefer:
            headers["Prefer"] = prefer
        return headers

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        payload: Any = None,
        prefer: str = "",
    ) -> Any:
        if not path.startswith("/"):
            raise ValueError("Pfad muss mit '/' beginnen.")
        url = f"{self.config.rest_url}{path}"
        if params:
            query = urllib.parse.urlencode({key: value for key, value in params.items() if value is not None})
            if query:
                url = f"{url}?{query}"
        body = None
        if payload is not None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            url,
            data=body,
            headers=self._headers(json_body=payload is not None, prefer=prefer),
            method=method,
        )
        try:
            with urllib.request.urlopen(request, timeout=self.config.timeout) as response:
                raw = response.read()
                status = response.status
        except urllib.error.HTTPError as exc:
            error_payload: Mapping[str, Any] = {}
            try:
                raw_error = exc.read().decode("utf-8", errors="replace")
                parsed = json.loads(raw_error) if raw_error.strip() else {}
                if isinstance(parsed, Mapping):
                    error_payload = parsed
            except (OSError, ValueError):
                error_payload = {}
            message = str(
                error_payload.get("message")
                or error_payload.get("error_description")
                or error_payload.get("error")
                or getattr(exc, "reason", "")
                or "HTTP-Fehler"
            )
            hint = str(error_payload.get("hint") or "")
            if not hint and exc.code == 401:
                key = self.config.key
                if key.startswith("sb_publishable_"):
                    hint = (
                        "Der Publishable Key (sb_publishable_…) ist nur für den Browser gedacht und am "
                        "/rest/v1/-Root nicht zugelassen. Für das Backend den Secret Key (sb_secret_…) "
                        "in Supabase unter Project Settings → API Keys holen."
                    )
                elif key.startswith("sb_secret_"):
                    hint = (
                        "Secret Key prüfen (vollständig kopiert?) – neue sb_secret_…-Keys werden nur im "
                        "apikey-Header gesendet, nicht als Authorization-Bearer."
                    )
                else:
                    hint = "API-Key prüfen: Legacy service_role (JWT) oder neuer Secret Key (sb_secret_…)."
            raise SupabaseError(
                message,
                status=exc.code,
                code=str(error_payload.get("code") or ""),
                details=str(error_payload.get("details") or ""),
                hint=hint,
            ) from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            raise SupabaseError(
                f"Supabase ist nicht erreichbar ({self.config.url}): {reason}",
                code="network_error",
            ) from None

        if status == 204 or not raw:
            return None
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise SupabaseError(
                f"Ungültige JSON-Antwort von Supabase ({method} {path}).",
                status=status,
                code="invalid_response",
            ) from exc

    # -------------------------------------------------------------- Tabellen-API

    @staticmethod
    def _apply_filters(params: dict[str, Any], filters: Mapping[str, Any] | None, *, required: bool = False) -> None:
        if required and not filters:
            raise ValueError("Filter sind erforderlich, damit nicht die gesamte Tabelle geändert/gelöscht wird.")
        for column, condition in (filters or {}).items():
            _validate_column(column)
            if isinstance(condition, tuple):
                if len(condition) != 2:
                    raise ValueError(f"Filter für {column!r} muss (operator, wert) sein.")
                operator, value = condition
                if operator not in _OPERATORS:
                    raise ValueError(f"Nicht unterstützter Filter-Operator: {operator!r}")
            else:
                operator, value = "eq", condition

            if value is None:
                if operator in {"eq", "is"}:
                    params[column] = "is.null"
                elif operator == "neq":
                    params[column] = "not.is.null"
                else:
                    raise ValueError(f"Operator {operator!r} unterstützt den Wert None nicht.")
            elif isinstance(value, bool):
                params[column] = f"{operator}.{'true' if value else 'false'}"
            elif operator == "in":
                items = value if isinstance(value, (list, tuple, set, frozenset)) else [value]
                if not items:
                    raise ValueError(f"Filter 'in' für {column!r} benötigt mindestens einen Wert.")
                params[column] = f"in.({','.join(_quote_in_item(item) for item in items)})"
            elif operator == "is":
                flag = str(value).strip().lower()
                if flag not in {"null", "true", "false"}:
                    raise ValueError("Filter 'is' erlaubt nur null, true oder false.")
                params[column] = f"is.{flag}"
            else:
                params[column] = f"{operator}.{value}"

    def select(
        self,
        table: str,
        columns: str = "*",
        *,
        filters: Mapping[str, Any] | None = None,
        order: str | list[str] | tuple[str, ...] | None = None,
        limit: int | None = None,
        offset: int | None = None,
    ) -> list[dict[str, Any]]:
        """Liest Zeilen aus einer Tabelle (``GET /rest/v1/<table>``)."""
        table = _validate_table(table)
        if not isinstance(columns, str) or not columns.strip():
            raise ValueError("columns muss eine nicht-leere Spaltenliste sein.")
        for part in (item.strip() for item in columns.split(",")):
            if not _COLUMN_RE.match(part):
                raise ValueError(f"Ungültige Spaltenangabe: {part!r}")
        params: dict[str, Any] = {"select": columns.strip()}
        self._apply_filters(params, filters)
        if order:
            entries = [order] if isinstance(order, str) else list(order)
            for entry in entries:
                if not isinstance(entry, str) or not _ORDER_RE.match(entry):
                    raise ValueError(f"Ungültige Sortierung: {entry!r}")
            params["order"] = ",".join(entries)
        if limit is not None:
            params["limit"] = max(0, int(limit))
        if offset is not None:
            params["offset"] = max(0, int(offset))
        data = self._request("GET", f"/{table}", params=params)
        if data is None:
            return []
        if isinstance(data, list):
            return data
        return [data]

    def insert(
        self,
        table: str,
        rows: Mapping[str, Any] | list[Mapping[str, Any]],
        *,
        upsert: bool = False,
        on_conflict: str | None = None,
    ) -> list[dict[str, Any]]:
        """Fügt eine oder mehrere Zeilen ein (optional als Upsert). Gibt die gespeicherten Zeilen zurück."""
        table = _validate_table(table)
        payload = [dict(rows)] if isinstance(rows, Mapping) else [dict(row) for row in rows]
        if not payload:
            return []
        params: dict[str, Any] = {}
        if on_conflict:
            if not isinstance(on_conflict, str) or not _CONFLICT_RE.match(on_conflict):
                raise ValueError(f"Ungültige on_conflict-Spalten: {on_conflict!r}")
            params["on_conflict"] = on_conflict
        prefer = "return=representation"
        if upsert:
            prefer = f"{prefer},resolution=merge-duplicates"
        data = self._request("POST", f"/{table}", params=params, payload=payload, prefer=prefer)
        if data is None:
            return []
        return data if isinstance(data, list) else [data]

    def update(
        self,
        table: str,
        values: Mapping[str, Any],
        filters: Mapping[str, Any],
    ) -> list[dict[str, Any]]:
        """Aktualisiert Zeilen (``PATCH``; Filter sind Pflicht). Gibt die geänderten Zeilen zurück."""
        table = _validate_table(table)
        if not isinstance(values, Mapping) or not values:
            raise ValueError("values muss mindestens eine Spalte enthalten.")
        for column in values:
            _validate_column(column)
        params: dict[str, Any] = {}
        self._apply_filters(params, filters, required=True)
        data = self._request(
            "PATCH",
            f"/{table}",
            params=params,
            payload=dict(values),
            prefer="return=representation",
        )
        if data is None:
            return []
        return data if isinstance(data, list) else [data]

    def delete(self, table: str, filters: Mapping[str, Any]) -> list[dict[str, Any]]:
        """Löscht Zeilen (``DELETE``; Filter sind Pflicht). Gibt die gelöschten Zeilen zurück."""
        table = _validate_table(table)
        params: dict[str, Any] = {}
        self._apply_filters(params, filters, required=True)
        data = self._request("DELETE", f"/{table}", params=params, prefer="return=representation")
        if data is None:
            return []
        return data if isinstance(data, list) else [data]

    def rpc(self, function: str, args: Mapping[str, Any] | None = None) -> Any:
        """Ruft eine Datenbankfunktion auf (``POST /rest/v1/rpc/<function>``)."""
        if not isinstance(function, str) or not _TABLE_RE.match(function):
            raise ValueError(f"Ungültiger Funktionsname: {function!r}")
        return self._request("POST", f"/rpc/{function}", payload=dict(args or {}))

    def ping(self) -> dict[str, Any]:
        """Prüft Erreichbarkeit und API-Schlüssel über den PostgREST-Wurzelendpunkt."""
        self._request("GET", "/")
        return {"ok": True, "url": self.config.url, "schema": self.config.schema}
