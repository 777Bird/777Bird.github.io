import { FALLBACK_CATEGORY_LABELS, FALLBACK_COLOR_META } from '../config.js';

/**
 * Laedt den Produktkatalog (data/products.json) und validiert/normalisiert ihn.
 * Fehlerhafte Einzelprodukte werden uebersprungen, damit die Bibliothek auch bei
 * unvollstaendigen Daten weiter funktioniert.
 */
export class CatalogLoadError extends Error {
  constructor(message, options = {}) {
    super(message, options);
    this.name = 'CatalogLoadError';
  }
}

function cleanString(value) {
  return typeof value === 'string' || typeof value === 'number' ? String(value).trim() : '';
}

function positiveIntegerOrNull(value) {
  const numeric = Number(value);
  return Number.isFinite(numeric) && numeric > 0 ? Math.round(numeric) : null;
}

function normalizeColors(rawColors) {
  if (!Array.isArray(rawColors)) return [];
  const colors = [];
  for (const rawColor of rawColors) {
    const key = cleanString(rawColor).toUpperCase();
    if (key && key !== 'NONE' && !colors.includes(key)) colors.push(key);
  }
  return colors;
}

function normalizeImages(rawProduct) {
  const images = [];
  const seen = new Set();
  const sourceList = Array.isArray(rawProduct.images) ? rawProduct.images : [];

  for (const rawImage of sourceList) {
    let source = typeof rawImage === 'string' ? rawImage : rawImage?.src;
    source = cleanString(source);
    if (!source) continue;
    if (source.startsWith('//')) source = `https:${source}`;
    if (seen.has(source)) continue;
    seen.add(source);
    images.push({
      src: source,
      width: positiveIntegerOrNull(rawImage?.width),
      height: positiveIntegerOrNull(rawImage?.height),
    });
  }

  let primary = cleanString(rawProduct.image);
  if (primary.startsWith('//')) primary = `https:${primary}`;
  if (primary && !seen.has(primary)) {
    images.unshift({ src: primary, width: null, height: null });
  }
  return images;
}

function normalizeProduct(rawProduct, fallbackOrder) {
  if (!rawProduct || typeof rawProduct !== 'object') {
    throw new Error('Ungueltiger Produkteintrag');
  }
  const id = cleanString(rawProduct.id);
  const name = cleanString(rawProduct.name ?? rawProduct.title);
  if (!id || !name) {
    throw new Error('Produkt ohne ID oder Namen');
  }

  const handle = cleanString(rawProduct.handle) || id;
  const rawCategory = cleanString(rawProduct.category ?? rawProduct.categoryKey).toLowerCase();
  const category = /^[a-z0-9-]+$/.test(rawCategory) ? rawCategory : 'other';
  const images = normalizeImages(rawProduct);
  const image = cleanString(rawProduct.image) || images[0]?.src || '';
  const productUrl =
    cleanString(rawProduct.productUrl) || `https://kknekki.com/products/${encodeURIComponent(handle)}`;
  const createdAt = cleanString(rawProduct.createdAt ?? rawProduct.publishedAt);
  const publishedAt = cleanString(rawProduct.publishedAt ?? rawProduct.createdAt);
  const rawOrder = Number(rawProduct.order);

  return Object.freeze({
    id,
    handle,
    name,
    category,
    colors: Object.freeze(normalizeColors(rawProduct.colors)),
    image,
    images: Object.freeze(images.map((entry) => Object.freeze(entry))),
    productUrl,
    available: rawProduct.available !== false,
    isNew: Boolean(rawProduct.isNew),
    createdAt,
    publishedAt,
    order: Number.isFinite(rawOrder) ? rawOrder : fallbackOrder,
  });
}

