import { ApiError } from './api-client.js';
import { classifySupabaseKey } from '../supabase-config.js';

/**
 * Schmaler Supabase-Client für den reinen Browser-Betrieb (GitHub Pages).
 *
 * Bildet dieselbe `request(path, { method, body })`-Schnittstelle ab wie der
 * lokale API-Client (`api-client.js`), sodass AuthStore, Sammlungs- und
 * Wunschlisten-Adapter unverändert weiterverwendet werden können:
 *
 *   /auth/me, /auth/register, /auth/login, /auth/logout, /auth/forgot-password,
 *   /auth/reset-password, /auth/change-password, PATCH /account,
 *   /collection, /collection/items, /collection/items/:id, /collection/import,
 *   /wishlist, /wishlist/items, /wishlist/items/:id
 *
 * Darunter spricht er ausschließlich Supabase Auth (`/auth/v1`) und PostgREST
 * (`/rest/v1`) an:
 *   - Header `apikey: <Publishable Key>` bei jeder Anfrage
 *   - `Authorization: Bearer <access_token>` nur mit Nutzer-Session
 *     (der Publishable Key selbst ist kein JWT und darf nie als Bearer dienen)
 *   - Session (Access-/Refresh-Token) liegt im localStorage des Browsers,
 *     Ablauf/Refresh werden transparent behandelt.
 *
 * Sicherheit: Der Schutz der Daten liegt in Supabase bei Row Level Security
 * (siehe `supabase/schema.sql`). Filter auf `user_id` sind zusätzlich gesetzt.
 *
 * Fehler werden als `ApiError` geworfen (Status, Code, Feldfehler), damit die
 * bestehenden Views/Stores unverändert damit umgehen können.
 */

const SESSION_STORAGE_KEY = 'kknekki.supabase.session.v1';
const PKCE_STORAGE_KEY = 'kknekki.supabase.pkce.v1';

const MAX_IMPORT_ITEMS = 2000;
const USERNAME_MIN = 3;
const USERNAME_MAX = 30;
const PASSWORD_MIN = 8;
const PASSWORD_MAX = 200;
const EMAIL_MAX = 254;

const PRODUCT_ID_RE = /^[A-Za-z0-9_-]{1,64}$/;
const USERNAME_RE = /^[A-Za-zÀ-ÖØ-öø-ÿ0-9](?:[A-Za-zÀ-ÖØ-öø-ÿ0-9 ._-]{1,28}[A-Za-zÀ-ÖØ-öø-ÿ0-9])$/;
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;
const LETTER_RE = /[A-Za-zÀ-ÖØ-öø-ÿ]/;
const DIGIT_RE = /\d/;

const NETWORK_MESSAGE =
  'Der Server ist gerade nicht erreichbar. Bitte prüfe deine Verbindung und versuche es erneut.';
const SESSION_EXPIRED_MESSAGE = 'Deine Sitzung ist abgelaufen. Bitte melde dich erneut an.';
const AUTH_REQUIRED_MESSAGE = 'Bitte melde dich an, um diese Aktion auszuführen.';
const INVALID_RESET_MESSAGE =
  'Der Link zum Zurücksetzen ist ungültig oder abgelaufen. Bitte fordere einen neuen Link an.';
const FORGOT_MESSAGE =
  'Wenn ein Konto mit dieser E-Mail-Adresse existiert, haben wir einen Link zum Zurücksetzen gesendet.';
const ROUTE_RESET_PASSWORD = '/passwort-zuruecksetzen';
const ROUTE_LIBRARY = '/bibliothek';

function apiError(status, code, message, extra = {}) {
  return new ApiError(message, {
    status,
    code,
    fieldErrors: extra.fieldErrors || null,
    retryAfter: extra.retryAfter ?? null,
    payload: extra.payload ?? null,
  });
}

/* ------------------------------------------------------ Eingabevalidierung */
/* Spiegelt die Regeln aus server/security.py, damit Fehler schon im Browser
 * erscheinen, bevor eine Anfrage an Supabase geht. */

function normalizeUsername(value) {
  return typeof value === 'string' ? value.replace(/\s+/g, ' ').trim() : '';
}

function validateUsername(value) {
  const username = normalizeUsername(value);
  if (!username) return [username, 'Bitte gib einen Benutzernamen ein.'];
  if (username.length < USERNAME_MIN || username.length > USERNAME_MAX) {
    return [username, `Der Benutzername muss zwischen ${USERNAME_MIN} und ${USERNAME_MAX} Zeichen lang sein.`];
  }
  if (!USERNAME_RE.test(username)) {
    return [username, 'Erlaubt sind Buchstaben, Zahlen, Leerzeichen sowie . _ - (nicht am Anfang oder Ende).'];
  }
  return [username, null];
}

function validateEmail(value) {
  const email = typeof value === 'string' ? value.trim().toLowerCase() : '';
  if (!email) return [email, 'Bitte gib deine E-Mail-Adresse ein.'];
  if (email.length > EMAIL_MAX || email.startsWith('@') || email.endsWith('@')) {
    return [email, 'Bitte gib eine gültige E-Mail-Adresse ein.'];
  }
  const atIndex = email.indexOf('@');
  const local = email.slice(0, atIndex);
  const domain = email.slice(atIndex + 1);
  if (
    !email.includes('@') ||
    local.length > 64 ||
    email.includes('..') ||
    domain.startsWith('.') ||
    domain.endsWith('.') ||
    !EMAIL_RE.test(email)
  ) {
    return [email, 'Bitte gib eine gültige E-Mail-Adresse ein.'];
  }
  return [email, null];
}

function validatePassword(value) {
  const password = typeof value === 'string' ? value : '';
  if (!password) return [password, 'Bitte gib ein Passwort ein.'];
  if (password.length < PASSWORD_MIN) {
    return [password, `Das Passwort muss mindestens ${PASSWORD_MIN} Zeichen lang sein.`];
  }
  if (password.length > PASSWORD_MAX) {
    return [password, `Das Passwort darf höchstens ${PASSWORD_MAX} Zeichen lang sein.`];
  }
  if (!LETTER_RE.test(password) || !DIGIT_RE.test(password)) {
    return [password, 'Das Passwort muss mindestens einen Buchstaben und eine Zahl enthalten.'];
  }
  return [password, null];
}

