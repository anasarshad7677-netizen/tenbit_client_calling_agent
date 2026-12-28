# QuickFix AI Voice Calling Agent

A real-time, browser-based AI voice receptionist for smartphone and laptop repair shops. Built with **FastAPI**, **WebSockets**, **Google Gemini Live API (`v1beta`)**, **SQLite**, and a local **PDF/Markdown Knowledge Base**, featuring automatic bilingual support (**English** and **Pakistani Roman Urdu**).

---

## Features

- **Real-Time Bidirectional Voice Streaming**
  - Captures `16 kHz` PCM microphone audio in the browser and streams `24 kHz` PCM audio back from Gemini Live over WebSockets with low-latency playback and barge-in handling.
- **Bilingual Support (English & Pakistani Roman Urdu)**
  - Automatically matches the caller's language with strict system instructions that enforce natural Pakistani Roman Urdu (avoiding Hindi/Devanagari drift) and `PKR` currency formatting.
- **Tool-Backed SQLite Domain Logic (`db.py`)**
  - Prevents hallucinated ticket statuses and repair quotes by routing lookups, estimates, and bookings through Python tool wrappers:
    - `tool_check_repair_status` — Look up existing tickets (`101`, `102`, `103`).
    - `tool_get_repair_estimate` — Strict device- and issue-aware PKR estimates (Laptop/MacBook, iPhone, Samsung, Oppo/Vivo/Xiaomi/Android).
    - `tool_book_repair_appointment` — Saves confirmed drop-off appointments (`BK-XXXX`) after collecting name, contact, device/issue, and exact preferred time.
    - `tool_update_repair_appointment` — Updates an existing booking's time or issue directly in SQLite.
    - `tool_search_shop_info` — Searches local shop documents for address, hours, warranty, branches, and policies.
    - `tool_end_call` — Sends a clean hangup signal after a polite closing message.
- **Live PDF & Markdown Knowledge Base (`knowledge.py`)**
  - Extracts text from `.pdf`, `.md`, and `.txt` files placed in `/kb/` using `pypdf` and returns the top matching chunks to ground shop answers.
  - Supports uploading new knowledge-base files directly from the browser dashboard without restarting the server.
- **Browser Call Dashboard (`static/index.html`)**
  - Call-style interface with auto-greeting on connect, live timer, mute/speaker toggles, hangup button, and real-time transcript bubbles.
  - Built-in **Database & Bookings** tab (reads `/api/db`) and **PDF / MD Knowledge Base** upload tab (posts to `/api/kb/upload`).

---

## Tech Stack

- **Backend:** Python, FastAPI, Uvicorn, WebSockets
- **AI / Voice:** `google-genai` SDK (`gemini-live-1`, `v1beta` Live API with function calling & audio transcription)
- **Database:** SQLite (`repairs.db`)
- **Knowledge Base:** `pypdf` + local Markdown/TXT/PDF files (`/kb/`)
- **Testing:** `pytest`
- **Frontend:** Vanilla HTML, CSS, JavaScript (Web Audio API)

---

## Project Structure

```text
client_repair_agent/
├── kb/
│   └── shop_info.md           # Shop address, hours, policies, warranty, and FAQs
├── static/
│   └── index.html             # Browser call UI, transcript, DB viewer & KB uploader
├── tests/
│   ├── __init__.py
│   └── test_db.py             # Unit tests for SQLite ticket & booking logic
├── 02_test_auth.py            # API key & Live connection verification
├── 03_first_voice_reply.py    # First end-to-end voice reply test
├── 04_live_tools_test.py      # Gemini Live tool-calling loop test
├── 05_bilingual_live_test.py  # English & Pakistani Roman Urdu verification script
├── db.py                      # SQLite schema, seed data, estimates & appointment CRUD
├── knowledge.py               # PDF/MD text extraction and chunk search
├── repairs.db                 # Auto-generated SQLite database
├── server.py                  # FastAPI server, WebSocket bridge & Live API tools
├── .env                       # Environment variables (not committed)
└── README.md