import { api } from '../assets/js/api.js';
import { escapeHtml, refreshIcons, showToast } from '../assets/js/utils.js';

const STATE_LABELS = {
  disconnected: 'Disconnected',
  initializing: 'Initializing WhatsApp link...',
  waiting_for_qr: 'Waiting for QR scan',
  qr_expired: 'QR code expired',
  authenticating: 'Authenticating device...',
  connected: 'Connected',
  connection_lost: 'Connection lost',
  reconnecting: 'Reconnecting...',
  auth_failed: 'Authentication failed',
};

export function renderQrLogin(container, connection) {
  const state = connection?.state || 'disconnected';
  const label = STATE_LABELS[state] || state;
  const qrUrl = connection?.qr_data_url;
  const err = connection?.error_message;

  let qrContent = '';
  if (state === 'waiting_for_qr' && qrUrl) {
    qrContent = `<img src="${qrUrl}" alt="WhatsApp Linking QR Code" />`;
  } else if (state === 'initializing' || state === 'authenticating' || state === 'reconnecting') {
    qrContent = `
      <div class="qr-placeholder">
        <i data-lucide="loader-2" class="spin"></i>
        <span>${escapeHtml(label)}</span>
      </div>`;
  } else if (state === 'qr_expired') {
    qrContent = `
      <div class="qr-placeholder">
        <i data-lucide="clock"></i>
        <span>QR Code Expired</span>
      </div>`;
  } else {
    qrContent = `
      <div class="qr-placeholder">
        <i data-lucide="qr-code"></i>
        <span>Click "Link WhatsApp" to generate a genuine QR code</span>
      </div>`;
  }

  container.innerHTML = `
    <div class="qr-card">
      <div class="qr-info-pane">
        <div>
          <div class="brand-badge">
            <div class="brand-logo"><i data-lucide="message-circle"></i></div>
            <span>PulseWA</span>
          </div>
          <h1 class="qr-title">Connect your personal WhatsApp</h1>
          <p class="qr-subtitle">
            End-to-end encrypted multi-device linking. Your WhatsApp password is never requested or stored.
          </p>
          <ol class="qr-steps">
            <li><span class="step-num">1</span><span>Open <strong>WhatsApp</strong> on your phone.</span></li>
            <li><span class="step-num">2</span><span>Tap <strong>Menu</strong> (Android) or <strong>Settings</strong> (iPhone) and select <strong>Linked Devices</strong>.</span></li>
            <li><span class="step-num">3</span><span>Tap <strong>Link a Device</strong> and point your camera at this QR code.</span></li>
          </ol>
        </div>
        <div style="margin-top:24px; display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:10px;">
          <span class="status-pill">
            <span class="status-dot ${escapeHtml(state)}"></span>
            <span>${escapeHtml(label)}</span>
          </span>
          ${connection?.has_saved_session ? '<span style="font-size:0.78rem; color:var(--text-muted);">Saved session detected</span>' : ''}
        </div>
      </div>

      <div class="qr-code-pane">
        <div class="qr-frame">${qrContent}</div>
        ${err ? `<p style="font-size:0.8rem; color:#f87171; text-align:center; max-width:260px;">${escapeHtml(err)}</p>` : ''}
        <div style="display:flex; gap:10px; flex-wrap:wrap; justify-content:center;">
          ${
            state === 'disconnected' || state === 'auth_failed'
              ? `<button id="btn-wa-connect" class="btn-primary"><i data-lucide="link"></i> Link WhatsApp</button>`
              : `<button id="btn-wa-refresh-qr" class="btn-secondary"><i data-lucide="refresh-cw"></i> Refresh QR</button>`
          }
          ${
            connection?.has_saved_session
              ? `<button id="btn-wa-clear-session" class="btn-danger"><i data-lucide="log-out"></i> Reset Session</button>`
              : ''
          }
        </div>
      </div>
    </div>
  `;

  container.querySelector('#btn-wa-connect')?.addEventListener('click', async () => {
    try {
      await api.connect();
    } catch (e) {
      showToast(e.message, 'error');
    }
  });

  container.querySelector('#btn-wa-refresh-qr')?.addEventListener('click', async () => {
    try {
      await api.refreshQr();
    } catch (e) {
      showToast(e.message, 'error');
    }
  });

  container.querySelector('#btn-wa-clear-session')?.addEventListener('click', async () => {
    try {
      await api.logout();
      showToast('Session cleared', 'success');
    } catch (e) {
      showToast(e.message, 'error');
    }
  });

  refreshIcons();
}
