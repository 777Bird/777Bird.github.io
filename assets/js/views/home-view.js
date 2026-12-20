import { HOME_CATEGORY_TILES, HOME_HERO_PRODUCTS, ROUTES } from '../config.js';
import { buildHash } from '../router.js';
import { escapeHtml, productCountLabel } from '../utils/dom.js';
import { formatNumber, formatPercent, getProgressPercent } from '../utils/format.js';
import { brandMark, icon, ringIllustration } from '../components/icons.js';
import { renderProductCard } from '../components/product-card.js';
import { applyWishlistState, renderProductImage } from '../components/controls.js';

const STEPS = [
  {
    number: '01',
    tone: 'rose',
    icon: 'search',
    title: 'Entdecken',
    text: 'Durchstöbere die gesamte KKNEKKI-Kollektion und finde deine liebsten Farben, Modelle und Editionen.',
  },
  {
    number: '02',
    tone: 'sage',
    icon: 'check',
    title: 'Markieren',
    text: 'Tippe bei jedem Produkt, das du bereits besitzt, auf „Besitze ich“. Ein weiterer Tipp nimmt es wieder heraus.',
  },
  {
    number: '03',
    tone: 'butter',
    icon: 'library',
    title: 'Überblick behalten',
    text: 'Deine Bibliothek zeigt nur deine eigenen Produkte – durchsuchbar, filterbar und jederzeit griffbereit.',
  },
];

export class HomeView {
  constructor(ctx) {
    this.ctx = ctx;
    this.root = null;
    this.snapshot = null;
  }

  mount(root) {
    this.root = root;
    this.snapshot = this.ctx.store.getSnapshot();
    this.render();
  }

  destroy() {
    this.root = null;
  }

  render() {
    if (!this.root) return;
    const snapshot = this.snapshot || this.ctx.store.getSnapshot();
    this.snapshot = snapshot;
    this.root.innerHTML = [
      this._renderHero(snapshot),
      this._renderStats(snapshot),
      this._renderSteps(),
      this._renderCategories(),
      this._renderCollectionSection(snapshot),
      this._renderCta(),
    ].join('');
  }

  _heroProduct(handle, category, fallbackIndex) {
    const { catalog } = this.ctx;
    return (
      catalog.byHandle.get(handle) ||
      catalog.products.find((product) => product.category === category) ||
      catalog.products[fallbackIndex] ||
      catalog.products[0]
    );
  }

