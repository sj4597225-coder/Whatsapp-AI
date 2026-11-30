const path = require('path');
const fs = require('fs');
const http = require('http');
const express = require('express');
const { WebSocketServer } = require('ws');
const QRCode = require('qrcode');
const { Client, LocalAuth, MessageMedia } = require('whatsapp-web.js');

const PORT = parseInt(process.env.BRIDGE_PORT || '8765', 10);
const DATA_PATH = path.resolve(process.env.WWEBJS_DATA_PATH || path.join(__dirname, '..', 'data', 'wwebjs_auth'));
const HEADLESS = process.env.WWEBJS_HEADLESS !== 'false';

fs.mkdirSync(DATA_PATH, { recursive: true });

const app = express();
app.use(express.json({ limit: '10mb' }));

const server = http.createServer(app);
const wss = new WebSocketServer({ server, path: '/events' });

let state = 'disconnected';
let qrDataUrl = null;
let deviceInfo = null;
let errorMessage = null;
let client = null;
let isStarting = false;

function broadcast(event, data) {
  const payload = JSON.stringify({ event, data });
  for (const ws of wss.clients) {
    if (ws.readyState === 1) {
      ws.send(payload);
    }
  }
}

function setState(nextState, extra = {}) {
  state = nextState;
  if (nextState !== 'waiting_for_qr') {
    qrDataUrl = null;
  } else if (extra.qr_data_url !== undefined) {
    qrDataUrl = extra.qr_data_url;
  }
  if (extra.device !== undefined) deviceInfo = extra.device;
  if (extra.error_message !== undefined) errorMessage = extra.error_message;
  else if (nextState === 'connected') errorMessage = null;

  broadcast('connection', getStatusPayload());
}

function hasSavedSession() {
  try {
    return fs.existsSync(DATA_PATH) && fs.readdirSync(DATA_PATH).length > 0;
  } catch {
    return false;
  }
}

function getStatusPayload() {
  return {
    state,
    qr_data_url: qrDataUrl,
    device: deviceInfo,
    error_message: errorMessage,
    has_saved_session: hasSavedSession(),
  };
}

function mapAck(ack) {
  if (ack >= 3) return 'read';
  if (ack === 2) return 'delivered';
  if (ack === 1) return 'sent';
  if (ack < 0) return 'failed';
  return 'sent';
}

function serializeMessage(msg) {
  const chatJid = msg.fromMe ? msg.to : msg.from;
  const senderJid = msg.author || msg.from || '';
  const typeMap = {
    chat: 'text',
    image: 'image',
    video: 'video',
    audio: 'audio',
    ptt: 'voice',
    document: 'document',
    sticker: 'sticker',
  };
  return {
    id: msg.id && msg.id._serialized ? msg.id._serialized : String(msg.id || ''),
    chat_jid: chatJid,
    sender_jid: senderJid,
    sender_name: msg._data && msg._data.notifyName ? msg._data.notifyName : null,
    from_me: Boolean(msg.fromMe),
    message_type: typeMap[msg.type] || msg.type || 'text',
    body: msg.body || (msg.type === 'call_log' ? 'Voice/Video Call' : msg.type === 'location' ? 'Shared Location' : msg.type === 'vcard' ? 'Shared Contact' : msg.type === 'revoked' ? 'This message was deleted' : ''),
    timestamp: msg.timestamp ? new Date(msg.timestamp * 1000).toISOString() : new Date().toISOString(),
    status: mapAck(msg.ack),
    is_forwarded: Boolean(msg.isForwarded),
    has_media: Boolean(msg.hasMedia),
    media_mime: msg._data && msg._data.mimetype ? msg._data.mimetype : null,
    media_filename: msg._data && msg._data.filename ? msg._data.filename : null,
    media_size: msg._data && msg._data.size ? Number(msg._data.size) : null,
    reply_to_id: msg.hasQuotedMsg && msg._data && msg._data.quotedStanzaID ? msg._data.quotedStanzaID : null,
    reply_to_body: msg._data && msg._data.quotedMsg && msg._data.quotedMsg.body ? msg._data.quotedMsg.body : null,
  };
}

