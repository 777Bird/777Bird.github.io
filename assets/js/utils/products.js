import { normalizeSearch } from './dom.js';

const collator = new Intl.Collator('de', { sensitivity: 'base', numeric: true });

export function matchesSearch(product, searchQuery) {
  const query = normalizeSearch(searchQuery);
  if (!query) return true;
  return normalizeSearch(product.name).includes(query);
}

export function matchesColor(product, colorKey) {
  if (!colorKey) return true;
  if (colorKey === 'none') return product.colors.length === 0;
  return product.colors.includes(colorKey);
}

/**
 * Filtert eine Produktliste. "owned" / "unowned" werden nur dort eingesetzt, wo der
 * Besitzstatus eine Rolle spielt (Alle Produkte); die Bibliothek uebergibt ''.
 */
export function filterProducts(products, { search = '', color = '', category = '', ownership = '', ownedSet = null } = {}) {
  return products.filter((product) => {
    if (!matchesSearch(product, search)) return false;
    if (!matchesColor(product, color)) return false;
    if (category && product.category !== category) return false;
    if (ownership && ownedSet) {
      const owned = ownedSet.has(product.id);
      if (ownership === 'owned' && !owned) return false;
      if (ownership === 'unowned' && owned) return false;
    }
    return true;
  });
}

/** Sortierung fuer "Alle Produkte". */
export function sortCatalogProducts(products, sort, ownedSet = new Set()) {
  const list = [...products];
  switch (sort) {
    case 'name-asc':
      return list.sort((a, b) => collator.compare(a.name, b.name) || a.order - b.order);
    case 'name-desc':
      return list.sort((a, b) => collator.compare(b.name, a.name) || a.order - b.order);
    case 'newest':
      return list.sort((a, b) => {
        const timeA = Date.parse(a.createdAt) || 0;
        const timeB = Date.parse(b.createdAt) || 0;
        return timeB - timeA || a.order - b.order;
      });
    case 'owned':
      return list.sort((a, b) => {
        const ownedDiff = Number(ownedSet.has(b.id)) - Number(ownedSet.has(a.id));
        return ownedDiff || a.order - b.order;
      });
    case 'empfohlen':
    default:
      return list.sort((a, b) => a.order - b.order);
  }
}

/** Sortierung fuer "Meine Bibliothek" (Standard: zuletzt hinzugefuegt). */
export function sortLibraryProducts(products, sort, addedAtByProductId = new Map()) {
  const list = [...products];
  switch (sort) {
    case 'name-asc':
      return list.sort((a, b) => collator.compare(a.name, b.name) || a.order - b.order);
    case 'name-desc':
      return list.sort((a, b) => collator.compare(b.name, a.name) || a.order - b.order);
    case 'newest':
      return list.sort((a, b) => {
        const timeA = Date.parse(a.createdAt) || 0;
        const timeB = Date.parse(b.createdAt) || 0;
        return timeB - timeA || a.order - b.order;
      });
    case 'recent':
    default:
      return list.sort((a, b) => {
        const timeA = Date.parse(addedAtByProductId.get(a.id)) || 0;
        const timeB = Date.parse(addedAtByProductId.get(b.id)) || 0;
        return timeB - timeA || a.order - b.order;
      });
  }
}
