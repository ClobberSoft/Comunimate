"""Ends sentences: "?" for a question, "!" for a cheer or a shout, "." for the rest.

The speech model writes punctuation itself, but often leaves out the last mark,
or puts a period after a question. Marks it chose itself (? and !) are kept.

Or, if you'd rather say them ("say" in the game's settings), it only writes the
marks you say, and a period at the end if you didn't.
"""
from __future__ import annotations

import collections
import re

# Said out loud: "John comma wait exclamation point". ("a comma" is about a comma.)
SPOKEN = [
    (r"question mark", "?"),
    (r"exclamation (?:point|mark)", "!"),
    (r"(?<!\ba )(?<!\bthe )(?<!\bno )(?<!\bany )(?:comma|kama)", ","),
]

LEAD_IN = re.compile(r"^(?:(?:hey|hi|yo|so|ok|okay|well|wait|and|but|or|oh|um|uh|now|guys|dude|man|bro|also|sorry|"
                     r"then|alright|all right)\b[\s,]*)+", re.IGNORECASE)
WHO = r"(?:i|you|u|we|they|he|she|it|this|that|there|these|those|any\w*|some\w*|every\w*)"
THING = r"(?:the|my|your|our|his|her|their|people)"
QUESTION = re.compile("^(?:" + "|".join((
    rf"(?:is|are|was|were|can|could|will|would|should|has|isn't|aren't|wasn't|weren't|can't|couldn't|won't|wouldn't|"
    rf"shouldn't|hasn't)\s+(?:{WHO}|{THING})\b",
    r"am i\b", r"may i\b",
    # Not "do it", "do this" or "have them pull".
    r"(?:do|don't|have|haven't)\s+(?:i|you|u|we|they|any(?:one|body)|people)\b(?! dare)",
    r"(?:does|doesn't|did|didn't)\s+\w",
    # Not "when I pull, run" or "what a fight".
    r"(?:who|what|where|when|why|how|which)\s+(?:is|are|was|were|do|does|did|can|could|will|would|should|has|have|"
    r"am|isn't|aren't|don't|doesn't|didn't|can't|won't)\b",
    r"(?:who|what|where|when|why|how)'(?:s|re|d)\b",
    r"who\s+(?:wants?|needs?|got|knows?|said|did|pulled|died)\b",
    r"how\s+(?:many|much|long|far|often|come|about)\b", r"what\s+(?:about|if|level|time|kind)\b",
    r"which\s+(?:one|way)\b", r"why\s+not\b",
    r"any(?:one|body)\s+(?!can\b|could\b|who\b|that\b|will\b|would\b)\w",
    r"(?:(?:you|u|we|y'all|every(?:one|body))\s+(?:guys\s+|all\s+)?)?ready$",
)) + ")", re.IGNORECASE)
TAG = re.compile(r"(?:,\s*(?:right|huh|eh|yeah|ok|okay)|\b(?:is|are|was|were|do|does|did|can|could|will|would|should|has|have)"
                 r"n't\s+(?:i|you|we|they|he|she|it)|\bor\s+(?:what|not))$", re.IGNORECASE)

CHEER = re.compile(
    r"^(?:(?:oh|ok|okay|yeah|yes|hell|holy|so|very|everyone|guys|dude|man)[\s,]+)*"
    r"(?:gz|grats|gratz|congrats|congratulations|gj|nice|nice one|nice job|good job|great job|well done|awesome|amazing|"
    r"woo+|woohoo|wow|yay|hooray|hell yeah|heck yeah|let's go+|lets go+|for the (?:horde|alliance)|"
    r"run|run away|help|help me|heal me|look ?out|watch out|hurry|hurry up|oh my god|omg|holy (?:shit|crap|cow|moly)|"
    r"happy (?:birthday|new year|holidays)|merry christmas)"
    r"(?:[\s,]+(?:everyone|everybody|guys|all|man|dude|bro|run|go|on the ding))*$"
    r"|^what an? \w", re.IGNORECASE)


