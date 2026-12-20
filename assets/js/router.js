import { ROUTES } from './config.js';

/**
 * Sehr schlanker Hash-Router. Hash-Routing funktioniert auf jedem statischen
 * Webspace und sogar dann, wenn die Seite in einem Unterordner ausgeliefert wird.
 */
const ROUTE_NAMES = new Map([
  [ROUTES.home, 'home'],
  [ROUTES.products, 'products'],
  [ROUTES.library, 'library'],
  [ROUTES.wishlist, 'wishlist'],
  [ROUTES.login, 'login'],
  [ROUTES.register, 'register'],
  [ROUTES.forgotPassword, 'forgotPassword'],
  [ROUTES.resetPassword, 'resetPassword'],
  [ROUTES.account, 'account'],
]);

export function parseRoute(hash = window.location.hash) {
  let raw = String(hash || '').replace(/^#/, '');
  if (!raw.startsWith('/')) raw = `/${raw}`;

  let path = raw;
  let queryString = '';
  const queryIndex = raw.indexOf('?');
  if (queryIndex >= 0) {
    path = raw.slice(0, queryIndex);
    queryString = raw.slice(queryIndex + 1);
  }
  path = path.replace(/\/+$/, '') || '/';

  return {
    name: ROUTE_NAMES.get(path) || 'notFound',
    path,
    query: new URLSearchParams(queryString),
  };
}

export function buildHash(path = ROUTES.home, query = null) {
  let target = path.startsWith('/') ? path : `/${path}`;
  if (query) {
    const params = query instanceof URLSearchParams ? query : new URLSearchParams(query);
    const serialized = params.toString();
    if (serialized) target += `?${serialized}`;
  }
  return `#${target}`;
}

export function navigate(path, { replace = false } = {}) {
  const target = buildHash(path);
  if (replace) {
    if (window.location.hash !== target) {
      window.history.replaceState(null, '', target);
      // Router ueber die programmatische Weiterleitung informieren (z. B. Login-Umleitung).
      window.dispatchEvent(new HashChangeEvent('hashchange'));
    }
    return;
  }
  if (window.location.hash === target) {
    window.dispatchEvent(new HashChangeEvent('hashchange'));
  } else {
    window.location.hash = target;
  }
}

export function createRouter({ onRoute }) {
  const handleChange = () => {
    onRoute(parseRoute(window.location.hash));
  };

  return {
    start() {
      if (!window.location.hash || window.location.hash === '#') {
        window.history.replaceState(null, '', '#/');
      } else if (!window.location.hash.startsWith('#/')) {
        // z. B. "#produkte" oder ein alter Anker -> auf saubere Route normalisieren
        const parsed = parseRoute(window.location.hash);
        if (parsed.name !== 'notFound') {
          window.history.replaceState(null, '', buildHash(parsed.path, parsed.query));
        }
      }
      window.addEventListener('hashchange', handleChange);
      handleChange();
    },
    stop() {
      window.removeEventListener('hashchange', handleChange);
    },
  };
}