function serializeChat(chat) {
  const lastMsg = chat.lastMessage ? serializeMessage(chat.lastMessage) : null;
  return {
    jid: chat.id._serialized,
    name: chat.name || chat.id.user || chat.id._serialized,
    is_group: Boolean(chat.isGroup),
    unread_count: Number(chat.unreadCount || 0),
    is_archived: Boolean(chat.archived),
    is_pinned: Boolean(chat.pinned),
    is_muted: Boolean(chat.isMuted),
    last_message_id: lastMsg ? lastMsg.id : null,
    last_message_preview: lastMsg ? (lastMsg.body || `[${lastMsg.message_type}]`) : null,
    last_message_at: chat.timestamp ? new Date(chat.timestamp * 1000).toISOString() : (lastMsg ? lastMsg.timestamp : null),
    participant_count: chat.groupMetadata && Array.isArray(chat.groupMetadata.participants) ? chat.groupMetadata.participants.length : 0,
    group_topic: chat.groupMetadata && chat.groupMetadata.desc ? chat.groupMetadata.desc : null,
  };
}

function serializeContacts(contacts) {
  const seen = new Set();
  const out = [];
  for (const c of contacts || []) {
    const jid = c.id && c.id._serialized ? c.id._serialized : '';
    if (!jid || c.isGroup || jid === 'status@broadcast' || seen.has(jid)) continue;
    if (!c.isWAContact && !c.isMyContact && !jid.endsWith('@c.us') && !jid.endsWith('@lid')) continue;
    seen.add(jid);
    out.push({
      jid,
      phone: c.number || (c.id && c.id.user) || '',
      name: c.name || c.shortName || null,
      push_name: c.pushname || null,
      is_business: Boolean(c.isBusiness),
      is_blocked: Boolean(c.isBlocked),
    });
  }
  return out;
}

async function scrollChatListToLoadAll(c) {
  const page = c.pupPage;
  if (!page) return;
  try {
    let prevHeight = 0;
    let stableRounds = 0;
    for (let i = 0; i < 25; i++) {
      const currHeight = await page.evaluate(() => {
        const pane = document.querySelector('#pane-side');
        if (!pane) return 0;
        pane.scrollTop = pane.scrollHeight;
        return pane.scrollHeight;
      });
      await new Promise((r) => setTimeout(r, 700));
      if (currHeight > 0 && currHeight === prevHeight) {
        stableRounds += 1;
        if (stableRounds >= 3) break;
      } else {
        stableRounds = 0;
      }
      prevHeight = currHeight;
    }
    await page.evaluate(() => {
      const pane = document.querySelector('#pane-side');
      if (pane) pane.scrollTop = 0;
    });
  } catch (err) {
    console.warn('scrollChatListToLoadAll note:', err.message);
  }
}

async function fetchAvatarsInBackground(c, jids) {
  const batch = [];
  for (const jid of jids) {
    try {
      const url = await withTimeout(c.getProfilePicUrl(jid), 4000, 'getProfilePicUrl');
      if (url) batch.push({ jid, avatar_url: url });
    } catch (_) {}
    if (batch.length >= 15) {
      broadcast('avatars_batch', batch.splice(0, batch.length));
    }
  }
  if (batch.length > 0) {
    broadcast('avatars_batch', batch);
  }
}

