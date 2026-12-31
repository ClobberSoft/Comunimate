"""Comunimate Voice engine: hold a controller button, talk, and your words are typed into WoW chat.

Speech recognition runs on this PC (faster-whisper). Nothing is sent online
after the one-time model download.

Normally this runs inside the tray helper (helper.py). For testing it also runs
on its own in a console:

    python comunimate_voice.py               run it
    python comunimate_voice.py --buttons     show controller button names as you press them
    python comunimate_voice.py --mics        list microphones
"""
from __future__ import annotations

import argparse
import collections
import gc
import json
import os
import queue
import re
import sys
import threading
import time
from pathlib import Path
from typing import Callable

# Must be set before pygame loads SDL.
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
# Keep reading the controller while WoW (not this program) is in front.
os.environ.setdefault("SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS", "1")
# Leave the PS5 lights alone (WoW colors them by faction).
os.environ.setdefault("SDL_JOYSTICK_HIDAPI_PS5_PLAYER_LED", "0")
# Windows without Developer Mode can't make symlinks; the model cache works anyway.
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

import numpy as np
import sounddevice as sd

import punctuation
import wininput

HERE = Path(__file__).resolve().parent
# Settings and logs live in the user's profile so updates never overwrite them.
APP_DIR = Path(os.environ.get("APPDATA") or HERE) / "Comunimate"
DATA_DIR = Path(os.environ.get("LOCALAPPDATA") or HERE) / "Comunimate"
CONFIG_PATH = APP_DIR / "config.json"
LOG_PATH = DATA_DIR / "voice.log"
# Default settings shipped with the app (copied to CONFIG_PATH on first run).
BUNDLED_CONFIG = (Path(getattr(sys, "_MEIPASS", HERE)) if getattr(sys, "frozen", False) else HERE) / "config.json"
SAMPLE_RATE = 16000

DEFAULT_CONFIG = {
    "push_to_talk_button": "mic",
    "model": "small.en",
    "device": "cpu",
    "compute_type": "int8",
    "language": "en",
    "microphone": None,
    "game_processes": ["wow.exe", "wowclassic.exe", "wowb.exe", "wowt.exe", "wowforever.exe"],
    "only_when_game_focused": True,
    "cpu_threads": 4,  # recognition is short bursts; leave the other cores to the game
    "add_trailing_space": True,
    "punctuation": "guess",  # or "say": only what you say, and a last period (set in the game)
    "beep": True,
    "rumble": False,
    "max_chars": 255,
    "check_for_updates": True,  # asks GitHub, at most twice a day
    # WoW doesn't pass the PS5 mic button to add-ons when the keyboard is closed,
    # so we tell the add-on what's happening with key combos it listens for.
    "signal_addon": True,
    "signal_start_key": "CTRL-SHIFT-F10",
    "signal_stop_key": "CTRL-SHIFT-F11",
    "signal_text_key": "CTRL-SHIFT-F9",   # your words are about to be typed
    "signal_done_key": "CTRL-SHIFT-F12",  # that was all of them (or there were none)
    # Send the message. With Enter in it, it also sends when WoW's own chat box is
    # open (a reply, say): that box keeps every key to itself, so bindings don't run.
    "signal_send_key": "CTRL-SHIFT-ENTER",
    "signal_cancel_key": "CTRL-SHIFT-F7",  # throw it away
    "vocabulary": "",
    "replacements": {},
}

# SDL GameController button numbers. Names cover PlayStation, Xbox and Steam.
BUTTONS = {
    "cross": 0, "a": 0,
    "circle": 1, "b": 1,
    "square": 2, "x": 2,
    "triangle": 3, "y": 3,
    "create": 4, "share": 4, "back": 4, "view": 4, "select": 4,
    "ps": 5, "guide": 5, "home": 5, "steam": 5, "xbox": 5,
    "options": 6, "start": 6, "menu": 6,
    "l3": 7, "ls": 7, "r3": 8, "rs": 8,
    "l1": 9, "lb": 9, "r1": 10, "rb": 10,
    "dpad_up": 11, "dpad_down": 12, "dpad_left": 13, "dpad_right": 14,
    "mic": 15, "misc": 15,
    "paddle1": 16, "r4": 16, "paddle2": 17, "l4": 17,
    "paddle3": 18, "r5": 18, "paddle4": 19, "l5": 19,
    "touchpad": 20,
}
# WoW's controller button names (as the add-on saves them) -> SDL button numbers.
WOW_PAD_SDL = {
    "PAD1": 0, "PAD2": 1, "PAD3": 2, "PAD4": 3,
    "PADBACK": 4, "PADSYSTEM": 5, "PADFORWARD": 6,
    "PADLSTICK": 7, "PADRSTICK": 8, "PADLSHOULDER": 9, "PADRSHOULDER": 10,
    "PADDUP": 11, "PADDDOWN": 12, "PADDLEFT": 13, "PADDRIGHT": 14,
    "PAD5": 15, "PADSOCIAL": 15,
    "PADPADDLE1": 16, "PADPADDLE2": 17, "PADPADDLE3": 18, "PADPADDLE4": 19,
    "PAD6": 20,
}

