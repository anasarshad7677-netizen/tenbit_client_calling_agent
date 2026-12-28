import asyncio
import os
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


async def main() -> None:
    init_db()

    client = genai.Client(
        api_key=api_key,
        http_options={"api_version": "v1beta"},
    )

    config = types.LiveConnectConfig(
        response_modalities=["AUDIO"],
        system_instruction=(
            "You are the front-desk voice for a repair shop. "
            "Always use your tools for ticket lookups, repair price estimates, "
            "and booking appointments. Never invent ticket statuses or prices. "
            "After receiving a tool result, always speak the answer clearly "
            "in one or two short sentences."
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

    pcm_bytes = bytearray()
    transcript: list[str] = []
    tool_was_called = False
    audio_after_tool = False

    async with client.aio.live.connect(model=MODEL, config=config) as session:
        await session.send_realtime_input(
            text="Customer asks: Can you check the status of repair ticket 101?"
        )

        async def _recv_loop() -> None:
            nonlocal tool_was_called, audio_after_tool

            async for message in session.receive():
                if message.tool_call and message.tool_call.function_calls:
                    tool_was_called = True
                    function_responses = []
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

                        function_responses.append(
                            types.FunctionResponse(
                                id=call.id,
                                name=call.name,
                                response={"result": result},
                            )
                        )

                    await session.send_tool_response(
                        function_responses=function_responses
                    )
                    continue

                sc = message.server_content
                if not sc:
                    continue

                if sc.interrupted:
                    print("[EVENT] interrupted")

                if sc.model_turn and sc.model_turn.parts:
                    for part in sc.model_turn.parts:
                        if part.inline_data and part.inline_data.data:
                            chunk = part.inline_data.data
                            pcm_bytes.extend(chunk)
                            if tool_was_called:
                                audio_after_tool = True

                if sc.output_transcription and sc.output_transcription.text:
                    transcript.append(sc.output_transcription.text)

                if sc.turn_complete:
                    print(
                        f"[EVENT] turn_complete (tool_was_called={tool_was_called}, "
                        f"audio_after_tool={audio_after_tool}, bytes={len(pcm_bytes)})"
                    )
                    # If a tool ran and we haven't received post-tool audio yet,
                    # keep listening for the spoken answer instead of exiting early.
                    if not tool_was_called or audio_after_tool:
                        break

        try:
            await asyncio.wait_for(_recv_loop(), timeout=20.0)
        except TimeoutError:
            print("[WARN] Timed out waiting for post-tool audio.")

    out_wav = ROOT / "ticket_101_reply.wav"
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(24000)
        wf.writeframes(bytes(pcm_bytes))

    print("Transcript:", "".join(transcript).strip())
    print(f"Audio saved: {out_wav} ({len(pcm_bytes)} bytes)")


if __name__ == "__main__":
    asyncio.run(main())