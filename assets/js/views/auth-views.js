import { ROUTES } from '../config.js';
import { buildHash, navigate } from '../router.js';
import { escapeHtml } from '../utils/dom.js';
import { formatDateLong, formatNumber } from '../utils/format.js';
import { sanitizeReturnPath } from '../utils/redirect.js';
import { icon, ringIllustration } from '../components/icons.js';

/* --------------------------------------------------------------------------
 * Gemeinsame Bausteine fuer Anmeldung, Registrierung, Passwort-Reset und Konto.
 * Die Formulare sprechen ausschliesslich den AuthStore an; die eigentliche
 * Persistenz liegt im HttpOnly-Session-Cookie und in der Datenbank.
 * ------------------------------------------------------------------------ */

function initialFor(name) {
  const trimmed = String(name || '').trim();
  const first = trimmed ? Array.from(trimmed)[0] : '?';
  try {
    return first.toLocaleUpperCase('de-DE');
  } catch {
    return first.toUpperCase();
  }
}

/** Baut einen Hash-Link und nimmt – wenn vorhanden – das Rueckkehrziel mit. */
function withWeiter(path, weiter = '') {
  const params = new URLSearchParams();
  if (weiter) params.set('weiter', weiter);
  return buildHash(path, params);
}

/** Rueckkehrziel aus der Route, nur interne Pfade (kein Open Redirect). */
function weiterFromRoute(route) {
  const raw = route?.query?.get('weiter') || '';
  return sanitizeReturnPath(raw, '');
}

function redirectTargetFromRoute(route) {
  return sanitizeReturnPath(weiterFromRoute(route), ROUTES.library);
}

function apiErrorMessage(error) {
  const message = error?.message || 'Etwas ist schiefgelaufen. Bitte versuche es erneut.';
  if (error && Number(error.status) === 0) {
    return 'Der Server ist gerade nicht erreichbar. Bitte prüfe deine Verbindung und versuche es erneut.';
  }
  return message;
}

function renderField({
  id,
  name,
  label,
  type = 'text',
  value = '',
  autocomplete = '',
  placeholder = '',
  hint = '',
  maxlength = '',
  inputmode = '',
  required = true,
  passwordToggle = false,
  spellcheck = false,
}) {
  const describedBy = [hint ? `${id}-hint` : '', `${id}-error`].filter(Boolean).join(' ');
  const attributes = [
    `class="field__input${passwordToggle ? ' field__input--password' : ''}"`,
    `id="${escapeHtml(id)}"`,
    `name="${escapeHtml(name)}"`,
    `type="${escapeHtml(type)}"`,
    value ? `value="${escapeHtml(value)}"` : '',
    autocomplete ? `autocomplete="${escapeHtml(autocomplete)}"` : '',
    placeholder ? `placeholder="${escapeHtml(placeholder)}"` : '',
    maxlength ? `maxlength="${escapeHtml(String(maxlength))}"` : '',
    inputmode ? `inputmode="${escapeHtml(inputmode)}"` : '',
    required ? 'required' : '',
    `aria-describedby="${escapeHtml(describedBy)}"`,
    'aria-invalid="false"',
    spellcheck ? '' : 'spellcheck="false"',
    'data-field-input',
  ]
    .filter(Boolean)
    .join(' ');

  return `<div class="field" data-field="${escapeHtml(name)}">
    <label class="field__label" for="${escapeHtml(id)}">${escapeHtml(label)}</label>
    <div class="field__control">
      <input ${attributes} />
      ${
        passwordToggle
          ? `<button class="field__toggle" type="button" data-action="toggle-password" data-target="${escapeHtml(id)}" aria-label="Passwort anzeigen" aria-pressed="false">${icon('eye')}</button>`
          : ''
      }
    </div>
    ${hint ? `<p class="field__hint" id="${escapeHtml(id)}-hint">${escapeHtml(hint)}</p>` : ''}
    <p class="field__error" id="${escapeHtml(id)}-error" data-field-error="${escapeHtml(name)}" hidden></p>
  </div>`;
}

function formFeedback() {
  return `<p class="form-alert form-alert--error" data-form-alert role="alert" hidden></p>
    <p class="form-alert form-alert--success" data-form-success role="status" hidden></p>`;
}

