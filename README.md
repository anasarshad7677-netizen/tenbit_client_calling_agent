# QuickFix AI Voice Calling Agent

A real-time, browser-based AI voice receptionist for smartphone and laptop repair shops, built to test low-cost telephony workflows with tool calling, grounded shop documents, and bilingual support.

## Key Features
- **Bilingual Voice Loop:** Streams 16 kHz mic audio and 24 kHz PCM playback over WebSockets with automatic English and Pakistani Roman Urdu matching (PKR pricing).
- **Tool-Backed Domain Logic (`db.py` + SQLite):** Ticket status lookups, device-aware repair estimates, appointment creation (`BK-XXXX`), and live rescheduling/updates in `repairs.db`.
- **PDF & Markdown Knowledge Base (`knowledge.py`):** Grounded policy, warranty, hours, and branch lookups via `/kb` and browser uploads (`pypdf`).
- **Call UX & Controls (`static/index.html`):** Auto-greeting on connect, call timer, mute/speaker toggles, live transcript, database inspector, and goodbye/hangup flow.

## Stack
- **Backend:** Python, FastAPI, Uvicorn, WebSockets
- **Voice & Tools:** Google GenAI SDK (`google-genai`, Gemini Live `v1beta` function calling)
- **Storage & Docs:** SQLite (`repairs.db`), `pypdf`, Markdown/PDF KB (`/kb`)
- **Testing:** `pytest`