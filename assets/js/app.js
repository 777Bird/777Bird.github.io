import { APP_NAME, PLACEHOLDER_IMAGE, ROUTES, WISHLIST_ERROR_MESSAGES } from './config.js';
import { createRouter, navigate, parseRoute } from './router.js';
import { loadCatalog } from './services/catalog-loader.js';
import { createApiClient } from './services/api-client.js';
import { createSupabaseApiClient } from './services/supabase-client.js';
import { resolveSupabaseBrowserConfig } from './supabase-config.js';
import { AuthStore } from './services/auth-store.js';
import {
  CollectionStorageError,
  CollectionStore,
  MemoryCollectionAdapter,
  clearLegacyLocalCollection,
  getBrowserStorage,
  readLegacyLocalCollection,
} from './services/collection-adapter.js';
import { ApiCollectionAdapter } from './services/api-collection-adapter.js';
import { ApiWishlistAdapter } from './services/api-wishlist-adapter.js';
import { createPreferences } from './services/preferences.js';
import { ToastController } from './components/toast.js';
import { ProductModal } from './components/product-modal.js';
import { AccountMenu } from './components/account-menu.js';
import { AuthPrompt } from './components/auth-prompt.js';
import { brandMark, icon, ringIllustration } from './components/icons.js';
import { formatNumber } from './utils/format.js';
import { escapeHtml } from './utils/dom.js';
import { currentReturnPath, sanitizeReturnPath } from './utils/redirect.js';
import { HomeView } from './views/home-view.js';
import { ProductsView } from './views/products-view.js';
import { LibraryView } from './views/library-view.js';
import { WishlistView } from './views/wishlist-view.js';
import {
  AccountView,
  ForgotPasswordView,
  LoginView,
  RegisterView,
  ResetPasswordView,
} from './views/auth-views.js';

const VIEW_TITLES = Object.freeze({
  home: 'Deine persönliche KKNEKKI-Sammlung',
  products: 'Alle Produkte',
  library: 'Meine Bibliothek',
  wishlist: 'Wunschliste',
  login: 'Anmelden',
  register: 'Registrieren',
  forgotPassword: 'Passwort vergessen',
  resetPassword: 'Passwort zurücksetzen',
  account: 'Kontoeinstellungen',
  notFound: 'Seite nicht gefunden',
});

const VIEW_CLASSES = Object.freeze({
  home: HomeView,
  products: ProductsView,
  library: LibraryView,
  wishlist: WishlistView,
  login: LoginView,
  register: RegisterView,
  forgotPassword: ForgotPasswordView,
  resetPassword: ResetPasswordView,
  account: AccountView,
});

const SESSION_FORM_ROUTES = new Set(['login', 'register', 'forgotPassword', 'resetPassword']);

const UNAVAILABLE_MESSAGE =
  'Deine Sammlung konnte nicht geladen werden. Bitte prüfe deine Verbindung und lade die Seite neu.';

const WISHLIST_UNAVAILABLE_MESSAGE =
  'Deine Wunschliste konnte nicht geladen werden. Bitte prüfe deine Verbindung und lade die Seite neu.';

/**
 * Notfall-Adapter, wenn die Sammlung oder Wunschliste eines angemeldeten Nutzers
 * nicht vom Server geladen werden konnte: Der Bestand bleibt leer und jede Aenderung
 * wird abgelehnt, damit nie versehentlich etwas Falsches gespeichert oder entfernt wird.
 */
class UnavailableCollectionAdapter {
  constructor(message = UNAVAILABLE_MESSAGE) {
    this.kind = 'unavailable';
    this.message = message;
  }

  async load() {
    return { items: [], updatedAt: null, recovered: false };
  }

  async save() {
    throw new CollectionStorageError(this.message);
  }

  async addItem() {
    throw new CollectionStorageError(this.message);
  }

  async removeItem() {
    throw new CollectionStorageError(this.message);
  }

  subscribe() {
    return () => {};
  }
}

/** Schlichte 404-Ansicht fuer unbekannte Hash-Routen. */
class NotFoundView {
  constructor(ctx) {
    this.ctx = ctx;
    this.title = VIEW_TITLES.notFound;
  }

  mount(root) {
    root.innerHTML = `<section class="page-head page-head--center" aria-labelledby="notfound-title">
      <div class="container page-head__inner">
        <p class="eyebrow eyebrow--center">Fehler 404</p>
        <h1 id="notfound-title">Diese Seite gibt es nicht.</h1>
        <p class="page-head__lead">Der Link ist möglicherweise veraltet oder enthält einen Tippfehler. Von hier aus kommst du zurück zu deiner Sammlung.</p>
        <div class="empty-state empty-state--inline">
          <div class="empty-state__art">${ringIllustration('empty-state__svg')}</div>
          <div class="hero__actions">
            <a class="btn btn--primary btn--lg" href="#/">Zur Startseite ${icon('arrowRight')}</a>
            <a class="btn btn--secondary btn--lg" href="#/produkte">Alle Produkte</a>
          </div>
        </div>
      </div>
    </section>`;
  }

  destroy() {}
}

