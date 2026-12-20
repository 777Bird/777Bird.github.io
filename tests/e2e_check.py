#!/usr/bin/env python3
"""End-to-End-Funktionspruefung fuer My KKNEKKI Collection.

Voraussetzungen:
  * Der lokale Server laeuft, z. B.:  python scripts/serve.py --port 8765
  * Playwright fuer Python ist installiert:  pip install playwright
  * Ein Chromium-basierter Browser ist vorhanden (Chrome/Edge oder Playwright-Chromium).
    Der Pfad kann ueber die Umgebungsvariable KKNEKKI_BROWSER gesetzt werden.

Aufruf:
  python tests/e2e_check.py --base-url http://127.0.0.1:8765
  python tests/e2e_check.py --base-url http://127.0.0.1:8765 --screenshots ./tests/screenshots

Das Skript legt fuer jeden Test einen frischen Browserkontext (leerer LocalStorage,
eigene Cookies) an, prueft die geforderten Funktionen und schlaegt bei Abweichungen fehl.
Konten werden ueber die echte API registriert; die Datenbank des laufenden Servers
(`data/kknekki.sqlite3`) muss dafuer beschreibbar sein. Der Passwort-Reset-Test nutzt
den Entwicklungsmodus (`KKNEKKI_ENV` nicht auf `production`), in dem die API den
Reset-Link als `devResetUrl` zurueckliefert.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import traceback
import unicodedata
import urllib.parse
import uuid
from pathlib import Path

try:
    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import sync_playwright
except ModuleNotFoundError:  # pragma: no cover
    print("Playwright fehlt. Bitte zuerst installieren: pip install playwright", file=sys.stderr)
    raise SystemExit(2)

ROOT = Path(__file__).resolve().parent.parent
CATALOG_PATH = ROOT / "data" / "products.json"
CATALOG = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
PRODUCTS: list[dict] = CATALOG["products"]
PRODUCT_BY_ID = {product["id"]: product for product in PRODUCTS}
OWNER_KEY = "kknekki.collection.v1:local"
UI_KEY = "kknekki.ui.v1"
EMPTY_TITLE = "Deine Sammlung ist noch leer."
EMPTY_TEXT = "Gehe zu Alle Produkte und markiere die Produkte, die du bereits besitzt."
DEFAULT_PASSWORD = "Geheim1234"
HOME_TITLE = "Deine persönliche KKNEKKI-Sammlung"
HOME_LEAD = (
    "Entdecke alle KKNEKKI-Produkte und stelle deine eigene Sammlung zusammen. "
    "Markiere deine Lieblingsstücke und behalte den Überblick über alles, was du bereits besitzt."
)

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


def norm(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def fold(value: str) -> str:
    text = (value or "").lower().replace("ß", "ss")
    text = unicodedata.normalize("NFD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", text).strip()


def expected_ids(*, search="", color="", category="", ownership="", owned_ids=None) -> list[str]:
    owned_ids = owned_ids or set()
    query = fold(search)
    result = []
    for product in PRODUCTS:
        if query and query not in fold(product["name"]):
            continue
        if color == "none":
            if product["colors"]:
                continue
        elif color and color not in product["colors"]:
            continue
        if category and product["category"] != category:
            continue
        if ownership == "owned" and product["id"] not in owned_ids:
            continue
        if ownership == "unowned" and product["id"] in owned_ids:
            continue
        result.append(product["id"])
    return result


def fragment_params(page) -> dict[str, list[str]]:
    fragment = urllib.parse.urlparse(page.url).fragment
    query = fragment.split("?", 1)[1] if "?" in fragment else ""
    return urllib.parse.parse_qs(query, keep_blank_values=True)


def track(page, errors: list[str], allow_console: tuple[str, ...] = ()) -> None:
    def on_page_error(error):
        errors.append(f"pageerror: {error}")

    def on_console(message):
        if message.type != "error":
            return
        text = message.text
        if any(allowed in text for allowed in allow_console):
            return
        errors.append(f"console.error: {text}")

    page.on("pageerror", on_page_error)
    page.on("console", on_console)


def assert_clean(errors: list[str], label: str) -> None:
    if errors:
        raise AssertionError(f"{label}: unerwartete Fehler: {errors}")


def open_context(browser, *, width=1440, height=1000, mobile=False, init_script=None):
    # bypass_csp: Playwrights wait_for_function-Predicates nutzen eval im Seitenkontext;
    # die CSP der App (ohne 'unsafe-eval') wird separat in tests/api_check.py geprueft.
    context = browser.new_context(
        viewport={"width": width, "height": height},
        device_scale_factor=2 if mobile else 1,
        is_mobile=mobile,
        has_touch=mobile,
        locale="de-DE",
        bypass_csp=True,
    )
    if init_script:
        context.add_init_script(init_script)
    return context


def goto_home(page, base: str) -> None:
    page.goto(f"{base}/", wait_until="domcontentloaded")
    page.wait_for_selector("#hero-title")
    page.wait_for_function("document.querySelector('#main-content')?.dataset.view === 'home'")


def goto_products(page, base: str, hash_suffix: str = "") -> None:
    page.goto(f"{base}/#/produkte{hash_suffix}", wait_until="domcontentloaded")
    page.wait_for_selector("[data-product-grid]")
    page.wait_for_function("document.querySelector('#main-content')?.dataset.view === 'products'")


def goto_library(page, base: str, hash_suffix: str = "") -> None:
    page.goto(f"{base}/#/bibliothek{hash_suffix}", wait_until="domcontentloaded")
    page.wait_for_function("document.querySelector('#main-content')?.dataset.view === 'library'")


def goto_wishlist(page, base: str, hash_suffix: str = "") -> None:
    page.goto(f"{base}/#/wunschliste{hash_suffix}", wait_until="domcontentloaded")
    page.wait_for_function("document.querySelector('#main-content')?.dataset.view === 'wishlist'")


def wait_view(page, name: str, timeout: int = 10000) -> None:
    page.wait_for_function(
        "(n) => document.querySelector('#main-content')?.dataset.view === n", arg=name, timeout=timeout
    )


def wait_results(page, *, total=None, visible=None, timeout=8000) -> None:
    page.wait_for_function(
        """([total, visible]) => {
            const el = document.querySelector('[data-results]');
            if (!el) return false;
            if (total !== null && Number(el.dataset.totalMatching) !== total) return false;
            if (visible !== null && Number(el.dataset.visible) !== visible) return false;
            return true;
        }""",
        arg=[total, visible],
        timeout=timeout,
    )


def card_ids(page) -> list[str]:
    return page.locator("[data-product-card]").evaluate_all("els => els.map(el => el.dataset.productId)")


def card_titles(page) -> list[str]:
    titles = page.locator("[data-product-card] .product-card__title, [data-product-card] .product-list-item__title").all_inner_texts()
    return [norm(title) for title in titles]


def storage_snapshot(page, key: str = OWNER_KEY):
    raw = page.evaluate("(key) => localStorage.getItem(key)", key)
    return json.loads(raw) if raw else None


def new_identity(prefix: str = "e2e", password: str = DEFAULT_PASSWORD) -> dict:
    """Eindeutige Testidentitaet, damit sich Testlaeufe in derselben DB nicht stoeren."""
    suffix = uuid.uuid4().hex[:8]
    return {
        "username": f"{prefix} {suffix[:4]}",
        "email": f"{prefix}-{suffix}@example.com",
        "password": password,
    }


def register_via_api(
    context,
    base: str,
    identity: dict | None = None,
    *,
    items: list[dict] | None = None,
    wishlist: list[dict] | None = None,
) -> dict:
    """Registriert ein Konto ueber die echte API; das Session-Cookie landet im Browserkontext."""
    identity = identity or new_identity()
    response = context.request.post(
        f"{base}/api/auth/register",
        data={"username": identity["username"], "email": identity["email"], "password": identity["password"]},
    )
    assert response.ok, f"Registrierung ueber API fehlgeschlagen: {response.status} {response.text()}"
    payload = response.json()
    identity = {**identity, "id": payload["user"]["id"], "csrf": payload["csrfToken"]}
    for item in items or []:
        added = context.request.post(
            f"{base}/api/collection/items",
            data=item,
            headers={"X-CSRF-Token": identity["csrf"]},
        )
        assert added.ok, f"Sammlung konnte nicht vorbefuellt werden: {added.status} {added.text()}"
    for item in wishlist or []:
        added = context.request.post(
            f"{base}/api/wishlist/items",
            data=item,
            headers={"X-CSRF-Token": identity["csrf"]},
        )
        assert added.ok, f"Wunschliste konnte nicht vorbefuellt werden: {added.status} {added.text()}"
    return identity


def login_via_api(context, base: str, identity: dict) -> None:
    response = context.request.post(
        f"{base}/api/auth/login",
        data={"email": identity["email"], "password": identity["password"]},
    )
    assert response.ok, f"Login ueber API fehlgeschlagen: {response.status} {response.text()}"


def api_collection(context, base: str) -> dict:
    response = context.request.get(f"{base}/api/collection")
    assert response.ok, f"Sammlung konnte nicht abgefragt werden: {response.status} {response.text()}"
    return response.json()


def api_wishlist(context, base: str) -> dict:
    response = context.request.get(f"{base}/api/wishlist")
    assert response.ok, f"Wunschliste konnte nicht abgefragt werden: {response.status} {response.text()}"
    return response.json()


def wait_authenticated(page, username: str | None = None) -> None:
    page.wait_for_selector("[data-account-user]")
    if username:
        page.wait_for_function(
            "(name) => document.querySelector('[data-account-username]')?.textContent.trim() === name",
            arg=username,
        )


def click_toggle(page, product_id: str) -> None:
    page.locator(f'[data-product-card][data-product-id="{product_id}"] [data-action="toggle-owned"]').click()


def wait_owned(page, product_id: str, owned: bool = True, timeout: int = 8000) -> None:
    page.wait_for_function(
        """([id, owned]) => {
            const btn = document.querySelector(`[data-product-card][data-product-id="${id}"] [data-action="toggle-owned"]`);
            return btn && btn.getAttribute('aria-pressed') === String(owned);
        }""",
        arg=[product_id, owned],
        timeout=timeout,
    )


def wait_badge(page, count: int, timeout: int = 8000) -> None:
    page.wait_for_function(
        "(count) => document.querySelector('[data-library-count]')?.textContent.trim() === String(count)",
        arg=count,
        timeout=timeout,
    )


def click_wish(page, product_id: str) -> None:
    page.locator(
        f'[data-product-card][data-product-id="{product_id}"] .wish-button[data-action="toggle-wishlist"]'
    ).click()


def wait_wishlisted(page, product_id: str, wishlisted: bool = True, timeout: int = 8000) -> None:
    page.wait_for_function(
        """([id, wishlisted]) => {
            const btn = document.querySelector(`[data-product-card][data-product-id="${id}"] .wish-button[data-action="toggle-wishlist"]`);
            return btn && btn.getAttribute('aria-pressed') === String(wishlisted);
        }""",
        arg=[product_id, wishlisted],
        timeout=timeout,
    )


def wait_wishlist_badge(page, count: int, timeout: int = 8000) -> None:
    page.wait_for_function(
        "(count) => document.querySelector('[data-wishlist-count]')?.textContent.trim() === String(count)",
        arg=count,
        timeout=timeout,
    )


def wishlist_heart(page, product_id: str):
    return page.locator(
        f'[data-product-card][data-product-id="{product_id}"] .wish-button[data-action="toggle-wishlist"]'
    )


def class_list(locator) -> str:
    return locator.get_attribute("class") or ""


def wait_toast(page, contains: str, action: str | None = None, timeout: int = 6000) -> None:
    page.wait_for_function(
        """([text, action]) => {
            const toast = document.querySelector('.toast');
            if (!toast || !toast.textContent.includes(text)) return false;
            if (!action) return true;
            return toast.querySelector('.toast__action')?.textContent.trim() === action;
        }""",
        arg=[contains, action],
        timeout=timeout,
    )


def assert_no_horizontal_overflow(page, label: str) -> None:
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), (
        f"{label}: horizontaler Overflow ({page.evaluate('[document.documentElement.scrollWidth, window.innerWidth]')})"
    )


def box_inside(inner: dict | None, outer: dict | None, tolerance: float = 1.5) -> bool:
    if not inner or not outer:
        return False
    return (
        inner["x"] >= outer["x"] - tolerance
        and inner["y"] >= outer["y"] - tolerance
        and inner["x"] + inner["width"] <= outer["x"] + outer["width"] + tolerance
        and inner["y"] + inner["height"] <= outer["y"] + outer["height"] + tolerance
    )


def is_sorted(page, descending: bool) -> bool:
    return page.evaluate(
        """(descending) => {
            const collator = new Intl.Collator('de', { sensitivity: 'base', numeric: true });
            const names = Array.from(document.querySelectorAll('[data-product-card] .product-card__title, [data-product-card] .product-list-item__title'))
                .map(el => el.textContent.trim());
            for (let i = 1; i < names.length; i += 1) {
                const cmp = collator.compare(names[i - 1], names[i]);
                if (descending ? cmp < 0 : cmp > 0) return false;
            }
            return true;
        }""",
        descending,
    )


def seed_collection(page, base: str, product_ids: list[str], *, added_prefix="2026-01-01T10:00:00.000Z") -> dict:
    """Registriert ein Testkonto und befuellt dessen Sammlung ueber die API."""
    items = []
    for index, product_id in enumerate(product_ids):
        added_at = added_prefix.replace("10:00:00", f"10:00:{index + 10:02d}")
        items.append({"productId": product_id, "addedAt": added_at})
    identity = register_via_api(page.context, base, items=items)
    page.goto(f"{base}/", wait_until="domcontentloaded")
    page.wait_for_selector("#hero-title")
    page.wait_for_function("document.querySelector('#main-content')?.dataset.view === 'home'")
    wait_authenticated(page)
    return identity


def pick_seed_products() -> list[dict]:
    """Fuenf unterschiedliche echte Produkte fuer Bibliothekstests auswaehlen."""
    wanted = [
        lambda p: p["category"] == "slim" and "PINK" in p["colors"],
        lambda p: p["category"] == "slim" and "WHITE" in p["colors"],
        lambda p: p["category"] == "glitter" and "PINK" in p["colors"],
        lambda p: p["category"] == "mix" and "BLUE" in p["colors"],
        lambda p: p["category"] == "accessoires",
    ]
    picked = []
    used = set()
    for predicate in wanted:
        for product in PRODUCTS:
            if product["id"] not in used and predicate(product):
                picked.append(product)
                used.add(product["id"])
                break
    assert len(picked) == 5, "Testdaten fuer die Bibliothek konnten nicht ausgewaehlt werden."
    return picked


# ---------------------------------------------------------------------------
# Test 1: Startseite, Pflichttexte, Navigation, 404
# ---------------------------------------------------------------------------
def test_home_and_navigation(browser, base: str, shots: Path | None) -> None:
    errors: list[str] = []
    context = open_context(browser)
    page = context.new_page()
    track(page, errors)
    try:
        goto_home(page, base)
        page.wait_for_timeout(400)
        assert page.title() == f"{HOME_TITLE} · My KKNEKKI Collection", page.title()
        assert norm(page.locator("#hero-title").inner_text()) == HOME_TITLE
        assert norm(page.locator(".hero__lead").inner_text()) == HOME_LEAD
        assert page.locator('[data-stat="total"]').inner_text() == "716"
        assert page.locator('[data-stat="owned"]').inner_text() == "0"
        assert page.locator('[data-stat="percent"]').inner_text() == "0 %"
        assert norm(page.locator(".site-header .brand").inner_text()) == "My KKNEKKI Collection"
        assert norm(page.locator("[data-account-guest]").inner_text()).split() == ["Anmelden", "Registrieren"]
        nav_labels = [norm(text) for text in page.locator(".nav-link").all_inner_texts()]
        assert nav_labels == ["Startseite", "Alle Produkte", "Meine Bibliothek 0", "Wunschliste 0"], nav_labels
        assert page.locator('.nav-link[data-nav-link="products"]').get_attribute("href") == "#/produkte"
        assert page.locator('.nav-link[data-nav-link="library"]').get_attribute("href") == "#/bibliothek"
        assert page.locator('.nav-link[data-nav-link="wishlist"]').get_attribute("href") == "#/wunschliste"
        assert page.locator("[data-wishlist-count]").first.inner_text() == "0"
        # Keine Shop-Elemente
        body_text = norm(page.locator("body").inner_text()).lower()
        for forbidden in ("in den warenkorb", "zur kasse", "jetzt kaufen", "checkout", "warenkorb ("):
            assert forbidden not in body_text, f"Shop-Begriff gefunden: {forbidden}"
        assert page.locator('[data-action*="cart"], [data-action*="checkout"], .price, [data-price]').count() == 0
        # Echte Produktbilder im Hero
        assert page.locator(".hero-tile img").count() == 2
        assert page.evaluate("Array.from(document.querySelectorAll('.hero-tile img')).every(img => img.complete && img.naturalWidth > 0)")
        if shots:
            page.screenshot(path=str(shots / "01-home-desktop.png"), full_page=True)

        # Navigation: Start -> Produkte -> Start -> Bibliothek (leer)
        page.locator('.nav-link[data-nav-link="products"]').click()
        page.wait_for_selector("[data-product-grid]")
        assert norm(page.locator("h1").inner_text()) == "Alle Produkte"
        assert page.locator('.nav-link[data-nav-link="products"]').get_attribute("aria-current") == "page"
        page.locator('.nav-link[data-nav-link="home"]').click()
        page.wait_for_selector("#hero-title")
        assert norm(page.locator("h1").inner_text()) == HOME_TITLE
        # Als Gast zeigt die Bibliothek den Anmeldehinweis (nichts wird ohne Konto gespeichert).
        page.locator('.nav-link[data-nav-link="library"]').click()
        page.wait_for_selector("[data-library-guest]")
        assert norm(page.locator("h1").inner_text()) == "Meine Bibliothek"
        assert "Melde dich an, um deine Sammlung zu sehen." in norm(page.locator("[data-library-guest]").inner_text())
        assert page.locator("[data-library-empty], [data-library-toolbar]").count() == 0

        # Wunschliste als Gast: eigener Anmeldehinweis, kein leerer Zustand
        page.locator('.nav-link[data-nav-link="wishlist"]').click()
        page.wait_for_selector("[data-wishlist-guest]")
        assert norm(page.locator("h1").inner_text()) == "Wunschliste"
        assert page.locator('.nav-link[data-nav-link="wishlist"]').get_attribute("aria-current") == "page"
        assert "Melde dich an, um deine Wunschliste zu sehen." in norm(page.locator("[data-wishlist-guest]").inner_text())
        assert page.locator('[data-wishlist-guest] a[href="#/anmelden?weiter=%2Fwunschliste"]').count() == 1
        assert page.locator('[data-wishlist-guest] a[href="#/registrieren?weiter=%2Fwunschliste"]').count() == 1
        assert page.locator("[data-wishlist-empty], [data-wishlist-toolbar]").count() == 0

        # Unbekannte Route -> 404 mit Rueckweg
        page.goto(f"{base}/#/gibt-es-nicht", wait_until="domcontentloaded")
        page.wait_for_selector("#notfound-title")
        assert norm(page.locator("#notfound-title").inner_text()) == "Diese Seite gibt es nicht."
        page.locator('.primary-nav .nav-link[data-nav-link="home"]').click()
        page.wait_for_selector("#hero-title")
        assert norm(page.locator("h1").inner_text()) == HOME_TITLE
    finally:
        context.close()
    assert_clean(errors, "Startseite/Navigation")
    print("PASS  Startseite, Pflichttexte, Navigation, 404")


# ---------------------------------------------------------------------------
# Test 2: Alle 716 Produkte, Bilder, Nachladen
# ---------------------------------------------------------------------------
def test_all_products(browser, base: str, shots: Path | None) -> None:
    errors: list[str] = []
    context = open_context(browser)
    page = context.new_page()
    track(page, errors)
    try:
        goto_products(page, base)
        wait_results(page, total=716, visible=24)
        assert page.locator("[data-product-card]").count() == 24
        count_text = norm(page.locator("[data-results-count]").inner_text())
        assert count_text == "716 Produkte in der Kollektion", count_text
        assert page.locator('[data-action="load-more"]').count() == 1
        assert norm(page.locator(".load-more__status").inner_text()) == "24 von 716 Produkten werden angezeigt"
        if shots:
            page.screenshot(path=str(shots / "02-products-desktop.png"))
            page.evaluate("window.scrollTo(0, 640)")
            page.wait_for_timeout(500)
            page.screenshot(path=str(shots / "02b-products-desktop-grid.png"))

        # Schrittweises Nachladen bis alle 716 Karten im DOM sind
        clicks = page.evaluate(
            """() => {
                let clicks = 0;
                while (document.querySelector('[data-action="load-more"]') && clicks < 40) {
                    document.querySelector('[data-action="load-more"]').click();
                    clicks += 1;
                }
                return clicks;
            }"""
        )
        assert clicks == 29, clicks
        wait_results(page, total=716, visible=716)
        ids = card_ids(page)
        assert len(ids) == 716 and len(set(ids)) == 716
        assert set(ids) == set(PRODUCT_BY_ID), "Die angezeigten Produkte weichen vom Katalog ab."
        assert page.locator('[data-action="load-more"]').count() == 0
        assert norm(page.locator("[data-load-more-end]").inner_text()) == "Alle 716 Produkte sind angezeigt"
        # Jede Karte hat Name und Bild
        sample = page.locator("[data-product-card]")
        for index in (0, 1, 100, 350, 715):
            card = sample.nth(index)
            assert norm(card.locator(".product-card__title").inner_text()), f"Karte {index} ohne Titel"
            image = card.locator("img[data-product-image]")
            assert image.count() == 1
            assert image.get_attribute("alt"), f"Karte {index}: Bild ohne Alt-Text"
            assert image.get_attribute("src")
            assert image.get_attribute("srcset")
        # Karten enthalten keine Preisangaben
        cards_text = norm(page.locator("[data-product-grid]").inner_text())
        assert "€" not in cards_text and not re.search(r"\bEUR\b", cards_text)
        assert "Preis" not in cards_text

        # Erste Karte: Modal oeffnen, schliessen
        first_title = norm(sample.first.locator(".product-card__title").inner_text())
        sample.first.locator('[data-action="open-product"]').last.click()
        page.wait_for_selector("dialog.product-modal[open]")
        assert norm(page.locator("#product-modal-title").inner_text()) == first_title
        page.locator('.product-modal [data-action="modal-close"]').click()
        page.wait_for_selector("dialog.product-modal:not([open])", state="attached")
    finally:
        context.close()
    assert_clean(errors, "Alle Produkte")
    print("PASS  Alle 716 Produkte, Bilder, Nachladen")


# ---------------------------------------------------------------------------
# Test 3: Suche, Filter, Sortierung, Deep-Links (Alle Produkte)
# ---------------------------------------------------------------------------
def test_filters_and_sorting(browser, base: str, shots: Path | None) -> None:
    errors: list[str] = []
    context = open_context(browser)
    register_via_api(context, base)
    page = context.new_page()
    track(page, errors)
    try:
        goto_products(page, base)
        wait_authenticated(page)
        wait_results(page, total=716, visible=24)

        # --- Suche mit Debounce, URL-Sync, Clear-Button
        search = page.locator("#products-search")
        search.fill("slim ivory")
        expected_search = expected_ids(search="slim ivory")
        wait_results(page, total=len(expected_search))
        assert expected_search, "Suchbegriff liefert keine Treffer"
        for title in card_titles(page):
            assert "slim ivory" in fold(title), title
        assert fragment_params(page).get("suche") == ["slim ivory"], page.url
        assert page.locator('[data-action="clear-search"]').is_visible()
        chips = norm(page.locator("[data-active-filters]").inner_text())
        assert "Suche: „slim ivory“" in chips, chips
        assert norm(page.locator("[data-results-count]").inner_text()).startswith(f"{len(expected_search)} von 716")

        page.locator('[data-action="clear-search"]').click()
        wait_results(page, total=716, visible=24)
        assert search.input_value() == ""
        assert "suche" not in fragment_params(page)
        assert page.locator("[data-active-filters]").inner_text().strip() == ""
        assert page.evaluate("document.activeElement?.id") == "products-search"

        # --- Farbe + Kategorie kombinieren
        page.select_option("#products-filter-color", "PINK")
        pink = expected_ids(color="PINK")
        wait_results(page, total=len(pink), visible=24)
        assert len(pink) == 118
        assert fragment_params(page).get("farbe") == ["PINK"]
        page.select_option("#products-filter-category", "glitter")
        pink_glitter = expected_ids(color="PINK", category="glitter")
        wait_results(page, total=len(pink_glitter), visible=min(24, len(pink_glitter)))
        assert len(pink_glitter) < len(pink)
        for product_id in card_ids(page):
            product = PRODUCT_BY_ID[product_id]
            assert "PINK" in product["colors"] and product["category"] == "glitter"
        chips_text = norm(page.locator("[data-active-filters]").inner_text())
        assert "Farbe: Pink" in chips_text and "Kategorie: Glitter" in chips_text, chips_text
        if shots:
            page.evaluate("window.scrollTo(0, 0)")
            page.screenshot(path=str(shots / "03-products-filter.png"))

        # --- Bestand: nichts vorhanden -> Empty Results + Filter zuruecksetzen
        page.select_option("#products-filter-ownership", "owned")
        wait_results(page, total=0, visible=0)
        assert norm(page.locator("[data-empty-results] h2").inner_text()) == "Keine Produkte gefunden."
        assert fragment_params(page).get("bestand") == ["owned"]
        page.locator('[data-empty-results] [data-action="reset-filters"]').click()
        wait_results(page, total=716, visible=24)
        assert page.locator("#products-filter-color").input_value() == ""
        assert page.locator("#products-filter-category").input_value() == ""
        assert page.locator("#products-filter-ownership").input_value() == ""
        assert "farbe" not in fragment_params(page) and "kategorie" not in fragment_params(page)

        # --- Deep-Link mit Suche + Farbe + Kategorie + Sortierung
        page.goto(
            f"{base}/#/produkte?suche=slim&farbe=WHITE&kategorie=slim&sort=name-desc",
            wait_until="domcontentloaded",
        )
        page.wait_for_selector("[data-product-grid]")
        expected_deeplink = expected_ids(search="slim", color="WHITE", category="slim")
        wait_results(page, total=len(expected_deeplink), visible=min(24, len(expected_deeplink)))
        assert page.locator("#products-search").input_value() == "slim"
        assert page.locator("#products-filter-color").input_value() == "WHITE"
        assert page.locator("#products-filter-category").input_value() == "slim"
        assert page.locator("#products-filter-sort").input_value() == "name-desc"
        assert is_sorted(page, descending=True), "Deep-Link-Sortierung Z-A ist nicht absteigend"
        for title in card_titles(page):
            assert "slim" in fold(title)

        # --- Sortierungen A-Z, Z-A, Neueste, Bereits in meiner Sammlung
        goto_products(page, base)
        wait_results(page, total=716, visible=24)
        sort_select = page.locator("#products-filter-sort")
        sort_select.select_option("name-asc")
        page.wait_for_function("location.hash.includes('sort=name-asc')")
        assert is_sorted(page, descending=False), "Sortierung A-Z fehlerhaft"
        assert fragment_params(page).get("sort") == ["name-asc"]

        sort_select.select_option("name-desc")
        page.wait_for_function("location.hash.includes('sort=name-desc')")
        assert is_sorted(page, descending=True), "Sortierung Z-A fehlerhaft"

        sort_select.select_option("newest")
        page.wait_for_function("location.hash.includes('sort=newest')")
        newest_expected = sorted(PRODUCTS, key=lambda p: (p["createdAt"], -p["order"]), reverse=True)[:24]
        assert card_ids(page) == [p["id"] for p in newest_expected], "Sortierung Neueste Produkte fehlerhaft"

        sort_select.select_option("owned")
        page.wait_for_function("location.hash.includes('sort=owned')")
        assert fragment_params(page).get("sort") == ["owned"]
        assert card_ids(page)[:2] == [PRODUCTS[0]["id"], PRODUCTS[1]["id"]]

        # Zwei Produkte zur Sammlung hinzufuegen und "Bereits in meiner Sammlung" pruefen
        first_two = [PRODUCTS[0]["id"], PRODUCTS[1]["id"]]
        for product_id in first_two:
            click_toggle(page, product_id)
            page.wait_for_function(
                """(id) => document.querySelector(`[data-product-card][data-product-id="${id}"] [data-action="toggle-owned"]`)?.getAttribute('aria-pressed') === 'true'""",
                arg=product_id,
            )
        wait_badge(page, 2)
        # Bei Sortierung "owned" wird nach dem Markieren neu gerendert: beide markierten Produkte oben.
        page.wait_for_function(
            """() => {
                const cards = Array.from(document.querySelectorAll('[data-product-card]'));
                return cards.length > 0 && cards.slice(0, 2).every(card => card.classList.contains('is-owned'));
            }"""
        )
        first_two_cards = page.locator("[data-product-card]").evaluate_all(
            "els => els.slice(0, 2).map(el => ({ id: el.dataset.productId, owned: el.classList.contains('is-owned') }))"
        )
        assert {item["id"] for item in first_two_cards} == set(first_two)
        assert all(item["owned"] for item in first_two_cards)

        # Bestandsfilter "In meiner Sammlung" + "Noch nicht in meiner Sammlung"
        page.select_option("#products-filter-sort", "empfohlen")
        page.select_option("#products-filter-ownership", "owned")
        wait_results(page, total=2, visible=2)
        assert set(card_ids(page)) == set(first_two)
        assert norm(page.locator("[data-results-count]").inner_text()).startswith("2 von 716")
        page.select_option("#products-filter-ownership", "unowned")
        wait_results(page, total=714, visible=24)
        shown = card_ids(page)
        assert not (set(shown) & set(first_two))

        # Reload mit Query: Zustand bleibt erhalten
        page.select_option("#products-filter-ownership", "owned")
        wait_results(page, total=2, visible=2)
        page.reload(wait_until="domcontentloaded")
        page.wait_for_selector("[data-product-grid]")
        wait_results(page, total=2, visible=2)
        assert page.locator("#products-filter-ownership").input_value() == "owned"
        assert set(card_ids(page)) == set(first_two)
    finally:
        context.close()
    assert_clean(errors, "Suche/Filter/Sortierung")
    print("PASS  Suche, Filter, Sortierung, Deep-Links")


# ---------------------------------------------------------------------------
# Test 4: Sammlung hinzufuegen/entfernen, Bibliothek, Persistenz, Empty State, Undo
# ---------------------------------------------------------------------------
def test_collection_library_persistence(browser, base: str, shots: Path | None) -> None:
    errors: list[str] = []
    context = open_context(browser)
    register_via_api(context, base)
    page = context.new_page()
    track(page, errors)
    try:
        ids = [PRODUCTS[0]["id"], PRODUCTS[1]["id"], PRODUCTS[2]["id"]]
        names = [PRODUCTS[0]["name"], PRODUCTS[1]["name"], PRODUCTS[2]["name"]]
        goto_products(page, base)
        wait_authenticated(page)
        wait_results(page, total=716, visible=24)

        # --- Hinzufuegen: Button-Zustand, Badge, Toast, Datenbank
        for index, product_id in enumerate(ids):
            click_toggle(page, product_id)
            page.wait_for_function(
                """(id) => {
                    const btn = document.querySelector(`[data-product-card][data-product-id="${id}"] [data-action="toggle-owned"]`);
                    return btn && btn.getAttribute('aria-pressed') === 'true';
                }""",
                arg=product_id,
            )
            _ = index
        wait_badge(page, 3)
        for product_id, name in zip(ids, names):
            button = page.locator(f'[data-product-card][data-product-id="{product_id}"] [data-action="toggle-owned"]')
            assert button.get_attribute("aria-pressed") == "true"
            assert norm(button.inner_text()) == "In meiner Sammlung ✓", repr(button.inner_text())
            assert page.get_by_role("button", name="In meiner Sammlung ✓", exact=True).count() >= 3
            assert button.get_attribute("title") and name in button.get_attribute("title")

        snapshot = api_collection(context, base)
        assert snapshot["count"] == 3
        assert {item["productId"] for item in snapshot["items"]} == set(ids)
        assert [item["addedAt"] for item in snapshot["items"]] == sorted(
            (item["addedAt"] for item in snapshot["items"]), reverse=True
        )
        assert all(item.get("addedAt") for item in snapshot["items"])
        assert page.evaluate("(key) => localStorage.getItem(key)", OWNER_KEY) is None
        toast_text = norm(page.locator(".toast").inner_text())
        assert "ist jetzt in deiner Sammlung" in toast_text and "Zur Bibliothek" in toast_text, toast_text

        # --- Bibliothek: nur eigene Produkte, sofort sichtbar, Anzahl
        page.locator('.nav-link[data-nav-link="library"]').click()
        page.wait_for_selector("[data-product-grid]")
        wait_results(page, total=3, visible=3)
        assert set(card_ids(page)) == set(ids)
        assert norm(page.locator("[data-results-count]").inner_text()) == "3 Produkte in deiner Sammlung"
        assert page.locator('[data-library-facts] [data-fact="owned"]').inner_text() == "3"
        assert "3" in norm(page.locator("[data-library-facts]").inner_text())
        for product_id in card_ids(page):
            assert product_id in ids, "Fremdes Produkt in der Bibliothek!"
        if shots:
            page.wait_for_timeout(600)
            page.screenshot(path=str(shots / "04-library-desktop.png"), full_page=True)

        # --- Entfernen aus der Bibliothek + Undo
        removed_id = ids[1]
        click_toggle(page, removed_id)
        page.wait_for_function("document.querySelectorAll('[data-product-card]').length === 2")
        wait_badge(page, 2)
        assert removed_id not in card_ids(page)
        assert norm(page.locator("[data-results-count]").inner_text()) == "2 Produkte in deiner Sammlung"
        assert len(api_collection(context, base)["items"]) == 2
        toast = page.locator(".toast")
        assert "wurde aus deiner Sammlung entfernt" in norm(toast.inner_text())
        assert toast.locator(".toast__action").inner_text().strip() == "Rückgängig"
        toast.locator(".toast__action").click()
        page.wait_for_function("document.querySelectorAll('[data-product-card]').length === 3")
        wait_badge(page, 3)
        assert removed_id in card_ids(page)
        assert len(api_collection(context, base)["items"]) == 3
        page.wait_for_function("document.querySelector('.toast')?.textContent.includes('wieder in deiner Sammlung')")

        # --- Persistenz nach Neuladen und in neuem Tab (gleicher Browserkontext)
        page.reload(wait_until="domcontentloaded")
        page.wait_for_selector("[data-product-grid]")
        wait_results(page, total=3, visible=3)
        assert set(card_ids(page)) == set(ids)
        wait_badge(page, 3)

        page2 = context.new_page()
        track(page2, errors)
        goto_library(page2, base)
        page2.wait_for_selector("[data-product-grid]")
        wait_results(page2, total=3, visible=3)
        assert set(card_ids(page2)) == set(ids)
        wait_badge(page2, 3)
        page2.close()

        # --- In "Alle Produkte" entfernen, dann Bibliothek aktualisiert
        page.goto(f"{base}/#/produkte", wait_until="domcontentloaded")
        page.wait_for_selector("[data-product-grid]")
        click_toggle(page, ids[0])
        page.wait_for_function(
            """(id) => document.querySelector(`[data-product-card][data-product-id="${id}"] [data-action="toggle-owned"]`)?.getAttribute('aria-pressed') === 'false'""",
            arg=ids[0],
        )
        wait_badge(page, 2)
        assert norm(
            page.locator(f'[data-product-card][data-product-id="{ids[0]}"] [data-action="toggle-owned"]').inner_text()
        ) == "Besitze ich"
        page.locator('.nav-link[data-nav-link="library"]').click()
        page.wait_for_selector("[data-product-grid]")
        wait_results(page, total=2, visible=2)
        assert set(card_ids(page)) == {ids[1], ids[2]}

        # --- Alle entfernen -> Empty State (exakte Texte) + Button
        click_toggle(page, ids[1])
        page.wait_for_function("document.querySelectorAll('[data-product-card]').length === 1")
        assert page.locator("[data-library-empty]").count() == 0
        click_toggle(page, ids[2])
        page.wait_for_selector("[data-library-empty]")
        wait_badge(page, 0)
        empty = page.locator("[data-library-empty]")
        assert norm(empty.locator("h2").inner_text()) == EMPTY_TITLE
        assert norm(empty.locator("p:not(.eyebrow)").inner_text()) == EMPTY_TEXT
        cta = empty.locator("a.btn")
        assert norm(cta.inner_text()) == "Produkte entdecken"
        assert cta.get_attribute("href") == "#/produkte"
        assert page.locator("[data-library-toolbar]").count() == 0
        assert page.locator("[data-library-facts] [data-fact='owned']").inner_text() == "0"
        assert page.locator("[data-library-facts] [data-fact='percent']").inner_text() == "0 %"
        assert api_collection(context, base)["items"] == []
        if shots:
            page.screenshot(path=str(shots / "05-library-empty.png"), full_page=True)

        # Empty-State-Button -> Alle Produkte
        cta.click()
        page.wait_for_selector("[data-product-grid]")
        assert norm(page.locator("h1").inner_text()) == "Alle Produkte"
        assert page.locator('[data-product-card]').count() == 24
        assert norm(page.locator('[data-product-card][data-product-id="' + ids[0] + '"] [data-action="toggle-owned"]').inner_text()) == "Besitze ich"
    finally:
        context.close()
    assert_clean(errors, "Sammlung/Bibliothek")
    print("PASS  Hinzufuegen, Entfernen, Bibliothek, Persistenz, Empty State, Undo")


def test_library_empty_initial(browser, base: str, shots: Path | None) -> None:
    errors: list[str] = []
    context = open_context(browser)
    register_via_api(context, base)
    page = context.new_page()
    track(page, errors)
    try:
        goto_library(page, base)
        wait_authenticated(page)
        page.wait_for_selector("[data-library-empty]")
        empty = page.locator("[data-library-empty]")
        assert norm(empty.locator("h2").inner_text()) == EMPTY_TITLE
        assert norm(empty.locator("p:not(.eyebrow)").inner_text()) == EMPTY_TEXT
        assert norm(empty.locator("a.btn").inner_text()) == "Produkte entdecken"
        assert page.locator(".nav-badge").first.inner_text() == "0"
        # Auch bei direktem Aufruf mit Filter-Query bleibt der Empty State sichtbar.
        goto_library(page, base, "?suche=xyz&farbe=PINK")
        page.wait_for_selector("[data-library-empty]")
        assert page.locator("[data-library-toolbar]").count() == 0
    finally:
        context.close()
    assert_clean(errors, "Bibliothek leer")
    print("PASS  Bibliothek: Empty State beim Erstaufruf")


# ---------------------------------------------------------------------------
# Test 5: Bibliothek Suche, Filter, Sortierung, Grid/Liste, Zaehler
# ---------------------------------------------------------------------------
def test_library_tools(browser, base: str, shots: Path | None) -> None:
    errors: list[str] = []
    picked = pick_seed_products()
    picked_ids = [product["id"] for product in picked]
    context = open_context(browser)
    page = context.new_page()
    track(page, errors)
    try:
        seed_collection(page, base, picked_ids)
        goto_library(page, base)
        wait_authenticated(page)
        page.wait_for_selector("[data-product-grid]")
        wait_results(page, total=5, visible=5)
        assert set(card_ids(page)) == set(picked_ids)
        assert norm(page.locator("[data-results-count]").inner_text()) == "5 Produkte in deiner Sammlung"
        # Standard: zuletzt hinzugefuegt (Index 4 zuerst)
        assert card_ids(page)[0] == picked_ids[-1], "Standard-Sortierung 'Zuletzt hinzugefuegt' fehlerhaft"
        assert page.locator("[data-product-card]").count() == 5
        assert page.locator(".nav-badge").first.inner_text() == "5"

        # --- Grid -> Liste, Persistenz der Ansicht
        page.locator('[data-action="set-layout"][data-layout="list"]').click()
        page.wait_for_selector(".product-grid--list")
        assert page.locator(".product-list-item").count() == 5
        assert page.locator(".product-card").count() == 0
        assert page.locator('[data-action="set-layout"][data-layout="list"]').get_attribute("aria-pressed") == "true"
        layout_pref = json.loads(page.evaluate("(key) => localStorage.getItem(key)", UI_KEY))
        assert layout_pref["layout"] == "list"
        if shots:
            page.wait_for_timeout(500)
            page.screenshot(path=str(shots / "06-library-list.png"), full_page=True)
        page.reload(wait_until="domcontentloaded")
        page.wait_for_selector(".product-grid--list")
        wait_results(page, total=5, visible=5)
        assert page.locator(".product-list-item").count() == 5
        # Grid wiederherstellen
        page.locator('[data-action="set-layout"][data-layout="grid"]').click()
        page.wait_for_selector("[data-product-card]")
        assert page.locator(".product-card").count() == 5

        # --- Suche in der Bibliothek
        search = page.locator("#library-search")
        search.fill("slim")
        expected_slim = [p["id"] for p in picked if "slim" in fold(p["name"])]
        wait_results(page, total=len(expected_slim))
        assert len(expected_slim) == 2, expected_slim
        assert set(card_ids(page)) <= set(expected_slim)
        assert fragment_params(page).get("suche") == ["slim"]
        assert norm(page.locator("[data-results-count]").inner_text()).startswith(f"{len(expected_slim)} von 5 Produkten in deiner Sammlung")
        search.fill("")
        wait_results(page, total=5, visible=5)

        # --- Farbe + Kategorie
        page.select_option("#library-filter-color", "PINK")
        pink_owned = [p["id"] for p in picked if "PINK" in p["colors"]]
        wait_results(page, total=len(pink_owned), visible=len(pink_owned))
        assert set(card_ids(page)) == set(pink_owned)
        page.select_option("#library-filter-category", "slim")
        pink_slim = [p["id"] for p in picked if "PINK" in p["colors"] and p["category"] == "slim"]
        wait_results(page, total=len(pink_slim), visible=len(pink_slim))
        assert set(card_ids(page)) == set(pink_slim)
        assert fragment_params(page).get("farbe") == ["PINK"] and fragment_params(page).get("kategorie") == ["slim"]
        chips = norm(page.locator("[data-active-filters]").inner_text())
        assert "Farbe: Pink" in chips and "Kategorie: Slim" in chips, chips

        # --- Keine Treffer in der Bibliothek -> Filter zuruecksetzen
        page.select_option("#library-filter-color", "BLUE")
        wait_results(page, total=0, visible=0)
        assert norm(page.locator("[data-library-no-results] h2").inner_text()) == "Keine Produkte in deiner Sammlung gefunden."
        # Wichtig: der grosse Empty State erscheint nicht, die Sammlung ist ja nicht leer.
        assert page.locator("[data-library-empty]").count() == 0
        page.locator("[data-library-no-results] [data-action='reset-filters']").click()
        wait_results(page, total=5, visible=5)
        assert page.locator("#library-filter-color").input_value() == ""
        assert page.locator("#library-filter-category").input_value() == ""
        assert "farbe" not in fragment_params(page) and "kategorie" not in fragment_params(page)

        # --- Sortierungen
        sort = page.locator("#library-filter-sort")
        sort.select_option("name-asc")
        page.wait_for_function("location.hash.includes('sort=name-asc')")
        assert is_sorted(page, descending=False), "Bibliothek A-Z fehlerhaft"
        sort.select_option("name-desc")
        page.wait_for_function("location.hash.includes('sort=name-desc')")
        assert is_sorted(page, descending=True), "Bibliothek Z-A fehlerhaft"
        sort.select_option("newest")
        page.wait_for_function("location.hash.includes('sort=newest')")
        expected_newest = sorted(picked, key=lambda p: p["createdAt"], reverse=True)
        first_three_dates = [PRODUCT_BY_ID[pid]["createdAt"] for pid in card_ids(page)]
        assert first_three_dates == sorted(first_three_dates, reverse=True)
        assert card_ids(page)[0] == expected_newest[0]["id"]
        sort.select_option("recent")
        page.wait_for_function("!location.hash.includes('sort=')")
        assert card_ids(page)[0] == picked_ids[-1]

        # --- Deep-Link in die Bibliothek (Filter + Sortierung)
        goto_library(page, base, "?farbe=WHITE&sort=name-asc")
        page.wait_for_selector("[data-product-grid]")
        white_owned = [p["id"] for p in picked if "WHITE" in p["colors"]]
        wait_results(page, total=len(white_owned), visible=len(white_owned))
        assert page.locator("#library-filter-color").input_value() == "WHITE"
        assert page.locator("#library-filter-sort").input_value() == "name-asc"
        assert set(card_ids(page)) == set(white_owned)
        # Es werden ausschliesslich eigene Produkte angezeigt (auch bei ungueltigen Query-Werten).
        goto_library(page, base, "?farbe=UNSINN&kategorie=quatsch&sort=foo")
        page.wait_for_selector("[data-product-grid]")
        wait_results(page, total=5, visible=5)
        assert set(card_ids(page)) == set(picked_ids)
        assert page.locator("#library-filter-color").input_value() == ""
        assert page.locator("#library-filter-sort").input_value() == "recent"
    finally:
        context.close()
    assert_clean(errors, "Bibliothek Werkzeuge")
    print("PASS  Bibliothek: Suche, Filter, Sortierung, Grid/Liste, Anzahl")


# ---------------------------------------------------------------------------
# Test 6: Produktdetail-Dialog
# ---------------------------------------------------------------------------
def test_product_modal(browser, base: str, shots: Path | None) -> None:
    errors: list[str] = []
    context = open_context(browser)
    register_via_api(context, base)
    page = context.new_page()
    track(page, errors)
    try:
        goto_products(page, base)
        wait_authenticated(page)
        wait_results(page, total=716, visible=24)
        first_card = page.locator("[data-product-card]").first
        product_id = first_card.get_attribute("data-product-id")
        product = PRODUCT_BY_ID[product_id]
        first_card.locator('[data-action="open-product"]').first.click()
        dialog = page.locator("dialog.product-modal")
        page.wait_for_selector("dialog.product-modal[open]")
        assert norm(dialog.locator("#product-modal-title").inner_text()) == product["name"]
        assert norm(dialog.locator(".product-modal__topline .eyebrow").inner_text()).upper() == CATALOG_CATEGORY_LABEL(product["category"]).upper()
        facts = norm(dialog.locator(".product-modal__facts").inner_text())
        assert product["id"] in facts
        # Die Beschriftungen werden per CSS in Grossbuchstaben dargestellt.
        assert "FARBE" in facts.upper() and "KATEGORIE" in facts.upper(), facts
        main_img = dialog.locator("[data-modal-main] img")
        assert main_img.count() == 1 and "width=1000" in (main_img.get_attribute("src") or "")
        foreign = dialog.locator(".product-modal__external")
        assert foreign.get_attribute("href") == f"https://kknekki.com/products/{product['handle']}"
        assert foreign.get_attribute("target") == "_blank"
        assert "noopener" in (foreign.get_attribute("rel") or "")
        dialog_text = norm(dialog.inner_text()).lower()
        assert "€" not in dialog_text and "warenkorb" in dialog_text  # nur im Disclaimer "kein Warenkorb"
        assert "in den warenkorb" not in dialog_text and "kaufen" not in dialog_text
        assert dialog.locator('[data-action="toggle-owned"]').count() == 1

        # Galerie: zweites Bild (falls vorhanden)
        thumbs = dialog.locator(".product-modal__thumb")
        if thumbs.count() > 1:
            first_src = main_img.get_attribute("src")
            thumbs.nth(1).click()
            page.wait_for_function(
                "(oldSrc) => document.querySelector('[data-modal-main] img')?.getAttribute('src') !== oldSrc",
                arg=first_src,
            )
            second_src = dialog.locator("[data-modal-main] img").get_attribute("src")
            assert second_src != first_src
            assert thumbs.nth(1).get_attribute("aria-pressed") == "true"
            assert thumbs.nth(1).get_attribute("class").find("is-active") >= 0
        if shots:
            page.wait_for_timeout(900)
            page.screenshot(path=str(shots / "07-product-modal-desktop.png"))

        # Besitz im Modal umschalten
        own = dialog.locator('[data-action="toggle-owned"]')
        assert norm(own.inner_text()) == "Besitze ich"
        own.click()
        page.wait_for_function("document.querySelector('dialog.product-modal [data-action=\"toggle-owned\"]')?.getAttribute('aria-pressed') === 'true'")
        own = dialog.locator('[data-action="toggle-owned"]')
        assert norm(own.inner_text()) == "In meiner Sammlung ✓"
        assert "ist Teil deiner persönlichen Sammlung" in norm(dialog.locator("[data-modal-note]").inner_text())
        wait_badge(page, 1)
        assert [item["productId"] for item in api_collection(context, base)["items"]] == [product_id]
        # Karte dahinter wurde ebenfalls aktualisiert
        assert first_card.locator('[data-action="toggle-owned"]').get_attribute("aria-pressed") == "true"
        # Erneuter Klick entfernt wieder
        own.click()
        page.wait_for_function("document.querySelector('dialog.product-modal [data-action=\"toggle-owned\"]')?.getAttribute('aria-pressed') === 'false'")
        assert norm(dialog.locator('[data-action="toggle-owned"]').inner_text()) == "Besitze ich"
        wait_badge(page, 0)
        assert api_collection(context, base)["items"] == []
        assert first_card.locator('[data-action="toggle-owned"]').get_attribute("aria-pressed") == "false"

        # Schliessen per Button, Escape und Backdrop
        dialog.locator('[data-action="modal-close"]').click()
        page.wait_for_function("!document.querySelector('dialog.product-modal')?.open")
        first_card.locator(".product-card__title-button").click()
        page.wait_for_function("document.querySelector('dialog.product-modal')?.open === true")
        page.keyboard.press("Escape")
        page.wait_for_function("!document.querySelector('dialog.product-modal')?.open")
        first_card.locator(".product-card__title-button").click()
        page.wait_for_function("document.querySelector('dialog.product-modal')?.open === true")
        page.mouse.click(5, 5)
        page.wait_for_function("!document.querySelector('dialog.product-modal')?.open")
        assert not page.evaluate("document.documentElement.classList.contains('modal-open')")
    finally:
        context.close()
    assert_clean(errors, "Produktmodal")
    print("PASS  Produktdetail-Dialog (Galerie, Besitz-Toggle, Schliessen)")


def CATALOG_CATEGORY_LABEL(key: str) -> str:
    for entry in CATALOG["facets"]["categories"]:
        if entry["key"] == key:
            return entry["label"]
    return key


# ---------------------------------------------------------------------------
# Test 7: Fehlerbehandlung (Katalogfehler, Bild-Fallback, defekter Speicher, Quota)
# ---------------------------------------------------------------------------
def test_error_handling(browser, base: str, shots: Path | None) -> None:
    # --- Katalog nicht erreichbar -> Fehlerzustand mit "Erneut versuchen"
    errors: list[str] = []
    context = open_context(browser)
    page = context.new_page()
    track(page, errors, allow_console=("Katalog konnte nicht geladen werden", "Failed to load resource", "net::ERR_FAILED"))
    try:
        page.route("**/data/products.json*", lambda route: route.abort())
        page.goto(f"{base}/", wait_until="domcontentloaded")
        page.wait_for_selector(".load-error")
        assert norm(page.locator("#load-error-title").inner_text()) == "Produktdaten konnten nicht geladen werden."
        retry = page.locator('[data-action="retry-load"]')
        assert norm(retry.inner_text()) == "Erneut versuchen"
        page.unroute("**/data/products.json*")
        retry.click()
        page.wait_for_selector("#hero-title")
        assert norm(page.locator("#hero-title").inner_text()) == HOME_TITLE
        assert page.locator('[data-stat="total"]').inner_text() == "716"
    finally:
        context.close()
    assert_clean(errors, "Katalogfehler")

    # --- Alle CDN-Bilder blockiert -> lokaler Platzhalter, keine kaputten Bilder
    errors = []
    context = open_context(browser)
    page = context.new_page()
    track(page, errors, allow_console=("Failed to load resource", "net::ERR_FAILED", "ERR_FAILED"))
    try:
        page.route(re.compile(r"https://cdn\.shopify\.com/.*"), lambda route: route.abort())
        goto_products(page, base)
        wait_results(page, total=716, visible=24)
        # Lazy geladene Bilder unterhalb des Viewports schrittweise zum Laden bringen.
        page.evaluate(
            """async () => {
                for (let y = 0; y <= document.documentElement.scrollHeight; y += 400) {
                    window.scrollTo({ top: y, behavior: 'instant' });
                    await new Promise(resolve => setTimeout(resolve, 50));
                }
                window.scrollTo({ top: 0, behavior: 'instant' });
            }"""
        )
        page.wait_for_timeout(400)
        page.wait_for_function(
            "document.querySelector('[data-product-card] img[data-product-image]')?.dataset.fallbackApplied === 'true'"
        )
        page.wait_for_function(
            """() => {
                const imgs = Array.from(document.querySelectorAll('[data-product-grid] img[data-product-image]'));
                return imgs.length > 0 && imgs.every(img => img.dataset.fallbackApplied === 'true' && img.src.includes('product-placeholder.svg'));
            }"""
        )
        assert page.evaluate(
            "Array.from(document.querySelectorAll('[data-product-grid] img[data-product-image]')).every(img => img.complete && img.naturalWidth > 0)"
        ), "Platzhalterbild wurde nicht geladen"
        assert page.locator("[data-product-grid] img.product-image--fallback").count() == 24
        if shots:
            page.evaluate("window.scrollTo(0, 600)")
            page.wait_for_timeout(300)
            page.screenshot(path=str(shots / "08-image-fallback.png"))
    finally:
        context.close()
    assert_clean(errors, "Bild-Fallback")

    # --- Defekter lokaler Altbestand -> wird als Gast ignoriert, nicht beschaedigt und nicht gespeichert
    errors = []
    context = open_context(browser)
    page = context.new_page()
    track(page, errors)
    try:
        goto_home(page, base)
        page.evaluate("(key) => localStorage.setItem(key, '{kaputtes json!!!')", OWNER_KEY)
        page.reload(wait_until="domcontentloaded")
        page.wait_for_selector("#hero-title")
        page.wait_for_timeout(300)
        assert page.locator("[data-library-count]").first.inner_text() == "0"
        assert page.locator('[data-stat="owned"]').inner_text() == "0"
        assert page.evaluate("(key) => localStorage.getItem(key)", OWNER_KEY) == "{kaputtes json!!!"
        # Als Gast fuehrt "Besitze ich" zum Anmeldehinweis statt zu einem Geistereintrag.
        goto_products(page, base)
        wait_results(page, total=716, visible=24)
        click_toggle(page, PRODUCTS[0]["id"])
        page.wait_for_selector("dialog.auth-prompt[open]")
        assert page.locator('[data-product-card][data-action="toggle-owned"][aria-pressed="true"]').count() == 0
        assert page.locator("[data-library-count]").first.inner_text() == "0"
        page.keyboard.press("Escape")
    finally:
        context.close()
    assert_clean(errors, "Defekter Altbestand")

    # --- Sammlungsserver nicht erreichbar -> Fehlermeldung, keine Geisteraenderungen
    errors = []
    context = open_context(browser)
    register_via_api(context, base, items=[{"productId": PRODUCTS[0]["id"], "addedAt": "2026-01-01T10:00:00.000Z"}])
    page = context.new_page()
    track(page, errors, allow_console=("Sammlung konnte nicht geladen werden", "Sammlung konnte nicht aktualisiert werden", "Failed to load resource"))
    try:
        page.route(
            "**/api/collection",
            lambda route: route.fulfill(
                status=500,
                content_type="application/json",
                body=json.dumps({"error": {"code": "server_error", "message": "Interner Fehler"}}),
            ),
        )
        goto_products(page, base)
        wait_authenticated(page)
        wait_results(page, total=716, visible=24)
        page.wait_for_selector(".toast--error.is-visible", timeout=8000)
        toast = norm(page.locator(".toast--error").inner_text())
        assert "Sammlung konnte nicht geladen werden" in toast, toast
        assert page.locator("[data-library-count]").first.inner_text() == "0"
        # Der Server hat den Eintrag; die App darf ihn ohne Verbindung weder anzeigen noch ueberschreiben.
        assert api_collection(context, base)["count"] == 1
        target = page.locator('[data-action="toggle-owned"][aria-pressed="false"]').first
        target_id = target.get_attribute("data-product-id")
        target.click()
        page.wait_for_function(
            "() => { const t = document.querySelector('.toast--error.is-visible'); return t && t.textContent.includes('Sammlung konnte nicht geladen werden'); }"
        )
        button = page.locator(f'[data-product-card][data-product-id="{target_id}"] [data-action="toggle-owned"]')
        assert norm(button.inner_text()) == "Besitze ich"
        assert button.get_attribute("aria-pressed") == "false"
        assert page.locator("[data-library-count]").first.inner_text() == "0"
        assert set(item["productId"] for item in api_collection(context, base)["items"]) == {PRODUCTS[0]["id"]}
    finally:
        context.close()
    assert_clean(errors, "Sammlungsserver-Fehler")
    print("PASS  Fehlerbehandlung (Katalog, Bilder, defekter Altbestand, Sammlungsserver)")


# ---------------------------------------------------------------------------
# Test 8: Synchronisation zwischen zwei Tabs
# ---------------------------------------------------------------------------
def test_cross_tab_sync(browser, base: str, shots: Path | None) -> None:
    errors: list[str] = []
    context = open_context(browser)
    register_via_api(context, base)
    page1 = context.new_page()
    page2 = context.new_page()
    track(page1, errors)
    track(page2, errors)
    try:
        goto_products(page1, base)
        wait_authenticated(page1)
        wait_results(page1, total=716, visible=24)
        goto_library(page2, base)
        wait_authenticated(page2)
        page2.wait_for_selector("[data-library-empty]")
        wait_badge(page2, 0)

        target_id = PRODUCTS[0]["id"]
        click_toggle(page1, target_id)
        wait_badge(page1, 1)
        page2.wait_for_selector("[data-product-grid]")
        wait_badge(page2, 1)
        assert card_ids(page2) == [target_id]
        assert norm(page2.locator("[data-results-count]").inner_text()) == "1 Produkt in deiner Sammlung"

        # Tab 2 entfernt -> Tab 1 aktualisiert Button und Badge
        click_toggle(page2, target_id)
        page2.wait_for_selector("[data-library-empty]")
        page1.wait_for_function(
            """(id) => document.querySelector(`[data-product-card][data-product-id="${id}"] [data-action="toggle-owned"]`)?.getAttribute('aria-pressed') === 'false'""",
            arg=target_id,
        )
        wait_badge(page1, 0)
        assert norm(page1.locator(f'[data-product-card][data-product-id="{target_id}"] [data-action="toggle-owned"]').inner_text()) == "Besitze ich"
    finally:
        context.close()
    assert_clean(errors, "Tab-Synchronisation")
    print("PASS  Tab-Synchronisation (BroadcastChannel)")


# ---------------------------------------------------------------------------
# Test 9: Responsive Darstellung (Desktop, Tablet, Smartphone) + Screenshots
# ---------------------------------------------------------------------------
def test_responsive(browser, base: str, shots: Path | None) -> None:
    profiles = [
        ("desktop", 1440, 1000, False),
        ("tablet", 820, 1180, True),
        ("iphone", 390, 844, True),
        ("small", 320, 700, True),
    ]
    for label, width, height, mobile in profiles:
        errors: list[str] = []
        context = open_context(browser, width=width, height=height, mobile=mobile)
        page = context.new_page()
        track(page, errors)
        try:
            goto_home(page, base)
            page.wait_for_timeout(900)
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), f"{label}: horizontaler Overflow auf Startseite"
            assert page.locator("#hero-title").is_visible()
            hero_box = page.locator(".hero__visual").bounding_box()
            assert hero_box and hero_box["x"] >= -1 and hero_box["x"] + hero_box["width"] <= width + 1
            if shots and label in ("tablet", "iphone"):
                page.screenshot(path=str(shots / f"09-home-{label}.png"), full_page=True)

            # Mobile-Navigation kompakt
            if width <= 900:
                assert page.locator("[data-nav-toggle]").is_visible()
                assert not page.locator("[data-nav]").is_visible(), f"{label}: Mobile-Nav sollte anfangs geschlossen sein"
                page.locator("[data-nav-toggle]").click()
                page.wait_for_function("document.querySelector('[data-nav-toggle]')?.getAttribute('aria-expanded') === 'true'")
                page.wait_for_timeout(300)
                assert page.locator("[data-nav]").is_visible()
                nav_box = page.locator("[data-nav]").bounding_box()
                assert nav_box and nav_box["x"] >= 0 and nav_box["x"] + nav_box["width"] <= width + 1
                if shots and label == "iphone":
                    page.screenshot(path=str(shots / "09-nav-iphone.png"))
                page.locator('.nav-link[data-nav-link="products"]').click()
                page.wait_for_function("document.querySelector('[data-nav-toggle]')?.getAttribute('aria-expanded') === 'false'")
                # Die Navigation blendet sich mit einer kurzen Transition aus.
                page.locator("[data-nav]").wait_for(state="hidden", timeout=3000)
            else:
                assert not page.locator("[data-nav-toggle]").is_visible()
                assert page.locator("[data-nav]").is_visible()
                page.locator('.nav-link[data-nav-link="products"]').click()

            page.wait_for_selector("[data-product-grid]")
            wait_results(page, total=716, visible=24)
            page.wait_for_timeout(500)
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), f"{label}: horizontaler Overflow auf Produktseite"
            for selector in ("#products-search", "#products-filter-color", "#products-filter-category", "#products-filter-ownership", "#products-filter-sort"):
                box = page.locator(selector).bounding_box()
                assert box and box["x"] >= -1 and box["x"] + box["width"] <= width + 1, f"{label}: {selector} ragt hinaus"
                assert box["height"] >= 40, f"{label}: {selector} zu klein ({box['height']})"
            # Grid-Spalten: Smartphone 2, Tablet 3, Desktop 4 (aus dem gerenderten CSS-Grid)
            cards = page.locator("[data-product-card]")
            columns = page.evaluate(
                "getComputedStyle(document.querySelector('[data-product-grid]')).gridTemplateColumns.split(' ').filter(Boolean).length"
            )
            expected_columns = {1440: 4, 820: 3, 390: 2, 320: 2}[width]
            assert columns == expected_columns, f"{label}: {columns} Spalten, erwartet {expected_columns}"
            if shots and label in ("desktop", "tablet", "iphone", "small"):
                page.evaluate("window.scrollTo(0, 0)")
                page.screenshot(path=str(shots / f"09-products-{label}.png"))
                page.evaluate("window.scrollTo(0, 700)")
                page.wait_for_timeout(500)
                page.screenshot(path=str(shots / f"09-products-{label}-grid.png"))

            # Modal passt ins Viewport und ist bedienbar
            cards.first.locator('[data-action="open-product"]').first.click()
            page.wait_for_selector("dialog.product-modal[open]")
            page.wait_for_timeout(350)
            box = page.locator("dialog.product-modal").bounding_box()
            assert box, f"{label}: Modal nicht sichtbar"
            assert box["x"] >= -1 and box["y"] >= -1 and box["x"] + box["width"] <= width + 1 and box["y"] + box["height"] <= height + 1, f"{label}: Modal ragt hinaus: {box}"
            assert page.locator(".product-modal__close").is_visible()
            assert page.locator(".product-modal [data-action='toggle-owned']").is_visible()
            if shots and label in ("tablet", "iphone"):
                page.screenshot(path=str(shots / f"09-modal-{label}.png"))
            page.locator(".product-modal__close").click()
            page.wait_for_function("!document.querySelector('dialog.product-modal')?.open")

            # Bibliothek (als Gast: Anmeldehinweis) passt ebenfalls
            page.goto(f"{base}/#/bibliothek", wait_until="domcontentloaded")
            page.wait_for_selector("[data-library-guest]")
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), f"{label}: horizontaler Overflow in Bibliothek"
            guest_cta = page.locator("[data-library-guest] a.btn--primary")
            cta_box = guest_cta.bounding_box()
            assert cta_box and cta_box["x"] >= 0 and cta_box["x"] + cta_box["width"] <= width + 1
            if shots and label in ("iphone", "tablet"):
                page.screenshot(path=str(shots / f"09-library-guest-{label}.png"), full_page=True)
        finally:
            context.close()
        assert_clean(errors, f"Responsive {label}")
        print(f"PASS  Responsive {label} ({width}x{height})")


# ---------------------------------------------------------------------------
# Test 10: Katalogdatei (Integritaet, keine Preise, Herkunft)
# ---------------------------------------------------------------------------
def test_catalog_integrity() -> None:
    assert CATALOG["meta"]["schemaVersion"] == 1
    assert CATALOG["meta"]["productCount"] == 716
    assert "kknekki.com/collections/view-all" in CATALOG["meta"]["source"]
    assert CATALOG["meta"].get("syncedAt")
    assert "KKNEKKI" in CATALOG["meta"].get("attribution", "")
    assert len(PRODUCTS) == 716
    assert len({p["id"] for p in PRODUCTS}) == 716
    assert len({p["handle"] for p in PRODUCTS}) == 716
    assert [p["order"] for p in PRODUCTS] == list(range(716))

    forbidden_keys = {"price", "prices", "compare_at_price", "price_min", "price_max", "variants"}

    def walk(value, path="root"):
        if isinstance(value, dict):
            for key, child in value.items():
                assert key.lower() not in forbidden_keys, f"Preis-/Variantenfeld gefunden: {path}.{key}"
                walk(child, f"{path}.{key}")
        elif isinstance(value, list):
            for index, child in enumerate(value):
                walk(child, f"{path}[{index}]")

    walk(CATALOG)
    for product in PRODUCTS:
        for field in ("id", "handle", "name", "category", "colors", "image", "images", "productUrl", "available", "createdAt", "order"):
            assert field in product, f"{product.get('id')}: Feld {field} fehlt"
        assert product["name"] and product["name"] == norm(product["name"])
        assert product["image"] and product["images"], f"{product['id']}: kein Bild"
        assert product["image"] == product["images"][0]["src"]
        assert all(image["src"].startswith("https://cdn.shopify.com/") for image in product["images"])
        assert product["productUrl"].startswith("https://kknekki.com/products/")
        assert isinstance(product["available"], bool)
        assert isinstance(product["colors"], list)
    raw = CATALOG_PATH.read_text(encoding="utf-8")
    assert '"price"' not in raw.lower()
    assert len([p for p in PRODUCTS if not p["available"]]) == 46
    assert len([p for p in PRODUCTS if p["isNew"]]) == 40
    categories = {entry["key"]: entry["count"] for entry in CATALOG["facets"]["categories"]}
    assert sum(categories.values()) == 716
    assert categories["mix"] == 248 and categories["slim"] == 133 and categories["plain"] == 120
    print("PASS  Katalogdatei (716 Produkte, keine Preise, Herkunft/Rechtehinweis)")


# ---------------------------------------------------------------------------
# Test 11: Konto, Registrierung, Anmeldung, Abmeldung, Kontoeinstellungen, Trennung
# ---------------------------------------------------------------------------
def test_auth_account_flow(browser, base: str, shots: Path | None) -> None:
    errors: list[str] = []
    context = open_context(browser)
    page = context.new_page()
    track(page, errors, allow_console=("Failed to load resource",))
    identity = new_identity("konto")
    username = identity["username"]
    email = identity["email"]
    password = identity["password"]
    new_password = "NeuesPass123"
    new_username = f"Neu {uuid.uuid4().hex[:4]}"
    target_id = PRODUCTS[0]["id"]
    other_id = PRODUCTS[1]["id"]
    other_context = None
    try:
        # --- Gastansicht: Kopfzeile, Startseiten-Hinweis, Gast-Bibliothek, AuthPrompt
        goto_home(page, base)
        page.wait_for_selector("[data-account-guest]")
        guest_links = [norm(text) for text in page.locator("[data-account-guest] a").all_inner_texts()]
        assert guest_links == ["Anmelden", "Registrieren"], guest_links
        assert "Synchron in deinem Konto gespeichert" in norm(page.locator(".hero__trust").inner_text())
        assert page.locator(".collection-callout--guest").count() == 1
        assert "Melde dich an" in norm(page.locator(".collection-callout--guest").inner_text())

        goto_library(page, base)
        page.wait_for_selector("[data-library-guest]")
        assert page.locator("[data-library-empty], [data-library-toolbar]").count() == 0
        assert page.locator('[data-library-guest] a[href="#/anmelden?weiter=%2Fbibliothek"]').count() == 1
        assert page.locator('[data-library-guest] a[href="#/registrieren?weiter=%2Fbibliothek"]').count() == 1

        goto_products(page, base)
        wait_results(page, total=716, visible=24)
        click_toggle(page, target_id)
        page.wait_for_selector("dialog.auth-prompt[open]")
        assert norm(page.locator("#auth-prompt-title").inner_text()) == "Speichere deine Sammlung in deinem Konto."
        login_href = page.locator('[data-auth-prompt-link="login"]').get_attribute("href") or ""
        query = urllib.parse.parse_qs(login_href.split("?", 1)[1])
        assert query.get("weiter") == ["/produkte"], login_href
        assert page.locator('[data-product-card][data-action="toggle-owned"][aria-pressed="true"]').count() == 0
        if shots:
            page.screenshot(path=str(shots / "10-guest-auth-prompt.png"))
        page.keyboard.press("Escape")
        page.wait_for_function("() => !document.querySelector('dialog.auth-prompt')?.open")

        # --- Registrierung ueber den Prompt (Rueckkehr zu /produkte)
        click_toggle(page, target_id)
        page.wait_for_selector("dialog.auth-prompt[open]")
        page.locator('[data-auth-prompt-link="register"]').click()
        wait_view(page, "register")
        page.wait_for_selector('[data-auth-form="register"]')
        assert norm(page.locator("#register-title").inner_text()) == "Dein persönliches Konto erstellen"
        form = page.locator('[data-auth-form="register"]')
        form.locator("[data-submit]").click()
        page.wait_for_function(
            "() => { const e = document.querySelector('[data-field-error=\"username\"]'); return e && !e.hidden && e.textContent.trim().length > 0; }"
        )
        page.fill("#register-username", username)
        page.fill("#register-email", email)
        page.fill("#register-password", password)
        page.fill("#register-password-confirm", "AndersPass123")
        form.locator("[data-submit]").click()
        page.wait_for_function(
            "() => { const e = document.querySelector('[data-field-error=\"passwordConfirm\"]'); return e && !e.hidden && e.textContent.includes('stimmen nicht'); }"
        )
        page.locator('[data-field="password"] [data-action="toggle-password"]').click()
        assert page.get_attribute("#register-password", "type") == "text"
        page.locator('[data-field="password"] [data-action="toggle-password"]').click()
        assert page.get_attribute("#register-password", "type") == "password"
        page.fill("#register-password-confirm", password)
        form.locator("[data-submit]").click()
        wait_view(page, "products", timeout=12000)
        wait_authenticated(page, username)
        page.wait_for_selector("[data-product-grid]")
        wait_results(page, total=716, visible=24)
        assert norm(page.locator(".toast").inner_text()).startswith(f"Willkommen, {username}!")

        # --- Eintrag speichern, serverseitig pruefen, Neuladen
        click_toggle(page, target_id)
        wait_owned(page, target_id, True)
        wait_badge(page, 1)
        toast_text = norm(page.locator(".toast").inner_text())
        assert "ist jetzt in deiner Sammlung" in toast_text and "Zur Bibliothek" in toast_text, toast_text
        snapshot = api_collection(context, base)
        assert [item["productId"] for item in snapshot["items"]] == [target_id]
        assert page.evaluate("(key) => localStorage.getItem(key)", OWNER_KEY) is None
        page.reload(wait_until="domcontentloaded")
        wait_view(page, "products")
        wait_authenticated(page, username)
        wait_owned(page, target_id, True)
        wait_badge(page, 1)

        # --- Kontomenue: Collection oeffnen, Kontoeinstellungen, Abmelden
        page.locator("[data-account-toggle]").click()
        page.wait_for_selector("[data-account-menu]:not([hidden])")
        menu_items = [norm(text) for text in page.locator("[data-account-menu] .account-menu__item").all_inner_texts()]
        assert menu_items == ["Collection öffnen", "Kontoeinstellungen", "Abmelden"], menu_items
        assert page.locator("[data-account-menu-name]").inner_text() == username
        assert page.locator("[data-account-menu-email]").inner_text() == email
        if shots:
            page.screenshot(path=str(shots / "11-account-menu.png"))
        page.keyboard.press("Escape")
        page.wait_for_function("() => document.querySelector('[data-account-menu]')?.hidden === true")
        page.locator("[data-account-toggle]").click()
        page.wait_for_selector("[data-account-menu]:not([hidden])")
        page.locator('[data-account-menu] a[href="#/bibliothek"]').click()
        wait_view(page, "library")
        page.wait_for_selector("[data-product-grid]")
        wait_results(page, total=1, visible=1)
        assert card_ids(page) == [target_id]
        page.locator("[data-account-toggle]").click()
        page.wait_for_selector("[data-account-menu]:not([hidden])")
        page.locator('[data-account-menu] a[href="#/konto"]').click()
        wait_view(page, "account")
        page.wait_for_selector("#account-title")
        assert norm(page.locator("#account-title").inner_text()) == "Kontoeinstellungen"
        assert page.locator("[data-account-email]").inner_text() == email
        assert "1 Produkt in deiner Sammlung" in norm(page.locator(".account-head").inner_text())
        if shots:
            page.screenshot(path=str(shots / "12-account-settings.png"), full_page=True)

        # --- Benutzername aendern (Kopfzeile zieht mit)
        page.fill("#account-username", new_username)
        page.locator('[data-account-form="profile"] [data-submit]').click()
        page.wait_for_function(
            "(name) => document.querySelector('[data-account-username]')?.textContent.trim() === name", arg=new_username
        )
        page.wait_for_function(
            "(name) => document.querySelector('[data-account-name]')?.textContent.trim() === name", arg=new_username
        )
        page.wait_for_function(
            "() => { const e = document.querySelector('[data-account-form=\"profile\"] [data-form-success]'); return e && !e.hidden && e.textContent.trim().length > 0; }"
        )
        username = new_username

        # --- Passwort aendern: falsches aktuelles Passwort, dann korrekt
        page.fill("#account-current-password", "FalschPass999")
        page.fill("#account-new-password", new_password)
        page.fill("#account-new-password-confirm", new_password)
        page.locator('[data-account-form="password"] [data-submit]').click()
        page.wait_for_function(
            "() => { const e = document.querySelector('[data-field-error=\"currentPassword\"]'); return e && !e.hidden && e.textContent.trim().length > 0; }"
        )
        assert "nicht korrekt" in page.locator('[data-field-error="currentPassword"]').inner_text()
        page.fill("#account-current-password", password)
        page.locator('[data-account-form="password"] [data-submit]').click()
        page.wait_for_function(
            "() => { const e = document.querySelector('[data-account-form=\"password\"] [data-form-success]'); return e && !e.hidden && e.textContent.trim().length > 0; }"
        )
        password = new_password
        page.reload(wait_until="domcontentloaded")
        wait_view(page, "account")
        wait_authenticated(page, username)

        # --- Abmelden ueber Kontomenue (auf der Kontoseite -> Startseite)
        page.locator("[data-account-toggle]").click()
        page.wait_for_selector("[data-account-menu]:not([hidden])")
        page.locator('[data-action="account-logout"]').click()
        page.wait_for_selector("[data-account-guest]")
        wait_view(page, "home")
        assert "Du wurdest abgemeldet." in norm(page.locator(".toast").inner_text())
        assert page.locator("[data-library-count]").first.inner_text() == "0"
        assert page.locator("[data-wishlist-count]").first.inner_text() == "0"

        # --- Geschuetzte Route als Gast -> Anmeldung mit Rueckkehrziel
        page.goto(f"{base}/#/konto", wait_until="domcontentloaded")
        wait_view(page, "login")
        assert fragment_params(page).get("weiter") == ["/konto"], page.url
        page.wait_for_selector('[data-auth-form="login"]')
        page.fill("#login-email", email)
        page.fill("#login-password", "FalschPass999")
        page.locator('[data-auth-form="login"] [data-submit]').click()
        page.wait_for_function(
            "() => { const e = document.querySelector('[data-auth-form=\"login\"] [data-form-alert]'); return e && !e.hidden && e.textContent.trim().length > 0; }"
        )
        assert "nicht korrekt" in page.locator('[data-auth-form="login"] [data-form-alert]').inner_text()
        page.fill("#login-password", password)
        page.locator('[data-auth-form="login"] [data-submit]').click()
        wait_view(page, "account", timeout=12000)
        wait_authenticated(page, username)
        page.wait_for_selector("#account-title")

        # --- Abmelden ueber Button auf der Kontoseite
        page.locator('[data-action="account-page-logout"]').click()
        page.wait_for_selector("[data-account-guest]")
        wait_view(page, "home")

        # --- Erneute Anmeldung: Sammlung ist noch da; eingeloggte Nutzer werden von /anmelden weggelenkt
        page.goto(f"{base}/#/anmelden?weiter=%2Fbibliothek", wait_until="domcontentloaded")
        wait_view(page, "login")
        page.fill("#login-email", email)
        page.fill("#login-password", password)
        page.locator('[data-auth-form="login"] [data-submit]').click()
        wait_view(page, "library", timeout=12000)
        wait_authenticated(page, username)
        page.wait_for_selector("[data-product-grid]")
        wait_results(page, total=1, visible=1)
        assert card_ids(page) == [target_id]
        page.goto(f"{base}/#/anmelden?weiter=%2Fprodukte", wait_until="domcontentloaded")
        wait_view(page, "products")
        wait_authenticated(page, username)
        wait_owned(page, target_id, True)
        wait_badge(page, 1)

        # --- Zweites Konto im zweiten Browserkontext: strikt getrennte Sammlung
        other_identity = register_via_api(
            (other_context := open_context(browser)),
            base,
            new_identity("anderes"),
            items=[{"productId": other_id, "addedAt": "2026-02-01T10:00:00.000Z"}],
        )
        page2 = other_context.new_page()
        track(page2, errors)
        goto_library(page2, base)
        wait_authenticated(page2, other_identity["username"])
        page2.wait_for_selector("[data-product-grid]")
        wait_results(page2, total=1, visible=1)
        assert card_ids(page2) == [other_id]
        assert target_id not in card_ids(page2)
        wait_badge(page2, 1)
        # Konto 1 sieht weiterhin ausschliesslich sein eigenes Produkt.
        goto_library(page, base)
        wait_authenticated(page, username)
        page.wait_for_selector("[data-product-grid]")
        wait_results(page, total=1, visible=1)
        assert card_ids(page) == [target_id]
        assert [item["productId"] for item in api_collection(context, base)["items"]] == [target_id]
        assert [item["productId"] for item in api_collection(other_context, base)["items"]] == [other_id]
    finally:
        if other_context is not None:
            other_context.close()
        context.close()
    assert_clean(errors, "Konto/Anmeldung")
    print("PASS  Konto: Gast-Prompt, Registrierung, Anmeldung, Abmeldung, Einstellungen, Trennung")


# ---------------------------------------------------------------------------
# Test 12: Lokaler Altbestand wird beim ersten Login ins Konto uebernommen
# ---------------------------------------------------------------------------
def test_legacy_import(browser, base: str, shots: Path | None) -> None:
    errors: list[str] = []
    context = open_context(browser)
    page = context.new_page()
    track(page, errors)
    identity = new_identity("altbestand")
    ids = [PRODUCTS[0]["id"], PRODUCTS[2]["id"]]
    try:
        goto_home(page, base)
        legacy_items = [
            {"productId": ids[0], "addedAt": "2026-01-02T10:00:00.000Z"},
            {"productId": ids[1], "addedAt": "2026-02-03T10:00:00.000Z"},
        ]
        payload = {"version": 1, "ownerId": "local", "updatedAt": "2026-02-03T10:00:00.000Z", "items": legacy_items}
        page.evaluate("([key, value]) => localStorage.setItem(key, value)", [OWNER_KEY, json.dumps(payload)])
        page.locator('[data-account-guest] a[data-auth-link="register"]').click()
        wait_view(page, "register")
        page.wait_for_selector('[data-auth-form="register"]')
        page.fill("#register-username", identity["username"])
        page.fill("#register-email", identity["email"])
        page.fill("#register-password", identity["password"])
        page.fill("#register-password-confirm", identity["password"])
        page.locator('[data-auth-form="register"] [data-submit]').click()
        wait_view(page, "library", timeout=12000)
        wait_authenticated(page, identity["username"])
        page.wait_for_selector("[data-product-grid]")
        wait_results(page, total=2, visible=2, timeout=10000)
        assert set(card_ids(page)) == set(ids)
        page.wait_for_function(
            "() => { const t = document.querySelector('.toast'); return t && t.textContent.includes('aus deinem bisherigen lokalen Speicher'); }"
        )
        assert page.evaluate("(key) => localStorage.getItem(key)", OWNER_KEY) is None
        snapshot = api_collection(context, base)
        by_id = {item["productId"]: item for item in snapshot["items"]}
        assert set(by_id) == set(ids)
        assert by_id[ids[0]]["addedAt"].startswith("2026-01-02T10:00:00")
        assert by_id[ids[1]]["addedAt"].startswith("2026-02-03T10:00:00")
        page.reload(wait_until="domcontentloaded")
        wait_view(page, "library")
        wait_authenticated(page, identity["username"])
        page.wait_for_selector("[data-product-grid]")
        wait_results(page, total=2, visible=2)
        assert set(card_ids(page)) == set(ids)
        if shots:
            page.screenshot(path=str(shots / "13-library-after-legacy-import.png"), full_page=True)
    finally:
        context.close()
    assert_clean(errors, "Altbestand-Import")
    print("PASS  Altbestand: lokale Sammlung einmalig ins Konto uebernommen")


# ---------------------------------------------------------------------------
# Test 13: Geraeteuebergreifender Abgleich (zwei getrennte Browserkontexte)
# ---------------------------------------------------------------------------
def test_device_sync(browser, base: str, shots: Path | None) -> None:
    errors: list[str] = []
    context_a = open_context(browser)
    context_b = open_context(browser, width=390, height=844, mobile=True)
    identity = register_via_api(
        context_a, base, new_identity("geraet"), items=[{"productId": PRODUCTS[0]["id"], "addedAt": "2026-01-01T10:00:00.000Z"}]
    )
    login_via_api(context_b, base, identity)
    page_a = context_a.new_page()
    page_b = context_b.new_page()
    track(page_a, errors)
    track(page_b, errors)
    try:
        first_id, second_id = PRODUCTS[0]["id"], PRODUCTS[1]["id"]
        goto_products(page_a, base)
        wait_authenticated(page_a, identity["username"])
        wait_owned(page_a, first_id, True)
        wait_badge(page_a, 1)
        goto_products(page_b, base)
        wait_authenticated(page_b, identity["username"])
        wait_owned(page_b, first_id, True)
        wait_badge(page_b, 1)

        # Geraet B fuegt hinzu -> Geraet A gleicht beim Fokus ab.
        click_toggle(page_b, second_id)
        wait_owned(page_b, second_id, True)
        wait_badge(page_b, 2)
        page_a.bring_to_front()
        page_a.evaluate("() => window.dispatchEvent(new Event('focus'))")
        wait_badge(page_a, 2, timeout=8000)
        wait_owned(page_a, second_id, True)

        # Geraet A entfernt -> Geraet B gleicht beim Fokus ab.
        click_toggle(page_a, first_id)
        wait_owned(page_a, first_id, False)
        wait_badge(page_a, 1)
        page_b.bring_to_front()
        page_b.evaluate("() => window.dispatchEvent(new Event('focus'))")
        wait_badge(page_b, 1, timeout=8000)
        wait_owned(page_b, first_id, False)
        wait_owned(page_b, second_id, True)
        # Und die Aenderung ist dauerhaft in der Datenbank.
        assert [item["productId"] for item in api_collection(context_a, base)["items"]] == [second_id]
        page_b.reload(wait_until="domcontentloaded")
        wait_view(page_b, "products")
        wait_authenticated(page_b, identity["username"])
        wait_owned(page_b, first_id, False)
        wait_owned(page_b, second_id, True)
        wait_badge(page_b, 1)
    finally:
        context_a.close()
        context_b.close()
    assert_clean(errors, "Geraete-Synchronisation")
    print("PASS  Geraete-Synchronisation: Aenderungen erscheinen auf zweitem Geraet")


# ---------------------------------------------------------------------------
# Test 14: Passwort vergessen/zuruecksetzen (Entwicklungsmodus) + ungueltige Tokens
# ---------------------------------------------------------------------------
def test_password_reset(browser, base: str, shots: Path | None) -> None:
    errors: list[str] = []
    context = open_context(browser)
    identity = register_via_api(
        context, base, new_identity("reset"), items=[{"productId": PRODUCTS[0]["id"], "addedAt": "2026-01-01T10:00:00.000Z"}]
    )
    page = context.new_page()
    track(page, errors, allow_console=("Failed to load resource",))
    new_password = "ResetPass456"
    invalid_context = None
    try:
        page.goto(f"{base}/#/passwort-vergessen", wait_until="domcontentloaded")
        wait_view(page, "forgotPassword")
        page.wait_for_selector('[data-auth-form="forgot"]')
        assert norm(page.locator("#forgot-title").inner_text()) == "Neues Passwort anfordern"
        page.fill("#forgot-email", identity["email"])
        page.locator('[data-auth-form="forgot"] [data-submit]').click()
        page.wait_for_selector("[data-auth-result]")
        assert "Prüfe deine E-Mail-Adresse" in norm(page.locator("[data-auth-result]").inner_text())
        dev_link = page.locator("[data-dev-reset-link]")
        assert dev_link.count() == 1, "Entwicklungslink fehlt"
        href = dev_link.get_attribute("href") or ""
        reset_token = urllib.parse.parse_qs(href.split("?", 1)[1]).get("token", [""])[0]
        assert reset_token, href
        if shots:
            page.screenshot(path=str(shots / "14-forgot-password-result.png"), full_page=True)

        page.locator("[data-dev-reset-link]").click()
        wait_view(page, "resetPassword")
        page.wait_for_selector('[data-auth-form="reset"]')
        assert norm(page.locator("#reset-title").inner_text()) == "Lege ein neues Passwort fest"
        page.fill("#reset-password", new_password)
        page.fill("#reset-password-confirm", "AndersPass456")
        page.locator('[data-auth-form="reset"] [data-submit]').click()
        page.wait_for_function(
            "() => { const e = document.querySelector('[data-field-error=\"passwordConfirm\"]'); return e && !e.hidden && e.textContent.includes('stimmen nicht'); }"
        )
        page.fill("#reset-password-confirm", new_password)
        page.locator('[data-auth-form="reset"] [data-submit]').click()
        page.wait_for_selector("#reset-success-title", timeout=10000)
        assert norm(page.locator("#reset-success-title").inner_text()) == "Passwort geändert"
        # Nach dem Zuruecksetzen ist man abgemeldet.
        page.wait_for_selector("[data-account-guest]")

        page.locator(".auth-result__actions a", has_text="Jetzt anmelden").click()
        wait_view(page, "login")
        page.wait_for_selector('[data-auth-form="login"]')
        page.fill("#login-email", identity["email"])
        page.fill("#login-password", identity["password"])
        page.locator('[data-auth-form="login"] [data-submit]').click()
        page.wait_for_function(
            "() => { const e = document.querySelector('[data-auth-form=\"login\"] [data-form-alert]'); return e && !e.hidden && e.textContent.includes('nicht korrekt'); }"
        )
        page.fill("#login-password", new_password)
        page.locator('[data-auth-form="login"] [data-submit]').click()
        wait_view(page, "library", timeout=12000)
        wait_authenticated(page, identity["username"])
        page.wait_for_selector("[data-product-grid]")
        wait_results(page, total=1, visible=1)
        assert card_ids(page) == [PRODUCTS[0]["id"]]
        identity["password"] = new_password

        # --- Fehlender, ungueltiger und bereits verwendeter Token
        invalid_context = open_context(browser, width=390, height=844, mobile=True)
        page_inv = invalid_context.new_page()
        track(page_inv, errors, allow_console=("Failed to load resource",))
        page_inv.goto(f"{base}/#/passwort-zuruecksetzen", wait_until="domcontentloaded")
        wait_view(page_inv, "resetPassword")
        page_inv.wait_for_selector("#reset-invalid-title")
        assert norm(page_inv.locator("#reset-invalid-title").inner_text()) == "Link ungültig oder abgelaufen"
        assert page_inv.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
        if shots:
            page_inv.screenshot(path=str(shots / "15-reset-invalid-mobile.png"), full_page=True)

        page_inv.goto(
            f"{base}/#/passwort-zuruecksetzen?token={urllib.parse.quote(reset_token)}", wait_until="domcontentloaded"
        )
        wait_view(page_inv, "resetPassword")
        page_inv.wait_for_selector('[data-auth-form="reset"]')
        page_inv.fill("#reset-password", "NochEinPass789")
        page_inv.fill("#reset-password-confirm", "NochEinPass789")
        page_inv.locator('[data-auth-form="reset"] [data-submit]').click()
        page_inv.wait_for_selector("#reset-invalid-title", timeout=10000)
        assert "ungültig oder abgelaufen" in norm(page_inv.locator(".auth-card--result").inner_text()).lower()
    finally:
        if invalid_context is not None:
            invalid_context.close()
        context.close()
    assert_clean(errors, "Passwort-Reset")
    print("PASS  Passwort vergessen/zuruecksetzen (Entwicklungsmodus, ungueltige Tokens)")


# ---------------------------------------------------------------------------
# Test 15: Ablaufende Sitzung (Passwortaenderung auf anderem Geraet) -> 401 -> Prompt
# ---------------------------------------------------------------------------
def test_session_expiry(browser, base: str, shots: Path | None) -> None:
    errors: list[str] = []
    context_a = open_context(browser)
    context_b = open_context(browser, width=390, height=844, mobile=True)
    identity = register_via_api(
        context_a, base, new_identity("session"), items=[{"productId": PRODUCTS[0]["id"], "addedAt": "2026-01-01T10:00:00.000Z"}]
    )
    login_via_api(context_b, base, identity)
    page_a = context_a.new_page()
    page_b = context_b.new_page()
    track(page_a, errors, allow_console=("Failed to load resource",))
    track(page_b, errors)
    third_password = "DrittPass789"
    try:
        first_id, second_id = PRODUCTS[0]["id"], PRODUCTS[1]["id"]
        goto_products(page_a, base)
        wait_authenticated(page_a, identity["username"])
        wait_owned(page_a, first_id, True)
        wait_badge(page_a, 1)

        # Geraet B aendert das Passwort -> alle anderen Sitzungen werden beendet.
        page_b.goto(f"{base}/#/konto", wait_until="domcontentloaded")
        wait_view(page_b, "account")
        wait_authenticated(page_b, identity["username"])
        page_b.wait_for_selector("#account-title")
        page_b.fill("#account-current-password", identity["password"])
        page_b.fill("#account-new-password", third_password)
        page_b.fill("#account-new-password-confirm", third_password)
        page_b.locator('[data-account-form="password"] [data-submit]').click()
        page_b.wait_for_function(
            "() => { const e = document.querySelector('[data-account-form=\"password\"] [data-form-success]'); return e && !e.hidden && e.textContent.trim().length > 0; }"
        )
        identity["password"] = third_password

        # Geraet A: naechste Sammlungsaktion laeuft in 401 -> Gastzustand, Hinweis, Prompt
        click_toggle(page_a, second_id)
        page_a.wait_for_selector("dialog.auth-prompt[open]", timeout=10000)
        page_a.wait_for_selector("[data-account-guest]", timeout=10000)
        page_a.wait_for_function(
            "() => { const t = document.querySelector('.toast'); return t && t.textContent.includes('Sitzung ist abgelaufen'); }"
        )
        assert page_a.locator("[data-library-count]").first.inner_text() == "0"
        assert page_a.locator('[data-product-card][data-action="toggle-owned"][aria-pressed="true"]').count() == 0
        assert "Deine Sitzung ist abgelaufen. Bitte melde dich erneut an." in norm(page_a.locator(".toast").inner_text())
        if shots:
            page_a.screenshot(path=str(shots / "16-session-expired.png"))
        page_a.keyboard.press("Escape")
        page_a.wait_for_function("() => !document.querySelector('dialog.auth-prompt')?.open")

        # Geraet B bleibt mit seiner aktuellen Sitzung angemeldet.
        page_b.reload(wait_until="domcontentloaded")
        wait_view(page_b, "account")
        wait_authenticated(page_b, identity["username"])
        page_b.wait_for_selector("#account-title")

        # Geraet A meldet sich mit dem neuen Passwort erneut an; Sammlung ist wieder da.
        page_a.locator('[data-account-guest] a[data-auth-link="login"]').click()
        wait_view(page_a, "login")
        page_a.wait_for_selector('[data-auth-form="login"]')
        page_a.fill("#login-email", identity["email"])
        page_a.fill("#login-password", third_password)
        page_a.locator('[data-auth-form="login"] [data-submit]').click()
        wait_view(page_a, "products", timeout=12000)
        wait_authenticated(page_a, identity["username"])
        wait_owned(page_a, first_id, True)
        wait_badge(page_a, 1)
        assert [item["productId"] for item in api_collection(context_a, base)["items"]] == [first_id]
    finally:
        context_a.close()
        context_b.close()
    assert_clean(errors, "Sitzungsablauf")
    print("PASS  Sitzungsablauf: 401 fuehrt zu Gastzustand, Hinweis und erneuter Anmeldung")


# ---------------------------------------------------------------------------
# Test 16: Wunschliste – Gast-Prompt, Herz-Toggle, Toast/Undo, Detail, Seite, Leerzustand, Login
# ---------------------------------------------------------------------------
def test_wishlist_toggle_and_persistence(browser, base: str, shots: Path | None) -> None:
    errors: list[str] = []
    context = open_context(browser)
    page = context.new_page()
    track(page, errors)
    try:
        ids = [PRODUCTS[0]["id"], PRODUCTS[2]["id"], PRODUCTS[3]["id"]]
        names = [PRODUCTS[0]["name"], PRODUCTS[2]["name"], PRODUCTS[3]["name"]]
        first_id, first_name = ids[0], names[0]

        # --- Gast: Herz oeffnet den Anmeldehinweis fuer die Wunschliste, nichts wird gespeichert
        goto_products(page, base)
        wait_results(page, total=716, visible=24)
        hearts = page.locator('[data-product-card] .wish-button[data-action="toggle-wishlist"]')
        assert hearts.count() == 24, hearts.count()
        first_card = page.locator(f'[data-product-card][data-product-id="{first_id}"]')
        heart = wishlist_heart(page, first_id)
        assert heart.get_attribute("aria-pressed") == "false"
        assert "is-active" not in class_list(heart)
        assert "is-wishlisted" not in class_list(first_card)
        assert "zur Wunschliste hinzufügen" in (heart.get_attribute("aria-label") or "")
        assert first_name in (heart.get_attribute("aria-label") or "")
        # Herz sitzt innerhalb der Karte oben rechts in der Bildflaeche.
        card_box = first_card.bounding_box()
        heart_box = heart.bounding_box()
        assert card_box and heart_box and box_inside(heart_box, card_box), (card_box, heart_box)
        assert heart_box["width"] >= 39 and heart_box["height"] >= 39, heart_box

        heart.click()
        page.wait_for_selector("dialog.auth-prompt[open]")
        assert norm(page.locator("#auth-prompt-title").inner_text()) == "Speichere deine Wunschliste in deinem Konto."
        prompt = norm(page.locator("dialog.auth-prompt").inner_text())
        assert f"„{first_name}“ kannst du auf deine Wunschliste setzen" in prompt, prompt
        assert "nichts auf deine Wunschliste setzen" in prompt, prompt
        login_href = page.locator('[data-auth-prompt-link="login"]').get_attribute("href") or ""
        register_href = page.locator('[data-auth-prompt-link="register"]').get_attribute("href") or ""
        assert login_href.startswith("#/anmelden?") and urllib.parse.parse_qs(login_href.split("?", 1)[1]).get("weiter") == ["/produkte"], login_href
        assert register_href.startswith("#/registrieren?") and urllib.parse.parse_qs(register_href.split("?", 1)[1]).get("weiter") == ["/produkte"], register_href
        assert heart.get_attribute("aria-pressed") == "false"
        assert page.locator("[data-wishlist-count]").first.inner_text() == "0"
        if shots:
            page.screenshot(path=str(shots / "16-wishlist-guest-prompt.png"))
        page.keyboard.press("Escape")
        page.wait_for_function("() => !document.querySelector('dialog.auth-prompt')?.open")

        # --- Konto anlegen, Seite neu laden (jetzt angemeldet)
        identity = register_via_api(context, base)
        page.reload(wait_until="domcontentloaded")
        wait_view(page, "products")
        wait_authenticated(page, identity["username"])
        wait_results(page, total=716, visible=24)
        wait_wishlist_badge(page, 0)

        # --- Hinzufuegen: gefuelltes Herz, dezente Animation, Badge, Toast, Datenbank
        heart = wishlist_heart(page, first_id)
        heart.click()
        wait_wishlisted(page, first_id, True)
        heart = wishlist_heart(page, first_id)
        assert "is-active" in class_list(heart) and "is-popping" in class_list(heart), class_list(heart)
        assert "is-wishlisted" in class_list(first_card)
        assert "von der Wunschliste entfernen" in (heart.get_attribute("aria-label") or "")
        assert "von der Wunschliste entfernen" in (heart.get_attribute("title") or "")
        animation = page.evaluate(
            """(id) => getComputedStyle(document.querySelector(
                `[data-product-card][data-product-id="${id}"] .wish-button__icon`
            )).animationName""",
            first_id,
        )
        assert animation == "heart-pop", animation
        wait_wishlist_badge(page, 1)
        wait_toast(page, f"„{first_name}“ wurde zu deiner Wunschliste hinzugefügt.", "Zur Wunschliste")
        snapshot = api_wishlist(context, base)
        assert snapshot["count"] == 1 and [item["productId"] for item in snapshot["items"]] == [first_id], snapshot
        added_at = snapshot["items"][0]["addedAt"]
        assert api_collection(context, base)["count"] == 0
        assert page.evaluate("(key) => localStorage.getItem(key)", OWNER_KEY) is None

        # --- Entfernen mit Toast + Rueckgaengig (Original-Zeitstempel bleibt)
        heart.click()
        wait_wishlisted(page, first_id, False)
        heart = wishlist_heart(page, first_id)
        assert "is-active" not in class_list(heart) and "is-popping" not in class_list(heart), class_list(heart)
        assert "zur Wunschliste hinzufügen" in (heart.get_attribute("aria-label") or "")
        wait_wishlist_badge(page, 0)
        wait_toast(page, f"„{first_name}“ wurde von deiner Wunschliste entfernt.", "Rückgängig")
        assert api_wishlist(context, base)["count"] == 0
        page.locator(".toast__action").click()
        wait_wishlisted(page, first_id, True)
        wait_wishlist_badge(page, 1)
        wait_toast(page, f"„{first_name}“ ist wieder auf deiner Wunschliste.")
        restored = api_wishlist(context, base)
        assert [item["productId"] for item in restored["items"]] == [first_id]
        assert restored["items"][0]["addedAt"] == added_at, restored

        # --- Zwei weitere Produkte: keine Duplikate, eigenstaendige Zeitstempel
        for index in (1, 2):
            click_wish(page, ids[index])
            wait_wishlisted(page, ids[index], True)
            wait_wishlist_badge(page, index + 1)
            wait_toast(page, f"„{names[index]}“ wurde zu deiner Wunschliste hinzugefügt.", "Zur Wunschliste")
            time.sleep(0.06)
        snapshot = api_wishlist(context, base)
        assert snapshot["count"] == 3 and set(item["productId"] for item in snapshot["items"]) == set(ids), snapshot
        assert len({item["productId"] for item in snapshot["items"]}) == 3
        assert api_collection(context, base)["count"] == 0

        # --- Listenansicht: Herz pro Zeile, Entfernen/Wiederherstellen
        page.locator('[data-action="set-layout"][data-layout="list"]').click()
        page.wait_for_function("document.querySelectorAll('.product-list-item').length === 24")
        assert page.locator(".product-list-item [data-action='toggle-wishlist']").count() == 24
        for product_id in ids:
            assert wishlist_heart(page, product_id).get_attribute("aria-pressed") == "true"
        click_wish(page, ids[1])
        wait_wishlisted(page, ids[1], False)
        wait_wishlist_badge(page, 2)
        wait_toast(page, f"„{names[1]}“ wurde von deiner Wunschliste entfernt.", "Rückgängig")
        click_wish(page, ids[1])
        wait_wishlisted(page, ids[1], True)
        wait_wishlist_badge(page, 3)
        wait_toast(page, f"„{names[1]}“ wurde zu deiner Wunschliste hinzugefügt.", "Zur Wunschliste")
        page.locator('[data-action="set-layout"][data-layout="grid"]').click()
        page.wait_for_function("document.querySelectorAll('.product-card').length === 24")
        for product_id in ids:
            assert wishlist_heart(page, product_id).get_attribute("aria-pressed") == "true", product_id

        # --- Produktdetail: Herz neben "Besitze ich", Zustand in beide Richtungen
        card = page.locator(f'[data-product-card][data-product-id="{first_id}"]')
        card.locator('[data-action="open-product"]').first.click()
        page.wait_for_selector("dialog.product-modal[open]")
        page.wait_for_timeout(450)  # Oeffnungsanimation des Dialogs abwarten (Groesse/Grenzen)
        dialog = page.locator("dialog.product-modal")
        modal_heart = dialog.locator('.product-modal__action-row .wish-button--modal[data-action="toggle-wishlist"]')
        assert dialog.locator(".product-modal__action-row [data-action='toggle-owned']").count() == 1
        assert modal_heart.count() == 1
        assert modal_heart.get_attribute("aria-pressed") == "true" and "is-active" in class_list(modal_heart)
        mbox = modal_heart.bounding_box()
        assert mbox and mbox["width"] >= 49 and mbox["height"] >= 49, mbox
        modal_heart.click()
        page.wait_for_function(
            "() => document.querySelector('dialog.product-modal .wish-button--modal')?.getAttribute('aria-pressed') === 'false'"
        )
        wait_wishlisted(page, first_id, False)
        wait_wishlist_badge(page, 2)
        wait_toast(page, f"„{first_name}“ wurde von deiner Wunschliste entfernt.", "Rückgängig")
        assert page.locator("dialog.product-modal[open]").count() == 1
        assert api_wishlist(context, base)["count"] == 2
        modal_heart.click()
        page.wait_for_function(
            "() => document.querySelector('dialog.product-modal .wish-button--modal')?.getAttribute('aria-pressed') === 'true'"
        )
        wait_wishlisted(page, first_id, True)
        wait_wishlist_badge(page, 3)
        wait_toast(page, f"„{first_name}“ wurde zu deiner Wunschliste hinzugefügt.", "Zur Wunschliste")
        if shots:
            page.wait_for_timeout(450)
            page.screenshot(path=str(shots / "16-product-modal-wishlist.png"))
        dialog.locator('[data-action="modal-close"]').click()
        page.wait_for_function("!document.querySelector('dialog.product-modal')?.open")

        def recent_ids() -> list[str]:
            items = api_wishlist(context, base)["items"]
            return [item["productId"] for item in sorted(items, key=lambda item: item["addedAt"], reverse=True)]

        # --- Toast-Aktion "Zur Wunschliste" fuehrt auf die Unterseite
        page.locator(".toast__action").click()
        wait_view(page, "wishlist")
        page.wait_for_selector("[data-wishlist-toolbar]")
        wait_results(page, total=3, visible=3)
        assert len(set(recent_ids())) == 3
        assert card_ids(page) == recent_ids(), (card_ids(page), recent_ids())

        # --- Wunschliste-Seite: Aufbau, Fakten, Karten, Entfernen-Buttons, Rueckweg
        assert page.title() == "Wunschliste · My KKNEKKI Collection", page.title()
        assert norm(page.locator("h1").inner_text()) == "Wunschliste"
        assert norm(page.locator(".page-head .eyebrow").text_content()) == "Deine Favoriten"
        assert "dauerhaft in deinem Konto gespeichert" in norm(page.locator(".page-head__lead").inner_text())
        back = page.locator("[data-wishlist-back]")
        assert back.count() == 1 and back.get_attribute("href") == "#/produkte"
        assert "Zur Produktübersicht" in norm(back.inner_text())
        nav_link = page.locator('.nav-link[data-nav-link="wishlist"]')
        assert nav_link.get_attribute("aria-current") == "page" and "is-active" in class_list(nav_link)
        assert page.locator('[data-wishlist-facts] [data-fact="wishlist"]').inner_text() == "3"
        facts_text = norm(page.locator("[data-wishlist-facts]").inner_text())
        assert "3 Produkte auf deiner Wunschliste" in facts_text and "716 Produkten insgesamt" in facts_text, facts_text
        assert norm(page.locator("[data-results-count]").inner_text()) == "3 Produkte auf deiner Wunschliste"
        assert page.locator("[data-wishlist-empty]").count() == 0
        cards = page.locator("[data-product-card]")
        assert cards.count() == 3 and page.locator(".product-card").count() == 3
        for product_id in card_ids(page):
            name = PRODUCT_BY_ID[product_id]["name"]
            card = page.locator(f'[data-product-card][data-product-id="{product_id}"]')
            assert name in norm(card.locator(".product-card__title").inner_text())
            assert card.locator("img[data-product-image]").count() == 1
            assert norm(card.locator(".product-card__category").inner_text()) != ""
            assert norm(card.locator(".product-card__colors").inner_text()) != ""
            assert card.locator('[data-action="toggle-owned"]').count() == 1
            heart = card.locator(".wish-button[data-action='toggle-wishlist']")
            assert heart.get_attribute("aria-pressed") == "true" and "is-active" in class_list(heart)
            remove = card.locator(".wishlist-remove")
            assert remove.count() == 1 and remove.get_attribute("data-action") == "toggle-wishlist"
            assert norm(remove.inner_text()) == "Entfernen"
            remove_label = remove.get_attribute("aria-label") or ""
            assert name in remove_label and "von der Wunschliste entfernen" in remove_label
        if shots:
            page.wait_for_timeout(500)
            page.screenshot(path=str(shots / "16-wishlist-desktop.png"), full_page=True)

        # --- Sortierung, Suche, Kategorie-Filter, Filter-Reset, Deep-Link
        page.select_option("#wishlist-filter-sort", "name-asc")
        wait_results(page, total=3, visible=3)
        assert fragment_params(page).get("sort") == ["name-asc"]
        names_shown = [norm(text) for text in page.locator("[data-product-card] .product-card__title").all_inner_texts()]
        assert names_shown == sorted(names), names_shown

        page.fill("#wishlist-search", "advent")
        wait_results(page, total=1, visible=1)
        assert card_ids(page) == [ids[1]]
        assert norm(page.locator("[data-results-count]").inner_text()) == "1 von 3 Produkten auf deiner Wunschliste entsprechen deinen Filtern"
        assert fragment_params(page).get("suche") == ["advent"], page.url
        chips = page.locator(".active-filters .filter-chip")
        assert chips.count() == 1 and "Suche: „advent“" in norm(chips.first.inner_text()), chips.all_inner_texts()
        page.locator('[data-action="clear-search"]').click()
        wait_results(page, total=3, visible=3)
        assert page.locator(".active-filters .filter-chip").count() == 0
        assert "suche" not in fragment_params(page)

        page.select_option("#wishlist-filter-category", "slim")
        wait_results(page, total=1, visible=1)
        assert card_ids(page) == [ids[2]]
        assert fragment_params(page).get("kategorie") == ["slim"]
        page.reload(wait_until="domcontentloaded")
        wait_view(page, "wishlist")
        wait_authenticated(page, identity["username"])
        page.wait_for_selector("[data-wishlist-toolbar]")
        wait_results(page, total=1, visible=1)
        assert card_ids(page) == [ids[2]]
        assert page.locator("#wishlist-filter-category").input_value() == "slim"
        assert page.locator("#wishlist-filter-sort").input_value() == "name-asc"

        page.fill("#wishlist-search", "advent")
        wait_results(page, total=0, visible=0)
        no_results = page.locator("[data-wishlist-no-results]")
        no_results.wait_for(state="visible")
        assert norm(no_results.locator("h2").inner_text()) == "Keine Produkte auf deiner Wunschliste gefunden."
        assert no_results.locator('[data-action="reset-filters"]').count() == 1
        no_results.locator('[data-action="reset-filters"]').click()
        wait_results(page, total=3, visible=3)
        assert set(card_ids(page)) == set(ids)
        assert page.locator("#wishlist-search").input_value() == ""
        assert page.locator("#wishlist-filter-category").input_value() == ""
        assert page.locator("#wishlist-filter-sort").input_value() == "name-asc"
        assert fragment_params(page).get("kategorie") is None and fragment_params(page).get("suche") is None
        page.select_option("#wishlist-filter-sort", "recent")
        wait_results(page, total=3, visible=3)
        assert card_ids(page) == recent_ids(), (card_ids(page), recent_ids())

        # --- Listenansicht der Wunschliste
        page.locator('[data-wishlist-toolbar] [data-action="set-layout"][data-layout="list"]').click()
        page.wait_for_function("document.querySelectorAll('.product-list-item').length === 3")
        assert page.locator(".product-card").count() == 0
        assert page.locator(".product-list-item .wishlist-remove").count() == 3
        assert page.locator(".product-list-item .wish-button").count() == 0
        assert set(card_ids(page)) == set(ids)
        if shots:
            page.wait_for_timeout(450)
            page.screenshot(path=str(shots / "16-wishlist-desktop-list.png"), full_page=True)
        page.locator('[data-wishlist-toolbar] [data-action="set-layout"][data-layout="grid"]').click()
        page.wait_for_function("document.querySelectorAll('.product-card').length === 3")
        assert card_ids(page) == recent_ids(), (card_ids(page), recent_ids())

        # --- Entfernen ueber den Button, Undo; danach Herz direkt auf der Wunschliste
        timestamps_before = {item["productId"]: item["addedAt"] for item in api_wishlist(context, base)["items"]}
        page.locator(f'[data-product-card][data-product-id="{ids[1]}"] .wishlist-remove').click()
        wait_results(page, total=2, visible=2)
        wait_wishlist_badge(page, 2)
        assert set(card_ids(page)) == {ids[0], ids[2]}
        assert page.locator('[data-wishlist-facts] [data-fact="wishlist"]').inner_text() == "2"
        wait_toast(page, f"„{names[1]}“ wurde von deiner Wunschliste entfernt.", "Rückgängig")
        assert {item["productId"] for item in api_wishlist(context, base)["items"]} == {ids[0], ids[2]}
        page.locator(".toast__action").click()
        wait_results(page, total=3, visible=3)
        wait_wishlist_badge(page, 3)
        wait_toast(page, f"„{names[1]}“ ist wieder auf deiner Wunschliste.")
        expected_order = sorted(timestamps_before, key=lambda pid: timestamps_before[pid], reverse=True)
        assert card_ids(page) == expected_order, (card_ids(page), expected_order)
        timestamps_after = {item["productId"]: item["addedAt"] for item in api_wishlist(context, base)["items"]}
        assert timestamps_after == timestamps_before, (timestamps_before, timestamps_after)

        page.locator(f'[data-product-card][data-product-id="{ids[2]}"] .wish-button').click()
        wait_results(page, total=2, visible=2)
        wait_wishlist_badge(page, 2)
        assert set(card_ids(page)) == {ids[0], ids[1]}
        wait_toast(page, f"„{names[2]}“ wurde von deiner Wunschliste entfernt.", "Rückgängig")

        # --- Alle Eintraege entfernen -> Leerzustand mit exakten Texten und CTA
        page.locator(f'[data-product-card][data-product-id="{ids[0]}"] .wishlist-remove').click()
        wait_results(page, total=1, visible=1)
        wait_wishlist_badge(page, 1)
        assert card_ids(page) == [ids[1]]
        assert page.locator('[data-wishlist-facts] [data-fact="wishlist"]').inner_text() == "1"
        page.locator(f'[data-product-card][data-product-id="{ids[1]}"] .wishlist-remove').click()
        page.wait_for_selector("[data-wishlist-empty]")
        wait_wishlist_badge(page, 0)
        assert page.locator("[data-wishlist-toolbar], [data-results]").count() == 0
        assert page.locator('[data-wishlist-facts] [data-fact="wishlist"]').inner_text() == "0"
        empty = page.locator("[data-wishlist-empty]")
        assert norm(empty.locator("h2").inner_text()) == "Deine Wunschliste ist noch leer."
        assert norm(empty.locator("p.eyebrow").text_content()) == "Noch keine Favoriten"
        assert "Entdecke unsere Produkte und füge deine Favoriten hinzu." in norm(empty.inner_text())
        cta = empty.locator('a[href="#/produkte"]')
        assert cta.count() == 1 and "Zur Produktübersicht" in norm(cta.inner_text())
        wait_toast(page, f"„{names[1]}“ wurde von deiner Wunschliste entfernt.", "Rückgängig")
        assert api_wishlist(context, base)["count"] == 0
        if shots:
            page.wait_for_timeout(400)
            page.screenshot(path=str(shots / "16-wishlist-empty-desktop.png"), full_page=True)

        # --- Undo aus dem Leerzustand baut die Wunschliste wieder auf
        page.locator(".toast__action").click()
        wait_results(page, total=1, visible=1)
        page.wait_for_selector("[data-wishlist-toolbar]")
        wait_wishlist_badge(page, 1)
        assert card_ids(page) == [ids[1]]
        assert page.locator("[data-wishlist-empty]").count() == 0
        wait_toast(page, f"„{names[1]}“ ist wieder auf deiner Wunschliste.")
        page.locator(f'[data-product-card][data-product-id="{ids[1]}"] .wishlist-remove').click()
        page.wait_for_selector("[data-wishlist-empty]")
        wait_wishlist_badge(page, 0)
        assert api_wishlist(context, base)["count"] == 0

        # --- Rueckweg zur Produktuebersicht; von dort per Toast-Aktion zur Wunschliste
        page.locator("[data-wishlist-back]").click()
        wait_view(page, "products")
        wait_results(page, total=716, visible=24)
        assert wishlist_heart(page, ids[0]).get_attribute("aria-pressed") == "false"
        click_wish(page, ids[0])
        wait_wishlisted(page, ids[0], True)
        wait_wishlist_badge(page, 1)
        wait_toast(page, f"„{names[0]}“ wurde zu deiner Wunschliste hinzugefügt.", "Zur Wunschliste")
        page.locator(".toast__action").click()
        wait_view(page, "wishlist")
        page.wait_for_selector("[data-wishlist-toolbar]")
        wait_results(page, total=1, visible=1)
        assert card_ids(page) == [ids[0]]

        # --- Dauerhaft im Konto: Neuladen, Abmelden, erneute Anmeldung mit Rueckkehr
        page.reload(wait_until="domcontentloaded")
        wait_view(page, "wishlist")
        wait_authenticated(page, identity["username"])
        wait_results(page, total=1, visible=1)
        assert card_ids(page) == [ids[0]]
        heart = wishlist_heart(page, ids[0])
        assert heart.get_attribute("aria-pressed") == "true" and "is-active" in class_list(heart)
        wait_wishlist_badge(page, 1)
        assert api_wishlist(context, base)["count"] == 1

        page.locator("[data-account-toggle]").click()
        page.wait_for_selector("[data-account-menu]:not([hidden])")
        page.locator('[data-action="account-logout"]').click()
        page.wait_for_selector("[data-account-guest]")
        page.wait_for_selector("[data-wishlist-guest]")
        assert norm(page.locator("h1").inner_text()) == "Wunschliste"
        assert page.locator("[data-product-card], [data-wishlist-empty], [data-wishlist-toolbar]").count() == 0
        assert "Melde dich an, um deine Wunschliste zu sehen." in norm(page.locator("[data-wishlist-guest]").inner_text())
        wait_wishlist_badge(page, 0)
        logged_out = context.request.get(f"{base}/api/wishlist")
        assert logged_out.status == 401, logged_out.status

        page.locator("[data-wishlist-guest] a.btn--primary").click()
        wait_view(page, "login")
        assert fragment_params(page).get("weiter") == ["/wunschliste"]
        page.wait_for_selector('[data-auth-form="login"]')
        page.fill("#login-email", identity["email"])
        page.fill("#login-password", identity["password"])
        page.locator('[data-auth-form="login"] [data-submit]').click()
        wait_view(page, "wishlist", timeout=12000)
        wait_authenticated(page, identity["username"])
        page.wait_for_selector("[data-wishlist-toolbar]")
        wait_results(page, total=1, visible=1)
        assert card_ids(page) == [ids[0]]
        wait_wishlist_badge(page, 1)
        assert wishlist_heart(page, ids[0]).get_attribute("aria-pressed") == "true"
        assert api_wishlist(context, base)["count"] == 1
        assert api_collection(context, base)["count"] == 0
    finally:
        context.close()
    assert_clean(errors, "Wunschliste")
    print("PASS  Wunschliste: Gast-Prompt, Herz, Toast, Undo, Detail, Seite, Leerzustand, Login")


# ---------------------------------------------------------------------------
# Test 17: Wunschliste – Trennung der Konten, Startseiten-Vorschau, Gast ausgeschlossen
# ---------------------------------------------------------------------------
def test_wishlist_isolation(browser, base: str, shots: Path | None) -> None:
    errors: list[str] = []
    context_a = open_context(browser)
    context_b = open_context(browser)
    guest_context = open_context(browser)
    ids = [PRODUCTS[0]["id"], PRODUCTS[2]["id"], PRODUCTS[3]["id"]]
    alice = register_via_api(
        context_a,
        base,
        new_identity("wunsch-a"),
        items=[{"productId": ids[1], "addedAt": "2026-01-01T10:00:00.000Z"}],
        wishlist=[{"productId": ids[0], "addedAt": "2026-01-01T10:00:00.000Z"}],
    )
    bob = register_via_api(
        context_b,
        base,
        new_identity("wunsch-b"),
        wishlist=[{"productId": ids[2], "addedAt": "2026-01-02T10:00:00.000Z"}],
    )
    page_a = context_a.new_page()
    page_b = context_b.new_page()
    page_g = guest_context.new_page()
    track(page_a, errors)
    track(page_b, errors)
    track(page_g, errors)
    try:
        # Alice: eigene Wunschliste mit ids[0]
        goto_wishlist(page_a, base)
        wait_authenticated(page_a, alice["username"])
        page_a.wait_for_selector("[data-wishlist-toolbar]")
        wait_results(page_a, total=1, visible=1)
        assert card_ids(page_a) == [ids[0]]
        wait_wishlist_badge(page_a, 1)
        # Bob: eigene Wunschliste mit ids[2]
        goto_wishlist(page_b, base)
        wait_authenticated(page_b, bob["username"])
        page_b.wait_for_selector("[data-wishlist-toolbar]")
        wait_results(page_b, total=1, visible=1)
        assert card_ids(page_b) == [ids[2]]
        wait_wishlist_badge(page_b, 1)
        # Gast: Hinweis statt fremder Wunschliste, API verweigert
        goto_wishlist(page_g, base)
        page_g.wait_for_selector("[data-wishlist-guest]")
        assert page_g.locator("[data-product-card]").count() == 0
        assert page_g.locator("[data-wishlist-count]").first.inner_text() == "0"
        guest_response = guest_context.request.get(f"{base}/api/wishlist")
        assert guest_response.status == 401, guest_response.status

        # Alice: Sammlung und Wunschliste sind getrennte Zustaende; Bobs Favorit ist nicht markiert
        goto_products(page_a, base)
        wait_authenticated(page_a, alice["username"])
        wait_results(page_a, total=716, visible=24)
        wait_owned(page_a, ids[1], True)
        wait_wishlisted(page_a, ids[0], True)
        wait_wishlisted(page_a, ids[2], False)
        wait_owned(page_a, ids[0], False)
        # Startseiten-Vorschau: Herz an der Sammlungskarte aktualisiert ohne Neuaufbau
        goto_home(page_a, base)
        wait_authenticated(page_a, alice["username"])
        shelf_card = page_a.locator(f'.home-shelf [data-product-card][data-product-id="{ids[1]}"]')
        shelf_card.wait_for(state="visible")
        assert page_a.locator(".home-shelf [data-product-card]").count() == 1
        shelf_heart = shelf_card.locator('.wish-button[data-action="toggle-wishlist"]')
        assert shelf_heart.get_attribute("aria-pressed") == "false"
        shelf_heart.click()
        page_a.wait_for_function(
            """(id) => document.querySelector(
                `.home-shelf [data-product-card][data-product-id="${id}"] .wish-button`
            )?.getAttribute('aria-pressed') === 'true'""",
            arg=ids[1],
        )
        assert "is-active" in class_list(shelf_heart)
        wait_wishlist_badge(page_a, 2)
        assert {item["productId"] for item in api_wishlist(context_a, base)["items"]} == {ids[0], ids[1]}
        assert [item["productId"] for item in api_wishlist(context_b, base)["items"]] == [ids[2]]
        shelf_heart.click()
        page_a.wait_for_function(
            """(id) => document.querySelector(
                `.home-shelf [data-product-card][data-product-id="${id}"] .wish-button`
            )?.getAttribute('aria-pressed') === 'false'""",
            arg=ids[1],
        )
        wait_wishlist_badge(page_a, 1)
        assert {item["productId"] for item in api_wishlist(context_a, base)["items"]} == {ids[0]}

        # Bob entfernt sein Produkt: Alice bleibt unberuehrt
        page_b.locator(f'[data-product-card][data-product-id="{ids[2]}"] .wishlist-remove').click()
        page_b.wait_for_selector("[data-wishlist-empty]")
        wait_wishlist_badge(page_b, 0)
        assert api_wishlist(context_b, base)["count"] == 0
        assert [item["productId"] for item in api_wishlist(context_a, base)["items"]] == [ids[0]]
        goto_products(page_b, base)
        wait_results(page_b, total=716, visible=24)
        assert wishlist_heart(page_b, ids[0]).get_attribute("aria-pressed") == "false"
        assert wishlist_heart(page_b, ids[2]).get_attribute("aria-pressed") == "false"
        assert page_b.locator("[data-wishlist-count]").first.inner_text() == "0"
        # Bob setzt dasselbe Produkt wie Alice auf seine eigene Wunschliste
        click_wish(page_b, ids[0])
        wait_wishlisted(page_b, ids[0], True)
        wait_wishlist_badge(page_b, 1)
        assert [item["productId"] for item in api_wishlist(context_b, base)["items"]] == [ids[0]]
        assert [item["productId"] for item in api_wishlist(context_a, base)["items"]] == [ids[0]]
        assert api_collection(context_b, base)["count"] == 0

        # Alice Ansicht bleibt unveraendert: ids[0] auf Wunschliste, ids[1] nur in Sammlung
        goto_products(page_a, base)
        wait_authenticated(page_a, alice["username"])
        wait_results(page_a, total=716, visible=24)
        assert wishlist_heart(page_a, ids[0]).get_attribute("aria-pressed") == "true"
        assert wishlist_heart(page_a, ids[2]).get_attribute("aria-pressed") == "false"
        wait_owned(page_a, ids[1], True)
        assert wishlist_heart(page_a, ids[1]).get_attribute("aria-pressed") == "false"
        assert api_collection(context_a, base)["count"] == 1

        # Gast bleibt ausgeschlossen
        goto_products(page_g, base)
        wait_results(page_g, total=716, visible=24)
        assert page_g.locator('[data-product-card] .wish-button[aria-pressed="true"]').count() == 0
        click_wish(page_g, ids[0])
        page_g.wait_for_selector("dialog.auth-prompt[open]")
        assert norm(page_g.locator("#auth-prompt-title").inner_text()) == "Speichere deine Wunschliste in deinem Konto."
        page_g.keyboard.press("Escape")
    finally:
        guest_context.close()
        context_b.close()
        context_a.close()
    assert_clean(errors, "Wunschliste-Trennung")
    print("PASS  Wunschliste: Benutzertrennung, Startseiten-Herz, Gast ausgeschlossen")


# ---------------------------------------------------------------------------
# Test 18: Wunschliste – Geraete- und Tab-Synchronisation ohne Neuladen
# ---------------------------------------------------------------------------
def test_wishlist_device_sync(browser, base: str, shots: Path | None) -> None:
    errors: list[str] = []
    context_a = open_context(browser)
    context_b = open_context(browser, width=390, height=844, mobile=True)
    ids = [PRODUCTS[0]["id"], PRODUCTS[2]["id"], PRODUCTS[3]["id"]]
    identity = register_via_api(
        context_a,
        base,
        new_identity("wunschsync"),
        wishlist=[{"productId": ids[0], "addedAt": "2026-01-01T10:00:00.000Z"}],
    )
    login_via_api(context_b, base, identity)
    page_a = context_a.new_page()
    page_b = context_b.new_page()
    track(page_a, errors)
    track(page_b, errors)
    try:
        # Beide Geraete starten mit demselben Stand
        goto_products(page_a, base)
        wait_authenticated(page_a, identity["username"])
        wait_wishlisted(page_a, ids[0], True)
        wait_wishlist_badge(page_a, 1)
        goto_products(page_b, base)
        wait_authenticated(page_b, identity["username"])
        wait_wishlisted(page_b, ids[0], True)
        wait_wishlist_badge(page_b, 1)

        # Geraet B (Mobil) setzt ids[1] auf die Wunschliste
        click_wish(page_b, ids[1])
        wait_wishlisted(page_b, ids[1], True)
        wait_wishlist_badge(page_b, 2)
        assert {item["productId"] for item in api_wishlist(context_b, base)["items"]} == {ids[0], ids[1]}

        # Geraet A erhaelt die Aenderung beim Fokus (ohne Neuladen)
        page_a.evaluate("window.dispatchEvent(new Event('focus'))")
        wait_wishlisted(page_a, ids[1], True)
        wait_wishlist_badge(page_a, 2)
        assert "is-active" in class_list(wishlist_heart(page_a, ids[1]))

        # Geraet B oeffnet die Wunschliste und entfernt ids[0] ueber den Entfernen-Button
        goto_wishlist(page_b, base)
        wait_authenticated(page_b, identity["username"])
        page_b.wait_for_selector("[data-wishlist-toolbar]")
        wait_results(page_b, total=2, visible=2)
        page_b.locator(f'[data-product-card][data-product-id="{ids[0]}"] .wishlist-remove').click()
        wait_results(page_b, total=1, visible=1)
        wait_wishlist_badge(page_b, 1)
        assert card_ids(page_b) == [ids[1]]
        assert [item["productId"] for item in api_wishlist(context_b, base)["items"]] == [ids[1]]

        # Geraet A gleicht beim Sichtbarwerden des Tabs ab
        page_a.evaluate("window.dispatchEvent(new Event('focus')); document.dispatchEvent(new Event('visibilitychange'));")
        wait_wishlisted(page_a, ids[0], False)
        wait_wishlist_badge(page_a, 1)
        assert wishlist_heart(page_a, ids[0]).get_attribute("aria-pressed") == "false"
        assert wishlist_heart(page_a, ids[1]).get_attribute("aria-pressed") == "true"

        # Zweiter Tab im selben Browser: BroadcastChannel haelt die Wunschliste aktuell
        page_a2 = context_a.new_page()
        track(page_a2, errors)
        try:
            goto_wishlist(page_a2, base)
            wait_authenticated(page_a2, identity["username"])
            page_a2.wait_for_selector("[data-wishlist-toolbar]")
            wait_results(page_a2, total=1, visible=1)
            assert card_ids(page_a2) == [ids[1]]

            click_wish(page_a, ids[2])
            wait_wishlisted(page_a, ids[2], True)
            wait_wishlist_badge(page_a, 2)
            page_a2.wait_for_function("document.querySelectorAll('[data-product-card]').length === 2")
            wait_wishlist_badge(page_a2, 2)
            assert set(card_ids(page_a2)) == {ids[1], ids[2]}

            page_a2.locator(f'[data-product-card][data-product-id="{ids[1]}"] .wishlist-remove').click()
            page_a2.wait_for_function("document.querySelectorAll('[data-product-card]').length === 1")
            wait_wishlist_badge(page_a2, 1)
            assert card_ids(page_a2) == [ids[2]]
            wait_wishlisted(page_a, ids[1], False)
            wait_wishlist_badge(page_a, 1)
            assert wishlist_heart(page_a, ids[1]).get_attribute("aria-pressed") == "false"
            assert wishlist_heart(page_a, ids[2]).get_attribute("aria-pressed") == "true"
        finally:
            page_a2.close()

        snapshot = api_wishlist(context_a, base)
        assert [item["productId"] for item in snapshot["items"]] == [ids[2]], snapshot

        # Geraet B (weiterhin auf der Wunschliste) uebernimmt den neuen Stand beim Fokus
        page_b.evaluate("window.dispatchEvent(new Event('focus'))")
        page_b.wait_for_function(
            """(id) => {
                const cards = document.querySelectorAll('[data-product-card]');
                return cards.length === 1 && cards[0].dataset.productId === id;
            }""",
            arg=ids[2],
        )
        wait_wishlist_badge(page_b, 1)
        assert set(card_ids(page_b)) == {ids[2]}
        assert [item["productId"] for item in api_wishlist(context_b, base)["items"]] == [ids[2]]
        if shots:
            page_b.wait_for_timeout(400)
            page_b.screenshot(path=str(shots / "18-wishlist-sync-mobile.png"), full_page=True)
    finally:
        context_b.close()
        context_a.close()
    assert_clean(errors, "Wunschlisten-Sync")
    print("PASS  Wunschliste: Geraete-Sync (Fokus/Visibility) und Tab-Sync (BroadcastChannel)")


# ---------------------------------------------------------------------------
# Test 19: Wunschliste – responsive Darstellung (Herz, Entfernen, Listenansicht, Leerzustand)
# ---------------------------------------------------------------------------
def test_wishlist_responsive(browser, base: str, shots: Path | None) -> None:
    ids = [PRODUCTS[0]["id"], PRODUCTS[2]["id"], PRODUCTS[3]["id"]]
    profiles = [
        ("desktop", 1440, 1000, False),
        ("tablet", 820, 1180, True),
        ("iphone", 390, 844, True),
        ("small", 320, 700, True),
    ]
    wishlist_seed = [
        {"productId": ids[0], "addedAt": "2026-01-01T10:00:00.000Z"},
        {"productId": ids[2], "addedAt": "2026-01-03T10:00:00.000Z"},
        {"productId": ids[1], "addedAt": "2026-01-02T10:00:00.000Z"},
    ]
    for label, width, height, mobile in profiles:
        errors: list[str] = []
        context = open_context(browser, width=width, height=height, mobile=mobile)
        register_via_api(
            context,
            base,
            new_identity("wunschresp"),
            items=[{"productId": ids[0], "addedAt": "2026-01-01T10:00:00.000Z"}],
            wishlist=wishlist_seed,
        )
        page = context.new_page()
        track(page, errors)
        try:
            goto_wishlist(page, base)
            wait_authenticated(page)
            page.wait_for_selector("[data-wishlist-toolbar]")
            wait_results(page, total=3, visible=3)
            page.wait_for_timeout(450)
            assert_no_horizontal_overflow(page, f"{label}: Wunschliste (Raster)")
            back_box = page.locator("[data-wishlist-back]").bounding_box()
            assert back_box and back_box["x"] >= -1 and back_box["x"] + back_box["width"] <= width + 1, back_box
            if mobile:
                toggle = page.locator("[data-nav-toggle]")
                assert toggle.is_visible()
                toggle.click()
                page.wait_for_function("document.body.classList.contains('nav-open')")
                page.wait_for_timeout(320)
                nav_box = page.locator("[data-nav]").bounding_box()
                assert nav_box and nav_box["x"] >= -1 and nav_box["x"] + nav_box["width"] <= width + 1, nav_box
                assert page.locator('.nav-link[data-nav-link="wishlist"]').is_visible()
                if shots and label == "iphone":
                    page.screenshot(path=str(shots / "19-wishlist-mobile-nav.png"))
                page.locator("[data-nav-toggle]").click()
                page.wait_for_function("!document.body.classList.contains('nav-open')")
                page.wait_for_timeout(320)
            cards = page.locator("[data-product-card]")
            assert cards.count() == 3
            for index in range(3):
                card = cards.nth(index)
                cbox = card.bounding_box()
                assert cbox and cbox["x"] >= -1 and cbox["x"] + cbox["width"] <= width + 1, (label, cbox)
                heart = card.locator(".wish-button--card")
                hbox = heart.bounding_box()
                assert hbox and box_inside(hbox, cbox), (label, "Herz", hbox, cbox)
                assert hbox["width"] >= 34 and hbox["height"] >= 34, (label, hbox)
                remove = card.locator(".wishlist-remove")
                assert norm(remove.inner_text()) == "Entfernen"
                rbox = remove.bounding_box()
                assert rbox and box_inside(rbox, cbox), (label, "Entfernen", rbox, cbox)
                assert rbox["width"] >= 64 and rbox["height"] >= 36, (label, rbox)
                assert rbox["x"] >= -1 and rbox["x"] + rbox["width"] <= width + 1, (label, rbox)
                own = card.locator(".own-button")
                obox = own.bounding_box()
                assert obox and box_inside(obox, cbox), (label, "Besitz", obox, cbox)
            for selector in ("#wishlist-search", "#wishlist-filter-color", "#wishlist-filter-category", "#wishlist-filter-sort"):
                box = page.locator(selector).bounding_box()
                assert box and box["x"] >= -1 and box["x"] + box["width"] <= width + 1, (label, selector, box)
                assert box["height"] >= 40, (label, selector, box)
            if shots and label in ("desktop", "tablet", "iphone", "small"):
                page.screenshot(path=str(shots / f"19-wishlist-grid-{label}.png"), full_page=True)

            # Listenansicht: Entfernen- und Besitz-Button bleiben lesbar und im Viewport
            page.locator('[data-wishlist-toolbar] [data-action="set-layout"][data-layout="list"]').click()
            page.wait_for_function("document.querySelectorAll('.product-list-item').length === 3")
            page.wait_for_timeout(300)
            assert_no_horizontal_overflow(page, f"{label}: Wunschliste (Liste)")
            items = page.locator(".product-list-item")
            assert items.count() == 3
            for index in range(3):
                item = items.nth(index)
                ibox = item.bounding_box()
                assert ibox and ibox["x"] >= -1 and ibox["x"] + ibox["width"] <= width + 1, (label, "Liste", ibox)
                remove = item.locator(".wishlist-remove")
                assert norm(remove.inner_text()) == "Entfernen"
                rbox = remove.bounding_box()
                assert rbox and box_inside(rbox, ibox), (label, "Liste Entfernen", rbox, ibox)
                assert rbox["x"] >= -1 and rbox["x"] + rbox["width"] <= width + 1, (label, "Liste Entfernen", rbox)
                assert rbox["width"] >= 60 and rbox["height"] >= 38, (label, "Liste Entfernen", rbox)
                own_box = item.locator(".own-button").bounding_box()
                assert own_box and box_inside(own_box, ibox), (label, "Liste Besitz", own_box, ibox)
                assert own_box["x"] >= -1 and own_box["x"] + own_box["width"] <= width + 1, (label, "Liste Besitz", own_box)
                assert item.locator(".wish-button").count() == 0
                # Entfernen- und Besitz-Button ueberlappen sich nicht
                overlap_x = min(rbox["x"] + rbox["width"], own_box["x"] + own_box["width"]) - max(rbox["x"], own_box["x"])
                overlap_y = min(rbox["y"] + rbox["height"], own_box["y"] + own_box["height"]) - max(rbox["y"], own_box["y"])
                assert overlap_x <= 1 or overlap_y <= 1, (label, "Liste Buttons ueberlappen", rbox, own_box)
            if shots and label in ("iphone", "small"):
                page.screenshot(path=str(shots / f"19-wishlist-list-{label}.png"), full_page=True)
            page.locator('[data-wishlist-toolbar] [data-action="set-layout"][data-layout="grid"]').click()
            page.wait_for_function("document.querySelectorAll('.product-card').length === 3")

            # Produktuebersicht: Herz-Buttons liegen in den Karten und im Viewport
            goto_products(page, base)
            wait_results(page, total=716, visible=24)
            page.wait_for_timeout(350)
            assert_no_horizontal_overflow(page, f"{label}: Produkte")
            first_card = page.locator("[data-product-card]").first
            cbox = first_card.bounding_box()
            hbox = first_card.locator(".wish-button--card").bounding_box()
            assert cbox and hbox and box_inside(hbox, cbox), (label, "Produktkarte Herz", hbox, cbox)
            assert hbox["x"] + hbox["width"] <= width + 1, (label, hbox)
            assert page.locator("[data-product-card] .wish-button--card").count() == 24

            # Produktdetail: Modal und Herz-Button passen ins Viewport
            first_card.locator('[data-action="open-product"]').first.click()
            page.wait_for_selector("dialog.product-modal[open]")
            page.wait_for_timeout(350)
            dialog = page.locator("dialog.product-modal")
            mheart = dialog.locator(".wish-button--modal")
            assert mheart.count() == 1 and mheart.is_visible()
            # Auf kleinen Displays liegt die Aktionszeile ggf. unterhalb des sichtbaren
            # Modalbereichs; sie muss per Scrollen erreichbar und dann vollstaendig sichtbar sein.
            mheart.scroll_into_view_if_needed()
            page.wait_for_timeout(350)
            dbox = dialog.bounding_box()
            assert dbox and dbox["x"] >= -1 and dbox["y"] >= -1 and dbox["x"] + dbox["width"] <= width + 1 and dbox["y"] + dbox["height"] <= height + 1, (label, dbox)
            mbox = mheart.bounding_box()
            assert mbox and box_inside(mbox, dbox), (label, "Modal-Herz", mbox, dbox)
            assert mbox["width"] >= 48 and mbox["height"] >= 48, (label, mbox)
            assert mbox["x"] >= -1 and mbox["x"] + mbox["width"] <= width + 1, (label, mbox)
            assert mbox["y"] >= -1 and mbox["y"] + mbox["height"] <= height + 1, (label, mbox)
            if shots and label in ("iphone", "small"):
                page.screenshot(path=str(shots / f"19-wishlist-modal-{label}.png"))
            dialog.locator('[data-action="modal-close"]').click()
            page.wait_for_function("!document.querySelector('dialog.product-modal')?.open")

            if label == "small":
                # Leerzustand und Gast-Hinweis der Wunschliste auf sehr schmalem Display
                for mode in ("empty", "guest"):
                    extra = open_context(browser, width=width, height=height, mobile=mobile)
                    extra_errors: list[str] = []
                    extra_page = extra.new_page()
                    track(extra_page, extra_errors)
                    try:
                        if mode == "empty":
                            register_via_api(extra, base, new_identity("wunschempty"))
                        goto_wishlist(extra_page, base)
                        if mode == "empty":
                            wait_authenticated(extra_page)
                            extra_page.wait_for_selector("[data-wishlist-empty]")
                            empty = extra_page.locator("[data-wishlist-empty]")
                            assert norm(empty.locator("h2").inner_text()) == "Deine Wunschliste ist noch leer."
                            cta = empty.locator('a[href="#/produkte"]')
                            cbox2 = cta.bounding_box()
                            assert cbox2 and cbox2["x"] >= -1 and cbox2["x"] + cbox2["width"] <= width + 1, (label, "Leerzustand CTA", cbox2)
                            wait_wishlist_badge(extra_page, 0)
                        else:
                            extra_page.wait_for_selector("[data-wishlist-guest]")
                            guest = extra_page.locator("[data-wishlist-guest]")
                            assert "Melde dich an, um deine Wunschliste zu sehen." in norm(guest.inner_text())
                            for selector in ('a[href="#/anmelden?weiter=%2Fwunschliste"]', 'a[href="#/registrieren?weiter=%2Fwunschliste"]'):
                                cta = guest.locator(selector)
                                assert cta.count() == 1
                                cbox2 = cta.bounding_box()
                                assert cbox2 and cbox2["x"] >= -1 and cbox2["x"] + cbox2["width"] <= width + 1, (label, "Gast CTA", selector, cbox2)
                        extra_page.wait_for_timeout(300)
                        assert_no_horizontal_overflow(extra_page, f"{label}: Wunschliste {mode}")
                        if shots:
                            extra_page.screenshot(path=str(shots / f"19-wishlist-{mode}-{label}.png"), full_page=True)
                    finally:
                        extra.close()
                    assert_clean(extra_errors, f"Wunschliste {mode} {label}")
        finally:
            context.close()
        assert_clean(errors, f"Wunschliste responsiv {label}")
        print(f"PASS  Wunschliste responsiv {label} ({width}x{height})")


def find_browser() -> str | None:
    for candidate in CHROME_CANDIDATES:
        if candidate and Path(candidate).is_file():
            return candidate
    return None


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="E2E-Funktionspruefung My KKNEKKI Collection")
    parser.add_argument("--base-url", default="http://127.0.0.1:8765", help="laufender lokaler Server")
    parser.add_argument("--screenshots", type=Path, default=None, help="Ordner fuer Screenshots (optional)")
    parser.add_argument("--headed", action="store_true", help="Browser sichtbar starten")
    parser.add_argument("--only", default="", help="nur Tests, deren Name diesen Text enthaelt")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    args = parse_args(argv)
    shots = args.screenshots
    if shots:
        shots.mkdir(parents=True, exist_ok=True)

    tests = [
        ("home", lambda b: test_home_and_navigation(b, args.base_url, shots)),
        ("data", lambda b: test_catalog_integrity()),
        ("all_products", lambda b: test_all_products(b, args.base_url, shots)),
        ("filters", lambda b: test_filters_and_sorting(b, args.base_url, shots)),
        ("library_empty", lambda b: test_library_empty_initial(b, args.base_url, shots)),
        ("collection", lambda b: test_collection_library_persistence(b, args.base_url, shots)),
        ("library_tools", lambda b: test_library_tools(b, args.base_url, shots)),
        ("modal", lambda b: test_product_modal(b, args.base_url, shots)),
        ("errors", lambda b: test_error_handling(b, args.base_url, shots)),
        ("cross_tab", lambda b: test_cross_tab_sync(b, args.base_url, shots)),
        ("auth", lambda b: test_auth_account_flow(b, args.base_url, shots)),
        ("legacy_import", lambda b: test_legacy_import(b, args.base_url, shots)),
        ("device_sync", lambda b: test_device_sync(b, args.base_url, shots)),
        ("password_reset", lambda b: test_password_reset(b, args.base_url, shots)),
        ("session_expiry", lambda b: test_session_expiry(b, args.base_url, shots)),
        ("responsive", lambda b: test_responsive(b, args.base_url, shots)),
        ("wishlist", lambda b: test_wishlist_toggle_and_persistence(b, args.base_url, shots)),
        ("wishlist_isolation", lambda b: test_wishlist_isolation(b, args.base_url, shots)),
        ("wishlist_sync", lambda b: test_wishlist_device_sync(b, args.base_url, shots)),
        ("wishlist_responsive", lambda b: test_wishlist_responsive(b, args.base_url, shots)),
    ]
    if args.only:
        tests = [entry for entry in tests if args.only.lower() in entry[0].lower()]

    executable = find_browser()
    started = time.time()
    failures = 0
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
            for name, run in tests:
                try:
                    run(browser)
                except (AssertionError, PlaywrightError) as error:
                    failures += 1
                    print(f"FAIL  {name}: {error}", file=sys.stderr)
                    frames = [f for f in traceback.extract_tb(error.__traceback__) if Path(f.filename).name == "e2e_check.py"]
                    for frame in frames[-4:]:
                        print(f"      {Path(frame.filename).name}:{frame.lineno} in {frame.name}: {frame.line}", file=sys.stderr)
                    if not args.only:
                        continue
        finally:
            browser.close()

    duration = time.time() - started
    print(f"\n{len(tests) - failures} von {len(tests)} Testgruppen bestanden ({duration:.1f} s).")
    if shots:
        print(f"Screenshots: {shots}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
