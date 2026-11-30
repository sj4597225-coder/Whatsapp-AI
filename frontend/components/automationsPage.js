import { api } from '../assets/js/api.js';
import { store } from '../assets/js/store.js';
import { escapeHtml, refreshIcons, showToast } from '../assets/js/utils.js';

const ACTION_LABELS = {
  send_message: 'Send Message',
  ai_message: 'AI-Generated Message',
  send_sequence: 'Message Sequence',
  toggle_ai_takeover: 'Set AI Takeover Mood',
};

const ICONS = ['⚡', '🔥', '❤️', '📢', '🤖', '🚀', '💬', '🎯'];
const COLORS = ['#10b981', '#f97316', '#ec4899', '#38bdf8', '#8b5cf6', '#eab308'];

export function openAutomationBuilder(modal, state, existing = null) {
  modal.classList.remove('hidden');
  const chats = state.chats || [];
  const selectedSet = new Set(existing?.target_jids || []);
  const currentType = existing?.action_type || 'send_message';
  const payload = existing?.payload || {};

  modal.innerHTML = `
    <div class="modal-card" style="max-width:620px;">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:18px;">
        <h2>${existing ? 'Edit Automation' : 'Create Custom Automation'}</h2>
        <button class="icon-btn" id="btn-close-auto-modal"><i data-lucide="x"></i></button>
      </div>

      <div style="display:flex;flex-direction:column;gap:14px;">
        <div>
          <label class="auto-label">Automation Name</label>
          <input id="auto-name" type="text" class="auto-input" placeholder="e.g. Morning Roast Squad" value="${escapeHtml(existing?.name || '')}" />
        </div>

        <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;">
          <div>
            <label class="auto-label">Icon</label>
            <div style="display:flex;gap:6px;flex-wrap:wrap;" id="auto-icon-picker">
              ${ICONS.map(
                (ic) =>
                  `<button type="button" class="auto-chip ${(existing?.icon || '⚡') === ic ? 'active' : ''}" data-icon="${ic}">${ic}</button>`
              ).join('')}
            </div>
          </div>
          <div>
            <label class="auto-label">Accent Glow</label>
            <div style="display:flex;gap:8px;flex-wrap:wrap;padding-top:4px;" id="auto-color-picker">
              ${COLORS.map(
                (col) =>
                  `<button type="button" class="auto-color-dot ${(existing?.color || '#10b981') === col ? 'active' : ''}" data-color="${col}" style="background:${col};"></button>`
              ).join('')}
            </div>
          </div>
        </div>

        <div>
          <label class="auto-label">Action Type</label>
          <select id="auto-action-type" class="auto-input">
            ${Object.entries(ACTION_LABELS)
              .map(
                ([val, label]) =>
                  `<option value="${val}" ${currentType === val ? 'selected' : ''}>${label}</option>`
              )
              .join('')}
          </select>
        </div>

        <div id="auto-action-fields"></div>

        <div>
          <label class="auto-label">Target Chats (<span id="auto-target-count">${selectedSet.size}</span> selected)</label>
          <input id="auto-chat-filter" type="text" class="auto-input" placeholder="Filter chats..." style="margin-bottom:8px;" />
          <div id="auto-chat-list" style="max-height:170px;overflow-y:auto;border:1px solid var(--border-subtle);border-radius:12px;padding:8px;display:flex;flex-direction:column;gap:4px;">
            ${chats
              .map(
                (c) => `
                <label class="auto-chat-row" data-search="${escapeHtml((c.name || c.jid).toLowerCase())}">
                  <input type="checkbox" class="auto-target-cb" value="${escapeHtml(c.jid)}" ${selectedSet.has(c.jid) ? 'checked' : ''} />
                  <span>${escapeHtml(c.name || c.jid)}</span>
                </label>`
              )
              .join('')}
          </div>
        </div>

        <div style="display:flex;justify-content:flex-end;gap:10px;margin-top:6px;">
          <button type="button" id="btn-cancel-auto" class="btn-secondary">Cancel</button>
          <button type="button" id="btn-save-auto" class="btn-primary">
            <i data-lucide="save"></i> ${existing ? 'Save Changes' : 'Create Automation'}
          </button>
        </div>
      </div>
    </div>
  `;

  let pickedIcon = existing?.icon || '⚡';
  let pickedColor = existing?.color || '#10b981';

  const fieldsEl = modal.querySelector('#auto-action-fields');
  const typeSelect = modal.querySelector('#auto-action-type');

  function renderActionFields() {
    const t = typeSelect.value;
    if (t === 'send_message') {
      fieldsEl.innerHTML = `
        <label class="auto-label">Message Text</label>
        <textarea id="auto-msg-text" class="auto-input" rows="3" placeholder="Message to send when triggered...">${escapeHtml(payload.message || '')}</textarea>
      `;
    } else if (t === 'ai_message') {
      fieldsEl.innerHTML = `
        <label class="auto-label">AI Prompt (Groq will generate a fresh message each trigger)</label>
        <textarea id="auto-ai-prompt" class="auto-input" rows="3" placeholder="e.g. Write a savage 1-line Hinglish relationship roast">${escapeHtml(payload.ai_prompt || '')}</textarea>
      `;
    } else if (t === 'send_sequence') {
      const seqText = Array.isArray(payload.messages) ? payload.messages.join('\n') : (payload.messages || '');
      fieldsEl.innerHTML = `
        <label class="auto-label">Messages (one per line)</label>
        <textarea id="auto-seq-msgs" class="auto-input" rows="4" placeholder="Line 1&#10;Line 2&#10;Line 3">${escapeHtml(seqText)}</textarea>
        <label class="auto-label" style="margin-top:8px;">Delay between messages (seconds)</label>
        <input id="auto-seq-delay" type="number" min="0" max="10" step="0.5" class="auto-input" value="${payload.delay_seconds ?? 0.5}" />
      `;
    } else if (t === 'toggle_ai_takeover') {
      fieldsEl.innerHTML = `
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;">
          <div>
            <label class="auto-label">AI Takeover State</label>
            <select id="auto-takeover-state" class="auto-input">
              <option value="true" ${payload.ai_takeover !== false ? 'selected' : ''}>Enable AI Takeover</option>
              <option value="false" ${payload.ai_takeover === false ? 'selected' : ''}>Disable AI Takeover</option>
            </select>
          </div>
          <div>
            <label class="auto-label">AI Mood</label>
            <select id="auto-takeover-mood" class="auto-input">
              <option value="normal" ${payload.ai_persona === 'normal' ? 'selected' : ''}>Normal</option>
              <option value="roast" ${payload.ai_persona === 'roast' ? 'selected' : ''}>🔥 Roast (Hinglish)</option>
              <option value="flood" ${payload.ai_persona === 'flood' ? 'selected' : ''}>❤️ Pyaar / Flood</option>
            </select>
          </div>
        </div>
      `;
    }
  }
  renderActionFields();
  typeSelect.addEventListener('change', renderActionFields);

  modal.querySelectorAll('#auto-icon-picker [data-icon]').forEach((btn) => {
    btn.addEventListener('click', () => {
      pickedIcon = btn.dataset.icon;
      modal.querySelectorAll('#auto-icon-picker .auto-chip').forEach((b) => b.classList.remove('active'));
      btn.classList.add('active');
    });
  });

  modal.querySelectorAll('#auto-color-picker [data-color]').forEach((btn) => {
    btn.addEventListener('click', () => {
      pickedColor = btn.dataset.color;
      modal.querySelectorAll('#auto-color-picker .auto-color-dot').forEach((b) => b.classList.remove('active'));
      btn.classList.add('active');
    });
  });

  modal.querySelector('#auto-chat-filter')?.addEventListener('input', (e) => {
    const q = e.target.value.toLowerCase();
    modal.querySelectorAll('.auto-chat-row').forEach((row) => {
      row.style.display = row.dataset.search.includes(q) ? 'flex' : 'none';
    });
  });

  modal.querySelectorAll('.auto-target-cb').forEach((cb) => {
    cb.addEventListener('change', () => {
      const count = modal.querySelectorAll('.auto-target-cb:checked').length;
      modal.querySelector('#auto-target-count').textContent = String(count);
    });
  });

  const close = () => modal.classList.add('hidden');
  modal.querySelector('#btn-close-auto-modal')?.addEventListener('click', close);
  modal.querySelector('#btn-cancel-auto')?.addEventListener('click', close);

  modal.querySelector('#btn-save-auto')?.addEventListener('click', async () => {
    const name = modal.querySelector('#auto-name').value.trim();
    const action_type = typeSelect.value;
    const target_jids = Array.from(modal.querySelectorAll('.auto-target-cb:checked')).map((el) => el.value);

    if (!name) return showToast('Enter an automation name', 'error');
    if (!target_jids.length) return showToast('Select at least one target chat', 'error');

    let nextPayload = {};
    if (action_type === 'send_message') {
      nextPayload = { message: modal.querySelector('#auto-msg-text').value.trim() };
      if (!nextPayload.message) return showToast('Enter message text', 'error');
    } else if (action_type === 'ai_message') {
      nextPayload = { ai_prompt: modal.querySelector('#auto-ai-prompt').value.trim() };
      if (!nextPayload.ai_prompt) return showToast('Enter an AI prompt', 'error');
    } else if (action_type === 'send_sequence') {
      const lines = modal.querySelector('#auto-seq-msgs').value.split('\n').map((s) => s.trim()).filter(Boolean);
      if (!lines.length) return showToast('Enter at least one message line', 'error');
      nextPayload = {
        messages: lines,
        delay_seconds: parseFloat(modal.querySelector('#auto-seq-delay').value || '0.5'),
      };
    } else if (action_type === 'toggle_ai_takeover') {
      nextPayload = {
        ai_takeover: modal.querySelector('#auto-takeover-state').value === 'true',
        ai_persona: modal.querySelector('#auto-takeover-mood').value,
      };
    }

    try {
      if (existing) {
        await api.updateAutomation(existing.id, {
          name,
          icon: pickedIcon,
          color: pickedColor,
          action_type,
          target_jids,
          payload: nextPayload,
        });
        showToast('Automation updated', 'success');
      } else {
        await api.createAutomation({
          name,
          icon: pickedIcon,
          color: pickedColor,
          action_type,
          target_jids,
          payload: nextPayload,
        });
        showToast('Automation created!', 'success');
      }
      const list = await api.listAutomations();
      store.setState({ automations: list });
      close();
    } catch (err) {
      showToast(err.message, 'error');
    }
  });

  refreshIcons();
}