# "Period" can be a word too, so only when you say all the marks yourself.
PERIOD = (r"(?<!\ba )(?<!\bthe )(?<!\bthis )(?<!\bthat )(?<!\btime )(?<!\bgrace )(?:period|full stop)", ".")


def say_marks(text: str, periods: bool = False) -> str:
    """Punctuation you said as words."""
    for words, mark in SPOKEN + ([PERIOD] if periods else []):
        text = re.sub(rf"[\s,.!?]*\b{words}\b[,.!?]*", mark, text, flags=re.IGNORECASE)
    if periods:
        text = re.sub(r"(\d) point (?=\d)", r"\1.", text)
        # The model didn't know a sentence started.
        text = re.sub(r"([.?!]\s+)([a-z])", lambda m: m.group(1) + m.group(2).upper(), text)
    return text.lstrip(" ,.!?") if re.search(r"\w", text) else text


def _blocks(audio):
    """How loud each 0.03 seconds is."""
    import numpy as np
    n = len(audio) // 480
    return np.sqrt(np.mean(np.reshape(audio[:n * 480], (n, 480)) ** 2, axis=1))


def voice_seconds(audio) -> float:
    """How long you were making sound, without the quiet."""
    import numpy as np
    loud = _blocks(audio)
    return float(np.sum(loud > np.max(loud) * 0.1)) * 0.03 if len(loud) else 0.0


def said_once(text: str, seconds: float) -> str:
    """The speech model sometimes writes a short phrase twice. If nobody could
    have said it twice in that time, keep it once."""
    words = text.split()
    n = len(words) // 2
    if n < 2 or len(words) % 2 or seconds <= 0 or len(words) / seconds < 5:
        return text
    plain = [re.sub(r"\W", "", w).lower() for w in words]
    return " ".join(words[:n]) if plain[:n] == plain[n:] else text


def mark_for(sentence: str) -> str:
    sentence = LEAD_IN.sub("", sentence.strip().replace("’", "'")) or sentence.strip()
    if QUESTION.search(sentence) or TAG.search(sentence):
        return "?"
    return "!" if CHEER.search(sentence) else "."


def end(text: str) -> str:
    """A period, if it doesn't end with anything."""
    text = re.sub(r"\s+([?!])", r"\1", text.rstrip(" ,;:-"))
    return text + "." if re.search(r"\w[\"')]*$", text) else text


def finish(text: str, shouted: bool = False) -> str:
    """Give every sentence its mark; the last one always gets one."""
    text = end(text)
    if not re.search(r"\w", text):
        return text
    # Sentences ending in one plain period ("..." and "2.5" are left alone).
    parts = re.split(r"(?<=[^.\s][.!?])(\s+|$)", text)
    for i in range(0, len(parts), 2):
        s = parts[i]
        if s.endswith(".") and not s.endswith(".."):
            parts[i] = s[:-1] + mark_for(s[:-1])
    text = "".join(parts)
    if shouted and text.endswith(".") and not text.endswith(".."):
        text = text[:-1] + "!"
    return text


class Loudness:
    """Knows how loud you usually talk, so it can tell when you shout."""

    SHOUT = 2.0  # times your usual
    NEEDED = 4   # phrases before it knows

    def __init__(self):
        self.usual: collections.deque = collections.deque(maxlen=20)

    def shouted(self, audio) -> bool:
        import numpy as np
        blocks = _blocks(audio)
        if len(blocks) < 10:
            return False
        blocks = blocks[blocks > blocks.max() * 0.1]  # without the quiet, or a short phrase would seem quiet
        loud = float(np.percentile(blocks, 80))
        usual = float(np.median(self.usual)) if len(self.usual) >= self.NEEDED else None
        self.usual.append(loud)
        return usual is not None and loud > usual * self.SHOUT
