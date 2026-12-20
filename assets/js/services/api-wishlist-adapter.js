import { WISHLIST_SYNC_POLL_MS } from '../config.js';
import { ApiCollectionAdapter } from './api-collection-adapter.js';

/**
 * Wunschlisten-Adapter gegen die eigene REST-API (`/api/wishlist`).
 * Nutzt dieselbe Synchronisationslogik wie die Sammlung (BroadcastChannel,
 * Fokus/Visibility, leichtes Polling), aber einen eigenen Kanal und Endpunkt.
 */
export class ApiWishlistAdapter extends ApiCollectionAdapter {
  constructor({ api, pollIntervalMs = WISHLIST_SYNC_POLL_MS, onUnauthorized = null }) {
    super({
      api,
      pollIntervalMs,
      onUnauthorized,
      channelName: 'kknekki.wishlist.sync',
      endpoint: '/wishlist',
    });
    this.kind = 'api-wishlist';
  }

  /** Die Wunschliste kennt keinen Altbestand-Import; Aufrufe werden abgelehnt. */
  async importItems() {
    throw new Error('Die Wunschliste unterstützt keinen Import.');
  }
}