/**
 * App-Controller: verbindet Katalog, Konto/Session, Sammlung, Router und Views.
 * Die Views kennen weder Router noch Persistenz im Detail – sie bekommen einen kleinen
 * Kontext (catalog, store, preferences, toast, auth, syncSession, logout).
 *
 * Die Sammlung eines Gaests ist immer leer (nichts wird ohne Konto gespeichert).
 * Nach der Anmeldung wird der Store gegen einen ApiCollectionAdapter-Store des
 * angemeldeten Nutzers ausgetauscht; ein evtl. lokaler Altbestand wird einmalig
 * ins Konto uebernommen.
 */
class App {
  constructor() {
    this.header = document.querySelector('[data-site-header]');
    this.nav = document.querySelector('[data-nav]');
    this.navToggle = document.querySelector('[data-nav-toggle]');
    this.accountArea = document.querySelector('[data-account-area]');
    this.main = document.querySelector('#main-content');
    this.modalDialog = document.querySelector('[data-product-modal]');
    this.authPromptDialog = document.querySelector('[data-auth-prompt]');
    this.toastRegion = document.querySelector('[data-toast-region]');
    this.navLinks = Array.from(document.querySelectorAll('[data-nav-link]'));
    this.badgeElements = Array.from(document.querySelectorAll('[data-library-count]'));
    this.wishlistBadgeElements = Array.from(document.querySelectorAll('[data-wishlist-count]'));

    this.preferences = createPreferences();
    this.toast = new ToastController(this.toastRegion);

    // Betriebsmodus: Supabase direkt im Browser (GitHub Pages) oder lokales Python-Backend (/api).
    const supabaseConfig = resolveSupabaseBrowserConfig();
    this.backendMode = supabaseConfig.mode;
    if (supabaseConfig.problem) {
      console.error(`Supabase-Konfiguration ungültig (${supabaseConfig.problem}): ${supabaseConfig.message}`);
    }
    this.api =
      supabaseConfig.mode === 'supabase'
        ? createSupabaseApiClient({
            url: supabaseConfig.url,
            publishableKey: supabaseConfig.publishableKey,
          })
        : createApiClient();
    this.auth = new AuthStore({ api: this.api });
    // Im Supabase-Modus teilen sich Tabs die Sitzung über localStorage.
    this.api.setExternalSessionListener?.((session) => this.auth.applyExternalSession(session));

    this.catalog = null;
    this.store = null;
    this.wishlistStore = null;
    this.modal = null;
    this.router = null;
    this.accountMenu = null;
    this.authPrompt = null;
    this.currentView = null;
    this.currentViewName = null;
    this._pendingToggles = new Set();
    this._pendingWishlistToggles = new Set();
    this._navScrollRequested = false;
    this._storeUnsubscribe = null;
    this._wishlistUnsubscribe = null;
    this._activeStoreKey = null;
    this._activeWishlistKey = null;
    this._syncChain = Promise.resolve();
    this._loggingOut = false;
    this._renderedSessionKey = null;
    this._hasRenderedOnce = false;
  }

  async start() {
    this._enhanceShell();
    this._bindGlobalEvents();
    this._initAuthUi();
    await this._initGuestStores();
    // Supabase hängt Tokens/Fehler an die Rücksprung-URL von E-Mail-Links
    // (Passwort-Reset, Bestätigung). Das muss VOR dem Hash-Router passieren.
    await this._handleAuthCallback();
    this.auth.subscribe((state, change) => this._handleAuthChange(state, change));
    await this.auth.init();
    await this._syncSession();
    await this._loadCatalogAndStart();
  }

  async _handleAuthCallback() {
    if (typeof this.api.handleAuthCallback !== 'function') return;
    try {
      const result = await this.api.handleAuthCallback();
      if (result?.error) {
        console.warn('Supabase-E-Mail-Link konnte nicht verwendet werden:', result.error);
      }
    } catch (error) {
      console.warn('Supabase-E-Mail-Link konnte nicht verwendet werden:', error);
    }
  }

  _enhanceShell() {
    document.querySelectorAll('[data-brand-mark]').forEach((element) => {
      element.innerHTML = brandMark('brand__svg');
    });
    document.querySelectorAll('[data-icon]').forEach((element) => {
      element.innerHTML = icon(element.dataset.icon);
    });
    document.querySelectorAll('[data-current-year]').forEach((element) => {
      element.textContent = String(new Date().getFullYear());
    });
    this._updateLibraryBadge(this.store?.getSnapshot() || { count: 0 });
    this._updateWishlistBadge(this.wishlistStore?.getSnapshot() || { count: 0 });
  }

  _initAuthUi() {
    if (this.accountArea) {
      this.accountMenu = new AccountMenu({
        root: this.accountArea,
        auth: this.auth,
        onLogout: () => this.logout(),
      });
    }
    if (this.authPromptDialog) {
      this.authPrompt = new AuthPrompt({ dialog: this.authPromptDialog });
    }
  }

