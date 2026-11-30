function getToken() {
  return localStorage.getItem('pulsewa_token') || '';
}

async function request(path, options = {}) {
  const headers = new Headers(options.headers || {});
  const token = getToken();
  if (token) headers.set('X-App-Token', token);
  if (!(options.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  const res = await fetch(path, { ...options, headers });
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      msg = data.detail || msg;
    } catch (_) {}
    throw new Error(msg);
  }
  return res.json();
}

export const api = {
  // Connection
  getStatus: () => request('/api/connection/status'),
  connect: () => request('/api/connection/connect', { method: 'POST' }),
  refreshQr: () => request('/api/connection/refresh-qr', { method: 'POST' }),
  disconnect: () => request('/api/connection/disconnect', { method: 'POST' }),
  logout: () => request('/api/connection/logout', { method: 'POST' }),
  getCapabilities: () => request('/api/connection/capabilities'),

  // Chats
  listChats: (filter = 'all', search = '') => {
    const params = new URLSearchParams({ filter });
    if (search) params.set('search', search);
    return request(`/api/chats?${params.toString()}`);
  },
  syncChats: () => request('/api/chats/sync', { method: 'POST' }),
  updateChat: (jid, payload) =>
    request(`/api/chats/${encodeURIComponent(jid)}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  markChatRead: (jid) => request(`/api/chats/${encodeURIComponent(jid)}/read`, { method: 'POST' }),

  // Messages
  listMessages: (jid, search = '', limit = 100, refresh = false) => {
    const params = new URLSearchParams({ limit: String(limit) });
    if (search) params.set('search', search);
    if (refresh) params.set('refresh', 'true');
    return request(`/api/messages/${encodeURIComponent(jid)}?${params.toString()}`);
  },
  sendMessage: (chat_jid, body, reply_to_id = null) =>
    request('/api/messages/send', {
      method: 'POST',
      body: JSON.stringify({ chat_jid, body, reply_to_id }),
    }),
  editMessage: (id, body) =>
    request(`/api/messages/${encodeURIComponent(id)}/edit`, {
      method: 'POST',
      body: JSON.stringify({ body }),
    }),
  deleteMessage: (id) =>
    request(`/api/messages/${encodeURIComponent(id)}/delete`, { method: 'POST' }),
  reactMessage: (id, emoji) =>
    request(`/api/messages/${encodeURIComponent(id)}/react`, {
      method: 'POST',
      body: JSON.stringify({ emoji }),
    }),
  forwardMessage: (id, target_chat_jids) =>
    request(`/api/messages/${encodeURIComponent(id)}/forward`, {
      method: 'POST',
      body: JSON.stringify({ target_chat_jids }),
    }),
  sendTyping: (jid, isTyping = true) =>
    request(`/api/messages/typing/${encodeURIComponent(jid)}?is_typing=${isTyping}`, {
      method: 'POST',
    }),

  // Media with upload progress
  uploadMedia: (chatJid, file, caption = '', isVoice = false, onProgress = null) =>
    new Promise((resolve, reject) => {
      const form = new FormData();
      form.append('chat_jid', chatJid);
      form.append('caption', caption);
      form.append('is_voice', String(isVoice));
      form.append('file', file);

      const xhr = new XMLHttpRequest();
      xhr.open('POST', '/api/media/upload');
      const token = getToken();
      if (token) xhr.setRequestHeader('X-App-Token', token);

      xhr.upload.onprogress = (e) => {
        if (e.lengthComputable && onProgress) {
          onProgress(Math.round((e.loaded / e.total) * 100));
        }
      };
      xhr.onload = () => {
        if (xhr.status >= 200 && xhr.status < 300) {
          resolve(JSON.parse(xhr.responseText));
        } else {
          try {
            const err = JSON.parse(xhr.responseText);
            reject(new Error(err.detail || 'Upload failed'));
          } catch {
            reject(new Error(`Upload failed (${xhr.status})`));
          }
        }
      };
      xhr.onerror = () => reject(new Error('Network error during upload'));
      xhr.send(form);
    }),
  listChatMedia: (jid) => request(`/api/media/chat/${encodeURIComponent(jid)}`),
  downloadMessageMedia: (messageId) =>
    request(`/api/media/download/${encodeURIComponent(messageId)}`, { method: 'POST' }),

  // Contacts & Groups
  listContacts: (search = '') => {
    const params = search ? `?search=${encodeURIComponent(search)}` : '';
    return request(`/api/contacts${params}`);
  },
  syncContacts: () => request('/api/contacts/sync', { method: 'POST' }),
  getContact: (jid) => request(`/api/contacts/${encodeURIComponent(jid)}`),
  getAvatar: (jid) => request(`/api/contacts/${encodeURIComponent(jid)}/avatar`),
  blockContact: (jid, block) =>
    request(`/api/contacts/${encodeURIComponent(jid)}/block`, {
      method: 'POST',
      body: JSON.stringify({ block }),
    }),
  getGroupInfo: (jid) => request(`/api/groups/${encodeURIComponent(jid)}`),

  // Settings
  getPrivacy: () => request('/api/settings/privacy'),
  updateProfile: (payload) =>
    request('/api/settings/profile', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // Automations
  listAutomations: () => request('/api/automations'),
  createAutomation: (payload) =>
    request('/api/automations', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateAutomation: (id, payload) =>
    request(`/api/automations/${encodeURIComponent(id)}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deleteAutomation: (id) =>
    request(`/api/automations/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  triggerAutomation: (id) =>
    request(`/api/automations/${encodeURIComponent(id)}/trigger`, { method: 'POST' }),
};
