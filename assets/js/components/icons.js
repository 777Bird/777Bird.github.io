/** Inline-SVG-Icons: scharf auf allen Displays, faerbbar per currentColor, keine Icon-Bibliothek noetig. */

const PATHS = {
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.6-3.6"/>',
  chevronDown: '<path d="m6 9 6 6 6-6"/>',
  arrowRight: '<path d="M4 12h15"/><path d="m13 6 6 6-6 6"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  check: '<path d="m5 12.5 4.2 4.2L19 6.8"/>',
  close: '<path d="m6 6 12 12M18 6 6 18"/>',
  home: '<path d="M3.5 10.8 12 3.8l8.5 7"/><path d="M5.5 9.5V20h13V9.5"/><path d="M9.8 20v-5.6h4.4V20"/>',
  grid: '<rect x="4" y="4" width="6.5" height="6.5" rx="1.6"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="1.6"/><rect x="4" y="13.5" width="6.5" height="6.5" rx="1.6"/><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1.6"/>',
  list: '<path d="M9 6.5h11M9 12h11M9 17.5h11"/><circle cx="4.5" cy="6.5" r="1.1" fill="currentColor" stroke="none"/><circle cx="4.5" cy="12" r="1.1" fill="currentColor" stroke="none"/><circle cx="4.5" cy="17.5" r="1.1" fill="currentColor" stroke="none"/>',
  library: '<path d="M5 4.5h11.5A2.5 2.5 0 0 1 19 7v12.5H7.5A2.5 2.5 0 0 1 5 17V4.5Z"/><path d="M5 17a2.5 2.5 0 0 1 2.5-2.5H19"/><path d="M9 8.3h6"/>',
  sparkles: '<path d="M12 3.5c.55 4.3 2.2 5.95 6.5 6.5-4.3.55-5.95 2.2-6.5 6.5-.55-4.3-2.2-5.95-6.5-6.5 4.3-.55 5.95-2.2 6.5-6.5Z"/><path d="M18.2 15.4c.25 1.9 1 2.65 2.9 2.9-1.9.25-2.65 1-2.9 2.9-.25-1.9-1-2.65-2.9-2.9 1.9-.25 2.65-1 2.9-2.9Z"/>',
  refresh: '<path d="M20 11a8 8 0 0 0-14.3-4.4L4 8.5"/><path d="M4 4.5v4h4"/><path d="M4 13a8 8 0 0 0 14.3 4.4L20 15.5"/><path d="M20 19.5v-4h-4"/>',
  external: '<path d="M13.5 5H19v5.5"/><path d="M19 5 10.5 13.5"/><path d="M9 6.5H6.5A1.5 1.5 0 0 0 5 8v9.5A1.5 1.5 0 0 0 6.5 19H16a1.5 1.5 0 0 0 1.5-1.5V15"/>',
  undo: '<path d="M9 8 5 12l4 4"/><path d="M5 12h9.5a4.5 4.5 0 0 1 0 9H12"/>',
  filter: '<path d="M4 6h16M7 12h10M10 18h4"/>',
  bookmark: '<path d="M6.5 4.5h11v15l-5.5-3.8-5.5 3.8v-15Z"/>',
  heart: '<path d="M12 19.5S4.5 15.1 4.5 9.6A4.1 4.1 0 0 1 12 7.2a4.1 4.1 0 0 1 7.5 2.4c0 5.5-7.5 9.9-7.5 9.9Z"/>',
  lock: '<rect x="5" y="10.5" width="14" height="9.5" rx="2.2"/><path d="M8.2 10.5V8a3.8 3.8 0 0 1 7.6 0v2.5"/>',
  info: '<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5.2"/><circle cx="12" cy="7.8" r="1" fill="currentColor" stroke="none"/>',
  image: '<rect x="3.5" y="4.5" width="17" height="15" rx="2.5"/><circle cx="9" cy="10" r="1.5"/><path d="m4.5 17 4.8-4.3 3.4 3 2.6-2.2 4.2 3.7"/>',
  trash: '<path d="M4.5 7h15M9 7V4.8h6V7M7 7l.8 12.2h8.4L17 7M10 10.8v5M14 10.8v5"/>',
  user: '<circle cx="12" cy="8.2" r="3.6"/><path d="M4.8 19.4c.6-3.6 3.4-5.6 7.2-5.6s6.6 2 7.2 5.6"/>',
  logout: '<path d="M10 4.5H7A2 2 0 0 0 5 6.5v11a2 2 0 0 0 2 2h3"/><path d="m15.5 8 4 4-4 4"/><path d="M19.5 12H9.5"/>',
  mail: '<rect x="3.5" y="5.5" width="17" height="13" rx="2.5"/><path d="m4.5 7.5 7.5 5.6 7.5-5.6"/>',
  eye: '<path d="M2.8 12S6.3 5.8 12 5.8 21.2 12 21.2 12 17.7 18.2 12 18.2 2.8 12 2.8 12Z"/><circle cx="12" cy="12" r="2.8"/>',
  eyeOff: '<path d="M4 4.5 20 20"/><path d="M9.6 6.2A9.6 9.6 0 0 1 12 5.8c5.7 0 9.2 6.2 9.2 6.2a15 15 0 0 1-3.3 4"/><path d="M14.3 17.8A9.6 9.6 0 0 1 12 18.2C6.3 18.2 2.8 12 2.8 12a15.2 15.2 0 0 1 3.3-4"/><path d="M10 10a2.8 2.8 0 0 0 4 4"/>',
  key: '<circle cx="8" cy="15.5" r="3.5"/><path d="m10.6 13 8-8"/><path d="m15.8 7.8 2.4 2.4"/><path d="m13 10.6 1.8 1.8"/>',
  settings: '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>',
  shield: '<path d="M12 3.5 19 6v5.5c0 4.3-2.9 7.5-7 8.9-4.1-1.4-7-4.6-7-8.9V6l7-2.5Z"/><path d="m9 12 2.2 2.2L15.2 10"/>',
};

