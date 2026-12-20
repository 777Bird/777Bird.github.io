import { icon } from './icons.js';

/**
 * Schmale Toast-Leiste am unteren Rand: Bestaetigungen, Fehler und "Rueckgaengig".
 * Die Leiste haelt beim Ueberfahren oder Fokussieren an, damit Aktionen Zeit haben.
 */
export class ToastController {
  constructor(root) {
    this.root = root;
    this.toast = null;
    this.timer = null;
    this.removeTimer = null;
    this.remaining = 0;
    this.startedAt = 0;
    this._cleanup = [];
  }

  show({ message, actionLabel = '', onAction = null, tone = 'default', duration = 4400 }) {
    if (!this.root) return;
    this._clear();

    const toast = document.createElement('div');
    toast.className = `toast${tone === 'error' ? ' toast--error' : ''}`;

    const mark = document.createElement('span');
    mark.className = 'toast__mark';
    mark.innerHTML = tone === 'error' ? icon('info') : icon('check');
    mark.setAttribute('aria-hidden', 'true');

    const text = document.createElement('span');
    text.className = 'toast__message';
    text.textContent = message;

    toast.append(mark, text);

    let actionButton = null;
    if (actionLabel && typeof onAction === 'function') {
      actionButton = document.createElement('button');
      actionButton.type = 'button';
      actionButton.className = 'toast__action';
      actionButton.textContent = actionLabel;
      let acted = false;
      actionButton.addEventListener('click', () => {
        if (acted) return;
        acted = true;
        this.hide();
        try {
          const result = onAction();
          if (result && typeof result.catch === 'function') {
            result.catch((error) => {
              console.error('Toast-Aktion fehlgeschlagen:', error);
              this.show({ message: 'Aktion konnte nicht ausgeführt werden.', tone: 'error' });
            });
          }
        } catch (error) {
          console.error('Toast-Aktion fehlgeschlagen:', error);
        }
      });
      toast.append(actionButton);
    }

    this.root.appendChild(toast);
    this.toast = toast;
    this.duration = Math.max(1800, duration);
    this.remaining = this.duration;

    const pause = () => this._pause();
    const resume = () => this._resume();
    const onFocusOut = () => {
      window.setTimeout(() => {
        if (this.toast === toast && !toast.contains(document.activeElement)) resume();
      }, 0);
    };
    toast.addEventListener('mouseenter', pause);
    toast.addEventListener('mouseleave', resume);
    toast.addEventListener('focusin', pause);
    toast.addEventListener('focusout', onFocusOut);
    this._cleanup.push(() => {
      toast.removeEventListener('mouseenter', pause);
      toast.removeEventListener('mouseleave', resume);
      toast.removeEventListener('focusin', pause);
      toast.removeEventListener('focusout', onFocusOut);
    });

    // Zwei Frames warten, damit die Eingangsanimation sicher startet.
    window.requestAnimationFrame(() => {
      window.requestAnimationFrame(() => {
        if (this.toast === toast) toast.classList.add('is-visible');
      });
    });

    this._startTimer(this.remaining);
    void actionButton;
  }

  _startTimer(ms) {
    window.clearTimeout(this.timer);
    this.startedAt = Date.now();
    this.timer = window.setTimeout(() => this.hide(), ms);
  }

  _pause() {
    if (!this.toast) return;
    window.clearTimeout(this.timer);
    this.timer = null;
    this.remaining = Math.max(800, this.remaining - (Date.now() - this.startedAt));
  }

  _resume() {
    if (!this.toast) return;
    this._startTimer(this.remaining);
  }

  hide() {
    const toast = this.toast;
    if (!toast) return;
    this._clearTimers();
    toast.classList.remove('is-visible');
    toast.classList.add('is-leaving');
    this.toast = null;
    this.removeTimer = window.setTimeout(() => {
      toast.remove();
      this.removeTimer = null;
    }, 280);
  }

  _clearTimers() {
    window.clearTimeout(this.timer);
    window.clearTimeout(this.removeTimer);
    this.timer = null;
    this.removeTimer = null;
  }

  _clear() {
    this._clearTimers();
    for (const cleanup of this._cleanup.splice(0)) cleanup();
    if (this.root) this.root.replaceChildren();
    this.toast = null;
  }

  destroy() {
    this._clear();
  }
}