  _bindGlobalEvents() {
    // Produktaktionen (Karte, Liste, Home-Vorschau, Modal) laufen ueber Event-Delegation.
    document.addEventListener('click', (event) => this._handleDocumentClick(event));

    // Fehler beim Laden von Produktbildern -> lokaler Platzhalter statt "broken image".
    document.addEventListener('error', (event) => this._handleImageError(event), true);

    this.navToggle?.addEventListener('click', () => this._toggleNav());
    this.nav?.addEventListener('click', (event) => {
      const link = event.target.closest?.('a');
      if (!link) return;
      this._closeNav();
      this._navScrollRequested = true;
      window.setTimeout(() => {
        this._navScrollRequested = false;
      }, 700);
    });
    document.addEventListener('click', (event) => {
      if (!document.body.classList.contains('nav-open')) return;
      if (this.header && !this.header.contains(event.target)) this._closeNav();
    });
    document.addEventListener('keydown', (event) => {
      if (event.key === 'Escape' && document.body.classList.contains('nav-open')) {
        this._closeNav();
        this.navToggle?.focus({ preventScroll: true });
      }
    });
    window.addEventListener('resize', () => {
      if (window.innerWidth > 980) this._closeNav();
    });
  }

  /* ----------------------------------------------------------- Store-Wechsel */

  async _initGuestStores() {
    const guestStore = new CollectionStore({ adapter: new MemoryCollectionAdapter(), ownerId: 'guest' });
    const guestWishlist = new CollectionStore({
      adapter: new MemoryCollectionAdapter(),
      ownerId: 'guest',
      messages: WISHLIST_ERROR_MESSAGES,
    });
    await Promise.all([guestStore.init(), guestWishlist.init()]);
    this._activeStoreKey = 'guest';
    this._activeWishlistKey = 'guest';
    this._attachStore(guestStore);
    this._attachWishlistStore(guestWishlist);
  }

  _attachStore(store) {
    this._storeUnsubscribe?.();
    this._storeUnsubscribe = null;
    const previous = this.store;
    if (previous && previous !== store) {
      try {
        previous.destroy();
      } catch {
        /* Alten Store aufraeumen – Fehler duerfen den Wechsel nicht blockieren. */
      }
    }
    this.store = store;
    if (this.modal) this.modal.store = store;
    this._storeUnsubscribe = store.subscribe((snapshot, change) => this._handleCollectionChange(snapshot, change));
    this._updateLibraryBadge(store.getSnapshot());
    if (this.modal?.isOpen()) this.modal.update(store.getSnapshot());
  }

  _attachWishlistStore(store) {
    this._wishlistUnsubscribe?.();
    this._wishlistUnsubscribe = null;
    const previous = this.wishlistStore;
    if (previous && previous !== store) {
      try {
        previous.destroy();
      } catch {
        /* Alten Store aufraeumen – Fehler duerfen den Wechsel nicht blockieren. */
      }
    }
    this.wishlistStore = store;
    if (this.modal) this.modal.wishlistStore = store;
    this._wishlistUnsubscribe = store.subscribe((snapshot, change) => this._handleWishlistChange(snapshot, change));
    this._updateWishlistBadge(store.getSnapshot());
    if (this.modal?.isOpen()) this.modal.updateWishlist(store.getSnapshot());
  }

  _sessionKey() {
    const state = this.auth.getState();
    return state.status === 'authenticated' && state.user ? `user:${state.user.id}` : 'guest';
  }

  /** Serialisiert alle Store-Abgleiche, damit sich Login/Logout/Expired nie ueberholen. */
  _syncSession() {
    const run = () => this._applyAuthState();
    this._syncChain = this._syncChain.then(run, run).catch((error) => {
      console.error('Sammlung oder Wunschliste konnte nicht mit dem Konto abgeglichen werden:', error);
    });
    return this._syncChain;
  }

  async _applyAuthState() {
    const state = this.auth.getState();

    if (state.status === 'authenticated' && state.user) {
      const userId = String(state.user.id);
      const key = `user:${userId}`;

      if (this._activeStoreKey !== key || !this.store) {
        const result = await this._switchCollectionStore(userId, key);
        if (result === 'stale') return;
        if (result === 'unauthorized') {
          this.auth.handleSessionExpired();
          return;
        }
      }
      const latest = this.auth.getState();
      if (latest.status !== 'authenticated' || String(latest.user?.id) !== userId) return;

      if (this._activeWishlistKey !== key || !this.wishlistStore) {
        const result = await this._switchWishlistStore(userId, key);
        if (result === 'unauthorized') {
          this.auth.handleSessionExpired();
          return;
        }
      }
      return;
    }

    // Gast: leere Sammlung und leere Wunschliste, nichts wird gespeichert.
    const needsCollection = this._activeStoreKey !== 'guest' || !this.store;
    const needsWishlist = this._activeWishlistKey !== 'guest' || !this.wishlistStore;
    if (!needsCollection && !needsWishlist) return;

    const guestStore = new CollectionStore({ adapter: new MemoryCollectionAdapter(), ownerId: 'guest' });
    const guestWishlist = new CollectionStore({
      adapter: new MemoryCollectionAdapter(),
      ownerId: 'guest',
      messages: WISHLIST_ERROR_MESSAGES,
    });
    await Promise.all([guestStore.init(), guestWishlist.init()]);
    const latest = this.auth.getState();
    if (latest.status === 'authenticated') {
      guestStore.destroy();
      guestWishlist.destroy();
      return; // naechster Lauf uebernimmt das Konto
    }
    if (needsCollection) {
      this._activeStoreKey = 'guest';
      this._attachStore(guestStore);
    } else {
      guestStore.destroy();
    }
    if (needsWishlist) {
      this._activeWishlistKey = 'guest';
      this._attachWishlistStore(guestWishlist);
    } else {
      guestWishlist.destroy();
    }
    this._refreshForSessionChange();
  }