BUTTON_NAMES = {
    0: "cross / A", 1: "circle / B", 2: "square / X", 3: "triangle / Y",
    4: "create / view", 5: "PS / guide", 6: "options / menu", 7: "L3", 8: "R3",
    9: "L1", 10: "R1", 11: "dpad_up", 12: "dpad_down", 13: "dpad_left", 14: "dpad_right",
    15: "mic", 16: "paddle1", 17: "paddle2", 18: "paddle3", 19: "paddle4", 20: "touchpad",
}

# Things Whisper sometimes "hears" in silence or noise.
PHANTOM_PHRASES = {"you", "thank you", "thanks for watching", "bye", "thank you for watching", ""}

LOG_MAX_BYTES = 1_000_000


# ----------------------------------------------------------------------------
# Logging and settings
# ----------------------------------------------------------------------------

def log(msg: str) -> None:
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    if sys.stdout:
        try:
            print(line[11:], flush=True)
        except OSError:
            pass
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        if LOG_PATH.exists() and LOG_PATH.stat().st_size > LOG_MAX_BYTES:
            LOG_PATH.replace(LOG_PATH.with_suffix(".old.log"))
        with LOG_PATH.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


class ConfigError(Exception):
    pass


def load_config() -> dict:
    """Read settings, creating the settings file from the defaults on first run."""
    cfg = dict(DEFAULT_CONFIG)
    if not CONFIG_PATH.exists():
        APP_DIR.mkdir(parents=True, exist_ok=True)
        if BUNDLED_CONFIG.exists():
            CONFIG_PATH.write_bytes(BUNDLED_CONFIG.read_bytes())
    if CONFIG_PATH.exists():
        try:
            cfg.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
        except json.JSONDecodeError as e:
            raise ConfigError(f"{CONFIG_PATH.name} has a mistake on line {e.lineno}: {e.msg}") from e
    if cfg["signal_send_key"] == "CTRL-SHIFT-F8":  # before 0.14
        cfg["signal_send_key"] = DEFAULT_CONFIG["signal_send_key"]
    return cfg


def save_config(cfg: dict) -> None:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2), encoding="utf-8")


def resolve_button(value) -> int:
    if isinstance(value, int):
        return value
    key = str(value).strip().lower().replace(" ", "_").replace("-", "_")
    if key.isdigit():
        return int(key)
    if key not in BUTTONS:
        raise ConfigError(f"Unknown push_to_talk_button '{value}'. Use one of: {', '.join(sorted(BUTTONS))}")
    return BUTTONS[key]


def beep(cfg: dict, freq: int, ms: int = 60) -> None:
    if not cfg["beep"]:
        return
    import winsound
    threading.Thread(target=winsound.Beep, args=(freq, ms), daemon=True).start()


def game_in_front(cfg: dict) -> bool:
    name = wininput.foreground_process_name()
    return name in {p.lower() for p in cfg["game_processes"]}


# ----------------------------------------------------------------------------
# Microphone
# ----------------------------------------------------------------------------

