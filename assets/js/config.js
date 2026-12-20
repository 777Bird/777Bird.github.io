/** Zentrale, app-weite Konstanten. */

export const ROUTES = Object.freeze({
  home: '/',
  products: '/produkte',
  library: '/bibliothek',
  wishlist: '/wunschliste',
  login: '/anmelden',
  register: '/registrieren',
  forgotPassword: '/passwort-vergessen',
  resetPassword: '/passwort-zuruecksetzen',
  account: '/konto',
});

export const APP_NAME = 'My KKNEKKI Collection';

/** Anzahl Produkte, die pro "Mehr laden"-Schritt zusaetzlich gerendert werden. */
export const PAGE_SIZE = 24;

/** LocalStorage-Namensraum der persoenlichen Sammlung (Version 1). */
export const COLLECTION_STORAGE_PREFIX = 'kknekki.collection.v1';

/**
 * Kennung des frueheren rein lokalen Sammlungs-Speichers.
 * Dient nur noch als Schluessel fuer den einmaligen Altbestand-Import
 * (`kknekki.collection.v1:local`); Gaeste halten ihre Sammlung fluechtig im
 * Speicher, angemeldete Nutzer verwenden ihre Benutzer-ID ueber die API.
 */
export const DEFAULT_OWNER_ID = 'local';

/** UI-Praeferenzen (z. B. Grid-/Listenansicht) – getrennt von der Sammlung. */
export const UI_STORAGE_KEY = 'kknekki.ui.v1';

/** Basis-Pfad der Backend-API (gleiche Origin wie die Website). */
export const API_BASE_URL = '/api';

/** Intervall fuer den Hintergrund-Abgleich der Sammlung (Cross-Device-Sync). */
export const COLLECTION_SYNC_POLL_MS = 20000;

/** Intervall fuer den Hintergrund-Abgleich der Wunschliste (Cross-Device-Sync). */
export const WISHLIST_SYNC_POLL_MS = 20000;

/** Fehlermeldungen des Wunschlisten-Stores (parallel zur Sammlung). */
export const WISHLIST_ERROR_MESSAGES = Object.freeze({
  save: 'Die Wunschliste konnte nicht gespeichert werden.',
  update: 'Die Wunschliste konnte nicht aktualisiert werden.',
  import: 'Die Wunschliste konnte nicht aktualisiert werden.',
});

export const PLACEHOLDER_IMAGE = './assets/img/product-placeholder.svg';

export const SORT_OPTIONS = Object.freeze([
  { value: 'empfohlen', label: 'Empfohlen' },
  { value: 'name-asc', label: 'Alphabetisch A–Z' },
  { value: 'name-desc', label: 'Alphabetisch Z–A' },
  { value: 'newest', label: 'Neueste Produkte' },
  { value: 'owned', label: 'Bereits in meiner Sammlung' },
]);

export const LIBRARY_SORT_OPTIONS = Object.freeze([
  { value: 'recent', label: 'Zuletzt hinzugefügt' },
  { value: 'name-asc', label: 'Alphabetisch A–Z' },
  { value: 'name-desc', label: 'Alphabetisch Z–A' },
  { value: 'newest', label: 'Neueste Produkte' },
]);

export const OWNERSHIP_OPTIONS = Object.freeze([
  { value: '', label: 'Alle Produkte' },
  { value: 'owned', label: 'In meiner Sammlung' },
  { value: 'unowned', label: 'Noch nicht in meiner Sammlung' },
]);

export const LAYOUT_OPTIONS = Object.freeze(['grid', 'list']);

/** Kategorien, die auf der Startseite als Kollektions-Kacheln erscheinen. */
export const HOME_CATEGORY_TILES = Object.freeze([
  { key: 'mix', handle: '25268' },
  { key: 'slim', handle: '25480' },
  { key: 'plain', handle: '25512' },
  { key: 'glitter', handle: '21868' },
  { key: 'velvet', handle: '25281' },
  { key: 'bundles', handle: '23307' },
  { key: 'editions', handle: '29151' },
  { key: 'accessoires', handle: '29106' },
]);

/** Produkte fuer die editoriale Collage im Hero-Bereich (echte Katalogprodukte). */
export const HOME_HERO_PRODUCTS = Object.freeze({
  main: '29151',
  side: '25480',
});

/** Fallback-Metadaten, falls data/products.json einmal ohne Facetten ausgeliefert wird. */
export const FALLBACK_COLOR_META = Object.freeze([
  { key: 'BEIGE', label: 'Beige', hex: '#D8C4A7' },
  { key: 'BROWN', label: 'Braun', hex: '#98745D' },
  { key: 'GREY', label: 'Grau', hex: '#A9ADAF' },
  { key: 'BLACK', label: 'Schwarz', hex: '#3F4445' },
  { key: 'WHITE', label: 'Weiß', hex: '#F4F1EA' },
  { key: 'YELLOW', label: 'Gelb', hex: '#E5C25E' },
  { key: 'ORANGE', label: 'Orange', hex: '#E59A6B' },
  { key: 'PINK', label: 'Pink', hex: '#E3A1B4' },
  { key: 'RED', label: 'Rot', hex: '#C96E68' },
  { key: 'GREEN', label: 'Grün', hex: '#8CA98F' },
  { key: 'BLUE', label: 'Blau', hex: '#7D9DBE' },
  { key: 'PURPLE', label: 'Violett', hex: '#9E8BBF' },
  { key: 'none', label: 'Ohne Farbangabe', hex: '#D8D3CB' },
]);

export const FALLBACK_CATEGORY_LABELS = Object.freeze({
  mix: 'Mix',
  slim: 'Slim',
  plain: 'Plain',
  glitter: 'Glitter',
  velvet: 'Velvet',
  bundles: 'Bundles',
  editions: 'Editionen',
  rhinestone: 'Rhinestone',
  accessoires: 'Accessoires',
  other: 'Weitere',
});
