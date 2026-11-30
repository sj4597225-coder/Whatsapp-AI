import { api } from '../assets/js/api.js';
import { store } from '../assets/js/store.js';
import { escapeHtml, refreshIcons, showToast } from '../assets/js/utils.js';

const EMOJIS = ['👍', '❤️', '😂', '😮', '😢', '🙏', '🔥', '🎉', '👏', '✅', '🚀', '💯', '😊', '🤔', '😎', '👀'];

let mediaRecorder = null;
let recordedChunks = [];

export function renderMessageComposer(container, state) {
  if (!state.activeChatJid) {
    container.classList.add('hidden');
    return;
  }
  container.classList.remove('hidden');

  const replyTo = state.replyTo;
  const editing = state.editingMessage;

  container.innerHTML = `
    ${
      replyTo
        ? `<div class="reply-banner">
             <div>
               <div style="font-weight:600;color:var(--accent);">Replying to ${escapeHtml(replyTo.sender_name || replyTo.sender_jid)}</div>
               <div style="color:var(--text-secondary);max-width:480px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${escapeHtml(replyTo.body || '[Media]')}</div>
             </div>
             <button class="icon-btn" id="btn-cancel-reply"><i data-lucide="x"></i></button>
           </div>`
        : ''
    }
    ${
      editing
        ? `<div class="reply-banner">
             <div>
               <div style="font-weight:600;color:var(--warning);">Editing message</div>
               <div style="color:var(--text-secondary);">${escapeHtml(editing.body || '')}</div>
             </div>
             <button class="icon-btn" id="btn-cancel-edit"><i data-lucide="x"></i></button>
           </div>`
        : ''
    }
    <div id="upload-progress-bar" class="hidden" style="font-size:0.78rem;color:var(--accent);"></div>
    <div id="emoji-popover" class="emoji-popover hidden">
      ${EMOJIS.map((em) => `<button type="button" class="emoji-btn" data-emoji="${em}">${em}</button>`).join('')}
    </div>
    <div class="composer-row">
      <button class="icon-btn" id="btn-emoji-toggle" title="Emoji">
        <i data-lucide="smile"></i>
      </button>
      <button class="icon-btn" id="btn-attach-file" title="Attach Image, Video, Audio, or Document">
        <i data-lucide="paperclip"></i>
      </button>
      <input type="file" id="hidden-file-input" class="hidden" />
      <textarea id="composer-textarea" class="composer-input" rows="1" placeholder="Type a message...">${editing ? escapeHtml(editing.body || '') : ''}</textarea>
      <button class="icon-btn" id="btn-voice-record" title="Record Voice Note">
        <i data-lucide="mic"></i>
      </button>
      <button class="send-btn" id="btn-send-msg" title="Send">
        <i data-lucide="send"></i>
      </button>
    </div>
  `;

  const textarea = container.querySelector('#composer-textarea');
  const fileInput = container.querySelector('#hidden-file-input');
  const emojiPopover = container.querySelector('#emoji-popover');
  const progressEl = container.querySelector('#upload-progress-bar');

  container.querySelector('#btn-cancel-reply')?.addEventListener('click', () => store.setState({ replyTo: null }));
  container.querySelector('#btn-cancel-edit')?.addEventListener('click', () => store.setState({ editingMessage: null }));

  container.querySelector('#btn-emoji-toggle')?.addEventListener('click', () => {
    emojiPopover.classList.toggle('hidden');
  });

  container.querySelectorAll('[data-emoji]').forEach((btn) => {
    btn.addEventListener('click', () => {
      textarea.value += btn.dataset.emoji;
      emojiPopover.classList.add('hidden');
      textarea.focus();
    });
  });

  container.querySelector('#btn-attach-file')?.addEventListener('click', () => fileInput.click());

  fileInput?.addEventListener('change', async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const caption = textarea.value.trim();
    progressEl.classList.remove('hidden');
    progressEl.textContent = `Uploading ${file.name} (0%)...`;
    try {
      await api.uploadMedia(state.activeChatJid, file, caption, false, (pct) => {
        progressEl.textContent = `Uploading ${file.name} (${pct}%)...`;
      });
      textarea.value = '';
      showToast('Media sent', 'success');
    } catch (err) {
      showToast(err.message, 'error');
    } finally {
      progressEl.classList.add('hidden');
      fileInput.value = '';
    }
  });

  const voiceBtn = container.querySelector('#btn-voice-record');
  voiceBtn?.addEventListener('click', async () => {
    if (mediaRecorder && mediaRecorder.state === 'recording') {
      mediaRecorder.stop();
      voiceBtn.classList.remove('active');
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia) {
      showToast('Microphone recording is not available in this browser.', 'error');
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      recordedChunks = [];
      mediaRecorder = new MediaRecorder(stream);
      mediaRecorder.ondataavailable = (ev) => {
        if (ev.data.size > 0) recordedChunks.push(ev.data);
      };
      mediaRecorder.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(recordedChunks, { type: 'audio/ogg; codecs=opus' });
        const file = new File([blob], `voice_${Date.now()}.ogg`, { type: 'audio/ogg' });
        try {
          await api.uploadMedia(state.activeChatJid, file, '', true);
          showToast('Voice note sent', 'success');
        } catch (err) {
          showToast(err.message, 'error');
        }
      };
      mediaRecorder.start();
      voiceBtn.classList.add('active');
      showToast('Recording voice note... click mic again to send', 'info');
    } catch (err) {
      showToast(`Mic error: ${err.message}`, 'error');
    }
  });

  let typingTimeout = null;
  textarea?.addEventListener('input', () => {
    textarea.style.height = 'auto';
    textarea.style.height = `${Math.min(textarea.scrollHeight, 140)}px`;
    api.sendTyping(state.activeChatJid, true).catch(() => {});
    clearTimeout(typingTimeout);
    typingTimeout = setTimeout(() => {
      api.sendTyping(state.activeChatJid, false).catch(() => {});
    }, 2000);
  });

  async function submitMessage() {
    const text = textarea.value.trim();
    if (!text) return;
    textarea.value = '';
    textarea.style.height = 'auto';
    try {
      if (editing) {
        await api.editMessage(editing.id, text);
        store.setState({ editingMessage: null });
      } else {
        await api.sendMessage(state.activeChatJid, text, replyTo?.id || null);
        if (replyTo) store.setState({ replyTo: null });
      }
    } catch (err) {
      textarea.value = text;
      showToast(err.message, 'error');
    }
  }

  textarea?.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      submitMessage();
    }
  });
  container.querySelector('#btn-send-msg')?.addEventListener('click', submitMessage);

  refreshIcons();
}
