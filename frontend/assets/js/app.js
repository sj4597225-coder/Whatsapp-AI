import { api } from './api.js';
import { store } from './store.js';
import { escapeHtml, refreshIcons, showToast } from './utils.js';
import { RealtimeClient } from './ws.js';
import { renderChatHeader } from '../../components/chatHeader.js';
import { renderChatSidebar } from '../../components/chatSidebar.js';
import { renderContactPanel } from '../../components/contactPanel.js';
import { openMediaViewer } from '../../components/mediaViewer.js';
import { renderMessageComposer } from '../../components/messageComposer.js';
import { renderMessageList } from '../../components/messageList.js';
import { renderNavigation } from '../../components/navigation.js';
import { renderQrLogin } from '../../components/qrLogin.js';
import { openSettingsModal } from '../../components/settingsModal.js';
import { openAutomationBuilder, renderAutomationsPage } from '../../components/automationsPage.js';

const qrView = document.getElementById('qr-view');
const appShell = document.getElementById('app-shell');
const leftNav = document.getElementById('left-nav');
const chatSidebar = document.getElementById('chat-sidebar');
const chatHeader = document.getElementById('chat-header');
const messageList = document.getElementById('message-list');
const messageComposer = document.getElementById('message-composer');
const contactPanel = document.getElementById('contact-panel');
const mediaModal = document.getElementById('media-viewer-modal');
const settingsModal = document.getElementById('settings-modal');
const forwardModal = document.getElementById('forward-modal');
const automationsView = document.getElementById('automations-view');
const automationModal = document.getElementById('automation-modal');
const chatMain = document.getElementById('chat-main');

document.documentElement.setAttribute('data-theme', store.state.theme);

let lastFilter = store.state.chatFilter;
let lastSearch = store.state.chatSearch;
let lastMsgSearch = store.state.messageSearch;
let lastPanelKey = '';

async function loadChats() {
  try {
    const chats = await api.listChats(store.state.chatFilter, store.state.chatSearch);
    store.setState({ chats });
  } catch (err) {
    console.error('loadChats error:', err);
  }
}

async function loadContacts() {
  try {
    const contacts = await api.listContacts(store.state.chatSearch);
    store.setState({ contacts });
  } catch (err) {
    console.error('loadContacts error:', err);
  }
}

async function loadAutomations() {
  try {
    const automations = await api.listAutomations();
    store.setState({ automations });
  } catch (err) {
    console.error('loadAutomations error:', err);
  }
}

async function loadMessages(chatJid, search = '', limit = 100, refresh = false) {
  if (!chatJid) return;
  try {
    const messages = await api.listMessages(chatJid, search, limit, refresh);
    store.setState({ messages });
  } catch (err) {
    console.error('loadMessages error:', err);
  }
}

async function selectChat(chatJid) {
  store.setState({ activeChatJid: chatJid, replyTo: null, editingMessage: null, messageSearch: '' });
  await loadMessages(chatJid);
  api.markChatRead(chatJid).catch(() => {});

  const chat = store.state.chats.find((c) => c.jid === chatJid);
  if (chat && !chat.avatar_url) {
    api.getAvatar(chatJid).then((res) => {
      if (res?.avatar_url) {
        const nextChats = store.state.chats.map((c) =>
          c.jid === chatJid ? { ...c, avatar_url: res.avatar_url } : c
        );
        store.setState({ chats: nextChats });
      }
    }).catch(() => {});
  }
}

function openForwardModal(msg) {
  const chats = store.state.chats || [];
  forwardModal.classList.remove('hidden');
  forwardModal.innerHTML = `
    <div class="modal-card" style="max-width:420px;">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;">
        <h3>Forward Message</h3>
        <button class="icon-btn" id="btn-close-forward"><i data-lucide="x"></i></button>
      </div>
      <div style="max-height:300px;overflow-y:auto;display:flex;flex-direction:column;gap:8px;margin-bottom:14px;">
        ${chats
          .map(
            (c) => `
            <label style="display:flex;align-items:center;gap:10px;padding:6px;border-radius:8px;cursor:pointer;">
              <input type="checkbox" value="${escapeHtml(c.jid)}" class="fwd-target-cb" />
              <span>${escapeHtml(c.name || c.jid)}</span>
            </label>`
          )
          .join('')}
      </div>
      <button id="btn-confirm-forward" class="btn-primary" style="width:100%;justify-content:center;">Forward</button>
    </div>
  `;
  forwardModal.querySelector('#btn-close-forward')?.addEventListener('click', () => forwardModal.classList.add('hidden'));
  forwardModal.querySelector('#btn-confirm-forward')?.addEventListener('click', async () => {
    const targets = Array.from(forwardModal.querySelectorAll('.fwd-target-cb:checked')).map((el) => el.value);
    if (!targets.length) return;
    try {
      await api.forwardMessage(msg.id, targets);
      showToast(`Forwarded to ${targets.length} chat(s)`, 'success');
      forwardModal.classList.add('hidden');
    } catch (err) {
      showToast(err.message, 'error');
    }
  });
  refreshIcons();
}

