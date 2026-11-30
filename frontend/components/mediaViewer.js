import { escapeHtml, refreshIcons } from '../assets/js/utils.js';

export function openMediaViewer(modal, url, type = 'image') {
  modal.classList.remove('hidden');
  modal.innerHTML = `
    <div class="modal-card" style="max-width:820px;text-align:center;">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;">
        <span style="font-weight:600;">Media Preview</span>
        <div style="display:flex;gap:8px;">
          <a href="${escapeHtml(url)}" download class="btn-secondary" style="text-decoration:none;">
            <i data-lucide="download"></i> Download
          </a>
          <button class="icon-btn" id="btn-close-media"><i data-lucide="x"></i></button>
        </div>
      </div>
      ${
        type === 'video'
          ? `<video src="${escapeHtml(url)}" controls style="max-width:100%;max-height:70vh;border-radius:12px;"></video>`
          : `<img src="${escapeHtml(url)}" style="max-width:100%;max-height:70vh;border-radius:12px;object-fit:contain;" />`
      }
    </div>
  `;

  modal.querySelector('#btn-close-media')?.addEventListener('click', () => modal.classList.add('hidden'));
  modal.addEventListener('click', (e) => {
    if (e.target === modal) modal.classList.add('hidden');
  }, { once: true });
  refreshIcons();
}