function submitButton(label, { className = 'auth-form__submit' } = {}) {
  return `<button class="btn btn--primary btn--lg ${className}" type="submit" data-submit><span data-submit-label>${escapeHtml(label)}</span>${icon('arrowRight')}</button>`;
}

function clearFormFeedback(form) {
  if (!form) return;
  form.querySelectorAll('[data-field-error]').forEach((element) => {
    element.textContent = '';
    element.hidden = true;
  });
  form.querySelectorAll('[data-field-input]').forEach((input) => {
    input.setAttribute('aria-invalid', 'false');
  });
  const alert = form.querySelector('[data-form-alert]');
  if (alert) {
    alert.textContent = '';
    alert.hidden = true;
  }
  const success = form.querySelector('[data-form-success]');
  if (success) {
    success.textContent = '';
    success.hidden = true;
  }
}

function showFieldErrors(form, fieldErrors) {
  const unmapped = [];
  let firstInput = null;
  for (const [field, message] of Object.entries(fieldErrors || {})) {
    if (!message) continue;
    const errorElement = form.querySelector(`[data-field-error="${CSS.escape(field)}"]`);
    const input = form.querySelector(`input[name="${CSS.escape(field)}"]`);
    if (!errorElement || !input) {
      unmapped.push(message);
      continue;
    }
    errorElement.textContent = message;
    errorElement.hidden = false;
    input.setAttribute('aria-invalid', 'true');
    if (!firstInput) firstInput = input;
  }
  if (firstInput) firstInput.focus({ preventScroll: false });
  return unmapped;
}

function showFormAlert(form, message) {
  const alert = form.querySelector('[data-form-alert]');
  if (!alert) return;
  alert.textContent = message;
  alert.hidden = false;
}

function showFormSuccess(form, message) {
  const success = form.querySelector('[data-form-success]');
  if (!success) return;
  success.textContent = message;
  success.hidden = false;
}

function setFormBusy(form, busy, busyLabel = 'Einen Moment …') {
  const button = form.querySelector('[data-submit]');
  if (!button) return;
  form.dataset.submitting = String(busy);
  button.disabled = busy;
  button.classList.toggle('is-busy', busy);
  button.setAttribute('aria-busy', String(busy));
  const label = button.querySelector('[data-submit-label]');
  if (!label) return;
  if (busy) {
    if (!label.dataset.idleLabel) label.dataset.idleLabel = label.textContent;
    label.textContent = busyLabel;
  } else if (label.dataset.idleLabel) {
    label.textContent = label.dataset.idleLabel;
  }
}

function handleFormError(form, error) {
  const unmapped = error?.fieldErrors ? showFieldErrors(form, error.fieldErrors) : [];
  if (!error?.fieldErrors || unmapped.length > 0) {
    showFormAlert(form, apiErrorMessage(error));
  }
}

/** Zeigt/versteckt Passwortfelder (delegiert, damit ein Listener pro Seite reicht). */
function bindPasswordToggles(root, signal) {
  root.addEventListener(
    'click',
    (event) => {
      const button = event.target.closest?.('[data-action="toggle-password"]');
      if (!button) return;
      event.preventDefault();
      const input = root.querySelector(`#${CSS.escape(button.dataset.target || '')}`);
      if (!input) return;
      const show = input.type === 'password';
      input.type = show ? 'text' : 'password';
      button.setAttribute('aria-pressed', String(show));
      button.setAttribute('aria-label', show ? 'Passwort verbergen' : 'Passwort anzeigen');
      button.innerHTML = icon(show ? 'eyeOff' : 'eye');
      input.focus({ preventScroll: true });
    },
    { signal },
  );
}

function authCard({ titleId, title, eyebrow, lead, body, switchLinks = '', trust = '' }) {
  return `<section class="auth-page" aria-labelledby="${escapeHtml(titleId)}">
    <div class="container auth-page__inner">
      <div class="auth-card">
        <div class="auth-card__art">${ringIllustration('auth-card__svg')}</div>
        <p class="eyebrow">${escapeHtml(eyebrow)}</p>
        <h1 id="${escapeHtml(titleId)}">${escapeHtml(title)}</h1>
        <p class="auth-card__lead">${lead}</p>
        <div data-auth-body>${body}</div>
        ${switchLinks}
        ${
          trust ||
          `<ul class="auth-trust">
            <li>${icon('shield')}<span>Passwörter werden nie im Klartext gespeichert.</span></li>
            <li>${icon('refresh')}<span>Deine Sammlung ist auf allen deinen Geräten verfügbar.</span></li>
          </ul>`
        }
      </div>
    </div>
  </section>`;
}

