import { escapeHtml } from '../utils/dom.js';
import { icon } from './icons.js';

/** Wiederverwendbare Toolbar-Bausteine fuer "Alle Produkte" und "Meine Bibliothek". */

export function renderSearchControl({ value = '', id, placeholder = 'Produktnamen suchen …' }) {
  const safeValue = escapeHtml(value);
  return `<label class="control search-control" for="${escapeHtml(id)}">
    <span class="control__label">Suche</span>
    <span class="search-control__field">
      ${icon('search', 'search-control__icon')}
      <input class="search-control__input" id="${escapeHtml(id)}" type="search" name="search" value="${safeValue}" placeholder="${escapeHtml(placeholder)}" autocomplete="off" autocapitalize="off" spellcheck="false" enterkeyhint="search" data-search-input aria-label="Nach Produktnamen suchen" />
      <button class="search-control__clear" type="button" data-action="clear-search" aria-label="Suche leeren"${value ? '' : ' hidden'}>${icon('close')}</button>
    </span>
  </label>`;
}

export function renderSelectControl({ id, label, name, value = '', options, dataAttribute = 'filter' }) {
  const optionHtml = options
    .map((option) => {
      const optionValue = String(option.value ?? '');
      const selected = optionValue === String(value ?? '') ? ' selected' : '';
      return `<option value="${escapeHtml(optionValue)}"${selected}>${escapeHtml(option.label)}</option>`;
    })
    .join('');
  return `<label class="control select-control" for="${escapeHtml(id)}">
    <span class="control__label">${escapeHtml(label)}</span>
    <span class="select-control__field">
      <select id="${escapeHtml(id)}" name="${escapeHtml(name)}" data-${escapeHtml(dataAttribute)}="${escapeHtml(name)}">${optionHtml}</select>
      ${icon('chevronDown', 'select-control__chevron')}
    </span>
  </label>`;
}

export function renderLayoutToggle(layout = 'grid') {
  const isGrid = layout !== 'list';
  return `<div class="layout-toggle" role="group" aria-label="Ansicht wechseln">
    <button class="layout-toggle__button${isGrid ? ' is-active' : ''}" type="button" data-action="set-layout" data-layout="grid" aria-pressed="${isGrid}" title="Rasteransicht" aria-label="Rasteransicht">${icon('grid')}</button>
    <button class="layout-toggle__button${!isGrid ? ' is-active' : ''}" type="button" data-action="set-layout" data-layout="list" aria-pressed="${!isGrid}" title="Listenansicht" aria-label="Listenansicht">${icon('list')}</button>
  </div>`;
}

export function renderActiveFilterChips(chips = []) {
  if (!chips.length) return '';
  return `<div class="active-filters" aria-label="Aktive Filter">
    <span class="active-filters__label">Aktive Filter</span>
    <div class="active-filters__list">
      ${chips
        .map(
          (chip) =>
            `<button class="filter-chip" type="button" data-action="remove-filter" data-filter="${escapeHtml(chip.key)}" aria-label="${escapeHtml(chip.label)} entfernen"><span>${escapeHtml(chip.label)}</span>${icon('close')}</button>`,
        )
        .join('')}
      <button class="active-filters__reset" type="button" data-action="reset-filters">Alle zurücksetzen</button>
    </div>
  </div>`;
}

/** Baut die Chip-Beschriftungen aus dem aktuellen Filterzustand. */
export function buildFilterChips({ state, catalog }) {
  const chips = [];
  const search = state.search.trim();
  if (search) chips.push({ key: 'search', label: `Suche: „${search}“` });
  if (state.color) chips.push({ key: 'color', label: `Farbe: ${catalog.getColorLabel(state.color)}` });
  if (state.category) {
    chips.push({ key: 'category', label: `Kategorie: ${catalog.getCategoryLabel(state.category)}` });
  }
  if (state.ownership === 'owned') chips.push({ key: 'ownership', label: 'In meiner Sammlung' });
  if (state.ownership === 'unowned') chips.push({ key: 'ownership', label: 'Noch nicht in meiner Sammlung' });
  return chips;
}

