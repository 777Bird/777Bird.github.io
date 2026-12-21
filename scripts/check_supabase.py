#!/usr/bin/env python3
"""Prüft die Verbindung des Backends zu Supabase.

Aufruf:
  python scripts/check_supabase.py
  python scripts/check_supabase.py --table users --table sessions
  python scripts/check_supabase.py --json

Die Konfiguration wird aus ``config/supabase.local.json`` (nicht versioniert)
oder aus den Umgebungsvariablen ``SUPABASE_URL`` und
``SUPABASE_SERVICE_ROLE_KEY`` gelesen. Der Schlüssel wird nie vollständig
ausgegeben.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from server.supabase import SupabaseClient, SupabaseConfigError, SupabaseError  # noqa: E402


def _print_text(result: dict, tables: list[str]) -> None:
    print(f"Supabase-Projekt: {result['url']}")
    print(f"Schema: {result['schema']} · Schlüssel: {result['key']} · Quelle: {result['source']}")
    if result.get("connection") == "ok":
        print("Verbindung: OK (PostgREST erreichbar, API-Schlüssel akzeptiert)")
    else:
        error = result.get("error") or {}
        print(f"Verbindung: FEHLGESCHLAGEN – {error.get('message', 'unbekannter Fehler')}", file=sys.stderr)
        if error.get("code"):
            print(f"Code: {error['code']}", file=sys.stderr)
        if error.get("hint"):
            print(f"Hinweis: {error['hint']}", file=sys.stderr)
    for table in tables:
        entry = result.get("tables", {}).get(table, {})
        if entry.get("ok"):
            print(f"Tabelle {result['schema']}.{table}: OK")
        elif entry:
            print(f"Tabelle {result['schema']}.{table}: FEHLER – {entry.get('message', 'unbekannt')}", file=sys.stderr)
    if result.get("ok"):
        print("Ergebnis: Supabase ist korrekt konfiguriert und erreichbar.")


def main(argv: list[str] | None = None) -> int:
    # Unter Windows nutzen Pipes sonst cp1252; die Ausgabe enthält Unicode (…, ·).
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Supabase-Konfiguration und REST-Verbindung prüfen.")
    parser.add_argument("--config", type=Path, default=None, help="Pfad zur lokalen Supabase-JSON-Konfiguration")
    parser.add_argument(
        "--table",
        action="append",
        default=[],
        help="Zusätzlich eine Tabelle lesen (mehrfach möglich), z. B. --table users",
    )
    parser.add_argument("--json", action="store_true", help="Ergebnis als JSON ausgeben")
    args = parser.parse_args(argv)

    try:
        client = SupabaseClient(config_path=args.config)
    except SupabaseConfigError as exc:
        if args.json:
            print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        else:
            print(f"Konfigurationsfehler: {exc}", file=sys.stderr)
        return 2

    config = client.config
    result: dict = {
        "ok": False,
        "url": config.url,
        "schema": config.schema,
        "source": config.source,
        "key": config.masked_key,
        "tables": {},
    }

    try:
        client.ping()
        result["ok"] = True
        result["connection"] = "ok"
    except SupabaseError as exc:
        result["connection"] = "failed"
        result["error"] = {
            "message": exc.message,
            "status": exc.status,
            "code": exc.code,
            "details": exc.details,
            "hint": exc.hint,
        }

    for table in args.table:
        try:
            client.select(table, "*", limit=1)
            result["tables"][table] = {"ok": True}
        except SupabaseError as exc:
            result["tables"][table] = {
                "ok": False,
                "message": exc.message,
                "status": exc.status,
                "code": exc.code,
                "hint": exc.hint,
            }
            result["ok"] = False
        except ValueError as exc:
            result["tables"][table] = {"ok": False, "message": str(exc)}
            result["ok"] = False

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        _print_text(result, args.table)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
