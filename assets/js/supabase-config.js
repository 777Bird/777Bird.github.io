/**
 * Öffentliche Supabase-Konfiguration für den reinen Browser-Betrieb
 * (z. B. GitHub Pages).
 *
 * Hier dürfen NUR die Projekt-URL und der Publishable Key stehen:
 *   - Projekt-URL:      https://<project-ref>.supabase.co
 *   - Publishable Key:  sb_publishable_…  (oder ein alter „anon“-JWT)
 *
 * Beide Werte sind öffentlich und landen zwangsläufig im Browser. Der
 * Schutz der Daten kommt aus der Row Level Security (siehe supabase/schema.sql).
 *
 * NIEMALS hier eintragen:
 *   - Secret Key (sb_secret_…) oder service_role-JWT
 *   - Datenbankpasswort, SMTP-Zugangsdaten oder andere Geheimnisse
 *
 * Solange die Platzhalter stehen, läuft die App automatisch im lokalen Modus
 * gegen das Python-Backend unter /api (Entwicklung und Tests).
 */

export const SUPABASE_URL = 'https://DEIN-PROJEKT.supabase.co';
export const SUPABASE_PUBLISHABLE_KEY = 'DEIN_PUBLISHABLE_KEY';

const PLACEHOLDER_RE = /DEIN|YOUR|EXAMPLE|BEISPIEL|PLATZHALTER|CHANGEME|INSERT|XXXX/i;
const PUBLISHABLE_PREFIX = 'sb_publishable_';
const SECRET_PREFIX = 'sb_secret_';

/** Dekodiert die Nutzlast (Payload) eines JWT, ohne Signaturprüfung. */
export function decodeJwtPayload(token) {
  const input = String(token || '').trim();
  const parts = input.split('.');
  if (parts.length !== 3 || !parts[1]) return null;
  try {
    const base64 = parts[1].replace(/-/g, '+').replace(/_/g, '/');
    const padded = base64 + '='.repeat((4 - (base64.length % 4)) % 4);
    const binary = atob(padded);
    const bytes = Uint8Array.from(binary, (char) => char.charCodeAt(0));
    return JSON.parse(new TextDecoder().decode(bytes));
  } catch {
    return null;
  }
}

/**
 * Ordnet einen Supabase-Schlüssel grob ein:
 *   'publishable'  – darf in den Browser (sb_publishable_… oder anon-JWT)
 *   'secret'       – darf NUR ins Backend (sb_secret_… oder service_role-JWT)
 *   'invalid'      – unbekanntes Format
 */
export function classifySupabaseKey(key) {
  const value = String(key || '').trim();
  if (!value) return 'invalid';
  if (value.startsWith(SECRET_PREFIX)) return 'secret';
  if (value.startsWith(PUBLISHABLE_PREFIX)) {
    return value.length > PUBLISHABLE_PREFIX.length + 8 ? 'publishable' : 'invalid';
  }
  if (value.includes('.')) {
    const payload = decodeJwtPayload(value);
    if (!payload || typeof payload !== 'object') return 'invalid';
    if (payload.role === 'anon') return 'publishable';
    if (payload.role === 'service_role') return 'secret';
    return 'invalid';
  }
  return 'invalid';
}

function localResult(problem = '', message = '') {
  return { mode: 'local', url: '', publishableKey: '', problem, message };
}

/**
 * Entscheidet, ob die App im Supabase-Browser-Modus oder im lokalen API-Modus läuft.
 * Lehnt Secret Keys, Platzhalter und ungültige Werte bewusst ab.
 */
export function resolveSupabaseBrowserConfig({
  url = SUPABASE_URL,
  publishableKey = SUPABASE_PUBLISHABLE_KEY,
} = {}) {
  const rawUrl = typeof url === 'string' ? url.trim() : '';
  const rawKey = typeof publishableKey === 'string' ? publishableKey.trim() : '';

  const urlIsPlaceholder = !rawUrl || PLACEHOLDER_RE.test(rawUrl);
  const keyIsPlaceholder = !rawKey || PLACEHOLDER_RE.test(rawKey);
  const keyKind = classifySupabaseKey(rawKey);

  // Ein Secret Key wird immer ausdrücklich abgelehnt – auch wenn die URL noch ein Platzhalter ist.
  if (keyKind === 'secret') {
    return localResult(
      'secret_key',
      'Im Browser darf niemals ein Supabase Secret-Key oder service_role-Key verwendet werden. Bitte den Publishable Key (sb_publishable_…) eintragen und den Secret-Key rotieren.',
    );
  }

  if (urlIsPlaceholder && keyIsPlaceholder) return localResult();
  if (urlIsPlaceholder || keyIsPlaceholder) {
    return localResult(
      'incomplete',
      'Supabase ist nur teilweise konfiguriert. Bitte Projekt-URL und Publishable Key gemeinsam in assets/js/supabase-config.js eintragen.',
    );
  }

  let parsed;
  try {
    parsed = new URL(rawUrl);
  } catch {
    parsed = null;
  }
  const localHttp =
    parsed && parsed.protocol === 'http:' && ['localhost', '127.0.0.1', '[::1]'].includes(parsed.hostname);
  const originOnly = parsed && !parsed.username && !parsed.password && !parsed.search && !parsed.hash;
  const cleanPath = parsed ? parsed.pathname.replace(/\/+$/, '') : '';
  if (!parsed || !originOnly || cleanPath !== '' || (parsed.protocol !== 'https:' && !localHttp)) {
    return localResult(
      'invalid_url',
      'Die Supabase-URL muss die reine Projekt-Adresse sein, z. B. https://<project-ref>.supabase.co.',
    );
  }
  if (keyKind !== 'publishable') {
    return localResult(
      'invalid_key',
      'Der Supabase-Schlüssel sieht nicht nach einem Publishable Key (sb_publishable_…) aus.',
    );
  }

  return {
    mode: 'supabase',
    url: parsed.origin,
    publishableKey: rawKey,
    problem: '',
    message: '',
  };
}