  /** Laedt die Sammlung eines angemeldeten Nutzers (oder den Notfall-Adapter). */
  async _switchCollectionStore(userId, key) {
    const adapter = new ApiCollectionAdapter({
      api: this.api,
      onUnauthorized: () => this.auth.handleSessionExpired(),
    });
    const store = new CollectionStore({ adapter, ownerId: userId });
    try {
      await store.init();
    } catch (error) {
      store.destroy();
      if (error && Number(error.status) === 401) return 'unauthorized';
      console.error('Sammlung konnte nicht geladen werden:', error);
      // Falls sich die Sitzung waehrend des Ladens geaendert hat, uebernimmt der naechste Lauf.
      const latest = this.auth.getState();
      if (latest.status !== 'authenticated' || String(latest.user?.id) !== userId) return 'stale';
      const fallback = new CollectionStore({ adapter: new UnavailableCollectionAdapter(), ownerId: userId });
      await fallback.init();
      this._activeStoreKey = key;
      this._attachStore(fallback);
      this.toast.show({ message: UNAVAILABLE_MESSAGE, tone: 'error', duration: 7500 });
      this._refreshForSessionChange();
      return 'ok';
    }

    // Waehrend des Ladens abgemeldet oder Kontowechsel? Dann diesen Store verwerfen.
    const latest = this.auth.getState();
    if (latest.status !== 'authenticated' || String(latest.user?.id) !== userId) {
      store.destroy();
      return 'stale';
    }

    this._activeStoreKey = key;
    this._attachStore(store);
    this._refreshForSessionChange();
    await this._importLegacyIfNeeded(store);
    return 'ok';
  }

  /** Laedt die Wunschliste eines angemeldeten Nutzers (oder den Notfall-Adapter). */
  async _switchWishlistStore(userId, key) {
    const adapter = new ApiWishlistAdapter({
      api: this.api,
      onUnauthorized: () => this.auth.handleSessionExpired(),
    });
    const store = new CollectionStore({ adapter, ownerId: userId, messages: WISHLIST_ERROR_MESSAGES });
    try {
      await store.init();
    } catch (error) {
      store.destroy();
      if (error && Number(error.status) === 401) return 'unauthorized';
      console.error('Wunschliste konnte nicht geladen werden:', error);
      const latest = this.auth.getState();
      if (latest.status !== 'authenticated' || String(latest.user?.id) !== userId) return 'stale';
      const fallback = new CollectionStore({
        adapter: new UnavailableCollectionAdapter(WISHLIST_UNAVAILABLE_MESSAGE),
        ownerId: userId,
        messages: WISHLIST_ERROR_MESSAGES,
      });
      await fallback.init();
      this._activeWishlistKey = key;
      this._attachWishlistStore(fallback);
      this.toast.show({ message: WISHLIST_UNAVAILABLE_MESSAGE, tone: 'error', duration: 7500 });
      this._refreshForSessionChange();
      return 'ok';
    }

    const latest = this.auth.getState();
    if (latest.status !== 'authenticated' || String(latest.user?.id) !== userId) {
      store.destroy();
      return 'stale';
    }

    this._activeWishlistKey = key;
    this._attachWishlistStore(store);
    this._refreshForSessionChange();
    return 'ok';
  }

  async _importLegacyIfNeeded(store) {
    const storage = getBrowserStorage();
    const legacy = readLegacyLocalCollection(storage);
    if (!legacy?.items?.length) return;
    try {
      const result = await store.importLegacy(legacy.items);
      clearLegacyLocalCollection(storage);
      const imported = Number(result?.imported) || 0;
      if (imported > 0) {
        this.toast.show({
          message: `${formatNumber(imported)} ${imported === 1 ? 'Produkt' : 'Produkte'} aus deinem bisherigen lokalen Speicher ${imported === 1 ? 'wurde' : 'wurden'} in dein Konto übernommen.`,
          duration: 6200,
        });
      }
    } catch (error) {
      // Altbestand absichtlich behalten: Beim naechsten Login wird die Uebernahme erneut versucht.
      console.warn('Bisherige lokale Sammlung konnte nicht ins Konto übernommen werden:', error);
    }
  }

  _refreshForSessionChange() {
    if (!this.catalog || !this.router || !this.main) return;
    if (this._renderedSessionKey === null) return;
    const sessionKey = this._sessionKey();
    if (this._renderedSessionKey === sessionKey) return;

    // Anmelde-/Passwort-Formulare steuern ihre Weiterleitung bzw. Erfolgsanzeige selbst.
    const routeName = parseRoute(window.location.hash).name;
    if (SESSION_FORM_ROUTES.has(routeName) && this.currentViewName === routeName) return;

    if (this.modal?.isOpen()) this.modal.close();
    this._remountCurrentRoute();
  }

  _remountCurrentRoute() {
    if (!this.catalog || !this.main) return;
    this._closeNav();
    this.currentView?.destroy?.();
    this.currentView = null;
    this.currentViewName = null;
    this.main.innerHTML = '';
    this._handleRoute(parseRoute(window.location.hash));
  }

  /* -------------------------------------------------------- Konto / Session */