  _renderHero(snapshot) {
    const { catalog } = this.ctx;
    const main = this._heroProduct(HOME_HERO_PRODUCTS.main, 'editions', 0);
    const side = this._heroProduct(HOME_HERO_PRODUCTS.side, 'slim', 1);
    const percent = getProgressPercent(snapshot.count, catalog.products.length);
    const mainCategory = escapeHtml(catalog.getCategoryLabel(main.category));
    const sideCategory = escapeHtml(catalog.getCategoryLabel(side.category));

    return `<section class="hero" aria-labelledby="hero-title">
      <div class="container hero__inner">
        <div class="hero__copy">
          <p class="eyebrow hero__eyebrow"><span class="eyebrow__line" aria-hidden="true"></span>Deine digitale Sammlung</p>
          <h1 class="hero__title" id="hero-title">Deine persönliche <span class="hero__title-accent">KKNEKKI-Sammlung</span></h1>
          <p class="hero__lead">Entdecke alle KKNEKKI-Produkte und stelle deine eigene Sammlung zusammen. Markiere deine Lieblingsstücke und behalte den Überblick über alles, was du bereits besitzt.</p>
          <div class="hero__actions">
            <a class="btn btn--primary btn--lg" href="#/produkte">Produkte entdecken ${icon('arrowRight')}</a>
            <a class="btn btn--secondary btn--lg" href="#/bibliothek">${icon('library')}<span>Meine Bibliothek</span></a>
          </div>
          <ul class="hero__trust" aria-label="Hinweise">
            <li>${icon('check')}<span>Kein Shop – nur deine persönliche Sammlung</span></li>
            <li>${icon('lock')}<span>Synchron in deinem Konto gespeichert</span></li>
          </ul>
        </div>

        <div class="hero__visual">
          <div class="hero__halo hero__halo--rose" aria-hidden="true"></div>
          <div class="hero__halo hero__halo--sage" aria-hidden="true"></div>
          <span class="hero__bloom" aria-hidden="true">${brandMark('hero__bloom-mark')}</span>

          <figure class="hero-tile hero-tile--main media--${escapeHtml(main.category)}">
            <div class="hero-tile__image">
              ${renderProductImage(main, {
                width: 800,
                widths: [400, 600, 800, 1000],
                sizes: '(min-width: 900px) 320px, 44vw',
                loading: 'eager',
                fetchPriority: 'high',
                alt: '',
              })}
            </div>
            <figcaption class="hero-tile__caption">
              <span>${mainCategory}</span>
              <strong>${escapeHtml(main.name)}</strong>
            </figcaption>
          </figure>

          <figure class="hero-tile hero-tile--side media--${escapeHtml(side.category)}">
            <div class="hero-tile__image">
              ${renderProductImage(side, {
                width: 640,
                widths: [320, 480, 640, 800],
                sizes: '(min-width: 900px) 220px, 34vw',
                loading: 'eager',
                fetchPriority: 'auto',
                alt: '',
              })}
            </div>
            <figcaption class="hero-tile__caption">
              <span>${sideCategory}</span>
              <strong>${escapeHtml(side.name)}</strong>
            </figcaption>
          </figure>

          <div class="hero-float hero-float--top">
            ${icon('sparkles')}
            <span><strong>${formatNumber(catalog.products.length)}</strong> Produkte in der Kollektion</span>
          </div>

          <div class="hero-float hero-float--bottom">
            <span class="hero-float__icon">${icon('library')}</span>
            <span class="hero-float__text">
              <strong><span data-hero-owned>${formatNumber(snapshot.count)}</span> von ${formatNumber(catalog.products.length)}</strong>
              <small>${this._isGuest() ? 'nach der Anmeldung' : 'in deiner Sammlung'}</small>
            </span>
            <span class="hero-float__bar" aria-hidden="true"><i data-hero-bar style="width:${Math.min(100, percent)}%"></i></span>
          </div>
        </div>
      </div>
    </section>`;
  }

  _isGuest() {
    return Boolean(this.ctx.auth) && !this.ctx.auth.isAuthenticated();
  }

  _statsHint(snapshot) {
    const total = this.ctx.catalog.products.length;
    if (this._isGuest()) return 'Melde dich an, um deine Sammlung zu speichern.';
    if (snapshot.count === 0) return 'Noch kein Produkt markiert – leg einfach los.';
    if (snapshot.count >= total) return 'Vollständig – du besitzt alle Produkte der Kollektion.';
    return `${formatNumber(snapshot.count)} von ${formatNumber(total)} Produkten gesammelt`;
  }

  _renderStats(snapshot) {
    const total = this.ctx.catalog.products.length;
    const percent = getProgressPercent(snapshot.count, total);
    return `<section class="hero-stats container" aria-label="Deine Sammlung in Zahlen">
      <div class="stats-card">
        <div class="stat">
          <span class="stat__label">Verfügbare Produkte</span>
          <strong class="stat__value" data-stat="total">${formatNumber(total)}</strong>
          <span class="stat__hint">aus der aktuellen KKNEKKI-Kollektion</span>
        </div>
        <div class="stat">
          <span class="stat__label">In meiner Sammlung</span>
          <strong class="stat__value" data-stat="owned">${formatNumber(snapshot.count)}</strong>
          <span class="stat__hint">von dir als vorhanden markiert</span>
        </div>
        <div class="stat stat--progress">
          <span class="stat__label">Fortschritt meiner Sammlung</span>
          <strong class="stat__value" data-stat="percent">${formatPercent(percent)}</strong>
          <div class="progress" role="progressbar" aria-label="Fortschritt deiner Sammlung" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${percent}" data-progress>
            <span data-progress-bar style="width:${percent}%"></span>
          </div>
          <span class="stat__hint" data-stat-hint>${escapeHtml(this._statsHint(snapshot))}</span>
        </div>
      </div>
    </section>`;
  }