function createClient() {
  const c = new Client({
    authStrategy: new LocalAuth({ dataPath: DATA_PATH }),
    puppeteer: {
      headless: HEADLESS,
      args: [
        '--no-sandbox',
        '--disable-setuid-sandbox',
        '--disable-dev-shm-usage',
        '--disable-gpu',
      ],
    },
  });

  c.on('qr', async (qr) => {
    try {
      const dataUrl = await QRCode.toDataURL(qr, { width: 280, margin: 2 });
      setState('waiting_for_qr', { qr_data_url: dataUrl, error_message: null });
    } catch (err) {
      console.error('QR generation error:', err);
    }
  });

  c.on('authenticated', () => {
    setState('authenticating', { error_message: null });
  });

  c.on('auth_failure', (msg) => {
    setState('auth_failed', { error_message: msg || 'Authentication failed' });
  });

  c.on('ready', async () => {
    const info = c.info || {};
    const meJid = info.wid ? info.wid._serialized : null;
    const dev = {
      jid: meJid,
      phone: info.wid ? info.wid.user : null,
      push_name: info.pushname || null,
      platform: 'WhatsApp Web (Chromium)',
      device_name: 'PulseWA Chromium Bridge',
    };
    setState('connected', { device: dev, error_message: null });

    try {
      // Scroll WhatsApp Web's chat pane so all lazy-loaded conversations sync into Store
      await scrollChatListToLoadAll(c);
      const chats = await c.getChats();
      broadcast('chats_snapshot', chats.map(serializeChat));

      const contacts = await c.getContacts();
      broadcast('contacts_snapshot', serializeContacts(contacts));

      broadcast('sync_completed', { count: chats.length, contacts: contacts.length });

      // Background-fetch profile pictures for top 80 chats without blocking ready
      fetchAvatarsInBackground(c, chats.slice(0, 80).map((ch) => ch.id._serialized));
    } catch (err) {
      console.error('Initial full sync error:', err);
    }
  });

  c.on('disconnected', (reason) => {
    setState('connection_lost', { error_message: String(reason || 'Disconnected') });
  });

  c.on('message_create', (msg) => {
    if (msg.from === 'status@broadcast' || msg.to === 'status@broadcast') return;
    broadcast('message', serializeMessage(msg));
  });

  c.on('message_ack', (msg, ack) => {
    const serialized = serializeMessage(msg);
    broadcast('receipt', {
      chat_jid: serialized.chat_jid,
      message_ids: [serialized.id],
      status: mapAck(ack),
    });
  });

  c.on('message_revoke_everyone', (_after, before) => {
    if (!before) return;
    const s = serializeMessage(before);
    broadcast('revoke', { message_id: s.id, chat_jid: s.chat_jid });
  });

  c.on('message_edit', (msg, newBody) => {
    const s = serializeMessage(msg);
    s.body = newBody;
    s.is_edited = true;
    broadcast('message', s);
  });

  c.on('message_reaction', (reaction) => {
    broadcast('reaction', {
      message_id: reaction.msgId && reaction.msgId._serialized ? reaction.msgId._serialized : '',
      chat_jid: reaction.msgId && reaction.msgId.remote ? reaction.msgId.remote : '',
      sender_jid: reaction.senderId || '',
      emoji: reaction.reaction || '',
    });
  });

  return c;
}

async function startClient() {
  if (isStarting) return;
  isStarting = true;
  try {
    if (client) {
      try { await client.destroy(); } catch (_) {}
      client = null;
    }
    setState('initializing', { error_message: null });
    client = createClient();
    await client.initialize();
  } catch (err) {
    console.error('Client initialize error:', err);
    setState('auth_failed', { error_message: err.message || 'Failed to launch WhatsApp Web' });
  } finally {
    isStarting = false;
  }
}

async function stopClient() {
  if (client) {
    try { await client.destroy(); } catch (_) {}
    client = null;
  }
  setState('disconnected', { device: null, error_message: null });
}

function requireReady(res) {
  if (!client || state !== 'connected') {
    res.status(503).json({ detail: 'WhatsApp is not connected.' });
    return false;
  }
  return true;
}

app.get('/status', (_req, res) => res.json(getStatusPayload()));

app.post('/connect', async (_req, res) => {
  startClient();
  res.json(getStatusPayload());
});

app.post('/refresh-qr', async (_req, res) => {
  await stopClient();
  startClient();
  res.json(getStatusPayload());
});

app.post('/disconnect', async (_req, res) => {
  await stopClient();
  res.json(getStatusPayload());
});

app.post('/logout', async (_req, res) => {
  if (client) {
    try { await client.logout(); } catch (_) {}
  }
  await stopClient();
  try { fs.rmSync(DATA_PATH, { recursive: true, force: true }); fs.mkdirSync(DATA_PATH, { recursive: true }); } catch (_) {}
  res.json(getStatusPayload());
});