/** Preis- und kauf-freie Produktdarstellung: Bild mit responsivem srcset und Fehler-Fallback. */
export function imageUrl(source, width) {
  if (!source) return '';
  if (/[?&]width=\d+/.test(source)) return source.replace(/([?&])width=\d+/, `$1width=${width}`);
  return `${source}${source.includes('?') ? '&' : '?'}width=${width}`;
}

export function imageSrcSet(source, widths = [320, 480, 640, 800]) {
  if (!source) return '';
  return widths.map((width) => `${imageUrl(source, width)} ${width}w`).join(', ');
}

export function renderProductImage(
  product,
  {
    width = 640,
    widths = [320, 480, 640, 800],
    sizes = '(max-width: 599px) 45vw, (max-width: 999px) 30vw, 300px',
    loading = 'lazy',
    fetchPriority = 'auto',
    className = '',
    alt = null,
  } = {},
) {
  const source = product.image || product.images?.[0]?.src || '';
  const altText =
    alt ?? `${product.name}${product.colors?.length ? ` – ${product.colors.join(', ')}` : ''}`;
  if (!source) {
    const placeholder = './assets/img/product-placeholder.svg';
    return `<img class="product-image product-image--fallback${className ? ` ${className}` : ''}" src="${placeholder}" alt="${escapeHtml(altText)}" width="800" height="1000" loading="${loading}" decoding="async" data-product-image data-fallback-applied="true" />`;
  }
  return `<img class="product-image${className ? ` ${className}` : ''}" src="${escapeHtml(imageUrl(source, width))}" srcset="${escapeHtml(imageSrcSet(source, widths))}" sizes="${escapeHtml(sizes)}" alt="${escapeHtml(altText)}" width="800" height="1000" loading="${loading}" decoding="async" fetchpriority="${fetchPriority}" draggable="false" data-product-image data-fallback-applied="false" />`;
}

/** Farbpunkte + lesbare Farbbezeichnungen (deutsch) fuer Karten, Listen und Modal. */
export function renderColorInfo(product, catalog) {
  const keys = product.colors?.length ? product.colors : ['none'];
  const dots = keys
    .map((key, index) => {
      const label = catalog.getColorLabel(key);
      const hex = catalog.getColorHex(key);
      return `<span class="color-dot${key === 'WHITE' || key === 'none' ? ' color-dot--light' : ''}" style="--dot-color:${escapeHtml(hex)};--dot-index:${index}" title="${escapeHtml(label)}"></span>`;
    })
    .join('');
  const text = keys.map((key) => catalog.getColorLabel(key)).join(' · ');
  return { dots, text };
}

export function renderBadges(product) {
  const badges = [];
  if (product.isNew) badges.push('<span class="badge badge--new">Neu</span>');
  if (!product.available) badges.push('<span class="badge badge--soldout">Ausverkauft</span>');
  return badges.join('');
}

/**
 * Sichtbarer Beschriftungstext des Besitz-Buttons. Er ist zugleich der zugaengliche
 * Name des Buttons (kein abweichendes aria-label), damit die Beschriftung eindeutig
 * dem sichtbaren Zustand entspricht.
 */
export function ownButtonText(owned) {
  return owned ? 'In meiner Sammlung ✓' : 'Besitze ich';
}

export function ownButtonTitle(product, owned) {
  return owned
    ? `„${product.name}“ aus deiner Sammlung entfernen`
    : `„${product.name}“ zu deiner Sammlung hinzufügen`;
}

function ownButtonContent(owned) {
  return owned
    ? '<span class="own-button__text">In meiner <span class="own-button__nowrap">Sammlung <span class="own-button__check">✓</span></span></span>'
    : `${icon('plus', 'own-button__icon')}<span class="own-button__text">Besitze ich</span>`;
}

export function renderOwnButton(product, owned, { variant = '' } = {}) {
  const safeId = escapeHtml(product.id);
  const title = escapeHtml(ownButtonTitle(product, owned));
  return `<button class="own-button${owned ? ' is-owned' : ''}${variant ? ` own-button--${variant}` : ''}" type="button" data-action="toggle-owned" data-product-id="${safeId}" aria-pressed="${owned}" title="${title}">${ownButtonContent(owned)}</button>`;
}

