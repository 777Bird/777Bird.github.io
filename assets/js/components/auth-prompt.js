import { ROUTES } from '../config.js';
import { buildHash } from '../router.js';
import { escapeHtml } from '../utils/dom.js';
import { sanitizeReturnPath } from '../utils/redirect.js';
import { icon, ringIllustration } from './icons.js';

const PROMPT_TEXTS = {
  collection: {
    title: 'Speichere deine Sammlung in deinem Konto.',
    description: (subject) =>
      `${subject} kannst du speichern, sobald du angemeldet bist. Deine Sammlung bleibt dann dauerhaft in deinem Konto gespeichert und wird auf allen deinen Geräten synchronisiert.`,
    hint: 'Ohne Anmeldung kannst du den Katalog ansehen, aber nichts speichern. Deine Auswahl bleibt erhalten, sobald du angemeldet bist.',
  },
  wishlist: {
    title: 'Speichere deine Wunschliste in deinem Konto.',
    description: (subject) =>
      `${subject} kannst du auf deine Wunschliste setzen, sobald du angemeldet bist. Deine Wunschliste bleibt dauerhaft in deinem Konto gespeichert und wird auf allen deinen Geräten synchronisiert.`,
    hint: 'Ohne Anmeldung kannst du den Katalog ansehen, aber nichts auf deine Wunschliste setzen. Deine Favoriten bleiben erhalten, sobald du angemeldet bist.',
  },
};

/**
 * Hinweis-Dialog fuer Gaeste, die ein Produkt in ihrer Sammlung oder Wunschliste
 * speichern wollen. Speichern ist nur mit Benutzerkonto moeglich; der Dialog fuehrt
 * direkt zu Anmeldung oder Registrierung und nimmt den aktuellen Seitenzustand mit.
 */
export class AuthPrompt {
  constructor({ dialog }) {
    this.dialog = dialog;
    this._returnPath = ROUTES.library;
    this._onClick = (event) => this._handleClick(event);
    this._onClose = () => this._handleClosed();
    this.dialog?.addEventListener('click', this._onClick);
    this.dialog?.addEventListener('close', this._onClose);
  }

  isOpen() {
    return Boolean(this.dialog?.open);
  }

  open({ productName = '', returnPath = ROUTES.library, kind = 'collection' } = {}) {
    if (!this.dialog) return;
    this._returnPath = sanitizeReturnPath(returnPath, ROUTES.library) || ROUTES.library;
    const params = new URLSearchParams({ weiter: this._returnPath });
    const loginHref = buildHash(ROUTES.login, params);
    const registerHref = buildHash(ROUTES.register, params);
    const subject = productName ? `„${escapeHtml(productName)}“` : 'Dieses Produkt';
    const texts = PROMPT_TEXTS[kind] || PROMPT_TEXTS.collection;

    this.dialog.innerHTML = `<div class="auth-prompt__panel" role="document">
      <button class="product-modal__close auth-prompt__close" type="button" data-action="auth-prompt-close" aria-label="Hinweis schließen">${icon('close')}</button>
      <div class="auth-prompt__art">${ringIllustration('auth-prompt__svg')}</div>
      <p class="eyebrow eyebrow--center">Anmeldung erforderlich</p>
      <h2 id="auth-prompt-title">${texts.title}</h2>
      <p>${texts.description(subject)}</p>
      <div class="auth-prompt__actions">
        <a class="btn btn--primary btn--lg" href="${escapeHtml(loginHref)}" data-auth-prompt-link="login"><span>Anmelden</span>${icon('arrowRight')}</a>
        <a class="btn btn--secondary btn--lg" href="${escapeHtml(registerHref)}" data-auth-prompt-link="register">Registrieren</a>
      </div>
      <p class="auth-prompt__hint">${icon('shield')}<span>${texts.hint}</span></p>
    </div>`;

    if (!this.dialog.open) {
      if (typeof this.dialog.showModal === 'function') this.dialog.showModal();
      else this.dialog.setAttribute('open', '');
    }
    document.documentElement.classList.add('modal-open');
    this.dialog.querySelector('.auth-prompt__close')?.focus({ preventScroll: true });
  }

  close() {
    if (!this.dialog) return;
    if (this.dialog.open) {
      this.dialog.close();
    } else {
      this.dialog.removeAttribute('open');
      this._handleClosed();
    }
  }

  _handleClosed() {
    if (this.dialog) this.dialog.innerHTML = '';
    // Scroll-Sperre nur aufheben, wenn kein anderer Dialog (z. B. Produktdetails) offen ist.
    if (!document.querySelector('dialog[open]')) {
      document.documentElement.classList.remove('modal-open');
    }
  }

  _handleClick(event) {
    if (event.target === this.dialog) {
      this.close();
      return;
    }
    const closeButton = event.target.closest?.('[data-action="auth-prompt-close"]');
    if (closeButton) {
      this.close();
      return;
    }
    const link = event.target.closest?.('[data-auth-prompt-link]');
    if (link) {
      // Navigation ueber den Link; Dialog schliessen, damit er nach "Zurueck" nicht offen bleibt.
      this.close();
      void this._returnPath;
    }
  }
}
