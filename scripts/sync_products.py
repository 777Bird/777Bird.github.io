#!/usr/bin/env python3
"""Synchronisiert den KKNEKKI-Produktkatalog aus der oeffentlichen Quelle.

Ablauf:
1. Alle Produkte inkl. Bilder und Metadaten ueber die oeffentliche Shopify-Produktliste laden.
2. Die vollstaendige Kollektion "view-all" seitenweise laden und die Reihenfolge der
   enthaltenen Produkte ermitteln.
3. Nur Produkte uebernehmen, die tatsaechlich in "view-all" enthalten sind, Dubletten
   entfernen und die Daten fuer die Bibliothek normalisieren (ohne Preise!).
4. data/products.json schreiben.

Nur Python-Standardbibliothek, keine Installation noetig.
"""

from __future__ import annotations

import argparse
import gzip
import json
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT = ROOT / "data" / "products.json"

COLLECTION_URL = "https://kknekki.com/collections/view-all"
COLLECTION_PROXY_URL = "https://kknekki-com.translate.goog/collections/view-all"
PRODUCTS_JSON_URLS = (
    "https://kknekki2025.myshopify.com/products.json",
    "https://kknekki.com/products.json",
)
SOURCE_SITE = "https://kknekki.com"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
MAX_PAGES = 80
PRODUCTS_PER_PAGE = 250

# Reihenfolge = Reihenfolge im Filter / in den Facetten.
COLOR_DEFINITIONS: tuple[tuple[str, str, str], ...] = (
    ("BEIGE", "Beige", "#D8C4A7"),
    ("BROWN", "Braun", "#98745D"),
    ("GREY", "Grau", "#A9ADAF"),
    ("BLACK", "Schwarz", "#3F4445"),
    ("WHITE", "Weiß", "#F4F1EA"),
    ("YELLOW", "Gelb", "#E5C25E"),
    ("ORANGE", "Orange", "#E59A6B"),
    ("PINK", "Pink", "#E3A1B4"),
    ("RED", "Rot", "#C96E68"),
    ("GREEN", "Grün", "#8CA98F"),
    ("BLUE", "Blau", "#7D9DBE"),
    ("PURPLE", "Violett", "#9E8BBF"),
)
COLOR_KEYS = {key for key, _label, _hex in COLOR_DEFINITIONS}

# key, Anzeigename, Shopify product_type
CATEGORY_DEFINITIONS: tuple[tuple[str, str, str], ...] = (
    ("mix", "Mix", "KKNEKKI MIX"),
    ("slim", "Slim", "KKNEKKI SLIM"),
    ("plain", "Plain", "KKNEKKI PLAIN"),
    ("glitter", "Glitter", "KKNEKKI GLITTER"),
    ("velvet", "Velvet", "KKNEKKI VELVET"),
    ("bundles", "Bundles", "KKNEKKI BUNDLES"),
    ("editions", "Editionen", "KKNEKKI EDITION"),
    ("rhinestone", "Rhinestone", "KKNEKKI RHINESTONE"),
    ("accessoires", "Accessoires", ""),
    ("other", "Weitere", "OTHER"),
)
TYPE_TO_CATEGORY = {ptype: key for key, _label, ptype in CATEGORY_DEFINITIONS if ptype}


class SyncError(RuntimeError):
    """Fehler beim Synchronisieren des Katalogs."""


