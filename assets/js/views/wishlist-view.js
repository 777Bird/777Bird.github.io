import { LIBRARY_SORT_OPTIONS, PAGE_SIZE, ROUTES } from '../config.js';
import { debounce, escapeHtml } from '../utils/dom.js';
import { formatNumber } from '../utils/format.js';
import { filterProducts, sortLibraryProducts } from '../utils/products.js';
import { buildHash } from '../router.js';
import {
  applyOwnershipState,
  buildFilterChips,
  renderActiveFilterChips,
  renderLayoutToggle,
  renderSearchControl,
  renderSelectControl,
} from '../components/controls.js';
import { renderCollectionItem } from '../components/product-card.js';
import { icon, ringIllustration } from '../components/icons.js';

const DEFAULT_FILTERS = Object.freeze({
  search: '',
  color: '',
  category: '',
  sort: 'recent',
});

/**
 * "Wunschliste": zeigt ausschliesslich die vom Nutzer favorisierten Produkte –
 * durchsuchbar, filterbar, sortierbar und wahlweise als Raster oder Liste.
 * Jeder Eintrag laesst sich direkt ueber den Entfernen-Button bzw. das Herz
 * von der Wunschliste nehmen.
 */
export class WishlistView {
  constructor(ctx) {
    this.ctx = ctx;
    this.root = null;
    this.content = null;
    this.facts = null;
    this.state = { ...DEFAULT_FILTERS };
    this.visibleCount = PAGE_SIZE;
    this._abort = null;
    this._searchDebounce = debounce(() => {
      this._afterFilterChange({ resetPage: true });
    }, 160);
  }

  mount(root, route) {
    this.root = root;
    this.state = this._stateFromRoute(route);
    this.visibleCount = PAGE_SIZE;
    this._abort = new AbortController();
    this._renderShell();
    this._bindEvents();
    this._renderContent();
  }

  applyRoute(route) {
    if (!this.root) return;
    this._searchDebounce.cancel();
    this.state = this._stateFromRoute(route);
    this.visibleCount = PAGE_SIZE;
    if (this.content?.querySelector('[data-wishlist-toolbar]')) {
      this._syncControls();
      this._renderResults();
    } else {
      this._renderContent();
    }
  }

  destroy() {
    this._searchDebounce.cancel();
    this._abort?.abort();
    this._abort = null;
    this.root = null;
    this.content = null;
    this.facts = null;
  }

  _stateFromRoute(route) {
    const { catalog } = this.ctx;
    const query = route?.query || new URLSearchParams();
    const colorKeys = new Set(catalog.facets.colors.map((entry) => entry.key));
    const categoryKeys = new Set(catalog.facets.categories.map((entry) => entry.key));

    const search = (query.get('suche') || '').replace(/\s+/g, ' ').trim().slice(0, 120);
    let color = (query.get('farbe') || '').trim();
    if (color && color !== 'none') color = color.toUpperCase();
    if (!colorKeys.has(color)) color = '';

    let category = (query.get('kategorie') || '').trim().toLowerCase();
    if (!categoryKeys.has(category)) category = '';

    const sort = (query.get('sort') || '').trim();
    return {
      search,
      color,
      category,
      sort: LIBRARY_SORT_OPTIONS.some((option) => option.value === sort) ? sort : DEFAULT_FILTERS.sort,
    };
  }

  _queryFromState() {
    const params = new URLSearchParams();
    const { search, color, category, sort } = this.state;
    if (search.trim()) params.set('suche', search.trim());
    if (color) params.set('farbe', color);
    if (category) params.set('kategorie', category);
    if (sort && sort !== DEFAULT_FILTERS.sort) params.set('sort', sort);
    return params;
  }

  _writeUrl() {
    const params = this._queryFromState();
    const target = buildHash(ROUTES.wishlist, params);
    const current = `#${window.location.hash.replace(/^#/, '')}`;
    if (current !== target) {
      window.history.replaceState(null, '', target);
    }
  }

