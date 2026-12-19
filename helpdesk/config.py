"""Settings, read from the environment or a .env file."""

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

# Groq's free plan limits each model separately, so a second model for the guard doubles the allowance.
LLM_MODEL = os.getenv("LLM_MODEL") or "groq:openai/gpt-oss-120b"
GUARD_MODEL = os.getenv("GUARD_MODEL") or (
    "groq:openai/gpt-oss-20b" if LLM_MODEL == "groq:openai/gpt-oss-120b" else LLM_MODEL
)

DATABASE_URL = os.getenv("DATABASE_URL") or "postgresql://helpdesk:helpdesk@localhost:5432/helpdesk"

POLICY_DIR = ROOT / "policies"
DATA_DIR = Path(os.getenv("DATA_DIR") or ROOT / "data")
CHROMA_DIR = DATA_DIR / "chroma"
VOICE_DIR = DATA_DIR / "voices"

WHISPER_MODEL = os.getenv("WHISPER_MODEL") or "base.en"
PIPER_VOICE = os.getenv("PIPER_VOICE") or "en_US-lessac-medium"
