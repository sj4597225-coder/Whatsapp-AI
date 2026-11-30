# WhatsApp Personal Account Integration Decision

## 1. Evaluated Options

| Option | Personal Account Support | QR Linking | Protocol | Verdict |
| :--- | :--- | :--- | :--- | :--- |
| **Official WhatsApp Business Cloud API** | No (requires Meta Business Account & dedicated business number) | No | REST / Webhooks | **Rejected** — Does not support personal WhatsApp Web linking or reading personal chat history. |
| **whatsapp-web.js** | Yes (unofficial) | Yes | Headless Chromium (Puppeteer) | **Rejected** — High memory overhead, requires Node.js + browser binary, fragile DOM scraping. |
| **@whiskeysockets/baileys** | Yes (unofficial) | Yes | Node.js WebSocket | **Viable fallback** — Requires a separate Node.js bridge process alongside Python/FastAPI. |
| **neonize (`whatsmeow` Python wrapper)** | Yes (unofficial) | Yes | Native Go `whatsmeow` binary via FFI | **Selected** — Runs directly inside Python 3.11 + FastAPI, native SQLite multi-device session store, full E2EE messaging, media, contacts, and groups. |

## 2. Selected Architecture

We use **`neonize`** (`>=0.12.4`) wrapped behind an abstract `WhatsAppAdapter` interface (`backend/app/integrations/whatsapp/adapter.py`). The frontend and FastAPI services never import `neonize` directly.

## 3. Honest Limitations & Terms Notice

- **Unofficial Protocol:** `neonize` / `whatsmeow` implements the WhatsApp Web Multi-Device protocol. Use responsibly with your own personal account; automated/bulk spam violates WhatsApp Terms of Service.
- **Unsupported Features (Explicitly Marked):**
  - **Voice / Video / Group Calls:** Placing or answering WebRTC calls is not supported by `whatsmeow`. The UI disables call buttons with an explanatory tooltip.
  - **Status / Stories:** Viewing and posting WhatsApp Status updates are not exposed in this client.
  - **Communities:** Full Communities management is limited; linked sub-groups appear as standard groups.
