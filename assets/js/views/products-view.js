import { OWNERSHIP_OPTIONS, PAGE_SIZE, ROUTES, SORT_OPTIONS } from '../config.js';
import { debounce, escapeHtml } from '../utils/dom.js';
import { formatNumber } from '../utils/format.js';
import { filterProducts, sortCatalogProducts } from '../utils/products.js';
import { buildHash } from '../router.js';
import {
  applyWishlistState,
  buildFilterChips,
  renderActiveFilterChips,
  renderLayoutToggle,
  renderSearchControl,
  renderSelectControl,
  setOwnButtonState,
} from '../components/controls.js';
import { renderCollectionItem } from '../components/product-card.js';
import { icon, ringIllustration } from '../components/icons.js';

const DEFAULT_FILTERS = Object.freeze({
  search: '',
  color: '',
  category: '',
  ownership: '',
  sort: 'empfohlen',
});

/**
 * "Alle Produkte": Suche, Filter, Sortierung, Raster-/Listenansicht und schrittweises
 * Nachladen. Der Filterzustand wird mit der URL (Hash-Query) synchron gehalten, damit
 * Ansichten teilbar sind und der Zurueck-Button des Browsers funktioniert.
 */
export class ProductsView {
  constructor(ctx) {
    this.ctx = ctx;
    this.root = null;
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
    this._renderResults();
  }

  applyRoute(route) {
    if (!this.root) return;
    this._searchDebounce.cancel();
    this.state = this._stateFromRoute(route);
    this.visibleCount = PAGE_SIZE;
    this._syncControls();
    this._renderResults();
  }

  destroy() {
    this._searchDebounce.cancel();
    this._abort?.abort();
    this._abort = null;
    this.root = null;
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

    const ownership = (query.get('bestand') || '').trim();
    const sort = (query.get('sort') || '').trim();

    return {
      search,
      color,
      category,
      ownership: OWNERSHIP_OPTIONS.some((option) => option.value === ownership) ? ownership : '',
      sort: SORT_OPTIONS.some((option) => option.value === sort) ? sort : DEFAULT_FILTERS.sort,
    };
  }

  _queryFromState() {
    const params = new URLSearchParams();
    const { search, color, category, ownership, sort } = this.state;
    if (search.trim()) params.set('suche', search.trim());
    if (color) params.set('farbe', color);
    if (category) params.set('kategorie', category);
    if (ownership) params.set('bestand', ownership);
    if (sort && sort !== DEFAULT_FILTERS.sort) params.set('sort', sort);
    return params;
  }

  _writeUrl() {
    const params = this._queryFromState();
    const target = buildHash(ROUTES.products, params);
    if (`#${window.location.hash.replace(/^#/, '')}` !== target) {
      window.history.replaceState(null, '', target);
    }
  }

  _hasActiveFilters() {
    return Boolean(this.state.search.trim() || this.state.color || this.state.category || this.state.ownership);
  }

  _selectOptions(facetEntries, allLabel) {
    return [{ value: '', label: allLabel }, ...facetEntries.map((entry) => ({ value: entry.key, label: entry.label }))];
  }

  _renderShell() {
    const { catalog } = this.ctx;
    const layout = this.ctx.preferences.get('layout');
    const total = catalog.products.length;

    this.root.innerHTML = `<section class="page-head" aria-labelledby="products-title">
      <div class="container page-head__inner">
        <p class="eyebrow"><span class="eyebrow__line" aria-hidden="true"></span>Die ganze Kollektion</p>
        <h1 id="products-title">Alle Produkte</h1>
        <p class="page-head__lead">Durchsuche die komplette KKNEKKI-Kollektion, filtere nach Farben und Kategorien und markiere jedes Stück, das du bereits besitzt.</p>
        <ul class="page-head__facts" aria-label="Katalog auf einen Blick">
          <li>${icon('sparkles')}<span><strong>${formatNumber(total)}</strong> Produkte</span></li>
          <li><span class="color-stack" aria-hidden="true">${catalog.facets.colors
            .filter((entry) => entry.key !== 'none')
            .slice(0, 6)
            .map((entry) => `<i style="--dot-color:${escapeHtml(entry.hex)}"></i>`)
            .join('')}</span><span><strong>${catalog.facets.colors.filter((entry) => entry.key !== 'none').length}</strong> Farben</span></li>
          <li>${icon('grid')}<span><strong>${catalog.facets.categories.length}</strong> Kategorien</span></li>
        </ul>
      </div>
    </section>

    <section class="catalog-section" aria-label="Produktkatalog">
      <div class="container">
        <div class="toolbar" role="search" aria-label="Produkte durchsuchen und filtern">
          <div class="toolbar__top">
            ${renderSearchControl({
              value: this.state.search,
              id: 'products-search',
              placeholder: 'Produkt suchen …',
            })}
            <div class="toolbar__layout">
              <span class="control__label">Ansicht</span>
              ${renderLayoutToggle(layout)}
            </div>
          </div>
          <div class="toolbar__filters">
            ${renderSelectControl({
              id: 'products-filter-color',
              label: 'Farbe',
              name: 'color',
              value: this.state.color,
              options: this._selectOptions(catalog.facets.colors, 'Alle Farben'),
            })}
            ${renderSelectControl({
              id: 'products-filter-category',
              label: 'Kategorie',
              name: 'category',
              value: this.state.category,
              options: this._selectOptions(catalog.facets.categories, 'Alle Kategorien'),
            })}
            ${renderSelectControl({
              id: 'products-filter-ownership',
              label: 'Bestand',
              name: 'ownership',
              value: this.state.ownership,
              options: OWNERSHIP_OPTIONS,
            })}
            ${renderSelectControl({
              id: 'products-filter-sort',
              label: 'Sortierung',
              name: 'sort',
              value: this.state.sort,
              options: SORT_OPTIONS,
            })}
          </div>
        </div>

        <div data-active-filters></div>
        <div class="results-bar">
          <p class="results-bar__count" data-results-count role="status" aria-live="polite"></p>
        </div>
        <div data-results></div>
      </div>
    </section>`;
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
        if (!(key in DEFAULT_FILTERS) || key === 'search' || key === 'sort') {
          if (key === 'sort') {
            this.state.sort = select.value;
            this._afterFilterChange({ resetPage: false });
          }
          return;
        }
        this.state[key] = select.value;
        this._afterFilterChange({ resetPage: true });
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
          else if (key === 'ownership') this.state.ownership = '';
          this._syncControls();
          this._afterFilterChange({ resetPage: true });
          return;
        }