export function icon(name, className = '') {
  const body = PATHS[name] || PATHS.sparkles;
  const classes = `icon${className ? ` ${className}` : ''}`;
  return `<svg class="${classes}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">${body}</svg>`;
}

/** Eigenstaendige Wortbildmarke: zwei ineinandergreifende Haarringe als Symbol fuer die Sammlung. */
export function brandMark(className = '') {
  return `<svg class="brand-mark${className ? ` ${className}` : ''}" viewBox="0 0 40 40" fill="none" aria-hidden="true" focusable="false">
    <rect width="40" height="40" rx="13" fill="currentColor"/>
    <g stroke="#F8F5EF" stroke-width="2.7">
      <circle cx="16.2" cy="20" r="7.4"/>
      <circle cx="23.8" cy="20" r="7.4"/>
    </g>
  </svg>`;
}

/** Dekorative Ringe fuer Empty-States und Illustrationen. */
export function ringIllustration(className = '') {
  return `<svg class="${className}" viewBox="0 0 220 170" fill="none" aria-hidden="true" focusable="false">
    <circle cx="110" cy="86" r="74" fill="#F3E3D8" fill-opacity=".75"/>
    <circle cx="82" cy="88" r="42" stroke="#164D52" stroke-width="9" stroke-opacity=".9"/>
    <circle cx="126" cy="80" r="42" stroke="#7D9DBE" stroke-width="9" stroke-opacity=".92"/>
    <circle cx="154" cy="52" r="13" fill="#F5E8C8"/>
    <path d="M42 46c.4 3.2 1.7 4.5 4.9 4.9-3.2.4-4.5 1.7-4.9 4.9-.4-3.2-1.7-4.5-4.9-4.9 3.2-.4 4.5-1.7 4.9-4.9Z" fill="#164D52" fill-opacity=".55"/>
    <circle cx="181" cy="120" r="5" fill="#164D52" fill-opacity=".35"/>
  </svg>`;
}
