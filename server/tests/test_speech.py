"""Recordings: what is accepted, what is sent to the provider, and the route around it."""

import io
import wave

import httpx2
import pytest
from httpx2 import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import InterviewSession, UsageLog
from app.services import speech
from app.services.llm import LLMError
from app.services.reports import finish_session
from app.services.speech import UnusableAudio
from tests.conftest import Account, Install


def recording(seconds: float = 1, rate: int = 16_000, channels: int = 1) -> bytes:
    file = io.BytesIO()
    with wave.open(file, "wb") as out:
        out.setparams((channels, 2, rate, 0, "NONE", ""))
        out.writeframes(b"\x01\x02" * round(seconds * rate) * channels)
    return file.getvalue()


def test_samples_are_read() -> None:
    assert speech.read_samples(recording(2)) == b"\x01\x02" * 32_000


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"", "not a WAV"),
        (b"\x1aE\xdf\xa3 a webm file from a browser", "not a WAV"),
        (recording()[:30], "not a WAV"),
        (recording(rate=8_000), "16 kHz"),  # would last twice as long as its size says
        (recording(channels=2), "mono"),
        (recording(0.1), "too short"),
    ],
)
def test_unusable_recordings(data: bytes, message: str) -> None:
    with pytest.raises(UnusableAudio, match=message):
        speech.read_samples(data)


async def test_transcription_with_openai(
    openai: Install, account: Account, db: AsyncSession
) -> None:
    requests = openai(lambda request: httpx2.Response(200, json={"text": " An index is sorted. "}))
    samples = speech.read_samples(recording(30) + b"hidden extra data")
    assert await speech.transcribe(samples, user_id=account.user.id) == "An index is sorted."
    assert requests[0].url.path == "/v1/audio/transcriptions"
    body = requests[0].content
    assert b"gpt-transcribe" in body
    assert recording(30) in body
    assert b"hidden" not in body

    row = (await db.scalars(select(UsageLog))).one()
    assert (row.feature, row.user_id) == ("transcribe", account.user.id)
    assert row.cost_usd == pytest.approx(0.0045 / 2)


async def test_silence_and_failures(openai: Install, account: Account) -> None:
    openai(lambda request: httpx2.Response(200, json={"text": " "}))
    with pytest.raises(UnusableAudio, match="could not hear"):
        await speech.transcribe(b"\x00" * 32_000, user_id=account.user.id)
    openai(lambda request: httpx2.Response(400, json={"error": {"message": "private"}}))
    with pytest.raises(LLMError, match="unavailable"):
        await speech.transcribe(b"\x00" * 32_000, user_id=account.user.id)


# --- Over HTTP ---


async def add_interview(account: Account, db: AsyncSession) -> InterviewSession:
    session = InterviewSession(
        user_id=account.user.id, type="hr", role="sde", difficulty="easy", num_questions=3
    )
    db.add(session)
    await db.commit()
    return session


async def send(client: AsyncClient, account: Account, id_: object, data: bytes) -> Response:
    files = {"file": ("answer.wav", data, "audio/wav")}
    url = f"/api/v1/interviews/{id_}/answer-audio"
    return await client.post(url, files=files, headers=account.headers)


async def test_recording_becomes_text(
    client: AsyncClient, account: Account, db: AsyncSession
) -> None:
    session = await add_interview(account, db)
    response = await send(client, account, session.id, recording(1.5))
    assert response.json() == {"text": speech.OFFLINE_TEXT, "duration_s": 1.5}
    assert (await send(client, account, session.id, b"noise")).status_code == 422

    await finish_session(db, session.id)
    assert (await send(client, account, session.id, recording())).status_code == 409


async def test_long_recordings_are_refused(
    client: AsyncClient, account: Account, db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "max_audio_seconds", 2)
    session = await add_interview(account, db)
    assert (await send(client, account, session.id, recording(2))).status_code == 200
    response = await send(client, account, session.id, recording(3))
    assert (response.status_code, response.json()["detail"]) == (
        413,
        "A recording can last 2 seconds",
    )


async def test_uploads_are_limited(
    client: AsyncClient, account: Account, db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "rate_limit_audio_upload", "1/minute")
    session = await add_interview(account, db)
    assert (await send(client, account, session.id, recording())).status_code == 200
    assert (await send(client, account, session.id, recording())).status_code == 429
