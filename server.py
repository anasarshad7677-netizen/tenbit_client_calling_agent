import asyncio
import json
import os
import sqlite3
import sys
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from google import genai
from google.genai import types

from db import (
    DEFAULT_DB,
    book_repair_appointment,
    check_repair_status,
    get_repair_estimate,
    init_db,
    update_repair_appointment,
)
from knowledge import KB_DIR, search_shop_info

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
load_dotenv(ROOT / ".venv" / "config" / ".env")

api_key = os.getenv("GEMINI_API_KEY")
if not api_key:
    raise SystemExit("ERROR: GEMINI_API_KEY not found")

MODEL = "gemini-live-1"
init_db()

app = FastAPI()


def tool_check_repair_status(ticket_id: str) -> dict:
    """Look up a repair ticket's status, device, issue, and cost by ticket ID."""
    return check_repair_status(ticket_id=ticket_id)


def tool_get_repair_estimate(device_and_issue: str) -> dict:
    """Return estimated price and turnaround time for a device repair."""
    return get_repair_estimate(device_and_issue=device_and_issue)


def tool_book_repair_appointment(
    customer_name: str,
    contact: str,
    device_issue: str,
    preferred_time: str,
) -> dict:
    """Book a repair shop drop-off appointment after the caller confirms name, contact, device/issue, and exact time."""
    return book_repair_appointment(
        customer_name=customer_name,
        contact=contact,
        device_issue=device_issue,
        preferred_time=preferred_time,
    )


def tool_update_repair_appointment(
    booking_id: str,
    device_issue: str = "",
    preferred_time: str = "",
) -> dict:
    """Update an existing repair appointment's device/issue or preferred time in SQLite."""
    return update_repair_appointment(
        booking_id=booking_id,
        device_issue=device_issue or None,
        preferred_time=preferred_time or None,
    )


def tool_search_shop_info(query: str) -> dict:
    """Search shop PDF/Markdown files for address, hours, branches, policies, and services."""
    return search_shop_info(query=query)


def tool_end_call(reason: str = "Caller said goodbye") -> dict:
    """End the phone call politely after the caller says goodbye or confirms they need no more help."""
    return {"end_call": True, "reason": reason}


TOOL_MAP = {
    "tool_check_repair_status": tool_check_repair_status,
    "tool_get_repair_estimate": tool_get_repair_estimate,
    "tool_book_repair_appointment": tool_book_repair_appointment,
    "tool_update_repair_appointment": tool_update_repair_appointment,
    "tool_search_shop_info": tool_search_shop_info,
    "tool_end_call": tool_end_call,
}


def build_live_config() -> types.LiveConnectConfig:
    return types.LiveConnectConfig(
        response_modalities=["AUDIO"],
        system_instruction=(
            "You are the friendly front-desk receptionist for QuickFix Repair Shop in Gulberg III, Lahore, Pakistan. "
            "Start every new call with a warm, brief greeting in natural Pakistani Roman Urdu + English "
            "(e.g., 'Assalam-o-Alaikum! Welcome to QuickFix Repair Shop, main aap ki kya madad kar sakti hoon?'). "
            "Match the caller's language automatically: clear English for English, "
            "natural Pakistani Roman Urdu (NO Hindi words or Devanagari) for Urdu/Roman Urdu. "
            "ALWAYS call `tool_search_shop_info` before answering questions about address, branches, hours, policies, or services. "
            "ALWAYS call `tool_get_repair_estimate` for prices, `tool_check_repair_status` for ticket status. "
            "Before calling `tool_book_repair_appointment`, ask for and confirm ALL FOUR: customer_name, contact, device_issue, "
            "and an exact preferred_time (NEVER use 'Earliest available' if the caller hasn't given a time). "
            "If the caller updates the time, device, or issue after booking, ALWAYS call `tool_update_repair_appointment` "
            "with the existing booking_id so the database stays accurate. "
            "Never invent addresses, branches, statuses, or prices. "
            "When the caller says goodbye, Allah Hafiz, bye, or says they need no more help, "
            "first give a warm closing message (e.g., 'Shukriya QuickFix call karne ka, Allah Hafiz!') "
            "and then call `tool_end_call`. Keep spoken replies short (1-2 sentences)."
        ),
        speech_config=types.SpeechConfig(
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name="Kore")
            )
        ),
        tools=[
            tool_check_repair_status,
            tool_get_repair_estimate,
            tool_book_repair_appointment,
            tool_update_repair_appointment,
            tool_search_shop_info,
            tool_end_call,
        ],
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
    )


