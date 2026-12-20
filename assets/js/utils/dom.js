/** Kleine DOM- und Text-Helfer (bewusst ohne Framework, damit die App schnell und schlank bleibt). */

export function escapeHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;');
}

export function qs(selector, root = document) {
  return root.querySelector(selector);
}

export function qsa(selector, root = document) {
  return Array.from(root.querySelectorAll(selector));
}

export function debounce(callback, wait = 120) {
  let timer = null;
  const debounced = (...args) => {
    window.clearTimeout(timer);
    timer = window.setTimeout(() => {
      timer = null;
      callback(...args);
    }, wait);
  };
  debounced.cancel = () => {
    window.clearTimeout(timer);
    timer = null;
  };
  debounced.flush = (...args) => {
    window.clearTimeout(timer);
    timer = null;
    callback(...args);
  };
  return debounced;
}

export function wait(ms) {
  return new Promise((resolve) => window.setTimeout(resolve, ms));
}

export function prefersReducedMotion() {
  return typeof window.matchMedia === 'function' && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

/** Lowercase, ohne Akzente – fuer eine tolerante Produktsuche (z. B. "grun" findet "Grün"). */
export function normalizeSearch(value) {
  return String(value ?? '')
    .toLowerCase()
    .replace(/ß/g, 'ss')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/\s+/g, ' ')
    .trim();
}

export function productCountLabel(count) {
  return `${new Intl.NumberFormat('de-DE').format(count)} ${count === 1 ? 'Produkt' : 'Produkte'}`;
}