/** Aktualisiert einen bereits gerenderten Besitz-Button ohne Re-Render der ganzen Karte. */
export function setOwnButtonState(button, product, owned) {
  if (!button) return;
  const wasOwned = button.classList.contains('is-owned');
  button.classList.toggle('is-owned', owned);
  button.setAttribute('aria-pressed', String(owned));
  button.setAttribute('title', ownButtonTitle(product, owned));
  button.innerHTML = ownButtonContent(owned);
  if (owned && !wasOwned) {
    button.classList.remove('is-popping');
    // Reflow erzwingen, damit die kleine Pop-Animation bei jedem Hinzufuegen startet.
    void button.offsetWidth;
    button.classList.add('is-popping');
  }
}

/* ------------------------------------------------------------- Wunschliste */

export function wishButtonLabel(product, wishlisted) {
  return wishlisted
    ? `„${product.name}“ von der Wunschliste entfernen`
    : `„${product.name}“ zur Wunschliste hinzufügen`;
}

/**
 * Herz-Button fuer Karten, Listen und Produktdetail. Der Zustand wird ueber
 * `aria-pressed` und `is-active` abgebildet; die Beschriftung bleibt zugaenglich.
 */
export function renderWishButton(product, wishlisted = false, { variant = '' } = {}) {
  const safeId = escapeHtml(product.id);
  const label = escapeHtml(wishButtonLabel(product, wishlisted));
  return `<button class="wish-button${wishlisted ? ' is-active' : ''}${variant ? ` wish-button--${variant}` : ''}" type="button" data-action="toggle-wishlist" data-product-id="${safeId}" aria-pressed="${wishlisted}" aria-label="${label}" title="${label}">${icon('heart', 'wish-button__icon')}</button>`;
}

/** Aktualisiert einen bereits gerenderten Herz-Button ohne Re-Render der Karte. */
export function setWishButtonState(button, product, wishlisted) {
  if (!button) return;
  const wasActive = button.classList.contains('is-active');
  button.classList.toggle('is-active', wishlisted);
  button.setAttribute('aria-pressed', String(wishlisted));
  const label = wishButtonLabel(product, wishlisted);
  button.setAttribute('aria-label', label);
  button.setAttribute('title', label);
  if (wishlisted && !wasActive) {
    button.classList.remove('is-popping');
    // Reflow erzwingen, damit die dezente Herz-Animation bei jedem Hinzufuegen startet.
    void button.offsetWidth;
    button.classList.add('is-popping');
  } else if (!wishlisted) {
    button.classList.remove('is-popping');
  }
}

/** Beschrifteter Entfernen-Button fuer die Wunschliste-Seite. */
export function renderWishlistRemoveButton(product) {
  const safeId = escapeHtml(product.id);
  const label = escapeHtml(wishButtonLabel(product, true));
  return `<button class="wishlist-remove" type="button" data-action="toggle-wishlist" data-product-id="${safeId}" aria-label="${label}" title="${label}">${icon('heart', 'wishlist-remove__icon')}<span>Entfernen</span></button>`;
}

/** Gleicht alle Herz-Buttons innerhalb eines Containers mit dem Wunschlisten-Snapshot ab. */
export function applyWishlistState(root, snapshot, catalog) {
  if (!root || !catalog) return;
  const wishlisted = new Set((snapshot?.items || []).map((entry) => String(entry.productId)));
  root.querySelectorAll('.wish-button[data-action="toggle-wishlist"][data-product-id]').forEach((button) => {
    const product = catalog.byId.get(String(button.dataset.productId));
    if (!product) return;
    setWishButtonState(button, product, wishlisted.has(product.id));
    button.closest('[data-product-card]')?.classList.toggle('is-wishlisted', wishlisted.has(product.id));
  });
}

/** Gleicht alle Besitz-Buttons innerhalb eines Containers mit dem Sammlungs-Snapshot ab. */
export function applyOwnershipState(root, snapshot, catalog) {
  if (!root || !catalog) return;
  const owned = new Set((snapshot?.items || []).map((entry) => String(entry.productId)));
  root.querySelectorAll('[data-action="toggle-owned"][data-product-id]').forEach((button) => {
    const product = catalog.byId.get(String(button.dataset.productId));
    if (!product) return;
    setOwnButtonState(button, product, owned.has(product.id));
    button.closest('[data-product-card]')?.classList.toggle('is-owned', owned.has(product.id));
  });
}
