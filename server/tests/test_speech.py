"""Recordings: what is accepted, what is sent to the provider, and the route around it."""

import io
import wave
from typing import Any

import httpx2
import pytest
from httpx2 import AsyncClient, Response
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import InterviewSession, Turn, UsageLog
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


async def add_interview(account: Account, db: AsyncSession, *, open_question: bool = True) -> Any:
    session = InterviewSession(
        user_id=account.user.id, type="hr", role="sde", difficulty="easy", num_questions=3
    )
    db.add(session)
    await db.flush()
    if open_question:
        turn = Turn(session_id=session.id, index=0, topic="hr", question="Tell me about you.")
        db.add(turn)
        await db.flush()
        session.current_turn_id = turn.id
    await db.commit()
    return session


async def send(
    client: AsyncClient, account: Account, id_: object, data: bytes, *, more: bool = False
) -> Response:
    files = {"file": ("answer.wav", data, "audio/wav")}
    url = f"/api/v1/interviews/{id_}/answer-audio"
    form = {"more": "true"} if more else {}
    return await client.post(url, files=files, data=form, headers=account.headers)


async def stored(db: AsyncSession, session: InterviewSession) -> Any:
    return await db.scalar(select(Turn.delivery).where(Turn.session_id == session.id))


async def test_recording_becomes_text_and_numbers(
    client: AsyncClient, account: Account, db: AsyncSession
) -> None:
    session = await add_interview(account, db)
    response = await send(client, account, session.id, recording(1.5))
    assert response.json() == {
        "text": speech.OFFLINE_TEXT,
        "delivery": {
            "duration_s": 1.5,
            "longest_pause_s": 0.0,
            "words_per_minute": None,  # the fake provider heard no words
            "fillers_per_minute": None,
            "fillers": {},
            "tips": ["This was short. Add a reason and an example."],
        },
    }
    assert await stored(db, session) == {
        "duration_s": 1.5,
        "longest_pause_s": 0.0,
        "words": None,
        "fillers": {},
    }
    assert (await send(client, account, session.id, b"noise")).status_code == 422

    await finish_session(db, session.id)
    assert (await send(client, account, session.id, recording())).status_code == 409


async def test_more_recordings_make_one_answer(
    client: AsyncClient, account: Account, db: AsyncSession
) -> None:
    session = await add_interview(account, db)
    await send(client, account, session.id, recording(2))
    joined = await send(client, account, session.id, recording(1.5), more=True)
    assert joined.json()["delivery"]["duration_s"] == 3.5

    again = await send(client, account, session.id, recording(1))  # a new try replaces both
    assert again.json()["delivery"]["duration_s"] == 1.0
    assert (await stored(db, session))["duration_s"] == 1.0


async def test_pace_and_fillers_of_a_real_transcript(
    openai: Install, client: AsyncClient, account: Account, db: AsyncSession
) -> None:
    text = "So, um, an index is basically a sorted copy of one column. " * 3  # 36 words
    openai(lambda request: httpx2.Response(200, json={"text": text}))
    session = await add_interview(account, db)
    response = await send(client, account, session.id, recording(12))
    assert response.json()["delivery"] == {
        "duration_s": 12.0,
        "longest_pause_s": 0.0,
        "words_per_minute": 180,
        "fillers_per_minute": 45.0,
        "fillers": {"um": 3, "basically": 3, "so": 3},
        "tips": [
            "You spoke fast. Slow down at the important words, and breathe between ideas.",
            'You said "um" most often. A short silence sounds more confident.',
            "This was short. Add a reason and an example.",
        ],
    }
    assert (await stored(db, session))["words"] == 36


async def test_only_an_open_question_takes_a_recording(
    client: AsyncClient, account: Account, db: AsyncSession
) -> None:
    waiting = await add_interview(account, db, open_question=False)
    response = await send(client, account, waiting.id, recording())
    assert (response.status_code, response.json()["detail"]) == (409, "There is no open question")

    answered = await add_interview(account, db)
    await db.execute(
        update(Turn).where(Turn.session_id == answered.id).values(scores={"overall": 5})
    )
    await db.commit()
    assert (await send(client, account, answered.id, recording())).status_code == 409
    assert await stored(db, answered) is None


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
