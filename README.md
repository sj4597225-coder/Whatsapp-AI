<div align="center">

# ⚡ PulseWA — Custom WhatsApp Web Client + AI Takeover & Automations

**A redesigned, desktop-first WhatsApp Web client for personal WhatsApp accounts — built with Liquid Glass UI, FastAPI, WebSockets, Chromium (`whatsapp-web.js`), and Groq AI.**

[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Node.js](https://img.shields.io/badge/Node.js-22+-339933?style=for-the-badge&logo=node.js&logoColor=white)](https://nodejs.org/)
[![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-Async-D71F00?style=for-the-badge)](https://www.sqlalchemy.org/)
[![Groq](https://img.shields.io/badge/Groq-AI%20Takeover-F55036?style=for-the-badge)](https://groq.com/)

</div>

---

## ✨ Highlights

- **Liquid Glass Interface:** Floating translucent panels with ambient mesh lighting, dark & light themes, GSAP entrance animations, and custom scrollbars.
- **Genuine Multi-Device QR Linking:** Real WhatsApp QR linking, persistent session storage (`LocalAuth` for Chromium bridge or SQLite for `neonize`), auto-reconnect, and full logout.
- **Full Messaging & Media:** Send, receive, reply, edit, delete/revoke, react, forward, search, upload/download images, videos, audio, voice notes, and documents, plus on-demand older message history loading.
- **Per-Chat AI Takeover (Groq):** Toggle **AI Takeover** per conversation with dedicated mood buttons:
  - **AI Active** — Natural conversational replies
  - **🔥 Roast** — Short, witty Roman-Hinglish relationship roasts
  - **❤️ Pyaar** — Sweet, affectionate Hinglish replies
- **Custom Automation Maker & Trigger Deck:** Build custom one-click WhatsApp automations (`Send Message`, `AI-Generated Message`, `Message Sequence`, `Set AI Takeover Mood`) and launch them from a dedicated **⚡ Trigger Deck**.

---

## 🏗️ Architecture

```text
┌───────────────────────────────────────────────────────────────────┐
│  Frontend (HTML5 / CSS3 Liquid Glass / Modular ES6+ JS + GSAP)    │
└───────────────────────────────┬───────────────────────────────────┘
                                │ REST (/api/*) + WebSocket (/ws)
┌───────────────────────────────▼───────────────────────────────────┐
│  Backend (Python 3.11 + FastAPI + SQLAlchemy Async WAL SQLite)    │
│  ├── WhatsAppAdapter Abstraction                                  │
│  ├── Groq AI Takeover Service (Connection-Pooled AsyncClient)     │
│  └── Custom Automation Maker & Trigger Engine                     │
└───────────────┬───────────────────────────────┬───────────────────┘
                │ Default (WA_ADAPTER=wwebjs)   │ Fallback (WA_ADAPTER=neonize)
┌───────────────▼───────────────┐ ┌─────────────▼───────────────────┐
│  Node.js Bridge (:8765)       │ │  neonize (whatsmeow Go FFI)     │
│  Chromium + whatsapp-web.js   │ │  Direct Multi-Device Socket     │
│  (Full chats, history, media) │ │  (Lightweight, no browser)      │
└───────────────────────────────┘ └─────────────────────────────────┘
```

---

## 🚀 Quick Start

### 1. Prerequisites
- **Python 3.11+**
- **Node.js 18+** (tested on Node.js v22)

### 2. Install Backend Dependencies
```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 3. Install Chromium Bridge Dependencies
```powershell
cd bridge
npm install
cd ..
```

### 4. Configure Environment
```powershell
Copy-Item .env.example .env
```
Edit `.env` to add your `GROQ_API_KEY` (for **AI Takeover** & **AI Automations**) and optional `APP_ACCESS_TOKEN`.

### 5. Run the Application
```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```
Open **`http://127.0.0.1:8000`**, click **Link WhatsApp**, and scan the QR code with WhatsApp on your phone (`Settings > Linked Devices > Link a Device`).

---

## ⚙️ Environment Variables

| Variable | Default | Description |
| :--- | :--- | :--- |
| `WA_ADAPTER` | `wwebjs` | `wwebjs` (Chromium full-chat bridge) or `neonize` (lightweight socket) |
| `WWEBJS_HEADLESS` | `true` | Set `false` to view the background Chromium window |
| `WWEBJS_BRIDGE_PORT` | `8765` | Local port for the Node.js WhatsApp Web bridge |
| `DATABASE_URL` | `sqlite+aiosqlite:///./data/app.db` | SQLite (WAL mode) or PostgreSQL async URL |
| `GROQ_API_KEY` | `""` | Groq API key for AI Takeover & AI automations |
| `GROQ_MODEL` | `openai/gpt-oss-20b` | Groq model used for fast replies |
| `APP_ACCESS_TOKEN` | `""` | Optional token required via `X-App-Token` / `?token=` |

---

## 🧪 Running Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

---

## ⚠️ Protocol Limitations

- **Voice / Video / Group Calls:** Not supported by WhatsApp Web multi-device bridges (`whatsapp-web.js` / `whatsmeow`); call buttons are disabled in the UI.
- **Status / Stories & Communities:** Not exposed in this client; linked community sub-groups appear as standard groups.
- **Deployment Note:** Requires a stateful host with persistent disk (e.g., Ubuntu VPS or Docker with persistent volume) — serverless platforms cannot run the persistent Chromium/WebSocket bridge.
