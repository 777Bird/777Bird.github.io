import { ROUTES } from '../config.js';

/**
 * Interne Weiterleitungsziele nach Login/Registrierung absichern.
 * Nur Hash-Pfade innerhalb der App sind erlaubt (kein Open Redirect).
 */
const AUTH_PATHS = new Set([
  ROUTES.login,
  ROUTES.register,
  ROUTES.forgotPassword,
  ROUTES.resetPassword,
]);

export function sanitizeReturnPath(value, fallback = ROUTES.library) {
  let target = typeof value === 'string' ? value.trim() : '';
  if (!target || !target.startsWith('/') || target.startsWith('//')) return fallback;
  if (target.includes('://') || /[\u0000-\u001f\u007f]/.test(target)) return fallback;
  const pathOnly = target.split('?', 1)[0].split('#', 1)[0].replace(/\/+$/, '') || '/';
  if (AUTH_PATHS.has(pathOnly)) return fallback;
  return target;
}

/** Aktueller App-Pfad inkl. Query, z. B. "/produkte?suche=slim". */
export function currentReturnPath(fallback = ROUTES.library) {
  let raw = String(window.location.hash || '#/').replace(/^#/, '');
  if (!raw.startsWith('/')) raw = `/${raw}`;
  return sanitizeReturnPath(raw, fallback);
}