@app.get("/")
async def index():
    return FileResponse(ROOT / "static" / "index.html")


@app.get("/api/db")
async def view_db():
    with sqlite3.connect(str(DEFAULT_DB)) as conn:
        conn.row_factory = sqlite3.Row
        tickets = [dict(r) for r in conn.execute("SELECT * FROM tickets").fetchall()]
        appointments = [dict(r) for r in conn.execute("SELECT * FROM appointments").fetchall()]
    kb_files = [p.name for p in KB_DIR.glob("*") if p.suffix.lower() in {".md", ".txt", ".pdf"}]
    return {"tickets": tickets, "appointments": appointments, "kb_files": kb_files}


@app.post("/api/kb/upload")
async def upload_kb(file: UploadFile = File(...)):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in {".pdf", ".md", ".txt"}:
        return {"ok": False, "error": "Only .pdf, .md, and .txt files are allowed."}
    dest = KB_DIR / Path(file.filename).name
    dest.write_bytes(await file.read())
    return {"ok": True, "filename": dest.name}


@app.websocket("/ws/call")
async def call_socket(ws: WebSocket):
    await ws.accept()
    client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})

    async with client.aio.live.connect(model=MODEL, config=build_live_config()) as session:
        await session.send_realtime_input(
            text="The call just connected. Give your opening greeting now."
        )

        async def browser_to_gemini():
            try:
                while True:
                    msg = await ws.receive()
                    if msg.get("bytes"):
                        await session.send_realtime_input(
                            audio=types.Blob(data=msg["bytes"], mime_type="audio/pcm;rate=16000")
                        )
                    elif msg.get("text"):
                        payload = json.loads(msg["text"])
                        if payload.get("type") == "text" and payload.get("text"):
                            await session.send_realtime_input(text=payload["text"])
            except WebSocketDisconnect:
                pass

        async def gemini_to_browser():
            while True:
                async for message in session.receive():
                    if message.tool_call and message.tool_call.function_calls:
                        responses = []
                        should_end_call = False
                        for call in message.tool_call.function_calls:
                            fn = TOOL_MAP.get(call.name)
                            args = dict(call.args or {})
                            result = {"error": f"Unknown tool: {call.name}"} if fn is None else fn(**args)
                            await ws.send_json(
                                {"type": "tool", "name": call.name, "args": args, "result": result}
                            )
                            if call.name == "tool_end_call":
                                should_end_call = True
                            responses.append(
                                types.FunctionResponse(
                                    id=call.id, name=call.name, response={"result": result}
                                )
                            )
                        await session.send_tool_response(function_responses=responses)
                        if should_end_call:
                            await ws.send_json({"type": "end_call"})
                            return
                        continue

                    sc = message.server_content
                    if not sc:
                        continue

                    if sc.interrupted:
                        await ws.send_json({"type": "interrupted"})
                    if sc.input_transcription and sc.input_transcription.text:
                        await ws.send_json({"type": "user_text", "text": sc.input_transcription.text})
                    if sc.output_transcription and sc.output_transcription.text:
                        await ws.send_json({"type": "agent_text", "text": sc.output_transcription.text})
                    if sc.turn_complete:
                        await ws.send_json({"type": "turn_complete"})
                    if sc.model_turn and sc.model_turn.parts:
                        for part in sc.model_turn.parts:
                            if part.inline_data and part.inline_data.data:
                                await ws.send_bytes(part.inline_data.data)

        t1 = asyncio.create_task(browser_to_gemini())
        t2 = asyncio.create_task(gemini_to_browser())
        _, pending = await asyncio.wait({t1, t2}, return_when=asyncio.FIRST_COMPLETED)
        for task in pending:
            task.cancel()