app.get('/chats', async (req, res) => {
  if (!requireReady(res)) return;
  try {
    if (req.query.full === 'true') {
      await scrollChatListToLoadAll(client);
    }
    const chats = await client.getChats();
    res.json(chats.map(serializeChat));
  } catch (err) {
    res.status(500).json({ detail: err.message });
  }
});

app.get('/chats/:jid/messages', async (req, res) => {
  if (!requireReady(res)) return;
  try {
    const limit = Math.min(200, parseInt(req.query.limit || '80', 10));
    const chat = await client.getChatById(req.params.jid);
    const msgs = await chat.fetchMessages({ limit });
    res.json(msgs.map(serializeMessage));
  } catch (err) {
    res.status(500).json({ detail: err.message });
  }
});

const chatCache = new Map();

async function getCachedChat(jid) {
  const norm = normalizeJid(jid);
  let chat = chatCache.get(norm);
  if (!chat) {
    chat = await client.getChatById(norm);
    if (chat) chatCache.set(norm, chat);
  }
  return chat;
}

app.post('/messages/send', async (req, res) => {
  if (!requireReady(res)) return;
  try {
    const { chat_jid, body, reply_to_id } = req.body;
    const opts = { sendSeen: false };
    if (reply_to_id) opts.quotedMessageId = reply_to_id;
    const chat = await getCachedChat(chat_jid);
    const sent = chat ? await chat.sendMessage(body, opts) : await client.sendMessage(normalizeJid(chat_jid), body, opts);
    res.json({ id: sent.id._serialized, timestamp: new Date().toISOString() });
  } catch (err) {
    chatCache.delete(normalizeJid(req.body.chat_jid));
    res.status(500).json({ detail: err.message });
  }
});

app.post('/messages/edit', async (req, res) => {
  if (!requireReady(res)) return;
  try {
    const { chat_jid, message_id, new_body } = req.body;
    const chat = await client.getChatById(chat_jid);
    const msgs = await chat.fetchMessages({ limit: 50 });
    const target = msgs.find((m) => m.id._serialized === message_id);
    if (!target) return res.status(404).json({ detail: 'Message not found' });
    await target.edit(new_body);
    res.json({ ok: true });
  } catch (err) {
    res.status(500).json({ detail: err.message });
  }
});

app.post('/messages/delete', async (req, res) => {
  if (!requireReady(res)) return;
  try {
    const { chat_jid, message_id } = req.body;
    const chat = await client.getChatById(chat_jid);
    const msgs = await chat.fetchMessages({ limit: 50 });
    const target = msgs.find((m) => m.id._serialized === message_id);
    if (!target) return res.status(404).json({ detail: 'Message not found' });
    await target.delete(true);
    res.json({ ok: true });
  } catch (err) {
    res.status(500).json({ detail: err.message });
  }
});

app.post('/messages/react', async (req, res) => {
  if (!requireReady(res)) return;
  try {
    const { chat_jid, message_id, emoji } = req.body;
    const chat = await client.getChatById(chat_jid);
    const msgs = await chat.fetchMessages({ limit: 50 });
    const target = msgs.find((m) => m.id._serialized === message_id);
    if (!target) return res.status(404).json({ detail: 'Message not found' });
    await target.react(emoji || '');
    res.json({ ok: true });
  } catch (err) {
    res.status(500).json({ detail: err.message });
  }
});

app.post('/messages/send-media', async (req, res) => {
  if (!requireReady(res)) return;
  try {
    const { chat_jid, file_path, media_type, caption } = req.body;
    const media = MessageMedia.fromFilePath(file_path);
    const opts = { caption: caption || '' };
    if (media_type === 'voice') opts.sendAudioAsVoice = true;
    if (media_type === 'document') opts.sendMediaAsDocument = true;
    const sent = await client.sendMessage(chat_jid, media, opts);
    res.json({ id: sent.id._serialized, timestamp: new Date().toISOString() });
  } catch (err) {
    res.status(500).json({ detail: err.message });
  }
});

app.post('/messages/read', async (req, res) => {
  if (!requireReady(res)) return;
  try {
    const chat = await client.getChatById(req.body.chat_jid);
    await chat.sendSeen();
    res.json({ ok: true });
  } catch {
    res.json({ ok: false });
  }
});

