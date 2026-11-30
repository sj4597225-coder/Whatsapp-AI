class Store {
  constructor() {
    this.state = {
      connection: {
        state: 'disconnected',
        qr_data_url: null,
        qr_expires_at: null,
        device: null,
        error_message: null,
        has_saved_session: false,
        capabilities: {},
      },
      navTab: 'chats', // chats, contacts, archived
      chatFilter: 'all', // all, unread, favorites, groups, archived
      chatSearch: '',
      chats: [],
      contacts: [],
      automations: [],
      activeChatJid: null,
      messages: [],
      messageSearch: '',
      showSearchBar: false,
      showInfoPanel: true,
      replyTo: null,
      editingMessage: null,
      selectedMessageIds: new Set(),
      typingByChat: {}, // chatJid -> state
      theme: localStorage.getItem('pulsewa_theme') || 'dark',
    };
    this.listeners = new Set();
  }

  subscribe(fn) {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }

  setState(patch) {
    this.state = { ...this.state, ...patch };
    for (const fn of this.listeners) {
      fn(this.state);
    }
  }
}

export const store = new Store();