  _hasActiveFilters() {
    return Boolean(this.state.search.trim() || this.state.color || this.state.category);
  }

  _wishlistSnapshot() {
    return this.ctx.wishlistStore?.getSnapshot() || { count: 0, items: [] };
  }

  /** Liefert die tatsaechlich im Katalog vorhandenen Wunschlisten-Produkte + Zusatzinfos. */
  _wishlistedEntries(snapshot = this._wishlistSnapshot()) {
    const { catalog } = this.ctx;
    const addedAtByProductId = new Map();
    const products = [];
    for (const entry of snapshot.items || []) {
      const product = catalog.byId.get(entry.productId);
      if (!product) continue;
      products.push(product);
      addedAtByProductId.set(product.id, entry.addedAt);
    }
    return { products, addedAtByProductId };
  }

  _isGuest() {
    return Boolean(this.ctx.auth) && !this.ctx.auth.isAuthenticated();
  }

  _loginHref() {
    const params = new URLSearchParams({ weiter: ROUTES.wishlist });
    return buildHash(ROUTES.login, params);
  }

  _registerHref() {
    const params = new URLSearchParams({ weiter: ROUTES.wishlist });
    return buildHash(ROUTES.register, params);
  }

  _renderShell() {
    const guest = this._isGuest();
    const lead = guest
      ? 'Deine Wunschliste wird in deinem Konto gespeichert und auf allen deinen Geräten synchronisiert. Melde dich an, um deine Favoriten zu sehen.'
      : 'Hier sammelst du Produkte, die du im Blick behalten möchtest. Deine Wunschliste ist dauerhaft in deinem Konto gespeichert und auf allen deinen Geräten verfügbar.';
    this.root.innerHTML = `<section class="page-head" aria-labelledby="wishlist-title">
      <div class="container page-head__inner">
        <p class="eyebrow"><span class="eyebrow__line" aria-hidden="true"></span>Deine Favoriten</p>
        <h1 id="wishlist-title">Wunschliste</h1>
        <p class="page-head__lead">${lead}</p>
        <div class="page-head__actions">
          <a class="btn btn--secondary" href="#/produkte" data-wishlist-back>${icon('grid')}<span>Zur Produktübersicht</span></a>
        </div>
        ${guest ? '' : '<ul class="page-head__facts" data-wishlist-facts aria-label="Deine Wunschliste in Zahlen"></ul>'}
      </div>
    </section>

    <section class="catalog-section wishlist-section" aria-label="Deine Wunschliste">
      <div class="container" data-wishlist-content></div>
    </section>`;

    this.content = this.root.querySelector('[data-wishlist-content]');
    this.facts = this.root.querySelector('[data-wishlist-facts]');
  }

  _guestHtml() {
    return `<div class="empty-state wishlist-guest" data-wishlist-guest>
      <div class="empty-state__art">${ringIllustration('empty-state__svg')}</div>
      <p class="eyebrow eyebrow--center">Nur mit Benutzerkonto</p>
      <h2>Melde dich an, um deine Wunschliste zu sehen.</h2>
      <p>Deine Wunschliste wird direkt in deinem Konto gespeichert und auf jedem Gerät automatisch geladen. Als Gast kannst du den Katalog ansehen, aber nichts auf deine Wunschliste setzen.</p>
      <div class="library-guest__actions">
        <a class="btn btn--primary btn--lg" href="${escapeHtml(this._loginHref())}">${icon('user')}<span>Anmelden</span></a>
        <a class="btn btn--secondary btn--lg" href="${escapeHtml(this._registerHref())}">Registrieren</a>
      </div>
      <p class="library-guest__hint">Noch kein Konto? Mit der Registrierung dauert es nur wenige Sekunden – deine Favoriten bleiben dann dauerhaft erhalten.</p>
    </div>`;
  }

