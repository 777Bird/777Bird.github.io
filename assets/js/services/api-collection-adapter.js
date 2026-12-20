import { COLLECTION_SYNC_POLL_MS } from '../config.js';
import { sanitizeCollectionItems } from './collection-adapter.js';

/**
 * Sammlungs-Adapter gegen die eigene REST-API.
 *
 * - load/addItem/removeItem/importItems sprechen die Server-Endpunkte an; der Server
 *   ordnet jede Aenderung ueber die Session eindeutig einem Benutzer zu.
 * - subscribe liefert Aktualisierungen aus anderen Tabs (BroadcastChannel) sowie von
 *   anderen Geraeten (Fokus/Visibility + leichtes Polling). Es wird nur benachrichtigt,
 *   wenn sich die Eintraege tatsaechlich geaendert haben.
 */
export class ApiCollectionAdapter {
  constructor({
    api,
    pollIntervalMs = COLLECTION_SYNC_POLL_MS,
    onUnauthorized = null,
    channelName = 'kknekki.collection.sync',
    endpoint = '/collection',
  }) {
    this.api = api;
    this.kind = 'api';
    this.pollIntervalMs = pollIntervalMs;
    this.onUnauthorized = onUnauthorized;
    this.channelName = channelName;
    this.endpoint = endpoint;
    this._cache = new Map();
    this._userId = null;
    this._channel = null;
    this._refreshing = null;
    this._refreshQueued = false;
  }

  _setCache(items) {
    const clean = sanitizeCollectionItems(items);
    this._cache = new Map(clean.map((item) => [item.productId, item.addedAt]));
  }

  _cacheItems() {
    return Array.from(this._cache, ([productId, addedAt]) => ({ productId, addedAt }));
  }

  _signature(items) {
    return sanitizeCollectionItems(items)
      .map((item) => `${item.productId}@${item.addedAt}`)
      .sort()
      .join('|');
  }

  _notifyUnauthorized() {
    if (typeof this.onUnauthorized === 'function') {
      try {
        this.onUnauthorized();
      } catch (error) {
        console.error('Session-Handler ist fehlgeschlagen:', error);
      }
    }
  }

  _handleError(error) {
    if (error && Number(error.status) === 401) this._notifyUnauthorized();
    return error;
  }

  async load(ownerId) {
    this._userId = String(ownerId);
    try {
      const data = await this.api.request(this.endpoint);
      this._setCache(data.items || []);
      return { items: this._cacheItems(), updatedAt: data.updatedAt || null, recovered: false };
    } catch (error) {
      this._handleError(error);
      throw error;
    }
  }

  async addItem(ownerId, entry) {
    try {
      const data = await this.api.request(`${this.endpoint}/items`, {
        method: 'POST',
        body: { productId: entry.productId, addedAt: entry.addedAt },
      });
      if (data?.item?.productId) this._cache.set(String(data.item.productId), data.item.addedAt);
      if (data?.created) this._broadcast();
      return data;
    } catch (error) {
      this._handleError(error);
      throw error;
    }
  }

  async removeItem(ownerId, productId) {
    try {
      const data = await this.api.request(`${this.endpoint}/items/${encodeURIComponent(productId)}`, {
        method: 'DELETE',
      });
      this._cache.delete(String(productId));
      if (data?.removed) this._broadcast();
      return data;
    } catch (error) {
      this._handleError(error);
      throw error;
    }
  }

  async importItems(ownerId, items) {
    try {
      const data = await this.api.request('/collection/import', {
        method: 'POST',
        body: { items },
      });
      if (data?.imported > 0) this._broadcast();
      return data;
    } catch (error) {
      this._handleError(error);
      throw error;
    }
  }

  _broadcast() {
    if (!this._channel) return;
    try {
      this._channel.postMessage({ type: 'changed', userId: this._userId });
    } catch {
      /* Broadcast ist nur Komfort – Polling/Fokus gleichen weiterhin ab. */
    }
  }

  subscribe(ownerId, listener) {
    this._userId = String(ownerId);
    const cleanups = [];

    if (typeof BroadcastChannel === 'function') {
      try {
        this._channel = new BroadcastChannel(this.channelName);
        const onMessage = (event) => {
          const data = event?.data;
          if (!data || data.type !== 'changed' || String(data.userId) !== this._userId) return;
          void this._refresh(this._userId, listener);
        };
        this._channel.addEventListener('message', onMessage);
        cleanups.push(() => {
          this._channel?.removeEventListener('message', onMessage);
          this._channel?.close();
          this._channel = null;
        });
      } catch {
        this._channel = null;
      }
    }

    const onFocus = () => {
      void this._refresh(this._userId, listener);
    };
    const onVisibility = () => {
      if (document.visibilityState === 'visible') void this._refresh(this._userId, listener);
    };
    window.addEventListener('focus', onFocus);
    document.addEventListener('visibilitychange', onVisibility);
    cleanups.push(() => window.removeEventListener('focus', onFocus));
    cleanups.push(() => document.removeEventListener('visibilitychange', onVisibility));

    let timer = null;
    if (this.pollIntervalMs > 0) {
      timer = window.setInterval(() => {
        if (document.visibilityState !== 'hidden') void this._refresh(this._userId, listener);
      }, this.pollIntervalMs);
    }
    cleanups.push(() => {
      if (timer !== null) window.clearInterval(timer);
    });

    return () => {
      for (const cleanup of cleanups.splice(0)) {
        try {
          cleanup();
        } catch {
          /* Aufraeumen darf nie werfen. */
        }
      }
    };
  }

  async _refresh(ownerId, listener) {
    if (this._refreshing) {
      this._refreshQueued = true;
      return this._refreshing;
    }
    const run = async () => {
      try {
        const data = await this.api.request(this.endpoint);
        const incoming = sanitizeCollectionItems(data?.items || []);
        const incomingSignature = this._signature(incoming);
        const knownSignature = this._signature(this._cacheItems());
        if (incomingSignature === knownSignature) return;
        this._setCache(incoming);
        if (typeof listener === 'function') {
          listener({ items: this._cacheItems(), updatedAt: data?.updatedAt || null });
        }
      } catch (error) {
        // Hintergrund-Abgleich: Netzwerkfehler still ignorieren, 401 sauber melden.
        if (error && Number(error.status) === 401) this._handleError(error);
      } finally {
        this._refreshing = null;
        if (this._refreshQueued) {
          this._refreshQueued = false;
          void this._refresh(ownerId, listener);
        }
      }
    };
    this._refreshing = run();
    return this._refreshing;
  }
}
