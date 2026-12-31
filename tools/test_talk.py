"""Test the talk button (tap / hold / send) without a mic, model or WoW.

    ComunimateVoice\\.venv\\Scripts\\python.exe tools\\test_talk.py
"""
from __future__ import annotations

import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "ComunimateVoice"))
import comunimate_voice as cv  # noqa: E402

events: list[str] = []
front = True
cv.log = lambda msg: None
cv.beep = lambda *a: None
cv.game_in_front = lambda cfg: front
cv.wininput.tap_combo = lambda key: events.append(NAMES[key])
cv.wininput.type_text = lambda text: events.append(repr(text))
NAMES = {"CTRL-SHIFT-F10": "start", "CTRL-SHIFT-F11": "stop", "CTRL-SHIFT-F9": "text",
         "CTRL-SHIFT-F12": "done", "CTRL-SHIFT-ENTER": "SEND", "CTRL-SHIFT-F7": "CANCEL"}


class Mic:
    part = None

    def start(self): pass
    def stop(self): return np.full(cv.SAMPLE_RATE, 0.1, np.float32)

    def take_part(self):
        part, self.part = self.part, None
        return part


class Model:
    def __init__(self, *said): self.said = list(said)

    def transcribe(self, audio):
        said = self.said.pop(0) if self.said else ""
        if said == "slow":
            time.sleep(0.3)
        return said


TAP, HOLD, WAIT = 0.05, 0.5, 0.7
LISTEN = {"after_cancel": "listen"}
BUTTON = {"double_tap": False}
SPOKE = ["start", "stop", "text", "'Hello. '", "done"]
CASES = [
    # name, talk mode, send mode, what's recognized, steps, expected
    ("both: tap, talk, tap", "both", "check", ["Hello"], ["tap", "tap"], SPOKE),
    ("both: hold", "both", "check", ["Hello"], ["hold"], SPOKE),
    ("both: one tap keeps listening", "both", "check", [], ["tap"], ["start"]),
    ("tap: long press keeps listening", "tap", "check", [], ["hold"], ["start"]),
    ("hold: tap does not latch", "hold", "check", [], ["tap"], ["start", "stop", "done"]),
    ("check: a third tap sends", "both", "check", ["Hello"], ["tap", "tap", "tap"], SPOKE + ["start", "SEND"]),
    ("check: hold adds more", "both", "check", ["Hello", "Bye now"], ["hold", "hold"],
     SPOKE + ["start", "stop", "text", "'Bye now. '", "done"]),
    ("check: tap after sending starts over", "both", "check", ["Hello"], ["hold", "tap", "tap"],
     SPOKE + ["start", "SEND", "start"]),
    ("send right away", "both", "send", ["Hello"], ["tap", "tap"], SPOKE + ["SEND"]),
    ("send right away: next tap talks again", "both", "send", ["Hello"], ["tap", "tap", "tap"],
     SPOKE + ["SEND", "start"]),
    ("send right away: silence sends nothing", "both", "send", [], ["tap", "tap"], ["start", "stop", "done"]),
    ("phrases found while talking are joined", "both", "check", ["In party,", "I need heals."],
     ["tap", "part", "tap"], ["start", "stop", "text", "'/p I need heals. '", "done"]),
    ("game not in front: ignored", "both", "check", ["Hello"], ["away", "tap"], []),
    ("double-tap while listening cancels", "both", "check", ["slow"], ["tap", "double"],
     ["start", "stop", "CANCEL", "start", "CANCEL"]),
    ("double-tap, then start over", "both", "check", ["slow", "Better"], ["tap", "double", "tap"],
     ["start", "stop", "CANCEL", "start", "stop", "text", "'Better. '", "done"], LISTEN),
    ("double-tap throws away the words on the bar", "both", "check", ["Hello"], ["hold", "double"],
     SPOKE + ["start", "CANCEL", "start", "CANCEL"]),
    ("send right away: double-tap still cancels", "both", "send", ["Hello"], ["tap", "double"],
     ["start", "stop", "CANCEL", "start", "CANCEL"]),
    ("cancel button while listening", "both", "check", ["Hello"], ["tap", "cancel"], ["start", "CANCEL"], BUTTON),
    ("cancel button on the words", "both", "check", ["Hello"], ["hold", "cancel"], SPOKE + ["CANCEL"], BUTTON),
    ("cancel button, then start over", "both", "check", ["Hello"], ["tap", "cancel"],
     ["start", "CANCEL", "start"], {**BUTTON, **LISTEN}),
    ("cancel button with nothing to cancel", "both", "check", [], ["cancel"], [], BUTTON),
    ("nothing left to send after a cancel", "both", "check", ["Hello"], ["hold", "cancel", "tap"],
     SPOKE + ["CANCEL", "start"], BUTTON),
    ("canceled mid-recognition", "both", "check", ["slow"], ["hold!", "cancel"], ["start", "stop", "CANCEL"], BUTTON),
]

def run(case):
    """One case, in its own process (they're mostly waiting, so run several at once)."""
    global front
    name, talk, send, said, steps, want, *extra = case
    events.clear()
    front = True
    s = cv.VoiceSession(dict(cv.DEFAULT_CONFIG))
    s.recorder, s.transcriber = Mic(), Model(*said)
    s.talk_mode, s.send_mode = talk, send
    for k, v in (extra[0] if extra else {}).items():
        setattr(s, k, v)
    for step in steps:
        if step == "away":
            front = False
        elif step == "part":
            s.recorder.part = np.full(cv.SAMPLE_RATE, 0.1, np.float32)
            time.sleep(0.2)
            s.tick()
        elif step == "cancel":
            s.cancel_press()
        else:
            s.press()
            time.sleep(HOLD if step.startswith("hold") else TAP)
            s.release()
            if step == "double":
                time.sleep(0.1)
                s.press()
                time.sleep(TAP)
                s.release()
        for _ in range(0 if step.endswith("!") else 8):
            time.sleep(WAIT / 8)
            s.tick()
    return name, list(events), want