  _updateFacts(snapshot) {
    if (!this.facts) return;
    const total = this.ctx.catalog.products.length;
    const count = this._wishlistedEntries(snapshot).products.length;
    this.facts.innerHTML = `<li>${icon('heart')}<span><strong data-fact="wishlist">${formatNumber(count)}</strong> ${count === 1 ? 'Produkt' : 'Produkte'} auf deiner Wunschliste</span></li>
      <li>${icon('sparkles')}<span>von <strong>${formatNumber(total)}</strong> Produkten insgesamt</span></li>`;
  }

  _emptyStateHtml() {
    return `<div class="empty-state" data-wishlist-empty>
      <div class="empty-state__art">${ringIllustration('empty-state__svg')}</div>
      <p class="eyebrow eyebrow--center">Noch keine Favoriten</p>
      <h2>Deine Wunschliste ist noch leer.</h2>
      <p>Entdecke unsere Produkte und füge deine Favoriten hinzu.</p>
      <a class="btn btn--primary btn--lg" href="#/produkte">Zur Produktübersicht ${icon('arrowRight')}</a>
    </div>`;
  }

  _selectOptions(facetEntries, allLabel) {
    return [{ value: '', label: allLabel }, ...facetEntries.map((entry) => ({ value: entry.key, label: entry.label }))];
  }

  _toolbarHtml() {
    const { catalog } = this.ctx;
    const layout = this.ctx.preferences.get('layout');
    return `<div class="toolbar" data-wishlist-toolbar role="search" aria-label="Wunschliste durchsuchen und filtern">
      <div class="toolbar__top">
        ${renderSearchControl({
          value: this.state.search,
          id: 'wishlist-search',
          placeholder: 'Wunschliste durchsuchen …',
        })}
        <div class="toolbar__layout">
          <span class="control__label">Ansicht</span>
          ${renderLayoutToggle(layout)}
        </div>
      </div>
      <div class="toolbar__filters toolbar__filters--library">
        ${renderSelectControl({
          id: 'wishlist-filter-color',
          label: 'Farbe',
          name: 'color',
          value: this.state.color,
          options: this._selectOptions(catalog.facets.colors, 'Alle Farben'),
        })}
        ${renderSelectControl({
          id: 'wishlist-filter-category',
          label: 'Kategorie',
          name: 'category',
          value: this.state.category,
          options: this._selectOptions(catalog.facets.categories, 'Alle Kategorien'),
        })}
        ${renderSelectControl({
          id: 'wishlist-filter-sort',
          label: 'Sortierung',
          name: 'sort',
          value: this.state.sort,
          options: LIBRARY_SORT_OPTIONS,
        })}
      </div>
    </div>
    <div data-active-filters></div>
    <div class="results-bar">
      <p class="results-bar__count" data-results-count role="status" aria-live="polite"></p>
    </div>
    <div data-results></div>`;
  }

  _renderContent() {
    if (!this.root || !this.content) return;
    if (this._isGuest()) {
      this.content.innerHTML = this._guestHtml();
      return;
    }
    const snapshot = this._wishlistSnapshot();
    this._updateFacts(snapshot);
    const wishlistCount = this._wishlistedEntries(snapshot).products.length;

    if (wishlistCount === 0) {
      this.content.innerHTML = this._emptyStateHtml();
      return;
    }

    this.content.innerHTML = this._toolbarHtml();
    this._syncControls();
    this._renderResults();
  }

