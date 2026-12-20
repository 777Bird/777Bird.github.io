import { escapeHtml } from '../utils/dom.js';
import { formatDateLong } from '../utils/format.js';
import { icon } from './icons.js';
import {
  imageSrcSet,
  imageUrl,
  renderBadges,
  renderColorInfo,
  renderOwnButton,
  renderProductImage,
  renderWishButton,
  setOwnButtonState,
  setWishButtonState,
} from './controls.js';

/**
 * Produktdetail-Dialog auf Basis von <dialog> (Fokusfalle, ESC und Backdrop inklusive).
 * Zeigt ausschliesslich Produktinformationen und die Besitz-Markierung – keine Preise,
 * keine Warenkorbfunktion.
 */
export class ProductModal {
  constructor({ dialog, catalog, store, wishlistStore = null }) {
    this.dialog = dialog;
    this.catalog = catalog;
    this.store = store;
    this.wishlistStore = wishlistStore;
    this.product = null;
    this.activeImageIndex = 0;
    this._onClick = this._handleClick.bind(this);
    this._onClose = this._handleClosed.bind(this);
    this.dialog.addEventListener('click', this._onClick);
    this.dialog.addEventListener('close', this._onClose);
  }

  isOpen() {
    return Boolean(this.dialog?.open);
  }

  open(productId) {
    const product = this.catalog.byId.get(String(productId));
    if (!product) return;
    this.product = product;
    this.activeImageIndex = 0;
    this._render();
    if (!this.dialog.open) {
      if (typeof this.dialog.showModal === 'function') this.dialog.showModal();
      else this.dialog.setAttribute('open', '');
    }
    document.documentElement.classList.add('modal-open');
    const closeButton = this.dialog.querySelector('[data-action="modal-close"]');
    closeButton?.focus({ preventScroll: true });
  }

  close() {
    if (!this.dialog) return;
    if (this.dialog.open) {
      this.dialog.close();
    } else {
      this.dialog.removeAttribute('open');
      this._handleClosed();
    }
  }

  _handleClosed() {
    // Scroll-Sperre nur aufheben, wenn kein anderer Dialog (z. B. Anmeldehinweis) offen ist.
    if (!document.querySelector('dialog[open]')) {
      document.documentElement.classList.remove('modal-open');
    }
    this.product = null;
    this.activeImageIndex = 0;
    this.dialog.innerHTML = '';
  }

  _images() {
    if (!this.product) return [];
    if (this.product.images?.length) return this.product.images;
    return this.product.image ? [{ src: this.product.image, width: null, height: null }] : [];
  }

  _renderMainImage() {
    const product = this.product;
    const images = this._images();
    const active = images[this.activeImageIndex] || { src: product.image };
    const viewModel = { ...product, image: active.src };
    return renderProductImage(viewModel, {
      width: 1000,
      widths: [480, 640, 800, 1000, 1200],
      sizes: '(min-width: 900px) 480px, 92vw',
      loading: 'eager',
      fetchPriority: 'high',
      className: 'product-modal__image',
    });
  }

