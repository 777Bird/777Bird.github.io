#!/usr/bin/env python3
"""Prüfung der Supabase-Konfiguration und des REST-Clients (ohne echte Supabase-Instanz).

Startet einen lokalen Mock-Server, der die PostgREST-Endpunkte nachbildet, und
prüft Konfigurationsauflösung, Header, Filter, CRUD-Aufrufe, Fehlerabbildung,
das CLI-Skript ``scripts/check_supabase.py`` sowie das Einsetz-Skript
``scripts/inject_supabase_config.py`` für den GitHub-Pages-Build.

Aufruf:
  python tests/supabase_check.py
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import traceback
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from server.supabase import (  # noqa: E402
    SupabaseClient,
    SupabaseConfig,
    SupabaseConfigError,
    SupabaseError,
    load_supabase_config,
)

API_KEY = "sb_secret_test_1234567890abcdef"
PUBLISHABLE_KEY = "sb_publishable_test_1234567890"
LEGACY_KEY = "legacy-service-role-test-key-1234567890"


class MockHandler(BaseHTTPRequestHandler):
    api_keys = {API_KEY, PUBLISHABLE_KEY, LEGACY_KEY}
    requests: list[dict] = []

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return

    def _json(self, status: int, payload, extra_headers: dict[str, str] | None = None) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _record(self, body: bytes) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        MockHandler.requests.append(
            {
                "method": self.command,
                "path": parsed.path,
                "query": urllib.parse.parse_qs(parsed.query, keep_blank_values=True),
                "headers": {str(key).lower(): str(value) for key, value in self.headers.items()},
                "body": body.decode("utf-8") if body else "",
            }
        )

    def _authorized(self) -> bool:
        key = self.headers.get("apikey") or ""
        if key not in self.api_keys:
            self._json(401, {"message": "Invalid API key", "code": "PGRST301"})
            return False
        if key.startswith(("sb_secret_", "sb_publishable_")):
            # Neue Keys sind keine JWTs: Authorization-Bearer führt zu „Invalid JWT“.
            if self.headers.get("Authorization"):
                self._json(401, {"message": "Invalid JWT", "code": "PGRST301"})
                return False
            return True
        if self.headers.get("Authorization") != f"Bearer {key}":
            self._json(401, {"message": "Invalid JWT", "code": "PGRST301"})
            return False
        return True

    def _handle(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        self._record(body)
        if not self._authorized():
            return
        path = urllib.parse.urlsplit(self.path).path
        if path == "/rest/v1/":
            if (self.headers.get("apikey") or "").startswith("sb_publishable_"):
                self._json(401, {"message": "Unauthorized", "code": "PGRST301"})
                return
            self._json(200, {"swagger": "2.0", "info": {"title": "Mock"}})
            return
        if path == "/rest/v1/items":
            if self.command == "GET":
                self._json(200, [{"id": 1, "name": "a"}])
            elif self.command == "POST":
                payload = json.loads(body or b"[]")
                self._json(201, payload if isinstance(payload, list) else [payload])
            elif self.command == "PATCH":
                self._json(200, [{"id": 1, "name": "b"}])
            elif self.command == "DELETE":
                self.send_response(204)
                self.send_header("Content-Length", "0")
                self.end_headers()
            else:
                self._json(405, {"message": "Method not allowed"})
            return
        if path == "/rest/v1/broken":
            self._json(
                404,
                {
                    "code": "42P01",
                    "message": 'relation "broken" does not exist',
                    "details": None,
                    "hint": "Prüfe das Schema.",
                },
            )
            return
        if path == "/rest/v1/rpc/ping_fn":
            self._json(200, {"ok": True})
            return
        self._json(404, {"message": "Not found"})

    def do_GET(self) -> None:  # noqa: N802
        self._handle()

    def do_POST(self) -> None:  # noqa: N802
        self._handle()

    def do_PATCH(self) -> None:  # noqa: N802
        self._handle()

    def do_DELETE(self) -> None:  # noqa: N802
        self._handle()


def check(condition, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def write_config(path: Path, *, url: str, key: str, **extra) -> None:
    payload = {"url": url, "service_role_key": key, **extra}
    path.write_text(json.dumps(payload), encoding="utf-8")


def main() -> int:
    server = ThreadingHTTPServer(("127.0.0.1", 0), MockHandler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    passed: list[str] = []
    try:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            config_path = tmp_path / "supabase.local.json"
            write_config(config_path, url=f"{base}/", key=API_KEY, schema="public", timeout=5)

            # --- Konfiguration aus Datei, Maskierung, Normalisierung
            config = load_supabase_config(config_path)
            check(config.url == base, f"URL nicht normalisiert: {config.url}")
            check(config.key == API_KEY and config.schema == "public" and config.timeout == 5.0, config)
            check(API_KEY not in repr(config), "Schlüssel darf nicht in repr erscheinen")
            check(config.masked_key != API_KEY and config.masked_key.startswith("sb_sec"), config.masked_key)
            check(config.rest_url == f"{base}/rest/v1", config.rest_url)
            passed.append("Konfiguration aus Datei, Maskierung, URL-Normalisierung")

            # --- Platzhalter, fehlende Datei, ungültige URLs/Schemata
            placeholder = tmp_path / "placeholder.json"
            write_config(placeholder, url="https://DEIN-PROJECT-REF.supabase.co", key="DEIN-SERVICE-ROLE-KEY")
            try:
                load_supabase_config(placeholder)
            except SupabaseConfigError as exc:
                check("Platzhalter" in str(exc), str(exc))
            else:
                raise AssertionError("Platzhalter-Konfiguration wurde akzeptiert")

            try:
                load_supabase_config(tmp_path / "missing.json")
            except SupabaseConfigError as exc:
                check("nicht gefunden" in str(exc), str(exc))
            else:
                raise AssertionError("Fehlende Konfigurationsdatei wurde akzeptiert")

            for url in ("http://example.com", "ftp://example.com", "https://example.com/rest/v1/extra"):
                bad = tmp_path / "bad-url.json"
                write_config(bad, url=url, key=API_KEY)
                try:
                    load_supabase_config(bad)
                except SupabaseConfigError:
                    pass
                else:
                    raise AssertionError(f"Ungültige URL akzeptiert: {url}")

            bad_schema = tmp_path / "bad-schema.json"
            write_config(bad_schema, url=base, key=API_KEY, schema="public;drop")
            try:
                load_supabase_config(bad_schema)
            except SupabaseConfigError:
                pass
            else:
                raise AssertionError("Ungültiges Schema wurde akzeptiert")
            passed.append("Platzhalter-, Datei- und URL-/Schema-Validierung")

            # --- Umgebungsvariablen: Vorrang und Teilkonfiguration
            with mock.patch.dict(
                os.environ,
                {"SUPABASE_URL": base, "SUPABASE_SERVICE_ROLE_KEY": API_KEY, "SUPABASE_SCHEMA": "app"},
                clear=True,
            ):
                env_config = load_supabase_config()
                check(env_config.url == base and env_config.key == API_KEY and env_config.schema == "app", env_config)
                check(env_config.source == "Umgebungsvariablen", env_config.source)
            with mock.patch.dict(os.environ, {"SUPABASE_URL": base}, clear=True):
                try:
                    load_supabase_config()
                except SupabaseConfigError as exc:
                    check("gemeinsam" in str(exc), str(exc))
                else:
                    raise AssertionError("Teilkonfiguration aus Umgebung wurde akzeptiert")
            with mock.patch.dict(
                os.environ,
                {
                    "KKNEKKI_SUPABASE_CONFIG": str(config_path),
                    "SUPABASE_URL": "https://DEIN-PROJECT-REF.supabase.co",
                    "SUPABASE_SERVICE_ROLE_KEY": "DEIN-SERVICE-ROLE-KEY",
                },
                clear=True,
            ):
                path_config = load_supabase_config()
                check(path_config.url == base, f"Pfad-Variable hatte keinen Vorrang: {path_config.url}")
            passed.append("Umgebungsvariablen und Vorrang der Konfigurationsquelle")

            # --- Client: Header, Filter, CRUD
            client = SupabaseClient(config)
            MockHandler.requests.clear()
            check(client.ping()["ok"] is True, "ping fehlgeschlagen")
            ping_request = MockHandler.requests[-1]
            check(ping_request["path"] == "/rest/v1/", ping_request)
            check(ping_request["headers"].get("apikey") == API_KEY, "apikey-Header fehlt")
            check(
                "authorization" not in ping_request["headers"],
                "Neue sb_secret-Keys dürfen nicht als Authorization-Bearer gesendet werden",
            )

            # Legacy-JWT-Key (service_role) braucht apikey + Authorization: Bearer.
            legacy_client = SupabaseClient(SupabaseConfig(url=base, key=LEGACY_KEY, timeout=5))
            MockHandler.requests.clear()
            check(legacy_client.ping()["ok"] is True, "Legacy-Key ping fehlgeschlagen")
            legacy_headers = MockHandler.requests[-1]["headers"]
            check(legacy_headers.get("apikey") == LEGACY_KEY, legacy_headers)
            check(legacy_headers.get("authorization") == f"Bearer {LEGACY_KEY}", legacy_headers)

            # Publishable Key ist am /rest/v1/-Root nicht zugelassen und liefert einen Hinweis.
            publishable_client = SupabaseClient(SupabaseConfig(url=base, key=PUBLISHABLE_KEY, timeout=5))
            try:
                publishable_client.ping()
            except SupabaseError as exc:
                check(exc.status == 401, (exc.status, exc.code))
                check("Publishable Key" in exc.hint and "Secret Key" in exc.hint, exc.hint)
            else:
                raise AssertionError("Publishable Key wurde am /rest/v1/-Root akzeptiert")

            MockHandler.requests.clear()
            rows = client.select(
                "items",
                "id,name",
                filters={
                    "name": "a",
                    "id": ("in", [1, 2]),
                    "active": True,
                    "deleted_at": None,
                    "note": ("neq", None),
                },
                order="name.asc",
                limit=5,
                offset=10,
            )
            check(rows == [{"id": 1, "name": "a"}], rows)
            query = MockHandler.requests[-1]["query"]
            check(query["select"] == ["id,name"], query)
            check(query["name"] == ["eq.a"] and query["id"] == ["in.(1,2)"], query)
            check(query["active"] == ["eq.true"] and query["deleted_at"] == ["is.null"], query)
            check(query["note"] == ["not.is.null"], query)
            check(query["order"] == ["name.asc"] and query["limit"] == ["5"] and query["offset"] == ["10"], query)

            MockHandler.requests.clear()
            inserted = client.insert("items", [{"name": "x"}], upsert=True, on_conflict="name")
            check(inserted == [{"name": "x"}], inserted)
            insert_request = MockHandler.requests[-1]
            check(insert_request["method"] == "POST", insert_request)
            check(insert_request["query"].get("on_conflict") == ["name"], insert_request)
            check("resolution=merge-duplicates" in insert_request["headers"].get("prefer", ""), insert_request)
            check(json.loads(insert_request["body"]) == [{"name": "x"}], insert_request)

            MockHandler.requests.clear()
            updated = client.update("items", {"name": "b"}, {"id": 1})
            check(updated == [{"id": 1, "name": "b"}], updated)
            check(MockHandler.requests[-1]["method"] == "PATCH", MockHandler.requests[-1])
            check(MockHandler.requests[-1]["query"].get("id") == ["eq.1"], MockHandler.requests[-1])

            MockHandler.requests.clear()
            deleted = client.delete("items", {"id": 1})
            check(deleted == [], deleted)
            check(MockHandler.requests[-1]["method"] == "DELETE", MockHandler.requests[-1])
            check(MockHandler.requests[-1]["headers"].get("prefer") == "return=representation", MockHandler.requests[-1])

            MockHandler.requests.clear()
            check(client.rpc("ping_fn", {"x": 1}) == {"ok": True}, "RPC-Antwort")
            check(MockHandler.requests[-1]["path"] == "/rest/v1/rpc/ping_fn", MockHandler.requests[-1])
            check(json.loads(MockHandler.requests[-1]["body"]) == {"x": 1}, MockHandler.requests[-1])
            passed.append("Client: Header, Filter, Select/Insert/Update/Delete/RPC")

            # --- Fehlerabbildung und Schutz vor ungefilterten Massenänderungen
            try:
                client.select("broken")
            except SupabaseError as exc:
                check(exc.status == 404 and exc.code == "42P01", (exc.status, exc.code))
                check("relation" in exc.message and "Schema" in exc.hint, str(exc))
            else:
                raise AssertionError("PostgREST-Fehler wurde nicht abgebildet")

            bad_client = SupabaseClient(SupabaseConfig(url=base, key="falscher-key", timeout=5))
            try:
                bad_client.ping()
            except SupabaseError as exc:
                check(exc.status == 401 and exc.code == "PGRST301", (exc.status, exc.code))
            else:
                raise AssertionError("Ungültiger Schlüssel wurde akzeptiert")

            for action, args in (
                ("update", ("items", {"name": "x"}, {})),
                ("delete", ("items", {})),
            ):
                try:
                    getattr(client, action)(*args)
                except ValueError as exc:
                    check("Filter" in str(exc), str(exc))
                else:
                    raise AssertionError(f"{action} ohne Filter wurde ausgeführt")

            for table in ("items;drop", "", "../items", "items/1"):
                try:
                    client.select(table)
                except ValueError:
                    pass
                else:
                    raise AssertionError(f"Ungültiger Tabellenname akzeptiert: {table!r}")

            # Netzwerkfehler: geschlossenen lokalen Port verwenden.
            sock = socket.socket()
            sock.bind(("127.0.0.1", 0))
            free_port = sock.getsockname()[1]
            sock.close()
            unreachable = SupabaseClient(SupabaseConfig(url=f"http://127.0.0.1:{free_port}", key=API_KEY, timeout=2))
            try:
                unreachable.ping()
            except SupabaseError as exc:
                check(exc.code == "network_error" and exc.status == 0, (exc.code, exc.status))
            else:
                raise AssertionError("Netzwerkfehler wurde nicht erkannt")
            passed.append("Fehlerabbildung, Filterpflicht, Namensvalidierung, Netzwerkfehler")

            # --- CLI gegen den Mock-Server
            env = {key: value for key, value in os.environ.items() if not key.startswith("SUPABASE_")}
            env.pop("KKNEKKI_SUPABASE_CONFIG", None)
            env["PYTHONUTF8"] = "1"
            env["PYTHONIOENCODING"] = "utf-8"
            script = ROOT / "scripts" / "check_supabase.py"

            good = subprocess.run(
                [sys.executable, str(script), "--config", str(config_path), "--table", "items", "--json"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                env=env,
                timeout=60,
            )
            check(good.returncode == 0, f"CLI-Exit {good.returncode}: {good.stderr}")
            good_result = json.loads(good.stdout)
            check(good_result["ok"] is True and good_result["tables"]["items"]["ok"] is True, good_result)
            check(good_result["key"] != API_KEY, "CLI darf den Schlüssel nicht ausgeben")

            bad_key_path = tmp_path / "bad-key.json"
            write_config(bad_key_path, url=base, key="falscher-key", timeout=5)
            bad = subprocess.run(
                [sys.executable, str(script), "--config", str(bad_key_path), "--json"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                env=env,
                timeout=60,
            )
            check(bad.returncode == 1, f"CLI-Exit bei falschem Schlüssel: {bad.returncode}")
            bad_result = json.loads(bad.stdout)
            check(bad_result["ok"] is False and bad_result["error"]["status"] == 401, bad_result)

            placeholder_cli = subprocess.run(
                [sys.executable, str(script), "--config", str(placeholder), "--json"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                env=env,
                timeout=60,
            )
            check(placeholder_cli.returncode == 2, f"CLI-Exit bei Platzhaltern: {placeholder_cli.returncode}")
            check(json.loads(placeholder_cli.stdout)["ok"] is False, placeholder_cli.stdout)

            text_cli = subprocess.run(
                [sys.executable, str(script), "--config", str(config_path)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                env=env,
                timeout=60,
            )
            check(text_cli.returncode == 0, f"Text-CLI fehlgeschlagen: {text_cli.stderr}")
            check(API_KEY not in text_cli.stdout + text_cli.stderr, "Text-CLI gibt den Schlüssel aus")
            check("Verbindung: OK" in text_cli.stdout, text_cli.stdout)
            passed.append("CLI: Erfolg, falscher Schlüssel, Platzhalter, maskierte Ausgabe")

            # --- Einsetz-Skript für die GitHub-Pages-Konfiguration (nur in einer Kopie)
            inject_script = ROOT / "scripts" / "inject_supabase_config.py"
            source_config = ROOT / "assets" / "js" / "supabase-config.js"
            inject_target = tmp_path / "supabase-config.js"
            inject_target.write_bytes(source_config.read_bytes())

            def run_inject(url, key):
                inject_env = {name: value for name, value in os.environ.items() if not name.startswith("SUPABASE_")}
                inject_env["PYTHONUTF8"] = "1"
                inject_env["PYTHONIOENCODING"] = "utf-8"
                if url is not None:
                    inject_env["SUPABASE_URL"] = url
                if key is not None:
                    inject_env["SUPABASE_PUBLISHABLE_KEY"] = key
                return subprocess.run(
                    [sys.executable, str(inject_script), "--config", str(inject_target)],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    env=inject_env,
                    timeout=60,
                )

            publishable = "sb_publishable_Ab3dEf6hIj9kLm2nOp5qRs8tUv1wXy4z"
            injected = run_inject(f"{base}/", publishable)
            check(injected.returncode == 0, f"Einsetz-Skript fehlgeschlagen: {injected.stderr}")
            injected_text = inject_target.read_text(encoding="utf-8")
            check(f"export const SUPABASE_URL = '{base}';" in injected_text, "eingesetzte URL fehlt")
            check(
                f"export const SUPABASE_PUBLISHABLE_KEY = '{publishable}';" in injected_text,
                "eingesetzter Publishable Key fehlt",
            )
            check(
                publishable not in injected.stdout + injected.stderr and base not in injected.stdout + injected.stderr,
                "Einsetz-Skript darf die Werte nicht ausgeben",
            )
            check(
                "export function resolveSupabaseBrowserConfig" in injected_text
                and "DEIN-PROJEKT" not in injected_text
                and "DEIN_PUBLISHABLE_KEY" not in injected_text,
                "übrige Konfigurationsdatei beschädigt oder Platzhalter übrig",
            )

            inject_target.write_bytes(source_config.read_bytes())
            rejected_cases = (
                ("Secret-Key", f"{base}/", "sb_secret_test_Ab3dEf6hIj9kLm2nOp5qRs8tUv1wXy4z"),
                ("Platzhalter-Key", f"{base}/", "DEIN_PUBLISHABLE_KEY"),
                ("URL mit Pfad", f"{base}/rest/v1", publishable),
                ("fehlende URL", None, publishable),
                ("fehlender Key", f"{base}/", None),
            )
            for label, url, key in rejected_cases:
                rejected = run_inject(url, key)
                check(rejected.returncode != 0, f"{label} wurde akzeptiert")
                check("FEHLER:" in rejected.stderr, f"{label}: keine Fehlermeldung ({rejected.stderr!r})")
                check(
                    inject_target.read_bytes() == source_config.read_bytes(),
                    f"{label}: Konfigurationsdatei wurde trotz Fehler verändert",
                )
            passed.append("Einsetz-Skript: URL/Key aus Umgebungsvariablen, Secret-/Platzhalterablehnung")
    except Exception:  # noqa: BLE001
        print("FAIL  Supabase-Prüfung", file=sys.stderr)
        traceback.print_exc()
        return 1
    finally:
        server.shutdown()
        server.server_close()

    for label in passed:
        print(f"PASS  {label}")
    print(f"\n{len(passed)} Supabase-Prüfgruppen erfolgreich.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