  _renderSteps() {
    return `<section class="section home-steps" aria-labelledby="steps-title">
      <div class="container">
        <header class="section-heading section-heading--center">
          <p class="eyebrow">So einfach geht’s</p>
          <h2 id="steps-title">In drei Schritten zur eigenen Übersicht</h2>
        </header>
        <div class="steps-grid">
          ${STEPS.map(
            (step) => `<article class="step-card step-card--${step.tone}">
              <div class="step-card__top">
                <span class="step-card__number">${step.number}</span>
                <span class="step-card__icon">${icon(step.icon)}</span>
              </div>
              <h3>${step.title}</h3>
              <p>${step.text}</p>
            </article>`,
          ).join('')}
        </div>
      </div>
    </section>`;
  }

  _renderCategories() {
    const { catalog } = this.ctx;
    const tiles = HOME_CATEGORY_TILES.map((tile) => {
      const facet = catalog.categoryByKey.get(tile.key);
      if (!facet) return '';
      const product =
        catalog.byHandle.get(tile.handle) || catalog.products.find((item) => item.category === tile.key);
      if (!product) return '';
      return `<a class="category-tile" href="#/produkte?kategorie=${encodeURIComponent(tile.key)}" aria-label="${escapeHtml(facet.label)} – ${facet.count} Produkte ansehen">
        <span class="category-tile__media media--${escapeHtml(tile.key)}">
          ${renderProductImage(product, {
            width: 480,
            widths: [240, 360, 480, 640],
            sizes: '(min-width: 1000px) 260px, (min-width: 600px) 40vw, 44vw',
            loading: 'lazy',
            alt: '',
            className: 'category-tile__image',
          })}
          <span class="category-tile__count">${facet.count}</span>
        </span>
        <span class="category-tile__body">
          <span class="category-tile__title">${escapeHtml(facet.label)} ${icon('arrowRight')}</span>
          <span class="category-tile__sub">${productCountLabel(facet.count)}</span>
        </span>
      </a>`;
    }).join('');

    return `<section class="section section--tinted home-categories" aria-labelledby="categories-title">
      <div class="container">
        <header class="section-heading section-heading--split">
          <div>
            <p class="eyebrow">Kollektionen</p>
            <h2 id="categories-title">Finde deine Farben</h2>
          </div>
          <p class="section-heading__text">Von zeitlosen Neutrals über leuchtende Mixe bis zu den limitierten Editionen – wähle eine Kollektion und stöbere weiter.</p>
        </header>
        <div class="category-grid">${tiles}</div>
        <div class="section-footer">
          <a class="btn btn--secondary" href="#/produkte">Alle ${formatNumber(catalog.products.length)} Produkte ansehen ${icon('arrowRight')}</a>
        </div>
      </div>
    </section>`;
  }

  _isWishlisted(productId) {
    return Boolean(this.ctx.wishlistStore?.has(productId));
  }

