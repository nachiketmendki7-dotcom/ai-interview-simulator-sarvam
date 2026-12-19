"""Quick CLI check to verify your Sarvam AI API key works for Chat and TTS."""

import os
from pathlib import Path
from dotenv import load_dotenv

from sarvam_client import chat_completion, text_to_speech

load_dotenv()


def _load_key() -> str:
    key = os.getenv("SARVAM_API_KEY", "").strip()
    if key and key != "your_sarvam_api_key_here":
        return key
    secrets_path = Path(__file__).parent / ".streamlit" / "secrets.toml"
    if secrets_path.exists():
        for line in secrets_path.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("SARVAM_API_KEY"):
                val = line.split("=", 1)[1].strip().strip('"').strip("'")
                if val and val != "your_sarvam_api_key_here":
                    return val
    return ""


def main() -> None:
    api_key = _load_key()
    if not api_key:
        print("ERROR: Set SARVAM_API_KEY in .streamlit/secrets.toml or .env first.")
        return

    print("1. Testing Sarvam AI Chat Completion...")
    reply = chat_completion(
        messages=[{"role": "user", "content": "Say 'Sarvam AI is ready!' in 4 words."}],
        api_key=api_key,
        max_tokens=30,
    )
    print(f"   Chat OK -> {reply}")

    print("2. Testing Sarvam AI Bulbul TTS...")
    audio_b64 = text_to_speech("Welcome to your mock interview.", api_key=api_key)
    print(f"   TTS OK  -> received {len(audio_b64)} base64 chars of MP3 audio")
    print("\nAll Sarvam AI checks passed!")


if __name__ == "__main__":
    main()