  _handleAuthChange(state, change) {
    const reason = change?.reason || '';
    if (reason === 'init' || reason === 'login' || reason === 'register') {
      void this._syncSession();
      return;
    }
    if (reason === 'logout') {
      if (!this._loggingOut) void this._syncSession();
      return;
    }
    if (reason === 'expired') {
      void this._syncSession();
      if (this.authPrompt?.isOpen()) this.authPrompt.close();
      this.toast.show({
        message: 'Deine Sitzung ist abgelaufen. Bitte melde dich erneut an.',
        tone: 'error',
        duration: 7000,
      });
      return;
    }
    // reason === 'profile': Kopfzeile haengt am AuthStore, die Kontoseite aktualisiert sich selbst.
  }

  async logout() {
    if (this._loggingOut) return;
    this._loggingOut = true;
    const wasAccountPage = parseRoute(window.location.hash).name === 'account';

    try {
      await this.auth.logout();
    } catch (error) {
      this._loggingOut = false;
      this.toast.show({
        message: error?.message || 'Das Abmelden ist gerade nicht möglich. Bitte versuche es erneut.',
        tone: 'error',
        duration: 6500,
      });
      return;
    }

    try {
      await this._syncSession();
    } finally {
      this._loggingOut = false;
    }

    if (this.authPrompt?.isOpen()) this.authPrompt.close();
    if (this.modal?.isOpen()) this.modal.close();
    this.toast.show({ message: 'Du wurdest abgemeldet.', duration: 4200 });
    if (wasAccountPage) navigate(ROUTES.home, { replace: true });
  }

  _openAuthPrompt(productId = '', kind = 'collection', returnPath = null) {
    if (!this.authPrompt) return;
    const product = productId ? this.catalog?.byId.get(String(productId)) : null;
    const fallback = kind === 'wishlist' ? ROUTES.wishlist : ROUTES.library;
    this.authPrompt.open({
      productName: product?.name || '',
      returnPath: returnPath || currentReturnPath(fallback),
      kind,
    });
  }

  /* ------------------------------------------------------------ Katalog/UI */

  _showLoading() {
    if (!this.main) return;
    this.main.dataset.view = 'loading';
    this.main.innerHTML = `<div class="container app-loading" role="status" aria-live="polite">
      <div class="app-loading__head">
        <span class="spinner" aria-hidden="true"></span>
        <div>
          <p class="eyebrow">Einen Moment bitte</p>
          <h1>Produktbibliothek wird geladen …</h1>
        </div>
      </div>
      <div class="skeleton-grid" aria-hidden="true">
        ${Array.from({ length: 8 })
          .map(
            () => `<div class="skeleton-card">
              <span class="skeleton skeleton--media"></span>
              <span class="skeleton skeleton--line"></span>
              <span class="skeleton skeleton--line skeleton--short"></span>
              <span class="skeleton skeleton--button"></span>
            </div>`,
          )
          .join('')}
      </div>
    </div>`;
  }

  async _loadCatalogAndStart() {
    this._showLoading();
    let catalog;
    try {
      catalog = await loadCatalog();
    } catch (error) {
      console.error('Katalog konnte nicht geladen werden:', error);
      this._showLoadError(error);
      return;
    }

    this.catalog = catalog;
    // Für den Supabase-Modus: nur Produkte aus dem aktuellen Katalog dürfen gespeichert werden.
    this.api.setKnownProductIds?.(new Set(catalog.products.map((product) => String(product.id))));
    this.modal = new ProductModal({
      dialog: this.modalDialog,
      catalog,
      store: this.store,
      wishlistStore: this.wishlistStore,
    });
    this._fillFooterMeta();

    if (!this.router) {
      this.router = createRouter({ onRoute: (route) => this._handleRoute(route) });
    }
    this.router.start();
  }

  _fillFooterMeta() {
    const meta = this.catalog?.meta || {};
    const syncedDate = meta.syncedAt ? new Date(meta.syncedAt) : null;
    const syncedLabel =
      syncedDate && !Number.isNaN(syncedDate.getTime())
        ? new Intl.DateTimeFormat('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric' }).format(syncedDate)
        : null;

