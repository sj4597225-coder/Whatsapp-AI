import { api } from '../assets/js/api.js';
import { store } from '../assets/js/store.js';
import { avatarColor, escapeHtml, formatTime, initials, refreshIcons, showToast } from '../assets/js/utils.js';

export function renderChatSidebar(container, state, { onSelectChat }) {
  const isContacts = state.navTab === 'contacts';

  if (isContacts) {
    const contacts = state.contacts || [];
    container.innerHTML = `
      <div class="sidebar-header">
        <div class="sidebar-title-row">
          <h2>Contacts</h2>
          <button class="icon-btn" id="btn-sync-contacts" title="Sync Contacts">
            <i data-lucide="refresh-cw"></i>
          </button>
        </div>
        <div class="search-box">
          <i data-lucide="search" style="width:16px;height:16px;color:var(--text-muted);"></i>
          <input id="contact-search-input" type="text" placeholder="Search contacts & press Enter..." value="${escapeHtml(state.chatSearch)}" />
          ${state.chatSearch ? '<button class="icon-btn" id="btn-clear-contact-search" style="width:24px;height:24px;" title="Clear"><i data-lucide="x" style="width:14px;height:14px;"></i></button>' : ''}
        </div>
      </div>
      <div class="chat-list">
        ${
          contacts.length === 0
            ? '<p style="padding:20px;text-align:center;color:var(--text-muted);font-size:0.85rem;">No contacts synced yet. Click sync above.</p>'
            : contacts
                .map((c) => {
                  const displayName = c.name || c.push_name || c.phone || c.jid;
                  return `
                    <div class="chat-item" data-contact-jid="${escapeHtml(c.jid)}">
                      <div class="avatar" style="background:${avatarColor(c.jid)}">
                        ${c.avatar_url ? `<img src="${escapeHtml(c.avatar_url)}" alt="" onerror="this.remove()" />` : escapeHtml(initials(displayName))}
                      </div>
                      <div class="chat-meta">
                        <div class="chat-top">
                          <span class="chat-name">${escapeHtml(displayName)}</span>
                        </div>
                        <div class="chat-bottom">
                          <span class="chat-preview">${escapeHtml(c.phone || c.jid)}</span>
                        </div>
                      </div>
                    </div>`;
                })
                .join('')
        }
      </div>
    `;

    container.querySelector('#btn-sync-contacts')?.addEventListener('click', async () => {
      try {
        const list = await api.syncContacts();
        store.setState({ contacts: list });
        showToast(`Synced ${list.length} contacts`, 'success');
      } catch (e) {
        showToast(e.message, 'error');
      }
    });

    const input = container.querySelector('#contact-search-input');
    input?.addEventListener('keydown', async (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        const q = e.target.value;
        store.setState({ chatSearch: q });
        const list = await api.listContacts(q);
        store.setState({ contacts: list });
      }
    });
    container.querySelector('#btn-clear-contact-search')?.addEventListener('click', async () => {
      store.setState({ chatSearch: '' });
      const list = await api.listContacts('');
      store.setState({ contacts: list });
    });

    container.querySelectorAll('[data-contact-jid]').forEach((el) => {
      el.addEventListener('click', () => {
        store.setState({ navTab: 'chats' });
        onSelectChat(el.dataset.contactJid);
      });
    });

    refreshIcons();
    return;
  }

  const filters = [
    { id: 'all', label: 'All' },
    { id: 'unread', label: 'Unread' },
    { id: 'favorites', label: 'Favorites' },
    { id: 'groups', label: 'Groups' },
    { id: 'archived', label: 'Archived' },
  ];

  const chats = state.chats || [];
  container.innerHTML = `
    <div class="sidebar-header">
      <div class="sidebar-title-row">
        <h2>${state.chatFilter === 'archived' ? 'Archived' : 'Chats'}</h2>
        <div style="display:flex;align-items:center;gap:6px;">
          <span style="font-size:0.75rem;color:var(--text-muted);">${chats.length}</span>
          <button class="icon-btn" id="btn-refresh-chats" title="Refresh & Sync Chats">
            <i data-lucide="refresh-cw" style="width:16px;height:16px;"></i>
          </button>
        </div>
      </div>
      <div class="search-box">
        <i data-lucide="search" style="width:16px;height:16px;color:var(--text-muted);"></i>
        <input id="chat-search-input" type="text" placeholder="Search chats & press Enter..." value="${escapeHtml(state.chatSearch)}" />
        ${state.chatSearch ? '<button class="icon-btn" id="btn-clear-chat-search" style="width:24px;height:24px;" title="Clear"><i data-lucide="x" style="width:14px;height:14px;"></i></button>' : ''}
      </div>
      <div class="filter-tabs">
        ${filters
          .map(
            (f) =>
              `<button class="filter-tab ${state.chatFilter === f.id ? 'active' : ''}" data-filter="${f.id}">${f.label}</button>`
          )
          .join('')}
      </div>
    </div>
    <div class="chat-list">
      ${
        chats.length === 0
          ? '<p style="padding:24px;text-align:center;color:var(--text-muted);font-size:0.85rem;">No conversations found.</p>'
          : chats
              .map((c) => {
                const isActive = c.jid === state.activeChatJid;
                const typing = state.typingByChat[c.jid];
                const preview = typing && typing !== 'paused'
                  ? (typing === 'recording' ? 'recording audio...' : 'typing...')
                  : (c.last_message_preview || 'No messages yet');
                return `
                  <div class="chat-item ${isActive ? 'active' : ''}" data-chat-jid="${escapeHtml(c.jid)}">
                    <div class="avatar" style="background:${avatarColor(c.jid)}">
                      ${c.avatar_url ? `<img src="${escapeHtml(c.avatar_url)}" alt="" />` : escapeHtml(initials(c.name || c.jid))}
                    </div>
                    <div class="chat-meta">
                      <div class="chat-top">
                        <span class="chat-name">${c.is_pinned ? '📌 ' : ''}${c.ai_takeover ? '<span class="ai-mini-badge" title="AI Takeover Active">AI</span> ' : ''}${escapeHtml(c.name || c.jid)}</span>
                        <span class="chat-time">${formatTime(c.last_message_at)}</span>
                      </div>
                      <div class="chat-bottom">
                        <span class="chat-preview" style="${typing && typing !== 'paused' ? 'color:var(--accent);font-weight:500;' : ''}">${escapeHtml(preview)}</span>
                        ${c.unread_count > 0 ? `<span class="unread-badge">${c.unread_count}</span>` : ''}
                      </div>
                    </div>
                  </div>`;
              })
              .join('')
      }
    </div>
  `;

  container.querySelector('#btn-refresh-chats')?.addEventListener('click', async () => {
    try {
      await api.syncChats();
      const list = await api.listChats(state.chatFilter, state.chatSearch);
      store.setState({ chats: list });
      showToast(`Synced ${list.length} chats`, 'success');
    } catch (e) {
      showToast(e.message, 'error');
    }
  });

  container.querySelector('#chat-search-input')?.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      store.setState({ chatSearch: e.target.value });
    }
  });
  container.querySelector('#btn-clear-chat-search')?.addEventListener('click', () => {
    store.setState({ chatSearch: '' });
  });

  container.querySelectorAll('[data-filter]').forEach((btn) => {
    btn.addEventListener('click', () => {
      store.setState({ chatFilter: btn.dataset.filter });
    });
  });

  container.querySelectorAll('[data-chat-jid]').forEach((el) => {
    el.addEventListener('click', () => onSelectChat(el.dataset.chatJid));
  });

  refreshIcons();
}