export function renderAutomationsPage(container, state, { onOpenBuilder }) {
  const automations = state.automations || [];

  container.innerHTML = `
    <div class="auto-page-header">
      <div>
        <h1 style="font-size:1.55rem;font-weight:700;letter-spacing:-0.02em;">⚡ Automation Trigger Deck</h1>
        <p style="font-size:0.86rem;color:var(--text-secondary);margin-top:4px;">
          Create custom WhatsApp automations and trigger any of them instantly with one click.
        </p>
      </div>
      <button id="btn-new-automation" class="btn-primary">
        <i data-lucide="plus"></i> New Automation
      </button>
    </div>

    ${
      automations.length === 0
        ? `<div class="empty-chat-state" style="margin-top:80px;">
             <div class="brand-logo" style="width:60px;height:60px;margin:0 auto;border-radius:18px;">
               <i data-lucide="zap" style="width:28px;height:28px;"></i>
             </div>
             <h3>No automations yet</h3>
             <p style="font-size:0.86rem;margin-bottom:16px;">
               Build your first custom trigger button to send messages, run AI prompts, or toggle AI Takeover moods in one click.
             </p>
             <button id="btn-empty-new-auto" class="btn-primary" style="margin:0 auto;">
               <i data-lucide="plus"></i> Create First Automation
             </button>
           </div>`
        : `<div class="trigger-grid">
             ${automations
               .map(
                 (a) => `
                 <div class="trigger-card" style="--card-accent:${escapeHtml(a.color || '#10b981')};">
                   <div class="trigger-card-top">
                     <div class="trigger-icon">${escapeHtml(a.icon || '⚡')}</div>
                     <div style="display:flex;gap:4px;">
                       <button class="icon-btn" data-edit-auto="${escapeHtml(a.id)}" title="Edit"><i data-lucide="pencil" style="width:15px;height:15px;"></i></button>
                       <button class="icon-btn" data-del-auto="${escapeHtml(a.id)}" title="Delete"><i data-lucide="trash-2" style="width:15px;height:15px;"></i></button>
                     </div>
                   </div>
                   <h3 class="trigger-title">${escapeHtml(a.name)}</h3>
                   <div class="trigger-meta">
                     <span class="trigger-badge">${escapeHtml(ACTION_LABELS[a.action_type] || a.action_type)}</span>
                     <span>${a.target_jids.length} chat(s) · ${a.run_count} runs</span>
                   </div>
                   <button class="trigger-run-btn" data-trigger-auto="${escapeHtml(a.id)}">
                     <i data-lucide="play" style="width:16px;height:16px;"></i>
                     <span>Trigger Now</span>
                   </button>
                 </div>`
               )
               .join('')}
           </div>`
    }
  `;

  container.querySelector('#btn-new-automation')?.addEventListener('click', () => onOpenBuilder(null));
  container.querySelector('#btn-empty-new-auto')?.addEventListener('click', () => onOpenBuilder(null));

  container.querySelectorAll('[data-edit-auto]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const target = automations.find((x) => x.id === btn.dataset.editAuto);
      if (target) onOpenBuilder(target);
    });
  });

  container.querySelectorAll('[data-del-auto]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      try {
        await api.deleteAutomation(btn.dataset.delAuto);
        const list = await api.listAutomations();
        store.setState({ automations: list });
        showToast('Automation deleted', 'info');
      } catch (err) {
        showToast(err.message, 'error');
      }
    });
  });

  container.querySelectorAll('[data-trigger-auto]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const id = btn.dataset.triggerAuto;
      btn.disabled = true;
      const origHtml = btn.innerHTML;
      btn.innerHTML = '<span>Running...</span>';
      try {
        const res = await api.triggerAutomation(id);
        showToast(`⚡ ${res.name}: ${res.targets_processed} target(s), ${res.messages_sent} msg(s) sent`, 'success');
        const list = await api.listAutomations();
        store.setState({ automations: list });
      } catch (err) {
        showToast(err.message, 'error');
        btn.disabled = false;
        btn.innerHTML = origHtml;
        refreshIcons();
      }
    });
  });

  refreshIcons();
}
