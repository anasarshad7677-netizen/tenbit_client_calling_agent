import asyncio
import os
from pathlib import Path
from dotenv import load_dotenv
from google import genai
from google.genai import types

# Checks E:\client_repair_agent\.env first, then .venv\config\.env
ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
load_dotenv(ROOT / ".venv" / "config" / ".env")

api_key = os.getenv("GEMINI_API_KEY")
if not api_key:
    raise SystemExit("ERROR: GEMINI_API_KEY not found in .env or .venv/config/.env")

print("Key loaded:", api_key[:6] + "..." + api_key[-4:])


async def main() -> None:
    client = genai.Client(
        api_key=api_key,
        http_options={"api_version": "v1beta"},
    )
    config = types.LiveConnectConfig(response_modalities=["AUDIO"])

    async with client.aio.live.connect(model="gemini-live-1", config=config) as session:
        print("SUCCESS: Connected to Gemini Live API!")


if __name__ == "__main__":
    asyncio.run(main())