  _bindEvents() {
    const options = { signal: this._abort.signal };
    const root = this.root;

    root.addEventListener(
      'input',
      (event) => {
        const input = event.target.closest?.('[data-search-input]');
        if (!input) return;
        this.state.search = input.value;
        this._setClearButtonVisibility(input.value);
        this._searchDebounce();
      },
      options,
    );

    root.addEventListener(
      'change',
      (event) => {
        const select = event.target.closest?.('select[data-filter]');
        if (!select) return;
        const key = select.dataset.filter;
        if (key === 'sort') {
          this.state.sort = select.value;
          this._afterFilterChange({ resetPage: false });
          return;
        }
        if (key === 'color' || key === 'category') {
          this.state[key] = select.value;
          this._afterFilterChange({ resetPage: true });
        }
      },
      options,
    );

    root.addEventListener(
      'click',
      (event) => {
        const button = event.target.closest?.('[data-action]');
        if (!button) return;
        const action = button.dataset.action;

        if (action === 'clear-search') {
          const input = root.querySelector('[data-search-input]');
          this._searchDebounce.cancel();
          this.state.search = '';
          if (input) {
            input.value = '';
            this._setClearButtonVisibility('');
            input.focus({ preventScroll: true });
          }
          this._afterFilterChange({ resetPage: true });
          return;
        }

        if (action === 'remove-filter') {
          const key = button.dataset.filter;
          this._searchDebounce.cancel();
          if (key === 'search') this.state.search = '';
          else if (key === 'color') this.state.color = '';
          else if (key === 'category') this.state.category = '';
          this._syncControls();
          this._afterFilterChange({ resetPage: true });
          return;
        }

        if (action === 'reset-filters') {
          this._searchDebounce.cancel();
          this.state = { ...this.state, search: '', color: '', category: '' };
          this._syncControls();
          this._afterFilterChange({ resetPage: true });
          return;
        }

        if (action === 'set-layout') {
          const layout = button.dataset.layout === 'list' ? 'list' : 'grid';
          this.ctx.preferences.set('layout', layout);
          this._syncLayoutToggle();
          this._renderResults();
          const activeButton = this.root.querySelector(`[data-action="set-layout"][data-layout="${layout}"]`);
          activeButton?.focus({ preventScroll: true });
          return;
        }

        if (action === 'load-more') {
          this.visibleCount += PAGE_SIZE;
          this._renderResults({ focusLoadMore: true });
        }
      },
      options,
    );
  }

  _setClearButtonVisibility(value) {
    const clearButton = this.root?.querySelector('[data-action="clear-search"]');
    if (clearButton) clearButton.hidden = !value;
  }

  _syncControls() {
    if (!this.root) return;
    const input = this.root.querySelector('[data-search-input]');
    if (input && input.value !== this.state.search) input.value = this.state.search;
    this._setClearButtonVisibility(this.state.search);

    const colorSelect = this.root.querySelector('#wishlist-filter-color');
    if (colorSelect) colorSelect.value = this.state.color;
    const categorySelect = this.root.querySelector('#wishlist-filter-category');
    if (categorySelect) categorySelect.value = this.state.category;
    const sortSelect = this.root.querySelector('#wishlist-filter-sort');
    if (sortSelect) sortSelect.value = this.state.sort;
    this._syncLayoutToggle();
  }

  _syncLayoutToggle() {
    if (!this.root) return;
    const layout = this.ctx.preferences.get('layout');
    this.root.querySelectorAll('[data-action="set-layout"]').forEach((button) => {
      const active = button.dataset.layout === layout;
      button.classList.toggle('is-active', active);
      button.setAttribute('aria-pressed', String(active));
    });
  }

  _afterFilterChange({ resetPage = true } = {}) {
    if (!this.root) return;
    if (resetPage) this.visibleCount = PAGE_SIZE;
    this._writeUrl();
    this._renderResults();
  }

  _noResultsHtml() {
    return `<div class="empty-state empty-state--compact" data-wishlist-no-results>
      <div class="empty-state__art">${ringIllustration('empty-state__svg')}</div>
      <h2>Keine Produkte auf deiner Wunschliste gefunden.</h2>
      <p>Für diese Suche und Filterkombination gibt es auf deiner Wunschliste keine Treffer. Passe deine Auswahl an oder setze die Filter zurück.</p>
      <button class="btn btn--primary" type="button" data-action="reset-filters">${icon('refresh')}<span>Filter zurücksetzen</span></button>
    </div>`;
  }

