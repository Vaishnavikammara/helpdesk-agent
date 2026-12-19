"""Speech in and out: Whisper (faster-whisper) and Piper, both run locally.

This module only converts audio to text and text to audio. The transcript goes
through `Helpdesk.ask` like a typed question, so the same guardrails apply.
"""

import io
import re
import threading
import wave
from functools import lru_cache

from faster_whisper import WhisperModel
from piper_tts import PiperVoice
from piper_tts.download_voices import download_voice

from . import config

_lock = threading.Lock()  # one speech job at a time keeps CPU and memory use predictable


@lru_cache(maxsize=1)
def _whisper() -> WhisperModel:
    return WhisperModel(config.WHISPER_MODEL, device="cpu", compute_type="int8",
                        download_root=str(config.DATA_DIR / "whisper"))


@lru_cache(maxsize=1)
def _piper() -> PiperVoice:
    config.VOICE_DIR.mkdir(parents=True, exist_ok=True)
    name = download_voice(config.PIPER_VOICE, config.VOICE_DIR)
    return PiperVoice.load(config.VOICE_DIR / f"{name}.onnx")


def preload() -> None:
    """Download and load both models, so the first spoken question isn't slow."""
    with _lock:
        _whisper()
        _piper()


_DIGIT_WORDS = {"oh": "0", "o": "0", "zero": "0", "one": "1", "two": "2", "to": "2", "too": "2", "three": "3",
                "four": "4", "for": "4", "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9"}
_DIGIT = rf"(\d|{'|'.join(_DIGIT_WORDS)})"
_SPELLED_ID = re.compile(rf"\bE[\s,.-]*{_DIGIT}[\s,.-]*{_DIGIT}[\s,.-]*{_DIGIT}\b", re.IGNORECASE)
# "E one hundred two" can come back as "E100 two", or as "E100 to have". "to" and "for" count
# as digits only before a verb, so "compare E100 to E101" is left alone.
_HUNDREDS_ID = re.compile(
    r"\bE(\d)00[\s,-]+(?:and\s+)?(one|two|three|four|five|six|seven|eight|nine|[1-9]"
    r"|(?:to|too|for)(?=\s+(?:have|has|had|got|is|was|take|taken|use|used)\b))\b",
    re.IGNORECASE,
)


def normalise_ids(text: str) -> str:
    """Turn the ways Whisper writes a spoken employee ID into the form E102."""
    def digit(word: str) -> str:
        return _DIGIT_WORDS.get(word.lower(), word)

    text = _SPELLED_ID.sub(lambda m: "E" + "".join(map(digit, m.groups())), text)
    return _HUNDREDS_ID.sub(lambda m: f"E{m[1]}0{digit(m[2])}", text)


def transcribe(audio: bytes) -> str:
    """Transcribe WebM, Ogg, MP4 or WAV audio. Returns '' if no speech is heard."""
    with _lock:
        segments, _ = _whisper().transcribe(
            io.BytesIO(audio), beam_size=5, vad_filter=True,
            initial_prompt="HR and IT helpdesk. Employee IDs look like E101, E102, E103.",
        )
        return normalise_ids(" ".join(s.text.strip() for s in segments))


def spoken(text: str) -> str:
    """Drop what shouldn't be read aloud (section IDs, markdown) and say employee IDs digit by digit."""
    text = re.sub(r"\bE(\d)(\d)(\d)\b", r"E \1 \2 \3", text)
    text = re.sub(r"\s*\[[^\]]*\b(?:HR|IT)-\d{2}\.\d+[^\]]*\]", "", text)
    text = re.sub(r"\[REDACTED ([A-Z ]+)\]", lambda m: f"redacted {m[1].lower()}", text)
    return re.sub(r"[*_`#]", "", text)


def synthesise(text: str) -> bytes:
    """Return WAV audio."""
    buffer = io.BytesIO()
    with _lock, wave.open(buffer, "wb") as wav:
        _piper().synthesize_wav(spoken(text), wav)
    return buffer.getvalue()


if __name__ == "__main__":
    preload()
    print("Voice models ready.")
