import { api } from '../assets/js/api.js';
import { store } from '../assets/js/store.js';
import { formatDateLabel, refreshIcons, showToast } from '../assets/js/utils.js';
import { renderMessageBubble } from './messageBubble.js';

export function renderMessageList(container, state, { onOpenMedia, onOpenForward, onLoadOlder }) {
  if (!state.activeChatJid) {
    container.innerHTML = `
      <div class="empty-chat-state">
        <div class="brand-logo" style="width:56px;height:56px;margin:0 auto;border-radius:18px;">
          <i data-lucide="messages-square" style="width:28px;height:28px;"></i>
        </div>
        <h3>Select a conversation</h3>
        <p style="font-size:0.88rem;line-height:1.55;">
          Choose a chat from the sidebar or open Contacts to start messaging with your connected WhatsApp account.
        </p>
      </div>
    `;
    refreshIcons();
    return;
  }

  const chat = state.chats.find((c) => c.jid === state.activeChatJid);
  const isGroup = Boolean(chat?.is_group);
  const messages = state.messages || [];

  if (messages.length === 0) {
    container.innerHTML = `
      <div class="empty-chat-state">
        <i data-lucide="message-circle" style="width:36px;height:36px;color:var(--text-muted);"></i>
        <h3>No messages yet</h3>
        <p style="font-size:0.85rem;">Send a message below to start the conversation.</p>
      </div>
    `;
    refreshIcons();
    return;
  }

  let html = `
    <div style="text-align:center;margin-bottom:8px;">
      <button type="button" id="btn-load-older-msgs" class="btn-secondary" style="padding:5px 12px;font-size:0.76rem;">
        Load older messages
      </button>
    </div>`;
  let lastDate = '';
  for (const m of messages) {
    const label = formatDateLabel(m.timestamp);
    if (label !== lastDate) {
      html += `<div class="date-separator">${label}</div>`;
      lastDate = label;
    }
    html += renderMessageBubble(m, isGroup, state.selectedMessageIds.has(m.id));
  }

  container.innerHTML = html;
  container.scrollTop = container.scrollHeight;

  container.querySelector('#btn-load-older-msgs')?.addEventListener('click', () => {
    if (onLoadOlder) onLoadOlder(state.activeChatJid, Math.min(500, messages.length + 120));
  });

  container.querySelectorAll('[data-preview-url]').forEach((el) => {
    el.addEventListener('click', () => {
      onOpenMedia(el.dataset.previewUrl, el.dataset.previewType || 'image');
    });
  });

  container.querySelectorAll('[data-load-media]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const msgId = btn.dataset.loadMedia;
      btn.disabled = true;
      btn.textContent = 'Loading...';
      try {
        const updated = await api.downloadMessageMedia(msgId);
        const nextMsgs = store.state.messages.map((m) => (m.id === msgId ? updated : m));
        store.setState({ messages: nextMsgs });
      } catch (err) {
        showToast(err.message, 'error');
        btn.disabled = false;
        btn.textContent = 'Retry Load';
      }
    });
  });

  container.querySelectorAll('[data-action]').forEach((btn) => {
    btn.addEventListener('click', async (e) => {
      e.stopPropagation();
      const action = btn.dataset.action;
      const row = btn.closest('[data-msg-id]');
      const msgId = row?.dataset.msgId;
      const msg = messages.find((x) => x.id === msgId);
      if (!msg) return;

      if (action === 'reply') {
        store.setState({ replyTo: msg, editingMessage: null });
      } else if (action === 'copy') {
        await navigator.clipboard.writeText(msg.body || '');
        showToast('Copied to clipboard', 'success');
      } else if (action === 'edit') {
        store.setState({ editingMessage: msg, replyTo: null });
      } else if (action === 'delete') {
        try {
          await api.deleteMessage(msg.id);
        } catch (err) {
          showToast(err.message, 'error');
        }
      } else if (action === 'react') {
        const emoji = window.prompt('Enter reaction emoji (e.g. 👍, ❤️, 😂):', '👍');
        if (emoji !== null) {
          try {
            await api.reactMessage(msg.id, emoji.trim());
          } catch (err) {
            showToast(err.message, 'error');
          }
        }
      } else if (action === 'forward') {
        onOpenForward(msg);
      }
    });
  });

  refreshIcons();
}