function buildFacets(rawFacets, products) {
  const categoryCounts = new Map();
  const colorCounts = new Map();
  let withoutColor = 0;

  for (const product of products) {
    categoryCounts.set(product.category, (categoryCounts.get(product.category) || 0) + 1);
    if (product.colors.length === 0) withoutColor += 1;
    for (const color of product.colors) {
      colorCounts.set(color, (colorCounts.get(color) || 0) + 1);
    }
  }

  const categories = [];
  const rawCategories = Array.isArray(rawFacets?.categories) ? rawFacets.categories : [];
  for (const entry of rawCategories) {
    const key = cleanString(entry?.key);
    if (!key || !categoryCounts.has(key) || categories.some((item) => item.key === key)) continue;
    categories.push({
      key,
      label: cleanString(entry?.label) || FALLBACK_CATEGORY_LABELS[key] || key,
      count: categoryCounts.get(key),
    });
  }
  for (const [key, count] of categoryCounts) {
    if (categories.some((item) => item.key === key)) continue;
    const fallbackLabel = FALLBACK_CATEGORY_LABELS[key] || key.charAt(0).toUpperCase() + key.slice(1);
    categories.push({ key, label: fallbackLabel, count });
  }

  const fallbackMeta = new Map(FALLBACK_COLOR_META.map((entry) => [entry.key, entry]));
  const rawColors = Array.isArray(rawFacets?.colors) ? rawFacets.colors : [];
  const colorOrder = [];
  for (const entry of rawColors) {
    const key = cleanString(entry?.key).toUpperCase();
    if (key && !colorOrder.includes(key)) colorOrder.push(key);
  }
  for (const key of fallbackMeta.keys()) {
    if (!colorOrder.includes(key)) colorOrder.push(key);
  }
  for (const key of colorCounts.keys()) {
    if (!colorOrder.includes(key)) colorOrder.push(key);
  }

  const colors = [];
  for (const key of colorOrder) {
    const count = key === 'none' ? withoutColor : colorCounts.get(key) || 0;
    if (!count) continue;
    const rawEntry = rawColors.find((entry) => cleanString(entry?.key).toUpperCase() === key);
    const fallback = fallbackMeta.get(key);
    colors.push({
      key,
      label: cleanString(rawEntry?.label) || fallback?.label || key,
      hex: cleanString(rawEntry?.hex) || fallback?.hex || '#D8D3CB',
      count,
    });
  }

  return {
    categories: Object.freeze(categories.map((entry) => Object.freeze(entry))),
    colors: Object.freeze(colors.map((entry) => Object.freeze(entry))),
  };
}

export async function loadCatalog({ url = './data/products.json', fetchImpl = globalThis.fetch } = {}) {
  if (typeof fetchImpl !== 'function') {
    throw new CatalogLoadError('Dieser Browser unterstützt das Laden der Produktdaten nicht.');
  }

  let response;
  try {
    response = await fetchImpl(url, { cache: 'no-cache' });
  } catch (error) {
    throw new CatalogLoadError(
      'Die Produktdaten konnten nicht geladen werden. Bitte prüfe deine Verbindung und versuche es erneut.',
      { cause: error },
    );
  }

  if (!response.ok) {
    throw new CatalogLoadError(
      `Die Produktdaten konnten nicht geladen werden (HTTP ${response.status}). Bitte versuche es erneut.`,
    );
  }

  let rawCatalog;
  try {
    rawCatalog = await response.json();
  } catch (error) {
    throw new CatalogLoadError('Die Produktdatei ist beschädigt und konnte nicht gelesen werden.', {
      cause: error,
    });
  }

  if (!rawCatalog || !Array.isArray(rawCatalog.products)) {
    throw new CatalogLoadError('Die Produktdatei hat ein unerwartetes Format.');
  }

  const products = [];
  const seenIds = new Set();
  let skippedCount = 0;

  rawCatalog.products.forEach((rawProduct, index) => {
    try {
      const product = normalizeProduct(rawProduct, index);
      if (seenIds.has(product.id)) {
        skippedCount += 1;
        return;
      }
      seenIds.add(product.id);
      products.push(product);
    } catch (error) {
      skippedCount += 1;
      console.warn(`Produkt an Position ${index} wurde uebersprungen:`, error);
    }
  });

  if (products.length === 0) {
    throw new CatalogLoadError('Es konnten keine gültigen Produkte geladen werden.');
  }

  const facets = buildFacets(rawCatalog.facets, products);
  const categoryByKey = new Map(facets.categories.map((entry) => [entry.key, entry]));
  const colorByKey = new Map(facets.colors.map((entry) => [entry.key, entry]));
  const byId = new Map(products.map((product) => [product.id, product]));
  const byHandle = new Map(products.map((product) => [product.handle, product]));

  const meta = Object.freeze({
    ...(rawCatalog.meta && typeof rawCatalog.meta === 'object' ? rawCatalog.meta : {}),
    productCount: products.length,
    skippedCount,
  });

  return Object.freeze({
    meta,
    facets,
    products: Object.freeze(products),
    byId,
    byHandle,
    categoryByKey,
    colorByKey,
    getCategoryLabel(key) {
      return categoryByKey.get(key)?.label || FALLBACK_CATEGORY_LABELS[key] || 'Weitere';
    },
    getColorLabel(key) {
      return colorByKey.get(key)?.label || FALLBACK_COLOR_META.find((entry) => entry.key === key)?.label || key;
    },
    getColorHex(key) {
      return colorByKey.get(key)?.hex || FALLBACK_COLOR_META.find((entry) => entry.key === key)?.hex || '#D8D3CB';
    },
  });
}
