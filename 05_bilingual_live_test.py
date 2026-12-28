import asyncio
import os
import sys
import wave
from pathlib import Path
from dotenv import load_dotenv
from google import genai
from google.genai import types

from db import (
    book_repair_appointment,
    check_repair_status,
    get_repair_estimate,
    init_db,
)

# Force UTF-8 stdout/stderr on Windows PowerShell
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
load_dotenv(ROOT / ".venv" / "config" / ".env")

api_key = os.getenv("GEMINI_API_KEY")
if not api_key:
    raise SystemExit("ERROR: GEMINI_API_KEY not found")

MODEL = "gemini-live-1"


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
    """Book a repair shop drop-off appointment and return a confirmation ID."""
    return book_repair_appointment(
        customer_name=customer_name,
        contact=contact,
        device_issue=device_issue,
        preferred_time=preferred_time,
    )


TOOL_MAP = {
    "tool_check_repair_status": tool_check_repair_status,
    "tool_get_repair_estimate": tool_get_repair_estimate,
    "tool_book_repair_appointment": tool_book_repair_appointment,
}


def build_config(language_mode: str = "roman_ur") -> types.LiveConnectConfig:
    lang_rules = {
        "en": "Reply only in clear, natural English.",
        "roman_ur": (
            "Reply ONLY in natural Pakistani Roman Urdu (Latin script, like WhatsApp messages in Lahore). "
            "Do NOT use Hindi vocabulary or Devanagari script. "
            "Use Pakistani phrasing like 'tayyar hai', 'intezar', 'rupees', 'hazaar', 'aap'. "
            "Keep ticket IDs, model names (like iPhone 14, Dell XPS 13), and PKR amounts clear."
        ),
        "ur_script": (
            "Reply ONLY in natural Pakistani Urdu using Arabic/Urdu script. "
            "Do NOT use Hindi words or Devanagari. "
            "Keep ticket IDs, device model names, and PKR amounts clear."
        ),
        "auto": (
            "Match the caller's language: English for English, Pakistani Roman Urdu for Urdu/Roman Urdu. "
            "Never use Hindi phrasing."
        ),
    }
    lang_rule = lang_rules.get(language_mode, lang_rules["roman_ur"])

    return types.LiveConnectConfig(
        response_modalities=["AUDIO"],
        system_instruction=(
            "You are the front-desk voice for a phone and laptop repair shop in Pakistan. "
            f"{lang_rule} "
            "Always use your tools for ticket lookups, repair estimates, and bookings. "
            "Never invent statuses or prices. Keep spoken replies to 1-2 short sentences."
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
        ],
        output_audio_transcription=types.AudioTranscriptionConfig(),
    )


async def run_turn(
    client: genai.Client,
    language_mode: str,
    prompt_text: str,
    out_wav: Path,
) -> str:
    config = build_config(language_mode)
    pcm_bytes = bytearray()
    transcript: list[str] = []
    tool_was_called = False
    audio_after_tool = False

    print(f"\n--- Running [{language_mode.upper()}] ---")
    async with client.aio.live.connect(model=MODEL, config=config) as session:
        await session.send_realtime_input(text=prompt_text)

        async def _recv_until_audio_done() -> None:
            nonlocal tool_was_called, audio_after_tool
            while True:
                got_turn_complete = False
                async for message in session.receive():
                    if message.tool_call and message.tool_call.function_calls:
                        tool_was_called = True
                        responses = []
                        for call in message.tool_call.function_calls:
                            fn = TOOL_MAP.get(call.name)
                            args = dict(call.args or {})
                            print(f"[TOOL CALL] {call.name}({args})")
                            result = (
                                {"error": f"Unknown tool: {call.name}"}
                                if fn is None
                                else fn(**args)
                            )
                            print(f"[TOOL RESULT] {result}")
                            responses.append(
                                types.FunctionResponse(
                                    id=call.id,
                                    name=call.name,
                                    response={"result": result},
                                )
                            )
                        await session.send_tool_response(function_responses=responses)
                        continue

                    sc = message.server_content
                    if not sc:
                        continue

                    if sc.model_turn and sc.model_turn.parts:
                        for part in sc.model_turn.parts:
                            if part.inline_data and part.inline_data.data:
                                pcm_bytes.extend(part.inline_data.data)
                                if tool_was_called:
                                    audio_after_tool = True

                    if sc.output_transcription and sc.output_transcription.text:
                        transcript.append(sc.output_transcription.text)

                    if sc.turn_complete:
                        got_turn_complete = True
                        print(
                            f"[EVENT] turn_complete (bytes={len(pcm_bytes)}, "
                            f"tool_called={tool_was_called}, audio_after_tool={audio_after_tool})"
                        )
                        break

                if got_turn_complete and (not tool_was_called or audio_after_tool):
                    break

        try:
            await asyncio.wait_for(_recv_until_audio_done(), timeout=20.0)
        except TimeoutError:
            print(f"[WARN] Timeout waiting for audio on {out_wav.name}")

    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(24000)
        wf.writeframes(bytes(pcm_bytes))

    text_out = "".join(transcript).strip()
    print(f"[{language_mode.upper()}] {out_wav.name} ({len(pcm_bytes)} bytes) -> {text_out}")
    return text_out


async def main() -> None:
    init_db()
    client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})

    await run_turn(
        client=client,
        language_mode="en",
        prompt_text="Customer asks: Can you check ticket 101 status?",
        out_wav=ROOT / "reply_en.wav",
    )
    await run_turn(
        client=client,
        language_mode="roman_ur",
        prompt_text="Customer asks in Roman Urdu: Bhai ticket 102 ka status kya hai aur kitne lagenge?",
        out_wav=ROOT / "reply_roman_ur.wav",
    )


if __name__ == "__main__":
    asyncio.run(main())