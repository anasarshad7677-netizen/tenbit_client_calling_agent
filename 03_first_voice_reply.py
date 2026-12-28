import asyncio
import os
import wave
from pathlib import Path
from dotenv import load_dotenv
from google import genai
from google.genai import types

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
load_dotenv(ROOT / ".venv" / "config" / ".env")

api_key = os.getenv("GEMINI_API_KEY")
if not api_key:
    raise SystemExit("ERROR: GEMINI_API_KEY not found")

MODEL = "gemini-live-1"


async def main() -> None:
    client = genai.Client(
        api_key=api_key,
        http_options={"api_version": "v1beta"},
    )

    config = types.LiveConnectConfig(
        response_modalities=["AUDIO"],
        system_instruction=(
            "You are the front-desk voice for a phone and laptop repair shop. "
            "Reply in one short, natural sentence."
        ),
        speech_config=types.SpeechConfig(
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name="Kore")
            )
        ),
        output_audio_transcription=types.AudioTranscriptionConfig(),
    )

    pcm_bytes = bytearray()
    transcript: list[str] = []

    async with client.aio.live.connect(model=MODEL, config=config) as session:
        await session.send_realtime_input(
            text="A customer asks: do you fix cracked iPhone screens today?"
        )

        async for message in session.receive():
            sc = message.server_content
            if not sc:
                continue

            if sc.model_turn:
                for part in sc.model_turn.parts:
                    if part.inline_data and part.inline_data.data:
                        pcm_bytes.extend(part.inline_data.data)

            if sc.output_transcription and sc.output_transcription.text:
                transcript.append(sc.output_transcription.text)

            if sc.turn_complete:
                break

    out_wav = ROOT / "first_reply.wav"
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(24000)
        wf.writeframes(bytes(pcm_bytes))

    print("Transcript:", "".join(transcript).strip())
    print(f"Audio saved: {out_wav} ({len(pcm_bytes)} bytes)")


if __name__ == "__main__":
    asyncio.run(main())