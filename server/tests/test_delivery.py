"""Speaking analytics on fixed recordings and transcripts."""

from array import array
from typing import Any

import pytest

from app.services import delivery
from app.services.delivery import Measured

PRAISE = "Good pace and clear speech. Keep it like this."
SHORT = "This was short. Add a reason and an example."


def sound(seconds: float, level: int = 3000) -> bytes:
    """A tone at `level` of 32768, 16 kHz, 16 bits."""
    return array("h", [level, -level] * round(seconds * 8000)).tobytes()


def silence(seconds: float) -> bytes:
    return bytes(round(seconds * 16_000) * 2)


def measured(duration: float, words: int | None, **changes: Any) -> Measured:
    values: Measured = {
        "duration_s": duration,
        "longest_pause_s": 1.0,
        "words": words,
        "fillers": {},
    }
    return values | changes  # type: ignore[return-value]


# --- Timing from the sound ---


def test_silence_before_and_after_is_not_counted() -> None:
    samples = silence(1) + sound(2) + silence(3) + sound(1) + silence(0.5)
    assert delivery.timing(samples) == (6.0, 3.0)


def test_a_quiet_hum_counts_as_a_pause() -> None:
    hum = 150  # louder than SILENCE_LEVEL, but far below the voice
    samples = sound(1, hum) + sound(2) + sound(2, hum) + sound(1) + sound(1, hum)
    assert delivery.timing(samples) == (5.0, 2.0)


def test_one_loud_click_does_not_set_the_level() -> None:
    assert delivery.timing(sound(3, 2000) + sound(0.1, 32_000)) == (3.1, 0.0)


def test_only_noise_is_no_speech() -> None:
    assert delivery.timing(sound(2, 50)) == (0.0, 0.0)
    assert delivery.timing(silence(2)) == (0.0, 0.0)


# --- Counting in the transcript ---


@pytest.mark.parametrize(
    ("text", "count"),
    [("It's O(n log n), isn't it?", 6), ("a - b", 2), ("", 0), ("  One.  Two  ", 2)],
)
def test_words(text: str, count: int) -> None:
    assert delivery.count_words(text) == count


def test_fillers() -> None:
    text = "So, I mean, it is like a tree. Basically, um, uh, it is, like, fast. So the answer"
    assert delivery.count_fillers(text) == {
        "i mean": 1,
        "basically": 1,
        "um": 1,
        "uh": 1,
        "so": 1,  # "So the answer" is a normal word
        "like": 1,  # "like a tree" too
    }


def test_fillers_are_whole_words_and_the_most_frequent_comes_first() -> None:
    assert delivery.count_fillers("Summary: the umbrella is factually right") == {}
    assert list(delivery.count_fillers("Uh, um, then um and um.")) == ["um", "uh"]


def test_measure_without_a_transcript() -> None:
    assert delivery.measure(None, sound(1)) == measured(1.0, None, longest_pause_s=0.0)
    assert delivery.measure("Um, yes.", sound(1))["words"] == 2


# --- What the user sees ---


def test_good_answer_gets_praise() -> None:
    result = delivery.describe(measured(60, 130, fillers={"um": 2}))
    assert (result.words_per_minute, result.fillers_per_minute) == (130, 2.0)
    assert result.tips == [PRAISE]


def test_each_problem_gets_one_tip() -> None:
    fast = delivery.describe(measured(30, 100, fillers={"like": 2, "um": 1}, longest_pause_s=5))
    assert fast.words_per_minute == 200
    assert fast.tips == [
        "You spoke fast. Slow down at the important words, and breathe between ideas.",
        'You said "like" most often. A short silence sounds more confident.',
        "In a long pause, say what you are thinking about. Interviewers like to hear it.",
    ]
    slow = delivery.describe(measured(60, 90))
    assert slow.tips == ["You spoke slowly. Decide on your first sentence before you start."]


@pytest.mark.parametrize(("duration", "words"), [(4, 20), (60, None)])
def test_no_pace_from_too_little(duration: float, words: int | None) -> None:
    result = delivery.describe(measured(duration, words))
    assert (result.words_per_minute, result.fillers_per_minute) == (None, None)
    assert PRAISE not in result.tips
    assert (SHORT in result.tips) is (duration < delivery.SHORT_ANSWER)


def test_answers_are_joined() -> None:
    first = measured(10.24, 30, fillers={"um": 1}, longest_pause_s=2.0)
    second = measured(20.0, 40, fillers={"so": 2, "um": 2}, longest_pause_s=3.5)
    assert delivery.join(first, second) == {
        "duration_s": 30.2,
        "longest_pause_s": 3.5,
        "words": 70,
        "fillers": {"um": 3, "so": 2},
    }
    assert delivery.join(first, measured(5, None))["words"] is None


def test_summary_skips_typed_answers() -> None:
    first, second = measured(60, 100), measured(60, 160, fillers={"um": 6})
    summary = delivery.summarise([None, first, None, second])
    assert summary == delivery.describe(delivery.join(first, second))
    assert summary is not None
    assert (summary.words_per_minute, summary.fillers_per_minute) == (130, 3.0)
    assert delivery.summarise([None, None]) is None
    assert delivery.summarise([]) is None