        if (action === 'reset-filters') {
          this._searchDebounce.cancel();
          this.state = { ...this.state, search: '', color: '', category: '', ownership: '' };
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

    const colorSelect = this.root.querySelector('#products-filter-color');
    if (colorSelect) colorSelect.value = this.state.color;
    const categorySelect = this.root.querySelector('#products-filter-category');
    if (categorySelect) categorySelect.value = this.state.category;
    const ownershipSelect = this.root.querySelector('#products-filter-ownership');
    if (ownershipSelect) ownershipSelect.value = this.state.ownership;
    const sortSelect = this.root.querySelector('#products-filter-sort');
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

  _emptyResultsHtml() {
    return `<div class="empty-state empty-state--compact" data-empty-results>
      <div class="empty-state__art">${ringIllustration('empty-state__svg')}</div>
      <h2>Keine Produkte gefunden.</h2>
      <p>Für diese Suche und Filterkombination gibt es keine Treffer. Passe deine Auswahl an oder setze die Filter zurück.</p>
      <button class="btn btn--primary" type="button" data-action="reset-filters">${icon('refresh')}<span>Filter zurücksetzen</span></button>
    </div>`;
  }

  _renderResults({ focusLoadMore = false } = {}) {
    if (!this.root) return;
    const { catalog, store } = this.ctx;
    const snapshot = store.getSnapshot();
    const ownedSet = new Set(snapshot.items.map((entry) => entry.productId));
    const wishlistSet = new Set((this.ctx.wishlistStore?.getSnapshot()?.items || []).map((entry) => entry.productId));
    const layout = this.ctx.preferences.get('layout') === 'list' ? 'list' : 'grid';

    const filtered = filterProducts(catalog.products, {
      search: this.state.search,
      color: this.state.color,
      category: this.state.category,
      ownership: this.state.ownership,
      ownedSet,
    });
    const sorted = sortCatalogProducts(filtered, this.state.sort, ownedSet);
    const totalMatching = sorted.length;
    const visible = sorted.slice(0, this.visibleCount);
    const filtersActive = this._hasActiveFilters();
    const total = catalog.products.length;

    const countElement = this.root.querySelector('[data-results-count]');
    if (countElement) {
      countElement.innerHTML = filtersActive
        ? `<strong>${formatNumber(totalMatching)}</strong> von ${formatNumber(total)} Produkten entsprechen deinen Filtern`
        : `<strong>${formatNumber(total)}</strong> Produkte in der Kollektion`;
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

    if (totalMatching === 0) {
      results.innerHTML = this._emptyResultsHtml();
      if (focusLoadMore) this._focusAfterRender(results, null);
      return;
    }

    const gridClass = `product-grid${layout === 'list' ? ' product-grid--list' : ''}`;
    const hasMore = visible.length < totalMatching;
    const itemsHtml = visible
      .map((product, index) =>
        renderCollectionItem(product, {
          owned: ownedSet.has(product.id),
          wishlisted: wishlistSet.has(product.id),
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

  onCollectionChange(snapshot, change) {
    if (!this.root) return;
    // Bei Sortierung "Bereits in meiner Sammlung" oder aktivem Bestandsfilter kann
    // sich die Reihenfolge bzw. Zugehoerigkeit aendern -> komplett neu aufbauen.
    if (this.state.sort === 'owned' || this.state.ownership) {
      this._renderResults();
      return;
    }
    if (change && (change.type === 'add' || change.type === 'remove') && change.productId) {
      const product = this.ctx.catalog.byId.get(String(change.productId));
      if (!product) return;
      const owned = snapshot.items.some((entry) => entry.productId === product.id);
      this.root
        .querySelectorAll(`[data-product-card][data-product-id="${CSS.escape(product.id)}"]`)
        .forEach((card) => card.classList.toggle('is-owned', owned));
      this.root.querySelectorAll(`[data-action="toggle-owned"][data-product-id="${CSS.escape(product.id)}"]`).forEach((button) => {
        setOwnButtonState(button, product, owned);
      });
      return;
    }
    this._renderResults();
  }

  /** Wunschlisten-Aenderungen aktualisieren nur die Herz-Buttons (kein Neuaufbau noetig). */
  onWishlistChange(snapshot) {
    if (!this.root) return;
    applyWishlistState(this.root, snapshot, this.ctx.catalog);
  }
}
