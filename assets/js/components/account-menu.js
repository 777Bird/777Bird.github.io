import { ROUTES } from '../config.js';
import { buildHash } from '../router.js';
import { escapeHtml } from '../utils/dom.js';
import { currentReturnPath, sanitizeReturnPath } from '../utils/redirect.js';
import { icon } from './icons.js';

const AUTH_ROUTE_PATHS = new Set([ROUTES.login, ROUTES.register, ROUTES.forgotPassword, ROUTES.resetPassword]);

function initialFor(name) {
  const trimmed = String(name || '').trim();
  const first = trimmed ? Array.from(trimmed)[0] : '?';
  try {
    return first.toLocaleUpperCase('de-DE');
  } catch {
    return first.toUpperCase();
  }
}

/**
 * Konto-Bereich oben rechts im Header.
 * - Gaeste sehen "Anmelden" und "Registrieren".
 * - Angemeldete sehen Avatar, Benutzernamen und ein Dropdown mit
 *   "Collection öffnen", "Kontoeinstellungen" und "Abmelden".
 * Die Sichtbarkeit haengt ausschliesslich am AuthStore (Session-Cookie im Browser).
 */
export class AccountMenu {
  constructor({ root, auth, onLogout }) {
    this.root = root;
    this.auth = auth;
    this.onLogout = onLogout;
    this._open = false;
    this._busy = false;

    this._onRootClick = (event) => this._handleRootClick(event);
    this._onDocumentClick = (event) => {
      if (!this._open) return;
      if (this.root.contains(event.target)) return;
      this._setMenuOpen(false);
    };
    this._onKeydown = (event) => {
      if (!this._open) return;
      if (event.key === 'Escape') {
        event.preventDefault();
        this._setMenuOpen(false);
        this.root.querySelector('[data-account-toggle]')?.focus({ preventScroll: true });
      }
    };
    this._onHashChange = () => {
      this._setMenuOpen(false);
      this._syncGuestLinks();
    };

    this.root.addEventListener('click', this._onRootClick);
    document.addEventListener('click', this._onDocumentClick);
    document.addEventListener('keydown', this._onKeydown);
    window.addEventListener('hashchange', this._onHashChange);

    this._unsubscribe = auth.subscribe((state) => this.render(state));
    this.render(auth.getState());
  }

  destroy() {
    this._unsubscribe?.();
    this.root?.removeEventListener('click', this._onRootClick);
    document.removeEventListener('click', this._onDocumentClick);
    document.removeEventListener('keydown', this._onKeydown);
    window.removeEventListener('hashchange', this._onHashChange);
  }

  _guestHref(path) {
    const current = currentReturnPath('');
    const pathOnly = current.split('?', 1)[0].replace(/\/+$/, '') || '/';
    const params = new URLSearchParams();
    // Auf der Startseite ist das Rueckkehrziel "/" der Standard – kein unnoetiger Parameter.
    if (current && current !== '/' && !AUTH_ROUTE_PATHS.has(pathOnly)) params.set('weiter', current);
    return buildHash(path, params);
  }

  _syncGuestLinks() {
    if (!this.root) return;
    this.root.querySelectorAll('[data-auth-link]').forEach((link) => {
      const path = link.dataset.authLink === 'register' ? ROUTES.register : ROUTES.login;
      link.setAttribute('href', this._guestHref(path));
    });
  }

  render(state = this.auth.getState()) {
    if (!this.root) return;
    this._open = false;
    this._busy = false;

    if (state.status === 'authenticated' && state.user) {
      const user = state.user;
      const safeName = escapeHtml(user.username || 'Konto');
      const safeEmail = escapeHtml(user.email || '');
      const initial = escapeHtml(initialFor(user.username));
      this.root.innerHTML = `<div class="account-user" data-account-user>
        <button
          class="account-trigger"
          type="button"
          data-action="account-toggle"
          data-account-toggle
          aria-expanded="false"
          aria-haspopup="menu"
          aria-controls="account-menu"
          title="Kontomenü öffnen"
        >
          <span class="account-avatar" aria-hidden="true">${initial}</span>
          <span class="account-trigger__name" data-account-username>${safeName}</span>
          <span class="account-trigger__chevron" aria-hidden="true">${icon('chevronDown')}</span>
        </button>
        <div class="account-menu" id="account-menu" data-account-menu role="menu" aria-label="Kontomenü" hidden>
          <div class="account-menu__meta" role="presentation">
            <strong data-account-menu-name>${safeName}</strong>
            <span data-account-menu-email>${safeEmail}</span>
          </div>
          <a class="account-menu__item" role="menuitem" href="#/bibliothek" data-account-link>
            ${icon('library')}<span>Collection öffnen</span>
          </a>
          <a class="account-menu__item" role="menuitem" href="#/konto" data-account-link>
            ${icon('settings')}<span>Kontoeinstellungen</span>
          </a>
          <div class="account-menu__divider" role="separator"></div>
          <button class="account-menu__item account-menu__item--danger" type="button" role="menuitem" data-action="account-logout">
            ${icon('logout')}<span>Abmelden</span>
          </button>
        </div>
      </div>`;
      return;
    }

    if (state.status === 'guest') {
      this.root.innerHTML = `<div class="account-guest" data-account-guest>
        <a class="account-link" href="${this._guestHref(ROUTES.login)}" data-auth-link="login">Anmelden</a>
        <a class="account-link account-link--primary" href="${this._guestHref(ROUTES.register)}" data-auth-link="register">Registrieren</a>
      </div>`;
      return;
    }

    this.root.innerHTML = `<span class="account-loading" aria-hidden="true"></span>`;
  }

  _setMenuOpen(open) {
    const menu = this.root?.querySelector('[data-account-menu]');
    const trigger = this.root?.querySelector('[data-account-toggle]');
    if (!menu || !trigger) {
      this._open = false;
      return;
    }
    this._open = Boolean(open);
    menu.hidden = !this._open;
    trigger.setAttribute('aria-expanded', String(this._open));
    trigger.setAttribute('title', this._open ? 'Kontomenü schließen' : 'Kontomenü öffnen');
    this.root.querySelector('.account-user')?.classList.toggle('is-open', this._open);
  }

  _handleRootClick(event) {
    const target = event.target;
    if (target.closest?.('[data-action="account-toggle"]')) {
      event.preventDefault();
      this._setMenuOpen(!this._open);
      return;
    }
    if (target.closest?.('[data-action="account-logout"]')) {
      event.preventDefault();
      void this._handleLogout(target.closest('[data-action="account-logout"]'));
      return;
    }
    // Navigationslinks im Menue schliessen das Dropdown (Navigation uebernimmt der Link).
    if (target.closest?.('[data-account-link]')) {
      this._setMenuOpen(false);
    }
  }

  async _handleLogout(button) {
    if (this._busy) return;
    this._busy = true;
    this._setMenuOpen(false);
    button?.setAttribute('disabled', '');
    button?.classList.add('is-busy');
    try {
      await this.onLogout?.();
    } finally {
      this._busy = false;
      button?.removeAttribute('disabled');
      button?.classList.remove('is-busy');
    }
  }
}