class BaseAuthView {
  constructor(ctx) {
    this.ctx = ctx;
    this.root = null;
    this.route = null;
    this._abort = null;
  }

  mount(root, route) {
    this.root = root;
    this.route = route;
    this._abort = new AbortController();
    bindPasswordToggles(root, this._abort.signal);
    this._render(route);
  }

  destroy() {
    this._abort?.abort();
    this._abort = null;
    this.root = null;
  }

  _weiter() {
    return weiterFromRoute(this.route);
  }

  _redirectTarget() {
    return redirectTargetFromRoute(this.route);
  }

  _bindSubmit(form, handler) {
    if (!form) return;
    form.addEventListener(
      'submit',
      (event) => {
        event.preventDefault();
        if (form.dataset.submitting === 'true') return;
        void handler(form);
      },
      { signal: this._abort.signal },
    );
  }
}

/* ---------------------------------------------------------------- Anmeldung */

export class LoginView extends BaseAuthView {
  _render() {
    const weiter = this._weiter();
    const registerHref = withWeiter(ROUTES.register, weiter);
    const forgotHref = withWeiter(ROUTES.forgotPassword, weiter);
    const body = `<form class="auth-form" data-auth-form="login" novalidate>
      ${renderField({
        id: 'login-email',
        name: 'email',
        label: 'E-Mail-Adresse',
        type: 'email',
        autocomplete: 'username',
        inputmode: 'email',
        placeholder: 'name@beispiel.de',
      })}
      ${renderField({
        id: 'login-password',
        name: 'password',
        label: 'Passwort',
        type: 'password',
        autocomplete: 'current-password',
        placeholder: 'Dein Passwort',
        passwordToggle: true,
      })}
      ${formFeedback()}
      ${submitButton('Anmelden')}
    </form>`;

    this.root.innerHTML = authCard({
      titleId: 'login-title',
      eyebrow: 'Willkommen zurück',
      title: 'Bei deinem Konto anmelden',
      lead: 'Melde dich an, um deine Sammlung geräteübergreifend zu synchronisieren. Deine „Besitze ich“-Markierungen werden sicher in deinem Konto gespeichert.',
      body,
      switchLinks: `<p class="auth-card__switch">Noch kein Konto? <a href="${escapeHtml(registerHref)}">Jetzt registrieren</a></p>
        <p class="auth-card__switch"><a href="${escapeHtml(forgotHref)}">Passwort vergessen?</a></p>`,
    });

    this._bindSubmit(this.root.querySelector('[data-auth-form="login"]'), (form) => this._onSubmit(form));
  }

  async _onSubmit(form) {
    clearFormFeedback(form);
    const email = form.querySelector('input[name="email"]')?.value.trim() || '';
    const password = form.querySelector('input[name="password"]')?.value || '';
    const errors = {};
    if (!email) errors.email = 'Bitte gib deine E-Mail-Adresse ein.';
    if (!password) errors.password = 'Bitte gib dein Passwort ein.';
    if (Object.keys(errors).length > 0) {
      showFieldErrors(form, errors);
      return;
    }

    setFormBusy(form, true, 'Anmeldung läuft …');
    try {
      const user = await this.ctx.auth.login({ email, password });
      this.ctx.toast?.show({
        message: `Willkommen zurück${user?.username ? `, ${user.username}` : ''}! Deine Sammlung ist synchronisiert.`,
        duration: 4600,
      });
      await this.ctx.syncSession?.();
      navigate(this._redirectTarget());
    } catch (error) {
      handleFormError(form, error);
    } finally {
      setFormBusy(form, false);
    }
  }
}

/* ------------------------------------------------------------- Registrierung */

