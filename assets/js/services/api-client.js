import { API_BASE_URL } from '../config.js';

/** Einheitlicher API-Fehler (Status, Code, Feldfehler, Retry-After). */
export class ApiError extends Error {
  constructor(message, { status = 0, code = '', fieldErrors = null, retryAfter = null, payload = null } = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.fieldErrors = fieldErrors;
    this.retryAfter = retryAfter;
    this.payload = payload;
  }
}

const MUTATING_METHODS = new Set(['POST', 'PUT', 'PATCH', 'DELETE']);

/**
 * Schmaler JSON-Client fuer die eigene API.
 * - schickt das Session-Cookie automatisch mit (same-origin, HttpOnly)
 * - setzt bei schreibenden Anfragen den CSRF-Header aus dem Auth-Store
 */
export function createApiClient({ baseUrl = API_BASE_URL, fetchImpl = null } = {}) {
  const doFetch = fetchImpl || ((url, options) => window.fetch(url, options));
  let csrfToken = null;

  async function request(path, { method = 'GET', body, headers = {}, csrf = true, signal } = {}) {
    const upper = String(method || 'GET').toUpperCase();
    const requestHeaders = { Accept: 'application/json', ...headers };
    const init = { method: upper, credentials: 'same-origin', headers: requestHeaders };
    if (signal) init.signal = signal;
    if (body !== undefined) {
      requestHeaders['Content-Type'] = 'application/json';
      init.body = JSON.stringify(body);
    }
    if (csrf && csrfToken && MUTATING_METHODS.has(upper)) {
      requestHeaders['X-CSRF-Token'] = csrfToken;
    }

    let response;
    try {
      response = await doFetch(`${baseUrl}${path}`, init);
    } catch (error) {
      if (error?.name === 'AbortError') throw error;
      throw new ApiError(
        'Der Server ist gerade nicht erreichbar. Bitte prüfe deine Verbindung und versuche es erneut.',
        { status: 0, code: 'network_error' },
      );
    }

    let data = null;
    try {
      const raw = await response.text();
      if (raw) data = JSON.parse(raw);
    } catch {
      data = null;
    }

    if (!response.ok) {
      const info = data && typeof data === 'object' && data.error && typeof data.error === 'object' ? data.error : {};
      const retryHeader = response.headers.get('Retry-After');
      const retryAfter = retryHeader ? Number(retryHeader) : null;
      const message =
        typeof info.message === 'string' && info.message.trim()
          ? info.message
          : `Die Anfrage ist fehlgeschlagen (Status ${response.status}).`;
      throw new ApiError(message, {
        status: response.status,
        code: typeof info.code === 'string' ? info.code : '',
        fieldErrors: info.fieldErrors && typeof info.fieldErrors === 'object' ? info.fieldErrors : null,
        retryAfter: Number.isFinite(retryAfter) ? retryAfter : null,
        payload: data,
      });
    }

    return data ?? {};
  }

  return {
    request,
    setCsrfToken(token) {
      csrfToken = typeof token === 'string' && token ? token : null;
    },
    getCsrfToken() {
      return csrfToken;
    },
  };
}
