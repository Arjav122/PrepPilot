"""How an answer was spoken: pace, filler words and pauses. Plain counting, without a model.

The words come from the transcript and the pauses from the sound itself, because the speech-to-text
model returns no times. Only the counts are stored, never the recording.
"""

import re
from array import array
from collections import Counter
from collections.abc import Sequence
from functools import reduce
from itertools import pairwise
from typing import Any, TypedDict

from app.schemas import Delivery

SAMPLE_RATE = 16_000
FRAME = SAMPLE_RATE // 10  # loudness is measured ten times a second
SILENCE_SHARE = 0.1  # quieter than this share of the loud parts is a pause
SILENCE_LEVEL = 100  # of 32768, below this it is noise even if nothing else is louder

# Words that are nearly always filler in a spoken answer, some of them typical for Indian English.
FILLERS = (
    *("um", "umm", "uh", "uhh", "er", "hmm"),
    *("basically", "actually", "literally", "you know", "i mean"),
)
# Normal words, too. They count only where they carry no meaning: "So, ..." or "it is, like, ...".
FILLERS_BEFORE_COMMA = ("so", "like", "okay", "ok", "right")

# Our own rules of thumb for an interview, not a measured truth.
SLOW, FAST = 110, 160  # words per minute
MANY_FILLERS = 5  # per minute
LONG_PAUSE = 4.0  # seconds
SHORT_ANSWER = 20.0
MIN_SECONDS = 5.0  # a pace calculated from less means nothing


class Measured(TypedDict):
    """What is stored. The words are None if nobody transcribed the recording (fake provider)."""

    duration_s: float  # from the first to the last sound
    longest_pause_s: float
    words: int | None
    fillers: dict[str, int]


def measure(text: str | None, samples: bytes) -> Measured:
    duration, pause = timing(samples)
    return {
        "duration_s": duration,
        "longest_pause_s": pause,
        "words": None if text is None else count_words(text),
        "fillers": count_fillers(text or ""),
    }


def timing(samples: bytes) -> tuple[float, float]:
    """Seconds between the first and the last sound, and the longest silence between them."""
    sound = array("h", samples)
    levels = [
        sum(map(abs, sound[start : start + FRAME])) / FRAME for start in range(0, len(sound), FRAME)
    ]
    loud = sorted(levels)[int(len(levels) * 0.95)]  # not the loudest one, which can be a click
    limit = max(SILENCE_LEVEL, loud * SILENCE_SHARE)
    spoken = [number for number, level in enumerate(levels) if level > limit]
    if not spoken:
        return 0.0, 0.0
    pause = max((after - before - 1 for before, after in pairwise(spoken)), default=0)
    return (spoken[-1] - spoken[0] + 1) / 10, pause / 10


def count_words(text: str) -> int:
    return len(re.findall(r"\w\S*", text))


def count_fillers(text: str) -> dict[str, int]:
    """Most frequent first."""
    lowered = text.lower()
    always = re.findall(rf"\b({'|'.join(FILLERS)})\b", lowered)
    sometimes = re.findall(rf"\b({'|'.join(FILLERS_BEFORE_COMMA)}),", lowered)
    return dict(Counter([*always, *sometimes]).most_common())


def join(first: Any, second: Any) -> Measured:
    """Two recordings of one answer, or two answers of one interview, as `Measured`."""
    words = (first["words"], second["words"])
    return {
        "duration_s": round(first["duration_s"] + second["duration_s"], 1),
        "longest_pause_s": max(first["longest_pause_s"], second["longest_pause_s"]),
        "words": None if words[0] is None or words[1] is None else words[0] + words[1],
        "fillers": dict((Counter(first["fillers"]) + Counter(second["fillers"])).most_common()),
    }


def summarise(answers: Sequence[Any]) -> Delivery | None:
    """All spoken answers as one. `answers` are the stored values, None for typed answers."""
    spoken: list[Measured] = [answer for answer in answers if answer]
    return describe(reduce(join, spoken)) if spoken else None


def describe(measured: Measured) -> Delivery:
    duration, words, fillers = measured["duration_s"], measured["words"], measured["fillers"]
    enough = words is not None and duration >= MIN_SECONDS
    minutes = duration / 60
    result = Delivery(
        duration_s=duration,
        longest_pause_s=measured["longest_pause_s"],
        words_per_minute=round((words or 0) / minutes) if enough else None,
        fillers_per_minute=round(sum(fillers.values()) / minutes, 1) if enough else None,
        fillers=fillers,
        tips=[],
    )
    return result.model_copy(update={"tips": tips(result)})


def tips(spoken: Delivery) -> list[str]:
    """One friendly sentence for each thing worth changing, or a word of praise."""
    found = []
    pace = spoken.words_per_minute
    if pace is not None and pace > FAST:
        found.append("You spoke fast. Slow down at the important words, and breathe between ideas.")
    if pace is not None and 0 < pace < SLOW:
        found.append("You spoke slowly. Decide on your first sentence before you start.")
    if (spoken.fillers_per_minute or 0) > MANY_FILLERS:
        word = next(iter(spoken.fillers))
        found.append(f'You said "{word}" most often. A short silence sounds more confident.')
    if spoken.longest_pause_s > LONG_PAUSE:
        found.append(
            "In a long pause, say what you are thinking about. Interviewers like to hear it."
        )
    if 0 < spoken.duration_s < SHORT_ANSWER:
        found.append("This was short. Add a reason and an example.")
    if not found and pace is not None:
        found.append("Good pace and clear speech. Keep it like this.")
    return found
