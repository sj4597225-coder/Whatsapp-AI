import { api } from '../assets/js/api.js';
import { store } from '../assets/js/store.js';
import { avatarColor, escapeHtml, initials, refreshIcons, showToast } from '../assets/js/utils.js';

export function renderChatHeader(container, state) {
  const chat = state.chats.find((c) => c.jid === state.activeChatJid);
  if (!chat) {
    container.classList.add('hidden');
    return;
  }
  container.classList.remove('hidden');

  const typing = state.typingByChat[chat.jid];
  const subText = typing && typing !== 'paused'
    ? (typing === 'recording' ? 'recording audio...' : 'typing...')
    : (chat.is_group ? `${chat.participant_count || ''} participants` : chat.jid.split('@')[0]);

  container.innerHTML = `
    <div class="chat-header-left">
      <div class="avatar" style="width:40px;height:40px;background:${avatarColor(chat.jid)}">
        ${chat.avatar_url ? `<img src="${escapeHtml(chat.avatar_url)}" alt="" />` : escapeHtml(initials(chat.name || chat.jid))}
      </div>
      <div style="min-width:0;">
        <div class="chat-header-title">${escapeHtml(chat.name || chat.jid)}</div>
        <div class="chat-header-sub">${escapeHtml(subText)}</div>
      </div>
    </div>

    <div class="chat-header-actions">
      ${
        state.showSearchBar
          ? `<div class="search-box" style="padding:5px 10px;width:220px;">
               <input id="in-chat-search" type="text" placeholder="Search & press Enter..." value="${escapeHtml(state.messageSearch)}" />
               ${state.messageSearch ? '<button class="icon-btn" id="btn-clear-msg-search" style="width:22px;height:22px;" title="Clear"><i data-lucide="x" style="width:13px;height:13px;"></i></button>' : ''}
             </div>`
          : ''
      }
      <button class="ai-takeover-btn ${chat.ai_takeover ? 'active' : ''}" id="btn-ai-takeover"
              title="Toggle AI auto-reply for this conversation only">
        <i data-lucide="bot" style="width:15px;height:15px;"></i>
        <span>${chat.ai_takeover ? 'AI Active' : 'AI Takeover'}</span>
      </button>
      <button class="ai-mood-btn roast ${chat.ai_takeover && chat.ai_persona === 'roast' ? 'active' : ''}" id="btn-ai-roast"
              title="Roast Mode — savage witty banter">
        <span>🔥 Roast</span>
      </button>
      <button class="ai-mood-btn flood ${chat.ai_takeover && chat.ai_persona === 'flood' ? 'active' : ''}" id="btn-ai-flood"
              title="Flood Mode — pyaar bhari baatein">
        <span>❤️ Pyaar</span>
      </button>
      <button class="icon-btn ${state.showSearchBar ? 'active' : ''}" id="btn-toggle-search" title="Search in conversation">
        <i data-lucide="search"></i>
      </button>
      <button class="icon-btn ${chat.is_pinned ? 'active' : ''}" id="btn-pin-chat" title="${chat.is_pinned ? 'Unpin' : 'Pin'} conversation">
        <i data-lucide="pin"></i>
      </button>
      <button class="icon-btn ${chat.is_favorite ? 'active' : ''}" id="btn-fav-chat" title="Favorite">
        <i data-lucide="star"></i>
      </button>
      <button class="icon-btn disabled-cap" title="Voice calls are not supported by WhatsApp Web multi-device protocol">
        <i data-lucide="phone"></i>
      </button>
      <button class="icon-btn disabled-cap" title="Video calls are not supported by WhatsApp Web multi-device protocol">
        <i data-lucide="video"></i>
      </button>
      <button class="icon-btn ${state.showInfoPanel ? 'active' : ''}" id="btn-toggle-info" title="Conversation Info">
        <i data-lucide="panel-right"></i>
      </button>
    </div>
  `;

  container.querySelector('#btn-ai-takeover')?.addEventListener('click', async () => {
    try {
      const next = !chat.ai_takeover;
      await api.updateChat(chat.jid, { ai_takeover: next });
      showToast(
        next ? `AI Takeover enabled for ${chat.name || chat.jid}` : `AI Takeover disabled`,
        next ? 'success' : 'info'
      );
    } catch (e) {
      showToast(e.message, 'error');
    }
  });

  container.querySelector('#btn-ai-roast')?.addEventListener('click', async () => {
    try {
      const isAlreadyRoast = chat.ai_takeover && chat.ai_persona === 'roast';
      const nextPersona = isAlreadyRoast ? 'normal' : 'roast';
      await api.updateChat(chat.jid, { ai_takeover: true, ai_persona: nextPersona });
      showToast(
        nextPersona === 'roast' ? '🔥 Roast Mode ON for this chat!' : 'Switched to Normal AI mode',
        'success'
      );
    } catch (e) {
      showToast(e.message, 'error');
    }
  });

  container.querySelector('#btn-ai-flood')?.addEventListener('click', async () => {
    try {
      const isAlreadyFlood = chat.ai_takeover && chat.ai_persona === 'flood';
      const nextPersona = isAlreadyFlood ? 'normal' : 'flood';
      await api.updateChat(chat.jid, { ai_takeover: true, ai_persona: nextPersona });
      showToast(
        nextPersona === 'flood' ? '❤️ Pyaar / Flood Mode ON for this chat!' : 'Switched to Normal AI mode',
        'success'
      );
    } catch (e) {
      showToast(e.message, 'error');
    }
  });

  container.querySelector('#btn-toggle-search')?.addEventListener('click', () => {
    store.setState({ showSearchBar: !state.showSearchBar, messageSearch: '' });
  });

  container.querySelector('#in-chat-search')?.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      store.setState({ messageSearch: e.target.value });
    }
  });
  container.querySelector('#btn-clear-msg-search')?.addEventListener('click', () => {
    store.setState({ messageSearch: '' });
  });

  container.querySelector('#btn-pin-chat')?.addEventListener('click', async () => {
    try {
      await api.updateChat(chat.jid, { is_pinned: !chat.is_pinned });
    } catch (e) {
      showToast(e.message, 'error');
    }
  });

  container.querySelector('#btn-fav-chat')?.addEventListener('click', async () => {
    try {
      await api.updateChat(chat.jid, { is_favorite: !chat.is_favorite });
    } catch (e) {
      showToast(e.message, 'error');
    }
  });

  container.querySelector('#btn-toggle-info')?.addEventListener('click', () => {
    store.setState({ showInfoPanel: !state.showInfoPanel });
  });

  refreshIcons();
}