  _collectionContent(snapshot) {
    const { catalog } = this.ctx;
    if (this._isGuest()) {
      return `<div class="collection-callout collection-callout--guest">
        <div class="collection-callout__art">${ringIllustration('collection-callout__svg')}</div>
        <div class="collection-callout__copy">
          <p class="eyebrow">Dein persönliches Konto</p>
          <h3>Melde dich an, um deine Sammlung zu speichern.</h3>
          <p>Markiere Produkte, die du bereits besitzt, und finde sie auf allen deinen Geräten wieder. Deine Sammlung wird sicher in deinem Konto gespeichert.</p>
        </div>
        <div class="collection-callout__actions">
          <a class="btn btn--primary" href="${buildHash(ROUTES.login)}">Anmelden ${icon('arrowRight')}</a>
          <a class="btn btn--secondary" href="${buildHash(ROUTES.register)}">Konto erstellen</a>
        </div>
      </div>`;
    }
    if (snapshot.count === 0) {
      return `<div class="collection-callout">
        <div class="collection-callout__art">${ringIllustration('collection-callout__svg')}</div>
        <div class="collection-callout__copy">
          <p class="eyebrow">Bereit für den ersten Eintrag</p>
          <h3>Deine Sammlung wartet auf deine ersten Produkte.</h3>
          <p>Öffne <a href="#/produkte">Alle Produkte</a> und tippe bei allem, was du bereits besitzt, auf „Besitze ich“. Wir kümmern uns um den Rest.</p>
        </div>
        <a class="btn btn--primary" href="#/produkte">Produkte entdecken ${icon('arrowRight')}</a>
      </div>`;
    }

    const recentProducts = snapshot.items
      .slice(0, 4)
      .map((entry) => catalog.byId.get(entry.productId))
      .filter(Boolean);

    if (recentProducts.length === 0) {
      return `<div class="collection-callout collection-callout--compact">
        <div class="collection-callout__copy">
          <h3>Deine markierten Produkte sind nicht mehr im aktuellen Katalog enthalten.</h3>
          <p>Öffne deine Bibliothek, um die Sammlung zu prüfen und gegebenenfalls aufzuräumen.</p>
        </div>
        <a class="btn btn--primary" href="#/bibliothek">Zur Bibliothek ${icon('arrowRight')}</a>
      </div>`;
    }

    return `<div class="home-shelf">
        ${recentProducts
          .map((product, index) =>
            renderProductCard(product, {
              owned: true,
              wishlisted: this._isWishlisted(product.id),
              catalog,
              index,
            }),
          )
          .join('')}
      </div>
      <p class="home-shelf__note">${icon('sparkles')}<span>Zuletzt hinzugefügt · ${productCountLabel(snapshot.count)} in deiner Bibliothek</span></p>`;
  }

  _renderCollectionSection(snapshot) {
    return `<section class="section home-collection" aria-labelledby="home-collection-title">
      <div class="container">
        <header class="section-heading section-heading--split">
          <div>
            <p class="eyebrow">Deine Sammlung</p>
            <h2 id="home-collection-title">Was du bereits besitzt</h2>
          </div>
          <a class="text-link" href="#/bibliothek">Bibliothek öffnen ${icon('arrowRight')}</a>
        </header>
        <div data-home-collection>${this._collectionContent(snapshot)}</div>
      </div>
    </section>`;
  }

  _renderCta() {
    return `<section class="section home-cta-section">
      <div class="container">
        <div class="home-cta">
          <div class="home-cta__copy">
            <p class="eyebrow eyebrow--light">Dein persönlicher Überblick</p>
            <h2>Jedes Stück, das du besitzt. Auf einen Blick.</h2>
          </div>
          <a class="btn btn--light btn--lg" href="#/produkte">Weitere Produkte entdecken ${icon('arrowRight')}</a>
        </div>
      </div>
    </section>`;
  }

  /** Aktualisiert Statistik, Hero-Fortschritt und Sammlungsvorschau ohne Seitenwechsel. */
  onCollectionChange(snapshot) {
    this.snapshot = snapshot;
    if (!this.root) return;
    const total = this.ctx.catalog.products.length;
    const percent = getProgressPercent(snapshot.count, total);

    const setText = (selector, value) => {
      const element = this.root.querySelector(selector);
      if (element) element.textContent = value;
    };
    setText('[data-stat="total"]', formatNumber(total));
    setText('[data-stat="owned"]', formatNumber(snapshot.count));
    setText('[data-stat="percent"]', formatPercent(percent));
    setText('[data-stat-hint]', this._statsHint(snapshot));
    setText('[data-hero-owned]', formatNumber(snapshot.count));

    const progressBar = this.root.querySelector('[data-progress-bar]');
    if (progressBar) progressBar.style.width = `${percent}%`;
    const progress = this.root.querySelector('[data-progress]');
    if (progress) progress.setAttribute('aria-valuenow', String(percent));
    const heroBar = this.root.querySelector('[data-hero-bar]');
    if (heroBar) heroBar.style.width = `${Math.min(100, percent)}%`;

    const collectionContainer = this.root.querySelector('[data-home-collection]');
    if (collectionContainer) collectionContainer.innerHTML = this._collectionContent(snapshot);
  }

  /** Aktualisiert die Herz-Buttons der Sammlungsvorschau ohne Neuaufbau. */
  onWishlistChange(snapshot) {
    if (!this.root) return;
    applyWishlistState(this.root, snapshot, this.ctx.catalog);
  }
}
