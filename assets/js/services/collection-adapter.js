import { COLLECTION_STORAGE_PREFIX, DEFAULT_OWNER_ID } from '../config.js';

/**
 * Persistenz-Schicht der persoenlichen Sammlung.
 *
 * Die App kennt nur die schmale Schnittstelle eines "CollectionAdapter"
 * (load / save / subscribe). Heute schreibt der LocalStorageCollectionAdapter in den
 * Browser-Speicher; morgen kann ein ApiCollectionAdapter (z. B. REST/GraphQL mit
 * Benutzerkonto) dieselbe Schnittstelle bedienen, ohne dass sich Views oder Store
 * aendern muessen. Jede Sammlung gehoert einer ownerId – damit sind mehrere
 * Benutzer auf demselben Geraet bzw. in derselben App sauber getrennt.
 */

export const COLLECTION_SCHEMA_VERSION = 1;

export class CollectionStorageError extends Error {
  constructor(message, options = {}) {
    super(message, options);
    this.name = 'CollectionStorageError';
  }
}

function normalizeAddedAt(value) {
  if (typeof value === 'string' && !Number.isNaN(Date.parse(value))) return value;
  return new Date().toISOString();
}

/** Akzeptiert sowohl das aktuelle Snapshot-Format als auch ein einfaches Array (Migration). */
export function sanitizeCollectionItems(rawItems) {
  const source = Array.isArray(rawItems)
    ? rawItems
    : Array.isArray(rawItems?.items)
      ? rawItems.items
      : [];
  const items = [];
  const seen = new Set();

  for (const rawItem of source) {
    const productId =
      typeof rawItem === 'string' || typeof rawItem === 'number'
        ? String(rawItem)
        : rawItem && typeof rawItem === 'object'
          ? String(rawItem.productId ?? '')
          : '';
    if (!productId || seen.has(productId)) continue;
    seen.add(productId);
    items.push({
      productId,
      addedAt: normalizeAddedAt(rawItem && typeof rawItem === 'object' ? rawItem.addedAt : null),
    });
  }
  return items;
}

function toRecord(ownerId, items) {
  return {
    version: COLLECTION_SCHEMA_VERSION,
    ownerId,
    updatedAt: new Date().toISOString(),
    items: items.map((item) => ({ productId: item.productId, addedAt: item.addedAt })),
  };
}

function parseStoredValue(rawValue) {
  if (rawValue == null) return { items: [], updatedAt: null, recovered: false };
  try {
    const parsed = JSON.parse(rawValue);
    const items = sanitizeCollectionItems(parsed);
    const updatedAt =
      parsed && typeof parsed === 'object' && typeof parsed.updatedAt === 'string' ? parsed.updatedAt : null;
    const recovered = Array.isArray(parsed)
      ? false
      : Boolean(parsed && typeof parsed === 'object' && !Array.isArray(parsed.items));
    return { items, updatedAt, recovered };
  } catch (error) {
    return { items: [], updatedAt: null, recovered: true, error };
  }
}

export class LocalStorageCollectionAdapter {
  constructor({ storage = getBrowserStorage(), prefix = COLLECTION_STORAGE_PREFIX } = {}) {
    this.storage = storage;
    this.prefix = prefix;
    this.kind = 'localStorage';
  }

  storageKey(ownerId) {
    return `${this.prefix}:${encodeURIComponent(String(ownerId || DEFAULT_OWNER_ID))}`;
  }

  async load(ownerId) {
    if (!this.storage) {
      throw new CollectionStorageError('Der Browser-Speicher ist nicht verfuegbar.');
    }
    let rawValue;
    try {
      rawValue = this.storage.getItem(this.storageKey(ownerId));
    } catch (error) {
      throw new CollectionStorageError('Die gespeicherte Sammlung konnte nicht gelesen werden.', { cause: error });
    }
    const parsed = parseStoredValue(rawValue);
    if (parsed.recovered && rawValue) {
      // Beschaedigte Daten werden nicht geloescht, sondern fuer eine moegliche Rettung gesichert.
      try {
        this.storage.setItem(`${this.storageKey(ownerId)}:recovered:${Date.now()}`, rawValue);
      } catch {
        /* Quarantaene ist optional – die App funktioniert auch ohne sie. */
      }
      console.warn('Gespeicherte Sammlung war unlesbar und wurde zurueckgesetzt.');
    }
    return { items: parsed.items, updatedAt: parsed.updatedAt, recovered: parsed.recovered };
  }