    document.querySelectorAll('[data-synced-at]').forEach((element) => {
      if (syncedLabel) {
        element.textContent = syncedLabel;
        if (element.tagName === 'TIME' && meta.syncedAt) element.setAttribute('datetime', meta.syncedAt);
      } else {
        element.textContent = 'unbekannt';
        element.removeAttribute('datetime');
      }
    });
    document.querySelectorAll('[data-product-count]').forEach((element) => {
      element.textContent = formatNumber(this.catalog.products.length);
    });
  }

  _showLoadError(error) {
    if (!this.main) return;
    document.title = `Produktdaten nicht verfügbar · ${APP_NAME}`;
    this.main.dataset.view = 'error';
    const message = escapeHtml(
      error?.message || 'Die Produktdaten konnten nicht geladen werden. Bitte versuche es erneut.',
    );
    this.main.innerHTML = `<section class="page-head page-head--center load-error" aria-labelledby="load-error-title">
      <div class="container page-head__inner">
        <div class="load-error__art">${ringIllustration('empty-state__svg')}</div>
        <p class="eyebrow eyebrow--center">Katalog nicht erreichbar</p>
        <h1 id="load-error-title">Produktdaten konnten nicht geladen werden.</h1>
        <p class="page-head__lead">${message}</p>
        <div class="hero__actions load-error__actions">
          <button class="btn btn--primary btn--lg" type="button" data-action="retry-load">${icon('refresh')}<span>Erneut versuchen</span></button>
          <a class="btn btn--secondary btn--lg" href="#/">Zur Startseite</a>
        </div>
        <p class="load-error__hint">Tipp: Starte die Seite am besten über den mitgelieferten lokalen Server (<code>python scripts/serve.py</code>), damit <code>data/products.json</code> geladen werden darf.</p>
      </div>
    </section>`;
    this.main.querySelector('[data-action="retry-load"]')?.addEventListener('click', () => {
      this._loadCatalogAndStart();
    });
  }

  /* ---------------------------------------------------------------- Routing */

  _handleRoute(route) {
    if (!this.catalog || !this.main) return;
    this._closeNav();
    if (this.authPrompt?.isOpen()) this.authPrompt.close();

    const authState = this.auth.getState();

    // Recovery-Sitzung aus einem Passwort-Reset-Link: Wer zurück zur Anmeldung,
    // Registrierung oder "Passwort vergessen" will, wird zuerst abgemeldet,
    // damit die normale Weiterleitung angemeldeter Nutzer nicht greift.
    if (
      (route.name === 'login' || route.name === 'register' || route.name === 'forgotPassword') &&
      authState.status === 'authenticated' &&
      this.auth.isRecoveryActive()
    ) {
      void this._cancelRecoveryAndResume(route);
      return;
    }

    // Angemeldete Nutzer haben auf Anmelde-/Registrierungsseiten nichts verloren.
    if ((route.name === 'login' || route.name === 'register') && authState.status === 'authenticated') {
      const target = sanitizeReturnPath(route.query.get('weiter'), ROUTES.library);
      navigate(target, { replace: true });
      return;
    }

    // Kontoeinstellungen erfordern eine Anmeldung -> zur Anmeldung mit Rueckkehrziel.
    if (route.name === 'account' && authState.status !== 'authenticated') {
      navigate(`${ROUTES.login}?weiter=${encodeURIComponent(ROUTES.account)}`, { replace: true });
      return;
    }

    // Ein offenes Produktdetail wird bei einem Routenwechsel (z. B. Zurueck-Button) geschlossen.
    if (this.modal?.isOpen()) this.modal.close();

    const isKnownView = Object.prototype.hasOwnProperty.call(VIEW_CLASSES, route.name);

    // Gleiche Ansicht, nur Query geaendert (z. B. Zurueck-Button oder Nav-Link)?
    if (this.currentView && this.currentViewName === route.name && typeof this.currentView.applyRoute === 'function') {
      this.currentView.applyRoute(route);
      this._afterRouteRendered();
      return;
    }

    const isInitial = !this._hasRenderedOnce;
    this.currentView?.destroy?.();
    this.currentView = null;
    this.currentViewName = null;
    this.main.innerHTML = '';

    const ViewClass = VIEW_CLASSES[route.name] || NotFoundView;
    const view = new ViewClass(this._viewContext());
    this.currentView = view;
    this.currentViewName = isKnownView ? route.name : 'notFound';
    this.main.dataset.view = this.currentViewName;

    try {
      view.mount(this.main, route);
    } catch (error) {
      console.error('Ansicht konnte nicht gerendert werden:', error);
      this._showViewError();
      this._afterRouteRendered();
      return;
    }

    this._hasRenderedOnce = true;
    this._renderedSessionKey = this._sessionKey();
    this._updateActiveNav(this.currentViewName);
    document.title = `${VIEW_TITLES[this.currentViewName] || APP_NAME} · ${APP_NAME}`;

    if (!isInitial) {
      window.scrollTo({ top: 0, left: 0, behavior: 'auto' });
      this.main.focus({ preventScroll: true });
    }
    this._afterRouteRendered();
  }

  async _cancelRecoveryAndResume(route) {
    try {
      await this.auth.cancelRecovery();
    } catch (error) {
      console.warn('Recovery-Sitzung konnte nicht verworfen werden:', error);
    }
    await this._syncSession();
    this._handleRoute(route);
  }

  _afterRouteRendered() {
    if (this._navScrollRequested) {
      this._navScrollRequested = false;
      window.scrollTo({ top: 0, left: 0, behavior: 'auto' });
    }
  }

  _showViewError() {
    this.main.innerHTML = `<section class="page-head page-head--center" aria-labelledby="view-error-title">
      <div class="container page-head__inner">
        <div class="load-error__art">${ringIllustration('empty-state__svg')}</div>
        <p class="eyebrow eyebrow--center">Etwas ist schiefgelaufen</p>
        <h1 id="view-error-title">Diese Ansicht konnte nicht angezeigt werden.</h1>
        <p class="page-head__lead">Bitte lade die Seite neu. Deine in deinem Konto gespeicherte Sammlung bleibt dabei erhalten.</p>
        <div class="hero__actions load-error__actions">
          <a class="btn btn--primary btn--lg" href="#/">Zur Startseite</a>
        </div>
      </div>
    </section>`;
    this.currentViewName = 'notFound';
    this._updateActiveNav('notFound');
    document.title = `Ansicht nicht verfügbar · ${APP_NAME}`;
  }

  _viewContext() {
    const app = this;
    return {
      catalog: this.catalog,
      // Getter: Views sehen nach einem Store-Wechsel (Login/Logout) automatisch den neuen Store.
      get store() {
        return app.store;
      },
      get wishlistStore() {
        return app.wishlistStore;
      },
      preferences: this.preferences,
      toast: this.toast,
      auth: this.auth,
      api: this.api,
      syncSession: () => app._syncSession(),
      logout: () => app.logout(),
    };
  }

  /* -------------------------------------------------------- Sammlungsaktionen */

  _handleDocumentClick(event) {
    const actionElement = event.target.closest?.('[data-action]');
    if (!actionElement) return;
    const action = actionElement.dataset.action;

    if (action === 'open-product') {
      const productId = actionElement.dataset.productId;
      if (!productId || !this.modal) return;
      event.preventDefault();
      this._closeNav();
      this.modal.open(productId);
      return;
    }

    if (action === 'toggle-owned') {
      event.preventDefault();
      if (!this.auth.isAuthenticated()) {
        this._closeNav();
        this._openAuthPrompt(actionElement.dataset.productId);
        return;
      }
      void this._handleToggle(actionElement.dataset.productId, actionElement);
      return;
    }

    if (action === 'toggle-wishlist') {
      event.preventDefault();
      if (!this.auth.isAuthenticated()) {
        this._closeNav();
        this._openAuthPrompt(actionElement.dataset.productId, 'wishlist');
        return;
      }
      void this._handleWishlistToggle(actionElement.dataset.productId, actionElement);
    }
  }

  async _handleToggle(productId, trigger) {
    const product = this.catalog?.byId.get(String(productId ?? ''));
    if (!product) return;
    if (this._pendingToggles.has(product.id)) return;
    if (!this.auth.isAuthenticated()) {
      this._openAuthPrompt(product.id);
      return;
    }

    this._pendingToggles.add(product.id);
    trigger?.classList.add('is-busy');
    trigger?.setAttribute('aria-busy', 'true');
    const store = this.store;

    try {
      if (store.has(product.id)) {
        const result = await store.remove(product.id);
        if (result.changed) {
          this.toast.show({
            message: `„${product.name}“ wurde aus deiner Sammlung entfernt.`,
            actionLabel: 'Rückgängig',
            duration: 6500,
            onAction: async () => {
              if (!this.auth.isAuthenticated()) {
                this._openAuthPrompt(product.id);
                return;
              }
              try {
                const restored = await this.store.restore(result.entry);
                if (restored.changed) {
                  this.toast.show({
                    message: `„${product.name}“ ist wieder in deiner Sammlung.`,
                    duration: 3600,
                  });
                }
              } catch (error) {
                console.error('Sammlung konnte nicht wiederhergestellt werden:', error);
                this.toast.show({
                  message: error?.message || 'Die Sammlung konnte nicht aktualisiert werden. Bitte versuche es erneut.',
                  tone: 'error',
                  duration: 6500,
                });
              }
            },
          });
        }
      } else {
        const result = await store.add(product.id);
        if (result.changed) {
          this.toast.show({
            message: `„${product.name}“ ist jetzt in deiner Sammlung.`,
            actionLabel: 'Zur Bibliothek',
            duration: 5200,
            onAction: () => {
              window.location.hash = '#/bibliothek';
            },
          });
        }
      }
    } catch (error) {
      if (error && Number(error.status) === 401) {
        // Sitzung abgelaufen: AuthStore hat bereits abgemeldet und benachrichtigt.
        // Erst den Gast-Store abwarten (Ansicht wird neu aufgebaut), dann den
        // Anmeldehinweis öffnen – sonst würde der Routen-Neuaufbau ihn direkt schließen.
        await this._syncSession();
        this._openAuthPrompt(product.id);
        return;
      }
      console.error('Sammlung konnte nicht aktualisiert werden:', error);
      const message =
        error instanceof CollectionStorageError || (error && typeof error.message === 'string' && error.message)
          ? error.message
          : 'Die Sammlung konnte nicht aktualisiert werden. Bitte versuche es erneut.';
      this.toast.show({ message, tone: 'error', duration: 6500 });
    } finally {
      this._pendingToggles.delete(product.id);
      document
        .querySelectorAll(`[data-action="toggle-owned"][data-product-id="${CSS.escape(product.id)}"]`)
        .forEach((button) => {
          button.classList.remove('is-busy');
          button.removeAttribute('aria-busy');
        });
    }
  }

  async _handleWishlistToggle(productId, trigger) {
    const product = this.catalog?.byId.get(String(productId ?? ''));
    if (!product) return;
    if (this._pendingWishlistToggles.has(product.id)) return;
    if (!this.auth.isAuthenticated()) {
      this._openAuthPrompt(product.id, 'wishlist');
      return;
    }

    this._pendingWishlistToggles.add(product.id);
    trigger?.classList.add('is-busy');
    trigger?.setAttribute('aria-busy', 'true');
    const store = this.wishlistStore;

    try {
      if (store.has(product.id)) {
        const result = await store.remove(product.id);
        if (result.changed) {
          this.toast.show({
            message: `„${product.name}“ wurde von deiner Wunschliste entfernt.`,
            actionLabel: 'Rückgängig',
            duration: 6500,
            onAction: async () => {
              if (!this.auth.isAuthenticated()) {
                this._openAuthPrompt(product.id, 'wishlist');
                return;
              }
              try {
                const restored = await this.wishlistStore.restore(result.entry);
                if (restored.changed) {
                  this.toast.show({
                    message: `„${product.name}“ ist wieder auf deiner Wunschliste.`,
                    duration: 3600,
                  });
                }
              } catch (error) {
                console.error('Wunschliste konnte nicht wiederhergestellt werden:', error);
                this.toast.show({
                  message: error?.message || 'Die Wunschliste konnte nicht aktualisiert werden. Bitte versuche es erneut.',
                  tone: 'error',
                  duration: 6500,
                });
              }
            },
          });
        }
      } else {
        const result = await store.add(product.id);
        if (result.changed) {
          this.toast.show({
            message: `„${product.name}“ wurde zu deiner Wunschliste hinzugefügt.`,
            actionLabel: 'Zur Wunschliste',
            duration: 5200,
            onAction: () => {
              window.location.hash = `#${ROUTES.wishlist}`;
            },
          });
        }
      }
    } catch (error) {
      if (error && Number(error.status) === 401) {
        // Sitzung abgelaufen: erst Gast-Store abwarten, dann Anmeldehinweis oeffnen.
        await this._syncSession();
        this._openAuthPrompt(product.id, 'wishlist');
        return;
      }
      console.error('Wunschliste konnte nicht aktualisiert werden:', error);
      const message =
        error instanceof CollectionStorageError || (error && typeof error.message === 'string' && error.message)
          ? error.message
          : 'Die Wunschliste konnte nicht aktualisiert werden. Bitte versuche es erneut.';
      this.toast.show({ message, tone: 'error', duration: 6500 });
    } finally {
      this._pendingWishlistToggles.delete(product.id);
      document
        .querySelectorAll(`[data-action="toggle-wishlist"][data-product-id="${CSS.escape(product.id)}"]`)
        .forEach((button) => {
          button.classList.remove('is-busy');
          button.removeAttribute('aria-busy');
        });
    }
  }

  _handleCollectionChange(snapshot, change) {
    this._updateLibraryBadge(snapshot);
    this.modal?.update(snapshot);
    this.currentView?.onCollectionChange?.(snapshot, change);
  }

  _handleWishlistChange(snapshot, change) {
    this._updateWishlistBadge(snapshot);
    this.modal?.updateWishlist(snapshot);
    this.currentView?.onWishlistChange?.(snapshot, change);
  }

  _updateLibraryBadge(snapshot) {
    const count = Number(snapshot?.count) || 0;
    this.badgeElements.forEach((badge) => {
      badge.textContent = formatNumber(count);
      badge.classList.toggle('has-items', count > 0);
    });
    this.navLinks.forEach((link) => {
      if (link.dataset.navLink === 'library') {
        link.setAttribute(
          'title',
          count === 0 ? 'Meine Bibliothek – noch leer' : `Meine Bibliothek – ${formatNumber(count)} ${count === 1 ? 'Produkt' : 'Produkte'}`,
        );
      }
    });
  }

  _updateWishlistBadge(snapshot) {
    const count = Number(snapshot?.count) || 0;
    this.wishlistBadgeElements.forEach((badge) => {
      badge.textContent = formatNumber(count);
      badge.classList.toggle('has-items', count > 0);
    });
    this.navLinks.forEach((link) => {
      if (link.dataset.navLink === 'wishlist') {
        link.setAttribute(
          'title',
          count === 0 ? 'Wunschliste – noch leer' : `Wunschliste – ${formatNumber(count)} ${count === 1 ? 'Produkt' : 'Produkte'}`,
        );
      }
    });
  }

  _updateActiveNav(viewName) {
    this.navLinks.forEach((link) => {
      const active = link.dataset.navLink === viewName;
      link.classList.toggle('is-active', active);
      if (active) link.setAttribute('aria-current', 'page');
      else link.removeAttribute('aria-current');
    });
  }

  _handleImageError(event) {
    const image = event.target;
    if (!(image instanceof HTMLImageElement)) return;
    if (!image.matches?.('img[data-product-image]')) return;
    if (image.dataset.fallbackApplied === 'true') return;
    image.dataset.fallbackApplied = 'true';
    image.removeAttribute('srcset');
    image.removeAttribute('sizes');
    image.classList.add('product-image--fallback');
    image.src = PLACEHOLDER_IMAGE;
  }

  _toggleNav(forceOpen = null) {
    const isOpen = forceOpen === null ? !document.body.classList.contains('nav-open') : Boolean(forceOpen);
    document.body.classList.toggle('nav-open', isOpen);
    this.navToggle?.setAttribute('aria-expanded', String(isOpen));
    this.navToggle?.setAttribute('aria-label', isOpen ? 'Menü schließen' : 'Menü öffnen');
    this.header?.classList.toggle('is-nav-open', isOpen);
  }

  _closeNav() {
    if (!document.body.classList.contains('nav-open') && !this.header?.classList.contains('is-nav-open')) return;
    this._toggleNav(false);
  }
}

const app = new App();
void app.start();