export class RegisterView extends BaseAuthView {
  _render() {
    const weiter = this._weiter();
    const loginHref = withWeiter(ROUTES.login, weiter);
    const body = `<form class="auth-form" data-auth-form="register" novalidate>
      ${renderField({
        id: 'register-username',
        name: 'username',
        label: 'Benutzername',
        autocomplete: 'username',
        placeholder: 'z. B. Elisa K.',
        maxlength: 30,
        hint: '3–30 Zeichen: Buchstaben, Zahlen, Leerzeichen sowie . _ -',
      })}
      ${renderField({
        id: 'register-email',
        name: 'email',
        label: 'E-Mail-Adresse',
        type: 'email',
        autocomplete: 'email',
        inputmode: 'email',
        placeholder: 'name@beispiel.de',
      })}
      ${renderField({
        id: 'register-password',
        name: 'password',
        label: 'Passwort',
        type: 'password',
        autocomplete: 'new-password',
        placeholder: 'Mindestens 8 Zeichen',
        hint: 'Mindestens 8 Zeichen mit mindestens einem Buchstaben und einer Zahl.',
        passwordToggle: true,
      })}
      ${renderField({
        id: 'register-password-confirm',
        name: 'passwordConfirm',
        label: 'Passwort wiederholen',
        type: 'password',
        autocomplete: 'new-password',
        placeholder: 'Passwort erneut eingeben',
        passwordToggle: true,
      })}
      ${formFeedback()}
      ${submitButton('Konto erstellen')}
    </form>`;

    this.root.innerHTML = authCard({
      titleId: 'register-title',
      eyebrow: 'Neu bei KKNEKKI Collection',
      title: 'Dein persönliches Konto erstellen',
      lead: 'Mit einem Konto bleibt deine Sammlung dauerhaft gespeichert – auf diesem Gerät und auf allen anderen, auf denen du dich anmeldest.',
      body,
      switchLinks: `<p class="auth-card__switch">Du hast schon ein Konto? <a href="${escapeHtml(loginHref)}">Jetzt anmelden</a></p>`,
    });

    this._bindSubmit(this.root.querySelector('[data-auth-form="register"]'), (form) => this._onSubmit(form));
  }

  async _onSubmit(form) {
    clearFormFeedback(form);
    const username = form.querySelector('input[name="username"]')?.value.trim() || '';
    const email = form.querySelector('input[name="email"]')?.value.trim() || '';
    const password = form.querySelector('input[name="password"]')?.value || '';
    const confirm = form.querySelector('input[name="passwordConfirm"]')?.value || '';

    const errors = {};
    if (!username) errors.username = 'Bitte gib einen Benutzernamen ein.';
    if (!email) errors.email = 'Bitte gib deine E-Mail-Adresse ein.';
    if (!password) errors.password = 'Bitte gib ein Passwort ein.';
    if (password !== confirm) errors.passwordConfirm = 'Die Passwörter stimmen nicht überein.';
    if (Object.keys(errors).length > 0) {
      showFieldErrors(form, errors);
      return;
    }

    setFormBusy(form, true, 'Konto wird erstellt …');
    try {
      const user = await this.ctx.auth.register({ username, email, password });
      if (!user) {
        // Supabase-Projekt mit E-Mail-Bestätigung: Konto angelegt, aber noch keine Sitzung.
        this._showConfirmationPending(email);
        return;
      }
      this.ctx.toast?.show({
        message: `Willkommen${user?.username ? `, ${user.username}` : ''}! Dein Konto wurde erstellt.`,
        duration: 4600,
      });
      await this.ctx.syncSession?.();
      navigate(this._redirectTarget());
    } catch (error) {
      handleFormError(form, error);
    } finally {
      setFormBusy(form, false);
    }
  }

  _showConfirmationPending(email) {
    const body = this.root?.querySelector('[data-auth-body]');
    if (!body) return;
    const loginHref = withWeiter(ROUTES.login, this._weiter());
    body.innerHTML = `<div class="auth-result" data-auth-result>
      <span class="auth-result__icon">${icon('mail')}</span>
      <h2>Fast geschafft – bitte bestätige deine E-Mail-Adresse</h2>
      <p>Wir haben dir eine Bestätigungs-E-Mail${email ? ` an <strong>${escapeHtml(email)}</strong>` : ''} geschickt. Öffne den Link in dieser E-Mail, um dein Konto zu aktivieren.</p>
      <div class="auth-result__actions">
        <a class="btn btn--primary" href="${escapeHtml(loginHref)}">Zur Anmeldung ${icon('arrowRight')}</a>
      </div>
      <p class="auth-result__hint">Danach kannst du dich anmelden und deine Sammlung auf allen deinen Geräten nutzen.</p>
    </div>`;
    body.querySelector('[data-auth-result] a')?.focus({ preventScroll: true });
  }
}