  async save(ownerId, snapshot) {
    if (!this.storage) {
      throw new CollectionStorageError('Der Browser-Speicher ist nicht verfuegbar.');
    }
    try {
      this.storage.setItem(this.storageKey(ownerId), JSON.stringify(toRecord(ownerId, snapshot.items || [])));
    } catch (error) {
      throw new CollectionStorageError(
        'Die Sammlung konnte nicht gespeichert werden. Der Browser-Speicher ist voll oder blockiert.',
        { cause: error },
      );
    }
  }

  /** Synchronisiert Aenderungen, die in einem anderen Tab vorgenommen wurden. */
  subscribe(ownerId, listener) {
    if (typeof window === 'undefined' || typeof window.addEventListener !== 'function') return () => {};
    const key = this.storageKey(ownerId);
    const handler = (event) => {
      if (event.storageArea && this.storage && event.storageArea !== this.storage) return;
      if (event.key !== null && event.key !== key) return;
      const parsed = parseStoredValue(event.key === null ? null : event.newValue);
      listener({ items: parsed.items, updatedAt: parsed.updatedAt });
    };
    window.addEventListener('storage', handler);
    return () => window.removeEventListener('storage', handler);
  }
}

/** Fluechtiger Fallback, falls LocalStorage nicht verfuegbar ist (z. B. strikte Privatsphaere-Modi). */
export class MemoryCollectionAdapter {
  constructor() {
    this.records = new Map();
    this.kind = 'memory';
  }

  async load(ownerId) {
    const record = this.records.get(String(ownerId));
    return record
      ? { items: record.items.map((item) => ({ ...item })), updatedAt: record.updatedAt, recovered: false }
      : { items: [], updatedAt: null, recovered: false };
  }

  async save(ownerId, snapshot) {
    this.records.set(String(ownerId), {
      items: (snapshot.items || []).map((item) => ({ productId: item.productId, addedAt: item.addedAt })),
      updatedAt: new Date().toISOString(),
    });
  }

  subscribe() {
    return () => {};
  }
}

export function getBrowserStorage() {
  try {
    return typeof window !== 'undefined' ? window.localStorage : null;
  } catch {
    return null;
  }
}

/** Schluessel der frueheren rein lokalen Sammlung (wird beim ersten Login ins Konto uebernommen). */
export const LEGACY_LOCAL_COLLECTION_KEY = `${COLLECTION_STORAGE_PREFIX}:${DEFAULT_OWNER_ID}`;

/**
 * Liest einen noch nicht uebernommenen lokalen Altbestand aus dem LocalStorage.
 * Defekte oder leere Werte werden nicht zur Uebernahme angeboten.
 */
export function readLegacyLocalCollection(storage = getBrowserStorage()) {
  if (!storage) return null;
  let rawValue = null;
  try {
    rawValue = storage.getItem(LEGACY_LOCAL_COLLECTION_KEY);
  } catch {
    return null;
  }
  if (!rawValue) return null;
  const parsed = parseStoredValue(rawValue);
  if (!parsed.items.length) return null;
  return { key: LEGACY_LOCAL_COLLECTION_KEY, items: parsed.items };
}

/** Entfernt den Altbestand nach erfolgreicher Uebernahme (nur den Hauptschluessel). */
export function clearLegacyLocalCollection(storage = getBrowserStorage()) {
  if (!storage) return;
  try {
    storage.removeItem(LEGACY_LOCAL_COLLECTION_KEY);
  } catch {
    /* Beim naechsten Login wird die Uebernahme idempotent wiederholt. */
  }
}

/**
 * Waehlt den besten verfuegbaren Adapter. Gibt zusaetzlich zurueck, ob dauerhaft
 * gespeichert wird, damit die UI darauf hinweisen kann.
 */
