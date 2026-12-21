#!/usr/bin/env python3
"""Lokaler App-Server fuer die KKNEKKI-Produktbibliothek (nur Python-Standardbibliothek).

Liefert die statische Website aus und stellt unter ``/api`` ein vollstaendiges
Benutzerkonto-, Session- und Synchronisations-Backend bereit (SQLite).

    python scripts/serve.py
    python scripts/serve.py --port 8765
    python scripts/serve.py --host 127.0.0.1 --port 8080 --open

Konfiguration ueber Umgebungsvariablen (siehe README):
    KKNEKKI_ENV=development|production
    KKNEKKI_DB_PATH=data/kknekki.sqlite3
    KKNEKKI_BASE_URL=https://collection.example.de
    KKNEKKI_SMTP_HOST / _PORT / _USER / _PASSWORD / _FROM
"""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import logging
import os
import posixpath
import socket
import sys
import threading
import webbrowser
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from server.api import MAX_BODY_BYTES, ApiApp, ApiRequest, ApiResponse  # noqa: E402
from server.config import Config  # noqa: E402

NO_CACHE_SUFFIXES = {".html", ".json", ".mjs", ".js", ".css"}
SENSITIVE_PREFIXES = ("/server", "/scripts", "/tests", "/config", "/supabase", "/.git", "/.env")
SENSITIVE_SUFFIXES = (
    ".py",
    ".pyc",
    ".pyo",
    ".sqlite",
    ".sqlite3",
    ".sqlite3-wal",
    ".sqlite3-shm",
    ".db",
    ".db-wal",
    ".db-shm",
    ".log",
)

# Supabase-Verbindungen sind nur im Supabase-Browser-Modus nötig (dann steht in
# assets/js/supabase-config.js eine echte Projekt-URL). Das Python-Backend selbst
# spricht Supabase nur serverseitig an und braucht diese CSP-Ausnahme nicht.
SUPABASE_CONNECT_SRC = "https://*.supabase.co wss://*.supabase.co"

CONTENT_SECURITY_POLICY = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: https://cdn.shopify.com; "
    "font-src 'self'; "
    f"connect-src 'self' {SUPABASE_CONNECT_SRC}; "
    "base-uri 'self'; "
    "form-action 'self'; "
    "frame-ancestors 'none'; "
    "object-src 'none'"
)