/* --------------------------------------------------------- Passwort vergessen */

export class ForgotPasswordView extends BaseAuthView {
  _render() {
    const weiter = this._weiter();
    const loginHref = withWeiter(ROUTES.login, weiter);
    const body = `<form class="auth-form" data-auth-form="forgot" novalidate>
      ${renderField({
        id: 'forgot-email',
        name: 'email',
        label: 'E-Mail-Adresse',
        type: 'email',
        autocomplete: 'email',
        inputmode: 'email',
        placeholder: 'name@beispiel.de',
        hint: 'Wir senden dir einen Link zum Zurücksetzen deines Passworts.',
      })}
      ${formFeedback()}
      ${submitButton('Link anfordern')}
    </form>`;

    this.root.innerHTML = authCard({
      titleId: 'forgot-title',
      eyebrow: 'Passwort vergessen',
      title: 'Neues Passwort anfordern',
      lead: 'Gib die E-Mail-Adresse deines Kontos ein. Wenn ein Konto existiert, senden wir dir einen Link, mit dem du ein neues Passwort festlegen kannst.',
      body,
      switchLinks: `<p class="auth-card__switch"><a href="${escapeHtml(loginHref)}">Zurück zur Anmeldung</a></p>`,
    });

    this._bindSubmit(this.root.querySelector('[data-auth-form="forgot"]'), (form) => this._onSubmit(form));
  }

  async _onSubmit(form) {
    clearFormFeedback(form);
    const email = form.querySelector('input[name="email"]')?.value.trim() || '';
    if (!email) {
      showFieldErrors(form, { email: 'Bitte gib deine E-Mail-Adresse ein.' });
      return;
    }

    setFormBusy(form, true, 'Link wird angefordert …');
    try {
      const result = await this.ctx.auth.forgotPassword(email);
      this._showResult(result);
    } catch (error) {
      handleFormError(form, error);
      setFormBusy(form, false);
    }
  }

  _showResult(result) {
    const body = this.root?.querySelector('[data-auth-body]');
    if (!body) return;
    const message =
      result?.message ||
      'Wenn ein Konto mit dieser E-Mail-Adresse existiert, haben wir einen Link zum Zurücksetzen gesendet.';
    const devUrl = typeof result?.devResetUrl === 'string' ? result.devResetUrl : '';
    let devHref = '';
    if (devUrl) {
      try {
        const parsed = new URL(devUrl, window.location.href);
        const hashQuery = parsed.hash.includes('?') ? parsed.hash.split('?').slice(1).join('?') : '';
        const token = new URLSearchParams(hashQuery).get('token');
        devHref = token
          ? buildHash(ROUTES.resetPassword, new URLSearchParams({ token }))
          : devUrl;
      } catch {
        devHref = devUrl;
      }
    }

    body.innerHTML = `<div class="auth-result" data-auth-result>
      <span class="auth-result__icon">${icon('mail')}</span>
      <h2>Prüfe deine E-Mail-Adresse</h2>
      <p>${escapeHtml(message)}</p>
      ${
        devHref
          ? `<div class="dev-reset">
              <p class="dev-reset__label">${icon('info')}<span>Entwicklungsmodus: E-Mail-Versand ist nicht eingerichtet. Nutze diesen Link:</span></p>
              <a class="dev-reset__link" href="${escapeHtml(devHref)}" data-dev-reset-link>Passwort jetzt zurücksetzen ${icon('arrowRight')}</a>
            </div>`
          : ''
      }
      <p class="auth-result__hint">Der Link ist 30 Minuten gültig und kann nur einmal verwendet werden.</p>
    </div>`;
    body.querySelector('[data-dev-reset-link]')?.focus({ preventScroll: true });
  }
}

/* ------------------------------------------------------- Passwort zurücksetzen */