class Recorder:
    """Keeps the mic open and buffers audio while the button is held.

    A short pre-roll is kept so the first word isn't clipped.
    """

    BLOCK = 1024
    # While you're still talking, everything up to a pause is handed over early
    # so only the last bit is left to recognize when you finish.
    PART_SECONDS = 3.0   # at least this much speech
    PAUSE_SECONDS = 0.6  # then this much quiet

    def __init__(self, device, preroll_seconds: float = 0.35):
        self.lock = threading.Lock()
        self.recording = False
        self.chunks: list[np.ndarray] = []
        self.levels: collections.deque = collections.deque(maxlen=160)  # loudness, for the voice columns
        self.loudest = 0.03
        try:
            self.rate = SAMPLE_RATE
            self.stream = self._open(device, SAMPLE_RATE)
        except Exception:
            # Some mics refuse 16 kHz; record at their own rate and resample.
            info = sd.query_devices(device, "input")
            self.rate = int(info["default_samplerate"])
            self.stream = self._open(device, self.rate)
        blocks = max(1, int(preroll_seconds * self.rate / self.BLOCK))
        self.preroll: collections.deque = collections.deque(maxlen=blocks)
        self.stream.start()

    def _open(self, device, rate):
        return sd.InputStream(samplerate=rate, channels=1, dtype="float32",
                              blocksize=self.BLOCK, device=device, callback=self._callback)

    def _callback(self, indata, frames, time_info, status):
        block = indata[:, 0].copy()
        with self.lock:
            if self.recording:
                self.chunks.append(block)
                for half in np.array_split(block, 2):
                    self.levels.append(self._level(half))
            else:
                self.preroll.append(block)

    def _level(self, samples: np.ndarray) -> float:
        """0 (quiet room) to 1 (as loud as you usually get)."""
        loud = float(np.sqrt(np.mean(samples ** 2)))
        self.loudest = max(0.03, loud, self.loudest * 0.998)  # adapts to quiet and loud mics
        return min(1.0, max(0.0, loud - 0.003) / (self.loudest - 0.003)) ** 0.6

    def start(self) -> None:
        with self.lock:
            self.levels.clear()
            self.chunks = list(self.preroll)
            self.recording = True

    def take_part(self) -> np.ndarray | None:
        """The speech so far, if you've just paused. Keeps recording."""
        pause = max(1, round(self.PAUSE_SECONDS * self.rate / self.BLOCK))
        least = round(self.PART_SECONDS * self.rate / self.BLOCK)
        with self.lock:
            if not self.recording or len(self.chunks) < least + pause:
                return None
            loud = [float(np.sqrt(np.mean(c ** 2))) for c in self.chunks]  # 0.06 s each
            speech = float(np.percentile(loud, 90))
            if speech < 0.003 or max(loud[-pause:]) > speech * 0.12:
                return None
            cut = len(self.chunks) - pause // 2  # leave half the pause for each side
            data, self.chunks = self.chunks[:cut], self.chunks[cut:]
        return self._join(data)

    def stop(self) -> np.ndarray:
        with self.lock:
            self.recording = False
            data, self.chunks = self.chunks, []
            self.preroll.clear()
        return self._join(data)

    def _join(self, data: list) -> np.ndarray:
        if not data:
            return np.zeros(0, dtype=np.float32)
        audio = np.concatenate(data)
        if self.rate != SAMPLE_RATE:
            n = int(len(audio) * SAMPLE_RATE / self.rate)
            audio = np.interp(np.linspace(0, len(audio) - 1, n), np.arange(len(audio)), audio)
        return audio.astype(np.float32)

    def close(self) -> None:
        try:
            self.stream.stop()
            self.stream.close()
        except Exception:
            pass


# ----------------------------------------------------------------------------
# Speech to text
# ----------------------------------------------------------------------------

def model_is_downloaded(cfg: dict) -> bool:
    from faster_whisper.utils import download_model
    try:
        download_model(cfg["model"], local_files_only=True)
        return True
    except Exception:
        return False


def download_model(cfg: dict) -> None:
    from faster_whisper.utils import download_model as fw_download
    fw_download(cfg["model"])


