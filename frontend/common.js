/* FaceTrack Pro - shared helpers (loaded before page scripts) */
const FT = {
  origin: location.origin,

  wsUrl(path) {
    return (location.protocol === 'https:' ? 'wss://' : 'ws://') + location.host + path;
  },

  /** Escape text before putting it in innerHTML (prevents stored XSS). */
  esc(value) {
    return String(value ?? '').replace(/[&<>"']/g, (c) => (
      { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));
  },

  /** ISO (UTC, trailing Z) -> readable local time. */
  time(iso) {
    return iso ? new Date(iso).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' }) : '-';
  },

  async json(path, options = {}) {
    const response = await fetch(FT.origin + path, options);
    let data = null;
    try { data = await response.json(); } catch { /* empty body */ }
    if (!response.ok) {
      const detail = data && data.detail;
      const message = Array.isArray(detail) ? detail.map((d) => d.msg).join('; ') : detail;
      const error = new Error(message || `Request failed (${response.status})`);
      error.status = response.status;
      throw error;
    }
    return data;
  },

  banner(el, kind, text) {
    el.className = 'banner ' + kind;
    el.textContent = text;
    el.classList.remove('hidden');
  },
};
