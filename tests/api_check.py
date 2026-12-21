#!/usr/bin/env python3
"""Backend-/Sicherheitspruefung der KKNEKKI-App (nur Python-Standardbibliothek).

Startet fuer jeden Lauf einen eigenen Server mit temporaerer SQLite-Datenbank und
prueft Registrierung, Login, Sessions, CSRF, Passwort-Reset, Benutzertrennung,
Sammlungssync, Rate-Limits und Sicherheits-Header.

    python tests/api_check.py
"""

from __future__ import annotations

import http.client
import json
import sys
import tempfile
import threading
import time
from http.cookies import SimpleCookie
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.serve import create_server  # noqa: E402
from server.config import Config  # noqa: E402
from server.db import Database, _SCHEMA_V1  # noqa: E402


class TestFailure(AssertionError):
    pass


def check(condition: bool, message: str) -> None:
    if not condition:
        raise TestFailure(message)


class HttpClient:
    def __init__(self, host: str, port: int) -> None:
        self.host = host
        self.port = port
        self.cookies: dict[str, str] = {}
        self.csrf: str | None = None

    def request(
        self,
        method: str,
        path: str,
        body: dict | None = None,
        *,
        headers: dict[str, str] | None = None,
        send_csrf: bool = True,
        raw_body: bytes | None = None,
        content_type: str = "application/json",
    ):
        conn = http.client.HTTPConnection(self.host, self.port, timeout=15)
        request_headers: dict[str, str] = {"Accept": "application/json"}
        payload = None
        if raw_body is not None:
            payload = raw_body
            request_headers["Content-Type"] = content_type
        elif body is not None:
            payload = json.dumps(body).encode("utf-8")
            request_headers["Content-Type"] = content_type
        if self.cookies:
            request_headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
        if send_csrf and self.csrf and method in {"POST", "PATCH", "PUT", "DELETE"}:
            request_headers["X-CSRF-Token"] = self.csrf
        if headers:
            request_headers.update(headers)
        try:
            conn.request(method, path, body=payload, headers=request_headers)
            response = conn.getresponse()
            raw = response.read()
            status = response.status
            resp_headers = response.getheaders()
        finally:
            conn.close()
        parse_cookies(resp_headers, self.cookies)
        data = None
        if raw:
            try:
                data = json.loads(raw.decode("utf-8"))
            except ValueError:
                data = raw.decode("utf-8", "replace")
        return status, data, dict(resp_headers), raw

    def register(self, username: str, email: str, password: str):
        status, data, headers, _ = self.request(
            "POST", "/api/auth/register", {"username": username, "email": email, "password": password}
        )
        if status in (200, 201) and isinstance(data, dict):
            self.csrf = data.get("csrfToken")
        return status, data, headers

    def login(self, email: str, password: str):
        status, data, headers, _ = self.request("POST", "/api/auth/login", {"email": email, "password": password})
        if status == 200 and isinstance(data, dict):
            self.csrf = data.get("csrfToken")
        return status, data, headers


def parse_cookies(headers_list, jar: dict[str, str]) -> None:
    for name, value in headers_list:
        if name.lower() != "set-cookie":
            continue
        cookie = SimpleCookie()
        cookie.load(value)
        for key, morsel in cookie.items():
            if morsel["max-age"] == "0" or not morsel.value:
                jar.pop(key, None)
            else:
                jar[key] = morsel.value


def start_server(config: Config, root: Path = ROOT):
    server = create_server(config, host="127.0.0.1", port=0, root=root)
    port = server.server_address[1]
    config.base_url = f"http://127.0.0.1:{port}"
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    return server, port, thread


def stop_server(server, thread) -> None:
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)