  _renderResults({ focusLoadMore = false } = {}) {
    if (!this.root) return;
    const { catalog, store } = this.ctx;
    const snapshot = this._wishlistSnapshot();
    const { products: wishlistProducts, addedAtByProductId } = this._wishlistedEntries(snapshot);
    const ownedSet = new Set((store?.getSnapshot()?.items || []).map((entry) => entry.productId));
    const layout = this.ctx.preferences.get('layout') === 'list' ? 'list' : 'grid';

    const filtered = filterProducts(wishlistProducts, {
      search: this.state.search,
      color: this.state.color,
      category: this.state.category,
    });
    const sorted = sortLibraryProducts(filtered, this.state.sort, addedAtByProductId);
    const totalMatching = sorted.length;
    const visible = sorted.slice(0, this.visibleCount);
    const filtersActive = this._hasActiveFilters();
    const wishlistTotal = wishlistProducts.length;

    const countElement = this.root.querySelector('[data-results-count]');
    if (countElement) {
      countElement.innerHTML = filtersActive
        ? `<strong>${formatNumber(totalMatching)}</strong> von ${formatNumber(wishlistTotal)} ${wishlistTotal === 1 ? 'Produkt' : 'Produkten'} auf deiner Wunschliste entsprechen deinen Filtern`
        : `<strong>${formatNumber(wishlistTotal)}</strong> ${wishlistTotal === 1 ? 'Produkt' : 'Produkte'} auf deiner Wunschliste`;
    }

    const chipsContainer = this.root.querySelector('[data-active-filters]');
    if (chipsContainer) {
      chipsContainer.innerHTML = filtersActive
        ? renderActiveFilterChips(buildFilterChips({ state: this.state, catalog }))
        : '';
    }

    const results = this.root.querySelector('[data-results]');
    if (!results) return;
    results.dataset.totalMatching = String(totalMatching);
    results.dataset.visible = String(visible.length);
    results.dataset.wishlistTotal = String(wishlistTotal);

    if (totalMatching === 0) {
      results.innerHTML = this._noResultsHtml();
      if (focusLoadMore) this._focusAfterRender(results, null);
      return;
    }

    const gridClass = `product-grid${layout === 'list' ? ' product-grid--list' : ''}`;
    const hasMore = visible.length < totalMatching;
    const itemsHtml = visible
      .map((product, index) =>
        renderCollectionItem(product, {
          owned: ownedSet.has(product.id),
          wishlisted: true,
          showWishlistRemove: true,
          catalog,
          layout,
          index,
        }),
      )
      .join('');

    results.innerHTML = `<div class="${gridClass}" data-product-grid data-layout="${layout}">
        ${itemsHtml}
      </div>
      ${
        hasMore
          ? `<div class="load-more" data-load-more>
              <button class="btn btn--secondary btn--load-more" type="button" data-action="load-more">${icon('chevronDown')}<span>Mehr laden</span></button>
              <p class="load-more__status">${formatNumber(visible.length)} von ${formatNumber(totalMatching)} Produkten werden angezeigt</p>
            </div>`
          : `<p class="load-more__end" data-load-more-end>${icon('check')}<span>Alle ${formatNumber(totalMatching)} ${totalMatching === 1 ? 'Produkt ist' : 'Produkte sind'} angezeigt</span></p>`
      }`;

    if (focusLoadMore) this._focusAfterRender(results, visible.length);
  }

  _focusAfterRender(results, visibleCount) {
    if (visibleCount !== null) {
      const loadMore = results.querySelector('[data-action="load-more"]');
      if (loadMore) {
        loadMore.focus({ preventScroll: true });
        return;
      }
    }
    const cards = results.querySelectorAll('[data-product-card]');
    cards[cards.length - 1]?.querySelector('[data-action="open-product"]')?.focus({ preventScroll: true });
  }

  /** Die Wunschliste zeigt ausschliesslich ihre eigenen Eintraege: bei Aenderungen neu aufbauen. */
  onWishlistChange() {
    if (!this.root) return;
    this._renderContent();
  }

  /** Sammlungsaenderungen (z. B. "Besitze ich") aktualisieren die Karten ohne Neuaufbau. */
  onCollectionChange(snapshot) {
    if (!this.root) return;
    applyOwnershipState(this.root, snapshot, this.ctx.catalog);
  }
}
