const integerFormatter = new Intl.NumberFormat('de-DE');
const percentFormatter = new Intl.NumberFormat('de-DE', { maximumFractionDigits: 1 });

export function formatNumber(value) {
  const numeric = Number(value);
  return integerFormatter.format(Number.isFinite(numeric) ? numeric : 0);
}

/** Fortschritt in Prozent, mit einer Nachkommastelle fuer kleine Fortschritte (1 von 716 = 0,1 %). */
export function getProgressPercent(owned, total) {
  const ownedCount = Number(owned) || 0;
  const totalCount = Number(total) || 0;
  if (totalCount <= 0 || ownedCount <= 0) return 0;
  if (ownedCount >= totalCount) return 100;
  return Math.round((ownedCount / totalCount) * 1000) / 10;
}

export function formatPercent(value) {
  return `${percentFormatter.format(Number(value) || 0)} %`;
}

export function formatDateLong(isoDate) {
  const date = new Date(isoDate);
  if (Number.isNaN(date.getTime())) return '';
  return new Intl.DateTimeFormat('de-DE', { day: 'numeric', month: 'long', year: 'numeric' }).format(date);
}

export function formatDateShort(isoDate) {
  const date = new Date(isoDate);
  if (Number.isNaN(date.getTime())) return '';
  return new Intl.DateTimeFormat('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric' }).format(date);
}
