import { ApiError } from './api-client.js';

/**
 * Zustand der angemeldeten Sitzung. Die Wahrheit liegt im HttpOnly-Session-Cookie
 * und in der Datenbank; der Store haelt nur die oeffentlichen Nutzerdaten und das
 * CSRF-Token im Speicher.
 */
export class AuthStore {
  constructor({ api }) {
    this.api = api;
    this.status = 'loading'; // loading | authenticated | guest
    this.user = null;
    this._listeners = new Set();
  }

  getState() {
    return { status: this.status, user: this.user, authenticated: this.isAuthenticated() };
  }

  isAuthenticated() {
    return this.status === 'authenticated' && Boolean(this.user);
  }

  subscribe(listener) {
    if (typeof listener !== 'function') return () => {};
    this._listeners.add(listener);
    return () => this._listeners.delete(listener);
  }

  _emit(change = null) {
    const state = this.getState();
    for (const listener of Array.from(this._listeners)) {
      try {
        listener(state, change);
      } catch (error) {
        console.error('Auth-Listener ist fehlgeschlagen:', error);
      }
    }
  }

  _applySession(data) {
    if (data && data.user) {
      this.user = data.user;
      this.api.setCsrfToken(data.csrfToken || null);
      this.status = 'authenticated';
      return true;
    }
    this.user = null;
    this.api.setCsrfToken(null);
    this.status = 'guest';
    return false;
  }

  async init() {
    try {
      const data = await this.api.request('/auth/me', { csrf: false });
      this._applySession(data);
      this._emit({ reason: 'init' });
    } catch {
      this.user = null;
      this.api.setCsrfToken(null);
      this.status = 'guest';
      this._emit({ reason: 'init_failed' });
    }
    return this.getState();
  }

  async register({ username, email, password }) {
    const data = await this.api.request('/auth/register', {
      method: 'POST',
      body: { username, email, password },
      csrf: false,
    });
    this._applySession(data);
    this._emit({ reason: 'register' });
    return this.user;
  }

  async login({ email, password }) {
    const data = await this.api.request('/auth/login', {
      method: 'POST',
      body: { email, password },
      csrf: false,
    });
    this._applySession(data);
    this._emit({ reason: 'login' });
    return this.user;
  }

  async logout() {
    if (!this.isAuthenticated()) {
      this._applySession(null);
      this._emit({ reason: 'logout' });
      return;
    }
    try {
      await this.api.request('/auth/logout', { method: 'POST', csrf: true });
    } catch (error) {
      // Bereits ungueltige Session -> lokal trotzdem abmelden.
      if (!(error instanceof ApiError) || error.status !== 401) throw error;
    }
    this._applySession(null);
    this._emit({ reason: 'logout' });
  }

  async forgotPassword(email) {
    return this.api.request('/auth/forgot-password', { method: 'POST', body: { email }, csrf: false });
  }

  async resetPassword({ token, password }) {
    const result = await this.api.request('/auth/reset-password', {
      method: 'POST',
      body: { token, password },
      csrf: false,
    });
    // Der Server beendet alle Sitzungen; lokalen Zustand angleichen.
    if (this.status !== 'guest') {
      this._applySession(null);
      this._emit({ reason: 'logout' });
    }
    return result;
  }

  async updateProfile({ username }) {
    const data = await this.api.request('/account', { method: 'PATCH', body: { username }, csrf: true });
    if (data && data.user) {
      this.user = data.user;
      this._emit({ reason: 'profile' });
    }
    return data;
  }

  async changePassword({ currentPassword, newPassword }) {
    return this.api.request('/auth/change-password', {
      method: 'POST',
      body: { currentPassword, newPassword },
      csrf: true,
    });
  }

  /** True, wenn die Sitzung aus einem Passwort-Reset-Link stammt (nur Supabase-Modus). */
  isRecoveryActive() {
    return typeof this.api.isRecoveryActive === 'function' ? this.api.isRecoveryActive() : false;
  }

  /** Verwirft eine Recovery-Sitzung, z. B. wenn der Nutzer zurück zur Anmeldung wechselt. */
  async cancelRecovery() {
    if (typeof this.api.cancelRecovery === 'function') {
      await this.api.cancelRecovery();
    }
    if (this.status !== 'guest') {
      this._applySession(null);
      this._emit({ reason: 'logout' });
    }
  }

  /**
   * Übernimmt einen Sitzungswechsel aus einem anderen Tab (Supabase-Modus,
   * localStorage teilt sich die Session). Im lokalen Modus nie aufgerufen.
   */
  applyExternalSession(session) {
    const nextUser = session?.user && session.user.id ? session.user : null;
    if (nextUser) {
      const wasAuthenticated = this.status === 'authenticated';
      const sameUser = wasAuthenticated && this.user?.id === String(nextUser.id);
      this._applySession({ user: nextUser });
      this._emit({ reason: sameUser ? 'profile' : 'login' });
      return;
    }
    if (this.status === 'authenticated') {
      this._applySession(null);
      this._emit({ reason: 'logout' });
    }
  }

  /** Wird vom Sync-Adapter bei einer 401-Antwort aufgerufen. */
  handleSessionExpired() {
    if (this.status !== 'authenticated') return;
    this._applySession(null);
    this._emit({ reason: 'expired' });
  }
}