class CollectionRequestHandler(http.server.SimpleHTTPRequestHandler):
    """Static-Server + API-Bruecke mit Sicherheits-Headern."""

    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        ".js": "text/javascript; charset=utf-8",
        ".mjs": "text/javascript; charset=utf-8",
        ".json": "application/json; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".html": "text/html; charset=utf-8",
        ".svg": "image/svg+xml",
        ".woff2": "font/woff2",
    }
    server_version = "KKNEKKICollection/2.0"

    # ------------------------------------------------------------ Header/Logs
    def end_headers(self) -> None:
        path = urlsplit(self.path).path
        is_api = path == "/api" or path.startswith("/api/")
        if not is_api:
            buffer = getattr(self, "_headers_buffer", [])
            has_cache_control = any(
                isinstance(line, (bytes, bytearray)) and line.lower().startswith(b"cache-control:")
                for line in buffer
            )
            if not has_cache_control:
                suffix = Path(path).suffix
                if suffix in NO_CACHE_SUFFIXES or path in ("/", ""):
                    self.send_header("Cache-Control", "no-cache, must-revalidate")
                else:
                    self.send_header("Cache-Control", "public, max-age=3600")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        self.send_header("Content-Security-Policy", CONTENT_SECURITY_POLICY)
        forwarded_proto = (self.headers.get("X-Forwarded-Proto") or "").split(",")[0].strip().lower()
        if forwarded_proto == "https":
            self.send_header("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        super().end_headers()

    def log_message(self, format: str, *args) -> None:  # noqa: A002 - Signatur der Basisklasse
        # Ruhige, kompakte Logausgabe ohne Query-Strings (keine Reset-Tokens in Logs).
        try:
            message = format % args
        except Exception:  # noqa: BLE001
            message = str(format)
        sys.stderr.write("  %s - %s\n" % (self.address_string(), message))

    # --------------------------------------------------------------- Dispatch
    def do_GET(self) -> None:  # noqa: N802
        if self._is_api():
            self._handle_api("GET")
            return
        if self._static_allowed():
            super().do_GET()
        else:
            self.send_error(404, "Not Found")

    def do_HEAD(self) -> None:  # noqa: N802
        if self._is_api():
            self._handle_api("GET", head_only=True)
            return
        if self._static_allowed():
            super().do_HEAD()
        else:
            self.send_error(404, "Not Found")

    def do_POST(self) -> None:  # noqa: N802
        if self._is_api():
            self._handle_api("POST")
        else:
            self._method_not_allowed()

    def do_PATCH(self) -> None:  # noqa: N802
        if self._is_api():
            self._handle_api("PATCH")
        else:
            self._method_not_allowed()

    def do_PUT(self) -> None:  # noqa: N802
        if self._is_api():
            self._handle_api("PUT")
        else:
            self._method_not_allowed()

    def do_DELETE(self) -> None:  # noqa: N802
        if self._is_api():
            self._handle_api("DELETE")
        else:
            self._method_not_allowed()

    def do_OPTIONS(self) -> None:  # noqa: N802
        if self._is_api():
            self.send_response(204)
            self.send_header("Allow", "GET, HEAD, POST, PATCH, DELETE, OPTIONS")
            self.send_header("Content-Length", "0")
            self.end_headers()
        else:
            self._method_not_allowed()

    def _method_not_allowed(self) -> None:
        body = json.dumps(
            {"error": {"code": "method_not_allowed", "message": "Diese Methode ist hier nicht erlaubt."}},
            ensure_ascii=False,
        ).encode("utf-8")
        self.send_response(405)
        self.send_header("Allow", "GET, HEAD")
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    # ------------------------------------------------------------- Static-Teil
    def _is_api(self) -> bool:
        path = urlsplit(self.path).path
        return path == "/api" or path.startswith("/api/")

    def _static_allowed(self) -> bool:
        raw_path = unquote(urlsplit(self.path).path)
        normalized = posixpath.normpath("/" + raw_path.lstrip("/"))
        if "\x00" in raw_path:
            return False
        if normalized == "/api" or normalized.startswith("/api/"):
            return False
        for prefix in SENSITIVE_PREFIXES:
            if normalized == prefix or normalized.startswith(prefix + "/"):
                return False
        lower = normalized.lower()
        if lower.endswith(SENSITIVE_SUFFIXES):
            return False
        if any(part.startswith(".") and part not in {".well-known"} for part in normalized.split("/") if part):
            return False
        # Datenbankdatei explizit sperren, auch wenn sie anders heisst.
        db_rel = getattr(self.server, "db_relative_path", None)
        if db_rel and (normalized == db_rel or normalized.startswith(db_rel)):
            return False
        return True

    # ---------------------------------------------------------------- API-Teil
    def _read_body(self) -> bytes | None:
        """Liest den Request-Body bis MAX_BODY_BYTES. None bedeutet: zu gross/ungueltig (Antwort bereits gesendet)."""
        raw_length = self.headers.get("Content-Length")
        if raw_length is None:
            return b""
        try:
            length = int(raw_length)
        except ValueError:
            self._send_api(
                ApiResponse(
                    400,
                    body={"error": {"code": "invalid_request", "message": "Ungültige Content-Length-Angabe."}},
                )
            )
            return None
        if length < 0:
            self._send_api(
                ApiResponse(400, body={"error": {"code": "invalid_request", "message": "Ungültige Anfrage."}})
            )
            return None
        if length > MAX_BODY_BYTES:
            self.close_connection = True
            self._send_api(
                ApiResponse(
                    413,
                    body={"error": {"code": "payload_too_large", "message": "Die Anfrage ist zu groß."}},
                )
            )
            return None
        if length == 0:
            return b""
        return self.rfile.read(length)

    def _handle_api(self, method: str, *, head_only: bool = False) -> None:
        body = self._read_body()
        if body is None:
            return
        headers = {str(key).lower(): str(value) for key, value in self.headers.items()}
        request = ApiRequest(
            method=method,
            path=urlsplit(self.path).path,
            headers=headers,
            body=body,
            client_ip=self.client_address[0] if self.client_address else "127.0.0.1",
            scheme="https" if (headers.get("x-forwarded-proto", "").split(",")[0].strip().lower() == "https") else "http",
        )
        api_app: ApiApp = self.server.api_app
        try:
            response = api_app.handle(request)
        except Exception:  # noqa: BLE001 - letzte Sicherheitsleine
            logging.getLogger("kknekki.server").exception("API-Verarbeitung fehlgeschlagen")
            response = ApiResponse(
                500,
                body={
                    "error": {
                        "code": "internal_error",
                        "message": "Es ist ein unerwarteter Serverfehler aufgetreten. Bitte versuche es erneut.",
                    }
                },
            )
        self._send_api(response, head_only=head_only)

    def _send_api(self, response: ApiResponse, *, head_only: bool = False) -> None:
        payload = b""
        if response.body is not None:
            payload = json.dumps(response.body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(response.status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", response.headers.get("Cache-Control", "no-store"))
        for name, value in response.headers.items():
            if name.lower() in {"content-type", "content-length", "cache-control"}:
                continue
            self.send_header(name, value)
        for cookie in response.cookies:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        if payload and not head_only:
            self.wfile.write(payload)


class ReusableThreadingHTTPServer(http.server.ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


# Cache-Header fuer statische Dateien werden direkt in end_headers ergaenzt.

def find_free_port(host: str, preferred: int, attempts: int = 20) -> int:
    for port in range(preferred, preferred + attempts):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                probe.bind((host, port))
            except OSError:
                continue
            return port
    raise OSError(f"Kein freier Port im Bereich {preferred}-{preferred + attempts - 1} gefunden.")


def create_server(
    config: Config,
    *,
    host: str = "127.0.0.1",
    port: int = 8080,
    root: Path | str | None = None,
) -> ReusableThreadingHTTPServer:
    """Erzeugt den vollstaendigen Server (Statik + API). Fuer Tests direkt nutzbar."""
    root_path = Path(root or config.root).resolve()
    config.root = root_path
    config.database_path = Path(config.database_path).expanduser().resolve()
    if host not in {"127.0.0.1", "localhost", "0.0.0.0", "::", "::1"} or port == 0:
        # base_url wird vom Aufrufer gesetzt; hier nur als Fallback belassen.
        pass
    api_app = ApiApp(config)
    handler = functools.partial(CollectionRequestHandler, directory=str(root_path))
    server = ReusableThreadingHTTPServer((host, port), handler)
    server.api_app = api_app  # type: ignore[attr-defined]
    server.config = config  # type: ignore[attr-defined]
    try:
        db_rel = config.database_path.relative_to(root_path).as_posix()
        server.db_relative_path = "/" + db_rel  # type: ignore[attr-defined]
    except ValueError:
        server.db_relative_path = None  # type: ignore[attr-defined]
    return server


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Lokaler App-Server fuer My KKNEKKI Collection (Website + API).")
    parser.add_argument("--host", default="127.0.0.1", help="Bind-Adresse (Standard: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8080, help="Port (Standard: 8080; naechster freier wird gesucht)")
    parser.add_argument("--open", action="store_true", help="Startseite automatisch im Standardbrowser oeffnen")
    parser.add_argument("--db", default=None, help="Pfad zur SQLite-Datenbank (Standard: data/kknekki.sqlite3)")
    parser.add_argument(
        "--env",
        choices=("development", "production"),
        default=None,
        help="Laufzeitumgebung (Standard: KKNEKKI_ENV oder development)",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s", stream=sys.stderr)
    args = parse_args(argv)

    if not (ROOT / "index.html").is_file():
        print(f"Fehler: index.html wurde nicht in {ROOT} gefunden.", file=sys.stderr)
        return 1

    config = Config()
    if args.env:
        config.env = args.env
    if args.db:
        db_path = Path(args.db).expanduser()
        config.database_path = db_path if db_path.is_absolute() else (Path.cwd() / db_path)

    host = args.host
    try:
        if args.port == 0:
            port = 0
        else:
            port = find_free_port(host, args.port)
    except OSError as error:
        print(f"Fehler: {error}", file=sys.stderr)
        return 1
    if port not in (0, args.port):
        print(f"Hinweis: Port {args.port} ist belegt, verwende {port}.")

    try:
        server = create_server(config, host=host, port=port)
    except OSError as error:
        print(f"Fehler: Server konnte nicht gestartet werden: {error}", file=sys.stderr)
        return 1
    except Exception as error:  # noqa: BLE001
        print(f"Fehler: Backend konnte nicht initialisiert werden: {error}", file=sys.stderr)
        return 1

    actual_port = server.server_address[1]
    display_host = "127.0.0.1" if host in {"0.0.0.0", "::"} else host
    if not os.environ.get("KKNEKKI_BASE_URL"):
        scheme = "https" if (config.cookie_secure is True) else "http"
        base_url = f"{scheme}://{display_host}:{actual_port}"
    else:
        base_url = config.base_url
    # Wichtig: base_url nach Portauswahl setzen, damit Reset-Links stimmen.
    # ApiApp haelt dieselbe Config-Instanz, daher greift die Aenderung ueberall.
    config.base_url = base_url.rstrip("/")

    url = f"{base_url}/"
    print("My KKNEKKI Collection laeuft lokal:")
    print(f"  {url}")
    print(f"  Umgebung: {config.env} · Datenbank: {config.database_path}")
    print(f"  Passwort-Reset: {config.describe_reset_delivery()}")
    if config.is_production and not config.smtp_configured:
        print("  WARNUNG: In Produktion sollte SMTP konfiguriert sein, damit Reset-Links per E-Mail ankommen.")
    print("Beenden mit Strg+C.")
    if args.open:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        print("\nServer wird beendet.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
