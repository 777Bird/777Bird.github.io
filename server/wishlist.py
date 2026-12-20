"""Wunschliste eines Benutzers: dauerhaft im Konto, strikt pro Benutzer getrennt.

Die Wunschliste ist eine eigenstaendige Liste neben der Sammlung ("Besitze ich")
und nutzt dieselben Regeln (Katalogpruefung, Idempotenz, Session-Bindung).
"""

from __future__ import annotations

from .collection import ProductItemsService


class WishlistService(ProductItemsService):
    table = "wishlist_items"