export function createDefaultCollectionAdapter(storage = getBrowserStorage()) {
  if (!storage) {
    return { adapter: new MemoryCollectionAdapter(), persistent: false, reason: 'Browser-Speicher nicht verfuegbar' };
  }
  try {
    const probeKey = `${COLLECTION_STORAGE_PREFIX}:__probe__`;
    storage.setItem(probeKey, '1');
    storage.removeItem(probeKey);
    return { adapter: new LocalStorageCollectionAdapter({ storage }), persistent: true, reason: null };
  } catch (error) {
    return { adapter: new MemoryCollectionAdapter(), persistent: false, reason: error?.message || 'Browser-Speicher blockiert' };
  }
}

/**
 * Zustands- und Regel-Schicht der Sammlung. Sie kennt keine DOM-Details und keine
 * Produktdaten – nur Produkt-IDs, Zeitstempel und den konfigurierten Adapter.
 */
export class CollectionStore {
  constructor({ adapter, ownerId = DEFAULT_OWNER_ID, messages = null }) {
    const hasLoad = typeof adapter?.load === 'function';
    const hasSave =
      typeof adapter?.save === 'function' ||
      (typeof adapter?.addItem === 'function' && typeof adapter?.removeItem === 'function');
    if (!adapter || !hasLoad || !hasSave) {
      throw new TypeError('CollectionStore benoetigt einen Adapter mit load() und save() oder addItem()/removeItem().');
    }
    this.adapter = adapter;
    this.ownerId = String(ownerId || DEFAULT_OWNER_ID);
    this._messages = {
      save: messages?.save || 'Die Sammlung konnte nicht gespeichert werden.',
      update: messages?.update || 'Die Sammlung konnte nicht aktualisiert werden.',
      import: messages?.import || 'Die bestehende Sammlung konnte nicht übernommen werden.',
    };
    this._items = new Map();
    this._listeners = new Set();
    this._unsubscribeAdapter = null;
    this._loaded = false;
  }

  async init() {
    const stored = await this.adapter.load(this.ownerId);
    this._items = new Map(sanitizeCollectionItems(stored.items).map((item) => [item.productId, item]));
    this._loaded = true;
    if (typeof this.adapter.subscribe === 'function' && !this._unsubscribeAdapter) {
      this._unsubscribeAdapter = this.adapter.subscribe(this.ownerId, (externalSnapshot) => {
        this._items = new Map(
          sanitizeCollectionItems(externalSnapshot?.items).map((item) => [item.productId, item]),
        );
        this._emit({ type: 'sync' });
      });
    }
    return this.getSnapshot();
  }

  destroy() {
    if (this._unsubscribeAdapter) {
      this._unsubscribeAdapter();
      this._unsubscribeAdapter = null;
    }
    this._listeners.clear();
  }

  get count() {
    return this._items.size;
  }

  has(productId) {
    return this._items.has(String(productId));
  }

  getEntry(productId) {
    const entry = this._items.get(String(productId));
    return entry ? { ...entry } : null;
  }

  /** Neueste zuerst – praktisch fuer die Startseiten-Vorschau. */
  getItems() {
    return Array.from(this._items.values())
      .map((entry) => ({ ...entry }))
      .sort((a, b) => {
        const timeDiff = Date.parse(b.addedAt) - Date.parse(a.addedAt);
        return timeDiff !== 0 ? timeDiff : a.productId.localeCompare(b.productId);
      });
  }

  getSnapshot() {
    const items = this.getItems();
    return { ownerId: this.ownerId, count: items.length, items, loaded: this._loaded };
  }

  async _save(nextItems) {
    try {
      await this.adapter.save(this.ownerId, { items: Array.from(nextItems.values()) });
    } catch (error) {
      throw this._wrapError(error, this._messages.save);
    }
  }

  /** API-Fehler (mit Status/Code) unveraendert weiterreichen, lokale Fehler vereinheitlichen. */
  _wrapError(error, fallbackMessage) {
    if (error instanceof CollectionStorageError) return error;
    if (error && typeof error.status === 'number' && typeof error.code === 'string') return error;
    return new CollectionStorageError(fallbackMessage, { cause: error });
  }

