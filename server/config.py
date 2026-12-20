"""Konfiguration des Backends (Umgebungsvariablen + sinnvolle Standardwerte)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _env_bool(name: str, default: bool | None = None) -> bool | None:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    value = raw.strip().lower()
    if value in {"1", "true", "yes", "on", "ja"}:
        return True
    if value in {"0", "false", "no", "off", "nein"}:
        return False
    return default


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None:
        return default
    try:
        return int(raw.strip())
    except ValueError:
        return default


@dataclass
class Config:
    """Laufzeitkonfiguration. Wird von ``scripts/serve.py`` aus Umgebung + CLI gebaut."""

    root: Path = field(default_factory=lambda: ROOT)
    env: str = field(default_factory=lambda: os.environ.get("KKNEKKI_ENV", "development").strip().lower() or "development")
    database_path: Path = field(
        default_factory=lambda: Path(
            os.environ.get("KKNEKKI_DB_PATH") or (ROOT / "data" / "kknekki.sqlite3")
        )
    )
    catalog_path: Path = field(default_factory=lambda: ROOT / "data" / "products.json")
    base_url: str = field(default_factory=lambda: os.environ.get("KKNEKKI_BASE_URL", "http://127.0.0.1:8080").rstrip("/"))

    session_ttl_seconds: int = field(default_factory=lambda: _env_int("KKNEKKI_SESSION_TTL_DAYS", 30) * 86400)
    reset_ttl_seconds: int = field(default_factory=lambda: _env_int("KKNEKKI_RESET_TTL_MINUTES", 30) * 60)

    # None = automatisch anhand base_url / Request-Schema (HTTPS -> Secure)
    cookie_secure: bool | None = field(default_factory=lambda: _env_bool("KKNEKKI_COOKIE_SECURE", None))
    # Nur hinter einem vertrauenswuerdigen Reverse-Proxy aktivieren (X-Forwarded-For/-Proto).
    trust_proxy: bool = field(default_factory=lambda: bool(_env_bool("KKNEKKI_TRUST_PROXY", False)))

    # SMTP fuer Passwort-Reset-E-Mails. Ohne SMTP wird im Entwicklungsmodus der Link
    # im Server-Log und in der API-Antwort bereitgestellt; in Produktion nie.
    smtp_host: str = field(default_factory=lambda: os.environ.get("KKNEKKI_SMTP_HOST", "").strip())
    smtp_port: int = field(default_factory=lambda: _env_int("KKNEKKI_SMTP_PORT", 587))
    smtp_user: str = field(default_factory=lambda: os.environ.get("KKNEKKI_SMTP_USER", "").strip())
    smtp_password: str = field(default_factory=lambda: os.environ.get("KKNEKKI_SMTP_PASSWORD", ""))
    smtp_from: str = field(
        default_factory=lambda: os.environ.get("KKNEKKI_SMTP_FROM", "My KKNEKKI Collection <no-reply@localhost>")
    )
    smtp_starttls: bool = field(default_factory=lambda: bool(_env_bool("KKNEKKI_SMTP_STARTTLS", True)))
    smtp_ssl: bool = field(default_factory=lambda: bool(_env_bool("KKNEKKI_SMTP_SSL", False)))

    # Rate-Limits (Standardwerte fuer den Einzelprozess; Produktion siehe README).
    rate_limit_disabled: bool = field(default_factory=lambda: bool(_env_bool("KKNEKKI_RATE_LIMIT_DISABLED", False)))
    login_fail_max: int = field(default_factory=lambda: _env_int("KKNEKKI_LOGIN_MAX_FAILS", 10))
    login_fail_window: int = field(default_factory=lambda: _env_int("KKNEKKI_LOGIN_WINDOW_SECONDS", 900))
    login_ip_max: int = field(default_factory=lambda: _env_int("KKNEKKI_LOGIN_IP_MAX_FAILS", 60))
    register_max: int = field(default_factory=lambda: _env_int("KKNEKKI_REGISTER_MAX", 30))
    register_window: int = field(default_factory=lambda: _env_int("KKNEKKI_REGISTER_WINDOW_SECONDS", 3600))
    forgot_ip_max: int = field(default_factory=lambda: _env_int("KKNEKKI_FORGOT_IP_MAX", 15))
    forgot_email_max: int = field(default_factory=lambda: _env_int("KKNEKKI_FORGOT_EMAIL_MAX", 5))
    forgot_window: int = field(default_factory=lambda: _env_int("KKNEKKI_FORGOT_WINDOW_SECONDS", 900))
    reset_ip_max: int = field(default_factory=lambda: _env_int("KKNEKKI_RESET_IP_MAX", 20))
    reset_window: int = field(default_factory=lambda: _env_int("KKNEKKI_RESET_WINDOW_SECONDS", 900))

    @property
    def is_production(self) -> bool:
        return self.env in {"production", "prod"}

    @property
    def expose_reset_link(self) -> bool:
        """Im Entwicklungsmodus darf der Reset-Link direkt in der Antwort erscheinen."""
        return not self.is_production

    @property
    def smtp_configured(self) -> bool:
        return bool(self.smtp_host)

    @property
    def cookie_name(self) -> str:
        return "__Host-kknekki_session" if self.secure_cookies_for_base else "kknekki_session"

    @property
    def secure_cookies_for_base(self) -> bool:
        if self.cookie_secure is not None:
            return self.cookie_secure
        return self.base_url.lower().startswith("https://")

    def describe_reset_delivery(self) -> str:
        if self.smtp_configured:
            return f"SMTP ({self.smtp_host}:{self.smtp_port})"
        if self.is_production:
            return "NICHT KONFIGURIERT – in Produktion muss SMTP gesetzt sein!"
        return "Entwicklungsmodus: Link im Server-Log und in der App"