function render(state) {
  const isConnected = state.connection?.state === 'connected';
  if (!isConnected) {
    qrView.classList.remove('hidden');
    appShell.classList.add('hidden');
    renderQrLogin(qrView, state.connection);
    return;
  }

  qrView.classList.add('hidden');
  appShell.classList.remove('hidden');

  renderNavigation(leftNav, state, {
    onOpenSettings: () => openSettingsModal(settingsModal, store.state),
  });

  const isAutomations = state.navTab === 'automations';
  if (isAutomations) {
    chatSidebar.classList.add('hidden');
    chatMain.classList.add('hidden');
    contactPanel.classList.add('hidden');
    automationsView.classList.remove('hidden');
    appShell.style.gridTemplateColumns = '68px 1fr';
    renderAutomationsPage(automationsView, state, {
      onOpenBuilder: (existing) => openAutomationBuilder(automationModal, store.state, existing),
    });
    return;
  }

  automationsView.classList.add('hidden');
  chatSidebar.classList.remove('hidden');
  chatMain.classList.remove('hidden');
  appShell.style.gridTemplateColumns = '';

  renderChatSidebar(chatSidebar, state, { onSelectChat: selectChat });
  renderChatHeader(chatHeader, state);
  renderMessageList(messageList, state, {
    onOpenMedia: (url, type) => openMediaViewer(mediaModal, url, type),
    onOpenForward: openForwardModal,
    onLoadOlder: (jid, nextLimit) => loadMessages(jid, state.messageSearch, nextLimit, true),
  });
  renderMessageComposer(messageComposer, state);

  const panelKey = `${state.activeChatJid || ''}:${state.showInfoPanel}`;
  if (panelKey !== lastPanelKey) {
    lastPanelKey = panelKey;
    renderContactPanel(contactPanel, state, {
      onOpenMedia: (url, type) => openMediaViewer(mediaModal, url, type),
    });
  }
}

store.subscribe((state) => {
  if (state.chatFilter !== lastFilter || state.chatSearch !== lastSearch) {
    lastFilter = state.chatFilter;
    lastSearch = state.chatSearch;
    if (state.navTab === 'contacts') loadContacts();
    else loadChats();
  }
  if (state.messageSearch !== lastMsgSearch && state.activeChatJid) {
    lastMsgSearch = state.messageSearch;
    loadMessages(state.activeChatJid, state.messageSearch);
  }
  render(state);
});

const wsClient = new RealtimeClient((event, data) => {
  if (event === 'connection') {
    const wasConnected = store.state.connection?.state === 'connected';
    store.setState({ connection: data });
    if (data.state === 'connected' && !wasConnected) {
      loadChats();
      loadContacts();
      loadAutomations();
      if (window.gsap) {
        requestAnimationFrame(() => {
          window.gsap.from('.left-nav, .chat-sidebar, .chat-main', {
            opacity: 0,
            y: 12,
            duration: 0.45,
            stagger: 0.06,
            ease: 'power3.out',
            clearProps: 'transform,opacity',
          });
        });
      }
    }
  } else if (event === 'sync_completed') {
    loadChats();
    loadContacts();
  } else if (event === 'message') {
    if (data.chat_jid === store.state.activeChatJid) {
      const existingIdx = store.state.messages.findIndex((m) => m.id === data.id);
      const nextMsgs = [...store.state.messages];
      if (existingIdx >= 0) nextMsgs[existingIdx] = data;
      else nextMsgs.push(data);
      store.setState({ messages: nextMsgs });
    }
    // Update chat preview in-place without triggering a full 500+ chat HTTP reload
    const nextChats = [...store.state.chats];
    const cIdx = nextChats.findIndex((c) => c.jid === data.chat_jid);
    if (cIdx >= 0) {
      nextChats[cIdx] = {
        ...nextChats[cIdx],
        last_message_id: data.id,
        last_message_preview: data.body || `[${data.message_type}]`,
        last_message_at: data.timestamp,
      };
      store.setState({ chats: nextChats });
    } else {
      loadChats();
    }
  } else if (event === 'chat_updated') {
    const chats = [...store.state.chats];
    const idx = chats.findIndex((c) => c.jid === data.jid);
    if (idx >= 0) chats[idx] = data;
    else chats.unshift(data);
    store.setState({ chats });
  } else if (event === 'receipt') {
    if (data.chat_jid === store.state.activeChatJid) {
      const idSet = new Set(data.message_ids || []);
      const nextMsgs = store.state.messages.map((m) => (idSet.has(m.id) ? { ...m, status: data.status } : m));
      store.setState({ messages: nextMsgs });
    }
  } else if (event === 'presence') {
    store.setState({
      typingByChat: { ...store.state.typingByChat, [data.chat_jid]: data.state },
    });
  }
});

async function bootstrap() {
  try {
    const status = await api.getStatus();
    store.setState({ connection: status });
    if (status.state === 'connected') {
      await Promise.all([loadChats(), loadContacts(), loadAutomations()]);
    }
  } catch (err) {
    showToast('Failed to reach backend server', 'error');
  }
  wsClient.connect();
}

bootstrap();
