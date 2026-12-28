"""Test the talk button (tap / hold / send) without a mic, model or WoW.

    ComunimateVoice\\.venv\\Scripts\\python.exe tools\\test_talk.py
"""
from __future__ import annotations

import sys
import time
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
         "CTRL-SHIFT-F12": "done", "CTRL-SHIFT-F8": "SEND"}


class Mic:
    part = None

    def start(self): pass
    def stop(self): return np.full(cv.SAMPLE_RATE, 0.1, np.float32)

    def take_part(self):
        part, self.part = self.part, None
        return part


class Model:
    def __init__(self, *said): self.said = list(said)
    def transcribe(self, audio): return self.said.pop(0) if self.said else ""


TAP, HOLD, WAIT = 0.05, 0.5, 0.4
SPOKE = ["start", "stop", "text", "'Hello '", "done"]
CASES = [
    # name, talk mode, send mode, what's recognized, steps, expected
    ("both: tap, talk, tap", "both", "check", ["Hello"], ["tap", "tap"], SPOKE),
    ("both: hold", "both", "check", ["Hello"], ["hold"], SPOKE),
    ("both: one tap keeps listening", "both", "check", [], ["tap"], ["start"]),
    ("tap: long press keeps listening", "tap", "check", [], ["hold"], ["start"]),
    ("hold: tap does not latch", "hold", "check", [], ["tap"], ["start", "stop", "done"]),
    ("check: a third tap sends", "both", "check", ["Hello"], ["tap", "tap", "tap"], SPOKE + ["start", "SEND"]),
    ("check: hold adds more", "both", "check", ["Hello", "Bye now"], ["hold", "hold"],
     SPOKE + ["start", "stop", "text", "'Bye now '", "done"]),
    ("check: tap after sending starts over", "both", "check", ["Hello"], ["hold", "tap", "tap"],
     SPOKE + ["start", "SEND", "start"]),
    ("send right away", "both", "send", ["Hello"], ["tap", "tap"], SPOKE + ["SEND"]),
    ("send right away: next tap talks again", "both", "send", ["Hello"], ["tap", "tap", "tap"],
     SPOKE + ["SEND", "start"]),
    ("send right away: silence sends nothing", "both", "send", [], ["tap", "tap"], ["start", "stop", "done"]),
    ("phrases found while talking are joined", "both", "check", ["In party,", "I need heals."],
     ["tap", "part", "tap"], ["start", "stop", "text", "'/p I need heals '", "done"]),
    ("game not in front: ignored", "both", "check", ["Hello"], ["away", "tap"], []),
]

bad = 0
for name, talk, send, said, steps, want in CASES:
    events.clear()
    front = True
    s = cv.VoiceSession(dict(cv.DEFAULT_CONFIG))
    s.recorder, s.transcriber = Mic(), Model(*said)
    s.talk_mode, s.send_mode = talk, send
    for step in steps:
        if step == "away":
            front = False
        elif step == "part":
            s.recorder.part = np.full(cv.SAMPLE_RATE, 0.1, np.float32)
            time.sleep(0.2)
            s.tick()
        else:
            s.press()
            time.sleep(TAP if step == "tap" else HOLD)
            s.release()
        time.sleep(WAIT)
    ok = events == want
    bad += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f"\n     got  {events}\n     want {want}"))
sys.exit(1 if bad else 0)