function normalizeAddedAt(value) {
  const nowMs = Date.now();
  if (typeof value !== 'string' || !value.trim()) return new Date(nowMs).toISOString();
  const parsed = Date.parse(value);
  if (Number.isNaN(parsed)) return new Date(nowMs).toISOString();
  if (parsed - nowMs > 300_000) return new Date(nowMs).toISOString();
  const date = new Date(parsed);
  if (date.getUTCFullYear() < 2000) return new Date(nowMs).toISOString();
  return date.toISOString();
}

/* ----------------------------------------------------------- HTTP-Helfer */

function createMemoryStorage() {
  const data = new Map();
  return {
    getItem: (key) => (data.has(key) ? data.get(key) : null),
    setItem: (key, value) => {
      data.set(key, String(value));
    },
    removeItem: (key) => {
      data.delete(key);
    },
  };
}

function defaultStorage() {
  try {
    const storage = window.localStorage;
    const probe = '__kknekki_probe__';
    storage.setItem(probe, '1');
    storage.removeItem(probe);
    return storage;
  } catch {
    return createMemoryStorage();
  }
}

function base64UrlEncode(bytes) {
  let binary = '';
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

async function createPkcePair() {
  try {
    const cryptoObj = globalThis.crypto;
    if (!cryptoObj?.getRandomValues || !cryptoObj?.subtle?.digest) return null;
    const random = new Uint8Array(48);
    cryptoObj.getRandomValues(random);
    const verifier = base64UrlEncode(random);
    const digest = await cryptoObj.subtle.digest('SHA-256', new TextEncoder().encode(verifier));
    return { verifier, challenge: base64UrlEncode(new Uint8Array(digest)) };
  } catch {
    return null;
  }
}

/** Wandelt eine Supabase-`user`-Antwort in das öffentliche Nutzerformat der App um. */
function mapUser(raw) {
  if (!raw || typeof raw !== 'object') return null;
  const id = raw.id == null ? '' : String(raw.id);
  if (!id) return null;
  const email = typeof raw.email === 'string' ? raw.email : '';
  const meta = raw.user_metadata && typeof raw.user_metadata === 'object' ? raw.user_metadata : {};
  const usernameRaw = typeof meta.username === 'string' ? meta.username.trim() : '';
  const fallback = email ? email.split('@')[0] : 'Konto';
  return {
    id,
    username: (usernameRaw || fallback).slice(0, USERNAME_MAX),
    email,
    createdAt: typeof raw.created_at === 'string' ? raw.created_at : null,
  };
}

function parseRetryAfter(response, data) {
  const header = response?.headers?.get?.('Retry-After');
  let seconds = header ? Number(header) : NaN;
  if (!Number.isFinite(seconds)) seconds = Number(data?.retry_after);
  return Number.isFinite(seconds) && seconds > 0 ? Math.ceil(seconds) : null;
}

/** Übersetzt Supabase-Auth-Fehler in deutsche ApiErrors (passend zu den Views). */
function authErrorInfo(response, data, context = '') {
  const status = response.status;
  const code = String(data?.error_code || data?.code || data?.error || '').toLowerCase();
  const description = String(data?.error_description || data?.msg || data?.message || '');
  const lower = description.toLowerCase();
  const retryAfter = parseRetryAfter(response, data);

  if (
    status === 429 ||
    code === 'over_request_rate_limit' ||
    code === 'over_email_send_rate_limit' ||
    code === 'rate_limited'
  ) {
    return apiError(429, 'rate_limited', 'Zu viele Versuche. Bitte warte einen Moment und versuche es erneut.', {
      retryAfter: retryAfter || 60,
    });
  }
  if (
    context === 'login' &&
    (status === 400 || status === 401) &&
    (code === 'invalid_grant' ||
      code === 'invalid_credentials' ||
      status === 401 ||
      lower.includes('invalid login credentials') ||
      lower.includes('invalid credential'))
  ) {
    return apiError(401, 'invalid_credentials', 'E-Mail-Adresse oder Passwort ist nicht korrekt.');
  }
  if (code === 'email_not_confirmed' || lower.includes('email not confirmed')) {
    return apiError(
      403,
      'email_not_confirmed',
      'Bitte bestätige zuerst deine E-Mail-Adresse. Prüfe dein Postfach und klicke auf den Bestätigungslink.',
    );
  }
  if (
    code === 'user_already_exists' ||
    code === 'email_exists' ||
    lower.includes('already been registered') ||
    lower.includes('already exists')
  ) {
    return apiError(409, 'account_exists', 'Bitte prüfe deine Eingaben.', {
      fieldErrors: { email: 'Für diese E-Mail-Adresse gibt es bereits ein Konto. Melde dich stattdessen an.' },
    });
  }
  if (code === 'email_address_invalid' || code === 'validation_failed' || status === 422) {
    const fieldErrors = code === 'email_address_invalid' ? { email: 'Bitte gib eine gültige E-Mail-Adresse ein.' } : null;
    return apiError(422, 'validation_error', 'Bitte prüfe deine Eingaben.', { fieldErrors });
  }
  if (code === 'weak_password' || lower.includes('password should be')) {
    return apiError(422, 'validation_error', 'Das Passwort erfüllt nicht die Anforderungen.', {
      fieldErrors: { password: 'Das Passwort erfüllt nicht die Anforderungen (mindestens 8 Zeichen, Buchstabe und Zahl).' },
    });
  }
  if (code === 'same_password' || lower.includes('should be different')) {
    const field = context === 'change-password' ? 'newPassword' : 'password';
    return apiError(422, 'validation_error', 'Das neue Passwort muss sich vom aktuellen Passwort unterscheiden.', {
      fieldErrors: { [field]: 'Das neue Passwort muss sich vom aktuellen Passwort unterscheiden.' },
    });
  }
  if (code === 'signup_disabled' || code === 'email_provider_disabled' || code === 'provider_disabled') {
    return apiError(
      403,
      'signup_disabled',
      'Die Registrierung per E-Mail ist in diesem Supabase-Projekt nicht aktiviert.',
    );
  }
  if (
    code === 'otp_expired' ||
    code === 'flow_state_not_found' ||
    code === 'flow_state_expired' ||
    lower.includes('expired') ||
    lower.includes('invalid flow state')
  ) {
    return apiError(400, 'invalid_reset_token', INVALID_RESET_MESSAGE);
  }
  if (context === 'recovery' && (status === 400 || status === 401)) {
    return apiError(400, 'invalid_reset_token', INVALID_RESET_MESSAGE);
  }
  if (status === 401 || status === 403) {
    return apiError(status, 'unauthorized', 'Die Anfrage wurde von Supabase abgelehnt. Bitte melde dich erneut an.');
  }
  if (status >= 500) {
    return apiError(
      503,
      'supabase_unavailable',
      'Der Kontodienst ist gerade nicht erreichbar. Bitte versuche es in einem Moment erneut.',
    );
  }
  return apiError(status || 400, code || 'auth_error', 'Die Anfrage konnte nicht abgeschlossen werden. Bitte versuche es erneut.', {
    payload: data,
  });
}

/** Übersetzt PostgREST-/RLS-Fehler in hilfreiche deutsche Meldungen. */
function restError(response, data) {
  const status = response.status;
  const code = typeof data?.code === 'string' ? data.code : '';
  if (status === 401) {
    return apiError(401, 'session_expired', SESSION_EXPIRED_MESSAGE);
  }
  if (status === 403 || code === '42501') {
    return apiError(
      403,
      'forbidden',
      'Dafür fehlt die Berechtigung. Bitte prüfe die Supabase-Sicherheitsregeln (supabase/schema.sql).',
    );
  }
  if (code === '42P01' || code === 'PGRST205' || status === 404) {
    return apiError(
      500,
      'schema_missing',
      'Die Supabase-Tabellen fehlen. Bitte führe supabase/schema.sql im Supabase SQL Editor aus.',
    );
  }
  if (code === '23514') {
    return apiError(422, 'validation_error', 'Bitte prüfe deine Eingaben.');
  }
  if (status === 429) {
    return apiError(429, 'rate_limited', 'Zu viele Anfragen. Bitte warte einen Moment und versuche es erneut.', {
      retryAfter: parseRetryAfter(response, data) || 10,
    });
  }
  if (status >= 500) {
    return apiError(
      503,
      'supabase_unavailable',
      'Der Kontodienst ist gerade nicht erreichbar. Bitte versuche es in einem Moment erneut.',
    );
  }
  return apiError(
    status || 500,
    code || 'supabase_error',
    'Die Anfrage konnte nicht abgeschlossen werden. Bitte versuche es erneut.',
    { payload: data },
  );
}

/* ------------------------------------------------------------ Client-Fabrik */

export function createSupabaseApiClient({
  url,
  publishableKey,
  fetchImpl = null,
  storage = null,
  storageKey = SESSION_STORAGE_KEY,
  now = () => Date.now(),
} = {}) {
  const baseUrl = String(url || '').trim().replace(/\/+$/, '');
  const apiKey = String(publishableKey || '').trim();
  if (!/^https?:\/\/[^/]+$/i.test(baseUrl)) {
    throw new Error('createSupabaseApiClient: ungültige Supabase-URL.');
  }
  if (classifySupabaseKey(apiKey) !== 'publishable') {
    throw new Error(
      'createSupabaseApiClient: Im Browser ist nur ein Publishable Key (sb_publishable_… oder anon-JWT) erlaubt – niemals ein Secret-/service_role-Key.',
    );
  }

  const doFetch = fetchImpl || ((input, init) => window.fetch(input, init));
  const store = storage || defaultStorage();

  let session = readStoredSession();
  let refreshPromise = null;
  let knownProductIds = null;
  let externalSessionListener = null;

  /* --------------------------------------------------------------- Session */

  function readStoredSession() {
    let rawValue = null;
    try {
      rawValue = store.getItem(storageKey);
    } catch {
      return null;
    }
    if (!rawValue) return null;
    try {
      const parsed = JSON.parse(rawValue);
      if (!parsed || typeof parsed !== 'object') return null;
      if (typeof parsed.access_token !== 'string' || !parsed.access_token) return null;
      if (!parsed.user || typeof parsed.user !== 'object' || !parsed.user.id) return null;
      return parsed;
    } catch {
      return null;
    }
  }

  function storeSession(next) {
    session = next;
    try {
      if (next) store.setItem(storageKey, JSON.stringify(next));
      else store.removeItem(storageKey);
    } catch {
      /* Speicher gesperrt/voll: Sitzung gilt dann nur für diesen Tab. */
    }
  }

  function clearStoredSession() {
    storeSession(null);
  }

  /** Verwirft eine noch aktive Recovery-Sitzung, wenn ein E-Mail-Link ungültig ist. */
  function clearRecoverySession() {
    if (session?.recovery === true) clearStoredSession();
  }

  function sessionFromToken(data, previous = null) {
    const accessToken = typeof data?.access_token === 'string' ? data.access_token : '';
    const refreshToken =
      typeof data?.refresh_token === 'string' && data.refresh_token
        ? data.refresh_token
        : previous?.refresh_token || '';
    const expiresAtRaw = Number(data?.expires_at);
    const expiresInRaw = Number(data?.expires_in);
    const expiresAt =
      Number.isFinite(expiresAtRaw) && expiresAtRaw > 0
        ? expiresAtRaw
        : Math.floor(now() / 1000) + (Number.isFinite(expiresInRaw) && expiresInRaw > 0 ? expiresInRaw : 3600);
    return {
      access_token: accessToken,
      refresh_token: refreshToken,
      expires_at: expiresAt,
      user: mapUser(data?.user) || previous?.user || null,
    };
  }

  function savePkce(value) {
    try {
      if (value) store.setItem(PKCE_STORAGE_KEY, JSON.stringify(value));
      else store.removeItem(PKCE_STORAGE_KEY);
    } catch {
      /* optional */
    }
  }

  function loadPkce() {
    try {
      const rawValue = store.getItem(PKCE_STORAGE_KEY);
      if (!rawValue) return null;
      const parsed = JSON.parse(rawValue);
      return parsed && typeof parsed === 'object' ? parsed : null;
    } catch {
      return null;
    }
  }

  /* ----------------------------------------------------------- HTTP-Basis */

  function currentAppUrl() {
    if (typeof window === 'undefined') return '';
    const path = String(window.location.pathname || '/').replace(/index\.html?$/i, '');
    return `${window.location.origin}${path || '/'}`;
  }

  function baseHeaders(extra = {}) {
    return { apikey: apiKey, Accept: 'application/json', ...extra };
  }

  /** Supabase erwartet `redirect_to` als Query-Parameter (wie im offiziellen Auth-Client). */
  function withRedirect(path) {
    const redirectTo = currentAppUrl();
    return redirectTo ? `${path}?redirect_to=${encodeURIComponent(redirectTo)}` : path;
  }

  function tokenUrl(grantType) {
    return `${baseUrl}/auth/v1/token?grant_type=${encodeURIComponent(grantType)}`;
  }

  async function fetchJson(fullUrl, { method = 'GET', headers = {}, body, signal } = {}) {
    const requestHeaders = { ...headers };
    const init = { method, headers: requestHeaders };
    if (body !== undefined) {
      requestHeaders['Content-Type'] = 'application/json';
      init.body = JSON.stringify(body);
    }
    if (signal) init.signal = signal;

    let response;
    try {
      response = await doFetch(fullUrl, init);
    } catch (error) {
      if (error?.name === 'AbortError') throw error;
      throw apiError(0, 'network_error', NETWORK_MESSAGE);
    }

    let data = null;
    try {
      const rawText = await response.text();
      if (rawText) data = JSON.parse(rawText);
    } catch {
      data = null;
    }
    return { response, data };
  }

  function tokenFetch(token, path, options = {}) {
    return fetchJson(`${baseUrl}${path}`, {
      ...options,
      headers: baseHeaders({ Authorization: `Bearer ${token}` }),
    });
  }

  async function refreshSession() {
    if (refreshPromise) return refreshPromise;
    const current = session;
    if (!current?.refresh_token) {
      clearStoredSession();
      throw apiError(401, 'session_expired', SESSION_EXPIRED_MESSAGE);
    }
    refreshPromise = (async () => {
      const { response, data } = await fetchJson(tokenUrl('refresh_token'), {
        method: 'POST',
        headers: baseHeaders(),
        body: { refresh_token: current.refresh_token },
      });
      if (!response.ok) {
        if (response.status === 400 || response.status === 401) {
          clearStoredSession();
          throw apiError(401, 'session_expired', SESSION_EXPIRED_MESSAGE);
        }
        throw authErrorInfo(response, data, 'refresh');
      }
      if (typeof data?.access_token !== 'string' || !data.access_token) {
        clearStoredSession();
        throw apiError(401, 'session_expired', SESSION_EXPIRED_MESSAGE);
      }
      const next = sessionFromToken(data, current);
      if (current.recovery) next.recovery = true;
      storeSession(next);
      return next;
    })();
    try {
      return await refreshPromise;
    } finally {
      refreshPromise = null;
    }
  }

  async function ensureFreshSession() {
    const current = session;
    if (!current) throw apiError(401, 'authentication_required', AUTH_REQUIRED_MESSAGE);
    const nowSeconds = Math.floor(now() / 1000);
    if (Number.isFinite(current.expires_at) && current.expires_at > 0 && nowSeconds >= current.expires_at - 30) {
      return refreshSession();
    }
    return current;
  }

  /**
   * Angemeldeter Aufruf gegen Supabase (Auth oder PostgREST).
   * Erneuert abgelaufene Tokens und versucht es bei einer 401 einmal mit
   * frischem Token; danach gilt die Sitzung als abgelaufen.
   */
  async function authedFetch(pathWithQuery, { method = 'GET', body, headers = {}, prefer, signal, authContext = '' } = {}) {
    let current = await ensureFreshSession();
    const fullUrl = `${baseUrl}${pathWithQuery}`;
    const run = (sess) =>
      fetchJson(fullUrl, {
        method,
        headers: baseHeaders({
          Authorization: `Bearer ${sess.access_token}`,
          ...(prefer ? { Prefer: prefer } : {}),
          ...headers,
        }),
        body,
        signal,
      });

    let result = await run(current);
    if (result.response.status === 401 && current.refresh_token) {
      current = await refreshSession();
      result = await run(current);
    }
    if (!result.response.ok) {
      if (result.response.status === 401) {
        clearStoredSession();
        throw apiError(401, 'session_expired', SESSION_EXPIRED_MESSAGE);
      }
      if (authContext) throw authErrorInfo(result.response, result.data, authContext);
      throw restError(result.response, result.data);
    }
    return result;
  }

  /* ---------------------------------------------------------- Auth-Endpunkte */

  async function authMe() {
    if (!session) return { user: null };
    try {
      const fresh = await ensureFreshSession();
      return {
        user: fresh.user,
        expiresAt: fresh.expires_at ? new Date(fresh.expires_at * 1000).toISOString() : null,
      };
    } catch (error) {
      if (Number(error?.status) === 401) return { user: null };
      throw error;
    }
  }

  async function register(body) {
    const fieldErrors = {};
    const [username, usernameError] = validateUsername(body.username);
    if (usernameError) fieldErrors.username = usernameError;
    const [email, emailError] = validateEmail(body.email);
    if (emailError) fieldErrors.email = emailError;
    const [password, passwordError] = validatePassword(body.password);
    if (passwordError) fieldErrors.password = passwordError;
    if (Object.keys(fieldErrors).length > 0) {
      throw apiError(422, 'validation_error', 'Bitte prüfe deine Eingaben.', { fieldErrors });
    }

    const { response, data } = await fetchJson(withRedirect(`${baseUrl}/auth/v1/signup`), {
      method: 'POST',
      headers: baseHeaders(),
      body: { email, password, data: { username } },
    });
    if (!response.ok) throw authErrorInfo(response, data, 'register');

    if (typeof data?.access_token === 'string' && data.access_token && data.user) {
      const next = sessionFromToken(data);
      if (!next.user) throw apiError(500, 'auth_error', 'Die Anfrage konnte nicht abgeschlossen werden. Bitte versuche es erneut.');
      storeSession(next);
      return {
        user: next.user,
        csrfToken: null,
        expiresAt: next.expires_at ? new Date(next.expires_at * 1000).toISOString() : null,
      };
    }

    // E-Mail-Bestätigung ist im Supabase-Projekt aktiv: Konto angelegt, aber noch keine Sitzung.
    return { user: null, confirmationRequired: true, email };
  }

  async function login(body) {
    const email = typeof body.email === 'string' ? body.email.trim().toLowerCase() : '';
    const password = typeof body.password === 'string' ? body.password : '';
    const fieldErrors = {};
    if (!email) fieldErrors.email = 'Bitte gib deine E-Mail-Adresse ein.';
    if (!password) fieldErrors.password = 'Bitte gib dein Passwort ein.';
    if (Object.keys(fieldErrors).length > 0) {
      throw apiError(422, 'validation_error', 'Bitte prüfe deine Eingaben.', { fieldErrors });
    }

    const { response, data } = await fetchJson(tokenUrl('password'), {
      method: 'POST',
      headers: baseHeaders(),
      body: { email, password },
    });
    if (!response.ok) throw authErrorInfo(response, data, 'login');

    const next = sessionFromToken(data);
    if (typeof data?.access_token !== 'string' || !next.user) {
      throw apiError(500, 'auth_error', 'Die Anmeldung konnte nicht abgeschlossen werden. Bitte versuche es erneut.');
    }
    clearPkceValue();
    storeSession(next);
    return { user: next.user, csrfToken: null };
  }

  function clearPkceValue() {
    savePkce(null);
  }

  async function logout() {
    const current = session;
    if (current?.access_token) {
      try {
        // Wie im lokalen Backend: Abmelden beendet nur die Sitzung auf diesem Gerät.
        await tokenFetch(current.access_token, '/auth/v1/logout?scope=local', { method: 'POST' });
      } catch {
        /* Lokal trotzdem abmelden – auch wenn der Server nicht erreichbar ist. */
      }
    }
    clearStoredSession();
    return { ok: true };
  }

  async function revokeSessions(accessToken, scope) {
    if (!accessToken) return;
    try {
      await tokenFetch(accessToken, `/auth/v1/logout?scope=${encodeURIComponent(scope)}`, { method: 'POST' });
    } catch {
      /* Serverseitiges Beenden anderer Sitzungen ist Best-Effort. */
    }
  }

  async function forgotPassword(body) {
    const [email, emailError] = validateEmail(body.email);
    if (emailError) {
      throw apiError(422, 'validation_error', 'Bitte prüfe deine Eingaben.', { fieldErrors: { email: emailError } });
    }

    const payload = { email };

    // PKCE bevorzugen (kein Token im URL-Fragment); ohne WebCrypto greift der Implicit-Flow.
    const pkce = await createPkcePair();
    if (pkce) {
      payload.code_challenge = pkce.challenge;
      payload.code_challenge_method = 's256';
      savePkce({ verifier: pkce.verifier, intent: 'recovery' });
    } else {
      clearPkceValue();
    }

    const { response, data } = await fetchJson(withRedirect(`${baseUrl}/auth/v1/recover`), {
      method: 'POST',
      headers: baseHeaders(),
      body: payload,
    });
    if (!response.ok) throw authErrorInfo(response, data, 'forgot');
    return { message: FORGOT_MESSAGE };
  }

  async function resetPassword(body) {
    const [password, passwordError] = validatePassword(body.password);
    if (passwordError) {
      throw apiError(422, 'validation_error', passwordError, { fieldErrors: { password: passwordError } });
    }
    if (!session) throw apiError(400, 'invalid_reset_token', INVALID_RESET_MESSAGE);

    try {
      await authedFetch('/auth/v1/user', {
        method: 'PUT',
        body: { password },
        authContext: 'recovery',
      });
    } catch (error) {
      if (Number(error?.status) === 401) throw apiError(400, 'invalid_reset_token', INVALID_RESET_MESSAGE);
      throw error;
    }

    // Aus Sicherheitsgründen alle Sitzungen beenden – auch die aktuelle Recovery-Sitzung.
    await revokeSessions(session?.access_token, 'global');
    clearStoredSession();
    clearPkceValue();
    return {
      message: 'Dein Passwort wurde geändert. Du kannst dich jetzt mit dem neuen Passwort anmelden.',
    };
  }

  async function changePassword(body) {
    const currentPassword = typeof body.currentPassword === 'string' ? body.currentPassword : '';
    const newPassword = typeof body.newPassword === 'string' ? body.newPassword : '';
    const fieldErrors = {};
    if (!currentPassword) fieldErrors.currentPassword = 'Bitte gib dein aktuelles Passwort ein.';
    const [, newPasswordError] = validatePassword(newPassword);
    if (newPasswordError) fieldErrors.newPassword = newPasswordError;
    if (Object.keys(fieldErrors).length > 0) {
      throw apiError(422, 'validation_error', Object.values(fieldErrors)[0], { fieldErrors });
    }
    if (newPassword === currentPassword) {
      const message = 'Das neue Passwort muss sich vom aktuellen Passwort unterscheiden.';
      throw apiError(422, 'validation_error', message, { fieldErrors: { newPassword: message } });
    }

    const current = await ensureFreshSession();
    const email = current.user?.email || '';
    if (!email) throw apiError(401, 'authentication_required', AUTH_REQUIRED_MESSAGE);

    // Re-Authentifizierung: Supabase verlangt das aktuelle Passwort nicht selbst.
    const reauth = await fetchJson(tokenUrl('password'), {
      method: 'POST',
      headers: baseHeaders(),
      body: { email, password: currentPassword },
    });
    if (!reauth.response.ok) {
      const code = String(reauth.data?.error_code || reauth.data?.code || reauth.data?.error || '').toLowerCase();
      const status = reauth.response.status;
      if (status === 429) throw authErrorInfo(reauth.response, reauth.data, 'change-password');
      if (code === 'invalid_grant' || code === 'invalid_credentials' || status === 400 || status === 401) {
        const message = 'Das aktuelle Passwort ist nicht korrekt.';
        throw apiError(422, 'validation_error', message, { fieldErrors: { currentPassword: message } });
      }
      throw authErrorInfo(reauth.response, reauth.data, 'change-password');
    }
    const reauthSession = sessionFromToken(reauth.data);
    if (!reauthSession.access_token) {
      throw apiError(500, 'auth_error', 'Das Passwort konnte nicht geändert werden. Bitte versuche es erneut.');
    }

    const update = await tokenFetch(reauthSession.access_token, '/auth/v1/user', {
      method: 'PUT',
      // `current_password` mitschicken, falls im Projekt "Require current password" aktiv ist.
      body: { password: newPassword, current_password: currentPassword },
    });
    if (!update.response.ok) {
      const code = String(update.data?.error_code || update.data?.code || '').toLowerCase();
      if (code === 'current_password_mismatch' || code === 'current_password_required') {
        const message = 'Das aktuelle Passwort ist nicht korrekt.';
        throw apiError(422, 'validation_error', message, { fieldErrors: { currentPassword: message } });
      }
      throw authErrorInfo(update.response, update.data, 'change-password');
    }

    const next = {
      ...reauthSession,
      user: mapUser(update.data) || reauthSession.user || current.user,
    };
    // Alle anderen Sitzungen beenden; die neue Sitzung dieses Geräts bleibt angemeldet.
    await revokeSessions(next.access_token, 'others');
    storeSession(next);
    return {
      message: 'Dein Passwort wurde geändert. Andere Geräte müssen sich neu anmelden.',
      user: next.user,
    };
  }

  async function updateAccount(body) {
    const [username, usernameError] = validateUsername(body.username);
    if (usernameError) {
      throw apiError(422, 'validation_error', usernameError, { fieldErrors: { username: usernameError } });
    }
    const { data } = await authedFetch('/auth/v1/user', {
      method: 'PUT',
      body: { data: { username } },
      authContext: 'account',
    });
    const updated = mapUser(data);
    if (!updated) {
      throw apiError(500, 'auth_error', 'Der Benutzername konnte nicht gespeichert werden. Bitte versuche es erneut.');
    }
    if (session) storeSession({ ...session, user: updated });
    return { user: updated, message: 'Dein Benutzername wurde geändert.' };
  }

  /* ------------------------------------------------ Recovery-/E-Mail-Links */

  function rewriteLocation(route) {
    if (typeof window === 'undefined') return;
    try {
      const location = window.location;
      const params = new URLSearchParams(location.search);
      for (const key of ['code', 'token_hash', 'type', 'error', 'error_code', 'error_description', 'next']) {
        params.delete(key);
      }
      const search = params.toString();
      window.history.replaceState(
        null,
        '',
        `${location.pathname}${search ? `?${search}` : ''}#${route}`,
      );
    } catch {
      window.location.hash = `#${route}`;
    }
  }

  /**
   * Verarbeitet die Rücksprung-URL nach Klick auf einen Supabase-E-Mail-Link
   * (Passwort zurücksetzen oder E-Mail-Bestätigung). Muss VOR dem Start des
   * Hash-Routers aufgerufen werden, weil Supabase Tokens/Fehler in Query oder
   * Fragment anhängt. Gibt `{ handled, recovery?, error? }` zurück.
   */
  async function handleAuthCallback() {
    if (typeof window === 'undefined') return { handled: false };
    const location = window.location;
    const query = new URLSearchParams(location.search || '');
    const hashRaw = String(location.hash || '').replace(/^#/, '');

    const queryError = query.get('error') || query.get('error_code');
    if (queryError) {
      clearRecoverySession();
      rewriteLocation(ROUTE_RESET_PASSWORD);
      return { handled: true, error: query.get('error_description') || queryError };
    }

    const code = query.get('code');
    if (code) {
      const pkce = loadPkce();
      clearPkceValue();
      try {
        const { response, data } = await fetchJson(tokenUrl('pkce'), {
          method: 'POST',
          headers: baseHeaders(),
          body: { auth_code: code, code_verifier: pkce?.verifier || '' },
        });
        if (!response.ok) throw authErrorInfo(response, data, 'recovery');
        const next = sessionFromToken(data);
        if (!next.access_token || !next.user) {
          throw apiError(400, 'invalid_reset_token', INVALID_RESET_MESSAGE);
        }
        const recovery = pkce?.intent === 'recovery';
        if (recovery) next.recovery = true;
        storeSession(next);
        rewriteLocation(recovery ? ROUTE_RESET_PASSWORD : ROUTE_LIBRARY);
        return { handled: true, recovery };
      } catch (error) {
        clearRecoverySession();
        rewriteLocation(ROUTE_RESET_PASSWORD);
        throw error;
      }
    }

    const tokenHash = query.get('token_hash');
    const queryType = query.get('type');
    if (tokenHash && (queryType === 'recovery' || queryType === 'signup' || queryType === 'email')) {
      try {
        const { response, data } = await fetchJson(`${baseUrl}/auth/v1/verify`, {
          method: 'POST',
          headers: baseHeaders(),
          body: { token_hash: tokenHash, type: queryType },
        });
        if (!response.ok) throw authErrorInfo(response, data, 'recovery');
        const next = sessionFromToken(data);
        if (!next.access_token || !next.user) {
          throw apiError(400, 'invalid_reset_token', INVALID_RESET_MESSAGE);
        }
        const recovery = queryType === 'recovery';
        if (recovery) next.recovery = true;
        storeSession(next);
        rewriteLocation(recovery ? ROUTE_RESET_PASSWORD : ROUTE_LIBRARY);
        return { handled: true, recovery };
      } catch (error) {
        clearRecoverySession();
        rewriteLocation(ROUTE_RESET_PASSWORD);
        throw error;
      }
    }

    // Implicit-Flow: Supabase hängt Tokens direkt an das URL-Fragment
    // (#access_token=…&refresh_token=…&type=recovery|signup|…).
    if (hashRaw && !hashRaw.startsWith('/') && hashRaw.includes('=')) {
      const fragment = new URLSearchParams(hashRaw);
      const fragError = fragment.get('error') || fragment.get('error_code');
      if (fragError) {
        clearRecoverySession();
        rewriteLocation(ROUTE_RESET_PASSWORD);
        return { handled: true, error: fragment.get('error_description') || fragError };
      }
      const accessToken = fragment.get('access_token');
      if (accessToken) {
        try {
          const { response, data } = await fetchJson(`${baseUrl}/auth/v1/user`, {
            method: 'GET',
            headers: baseHeaders({ Authorization: `Bearer ${accessToken}` }),
          });
          if (!response.ok) throw authErrorInfo(response, data, 'recovery');
          const user = mapUser(data);
          if (!user) throw apiError(400, 'invalid_reset_token', INVALID_RESET_MESSAGE);
          const expiresIn = Number(fragment.get('expires_in'));
          const expiresAt = Number(fragment.get('expires_at'));
          const next = {
            access_token: accessToken,
            refresh_token: fragment.get('refresh_token') || '',
            expires_at:
              Number.isFinite(expiresAt) && expiresAt > 0
                ? expiresAt
                : Math.floor(now() / 1000) + (Number.isFinite(expiresIn) && expiresIn > 0 ? expiresIn : 3600),
            user,
          };
          const recovery = fragment.get('type') === 'recovery';
          if (recovery) next.recovery = true;
          storeSession(next);
          rewriteLocation(recovery ? ROUTE_RESET_PASSWORD : ROUTE_LIBRARY);
          return { handled: true, recovery };
        } catch (error) {
          clearRecoverySession();
          rewriteLocation(ROUTE_RESET_PASSWORD);
          throw error;
        }
      }
    }

    return { handled: false };
  }

  /* ------------------------------------------------------ Sammlung/Wunschliste */

  function validateProductId(value, { requireCatalog = true } = {}) {
    const productId = typeof value === 'string' ? value.trim() : '';
    if (!PRODUCT_ID_RE.test(productId)) {
      throw apiError(422, 'validation_error', 'Bitte prüfe deine Eingaben.', {
        fieldErrors: { productId: 'Ungültige Produkt-ID.' },
      });
    }
    if (requireCatalog && knownProductIds && !knownProductIds.has(productId)) {
      throw apiError(422, 'invalid_product', 'Dieses Produkt ist nicht im aktuellen Katalog enthalten.', {
        fieldErrors: { productId: 'Dieses Produkt ist nicht im aktuellen Katalog enthalten.' },
      });
    }
    return productId;
  }

  function restPath(table, queryString = '') {
    return `/rest/v1/${table}${queryString ? `?${queryString}` : ''}`;
  }

  async function listItems(table, userId) {
    const uid = encodeURIComponent(userId);
    const { data } = await authedFetch(
      restPath(table, `select=product_id,added_at&user_id=eq.${uid}&order=added_at.desc,product_id.asc`),
    );
    const rows = Array.isArray(data) ? data : [];
    const items = rows
      .filter((row) => row && typeof row.product_id === 'string')
      .map((row) => ({ productId: row.product_id, addedAt: row.added_at }));
    return { items, count: items.length, updatedAt: items[0]?.addedAt || null };
  }

  async function countItems(table, userId) {
    const uid = encodeURIComponent(userId);
    const { data, response } = await authedFetch(restPath(table, `select=product_id&user_id=eq.${uid}&limit=1`), {
      headers: { Prefer: 'count=exact' },
    });
    const range = response.headers?.get?.('content-range') || '';
    const total = Number(range.split('/')[1]);
    if (range.includes('/') && Number.isFinite(total)) return total;
    // Fallback ohne Content-Range (z. B. bei exotischen Proxys): IDs zählen.
    const all = await authedFetch(restPath(table, `select=product_id&user_id=eq.${uid}`));
    return Array.isArray(all.data) ? all.data.length : Array.isArray(data) ? data.length : 0;
  }

  async function addItem(table, userId, body) {
    const productId = validateProductId(body?.productId, { requireCatalog: true });
    const wantedAddedAt = normalizeAddedAt(body?.addedAt);
    const { data } = await authedFetch(restPath(table, 'on_conflict=user_id,product_id'), {
      method: 'POST',
      body: { user_id: userId, product_id: productId, added_at: wantedAddedAt },
      prefer: 'resolution=ignore-duplicates,return=representation',
    });
    const rows = Array.isArray(data) ? data : [];
    const created = rows.length > 0;
    let item;
    if (created) {
      item = { productId, addedAt: rows[0]?.added_at || wantedAddedAt };
    } else {
      // Bereits vorhanden: das bestehende added_at beibehalten (wie im lokalen Backend).
      const uid = encodeURIComponent(userId);
      const { data: existing } = await authedFetch(
        restPath(table, `select=product_id,added_at&user_id=eq.${uid}&product_id=eq.${encodeURIComponent(productId)}&limit=1`),
      );
      const row = Array.isArray(existing) ? existing[0] : null;
      item = row ? { productId, addedAt: row.added_at || wantedAddedAt } : { productId, addedAt: wantedAddedAt };
    }
    const count = await countItems(table, userId);
    return { item, created, count };
  }

  async function removeItem(table, userId, productIdRaw) {
    const productId = validateProductId(productIdRaw, { requireCatalog: false });
    const uid = encodeURIComponent(userId);
    const { data } = await authedFetch(
      restPath(table, `user_id=eq.${uid}&product_id=eq.${encodeURIComponent(productId)}`),
      { method: 'DELETE', prefer: 'return=representation' },
    );
    const rows = Array.isArray(data) ? data : [];
    const removed = rows.length > 0;
    const item = removed ? { productId, addedAt: rows[0]?.added_at || null } : null;
    const count = await countItems(table, userId);
    return { removed, item, count };
  }

  async function importItems(userId, body) {
    const table = 'collection_items';
    const entries = body?.items;
    if (!Array.isArray(entries)) {
      throw apiError(422, 'validation_error', 'Bitte prüfe deine Eingaben.', { fieldErrors: { items: 'Ungültige Liste.' } });
    }
    if (entries.length > MAX_IMPORT_ITEMS) {
      throw apiError(
        422,
        'validation_error',
        `Es können höchstens ${MAX_IMPORT_ITEMS} Einträge auf einmal übernommen werden.`,
        { fieldErrors: { items: 'Zu viele Einträge.' } },
      );
    }

    const prepared = new Map();
    let skipped = 0;
    for (const entry of entries) {
      if (!entry || typeof entry !== 'object') {
        skipped += 1;
        continue;
      }
      const productId = typeof entry.productId === 'string' ? entry.productId.trim() : '';
      if (!PRODUCT_ID_RE.test(productId) || prepared.has(productId)) {
        skipped += 1;
        continue;
      }
      prepared.set(productId, normalizeAddedAt(entry.addedAt));
    }

    if (prepared.size === 0) {
      return { imported: 0, skipped, count: await countItems(table, userId) };
    }

    const rows = Array.from(prepared, ([productId, addedAt]) => ({
      user_id: userId,
      product_id: productId,
      added_at: addedAt,
    }));
    const { data } = await authedFetch(restPath(table, 'on_conflict=user_id,product_id'), {
      method: 'POST',
      body: rows,
      prefer: 'resolution=ignore-duplicates,return=representation',
    });
    const inserted = Array.isArray(data) ? Math.min(data.length, rows.length) : 0;
    skipped += rows.length - inserted;
    const count = await countItems(table, userId);
    return { imported: inserted, skipped, count };
  }

  /* --------------------------------------------------- request(path, opts) */

  async function request(path, options = {}) {
    const method = String(options.method || 'GET').toUpperCase();
    const raw = String(path || '');
    const queryIndex = raw.indexOf('?');
    const rawPath = queryIndex >= 0 ? raw.slice(0, queryIndex) : raw;
    const cleanPath = rawPath.replace(/\/+$/, '') || '/';
    const body = options.body && typeof options.body === 'object' ? options.body : {};

    // --- Konto / Session
    if (cleanPath === '/auth/me' && method === 'GET') return authMe();
    if (cleanPath === '/auth/register' && method === 'POST') return register(body);
    if (cleanPath === '/auth/login' && method === 'POST') return login(body);
    if (cleanPath === '/auth/logout' && method === 'POST') return logout();
    if (cleanPath === '/auth/forgot-password' && method === 'POST') return forgotPassword(body);
    if (cleanPath === '/auth/reset-password' && method === 'POST') return resetPassword(body);
    if (cleanPath === '/auth/change-password' && method === 'POST') return changePassword(body);
    if (cleanPath === '/account' && method === 'PATCH') return updateAccount(body);

    // --- Sammlung / Wunschliste
    const listMatch = cleanPath.match(/^\/(collection|wishlist)(\/.*)?$/);
    if (listMatch) {
      const endpoint = listMatch[1];
      const sub = listMatch[2] || '';
      const table = endpoint === 'collection' ? 'collection_items' : 'wishlist_items';

      if (sub === '' && method === 'GET') {
        const current = await ensureFreshSession();
        return listItems(table, current.user.id);
      }
      if (sub === '/items' && method === 'POST') {
        const current = await ensureFreshSession();
        return addItem(table, current.user.id, body);
      }
      const itemMatch = sub.match(/^\/items\/([^/]+)$/);
      if (itemMatch && method === 'DELETE') {
        const current = await ensureFreshSession();
        let productId;
        try {
          productId = decodeURIComponent(itemMatch[1]);
        } catch {
          productId = itemMatch[1];
        }
        return removeItem(table, current.user.id, productId);
      }
      if (endpoint === 'collection' && sub === '/import' && method === 'POST') {
        const current = await ensureFreshSession();
        return importItems(current.user.id, body);
      }
    }

    throw apiError(404, 'not_found', 'Diese API-Adresse existiert nicht.');
  }

  /* ------------------------------------------------------ Tab-übergreifende Session */

  if (typeof window !== 'undefined' && typeof window.addEventListener === 'function') {
    window.addEventListener('storage', (event) => {
      if (event.key !== storageKey && event.key !== null) return;
      const previous = session;
      const next = readStoredSession();
      session = next;
      if (previous?.access_token === next?.access_token && previous?.user?.username === next?.user?.username) return;
      if (typeof externalSessionListener === 'function') {
        try {
          externalSessionListener(next);
        } catch (error) {
          console.error('Supabase-Sitzungswechsel konnte nicht verarbeitet werden:', error);
        }
      }
    });
  }

  return {
    kind: 'supabase',
    request,
    setCsrfToken() {},
    getCsrfToken() {
      return null;
    },
    setKnownProductIds(ids) {
      knownProductIds = ids instanceof Set ? ids : new Set(ids || []);
    },
    setExternalSessionListener(listener) {
      externalSessionListener = typeof listener === 'function' ? listener : null;
    },
    /** Liefert die Supabase-Session (oder null) für Tab-Sync/Diagnose. */
    getSession() {
      return session ? { ...session } : null;
    },
    /** True, wenn die aktuelle Sitzung aus einem Passwort-Reset-Link stammt. */
    isRecoveryActive() {
      return session?.recovery === true;
    },
    /** Verwirft eine Recovery-Sitzung (z. B. wenn der Nutzer zur Anmeldung zurückkehrt). */
    async cancelRecovery() {
      await logout();
    },
    handleAuthCallback,
  };
}