  async add(productId, addedAt = null) {
    const id = String(productId ?? '').trim();
    if (!id) throw new TypeError('add() benoetigt eine Produkt-ID.');
    const existing = this._items.get(id);
    if (existing) return { changed: false, owned: true, entry: { ...existing } };

    let entry = { productId: id, addedAt: normalizeAddedAt(addedAt) };

    if (typeof this.adapter.addItem === 'function') {
      // Serverseitige Persistenz: Der Server bestaetigt Eintrag und Zeitstempel.
      let response;
      try {
        response = await this.adapter.addItem(this.ownerId, entry);
      } catch (error) {
        throw this._wrapError(error, this._messages.save);
      }
      if (response && typeof response === 'object' && response.item && response.item.productId) {
        entry = {
          productId: String(response.item.productId),
          addedAt: normalizeAddedAt(response.item.addedAt),
        };
      }
      if (this._items.has(entry.productId)) {
        return { changed: false, owned: true, entry: { ...this._items.get(entry.productId) } };
      }
      const next = new Map(this._items);
      next.set(entry.productId, entry);
      this._items = next;
      this._emit({ type: 'add', productId: entry.productId, entry: { ...entry } });
      return { changed: true, owned: true, entry: { ...entry } };
    }

    const next = new Map(this._items);
    next.set(id, entry);
    await this._save(next); // erst speichern, dann Zustand aendern -> kein Geisterzustand bei Speicherfehler
    this._items = next;
    this._emit({ type: 'add', productId: id, entry: { ...entry } });
    return { changed: true, owned: true, entry: { ...entry } };
  }

  async remove(productId) {
    const id = String(productId ?? '').trim();
    const existing = this._items.get(id);
    if (!existing) return { changed: false, owned: false, entry: null };

    let removedFromServer = true;
    if (typeof this.adapter.removeItem === 'function') {
      let response;
      try {
        response = await this.adapter.removeItem(this.ownerId, id);
      } catch (error) {
        throw this._wrapError(error, this._messages.update);
      }
      removedFromServer = Boolean(response?.removed);
    }

    const next = new Map(this._items);
    next.delete(id);
    if (typeof this.adapter.removeItem !== 'function') {
      await this._save(next);
    }
    this._items = next;
    this._emit({ type: 'remove', productId: id, entry: { ...existing } });
    return { changed: true, owned: false, entry: { ...existing }, removedFromServer };
  }

  /**
   * Uebernimmt einen lokalen Altbestand (z. B. aus der Zeit vor dem Benutzerkonto)
   * in die serverseitige Sammlung. Bereits vorhandene Eintraege bleiben unveraendert.
   */
  async importLegacy(legacyItems) {
    if (typeof this.adapter.importItems !== 'function') return { imported: 0, skipped: 0 };
    const items = sanitizeCollectionItems(legacyItems);
    if (!items.length) return { imported: 0, skipped: 0 };
    let result;
    try {
      result = await this.adapter.importItems(this.ownerId, items);
    } catch (error) {
      throw this._wrapError(error, this._messages.import);
    }
    if (Number(result?.imported) > 0) {
      try {
        const stored = await this.adapter.load(this.ownerId);
        this._items = new Map(
          sanitizeCollectionItems(stored?.items).map((item) => [item.productId, item]),
        );
        this._emit({ type: 'import' });
      } catch {
        /* Der naechste Abgleich (Fokus/Polling) holt den Stand nach. */
      }
    }
    return result;
  }

  async restore(entry) {
    if (!entry?.productId) return { changed: false, owned: false, entry: null };
    return this.add(entry.productId, entry.addedAt);
  }

  async toggle(productId) {
    return this.has(productId) ? this.remove(productId) : this.add(productId);
  }

  subscribe(listener) {
    if (typeof listener !== 'function') return () => {};
    this._listeners.add(listener);
    return () => this._listeners.delete(listener);
  }

  _emit(change = null) {
    const snapshot = this.getSnapshot();
    for (const listener of Array.from(this._listeners)) {
      try {
        listener(snapshot, change);
      } catch (error) {
        console.error('Listener der Sammlung ist fehlgeschlagen:', error);
      }
    }
  }
}
