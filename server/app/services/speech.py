"""Spoken answers to text. The questions are spoken by the browser (docs/decisions.md, 7).

The recording exists only in memory: it is checked, transcribed and forgotten.
"""

import io
import time
import wave
from uuid import UUID

from openai import OpenAIError

from app.config import get_settings
from app.services import llm
from app.services.delivery import SAMPLE_RATE

BYTES_PER_SECOND = SAMPLE_RATE * 2  # 16 bits, one channel
# Without this, the model leaves out the sounds that delivery.py wants to count.
PROMPT = (
    "A candidate answers a question in a job interview. Write down every word as it was spoken, "
    "including filler words such as um, uh, like and basically."
)
OFFLINE_TEXT = (
    "This is sample text, because the AI service is switched off here and nobody listened to your "
    "recording. Please type your answer instead."
)


class UnusableAudio(Exception):
    """The user can fix this with another recording. Shown as a 422."""


def max_bytes() -> int:
    """The longest recording we accept, plus half a second and the header."""
    return round((get_settings().max_audio_seconds + 0.5) * BYTES_PER_SECOND) + 1024


def read_samples(data: bytes) -> bytes:
    """The bare samples of a WAV file in the one format our client sends.

    With a fixed format, the size says how long a recording is. A compressed file of the same size
    could last for hours, and transcription is paid by the minute.
    """
    try:
        with wave.open(io.BytesIO(data)) as file:
            found = (file.getframerate(), file.getnchannels(), file.getsampwidth())
            samples: bytes = file.readframes(file.getnframes())
    except (wave.Error, EOFError):
        raise UnusableAudio("This is not a WAV recording") from None
    if found != (SAMPLE_RATE, 1, 2):
        raise UnusableAudio("The recording must be mono with 16 bits and 16 kHz")
    if len(samples) < BYTES_PER_SECOND // 2:
        raise UnusableAudio("The recording is too short. Press the button and speak")
    return samples


async def transcribe(samples: bytes, *, user_id: UUID) -> str:
    settings = get_settings()
    if settings.llm_provider == "fake":
        await llm.log_usage("transcribe", "fake", user_id=user_id)
        return OFFLINE_TEXT

    # A new file around the samples we measured, so nothing else of the upload is passed on.
    file = io.BytesIO()
    with wave.open(file, "wb") as out:
        out.setparams((1, 2, SAMPLE_RATE, 0, "NONE", ""))
        out.writeframes(samples)
    started = time.perf_counter()
    try:
        result = await llm.openai_client().audio.transcriptions.create(
            model=settings.openai_stt_model,
            file=("answer.wav", file.getvalue(), "audio/wav"),
            language="en",
            prompt=PROMPT,
        )
    except OpenAIError as error:
        raise llm.provider_failed(error) from error
    minutes = len(samples) / BYTES_PER_SECOND / 60
    await llm.log_usage(
        "transcribe",
        settings.openai_stt_model,
        user_id=user_id,
        cost_usd=minutes * settings.price_per_minute_stt,
        latency_ms=round((time.perf_counter() - started) * 1000),
    )
    if not result.text.strip():
        raise UnusableAudio("We could not hear any words. Check your microphone and try again")
    return result.text.strip()