app.post('/messages/typing', async (req, res) => {
  if (!requireReady(res)) return;
  try {
    const chat = await client.getChatById(req.body.chat_jid);
    if (req.body.is_typing) await chat.sendStateTyping();
    else await chat.clearState();
    res.json({ ok: true });
  } catch {
    res.json({ ok: false });
  }
});

app.get('/contacts', async (_req, res) => {
  if (!requireReady(res)) return;
  try {
    const contacts = await client.getContacts();
    res.json(serializeContacts(contacts));
  } catch (err) {
    res.status(500).json({ detail: err.message });
  }
});

function normalizeJid(jid) {
  if (!jid) return jid;
  return String(jid).replace(/@s\.whatsapp\.net$/, '@c.us');
}

function withTimeout(promise, ms = 12000, label = 'Operation') {
  return Promise.race([
    promise,
    new Promise((_, reject) => setTimeout(() => reject(new Error(`${label} timed out after ${ms}ms`)), ms)),
  ]);
}

app.post('/contacts/block', async (req, res) => {
  if (!requireReady(res)) return;
  try {
    const targetJid = normalizeJid(req.body.jid);
    const contact = await withTimeout(client.getContactById(targetJid), 10000, 'getContactById');
    if (req.body.block) await withTimeout(contact.block(), 12000, 'block');
    else await withTimeout(contact.unblock(), 12000, 'unblock');
    res.json({ ok: true });
  } catch (err) {
    res.status(502).json({ detail: err.message });
  }
});

app.get('/groups/:jid', async (req, res) => {
  if (!requireReady(res)) return;
  try {
    const chat = await client.getChatById(req.params.jid);
    if (!chat.isGroup) return res.status(404).json({ detail: 'Not a group' });
    const participants = (chat.participants || []).map((p) => ({
      jid: p.id._serialized,
      phone: p.id.user,
      is_admin: Boolean(p.isAdmin),
      is_super_admin: Boolean(p.isSuperAdmin),
    }));
    res.json({
      jid: chat.id._serialized,
      name: chat.name || chat.id._serialized,
      topic: chat.description || null,
      owner_jid: chat.owner ? chat.owner._serialized : null,
      participant_count: participants.length,
      participants,
    });
  } catch (err) {
    res.status(500).json({ detail: err.message });
  }
});

app.get('/media/:chat_jid/:message_id', async (req, res) => {
  if (!requireReady(res)) return;
  try {
    const chat = await client.getChatById(req.params.chat_jid);
    const msgs = await chat.fetchMessages({ limit: 100 });
    const target = msgs.find((m) => m.id._serialized === req.params.message_id);
    if (!target || !target.hasMedia) {
      return res.status(404).json({ detail: 'Media not found on message' });
    }
    const media = await target.downloadMedia();
    if (!media || !media.data) {
      return res.status(404).json({ detail: 'Could not download media' });
    }
    res.json({
      mimetype: media.mimetype || 'application/octet-stream',
      filename: media.filename || null,
      data_base64: media.data,
    });
  } catch (err) {
    res.status(500).json({ detail: err.message });
  }
});

app.get('/avatar/:jid', async (req, res) => {
  if (!requireReady(res)) return;
  try {
    const url = await withTimeout(client.getProfilePicUrl(normalizeJid(req.params.jid)), 5000, 'getProfilePicUrl');
    res.json({ avatar_url: url || null });
  } catch {
    res.json({ avatar_url: null });
  }
});

app.post('/profile', async (req, res) => {
  if (!requireReady(res)) return;
  try {
    if (req.body.push_name) await client.setDisplayName(req.body.push_name);
    if (req.body.status_message) await client.setStatus(req.body.status_message);
    res.json({ ok: true });
  } catch (err) {
    res.status(500).json({ detail: err.message });
  }
});

wss.on('connection', (ws) => {
  ws.send(JSON.stringify({ event: 'connection', data: getStatusPayload() }));
});

server.listen(PORT, '127.0.0.1', () => {
  console.log(`PulseWA Chromium Bridge listening on http://127.0.0.1:${PORT}`);
});
