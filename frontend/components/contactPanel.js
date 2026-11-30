import { api } from '../assets/js/api.js';
import { avatarColor, escapeHtml, formatBytes, initials, refreshIcons, showToast } from '../assets/js/utils.js';

export async function renderContactPanel(container, state, { onOpenMedia }) {
  const chat = state.chats.find((c) => c.jid === state.activeChatJid);
  if (!chat || !state.showInfoPanel) {
    container.classList.add('hidden');
    return;
  }
  container.classList.remove('hidden');

  const phone = chat.jid.split('@')[0];
  let extraHtml = '';
  let mediaItems = [];

  try {
    mediaItems = await api.listChatMedia(chat.jid);
  } catch (_) {}

  if (chat.is_group) {
    try {
      const groupInfo = await api.getGroupInfo(chat.jid);
      if (groupInfo) {
        extraHtml = `
          <div class="panel-section">
            <h4>Group Topic</h4>
            <p style="font-size:0.84rem;color:var(--text-secondary);">${escapeHtml(groupInfo.topic || 'No group description')}</p>
          </div>
          <div class="panel-section">
            <h4>Participants (${groupInfo.participant_count})</h4>
            <div style="display:flex;flex-direction:column;gap:8px;max-height:200px;overflow-y:auto;">
              ${groupInfo.participants
                .map(
                  (p) => `
                  <div style="display:flex;justify-content:space-between;font-size:0.82rem;">
                    <span>${escapeHtml(p.name || p.phone || p.jid)}</span>
                    ${p.is_super_admin || p.is_admin ? '<span style="color:var(--accent);font-size:0.72rem;">Admin</span>' : ''}
                  </div>`
                )
                .join('')}
            </div>
          </div>`;
      }
    } catch (_) {}
  } else {
    try {
      const contact = await api.getContact(chat.jid);
      extraHtml = `
        <div class="panel-section">
          <h4>Contact Details</h4>
          <div style="font-size:0.84rem;display:flex;flex-direction:column;gap:6px;">
            <div><span style="color:var(--text-muted);">Phone:</span> +${escapeHtml(contact.phone || phone)}</div>
            <div><span style="color:var(--text-muted);">About:</span> ${escapeHtml(contact.about || 'Available')}</div>
          </div>
          <div style="margin-top:12px;display:flex;gap:8px;flex-wrap:wrap;">
            <button class="btn-danger" id="btn-block-contact" style="padding:6px 12px;font-size:0.78rem;">
              ${contact.is_blocked ? 'Unblock Contact' : 'Block Contact'}
            </button>
          </div>
        </div>`;
    } catch (_) {}
  }

  const images = mediaItems.filter((m) => m.media_type === 'image');
  const docs = mediaItems.filter((m) => m.media_type === 'document');

  container.innerHTML = `
    <div style="text-align:center;padding-top:8px;">
      <div class="avatar" style="width:72px;height:72px;font-size:1.4rem;margin:0 auto;background:${avatarColor(chat.jid)}">
        ${chat.avatar_url ? `<img src="${escapeHtml(chat.avatar_url)}" alt="" />` : escapeHtml(initials(chat.name || chat.jid))}
      </div>
      <h3 style="margin-top:12px;font-size:1.05rem;">${escapeHtml(chat.name || chat.jid)}</h3>
      <p style="font-size:0.8rem;color:var(--text-muted);margin-top:4px;">${chat.is_group ? 'Group Conversation' : `+${escapeHtml(phone)}`}</p>
    </div>

    ${extraHtml}

    <div class="panel-section">
      <h4>Conversation Actions</h4>
      <div style="display:flex;gap:8px;flex-wrap:wrap;">
        <button class="btn-secondary" id="btn-panel-archive" style="padding:6px 12px;font-size:0.78rem;">
          ${chat.is_archived ? 'Unarchive' : 'Archive'}
        </button>
        <button class="btn-secondary" id="btn-panel-mute" style="padding:6px 12px;font-size:0.78rem;">
          ${chat.is_muted ? 'Unmute' : 'Mute'}
        </button>
      </div>
    </div>

    <div class="panel-section">
      <h4>Shared Media (${images.length})</h4>
      ${
        images.length === 0
          ? '<p style="font-size:0.8rem;color:var(--text-muted);">No shared images yet.</p>'
          : `<div style="display:grid;grid-template-columns:repeat(3,1fr);gap:6px;">
               ${images
                 .slice(0, 9)
                 .map(
                   (m) =>
                     `<img src="${escapeHtml(m.url)}" data-gallery-url="${escapeHtml(m.url)}" style="width:100%;height:68px;object-fit:cover;border-radius:8px;cursor:pointer;" />`
                 )
                 .join('')}
             </div>`
      }
    </div>

    <div class="panel-section">
      <h4>Documents (${docs.length})</h4>
      ${
        docs.length === 0
          ? '<p style="font-size:0.8rem;color:var(--text-muted);">No shared documents yet.</p>'
          : `<div style="display:flex;flex-direction:column;gap:8px;">
               ${docs
                 .slice(0, 6)
                 .map(
                   (d) => `
                   <a href="${escapeHtml(d.url)}" download="${escapeHtml(d.filename)}"
                      style="display:flex;justify-content:space-between;font-size:0.8rem;color:var(--text-primary);text-decoration:none;">
                     <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:170px;">${escapeHtml(d.filename)}</span>
                     <span style="color:var(--text-muted);">${formatBytes(d.file_size)}</span>
                   </a>`
                 )
                 .join('')}
             </div>`
      }
    </div>
  `;

  container.querySelectorAll('[data-gallery-url]').forEach((img) => {
    img.addEventListener('click', () => onOpenMedia(img.dataset.galleryUrl, 'image'));
  });

  container.querySelector('#btn-panel-archive')?.addEventListener('click', async () => {
    await api.updateChat(chat.jid, { is_archived: !chat.is_archived });
  });

  container.querySelector('#btn-panel-mute')?.addEventListener('click', async () => {
    await api.updateChat(chat.jid, { is_muted: !chat.is_muted });
  });

  container.querySelector('#btn-block-contact')?.addEventListener('click', async () => {
    try {
      const contact = await api.getContact(chat.jid);
      await api.blockContact(chat.jid, !contact.is_blocked);
      showToast(contact.is_blocked ? 'Contact unblocked' : 'Contact blocked', 'success');
      renderContactPanel(container, state, { onOpenMedia });
    } catch (err) {
      showToast(err.message, 'error');
    }
  });

  refreshIcons();
}
