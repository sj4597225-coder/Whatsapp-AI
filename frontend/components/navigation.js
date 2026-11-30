import { store } from '../assets/js/store.js';
import { escapeHtml, initials, refreshIcons } from '../assets/js/utils.js';

export function renderNavigation(container, state, { onOpenSettings }) {
  const dev = state.connection?.device;
  const connState = state.connection?.state || 'disconnected';
  const myInitials = initials(dev?.push_name || dev?.phone || 'ME');

  container.innerHTML = `
    <div class="nav-group">
      <div class="brand-logo" title="PulseWA" style="width:40px;height:40px;margin-bottom:8px;">
        <i data-lucide="message-circle"></i>
      </div>
      <button class="nav-item ${state.navTab === 'chats' ? 'active' : ''}" data-nav="chats" title="Chats">
        <i data-lucide="messages-square"></i>
      </button>
      <button class="nav-item ${state.navTab === 'contacts' ? 'active' : ''}" data-nav="contacts" title="Contacts">
        <i data-lucide="users"></i>
      </button>
      <button class="nav-item ${state.navTab === 'archived' ? 'active' : ''}" data-nav="archived" title="Archived Chats">
        <i data-lucide="archive"></i>
      </button>
      <button class="nav-item ${state.navTab === 'automations' ? 'active' : ''}" data-nav="automations" title="Automations & Trigger Deck">
        <i data-lucide="zap"></i>
      </button>
    </div>

    <div class="nav-group">
      <button class="nav-item" id="nav-theme-toggle" title="Toggle Dark/Light Theme">
        <i data-lucide="${state.theme === 'dark' ? 'sun' : 'moon'}"></i>
      </button>
      <button class="nav-item" id="nav-settings-btn" title="Settings & Account">
        <i data-lucide="settings"></i>
      </button>
      <div class="nav-item" title="Status: ${escapeHtml(connState)}" style="cursor:default;">
        <span class="status-dot ${escapeHtml(connState)}" style="width:10px;height:10px;"></span>
      </div>
      <div class="avatar" title="${escapeHtml(dev?.push_name || dev?.phone || 'Connected Account')}"
           style="width:36px;height:36px;font-size:0.78rem;background:var(--accent);cursor:pointer;" id="nav-profile-btn">
        ${escapeHtml(myInitials)}
      </div>
    </div>
  `;

  container.querySelectorAll('[data-nav]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const tab = btn.dataset.nav;
      const patch = { navTab: tab };
      if (tab === 'archived') patch.chatFilter = 'archived';
      else if (tab === 'chats' && state.chatFilter === 'archived') patch.chatFilter = 'all';
      store.setState(patch);
    });
  });

  container.querySelector('#nav-theme-toggle')?.addEventListener('click', () => {
    const next = state.theme === 'dark' ? 'light' : 'dark';
    document.documentElement.setAttribute('data-theme', next);
    localStorage.setItem('pulsewa_theme', next);
    store.setState({ theme: next });
  });

  container.querySelector('#nav-settings-btn')?.addEventListener('click', onOpenSettings);
  container.querySelector('#nav-profile-btn')?.addEventListener('click', onOpenSettings);

  refreshIcons();
}
