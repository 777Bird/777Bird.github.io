#!/usr/bin/env python3
"""Setzt die öffentliche Supabase-Browserkonfiguration aus Umgebungsvariablen ein.

Wird vom GitHub-Pages-Workflow (`.github/workflows/pages.yml`) aufgerufen, damit
Projekt-URL und Publishable Key nur als GitHub-Secret oder -Variable gepflegt
werden und nicht im Repository stehen. Erst der Build-Schritt schreibt die Werte
in `assets/js/supabase-config.js`; das Repository behält die Platzhalter. Im
veröffentlichten Artefakt (`_site/assets/js/supabase-config.js`) sind beide
Werte – wie bei jeder Browser-App unvermeidlich – öffentlich sichtbar.

Umgebungsvariablen:
  SUPABASE_URL              https://<project-ref>.supabase.co  (HTTP nur localhost)
  SUPABASE_PUBLISHABLE_KEY  sb_publishable_… oder Legacy-anon-JWT

Ein Secret-Key (`sb_secret_…`) oder `service_role`-JWT wird abgelehnt und
niemals geschrieben. Die Prüfregeln entsprechen `resolveSupabaseBrowserConfig()`
in `assets/js/supabase-config.js`.

Lokal:
  python scripts/inject_supabase_config.py --config PFAD/zur/supabase-config.js
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

PLACEHOLDER_RE = re.compile(r"DEIN|YOUR|EXAMPLE|BEISPIEL|PLATZHALTER|CHANGEME|INSERT|XXXX", re.IGNORECASE)
PUBLISHABLE_PREFIX = "sb_publishable_"
SECRET_PREFIX = "sb_secret_"
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}

CONFIG_RELATIVE = Path("assets") / "js" / "supabase-config.js"


class ConfigError(Exception):
    """Ungültige oder fehlende Supabase-Browserkonfiguration."""


def decode_jwt_payload(token: str) -> dict | None:
    """Dekodiert die Nutzlast eines JWT ohne Signaturprüfung (wie im Browser)."""
    parts = token.split(".")
    if len(parts) != 3 or not parts[1]:
        return None
    try:
        segment = parts[1].replace("-", "+").replace("_", "/")
        segment += "=" * (-len(segment) % 4)
        payload = json.loads(base64.b64decode(segment, validate=True).decode("utf-8"))
    except Exception:
        return None
    return payload if isinstance(payload, dict) else None


def classify_key(key: str) -> str:
    """Ordnet einen Schlüssel grob ein: 'publishable', 'secret' oder 'invalid'."""
    value = key.strip()
    if not value:
        return "invalid"
    if value.startswith(SECRET_PREFIX):
        return "secret"
    if value.startswith(PUBLISHABLE_PREFIX):
        return "publishable" if len(value) > len(PUBLISHABLE_PREFIX) + 8 else "invalid"
    if "." in value:
        payload = decode_jwt_payload(value)
        if payload is None:
            return "invalid"
        role = payload.get("role")
        if role == "anon":
            return "publishable"
        if role == "service_role":
            return "secret"
        return "invalid"
    return "invalid"


def _has_control_or_space(value: str) -> bool:
    return any(ch.isspace() or ord(ch) < 0x20 or ord(ch) == 0x7F for ch in value)


def normalize_url(raw: str) -> str:
    """Validiert die Projekt-URL und gibt sie als Origin zurück."""
    value = raw.strip()
    if not value:
        raise ConfigError(
            "SUPABASE_URL ist nicht gesetzt. Bitte die Projekt-URL als GitHub-Secret oder -Variable hinterlegen."
        )
    if PLACEHOLDER_RE.search(value):
        raise ConfigError("SUPABASE_URL enthält noch einen Platzhalter (z. B. DEIN-PROJEKT.supabase.co).")
    if _has_control_or_space(value):
        raise ConfigError("SUPABASE_URL enthält ungültige Leer- oder Steuerzeichen.")

    try:
        parts = urlsplit(value)
        scheme = parts.scheme.lower()
        hostname = (parts.hostname or "").lower()
        port = parts.port
    except ValueError as exc:
        raise ConfigError("SUPABASE_URL ist keine gültige URL.") from exc

    local_http = scheme == "http" and hostname in LOCAL_HOSTS
    if scheme != "https" and not local_http:
        raise ConfigError("SUPABASE_URL muss mit https:// beginnen (http:// nur für localhost).")
    if not parts.netloc or not hostname:
        raise ConfigError("SUPABASE_URL muss die reine Projekt-Adresse sein, z. B. https://<ref>.supabase.co.")
    if parts.username is not None or parts.password is not None:
        raise ConfigError("SUPABASE_URL darf keine Zugangsdaten enthalten.")
    if parts.query or parts.fragment:
        raise ConfigError("SUPABASE_URL darf keine Query- oder Fragmentanteile enthalten.")
    if parts.path not in ("", "/"):
        raise ConfigError(
            "SUPABASE_URL muss die reine Projekt-Adresse sein, z. B. https://<ref>.supabase.co "
            "(ohne /rest/v1 oder anderen Pfad)."
        )

    host_for_url = f"[{hostname}]" if ":" in hostname else hostname
    default_port = 443 if scheme == "https" else 80
    if port and port != default_port:
        host_for_url = f"{host_for_url}:{port}"
    return f"{scheme}://{host_for_url}"


def validate_key(raw: str) -> str:
    """Validiert den Publishable Key; Secret-Keys werden immer abgelehnt."""
    value = raw.strip()
    kind = classify_key(value)

    # Wie im Browser: Ein Secret-Key wird immer abgelehnt, auch wenn die URL fehlt.
    if kind == "secret":
        raise ConfigError(
            "SUPABASE_PUBLISHABLE_KEY enthält einen Secret-Key (sb_secret_… oder service_role-JWT). "
            "Im Browser darf nur der Publishable Key (sb_publishable_…) oder ein Legacy-anon-JWT stehen. "
            "Bitte den Wert korrigieren und den Secret-Key rotieren, falls er dort gelandet ist."
        )
    if not value:
        raise ConfigError(
            "SUPABASE_PUBLISHABLE_KEY ist nicht gesetzt. Bitte den Publishable Key als GitHub-Secret "
            "oder -Variable hinterlegen."
        )
    if PLACEHOLDER_RE.search(value):
        raise ConfigError("SUPABASE_PUBLISHABLE_KEY enthält noch einen Platzhalter.")
    if _has_control_or_space(value):
        raise ConfigError("SUPABASE_PUBLISHABLE_KEY enthält ungültige Leer- oder Steuerzeichen.")
    if kind != "publishable":
        raise ConfigError(
            "SUPABASE_PUBLISHABLE_KEY sieht nicht nach einem Publishable Key aus "
            "(erwartet: sb_publishable_… oder ein Legacy-anon-JWT)."
        )
    return value


def _js_single_quoted(value: str) -> str:
    return value.replace("\\", "\\\\").replace("'", "\\'")


def inject(config_path: Path, url: str, key: str) -> None:
    """Ersetzt die beiden exportierten Konstanten in supabase-config.js."""
    try:
        text = config_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"Konfigurationsdatei nicht lesbar: {config_path} ({exc})") from exc

    replacements = (
        (
            "SUPABASE_URL",
            re.compile(r"^export const SUPABASE_URL = '[^'\r\n]*';$", re.MULTILINE),
            f"export const SUPABASE_URL = '{_js_single_quoted(url)}';",
        ),
        (
            "SUPABASE_PUBLISHABLE_KEY",
            re.compile(r"^export const SUPABASE_PUBLISHABLE_KEY = '[^'\r\n]*';$", re.MULTILINE),
            f"export const SUPABASE_PUBLISHABLE_KEY = '{_js_single_quoted(key)}';",
        ),
    )

    for name, pattern, line in replacements:
        text, count = pattern.subn(lambda _match, line=line: line, text)
        if count != 1:
            raise ConfigError(
                f"export const {name} wurde in {config_path} nicht genau einmal gefunden (gefunden: {count})."
            )

    try:
        with config_path.open("w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    except OSError as exc:
        raise ConfigError(f"Konfigurationsdatei nicht schreibbar: {config_path} ({exc})") from exc


def main(argv: list[str] | None = None) -> int:
    repo_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(
        description=(
            "Setzt Supabase-Projekt-URL und Publishable Key aus den Umgebungsvariablen "
            "SUPABASE_URL und SUPABASE_PUBLISHABLE_KEY in assets/js/supabase-config.js ein."
        )
    )
    parser.add_argument(
        "--config",
        default=str(repo_root / CONFIG_RELATIVE),
        help="Pfad zur supabase-config.js (Standard: assets/js/supabase-config.js im Projekt)",
    )
    args = parser.parse_args(argv)

    config_path = Path(args.config)
    try:
        # Erst den Key prüfen: Ein Secret-Key wird immer gemeldet, auch bei fehlender URL.
        key = validate_key(os.environ.get("SUPABASE_PUBLISHABLE_KEY", ""))
        url = normalize_url(os.environ.get("SUPABASE_URL", ""))
        inject(config_path, url, key)
    except ConfigError as exc:
        print(f"FEHLER: {exc}", file=sys.stderr)
        return 1

    print(f"{config_path}: Supabase-Browserkonfiguration eingesetzt (Projekt-URL + Publishable Key).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
