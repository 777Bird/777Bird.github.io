import { LAYOUT_OPTIONS, UI_STORAGE_KEY } from '../config.js';

/** Kleine, fehlertolerante UI-Praeferenzablage (z. B. Grid- oder Listenansicht). */
export function createPreferences(storage = getSafeStorage()) {
  const defaults = { layout: 'grid' };
  let state = { ...defaults };

  try {
    const raw = storage?.getItem(UI_STORAGE_KEY);
    const parsed = raw ? JSON.parse(raw) : null;
    if (parsed && typeof parsed === 'object') {
      state = {
        ...defaults,
        layout: LAYOUT_OPTIONS.includes(parsed.layout) ? parsed.layout : defaults.layout,
      };
    }
  } catch {
    state = { ...defaults };
  }

  return {
    get(key) {
      return state[key] ?? defaults[key];
    },
    set(key, value) {
      if (key === 'layout' && !LAYOUT_OPTIONS.includes(value)) return;
      state = { ...state, [key]: value };
      try {
        storage?.setItem(UI_STORAGE_KEY, JSON.stringify(state));
      } catch {
        /* Praeferenzen sind Komfort – ein Speicherfehler darf die App nicht stoeren. */
      }
    },
  };
}

function getSafeStorage() {
  try {
    return typeof window !== 'undefined' ? window.localStorage : null;
  } catch {
    return null;
  }
}