  _render() {
    const product = this.product;
    const owned = this.store.has(product.id);
    const wishlisted = Boolean(this.wishlistStore?.has(product.id));
    const images = this._images();
    const colorInfo = renderColorInfo(product, this.catalog);
    const categoryLabel = escapeHtml(this.catalog.getCategoryLabel(product.category));
    const safeName = escapeHtml(product.name);
    const badges = renderBadges(product);
    const dateLabel = formatDateLong(product.createdAt || product.publishedAt);

    const thumbs =
      images.length > 1
        ? `<div class="product-modal__thumbs" role="group" aria-label="Weitere Produktbilder">
            ${images
              .map(
                (image, index) =>
                  `<button class="product-modal__thumb${index === 0 ? ' is-active' : ''}" type="button" data-action="modal-image" data-image-index="${index}" aria-label="Bild ${index + 1} von ${images.length} anzeigen" aria-pressed="${index === 0}">
                    <img src="${escapeHtml(imageUrl(image.src, 160))}" srcset="${escapeHtml(imageSrcSet(image.src, [120, 160, 240]))}" sizes="64px" alt="" width="64" height="80" loading="lazy" decoding="async" draggable="false" data-product-image data-fallback-applied="false" />
                  </button>`,
              )
              .join('')}
          </div>`
        : '';

    this.dialog.innerHTML = `<button class="product-modal__close" type="button" data-action="modal-close" aria-label="Produktdetails schließen">${icon('close')}</button>
    <div class="product-modal__panel" role="document">
      <div class="product-modal__gallery media--${escapeHtml(product.category)}">
        <div class="product-modal__main" data-modal-main>${this._renderMainImage()}</div>
        ${thumbs}
      </div>
      <div class="product-modal__info">
        <div class="product-modal__topline">
          <span class="eyebrow">${categoryLabel}</span>
          ${badges ? `<span class="badges">${badges}</span>` : ''}
        </div>
        <h2 class="product-modal__title" id="product-modal-title">${safeName}</h2>
        <dl class="product-modal__facts">
          <div class="product-modal__fact">
            <dt>Farbe</dt>
            <dd><span class="color-dots" aria-hidden="true">${colorInfo.dots}</span><span>${escapeHtml(colorInfo.text)}</span></dd>
          </div>
          <div class="product-modal__fact">
            <dt>Kategorie</dt>
            <dd>${categoryLabel}</dd>
          </div>
          ${dateLabel ? `<div class="product-modal__fact"><dt>Im Katalog seit</dt><dd>${escapeHtml(dateLabel)}</dd></div>` : ''}
          <div class="product-modal__fact">
            <dt>Produkt-ID</dt>
            <dd class="product-modal__id">${escapeHtml(product.id)}</dd>
          </div>
        </dl>
        <p class="product-modal__note" data-modal-note>${this._noteText(product, owned)}</p>
        <div class="product-modal__actions">
          <div class="product-modal__action-row">
            ${renderOwnButton(product, owned, { variant: 'modal' })}
            ${renderWishButton(product, wishlisted, { variant: 'modal' })}
          </div>
          <a class="btn btn--ghost product-modal__external" href="${escapeHtml(product.productUrl)}" target="_blank" rel="noopener noreferrer">${icon('external')}<span>Produktseite ansehen</span></a>
        </div>
        <p class="product-modal__disclaimer">Bild und Produktinformationen stammen von kknekki.com. Diese Ansicht ist Teil deiner persönlichen Bibliothek – kein Kaufprozess, kein Warenkorb.</p>
      </div>
    </div>`;

    this.dialog.setAttribute('aria-labelledby', 'product-modal-title');
  }

  _noteText(product, owned) {
    return owned
      ? `„${product.name}“ ist Teil deiner persönlichen Sammlung.`
      : `„${product.name}“ ist noch nicht in deiner Sammlung. Markiere es, wenn du es bereits besitzt.`;
  }

  /** Wird vom App-Controller nach jeder Sammlungsaenderung aufgerufen. */
  update(snapshot) {
    if (!this.product || !this.dialog.open) return;
    const owned = snapshot.items.some((entry) => entry.productId === this.product.id);
    const note = this.dialog.querySelector('[data-modal-note]');
    if (note) note.textContent = this._noteText(this.product, owned);
    const button = this.dialog.querySelector('.product-modal__actions .own-button');
    setOwnButtonState(button, this.product, owned);
  }

  /** Wird vom App-Controller nach jeder Aenderung der Wunschliste aufgerufen. */
  updateWishlist(snapshot) {
    if (!this.product || !this.dialog.open) return;
    const wishlisted = (snapshot?.items || []).some((entry) => entry.productId === this.product.id);
    const button = this.dialog.querySelector('.product-modal__actions .wish-button');
    setWishButtonState(button, this.product, wishlisted);
  }

  _handleClick(event) {
    if (event.target === this.dialog) {
      this.close();
      return;
    }
    const actionElement = event.target.closest?.('[data-action]');
    if (!actionElement) return;
    const action = actionElement.dataset.action;
    if (action === 'modal-close') {
      this.close();
      return;
    }
    if (action === 'modal-image') {
      const nextIndex = Number(actionElement.dataset.imageIndex);
      const images = this._images();
      if (!Number.isInteger(nextIndex) || nextIndex < 0 || nextIndex >= images.length) return;
      this.activeImageIndex = nextIndex;
      const main = this.dialog.querySelector('[data-modal-main]');
      if (main) main.innerHTML = this._renderMainImage();
      this.dialog.querySelectorAll('.product-modal__thumb').forEach((thumb, index) => {
        const active = index === nextIndex;
        thumb.classList.toggle('is-active', active);
        thumb.setAttribute('aria-pressed', String(active));
      });
    }
  }
}