export class ResetPasswordView extends BaseAuthView {
  _render() {
    const token = (this.route?.query?.get('token') || '').trim();
    // Supabase-Links melden den Nutzer bereits mit einer Recovery-Sitzung an;
    // dann ist kein Token in der Route nötig (der Client nutzt die Sitzung).
    const recovery =
      typeof this.ctx.auth?.isRecoveryActive === 'function' && this.ctx.auth.isRecoveryActive();
    this._token = token;
    this._recovery = recovery;
    if (!token && !recovery) {
      this._renderInvalid('Dieser Link zum Zurücksetzen ist unvollständig oder abgelaufen. Fordere einen neuen Link an.');
      return;
    }

    const body = `<form class="auth-form" data-auth-form="reset" novalidate>
      ${renderField({
        id: 'reset-password',
        name: 'password',
        label: 'Neues Passwort',
        type: 'password',
        autocomplete: 'new-password',
        placeholder: 'Mindestens 8 Zeichen',
        hint: 'Mindestens 8 Zeichen mit mindestens einem Buchstaben und einer Zahl.',
        passwordToggle: true,
      })}
      ${renderField({
        id: 'reset-password-confirm',
        name: 'passwordConfirm',
        label: 'Neues Passwort wiederholen',
        type: 'password',
        autocomplete: 'new-password',
        placeholder: 'Passwort erneut eingeben',
        passwordToggle: true,
      })}
      ${formFeedback()}
      ${submitButton('Neues Passwort speichern')}
    </form>`;

    this.root.innerHTML = authCard({
      titleId: 'reset-title',
      eyebrow: 'Passwort zurücksetzen',
      title: 'Lege ein neues Passwort fest',
      lead: 'Wähle ein neues Passwort für dein Konto. Aus Sicherheitsgründen werden dabei alle bestehenden Sitzungen beendet.',
      body,
      switchLinks: `<p class="auth-card__switch"><a href="${escapeHtml(withWeiter(ROUTES.login, this._weiter()))}">Zurück zur Anmeldung</a></p>`,
    });

    this._bindSubmit(this.root.querySelector('[data-auth-form="reset"]'), (form) => this._onSubmit(form));
  }

  async _onSubmit(form) {
    clearFormFeedback(form);
    const password = form.querySelector('input[name="password"]')?.value || '';
    const confirm = form.querySelector('input[name="passwordConfirm"]')?.value || '';
    const errors = {};
    if (!password) errors.password = 'Bitte gib ein neues Passwort ein.';
    if (password !== confirm) errors.passwordConfirm = 'Die Passwörter stimmen nicht überein.';
    if (Object.keys(errors).length > 0) {
      showFieldErrors(form, errors);
      return;
    }

    setFormBusy(form, true, 'Passwort wird gespeichert …');
    try {
      const result = await this.ctx.auth.resetPassword({ token: this._token, password });
      await this.ctx.syncSession?.();
      this._showSuccess(result);
    } catch (error) {
      if (error?.code === 'invalid_reset_token') {
        this._renderInvalid(error.message);
        return;
      }
      handleFormError(form, error);
      setFormBusy(form, false);
    }
  }

  _showSuccess(result) {
    this.root.innerHTML = `<section class="auth-page" aria-labelledby="reset-success-title">
      <div class="container auth-page__inner">
        <div class="auth-card auth-card--result">
          <div class="auth-card__art">${ringIllustration('auth-card__svg')}</div>
          <span class="auth-result__icon auth-result__icon--success">${icon('check')}</span>
          <h1 id="reset-success-title">Passwort geändert</h1>
          <p class="auth-card__lead">${escapeHtml(
            result?.message || 'Dein Passwort wurde geändert. Du kannst dich jetzt mit dem neuen Passwort anmelden.',
          )}</p>
          <div class="auth-result__actions">
            <a class="btn btn--primary btn--lg" href="${escapeHtml(withWeiter(ROUTES.login, this._weiter()))}">Jetzt anmelden ${icon('arrowRight')}</a>
          </div>
        </div>
      </div>
    </section>`;
  }