class ProductCardParser(HTMLParser):
    """Liest die handle-Attribute aller <product-card>-Elemente einer Kollektionsseite."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.handles: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "product-card":
            return
        attributes = {name.lower(): value for name, value in attrs}
        handle = (attributes.get("handle") or "").strip()
        if handle:
            self.handles.append(handle)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)


class HttpClient:
    def __init__(self, timeout: float = 35.0, retries: int = 2, insecure: bool = False, log=None) -> None:
        self.timeout = timeout
        self.retries = retries
        self.log = log or (lambda _message: None)
        self.context = ssl._create_unverified_context() if insecure else ssl.create_default_context()
        self._ssl_fallback_warned = False

    def get_text(self, url: str, accept: str, headers: dict[str, str] | None = None) -> str:
        last_error: Exception | None = None
        for attempt in range(self.retries + 1):
            request = urllib.request.Request(
                url,
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept": accept,
                    "Accept-Language": "de-DE,de;q=0.9,en;q=0.8",
                    "Accept-Encoding": "gzip, deflate",
                    **(headers or {}),
                },
            )
            try:
                with urllib.request.urlopen(request, timeout=self.timeout, context=self.context) as response:
                    raw = response.read()
                    encoding = (response.headers.get("Content-Encoding") or "").lower()
                    if encoding == "gzip":
                        raw = gzip.decompress(raw)
                    return raw.decode("utf-8", errors="replace")
            except urllib.error.HTTPError as error:
                last_error = error
                if error.code == 429:
                    # Shopify drosselt haeufige Abrufe. Kurz warten hilft manchmal,
                    # ansonsten uebernimmt der Aufrufer den Proxy-Fallback.
                    if attempt < self.retries:
                        wait = float(error.headers.get("Retry-After") or 2 * (attempt + 1))
                        time.sleep(min(wait, 4.0))
                    continue
                if 500 <= error.code < 600 and attempt < self.retries:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                raise SyncError(f"HTTP {error.code} beim Laden von {url}") from error
            except ssl.SSLCertVerificationError as error:
                raise SyncError(
                    "SSL-Zertifikat konnte nicht geprueft werden. Falls die Systemzeit oder der "
                    "Zertifikatsspeicher fehlerhaft ist, hilft der Aufruf mit --insecure."
                ) from error
            except (urllib.error.URLError, TimeoutError, OSError) as error:
                last_error = error
                if attempt < self.retries:
                    time.sleep(1.5 * (attempt + 1))
                    continue
        raise SyncError(f"Netzwerkfehler beim Laden von {url}: {last_error}")


def normalize_whitespace(value: str | None) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def derive_category(product: dict[str, Any]) -> str:
    product_type = normalize_whitespace(product.get("product_type")).upper()
    if product_type in TYPE_TO_CATEGORY:
        return TYPE_TO_CATEGORY[product_type]
    title = normalize_whitespace(product.get("title")).upper()
    if "EDITION" in title:
        return "editions"
    if not product_type and (title.startswith("GIFT BOX") or title.startswith("ADVENT CALENDAR")):
        return "accessoires"
    return "other"


def normalize_product(product: dict[str, Any], order: int) -> dict[str, Any]:
    handle = normalize_whitespace(str(product.get("handle") or product.get("id")))
    tags_raw = product.get("tags") or []
    tags = [normalize_whitespace(str(tag)).upper() for tag in tags_raw]
    colors = [key for key, _label, _hex in COLOR_DEFINITIONS if key in tags]

    images: list[dict[str, Any]] = []
    seen_sources: set[str] = set()
    for image in product.get("images") or []:
        source = str(image.get("src") or "").strip()
        if not source or source in seen_sources:
            continue
        if source.startswith("//"):
            source = "https:" + source
        seen_sources.add(source)
        images.append(
            {
                "src": source,
                "width": int(image.get("width") or 0) or None,
                "height": int(image.get("height") or 0) or None,
            }
        )

    variants = product.get("variants") or []
    available = any(bool(variant.get("available")) for variant in variants) if variants else True
    created_at = product.get("created_at") or product.get("published_at") or ""
    published_at = product.get("published_at") or created_at
    product_id = str(product.get("id"))

    return {
        "id": product_id,
        "handle": handle,
        "name": normalize_whitespace(product.get("title")) or handle,
        "category": derive_category(product),
        "colors": colors,
        "image": images[0]["src"] if images else "",
        "images": images,
        "productUrl": f"{SOURCE_SITE}/products/{urllib.parse.quote(handle, safe='')}",
        "available": available,
        "isNew": "NEW IN" in tags,
        "createdAt": created_at,
        "publishedAt": published_at,
        "order": order,
    }


def fetch_all_products(client: HttpClient, log) -> list[dict[str, Any]]:
    products: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    errors: list[str] = []
    for base_url in PRODUCTS_JSON_URLS:
        products.clear()
        seen_ids.clear()
        errors.clear()
        try:
            for page in range(1, MAX_PAGES + 1):
                url = f"{base_url}?limit={PRODUCTS_PER_PAGE}&page={page}"
                payload = json.loads(client.get_text(url, accept="application/json"))
                batch = payload.get("products")
                if not isinstance(batch, list):
                    raise SyncError(f"Unerwartete Antwort von {url}")
                if not batch:
                    break
                for product in batch:
                    product_id = str(product.get("id") or "")
                    if not product_id or product_id in seen_ids:
                        continue
                    seen_ids.add(product_id)
                    products.append(product)
                log(f"  Produktliste Seite {page}: {len(batch)} Produkte")
                if len(batch) < PRODUCTS_PER_PAGE:
                    break
            if products:
                return products
        except (SyncError, json.JSONDecodeError, KeyError, TypeError, ValueError) as error:
            errors.append(f"{base_url}: {error}")
            log(f"  Produktliste ueber {base_url} nicht verfuegbar ({error})")
    raise SyncError("Produktliste konnte nicht geladen werden. " + " | ".join(errors))


def fetch_collection_page(client: HttpClient, page: int, use_proxy: bool, log) -> list[str]:
    if use_proxy:
        query = urllib.parse.urlencode(
            {"page": page, "_x_tr_sl": "auto", "_x_tr_tl": "en", "_x_tr_hl": "en"}
        )
        url = f"{COLLECTION_PROXY_URL}?{query}"
    else:
        url = f"{COLLECTION_URL}?page={page}"
    html = client.get_text(url, accept="text/html,application/xhtml+xml")
    parser = ProductCardParser()
    parser.feed(html)
    handles: list[str] = []
    for handle in parser.handles:
        decoded = urllib.parse.unquote(handle)
        if decoded not in handles:
            handles.append(decoded)
    if not handles:
        # Sehr defensive Variante, falls ein Theme das handle-Attribut nicht ausgibt.
        for match in re.finditer(r'<a[^>]+href="(?:https?://[^"/]+)?/products/([^"?#]+)', html):
            handle = urllib.parse.unquote(match.group(1))
            if handle not in handles:
                handles.append(handle)
    return handles


def fetch_collection_handles(client: HttpClient, allow_proxy: bool, log) -> tuple[list[str], int]:
    handles: list[str] = []
    seen: set[str] = set()
    page_count = 0
    direct_blocked = False
    for page in range(1, MAX_PAGES + 1):
        if direct_blocked:
            page_handles = fetch_collection_page(client, page, use_proxy=True, log=log)
        else:
            try:
                page_handles = fetch_collection_page(client, page, use_proxy=False, log=log)
            except SyncError as direct_error:
                if not allow_proxy:
                    raise
                direct_blocked = True
                log(f"  Direkter Abruf nicht moeglich ({direct_error}); nutze Reader-Fallback fuer die Kollektionsseiten.")
                page_handles = fetch_collection_page(client, page, use_proxy=True, log=log)
        page_count = page
        if not page_handles:
            page_count -= 1
            break
        added = 0
        for handle in page_handles:
            if handle not in seen:
                seen.add(handle)
                handles.append(handle)
                added += 1
        log(f"  Kollektion Seite {page}: {len(page_handles)} Produkte")
        if added == 0:
            page_count -= 1
            break
    if not handles:
        raise SyncError("Die Kollektion view-all enthielt keine Produkte.")
    return handles, page_count


def build_catalog(
    all_products: list[dict[str, Any]],
    handles: list[str],
    page_count: int,
    catalog_fetched_count: int,
    log,
) -> dict[str, Any]:
    by_handle = {str(product.get("handle")): product for product in all_products}
    items: list[dict[str, Any]] = []
    missing: list[str] = []
    for handle in handles:
        product = by_handle.get(handle)
        if product is None:
            missing.append(handle)
            continue
        items.append(normalize_product(product, order=len(items)))
    if missing:
        log(f"  Hinweis: {len(missing)} Produkt(e) aus der Kollektion hatten keine Produktdaten: {', '.join(missing[:5])}")
    if not items:
        raise SyncError("Keine Produkte aus der Kollektion konnten zugeordnet werden.")

    category_counts = {key: 0 for key, _label, _ptype in CATEGORY_DEFINITIONS}
    for item in items:
        category_counts[item["category"]] = category_counts.get(item["category"], 0) + 1
    color_counts = {key: 0 for key, _label, _hex in COLOR_DEFINITIONS}
    without_color = 0
    for item in items:
        if not item["colors"]:
            without_color += 1
        for color in item["colors"]:
            color_counts[color] = color_counts.get(color, 0) + 1

    categories = [
        {"key": key, "label": label, "count": category_counts[key]}
        for key, label, _ptype in CATEGORY_DEFINITIONS
        if category_counts.get(key, 0) > 0
    ]
    colors = [
        {"key": key, "label": label, "hex": hex_value, "count": color_counts[key]}
        for key, label, hex_value in COLOR_DEFINITIONS
        if color_counts.get(key, 0) > 0
    ]
    if without_color:
        colors.append({"key": "none", "label": "Ohne Farbangabe", "hex": "#D8D3CB", "count": without_color})

    synced_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    return {
        "meta": {
            "schemaVersion": 1,
            "source": COLLECTION_URL,
            "sourceSite": SOURCE_SITE,
            "attribution": (
                "Produktdaten und Produktbilder stammen von der oeffentlichen KKNEKKI-Website "
                "(kknekki.com). Alle Marken-, Text- und Bildrechte liegen bei KKNEKKI. "
                "Diese Seite ist ein unabhaengiges, privates Sammlungs-Tool und kein Shop."
            ),
            "syncedAt": synced_at,
            "productCount": len(items),
            "collectionPages": page_count,
            "catalogFetchedCount": catalog_fetched_count,
            "skippedHandles": missing,
        },
        "facets": {"categories": categories, "colors": colors},
        "products": items,
    }


def sync(output: Path, insecure: bool = False, timeout: float = 35.0, allow_proxy: bool = True, quiet: bool = False) -> dict[str, Any]:
    def log(message: str) -> None:
        if not quiet:
            print(message, flush=True)

    client = HttpClient(timeout=timeout, retries=2, insecure=insecure, log=log)
    log("KKNEKKI-Katalog wird synchronisiert ...")
    log("1/3 Produktdaten laden")
    all_products = fetch_all_products(client, log)
    log(f"  {len(all_products)} Produkte in der Produktliste gefunden.")
    log("2/3 Kollektion 'view-all' seitenweise laden")
    handles, page_count = fetch_collection_handles(client, allow_proxy=allow_proxy, log=log)
    log(f"  {len(handles)} Produkte auf {page_count} Seiten gefunden.")
    log("3/3 Katalog normalisieren und speichern")
    catalog = build_catalog(all_products, handles, page_count, len(all_products), log)
    output.parent.mkdir(parents=True, exist_ok=True)
    temp_path = output.with_suffix(output.suffix + ".tmp")
    temp_path.write_text(json.dumps(catalog, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    temp_path.replace(output)
    counts = ", ".join(f"{category['label']}: {category['count']}" for category in catalog["facets"]["categories"])
    log(f"Fertig: {catalog['meta']['productCount']} Produkte gespeichert in {output}")
    log(f"Kategorien: {counts}")
    return catalog


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Synchronisiert die KKNEKKI-Produktbibliothek aus der Originalkollektion.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="Zielpfad fuer products.json")
    parser.add_argument("--insecure", action="store_true", help="SSL-Zertifikatspruefung deaktivieren (nur bei Zertifikats-/Zeitproblemen)")
    parser.add_argument("--no-proxy", action="store_true", help="Keinen Reader-Fallback fuer gedrosselte Kollektionsseiten verwenden")
    parser.add_argument("--timeout", type=float, default=35.0, help="Timeout pro HTTP-Anfrage in Sekunden")
    parser.add_argument("--quiet", action="store_true", help="Nur Fehler ausgeben")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    try:
        sync(
            output=args.output,
            insecure=args.insecure,
            timeout=args.timeout,
            allow_proxy=not args.no_proxy,
            quiet=args.quiet,
        )
    except SyncError as error:
        print(f"Synchronisierung fehlgeschlagen: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Synchronisierung abgebrochen.", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
