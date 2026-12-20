"""Einheitliches Fehlerformat fuer die API."""

from __future__ import annotations

from typing import Any


class ApiError(Exception):
    """Fehler, der als JSON-Antwort an den Client ausgeliefert wird."""

    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        *,
        field_errors: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
        extra: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status = int(status)
        self.code = code
        self.message = message
        self.field_errors = dict(field_errors or {})
        self.headers = dict(headers or {})
        self.extra = dict(extra or {})

    def to_payload(self) -> dict[str, Any]:
        error: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.field_errors:
            error["fieldErrors"] = self.field_errors
        payload: dict[str, Any] = {"error": error}
        payload.update(self.extra)
        return payload
