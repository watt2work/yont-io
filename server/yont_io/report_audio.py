"""Wire format shared by the facility API and the native Turkish speech process."""

import io
import wave
from pathlib import Path
from struct import error as StructError

from pydantic import BaseModel, ConfigDict, Field

DEFAULT_SOCKET = Path.home() / ".local/share/yont-io-report-voice/run/ema.sock"
MAX_WAV_BYTES = 12 * 1024 * 1024


class SpeechRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    text: str = Field(min_length=1, max_length=400)


def check_wav(data: bytes):
    """Accept a complete, nonempty mono PCM16 recording from EMA Lightning 1.1.2."""
    try:
        with wave.open(io.BytesIO(data)) as audio:
            frames = audio.getnframes()
            if (audio.getnchannels(), audio.getsampwidth(), audio.getframerate()) == (1, 2, 48000):
                if 0 < frames <= MAX_WAV_BYTES // 2 and len(audio.readframes(frames)) == 2 * frames:
                    return
    except (EOFError, OSError, ValueError, RuntimeError, StructError, wave.Error):
        pass
    raise ValueError("Invalid EMA WAV")