def main() -> int:
    tmp = tempfile.TemporaryDirectory(prefix="kknekki-api-")
    config = Config()
    config.env = "development"
    config.database_path = Path(tmp.name) / "test.sqlite3"
    config.cookie_secure = None
    config.rate_limit_disabled = False
    server, port, thread = start_server(config)
    passed: list[str] = []

    try:
        # --- 1. Health, Sicherheits-Header, gesperrte Dateien
        client = HttpClient("127.0.0.1", port)
        status, data, headers, _ = client.request("GET", "/api/health")
        check(status == 200 and data["status"] == "ok", f"Health fehlgeschlagen: {status} {data}")
        check(headers.get("Cache-Control") == "no-store", f"API-Cache-Header fehlt: {headers.get('Cache-Control')}")
        check("default-src 'self'" in headers.get("Content-Security-Policy", ""), "CSP fehlt")
        check(headers.get("X-Content-Type-Options") == "nosniff", "nosniff fehlt")
        status, data, _, _ = client.request("GET", "/server/api.py")
        check(status == 404, f"Servercode darf nicht ausgeliefert werden: {status}")
        status, data, _, _ = client.request("GET", "/scripts/serve.py")
        check(status == 404, f"Skripte duerfen nicht ausgeliefert werden: {status}")
        status, data, _, _ = client.request("GET", "/tests/api_check.py")
        check(status == 404, f"Tests duerfen nicht ausgeliefert werden: {status}")
        status, data, _, _ = client.request("GET", "/config/supabase.local.json")
        check(status == 404, f"Lokale Konfiguration darf nicht ausgeliefert werden: {status}")
        status, data, _, _ = client.request("GET", "/config/supabase.example.json")
        check(status == 404, f"Konfigurationsverzeichnis darf nicht ausgeliefert werden: {status}")
        status, data, _, _ = client.request("GET", "/data/products.json")
        check(status == 200, f"Katalog muss erreichbar sein: {status}")
        passed.append("Health, Header, Dateisperren")

        # --- 2. Registrierung inkl. Validierung
        status, data, _, _ = client.request(
            "POST", "/api/auth/register", {"username": "x", "email": "kaputt", "password": "kurz"}
        )
        check(status == 422 and "fieldErrors" in data["error"], f"Validierungsfehler erwartet: {status} {data}")
        check(set(data["error"]["fieldErrors"]) == {"username", "email", "password"}, f"Feldfehler: {data}")

        alice = HttpClient("127.0.0.1", port)
        status, data, headers = alice.register("Alice Test", "Alice@Example.com", "SicheresPasswort123")
        check(status == 201, f"Registrierung fehlgeschlagen: {status} {data}")
        check(data["user"]["username"] == "Alice Test" and data["user"]["email"] == "alice@example.com", f"Nutzer: {data}")
        check("sessionToken" not in data, "Session-Token darf nicht im JSON stehen")
        set_cookies = headers.get("Set-Cookie", "")
        if not set_cookies:
            # dict() ueberschreibt mehrere Set-Cookie-Header; hier direkt aus dem Client pruefen
            set_cookies = ""
        check("kknekki_session" in alice.cookies, f"Session-Cookie fehlt: {alice.cookies}")
        check(alice.csrf and len(alice.csrf) > 20, "CSRF-Token fehlt")
        check(data["user"]["id"] and len(data["user"]["id"]) == 32, f"User-ID unerwartet: {data['user']}")

        # Mehrere Set-Cookie-Header einzeln pruefen (HttpOnly, SameSite, Path)
        raw_client = HttpClient("127.0.0.1", port)
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
        conn.request(
            "POST",
            "/api/auth/register",
            body=json.dumps({"username": "Cookie Prüfer", "email": "cookie@example.com", "password": "SicheresPasswort123"}),
            headers={"Content-Type": "application/json"},
        )
        resp = conn.getresponse()
        cookie_headers = [v for k, v in resp.getheaders() if k.lower() == "set-cookie"]
        resp.read()
        conn.close()
        check(len(cookie_headers) == 1, f"Genau ein Set-Cookie erwartet: {cookie_headers}")
        cookie_line = cookie_headers[0]
        check("HttpOnly" in cookie_line and "SameSite=Lax" in cookie_line and "Path=/" in cookie_line, f"Cookie-Flags: {cookie_line}")
        check("Secure" not in cookie_line, f"Ohne HTTPS darf Secure nicht gesetzt sein: {cookie_line}")
        # Doppelte E-Mail / Benutzername (case-insensitiv)
        dup_mail = HttpClient("127.0.0.1", port)
        status, data, _ = dup_mail.register("Andere Person", "alice@example.com", "SicheresPasswort123")
        check(status == 409 and "email" in data["error"]["fieldErrors"], f"E-Mail-Konflikt: {status} {data}")
        status, data, _ = dup_mail.register("alice test", "neu@example.com", "SicheresPasswort123")
        check(status == 409 and "username" in data["error"]["fieldErrors"], f"Benutzername-Konflikt: {status} {data}")

        # --- 3. Session/me, Login, Logout, CSRF
        status, data, _, _ = alice.request("GET", "/api/auth/me")
        check(status == 200 and data["user"]["username"] == "Alice Test" and data.get("csrfToken"), f"me: {status} {data}")

        anon = HttpClient("127.0.0.1", port)
        status, data, _, _ = anon.request("GET", "/api/auth/me")
        check(status == 200 and data.get("user") is None, f"Anonymes me: {status} {data}")

        bad = HttpClient("127.0.0.1", port)
        status, data, _ = bad.login("alice@example.com", "FalschesPasswort99")
        check(status == 401 and data["error"]["code"] == "invalid_credentials", f"Falscher Login: {status} {data}")

        alice2 = HttpClient("127.0.0.1", port)
        status, data, _ = alice2.login("ALICE@example.com", "SicheresPasswort123")
        check(status == 200 and data["user"]["username"] == "Alice Test", f"Login: {status} {data}")
        check(alice2.cookies != alice.cookies, "Neuer Login muss neues Session-Token ausstellen")

        # Logout ohne CSRF -> 403, mit CSRF -> 200 + Cookie geloescht
        status, data, _, _ = alice2.request("POST", "/api/auth/logout", send_csrf=False)
        check(status == 403 and data["error"]["code"] == "csrf_failed", f"Logout ohne CSRF: {status} {data}")
        status, data, _, _ = alice2.request("POST", "/api/auth/logout")
        check(status == 200 and data.get("ok") is True, f"Logout: {status} {data}")
        check("kknekki_session" not in alice2.cookies, "Cookie muss beim Logout geloescht werden")
        status, data, _, _ = alice2.request("GET", "/api/auth/me")
        check(status == 200 and data.get("user") is None, "Nach Logout muss Session ungueltig sein")
        # Alte Session von alice bleibt gueltig (nur aktuelle beendet)
        status, data, _, _ = alice.request("GET", "/api/auth/me")
        check(status == 200 and data["user"]["username"] == "Alice Test", "Andere Sitzung darf nicht beendet werden")
        passed.append("Registrierung, Login, Session-Cookie, CSRF, Logout")

        # --- 4. Sammlung: Auth-Pflicht, CSRF, Benutzertrennung, Idempotenz, Import
        catalog = json.loads((ROOT / "data" / "products.json").read_text(encoding="utf-8"))
        ids = [product["id"] for product in catalog["products"][:5]]

        status, data, _, _ = anon.request("GET", "/api/collection")
        check(status == 401 and data["error"]["code"] == "authentication_required", f"Gast darf Sammlung nicht lesen: {status} {data}")
        status, data, _, _ = anon.request("POST", "/api/collection/items", {"productId": ids[0]})
        check(status == 401, f"Gast darf nicht speichern: {status} {data}")

        status, data, _, _ = alice.request("POST", "/api/collection/items", {"productId": ids[0]}, send_csrf=False)
        check(status == 403, f"CSRF-Schutz beim Hinzufuegen: {status} {data}")

        status, data, _, _ = alice.request("POST", "/api/collection/items", {"productId": ids[0]})
        check(status == 201 and data["created"] is True and data["item"]["productId"] == ids[0], f"Add: {status} {data}")
        first_added_at = data["item"]["addedAt"]
        time.sleep(0.01)
        status, data, _, _ = alice.request("POST", "/api/collection/items", {"productId": ids[0]})
        check(status == 200 and data["created"] is False and data["item"]["addedAt"] == first_added_at, "Doppeltes Hinzufuegen darf addedAt nicht aendern")

        status, data, _, _ = alice.request("POST", "/api/collection/items", {"productId": "gibt-es-nicht-123"})
        check(status == 422 and data["error"]["code"] == "invalid_product", f"Unbekanntes Produkt: {status} {data}")
        status, data, _, _ = alice.request("POST", "/api/collection/items", {"productId": "../boese"})
        check(status == 422, f"Ungueltige Produkt-ID: {status} {data}")

        status, data, _, _ = alice.request("GET", "/api/collection")
        check(status == 200 and [item["productId"] for item in data["items"]] == [ids[0]], f"Liste A: {status} {data}")

        # Benutzer B
        bob = HttpClient("127.0.0.1", port)
        status, data, _ = bob.register("Bob", "bob@example.com", "AnderesPasswort456")
        check(status == 201, f"Bob-Registrierung: {status} {data}")
        status, data, _, _ = bob.request("GET", "/api/collection")
        check(status == 200 and data["items"] == [], f"Bob darf Alices Eintraege nicht sehen: {status} {data}")
        # Bob versucht Alices Eintrag zu loeschen -> kein Effekt
        status, data, _, _ = bob.request("DELETE", f"/api/collection/items/{ids[0]}")
        check(status == 200 and data["removed"] is False and data["item"] is None, f"Fremdes Loeschen: {status} {data}")
        status, data, _, _ = alice.request("GET", "/api/collection")
        check(status == 200 and len(data["items"]) == 1, "Alices Eintrag muss unveraendert bleiben")

        # Bob fuegt eigenes hinzu; Listen bleiben getrennt
        status, data, _, _ = bob.request("POST", "/api/collection/items", {"productId": ids[1]})
        check(status == 201, f"Bob Add: {status} {data}")
        status, a_items, _, _ = alice.request("GET", "/api/collection")
        status2, b_items, _, _ = bob.request("GET", "/api/collection")
        check([i["productId"] for i in a_items["items"]] == [ids[0]], "A nur eigene Eintraege")
        check([i["productId"] for i in b_items["items"]] == [ids[1]], "B nur eigene Eintraege")

        # Entfernen + Wiederherstellen mit Original-zeit; idempotentes Entfernen
        status, data, _, _ = alice.request("DELETE", f"/api/collection/items/{ids[0]}")
        check(status == 200 and data["removed"] is True and data["item"]["addedAt"] == first_added_at, f"Delete: {status} {data}")
        status, data, _, _ = alice.request("DELETE", f"/api/collection/items/{ids[0]}")
        check(status == 200 and data["removed"] is False, "Delete muss idempotent sein")
        status, data, _, _ = alice.request("POST", "/api/collection/items", {"productId": ids[0], "addedAt": first_added_at})
        check(status == 201 and data["item"]["addedAt"] == first_added_at, f"Restore: {status} {data}")

        # Import (Altbestand) – vorhandene Eintraege bleiben erhalten
        legacy = [
            {"productId": ids[2], "addedAt": "2025-12-01T10:00:00.000Z"},
            {"productId": ids[3], "addedAt": "2025-12-02T11:30:00.000Z"},
            {"productId": ids[0], "addedAt": "2020-01-01T00:00:00.000Z"},
            {"productId": "schlecht!", "addedAt": "2020-01-01T00:00:00.000Z"},
        ]
        status, data, _, _ = alice.request("POST", "/api/collection/import", {"items": legacy})
        check(status == 200 and data["imported"] == 2 and data["count"] == 3, f"Import: {status} {data}")
        status, data, _, _ = alice.request("GET", "/api/collection")
        by_id = {item["productId"]: item for item in data["items"]}
        check(by_id[ids[0]]["addedAt"] == first_added_at, "Import darf vorhandenen Eintrag nicht ueberschreiben")
        check(by_id[ids[2]]["addedAt"] == "2025-12-01T10:00:00.000Z", "Import muss addedAt erhalten")
        b_after = bob.request("GET", "/api/collection")[1]
        check([i["productId"] for i in b_after["items"]] == [ids[1]], "Import darf Bob nicht beeinflussen")
        passed.append("Sammlung: Auth, CSRF, Benutzertrennung, Idempotenz, Import")

        # --- 4b. Wunschliste: eigene Endpunkte, Auth-Pflicht, CSRF, Benutzertrennung, Idempotenz
        status, data, _, _ = anon.request("GET", "/api/wishlist")
        check(status == 401 and data["error"]["code"] == "authentication_required", f"Gast darf Wunschliste nicht lesen: {status} {data}")
        status, data, _, _ = anon.request("POST", "/api/wishlist/items", {"productId": ids[0]})
        check(status == 401, f"Gast darf nicht auf die Wunschliste setzen: {status} {data}")
        status, data, _, _ = anon.request("DELETE", f"/api/wishlist/items/{ids[0]}")
        check(status == 401, f"Gast darf nicht von der Wunschliste entfernen: {status} {data}")

        status, data, _, _ = alice.request("POST", "/api/wishlist/items", {"productId": ids[0]}, send_csrf=False)
        check(status == 403 and data["error"]["code"] == "csrf_failed", f"CSRF beim Wunschlisten-Hinzufuegen: {status} {data}")
        status, data, _, _ = alice.request("DELETE", f"/api/wishlist/items/{ids[0]}", send_csrf=False)
        check(status == 403, f"CSRF beim Wunschlisten-Entfernen: {status} {data}")

        status, data, _, _ = alice.request("POST", "/api/wishlist/items", {"productId": ids[0]})
        check(status == 201 and data["created"] is True and data["item"]["productId"] == ids[0] and data["count"] == 1, f"Wunschliste Add: {status} {data}")
        wish_added_at = data["item"]["addedAt"]
        time.sleep(0.01)
        status, data, _, _ = alice.request("POST", "/api/wishlist/items", {"productId": ids[0]})
        check(
            status == 200 and data["created"] is False and data["item"]["addedAt"] == wish_added_at and data["count"] == 1,
            "Doppeltes Hinzufuegen zur Wunschliste darf weder Duplikat noch neues addedAt erzeugen",
        )

        status, data, _, _ = alice.request("POST", "/api/wishlist/items", {"productId": "gibt-es-nicht-123"})
        check(status == 422 and data["error"]["code"] == "invalid_product", f"Unbekanntes Produkt (Wunschliste): {status} {data}")
        status, data, _, _ = alice.request("POST", "/api/wishlist/items", {"productId": "../boese"})
        check(status == 422, f"Ungueltige Produkt-ID (Wunschliste): {status} {data}")
        status, data, _, _ = alice.request("POST", "/api/wishlist/items", {"productId": ids[0]}, send_csrf=False)
        check(status == 403, "Wunschliste bleibt hinter CSRF geschuetzt")

        status, data, _, _ = alice.request("GET", "/api/wishlist")
        check(
            status == 200 and [item["productId"] for item in data["items"]] == [ids[0]] and data["count"] == 1 and data["updatedAt"] == wish_added_at,
            f"Wunschliste lesen: {status} {data}",
        )

        # Unabhaengig von der Sammlung: ids[0] ist in beiden Listen, Entfernen aus der Wunschliste laesst die Sammlung unberuehrt.
        status, data, _, _ = alice.request("GET", "/api/collection")
        check(status == 200 and set(i["productId"] for i in data["items"]) == {ids[0], ids[2], ids[3]}, "Wunschliste darf Sammlung nicht veraendern")

        # Bob sieht/loescht nichts von Alice und hat eine eigene Wunschliste
        status, data, _, _ = bob.request("GET", "/api/wishlist")
        check(status == 200 and data["items"] == [] and data["count"] == 0, f"Bob darf Alices Wunschliste nicht sehen: {status} {data}")
        status, data, _, _ = bob.request("DELETE", f"/api/wishlist/items/{ids[0]}")
        check(status == 200 and data["removed"] is False and data["item"] is None, f"Fremdes Wunschlisten-Entfernen: {status} {data}")
        status, data, _, _ = bob.request("POST", "/api/wishlist/items", {"productId": ids[1]})
        check(status == 201 and data["count"] == 1, f"Bob Wunschliste Add: {status} {data}")
        alice_list = alice.request("GET", "/api/wishlist")[1]
        bob_list = bob.request("GET", "/api/wishlist")[1]
        check([i["productId"] for i in alice_list["items"]] == [ids[0]], "Alice Wunschliste enthaelt nur eigenen Eintrag")
        check([i["productId"] for i in bob_list["items"]] == [ids[1]], "Bob Wunschliste enthaelt nur eigenen Eintrag")
        bob_collection = bob.request("GET", "/api/collection")[1]
        check([i["productId"] for i in bob_collection["items"]] == [ids[1]], "Wunschliste darf Bobs Sammlung nicht beeinflussen")

        # Entfernen idempotent + Wiederherstellen mit Original-Zeitstempel
        status, data, _, _ = alice.request("DELETE", f"/api/wishlist/items/{ids[0]}")
        check(status == 200 and data["removed"] is True and data["item"]["addedAt"] == wish_added_at and data["count"] == 0, f"Wunschliste Delete: {status} {data}")
        status, data, _, _ = alice.request("DELETE", f"/api/wishlist/items/{ids[0]}")
        check(status == 200 and data["removed"] is False and data["count"] == 0, "Wunschliste Delete muss idempotent sein")
        status, data, _, _ = alice.request("GET", "/api/collection")
        check(status == 200 and set(i["productId"] for i in data["items"]) == {ids[0], ids[2], ids[3]}, "Entfernen aus Wunschliste darf Sammlung nicht veraendern")
        status, data, _, _ = alice.request("POST", "/api/wishlist/items", {"productId": ids[0], "addedAt": wish_added_at})
        check(status == 201 and data["item"]["addedAt"] == wish_added_at, f"Wunschliste Wiederherstellen: {status} {data}")

        # Dauerhaft im Konto: neue Sitzung nach erneutem Login sieht dieselbe Wunschliste
        alice_fresh = HttpClient("127.0.0.1", port)
        status, data, _ = alice_fresh.login("alice@example.com", "SicheresPasswort123")
        check(status == 200, f"Erneuter Login (Wunschliste): {status} {data}")
        status, data, _, _ = alice_fresh.request("GET", "/api/wishlist")
        check(status == 200 and [i["productId"] for i in data["items"]] == [ids[0]], "Wunschliste muss nach erneutem Login erhalten bleiben")

        # Kein Altbestand-Import fuer die Wunschliste
        status, data, _, _ = alice.request("POST", "/api/wishlist/import", {"items": []})
        check(status == 404, f"Wunschliste darf keinen Import-Endpunkt haben: {status} {data}")
        passed.append("Wunschliste: Auth, CSRF, Benutzertrennung, Idempotenz, Unabhaengigkeit von Sammlung")

        # --- 5. Konto: Benutzername aendern, Passwort aendern
        status, data, _, _ = alice.request("PATCH", "/api/account", {"username": "Alice Neu"})
        check(status == 200 and data["user"]["username"] == "Alice Neu", f"Username: {status} {data}")
        status, data, _, _ = bob.request("PATCH", "/api/account", {"username": "alice neu"})
        check(status == 409 and "username" in data["error"]["fieldErrors"], f"Username-Konflikt: {status} {data}")

        alice_other = HttpClient("127.0.0.1", port)
        status, data, _ = alice_other.login("alice@example.com", "SicheresPasswort123")
        check(status == 200, "Zweite Alice-Session")

        status, data, _, _ = alice.request(
            "POST", "/api/auth/change-password", {"currentPassword": "Falsch123", "newPassword": "NeuesPasswort789"}
        )
        check(status == 422 and "currentPassword" in data["error"]["fieldErrors"], f"Falsches Altpasswort: {status} {data}")
        status, data, _, _ = alice.request(
            "POST", "/api/auth/change-password", {"currentPassword": "SicheresPasswort123", "newPassword": "NeuesPasswort789"}
        )
        check(status == 200, f"Passwort aendern: {status} {data}")
        # Aktuelle Session bleibt, andere wird beendet
        check(alice.request("GET", "/api/auth/me")[0] == 200 and alice.request("GET", "/api/auth/me")[1].get("user"), "Aktuelle Session muss bleiben")
        status, data, _, _ = alice_other.request("GET", "/api/auth/me")
        check(status == 200 and data.get("user") is None, "Andere Session muss nach Passwortwechsel ungueltig sein")
        status, data, _ = alice_other.login("alice@example.com", "SicheresPasswort123")
        check(status == 401, "Altes Passwort muss abgelehnt werden")
        status, data, _ = alice_other.login("alice@example.com", "NeuesPasswort789")
        check(status == 200, "Neues Passwort muss funktionieren")

        # --- 6. Passwort-Reset
        status, data, _, _ = anon.request("POST", "/api/auth/forgot-password", {"email": "gibt-es-nicht@example.com"})
        check(status == 200 and "Wenn ein Konto" in data["message"], f"Forgot unbekannt: {status} {data}")
        check("devResetUrl" not in data, "Unbekannte E-Mail darf keinen Reset-Link erhalten")
        msg_unknown = data["message"]

        status, data, _, _ = anon.request("POST", "/api/auth/forgot-password", {"email": "alice@example.com"})
        check(status == 200 and data["message"] == msg_unknown, "Antwort darf kein Konto verraten")
        dev_url = data.get("devResetUrl", "")
        check("/#/passwort-zuruecksetzen?token=" in dev_url, f"Dev-Reset-Link fehlt: {data}")
        token = dev_url.split("token=", 1)[1]
        check(config.base_url in dev_url, f"Reset-Link muss base_url nutzen: {dev_url}")

        # Neuer Link macht alten ungueltig
        status, data2, _, _ = anon.request("POST", "/api/auth/forgot-password", {"email": "alice@example.com"})
        token2 = data2["devResetUrl"].split("token=", 1)[1]
        check(token2 != token, "Neuer Reset-Token")
        status, data, _, _ = anon.request("POST", "/api/auth/reset-password", {"token": token, "password": "ResetPasswort111"})
        check(status == 400 and data["error"]["code"] == "invalid_reset_token", f"Alter Token muss ungueltig sein: {status} {data}")

        status, data, _, _ = anon.request("POST", "/api/auth/reset-password", {"token": "ungueltig", "password": "ResetPasswort111"})
        check(status == 400, "Falscher Token muss abgelehnt werden")
        status, data, _, _ = anon.request("POST", "/api/auth/reset-password", {"token": token2, "password": "kurz"})
        check(status == 422 and "password" in data["error"]["fieldErrors"], "Schwaches Passwort beim Reset")

        status, data, _, _ = anon.request("POST", "/api/auth/reset-password", {"token": token2, "password": "ResetPasswort111"})
        check(status == 200 and "geändert" in data["message"], f"Reset: {status} {data}")
        # Alle Sitzungen beendet
        status, data, _, _ = alice.request("GET", "/api/auth/me")
        check(status == 200 and data.get("user") is None, "Reset muss alle Sitzungen beenden")
        status, data, _, _ = alice_other.request("GET", "/api/auth/me")
        check(status == 200 and data.get("user") is None, "Reset muss alle Sitzungen beenden (2)")
        # Token nur einmal verwendbar
        status, data, _, _ = anon.request("POST", "/api/auth/reset-password", {"token": token2, "password": "NochEinPasswort222"})
        check(status == 400, "Reset-Token darf nur einmal gelten")
        # Alte Passwoerter ungueltig, neues funktioniert, Sammlung unveraendert erhalten
        status, data, _ = alice_other.login("alice@example.com", "NeuesPasswort789")
        check(status == 401, "Vorheriges Passwort muss nach Reset ungueltig sein")
        status, data, _ = alice_other.login("alice@example.com", "ResetPasswort111")
        check(status == 200 and data["user"]["username"] == "Alice Neu", f"Login nach Reset: {status} {data}")
        status, data, _, _ = alice_other.request("GET", "/api/collection")
        check(status == 200 and set(i["productId"] for i in data["items"]) == {ids[0], ids[2], ids[3]}, "Sammlung muss Reset ueberleben")
        passed.append("Kontoeinstellungen, Passwortaenderung, Passwort-Reset, Sammlung bleibt erhalten")

        # --- 7. Weitere Sicherheit: gefaehrliche Pfade, falsche Methoden, JSON-Typen, kaputtes JSON
        status, data, _, _ = anon.request("POST", "/api/auth/login", raw_body=b"{kaputt", content_type="application/json")
        check(status == 400 and data["error"]["code"] == "invalid_json", f"Kaputtes JSON: {status} {data}")
        status, data, _, _ = anon.request("POST", "/api/auth/login", raw_body=b"a=b", content_type="application/x-www-form-urlencoded")
        check(status == 415, f"Form-Content-Type muss abgelehnt werden: {status} {data}")
        status, data, err_headers, _ = anon.request("GET", "/api/auth/login")
        check(status == 405 and "Allow" in err_headers, f"Falsche Methode: {status} {data} {err_headers}")
        status, data, _, _ = anon.request("GET", "/api/unbekannt")
        check(status == 404 and data["error"]["code"] == "not_found", f"404 API: {status} {data}")
        passed.append("JSON-/Methoden-/Pfadvalidierung")

        # --- 8. Rate-Limit (separater Server mit kleinen Limits)
        tmp2 = tempfile.TemporaryDirectory(prefix="kknekki-api-rl-")
        cfg2 = Config()
        cfg2.env = "development"
        cfg2.database_path = Path(tmp2.name) / "rl.sqlite3"
        cfg2.login_fail_max = 2
        cfg2.login_fail_window = 60
        cfg2.register_max = 2
        cfg2.register_window = 60
        cfg2.forgot_ip_max = 2
        cfg2.forgot_email_max = 1
        cfg2.forgot_window = 60
        server2, port2, thread2 = start_server(cfg2)
        try:
            c2 = HttpClient("127.0.0.1", port2)
            c2.register("Limit Eins", "limit1@example.com", "SicheresPasswort123")
            c2.register("Limit Zwei", "limit2@example.com", "SicheresPasswort123")
            status, data, _, _ = c2.request(
                "POST", "/api/auth/register", {"username": "Limit Drei", "email": "limit3@example.com", "password": "SicheresPasswort123"}
            )
            check(status == 429 and data["error"]["code"] == "rate_limited", f"Register-Limit: {status} {data}")

            rl = HttpClient("127.0.0.1", port2)
            for _ in range(2):
                status, data, _ = rl.login("limit1@example.com", "FalschesPasswort1")
                check(status == 401, f"Login-Fehlversuch: {status} {data}")
            status, data, _ = rl.login("limit1@example.com", "FalschesPasswort1")
            check(status == 429, f"Login-Limit nach Fehlversuchen: {status} {data}")
            status, data, _ = rl.login("limit1@example.com", "SicheresPasswort123")
            check(status == 429, "Auch korrektes Passwort ist waehrend des Limits blockiert")
            # Andere E-Mail bleibt moeglich (Limit pro IP+E-Mail)
            status, data, _ = rl.login("limit2@example.com", "SicheresPasswort123")
            check(status == 200, f"Anderes Konto darf nicht blockiert sein: {status} {data}")

            c3 = HttpClient("127.0.0.1", port2)
            c3.csrf = None
            status, data, _, _ = c3.request("POST", "/api/auth/forgot-password", {"email": "limit1@example.com"})
            check(status == 200, f"Forgot 1: {status}")
            status, data, _, _ = c3.request("POST", "/api/auth/forgot-password", {"email": "limit1@example.com"})
            check(status == 429, f"Forgot-Limit pro E-Mail: {status} {data}")
        finally:
            stop_server(server2, thread2)
            tmp2.cleanup()
        passed.append("Rate-Limits (Registrierung, Login, Forgot)")

        # --- 9. Schema-Migration v1 -> v2 (bestehende v1-Datenbank erhaelt wishlist_items, Daten bleiben)
        import sqlite3

        with tempfile.TemporaryDirectory(prefix="kknekki-api-mig-") as mig_dir:
            mig_path = Path(mig_dir) / "v1.sqlite3"
            raw_conn = sqlite3.connect(str(mig_path))
            try:
                raw_conn.executescript(_SCHEMA_V1)
                raw_conn.execute("PRAGMA user_version = 1")
                raw_conn.execute(
                    "INSERT INTO users (id, username, username_norm, email, email_norm, password_hash, created_at, updated_at, password_changed_at) "
                    "VALUES ('u1', 'Alt', 'alt', 'alt@example.com', 'alt@example.com', 'x', '2026-01-01T00:00:00.000Z', '2026-01-01T00:00:00.000Z', '2026-01-01T00:00:00.000Z')"
                )
                raw_conn.execute(
                    "INSERT INTO collection_items (user_id, product_id, added_at, created_at) "
                    "VALUES ('u1', ?, '2026-01-01T00:00:00.000Z', '2026-01-01T00:00:00.000Z')",
                    (ids[0],),
                )
                raw_conn.commit()
            finally:
                raw_conn.close()

            mig_db = Database(mig_path)
            mig_db.initialize()
            with mig_db.connection() as conn:
                check(int(conn.execute("PRAGMA user_version").fetchone()[0]) == 2, "Migration muss user_version auf 2 setzen")
                tables = {row["name"] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
                check({"users", "sessions", "collection_items", "wishlist_items"} <= tables, f"Tabellen nach Migration: {tables}")
                check(conn.execute("SELECT COUNT(*) FROM collection_items").fetchone()[0] == 1, "Migration darf Sammlung nicht verlieren")
                check(conn.execute("SELECT COUNT(*) FROM wishlist_items").fetchone()[0] == 0, "Wunschliste startet nach Migration leer")
                indexes = {row["name"] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'index'")}
                check("idx_wishlist_items_user_added" in indexes, f"Wunschlisten-Index fehlt: {indexes}")
            # Zweiter Start ist idempotent
            Database(mig_path).initialize()
        passed.append("Schema-Migration v1 -> v2 (wishlist_items additiv)")

    finally:
        stop_server(server, thread)
        tmp.cleanup()

    for name in passed:
        print(f"PASS  {name}")
    print(f"\n{len(passed)} API-/Sicherheitsgruppen erfolgreich.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except TestFailure as error:
        print(f"FAIL  {error}", file=sys.stderr)
        raise SystemExit(1)
