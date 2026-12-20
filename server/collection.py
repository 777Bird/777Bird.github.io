"""Sammlung eines Benutzers: serverseitige Persistenz mit strikter Benutzertrennung."""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any

from .config import Config
from .db import Database
from .errors import ApiError
from .security import is_valid_product_id, iso_now, normalize_added_at

MAX_IMPORT_ITEMS = 2000


class ProductItemsService:
    """Gemeinsame Basis fuer benutzerspezifische Produktlisten (Sammlung, Wunschliste).

    Jede Liste ist ueber ``table`` an genau eine Tabelle mit den Spalten
    ``user_id, product_id, added_at, created_at`` gebunden. Alle Abfragen filtern
    ausschliesslich ueber die serverseitig ermittelte ``user_id`` aus der Session.
    """

    table = ""

    def __init__(self, db: Database, config: Config) -> None:
        self.db = db
        self.config = config
        self._catalog_ids: set[str] | None = None
        self._catalog_lock = threading.Lock()

    def _known_product_ids(self) -> set[str] | None:
        """Laedt die Produkt-IDs einmalig aus data/products.json (falls vorhanden)."""
        if self._catalog_ids is not None:
            return self._catalog_ids
        with self._catalog_lock:
            if self._catalog_ids is not None:
                return self._catalog_ids
            path = Path(self.config.catalog_path)
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                products = data.get("products") if isinstance(data, dict) else None
                if isinstance(products, list):
                    ids = {
                        str(product.get("id"))
                        for product in products
                        if isinstance(product, dict) and product.get("id") not in (None, "")
                    }
                    self._catalog_ids = ids
            except (OSError, ValueError, TypeError):
                self._catalog_ids = None
            return self._catalog_ids

    def _validate_product_id(self, product_id: Any, *, require_catalog: bool = True) -> str:
        if not isinstance(product_id, str) or not is_valid_product_id(product_id.strip()):
            raise ApiError(
                422,
                "validation_error",
                "Bitte prüfe deine Eingaben.",
                field_errors={"productId": "Ungültige Produkt-ID."},
            )
        clean = product_id.strip()
        known = self._known_product_ids() if require_catalog else None
        if known is not None and clean not in known:
            raise ApiError(
                422,
                "invalid_product",
                "Dieses Produkt ist nicht im aktuellen Katalog enthalten.",
                field_errors={"productId": "Dieses Produkt ist nicht im aktuellen Katalog enthalten."},
            )
        return clean

    @staticmethod
    def _serialize(row: sqlite3.Row) -> dict[str, str]:
        return {"productId": row["product_id"], "addedAt": row["added_at"]}

    def list_items(self, user_id: str) -> dict[str, Any]:
        with self.db.connection() as conn:
            rows = conn.execute(
                f"""SELECT product_id, added_at FROM {self.table}
                   WHERE user_id = ? ORDER BY added_at DESC, product_id ASC""",
                (user_id,),
            ).fetchall()
        items = [self._serialize(row) for row in rows]
        return {
            "items": items,
            "count": len(items),
            "updatedAt": items[0]["addedAt"] if items else None,
        }

    def add_item(self, user_id: str, product_id: Any, added_at: Any = None) -> dict[str, Any]:
        clean_id = self._validate_product_id(product_id, require_catalog=True)
        now = iso_now()
        wanted_added_at = normalize_added_at(added_at) if added_at is not None else now
        with self.db.transaction() as conn:
            existing = conn.execute(
                f"SELECT product_id, added_at FROM {self.table} WHERE user_id = ? AND product_id = ?",
                (user_id, clean_id),
            ).fetchone()
            if existing is not None:
                return {"item": self._serialize(existing), "created": False, "count": self._count(conn, user_id)}
            conn.execute(
                f"""INSERT INTO {self.table} (user_id, product_id, added_at, created_at)
                   VALUES (?, ?, ?, ?)""",
                (user_id, clean_id, wanted_added_at, now),
            )
            count = self._count(conn, user_id)
        return {"item": {"productId": clean_id, "addedAt": wanted_added_at}, "created": True, "count": count}

    def remove_item(self, user_id: str, product_id: Any) -> dict[str, Any]:
        clean_id = self._validate_product_id(product_id, require_catalog=False)
        with self.db.transaction() as conn:
            existing = conn.execute(
                f"SELECT product_id, added_at FROM {self.table} WHERE user_id = ? AND product_id = ?",
                (user_id, clean_id),
            ).fetchone()
            if existing is None:
                # Idempotent: bereits entfernt (z. B. auf einem anderen Geraet) oder fremdes Produkt.
                return {"removed": False, "item": None, "count": self._count(conn, user_id)}
            conn.execute(
                f"DELETE FROM {self.table} WHERE user_id = ? AND product_id = ?",
                (user_id, clean_id),
            )
            count = self._count(conn, user_id)
        return {"removed": True, "item": self._serialize(existing), "count": count}

    def _count(self, conn: sqlite3.Connection, user_id: str) -> int:
        return int(
            conn.execute(f"SELECT COUNT(*) FROM {self.table} WHERE user_id = ?", (user_id,)).fetchone()[0]
        )


class CollectionService(ProductItemsService):
    """Sammlung ("Besitze ich") inklusive einmaligem Import eines lokalen Altbestands."""

    table = "collection_items"

    def import_items(self, user_id: str, items: Any) -> dict[str, Any]:
        if not isinstance(items, list):
            raise ApiError(422, "validation_error", "Bitte prüfe deine Eingaben.", field_errors={"items": "Ungültige Liste."})
        if len(items) > MAX_IMPORT_ITEMS:
            raise ApiError(
                422,
                "validation_error",
                f"Es können höchstens {MAX_IMPORT_ITEMS} Einträge auf einmal übernommen werden.",
                field_errors={"items": "Zu viele Einträge."},
            )

        prepared: dict[str, str] = {}
        skipped = 0
        for entry in items:
            if not isinstance(entry, dict):
                skipped += 1
                continue
            product_id = entry.get("productId")
            if not isinstance(product_id, str) or not is_valid_product_id(product_id.strip()):
                skipped += 1
                continue
            clean_id = product_id.strip()
            if clean_id in prepared:
                skipped += 1
                continue
            prepared[clean_id] = normalize_added_at(entry.get("addedAt"))

        if not prepared:
            return {"imported": 0, "skipped": skipped, "count": self.list_items(user_id)["count"]}

        now = iso_now()
        imported = 0
        with self.db.transaction() as conn:
            for product_id, added_at in prepared.items():
                cursor = conn.execute(
                    f"""INSERT OR IGNORE INTO {self.table} (user_id, product_id, added_at, created_at)
                       VALUES (?, ?, ?, ?)""",
                    (user_id, product_id, added_at, now),
                )
                if cursor.rowcount > 0:
                    imported += 1
                else:
                    skipped += 1
            count = self._count(conn, user_id)
        return {"imported": imported, "skipped": skipped, "count": count}
