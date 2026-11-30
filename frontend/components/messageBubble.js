import { escapeHtml, formatBytes, formatTime } from '../assets/js/utils.js';

function statusIcon(status) {
  if (status === 'read') return '<span style="color:#38bdf8;" title="Read">✓✓</span>';
  if (status === 'delivered') return '<span title="Delivered">✓✓</span>';
  if (status === 'sent') return '<span title="Sent">✓</span>';
  if (status === 'failed') return '<span style="color:#f87171;" title="Failed">!</span>';
  return '<span>•</span>';
}

const MEDIA_TYPES = new Set(['image', 'video', 'audio', 'voice', 'document', 'sticker']);
const MEDIA_LABELS = {
  image: 'Photo',
  video: 'Video',
  audio: 'Audio',
  voice: 'Voice Note',
  document: 'Document',
  sticker: 'Sticker',
};

export function renderMessageBubble(msg, isGroup, isSelected) {
  const dirClass = msg.from_me ? 'out' : 'in';

  let mediaHtml = '';
  if (msg.media_url && !msg.is_deleted) {
    if (msg.message_type === 'image' || msg.message_type === 'sticker') {
      mediaHtml = `<img class="media-thumb" src="${escapeHtml(msg.media_url)}" data-preview-url="${escapeHtml(msg.media_url)}" data-preview-type="image" alt="Image" />`;
    } else if (msg.message_type === 'video') {
      mediaHtml = `<video class="media-thumb" src="${escapeHtml(msg.media_url)}" controls></video>`;
    } else if (msg.message_type === 'audio' || msg.message_type === 'voice') {
      mediaHtml = `<audio controls src="${escapeHtml(msg.media_url)}" style="max-width:260px;margin-bottom:6px;"></audio>`;
    } else {
      mediaHtml = `
        <a href="${escapeHtml(msg.media_url)}" download="${escapeHtml(msg.media_filename || 'file')}"
           style="display:flex;align-items:center;gap:8px;padding:8px 10px;border-radius:8px;background:rgba(0,0,0,0.2);color:inherit;text-decoration:none;margin-bottom:6px;">
          <i data-lucide="file-text" style="width:18px;height:18px;"></i>
          <div style="min-width:0;">
            <div style="font-size:0.82rem;font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${escapeHtml(msg.media_filename || 'Document')}</div>
            <div style="font-size:0.7rem;opacity:0.75;">${formatBytes(msg.media_size)}</div>
          </div>
        </a>`;
    }
  } else if (!msg.is_deleted && MEDIA_TYPES.has(msg.message_type)) {
    const label = MEDIA_LABELS[msg.message_type] || 'Media';
    const sizeText = msg.media_size ? ` · ${formatBytes(msg.media_size)}` : '';
    mediaHtml = `
      <button type="button" class="media-load-btn" data-load-media="${escapeHtml(msg.id)}">
        <i data-lucide="download" style="width:15px;height:15px;"></i>
        <span>${escapeHtml(label)}${escapeHtml(sizeText)} — Load</span>
      </button>`;
  }

  const displayBody = msg.body || (!mediaHtml ? `[${escapeHtml(msg.message_type || 'Message')}]` : '');

  const replyHtml = msg.reply_to_id
    ? `<div class="msg-reply-quote">
         <div style="font-weight:600;color:var(--accent);">${escapeHtml(msg.reply_to_sender || 'Reply')}</div>
         <div style="opacity:0.85;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:260px;">${escapeHtml(msg.reply_to_body || '')}</div>
       </div>`
    : '';

  const reactionsEntries = Object.entries(msg.reactions || {});
  const reactionsHtml = reactionsEntries.length
    ? `<div class="msg-reactions">
         ${reactionsEntries
           .map(([emoji, users]) => `<span class="reaction-pill">${escapeHtml(emoji)} ${users.length}</span>`)
           .join('')}
       </div>`
    : '';

  return `
    <div class="msg-row ${dirClass} ${isSelected ? 'selected' : ''}" data-msg-id="${escapeHtml(msg.id)}">
      <div class="msg-actions">
        <button class="icon-btn" data-action="reply" title="Reply"><i data-lucide="reply" style="width:15px;height:15px;"></i></button>
        <button class="icon-btn" data-action="react" title="React"><i data-lucide="smile" style="width:15px;height:15px;"></i></button>
        <button class="icon-btn" data-action="forward" title="Forward"><i data-lucide="forward" style="width:15px;height:15px;"></i></button>
        <button class="icon-btn" data-action="copy" title="Copy"><i data-lucide="copy" style="width:15px;height:15px;"></i></button>
        ${msg.from_me && !msg.is_deleted ? `<button class="icon-btn" data-action="edit" title="Edit"><i data-lucide="pencil" style="width:15px;height:15px;"></i></button>` : ''}
        ${msg.from_me && !msg.is_deleted ? `<button class="icon-btn" data-action="delete" title="Delete"><i data-lucide="trash-2" style="width:15px;height:15px;"></i></button>` : ''}
      </div>

      <div class="msg-bubble" style="${isSelected ? 'outline:2px solid var(--accent);' : ''}">
        ${!msg.from_me && isGroup ? `<div class="msg-sender-name">${escapeHtml(msg.sender_name || msg.sender_jid.split('@')[0])}</div>` : ''}
        ${msg.is_forwarded ? `<div style="font-size:0.7rem;opacity:0.75;margin-bottom:4px;font-style:italic;">↪ Forwarded</div>` : ''}
        ${replyHtml}
        ${mediaHtml}
        ${displayBody ? `<div style="${msg.is_deleted ? 'font-style:italic;opacity:0.68;' : ''}">${escapeHtml(displayBody)}</div>` : ''}
        <div class="msg-footer">
          ${msg.is_edited && !msg.is_deleted ? '<span>edited</span>' : ''}
          <span>${formatTime(msg.timestamp)}</span>
          ${msg.from_me ? statusIcon(msg.status) : ''}
        </div>
      </div>
      ${reactionsHtml}
    </div>
  `;
}