def check_keys() -> int:
    """The app's real key sender knows every signal key, and the add-on expects the same ones."""
    lua = (Path(__file__).resolve().parent.parent / "Comunimate" / "Core.lua").read_text(encoding="utf-8")
    bad = 0
    for name in ("start", "stop", "text", "done", "send", "cancel"):
        combo = cv.DEFAULT_CONFIG[f"signal_{name}_key"]
        try:
            ok = len(cv.wininput.parse_combo(combo)[0]) == 2 and f'voice{name.title()}Key = "{combo}"' in lua
        except ValueError:
            ok = False
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name} key {combo} works on both sides")
    return bad


WRITTEN = [  # what's recognized -> what's typed
    ("I have no idea how to get out of that.", "I have no idea how to get out of that."),
    ("That's cool, it works", "That's cool, it works."),
    ("Airhorn intensifies,", "Airhorn intensifies."),
    ("Wait for it...", "Wait for it..."),
    ("Where the hell are they?", "Where the hell are they?"),
    ("I don't know where to go, guys. Do you have an idea", "I don't know where to go, guys. Do you have an idea?"),
    ("Hey, can you heal me. I'm low.", "Hey, can you heal me? I'm low."),
    ("Anyone up for Scholo.", "Anyone up for Scholo?"),
    ("In general, anybody want to group", "/general Anybody want to group?"),
    ("You guys ready.", "You guys ready?"),
    ("That's the boss, right.", "That's the boss, right?"),
    ("What's his name", "What's his name?"),
    ("Do it now.", "Do it now."),
    ("Do the quest first.", "Do the quest first."),
    ("Have the tank pull.", "Have the tank pull."),
    ("When I pull, run.", "When I pull, run."),
    ("Anyone can do it.", "Anyone can do it."),
    ("What a fight.", "What a fight!"),
    ("Gz.", "Gz!"),
    ("Nice job guys", "Nice job guys!"),
    ("Run, run, run.", "Run, run, run!"),
    ("Holy shit, I'm tired.", "Holy shit, I'm tired."),
    ("I run every day.", "I run every day."),
    ("It takes 2.5 seconds.", "It takes 2.5 seconds."),
    ("Out of mana.", "OOM."),
    ("John, Kama, wait here", "John, wait here."),
    ("Look at that exclamation point", "Look at that!"),
    ("You coming, question mark.", "You coming?"),
    ("It didn't put a comma", "It didn't put a comma."),
    ("Reply.", "/r"),
    ("Whisper Thrall.", "/w Thrall"),
    ("Whisper Thrall, are you coming", "/w Thrall Are you coming?"),
    ("Thank you.", ""),
    ("word " * 80, None),
]


SAID = [  # "I'll say it": only your own marks, and a last period (even if you shout)
    ("Can you heal me", "Can you heal me."),
    ("Can you heal me question mark", "Can you heal me?"),
    ("Look out", "Look out."),
    ("Look out exclamation point", "Look out!"),
    ("John comma wait here", "John, wait here."),
    ("I'm rooted period i can't do anything", "I'm rooted. I can't do anything."),
    ("Are you there question mark come here", "Are you there? Come here."),
    ("We wiped at 2 point 5 percent", "We wiped at 2.5 percent."),
    ("There's a grace period", "There's a grace period."),
    ("In party we need a tank", "/p We need a tank."),
    ("Reply question mark", "/r ?"),
]


def check_written() -> int:
    bad = 0
    for said, want in WRITTEN:
        got = cv.clean_text(said, cv.DEFAULT_CONFIG | {"replacements": {"out of mana": "OOM"}})
        ok = got == want if want is not None else len(got) <= 255 and got.endswith("word.")
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} writes {want!r}" + ("" if ok else f", got {got!r}"))
    for said, want in SAID:
        got = cv.clean_text(said, cv.DEFAULT_CONFIG | {"punctuation": "say"}, True)
        bad += got != want
        print(f"{'ok  ' if got == want else 'FAIL'} you say it: {want!r}" + ("" if got == want else f", got {got!r}"))
    for said, seconds, want in (("It failed badly. It failed badly.", 1.2, "It failed badly."),
                                ("It failed badly. It failed badly.", 2.4, "It failed badly. It failed badly."),
                                ("Run, run!", 0.4, "Run, run!"), ("We need a big tank", 0.5, "We need a big tank")):
        ok = cv.punctuation.said_once(said, seconds) == want
        bad += not ok
        print(f"{'ok  ' if ok else 'FAIL'} written twice, {seconds}s: {want!r}")
    ear = cv.punctuation.Loudness()
    voice = np.sin(np.arange(cv.SAMPLE_RATE) / 5).astype(np.float32) * 0.05
    heard = [ear.shouted(voice * v) for v in (1, 1.3, 0.8, 1.1, 1.2, 1.5, 3, 1)]
    ok = heard == [False] * 6 + [True, False] and cv.clean_text("Get over here.", cv.DEFAULT_CONFIG, True) == "Get over here!"
    print(f"{'ok  ' if ok else 'FAIL'} shouting gets an exclamation point {'' if ok else heard}")
    return bad + (not ok)


if __name__ == "__main__":
    bad = check_keys() + check_written()
    with ProcessPoolExecutor(6) as pool:
        for name, got, want in pool.map(run, CASES):
            ok = got == want
            bad += not ok
            print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f"\n     got  {got}\n     want {want}"))
    sys.exit(1 if bad else 0)