  _renderInvalid(message) {
    if (!this.root) return;
    this.root.innerHTML = `<section class="auth-page" aria-labelledby="reset-invalid-title">
      <div class="container auth-page__inner">
        <div class="auth-card auth-card--result">
          <div class="auth-card__art">${ringIllustration('auth-card__svg')}</div>
          <span class="auth-result__icon auth-result__icon--warn">${icon('info')}</span>
          <h1 id="reset-invalid-title">Link ungültig oder abgelaufen</h1>
          <p class="auth-card__lead">${escapeHtml(
            message || 'Dieser Link zum Zurücksetzen ist nicht mehr gültig. Fordere einen neuen Link an.',
          )}</p>
          <div class="auth-result__actions">
            <a class="btn btn--primary" href="${escapeHtml(withWeiter(ROUTES.forgotPassword, this._weiter()))}">Neuen Link anfordern</a>
            <a class="btn btn--secondary" href="${escapeHtml(withWeiter(ROUTES.login, this._weiter()))}">Zur Anmeldung</a>
          </div>
        </div>
      </div>
    </section>`;
  }
}

/* ---------------------------------------------------------- Kontoeinstellungen */

export class AccountView extends BaseAuthView {
  _render() {
    const state = this.ctx.auth.getState();
    const user = state.user;
    if (!user) {
      this.root.innerHTML = `<section class="auth-page" aria-labelledby="account-guest-title">
        <div class="container auth-page__inner">
          <div class="auth-card auth-card--result">
            <span class="auth-result__icon auth-result__icon--warn">${icon('lock')}</span>
            <h1 id="account-guest-title">Bitte melde dich an</h1>
            <p class="auth-card__lead">Die Kontoeinstellungen sind nur für angemeldete Nutzer verfügbar.</p>
            <div class="auth-result__actions">
              <a class="btn btn--primary" href="${escapeHtml(withWeiter(ROUTES.login, ROUTES.account))}">Anmelden</a>
              <a class="btn btn--secondary" href="${escapeHtml(withWeiter(ROUTES.register, ROUTES.account))}">Registrieren</a>
            </div>
          </div>
        </div>
      </section>`;
      return;
    }

    const createdLabel = user.createdAt ? formatDateLong(user.createdAt) : '';
    const collectionCount = this.ctx.store.getSnapshot().count;
    const safeName = escapeHtml(user.username || 'Konto');
    const safeEmail = escapeHtml(user.email || '');

    this.root.innerHTML = `<section class="account-page" aria-labelledby="account-title">
      <div class="container">
        <header class="account-head">
          <span class="account-head__avatar" aria-hidden="true">${escapeHtml(initialFor(user.username))}</span>
          <div class="account-head__copy">
            <p class="eyebrow">Dein Konto</p>
            <h1 id="account-title">Kontoeinstellungen</h1>
            <p class="account-head__meta">Angemeldet als <strong data-account-name>${safeName}</strong> · <span data-account-email>${safeEmail}</span></p>
            <p class="account-head__meta">${formatNumber(collectionCount)} ${collectionCount === 1 ? 'Produkt' : 'Produkte'} in deiner Sammlung${createdLabel ? ` · Mitglied seit ${escapeHtml(createdLabel)}` : ''}</p>
          </div>
          <a class="btn btn--secondary account-head__action" href="#/bibliothek">${icon('library')}<span>Zur Bibliothek</span></a>
        </header>

        <div class="account-grid">
          <article class="account-card">
            <h2>Benutzername</h2>
            <p class="account-card__text">Dein Benutzername erscheint oben rechts im Menü und auf dieser Seite. Er ist nicht öffentlich sichtbar.</p>
            <form class="account-form" data-account-form="profile" novalidate>
              ${renderField({
                id: 'account-username',
                name: 'username',
                label: 'Benutzername',
                value: user.username || '',
                autocomplete: 'username',
                maxlength: 30,
                hint: '3–30 Zeichen: Buchstaben, Zahlen, Leerzeichen sowie . _ -',
              })}
              ${formFeedback()}
              ${submitButton('Benutzername speichern', { className: 'account-form__submit' })}
            </form>
          </article>

          <article class="account-card">
            <h2>E-Mail-Adresse</h2>
            <p class="account-card__text">Mit <strong>${safeEmail}</strong> meldest du dich an und forderst einen Link zum Zurücksetzen deines Passworts an.</p>
            <p class="account-card__note">${icon('shield')}<span>Deine E-Mail-Adresse wird nicht öffentlich angezeigt. Aus Sicherheitsgründen kann sie hier nicht geändert werden.</span></p>
          </article>

          <article class="account-card account-card--wide">
            <h2>Passwort ändern</h2>
            <p class="account-card__text">Nach dem Ändern bleiben nur Sitzungen auf diesem Gerät angemeldet. Alle anderen Geräte müssen sich neu anmelden.</p>
            <form class="account-form" data-account-form="password" novalidate>
              ${renderField({
                id: 'account-current-password',
                name: 'currentPassword',
                label: 'Aktuelles Passwort',
                type: 'password',
                autocomplete: 'current-password',
                passwordToggle: true,
              })}
              ${renderField({
                id: 'account-new-password',
                name: 'newPassword',
                label: 'Neues Passwort',
                type: 'password',
                autocomplete: 'new-password',
                hint: 'Mindestens 8 Zeichen mit mindestens einem Buchstaben und einer Zahl.',
                passwordToggle: true,
              })}
              ${renderField({
                id: 'account-new-password-confirm',
                name: 'newPasswordConfirm',
                label: 'Neues Passwort wiederholen',
                type: 'password',
                autocomplete: 'new-password',
                passwordToggle: true,
              })}
              ${formFeedback()}
              ${submitButton('Passwort ändern', { className: 'account-form__submit' })}
            </form>
          </article>

          <article class="account-card">
            <h2>Sitzung</h2>
            <p class="account-card__text">Du bist auf diesem Gerät angemeldet. Deine Sammlung wird automatisch mit deinem Konto abgeglichen.</p>
            <button class="btn btn--ghost" type="button" data-action="account-page-logout">${icon('logout')}<span>Abmelden</span></button>
          </article>
        </div>
      </div>
    </section>`;

    this._bindSubmit(this.root.querySelector('[data-account-form="profile"]'), (form) => this._onProfileSubmit(form));
    this._bindSubmit(this.root.querySelector('[data-account-form="password"]'), (form) => this._onPasswordSubmit(form));
    this.root.addEventListener(
      'click',
      (event) => {
        const button = event.target.closest?.('[data-action="account-page-logout"]');
        if (!button) return;
        event.preventDefault();
        void this.ctx.logout?.();
      },
      { signal: this._abort.signal },
    );
  }

