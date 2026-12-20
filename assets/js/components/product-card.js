import { escapeHtml } from '../utils/dom.js';
import { icon } from './icons.js';
import {
  renderBadges,
  renderColorInfo,
  renderOwnButton,
  renderProductImage,
  renderWishButton,
  renderWishlistRemoveButton,
} from './controls.js';

const CARD_SIZES = '(max-width: 599px) 46vw, (max-width: 899px) 29vw, (max-width: 1199px) 30vw, 300px';
const LIST_SIZES = '96px';

/**
 * Produktkarte im Raster. Wird von "Alle Produkte", "Meine Bibliothek" und der
 * Startseiten-Vorschau gleichermassen verwendet.
 */
export function renderProductCard(
  product,
  { owned = false, wishlisted = false, catalog, index = 0, showWishlistRemove = false },
) {
  const safeId = escapeHtml(product.id);
  const safeName = escapeHtml(product.name);
  const categoryLabel = escapeHtml(catalog.getCategoryLabel(product.category));
  const colorInfo = renderColorInfo(product, catalog);
  const badges = renderBadges(product);
  const stagger = Math.min(index, 11);

  return `<article class="product-card collection-item${owned ? ' is-owned' : ''}${wishlisted ? ' is-wishlisted' : ''}" data-product-card data-product-id="${safeId}" style="--stagger:${stagger}">
    <div class="product-card__media media--${escapeHtml(product.category)}">
      <button class="product-card__image-button" type="button" data-action="open-product" data-product-id="${safeId}" aria-label="Produktdetails ansehen: ${safeName}">
        ${renderProductImage(product, { width: 640, sizes: CARD_SIZES })}
      </button>
      ${badges ? `<div class="badges product-card__badges">${badges}</div>` : ''}
      ${renderWishButton(product, wishlisted, { variant: 'card' })}
    </div>
    <div class="product-card__body">
      <div class="product-card__meta">
        <span class="product-card__category">${categoryLabel}</span>
        <span class="product-card__colors"><span class="color-dots" aria-hidden="true">${colorInfo.dots}</span><span>${escapeHtml(colorInfo.text)}</span></span>
      </div>
      <h3 class="product-card__title">
        <button class="product-card__title-button" type="button" data-action="open-product" data-product-id="${safeId}" title="${safeName}">${safeName}</button>
      </h3>
      ${renderOwnButton(product, owned)}
      ${showWishlistRemove ? renderWishlistRemoveButton(product) : ''}
    </div>
  </article>`;
}

/** Kompakte Zeile fuer die Listenansicht (Bibliothek und optional Alle Produkte). */
export function renderProductListItem(
  product,
  { owned = false, wishlisted = false, catalog, index = 0, addedAt = null, showWishlistRemove = false },
) {
  const safeId = escapeHtml(product.id);
  const safeName = escapeHtml(product.name);
  const categoryLabel = escapeHtml(catalog.getCategoryLabel(product.category));
  const colorInfo = renderColorInfo(product, catalog);
  const badges = renderBadges(product);
  const stagger = Math.min(index, 11);

  return `<article class="product-list-item collection-item${owned ? ' is-owned' : ''}${wishlisted ? ' is-wishlisted' : ''}" data-product-card data-product-id="${safeId}" style="--stagger:${stagger}">
    <button class="product-list-item__media media--${escapeHtml(product.category)}" type="button" data-action="open-product" data-product-id="${safeId}" aria-label="Produktdetails ansehen: ${safeName}">
      ${renderProductImage(product, { width: 240, widths: [160, 240, 320, 480], sizes: LIST_SIZES })}
    </button>
    <div class="product-list-item__info">
      <div class="product-list-item__topline">
        <span class="product-list-item__category">${categoryLabel}</span>
        ${badges ? `<span class="product-list-item__badges badges">${badges}</span>` : ''}
      </div>
      <h3 class="product-list-item__title">
        <button class="product-list-item__title-button" type="button" data-action="open-product" data-product-id="${safeId}" title="${safeName}">${safeName}</button>
      </h3>
      <div class="product-list-item__colors">
        <span class="color-dots" aria-hidden="true">${colorInfo.dots}</span>
        <span>${escapeHtml(colorInfo.text)}</span>
      </div>
    </div>
    <div class="product-list-item__action">
      ${showWishlistRemove ? renderWishlistRemoveButton(product) : renderWishButton(product, wishlisted)}
      ${renderOwnButton(product, owned)}
    </div>
  </article>`;
}

/** Einheitlicher Einstiegspunkt fuer Raster- und Listenansicht. */
export function renderCollectionItem(product, options) {
  return options?.layout === 'list' ? renderProductListItem(product, options) : renderProductCard(product, options);
}

/** Kleine Vorschauzeile fuer Toast/Home etc. (nicht fuer Sammlungsaktionen noetig). */
export function renderMiniProduct(product, catalog) {
  const colorInfo = renderColorInfo(product, catalog);
  return `<span class="mini-product">
    <span class="mini-product__media media--${escapeHtml(product.category)}">${renderProductImage(product, { width: 160, widths: [120, 160, 240], sizes: '56px' })}</span>
    <span class="mini-product__text">
      <span class="mini-product__name">${escapeHtml(product.name)}</span>
      <span class="mini-product__meta">${escapeHtml(colorInfo.text)}</span>
    </span>
    ${icon('arrowRight', 'mini-product__arrow')}
  </span>`;
}
