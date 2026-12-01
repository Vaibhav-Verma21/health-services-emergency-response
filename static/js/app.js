/* ============================================================
   CampusHealth — Application JS
   - WebSocket reconnect helper
   - Queue live update client
   - Emergency WebSocket client
   - SOS button UX (shake on first view)
   - Auto-dismiss alerts after 6s
   ============================================================ */

'use strict';

// ===== Auto-dismiss alerts =====
document.querySelectorAll('.alert-dismissible').forEach(el => {
  setTimeout(() => {
    const bsAlert = bootstrap.Alert.getOrCreateInstance(el);
    if (bsAlert) bsAlert.close();
  }, 6000);
});

// ===== Reconnecting WebSocket helper =====
class ReconnectingWS {
  constructor(url, onMessage, options = {}) {
    this.url = url;
    this.onMessage = onMessage;
    this.delay = options.delay || 3000;
    this.maxDelay = options.maxDelay || 30000;
    this._currentDelay = this.delay;
    this._connect();
  }
  _connect() {
    this.ws = new WebSocket(this.url);
    this.ws.onmessage = (e) => {
      this._currentDelay = this.delay;
      try { this.onMessage(JSON.parse(e.data)); } catch (_) {}
    };
    this.ws.onclose = () => {
      setTimeout(() => {
        this._currentDelay = Math.min(this._currentDelay * 1.5, this.maxDelay);
        this._connect();
      }, this._currentDelay);
    };
  }
  close() { this.ws && this.ws.close(); }
}

// ===== Live OPD Queue Updater (kiosk.html and queue live page) =====
(function initQueueWS() {
  const container = document.getElementById('queue-live-container');
  if (!container) return;
  const proto = location.protocol === 'https:' ? 'wss' : 'ws';
  const ws = new ReconnectingWS(
    `${proto}://${location.host}/ws/queue/`,
    (data) => {
      if (!data.tokens) return;
      container.innerHTML = '';
      data.tokens.forEach(t => {
        const el = document.createElement('div');
        el.className = `kiosk-token mb-3 ${t.status === 'CALLED' ? 'called' : ''}`;
        el.innerHTML = `
          <div class="fs-3 fw-700">${t.token_code}</div>
          <div class="mt-1 small opacity-75">${t.department || ''} · ${t.room || 'OPD Desk'}</div>
          <div class="mt-1 badge-status status-${t.status.toLowerCase()}">${t.status_display || t.status}</div>
        `;
        container.appendChild(el);
      });
    }
  );
})();

// ===== Emergency Incident Live Updates =====
(function initEmergencyWS() {
  const badge = document.getElementById('emergency-live-badge');
  if (!badge) return;
  const proto = location.protocol === 'https:' ? 'wss' : 'ws';
  const ws = new ReconnectingWS(
    `${proto}://${location.host}/ws/emergencies/`,
    (data) => {
      if (!data.reference_code) return;
      // Briefly highlight the incident row if visible
      const row = document.querySelector(`[data-incident-ref="${data.reference_code}"]`);
      if (row) {
        row.classList.add('table-warning');
        setTimeout(() => row.classList.remove('table-warning'), 3000);
      }
      // Update active emergency badge in navbar (if present)
      if (badge && data.status !== 'RESOLVED') {
        badge.style.display = 'inline-block';
      }
    }
  );
})();

// ===== SOS Button — first-visit micro-interaction =====
(function sosBounce() {
  const fab = document.getElementById('sosFab');
  if (!fab) return;
  if (!sessionStorage.getItem('sos_seen')) {
    fab.style.transform = 'scale(1.15)';
    setTimeout(() => { fab.style.transform = ''; }, 600);
    sessionStorage.setItem('sos_seen', '1');
  }
})();

// ===== GPS location fill for emergency form =====
(function gpsAutoFill() {
  const latInput = document.getElementById('id_latitude');
  const lonInput = document.getElementById('id_longitude');
  const gpsBtn = document.getElementById('btn_get_gps');
  if (!gpsBtn || !latInput || !lonInput) return;
  gpsBtn.addEventListener('click', () => {
    if (!navigator.geolocation) {
      gpsBtn.textContent = 'GPS unavailable';
      return;
    }
    gpsBtn.disabled = true;
    gpsBtn.textContent = 'Detecting…';
    navigator.geolocation.getCurrentPosition(
      pos => {
        latInput.value = pos.coords.latitude.toFixed(6);
        lonInput.value = pos.coords.longitude.toFixed(6);
        gpsBtn.textContent = 'Location captured ✓';
        gpsBtn.classList.add('btn-success');
      },
      () => {
        gpsBtn.textContent = 'GPS failed — use landmark';
        gpsBtn.disabled = false;
      },
      { timeout: 8000, enableHighAccuracy: true }
    );
  });
})();