class Transcriber:
    def __init__(self, cfg: dict):
        from faster_whisper import WhisperModel
        self.cfg = cfg
        log(f"Loading speech model '{cfg['model']}'...")
        try:
            self.model = WhisperModel(cfg["model"], device=cfg["device"], compute_type=cfg["compute_type"],
                                      cpu_threads=int(cfg["cpu_threads"]))
        except Exception as e:
            if cfg["device"] == "cpu":
                raise
            log(f"Could not use device '{cfg['device']}' ({e}); falling back to CPU.")
            self.model = WhisperModel(cfg["model"], device="cpu", compute_type="int8",
                                      cpu_threads=int(cfg["cpu_threads"]))
        self._tokenizer = None
        self.transcribe(np.zeros(SAMPLE_RATE, dtype=np.float32), warm_up=True)  # the first run is slow
        log("Speech model ready.")

    # Whisper normally works on a fixed 30-second window, so "okay" costs as much
    # as a speech. We hand it only what you said plus a little silence, which is
    # about three times faster. If it isn't sure, it looks again more carefully;
    # only garbled results are redone the normal, slow way.
    WINDOW_MARGIN = 250  # frames of silence after the speech (100 = 1 second)
    MAX_FRAMES = 3000    # 30 seconds
    SURE = -1.0          # average score per word piece; lower is a guess

    def transcribe(self, audio: np.ndarray, warm_up: bool = False) -> str:
        text = self._transcribe(audio, warm_up)
        once = punctuation.said_once(text, punctuation.voice_seconds(audio))
        if once != text:
            log(f'Written twice, but there was only time to say it once: "{text}"')
        return once

    def _transcribe(self, audio: np.ndarray, warm_up: bool = False) -> str:
        from faster_whisper.vad import get_speech_timestamps
        if not warm_up:
            speech = get_speech_timestamps(audio)
            if not speech:
                return ""
            pad = SAMPLE_RATE // 5
            audio = audio[max(0, speech[0]["start"] - pad): speech[-1]["end"] + pad]
        if len(audio) / 160 + self.WINDOW_MARGIN > self.MAX_FRAMES:
            return self._transcribe_full(audio)
        encoded = self._encode_short(audio)
        text, score, garbled = self._decode_short(encoded, len(audio))
        if warm_up:
            return ""
        if not garbled and score < self.SURE:
            again = self._decode_short(encoded, len(audio), beams=2)
            log(f"Wasn't sure ({score:.2f}), looked again ({again[1]:.2f}).")
            text, score, garbled = again
        if garbled:
            log("Garbled, redoing it the slow way.")
            return self._transcribe_full(audio)
        return text

    def _encode_short(self, audio: np.ndarray):
        """The slow half: turn the sound into what the model reads words from."""
        from faster_whisper.audio import pad_or_trim
        features = self.model.feature_extractor(audio)
        frames = min(self.MAX_FRAMES, (features.shape[-1] + self.WINDOW_MARGIN + 99) // 100 * 100)
        return self.model.encode(pad_or_trim(features, frames))

    def _decode_short(self, encoded, samples: int, beams: int = 1) -> tuple[str, float, bool]:
        """Returns (text, how sure: 0 is best, is it garbled?)."""
        from faster_whisper.tokenizer import Tokenizer
        from faster_whisper.transcribe import get_compression_ratio, get_suppressed_tokens
        m = self.model
        if self._tokenizer is None:
            multilingual = m.model.is_multilingual
            self._tokenizer = Tokenizer(m.hf_tokenizer, multilingual, task="transcribe",
                                        language=(self.cfg["language"] or "en") if multilingual else "en")
            self._suppress = get_suppressed_tokens(self._tokenizer, [-1])
            # You say the punctuation: don't let it write its own, or it can't be told apart.
            marks = [i for word, i in m.hf_tokenizer.get_vocab().items()
                     if re.search(r"[,.?!;:]", word) and not word.startswith("<|")]
            self._no_marks = sorted({*self._suppress, *marks})
        tok = self._tokenizer
        vocabulary = self.cfg["vocabulary"]
        prompt = m.get_prompt(tok, tok.encode(" " + vocabulary.strip()) if vocabulary else [],
                              without_timestamps=True)
        # Fast speech is about 5 tokens a second; far beyond that it's babbling.
        limit = min(m.max_length, len(prompt) + 20 + samples // SAMPLE_RATE * 10)
        result = m.model.generate(encoded, [prompt], beam_size=beams, max_length=limit,
                                  return_scores=True, suppress_tokens=self._no_marks if self.cfg["punctuation"] == "say" else self._suppress)[0]
        tokens = result.sequences_ids[0]
        text = tok.decode(tokens).strip()
        garbled = len(prompt) + len(tokens) >= limit - 1 or get_compression_ratio(text) > 2.4
        return text, float(result.scores[0]), garbled

    def _transcribe_full(self, audio: np.ndarray) -> str:
        segments, _ = self.model.transcribe(
            audio,
            language=self.cfg["language"] or None,
            beam_size=5,
            vad_filter=True,
            condition_on_previous_text=False,
            initial_prompt=self.cfg["vocabulary"] or None,
            suppress_tokens=self._no_marks if self.cfg["punctuation"] == "say" else [-1],
        )
        return " ".join(s.text.strip() for s in segments).strip()


# Say the channel first: "In party, we need a tank" -> "/p We need a tank".
CHANNEL_WORDS = {
    "say": "/s ", "party": "/p ", "raid": "/ra ", "raid warning": "/rw ", "guild": "/g ",
    "instance": "/i ", "yell": "/y ", "officer": "/o ",
    "general": "/general ", "trade": "/trade ", "reply": "/r ",
}
# "In party, ...", "Say in party chat, ...", "Send to the guild channel: ...", "Say in say chat ..."
CHANNEL_RE = re.compile(
    r"^\s*(?:(?:say|send|post|speak|talk|type|yell)\s*,?\s+)?"
    r"(?:in|into|to|on)\s*(?:the\s+)?"
    r"(raid warning|say|party|raid|guild|instance|yell|officer|general|trade|reply)"
    r"(?:\s+(?:chat|channel))?\b[\s,.:;!-]*",
    re.IGNORECASE)
# "Reply, on my way" / "Reply: ..." -> whisper back to whoever whispered you last.
REPLY_RE = re.compile(r"^\s*reply\b[\s,.:;!-]*", re.IGNORECASE)
WHISPER_RE = re.compile(r"^\s*(?:whisper|tell|message)\s+(?:to\s+)?([A-Za-zÀ-ɏ]+)\b[\s,.:;!-]*",
                        re.IGNORECASE)


def apply_channel_phrase(text: str) -> str:
    """Turn a spoken channel at the start into a chat command the add-on understands."""
    def rest_of(m):
        rest = text[m.end():].strip()
        return rest[:1].upper() + rest[1:]

    m = CHANNEL_RE.match(text)
    if m:
        return CHANNEL_WORDS[m.group(1).lower()] + rest_of(m)
    m = REPLY_RE.match(text)
    if m:
        return "/r " + rest_of(m)
    m = WHISPER_RE.match(text)
    if m:
        name = m.group(1).capitalize()
        return f"/w {name} " + rest_of(m)
    return text


def clean_text(text: str, cfg: dict, shouted: bool = False) -> str:
    text = " ".join(text.split())
    if re.sub(r"[^\w ]", "", text).strip().lower() in PHANTOM_PHRASES:
        return ""
    say = cfg["punctuation"] == "say"
    text = punctuation.say_marks(text, periods=say)
    if cfg.get("channel_phrases", True):
        text = apply_channel_phrase(text)
    for spoken, written in cfg["replacements"].items():
        pattern = r"(?<![\w'])" + re.escape(spoken) + r"(?![\w'])"
        text = re.sub(pattern, written.replace("\\", "\\\\"), text, flags=re.IGNORECASE)
    text = text.replace("|", "/")  # WoW treats | as a formatting code
    # Only the message itself: "/w Thrall " alone gets no period.
    command = re.match(r"(?:/w\s+\S+\s*|/\S+\s*)?", text).group()
    message = text[len(command):][:cfg["max_chars"] - len(command) - 1]  # space for the mark
    text = command + (punctuation.end(message) if say else punctuation.finish(message, shouted))
    return text[: cfg["max_chars"]].strip()


# ----------------------------------------------------------------------------
# A voice session: mic + model + typing. Can be loaded and unloaded.
# ----------------------------------------------------------------------------

TAP_SECONDS = 0.35       # a press shorter than this is a tap
MAX_TALK_SECONDS = 40.0  # a forgotten "tap to talk" stops by itself
DOUBLE_SECONDS = 0.3     # a second tap this soon after the first cancels
PENDING_SECONDS = 20.0   # how long a tap sends the message you're looking at (Bar.lua uses the same)


class VoiceSession:
    """Holds the speech model and mic while WoW is running.

    on_status(state) is called with "listening", "thinking" or "ready".

    talk_mode (chosen in the game's settings):
        "both"  tap to start and tap to finish, or hold while you talk
        "tap"   tap to start, tap to finish
        "hold"  hold while you talk
    send_mode: "check" shows the message and a tap sends it; "send" sends it right away.

    Canceling: double-tap the talk button, or press the cancel button if one is
    chosen. after_cancel: "stop", or "listen" to start over right away.
    """

    def __init__(self, cfg: dict, on_status: Callable[[str], None] | None = None):
        self.cfg = cfg
        self.on_status = on_status or (lambda state: None)
        self.transcriber: Transcriber | None = None
        self.recorder: Recorder | None = None
        self.jobs: queue.Queue = queue.Queue()
        self.talk_mode = "both"
        self.send_mode = "check"
        self.double_tap = True    # off when there's a cancel button
        self.after_cancel = "stop"
        self.in_game_box = True   # the add-on shows the words (otherwise they go to any open text box)
        self.listening = False
        self.pressed_at: float | None = None  # button down since, if this press started the talking
        self.started_at = 0.0
        self.pending_until = 0.0  # a message is on screen, waiting for a tap to send it
        self.send_at = 0.0        # a tap to send, waiting to see if it's a double-tap
        self.double_until = 0.0   # a press before this is the second tap
        self.canceling = False    # this press is that second tap
        self.busy = False         # recognizing
        self.canceled = 0         # talks up to this number were thrown away
        self.talk_id = 0
        self.last_tick = 0.0
        self.loudness = punctuation.Loudness()
        threading.Thread(target=self._worker, daemon=True).start()

    @property
    def ready(self) -> bool:
        return self.transcriber is not None and self.recorder is not None

    def load(self) -> None:
        if self.transcriber is None:
            self.transcriber = Transcriber(self.cfg)
        if self.recorder is None:
            self.recorder = Recorder(self.cfg["microphone"])
            log("Microphone open.")

    def unload(self) -> None:
        if self.recorder is not None:
            self.recorder.close()
            self.recorder = None
            log("Microphone closed.")
        if self.transcriber is not None:
            self.transcriber = None
            gc.collect()
            log("Speech model unloaded.")

    def _signal(self, key_name: str) -> None:
        if self.cfg["signal_addon"] and game_in_front(self.cfg):
            try:
                wininput.tap_combo(self.cfg[key_name])
            except (OSError, ValueError) as e:
                log(f"Could not signal the add-on: {e}")

    # ---- the talk button ------------------------------------------------------

    def press(self, pad=None) -> None:
        now = time.monotonic()
        if self.listening:  # second tap
            self.finish(pad)
            self.double_until = now + TAP_SECONDS + DOUBLE_SECONDS  # shortened when you let go
            return
        if not self.ready:
            return
        if self.cfg["only_when_game_focused"] and not game_in_front(self.cfg):
            return
        # Listening starts either way, in case you hold the button and talk.
        self.canceling = self.double_tap and now < self.double_until
        self.double_until = 0.0
        if self.canceling:
            self._throw_away()
        self.start(pad)
        self.pressed_at = now

    def start(self, pad=None) -> None:
        self.listening = True
        self.talk_id += 1
        self.started_at = time.monotonic()
        self.pressed_at = None
        self.recorder.start()
        self._signal("signal_start_key")
        beep(self.cfg, 880)
        rumble(self.cfg, pad, 0.25, 70)
        self.on_status("listening")
        log(f"Listening... (in front: {wininput.foreground_process_name() or 'unknown'})")

    def release(self, pad=None) -> None:
        now = time.monotonic()
        if self.double_until > now:  # let go after the tap that finished talking
            self.double_until = min(self.double_until, now + DOUBLE_SECONDS)
        if not self.listening or self.pressed_at is None:
            return
        tap = now - self.pressed_at < TAP_SECONDS
        self.pressed_at = None
        canceling, self.canceling = self.canceling, False
        if tap and canceling:
            if self.after_cancel != "listen":  # else: already listening again
                self._throw_away()
        elif tap and now < self.pending_until:
            self.cancel()
            if self.double_tap:
                self.send_at = self.double_until = now + DOUBLE_SECONDS
            else:
                self._send()
        elif self.talk_mode == "tap" or (tap and self.talk_mode == "both"):
            pass  # keep listening until the next tap
        else:
            self.finish(pad)

    def _send(self) -> None:
        self.send_at = 0.0
        self._signal("signal_send_key")
        log("Tap: sent.")

    def cancel_press(self) -> None:
        """The cancel button. Does nothing when there's nothing to throw away."""
        if not (self.listening or self.busy or self.send_at or time.monotonic() < self.pending_until):
            return
        self._throw_away()
        if self.after_cancel == "listen" and self.ready:
            self.start()

    def _throw_away(self) -> None:
        """Forget what you're saying, what's being worked out and what's on screen."""
        self.canceled = self.talk_id
        self.send_at = 0.0
        self.cancel()
        self.pending_until = 0.0
        self._signal("signal_cancel_key")
        beep(self.cfg, 400)
        self.on_status("ready")
        log("Canceled.")

    def finish(self, pad=None) -> None:
        """Done talking: recognize it."""
        if not self.listening:
            return
        self.listening = False
        self.pressed_at = None
        self.pending_until = 0.0
        audio = self.recorder.stop() if self.recorder else np.zeros(0, dtype=np.float32)
        self._signal("signal_stop_key")
        beep(self.cfg, 600)
        rumble(self.cfg, pad, 0.15, 50)
        self.on_status("thinking")
        self.busy = True
        self.jobs.put((self.talk_id, audio, True, time.monotonic()))

    def cancel(self) -> None:
        """Stop listening and forget what was said."""
        if not self.listening:
            return
        self.listening = False
        self.pressed_at = None
        self.pending_until = 0.0
        if self.recorder:
            self.recorder.stop()
        self.on_status("ready")

    def tick(self) -> None:
        """Call often: hands over finished phrases while you're still talking."""
        now = time.monotonic()
        if self.send_at and now >= self.send_at:
            self._send()
        if not self.listening or not self.recorder or now - self.last_tick < 0.15:
            return
        self.last_tick = now
        if now - self.started_at > MAX_TALK_SECONDS:
            log("Stopped listening after a long time.")
            self.finish()
            return
        part = self.recorder.take_part()
        if part is not None:
            self.jobs.put((self.talk_id, part, False, 0.0))

    def levels(self) -> list[float] | None:
        """Loudness so far, for the voice columns; None when not listening."""
        recorder = self.recorder
        return list(recorder.levels) if self.listening and recorder else None

    # ---- recognizing and typing (its own thread) --------------------------------

    def _worker(self) -> None:
        said: dict[int, list[str]] = {}
        shouted = False  # the last phrase
        while True:
            talk, audio, last, ended = self.jobs.get()
            for old in [t for t in said if t < talk]:
                del said[old]  # canceled
            words = said.setdefault(talk, [])
            try:
                text = "" if talk <= self.canceled else self._recognize(audio)
                if text:
                    words.append(text)
                    shouted = self.loudness.shouted(audio)
                if last and self.send_mode == "send" and self.double_tap:
                    while time.monotonic() < self.double_until:  # it might be a double-tap
                        time.sleep(0.01)
                if last and talk > self.canceled:
                    self._deliver(" ".join(words), ended, shouted)
                    if talk <= self.canceled:  # canceled while it was being typed
                        self.pending_until = 0.0
                        self._signal("signal_cancel_key")
            except Exception as e:
                log(f"Speech recognition failed: {e}")
                if last:
                    beep(self.cfg, 300, 150)
                    self._signal("signal_done_key")
            if last:
                said.pop(talk, None)
                self.busy = talk < self.talk_id and not self.listening
                if not self.listening:
                    self.on_status("ready")

    def _recognize(self, audio: np.ndarray) -> str:
        transcriber = self.transcriber
        if transcriber is None or len(audio) < 0.3 * SAMPLE_RATE:
            return ""
        if float(np.sqrt(np.mean(audio ** 2))) < 0.0015:
            return ""
        return transcriber.transcribe(audio)

    def _deliver(self, said: str, ended: float, shouted: bool = False) -> None:
        cfg = self.cfg
        text = clean_text(said, cfg, shouted)
        if not text:
            log("Heard nothing.")
            beep(cfg, 300, 120)
            self._signal("signal_done_key")
            return
        log(f'Heard: "{text}"  ({time.monotonic() - ended:.1f}s after you finished)')
        if cfg["only_when_game_focused"] and not game_in_front(cfg):
            log(f"WoW is not the active window ({wininput.foreground_process_name() or 'unknown'} is), "
                "so nothing was typed.")
            beep(cfg, 300, 120)
            return
        try:
            # The add-on opens its text box for just this moment, so typing never
            # gets in the way of playing.
            self._signal("signal_text_key")
            time.sleep(0.06)
            wininput.type_text(text + (" " if cfg["add_trailing_space"] else ""))
            time.sleep(0.03)
            self._signal("signal_done_key")
            if not self.in_game_box:
                pass
            elif self.send_mode == "send":
                time.sleep(0.05)
                if self.talk_id == self.canceled:
                    return
                self._signal("signal_send_key")
            else:
                self.pending_until = time.monotonic() + PENDING_SECONDS
            log("Typed into WoW.")
        except OSError as e:
            log(str(e))
            self._signal("signal_done_key")


def rumble(cfg: dict, pad, strength: float, ms: int) -> None:
    if cfg["rumble"] and pad is not None:
        try:
            pad.rumble(strength, strength, ms)
        except Exception:
            pass


# ----------------------------------------------------------------------------
# Controller
# ----------------------------------------------------------------------------

class ControllerReader:
    """Reads controllers through SDL. Call poll() often from one thread."""

    def __init__(self):
        import pygame
        from pygame._sdl2 import controller as sdl_controller
        self.pygame = pygame
        self.sdl = sdl_controller
        # Only what's needed for controller events (no sound, no window).
        pygame.display.init()
        pygame.joystick.init()
        sdl_controller.init()
        self.pads: dict[int, object] = {}

    def poll(self) -> list[tuple[str, int, object]]:
        """Returns [("down" | "up", button, pad)] since the last call."""
        out = []
        pg = self.pygame
        for ev in pg.event.get():
            if ev.type == pg.CONTROLLERDEVICEADDED:
                try:
                    pad = self.sdl.Controller(ev.device_index)
                except Exception as e:
                    log(f"Could not open controller: {e}")
                    continue
                pid = pad.as_joystick().get_instance_id()
                if pid not in self.pads:
                    self.pads[pid] = pad
                    log(f"Controller connected: {pad.name}")
            elif ev.type == pg.CONTROLLERDEVICEREMOVED:
                if self.pads.pop(ev.instance_id, None) is not None:
                    log("Controller disconnected.")
            elif ev.type == pg.CONTROLLERBUTTONDOWN:
                out.append(("down", ev.button, self.pads.get(ev.instance_id)))
            elif ev.type == pg.CONTROLLERBUTTONUP:
                out.append(("up", ev.button, self.pads.get(ev.instance_id)))
        return out

    def discard(self) -> None:
        """Drop queued presses (e.g. from while WoW wasn't running), keep connections."""
        for _ in self.poll():
            pass

    @property
    def connected(self) -> bool:
        return bool(self.pads)


# ----------------------------------------------------------------------------
# Console mode (for testing)
# ----------------------------------------------------------------------------

def list_mics() -> None:
    # Windows lists each mic once per audio system; show only the default one.
    default_api = sd.default.hostapi
    default_in = sd.default.device[0]
    for i, d in enumerate(sd.query_devices()):
        if d["max_input_channels"] > 0 and d["hostapi"] == default_api:
            mark = "  (Windows default)" if i == default_in else ""
            print(f"{i:3d}  {d['name']}{mark}")
    print(f'\nPut the number or name in {CONFIG_PATH} as "microphone".')


def main() -> None:
    parser = argparse.ArgumentParser(description="Talk into WoW chat with a controller button.")
    parser.add_argument("--buttons", action="store_true", help="print button numbers as you press them")
    parser.add_argument("--mics", action="store_true", help="list microphones and exit")
    args = parser.parse_args()

    if args.mics:
        list_mics()
        return

    try:
        cfg = load_config()
        ptt = resolve_button(cfg["push_to_talk_button"])
    except ConfigError as e:
        sys.exit(str(e))

    pads = ControllerReader()
    if args.buttons:
        log("Press controller buttons (Ctrl+C to quit).")
        try:
            while True:
                for kind, button, _ in pads.poll():
                    if kind == "down":
                        log(f"pressed {button} ({BUTTON_NAMES.get(button, '?')})")
                time.sleep(0.01)
        except KeyboardInterrupt:
            return

    session = VoiceSession(cfg)
    session.load()
    log(f"Comunimate Voice is running. Hold '{BUTTON_NAMES.get(ptt, ptt)}' in WoW and talk. Ctrl+C to quit.")
    try:
        while True:
            for kind, button, pad in pads.poll():
                if button == ptt:
                    session.press(pad) if kind == "down" else session.release(pad)
            session.tick()
            time.sleep(0.008)
    except KeyboardInterrupt:
        log("Bye.")


if __name__ == "__main__":
    main()
