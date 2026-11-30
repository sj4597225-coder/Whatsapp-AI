import { api } from '../assets/js/api.js';
import { escapeHtml, refreshIcons, showToast } from '../assets/js/utils.js';

export async function openSettingsModal(modal, state) {
  modal.classList.remove('hidden');
  const dev = state.connection?.device;
  const caps = state.connection?.capabilities || {};

  let privacyHtml = '<span style="color:var(--text-muted);font-size:0.82rem;">Loading privacy settings...</span>';
  try {
    const priv = await api.getPrivacy();
    privacyHtml = Object.entries(priv)
      .map(([k, v]) => `<div style="display:flex;justify-content:space-between;font-size:0.82rem;"><span>${escapeHtml(k)}</span><strong>${escapeHtml(v)}</strong></div>`)
      .join('');
  } catch (_) {
    privacyHtml = '<span style="color:var(--text-muted);font-size:0.82rem;">Connect WhatsApp to view privacy settings.</span>';
  }

  modal.innerHTML = `
    <div class="modal-card">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:18px;">
        <h2>Account & Settings</h2>
        <button class="icon-btn" id="btn-close-settings"><i data-lucide="x"></i></button>
      </div>

      <div class="panel-section" style="margin-bottom:14px;">
        <h4>Connected Device</h4>
        <div style="font-size:0.86rem;display:flex;flex-direction:column;gap:6px;">
          <div><strong>Name:</strong> ${escapeHtml(dev?.push_name || 'N/A')}</div>
          <div><strong>Phone:</strong> ${escapeHtml(dev?.phone || 'N/A')}</div>
          <div><strong>JID:</strong> ${escapeHtml(dev?.jid || 'N/A')}</div>
          <div><strong>Protocol:</strong> ${escapeHtml(dev?.platform || 'WhatsApp Multi-Device')}</div>
        </div>
      </div>

      <div class="panel-section" style="margin-bottom:14px;">
        <h4>Edit Profile</h4>
        <div style="display:flex;flex-direction:column;gap:8px;">
          <input id="input-profile-name" type="text" placeholder="Display Name" value="${escapeHtml(dev?.push_name || '')}"
                 style="padding:8px 12px;border-radius:8px;background:var(--bg-surface);border:1px solid var(--border-strong);" />
          <input id="input-profile-status" type="text" placeholder="About / Status message"
                 style="padding:8px 12px;border-radius:8px;background:var(--bg-surface);border:1px solid var(--border-strong);" />
          <button id="btn-save-profile" class="btn-primary" style="align-self:flex-start;">Save Profile</button>
        </div>
      </div>

      <div class="panel-section" style="margin-bottom:14px;">
        <h4>WhatsApp Privacy Settings</h4>
        <div style="display:flex;flex-direction:column;gap:6px;">${privacyHtml}</div>
      </div>

      <div class="panel-section" style="margin-bottom:18px;">
        <h4>Integration Capabilities</h4>
        <div style="display:flex;flex-direction:column;gap:6px;max-height:180px;overflow-y:auto;">
          ${Object.entries(caps)
            .map(
              ([k, info]) => `
              <div style="font-size:0.8rem;display:flex;justify-content:space-between;gap:12px;">
                <span>${escapeHtml(k)}</span>
                <span style="color:${info.supported ? 'var(--accent)' : 'var(--danger)'};font-weight:600;">
                  ${info.supported ? 'Supported' : 'Unsupported'}
                </span>
              </div>`
            )
            .join('')}
        </div>
      </div>

      <div style="display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;">
        <button id="btn-disconnect-wa" class="btn-secondary"><i data-lucide="wifi-off"></i> Disconnect</button>
        <button id="btn-logout-wa" class="btn-danger"><i data-lucide="log-out"></i> Logout & Unlink Device</button>
      </div>
    </div>
  `;

  modal.querySelector('#btn-close-settings')?.addEventListener('click', () => modal.classList.add('hidden'));
  modal.addEventListener('click', (e) => {
    if (e.target === modal) modal.classList.add('hidden');
  }, { once: true });

  modal.querySelector('#btn-save-profile')?.addEventListener('click', async () => {
    const push_name = modal.querySelector('#input-profile-name').value.trim() || null;
    const status_message = modal.querySelector('#input-profile-status').value.trim() || null;
    try {
      await api.updateProfile({ push_name, status_message });
      showToast('Profile updated', 'success');
    } catch (err) {
      showToast(err.message, 'error');
    }
  });

  modal.querySelector('#btn-disconnect-wa')?.addEventListener('click', async () => {
    await api.disconnect();
    modal.classList.add('hidden');
  });

  modal.querySelector('#btn-logout-wa')?.addEventListener('click', async () => {
    await api.logout();
    modal.classList.add('hidden');
  });

  refreshIcons();
}