  async _onProfileSubmit(form) {
    clearFormFeedback(form);
    const username = form.querySelector('input[name="username"]')?.value.trim() || '';
    if (!username) {
      showFieldErrors(form, { username: 'Bitte gib einen Benutzernamen ein.' });
      return;
    }

    setFormBusy(form, true, 'Wird gespeichert …');
    try {
      const result = await this.ctx.auth.updateProfile({ username });
      const updated = result?.user?.username || username;
      clearFormFeedback(form);
      const input = form.querySelector('input[name="username"]');
      if (input) input.value = updated;
      this.root.querySelectorAll('[data-account-name]').forEach((element) => {
        element.textContent = updated;
      });
      showFormSuccess(form, result?.message || 'Dein Benutzername wurde geändert.');
      this.ctx.toast?.show({ message: 'Dein Benutzername wurde geändert.', duration: 4200 });
    } catch (error) {
      handleFormError(form, error);
    } finally {
      setFormBusy(form, false);
    }
  }

  async _onPasswordSubmit(form) {
    clearFormFeedback(form);
    const currentPassword = form.querySelector('input[name="currentPassword"]')?.value || '';
    const newPassword = form.querySelector('input[name="newPassword"]')?.value || '';
    const confirm = form.querySelector('input[name="newPasswordConfirm"]')?.value || '';

    const errors = {};
    if (!currentPassword) errors.currentPassword = 'Bitte gib dein aktuelles Passwort ein.';
    if (!newPassword) errors.newPassword = 'Bitte gib ein neues Passwort ein.';
    else if (newPassword !== confirm) errors.newPasswordConfirm = 'Die neuen Passwörter stimmen nicht überein.';
    if (Object.keys(errors).length > 0) {
      showFieldErrors(form, errors);
      return;
    }

    setFormBusy(form, true, 'Passwort wird geändert …');
    try {
      const result = await this.ctx.auth.changePassword({ currentPassword, newPassword });
      form.reset();
      clearFormFeedback(form);
      showFormSuccess(form, result?.message || 'Dein Passwort wurde geändert.');
      this.ctx.toast?.show({ message: 'Dein Passwort wurde geändert.', duration: 4600 });
    } catch (error) {
      handleFormError(form, error);
    } finally {
      setFormBusy(form, false);
    }
  }
}
