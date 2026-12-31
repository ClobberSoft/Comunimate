"""Comunimate helper: lives in the system tray and makes the mic button just work.

* Starts with Windows (set by the installer), hidden in the tray.
* Sleeps until World of Warcraft is running, then loads the speech model and
  opens the mic. When WoW closes it lets go of both again.
* Installs / updates the WoW add-on automatically.
"""
from __future__ import annotations

import ctypes
import os
import re
import sys
import threading
import time
import traceback
import webbrowser
import winreg
from ctypes import wintypes
from pathlib import Path

import wininput

import comunimate_voice as cv  # first: sets SDL options before pygame loads
import addon_installer
import orc_art
import updates
import voice_wave

import psutil
import pystray
from PIL import Image

APP_NAME = "Comunimate"
VERSION = "0.14.0"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
WIKI_URL = "https://github.com/ClobberSoft/Comunimate/wiki"
KOFI_URL = "https://ko-fi.com/clobbersoft"
SCAN_SECONDS = 2.0
UPDATE_CHECK_SECONDS = 12 * 3600
# Tray icon: two looks only (whistling orc on green, yelling orc on red while
# the mic is on). Other states (waiting for WoW, loading...) are in the hover text.


# ----------------------------------------------------------------------------
# Windows bits
# ----------------------------------------------------------------------------

_mutex = None


def already_running() -> bool:
    global _mutex
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    _mutex = kernel32.CreateMutexW(None, False, "Local\\ComunimateHelper")
    return ctypes.get_last_error() == 183  # ERROR_ALREADY_EXISTS


def message_box(text: str) -> None:
    ctypes.windll.user32.MessageBoxW(None, text, APP_NAME, 0x40)


def launch_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    pythonw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    return f'"{pythonw}" "{os.path.abspath(__file__)}"'


def startup_enabled() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.QueryValueEx(key, APP_NAME)
            return True
    except OSError:
        return False


def set_startup(enabled: bool) -> None:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, launch_command())
        else:
            try:
                winreg.DeleteValue(key, APP_NAME)
            except OSError:
                pass


def tray_image(state: str, size: int = 64) -> Image.Image:
    """Whistling orc on green while the mic is off, yelling orc on red while it's on."""
    return orc_art.orc_image(yelling=(state == "listening"), size=size)


# ----------------------------------------------------------------------------
# The helper
# ----------------------------------------------------------------------------

class Helper:
    def __init__(self):
        self.config_problem = None
        try:
            self.cfg = cv.load_config()
            self.ptt = cv.resolve_button(self.cfg["push_to_talk_button"])
        except cv.ConfigError as e:
            self.config_problem = str(e)
            self.cfg = dict(cv.DEFAULT_CONFIG)
            self.ptt = cv.resolve_button(self.cfg["push_to_talk_button"])

        self.state = "sleeping"
        self.detail = "Waiting for World of Warcraft"
        self.quit = threading.Event()
        self.game_exes: list[str] = []
        self.game_running = False
        self.settings_mtime = None
        self.talk_vk: int | None = None
        self.talk_key_held = False
        self.announced_ready = False
        self.downloading = False
        self.latest: str | None = None  # the newest version, if that's newer than this one
        self.news: list[str] = []
        self.checked_updates: float | None = None
        self.told: set[str] = set()
        self.addon_dirs: list[Path] = []
        self.session = cv.VoiceSession(self.cfg, on_status=self.on_voice_status)
        self.cancel_button: int | None = None
        self.wave = voice_wave.VoiceWave(self.wave_levels, cv.log)
        self.icon = pystray.Icon(APP_NAME, tray_image("sleeping"), self.tooltip(), menu=self.build_menu())

    # ---- tray ---------------------------------------------------------------

    def tooltip(self) -> str:
        return f"{APP_NAME}: {self.detail}"[:120]

    def set_state(self, state: str, detail: str) -> None:
        speaking_changed = (state == "listening") != (self.state == "listening")
        self.state, self.detail = state, detail
        try:
            if speaking_changed:
                self.icon.icon = tray_image(state)
            self.icon.title = self.tooltip()
            self.icon.update_menu()
        except Exception:
            pass

    def notify(self, message: str) -> None:
        cv.log(message)
        try:
            self.icon.notify(message, APP_NAME)
        except Exception:
            pass

    def build_menu(self) -> pystray.Menu:
        item = pystray.MenuItem
        return pystray.Menu(
            item(lambda _: self.detail, None, enabled=False),
            item(lambda _: f"Download version {self.latest}", lambda: webbrowser.open(updates.DOWNLOAD_URL),
                 visible=lambda _: bool(self.latest)),
            pystray.Menu.SEPARATOR,
            item("Start with Windows", self.toggle_startup, checked=lambda _: startup_enabled()),
            pystray.Menu.SEPARATOR,
            item("Reinstall WoW add-on", lambda: threading.Thread(
                target=self.install_addon, kwargs={"force": True}, daemon=True).start()),
            item("Open settings file", lambda: os.startfile(cv.CONFIG_PATH)),
            item("Open log", lambda: os.startfile(cv.LOG_PATH)),
            pystray.Menu.SEPARATOR,
            item("Help and wiki", lambda: webbrowser.open(WIKI_URL)),
            item("Support on Ko-fi", lambda: webbrowser.open(KOFI_URL)),
            pystray.Menu.SEPARATOR,
            item(f"Quit {APP_NAME}", self.on_quit),
        )

    def toggle_startup(self) -> None:
        set_startup(not startup_enabled())

    def on_quit(self) -> None:
        self.quit.set()
        self.icon.stop()

    # ---- voice --------------------------------------------------------------

    def on_voice_status(self, status: str) -> None:
        if status == "listening":
            self.wave.wake.set()
            self.set_state("listening", "Listening...")
        elif status == "thinking":
            self.set_state("thinking", "Writing it down...")
        elif self.game_running and self.session.ready:
            self.set_state("ready", "Ready: press the mic button in WoW")

    def wave_levels(self) -> list[float] | None:
        """For the columns in the voice bar: only while listening with WoW in front."""
        levels = self.session.levels()
        return levels if levels is not None and cv.game_in_front(self.cfg) else None

    def wake(self) -> None:
        """WoW started: load the model and open the mic."""
        if self.downloading:
            return  # the download thread wakes us when done
        self.set_state("loading", "Getting voice ready...")
        try:
            self.session.load()
        except Exception as e:
            cv.log(traceback.format_exc())
            self.set_state("error", "Voice couldn't start (see log)")
            self.notify(f"Voice couldn't start: {e}")
            return
        if not self.game_running:  # WoW closed while loading
            self.session.unload()
            return
        self.set_state("ready", "Ready: press the mic button in WoW")
        if not self.announced_ready:
            self.announced_ready = True
            self.notify("Voice is ready. In WoW, tap the mic button (or hold it) and talk.")

    def sleep(self) -> None:
        """WoW closed: free the mic and memory."""
        self.session.unload()
        self.set_state("sleeping", "Waiting for World of Warcraft")

    # ---- add-on + model -----------------------------------------------------

    def install_addon(self, force: bool = False, quiet: bool = False) -> None:
        results = addon_installer.install(self.game_exes, force=force)
        for path, status in results:
            cv.log(f"Add-on {status}: {path}")
        self.addon_dirs = [p for p, s in results if not s.startswith("failed")]
        self.tell_addon()
        if any(s == "newer" for p, s in results) and not self.latest:
            self.tell_once("older", "Your WoW add-on is newer than this app, so voice may not work right. "
                                    "Get the new app: github.com/ClobberSoft/Comunimate/releases")
        changed = [s for p, s in results if s in ("installed", "updated")]
        failed = [(p, s) for p, s in results if s.startswith("failed")]
        if changed:
            extra = " Type /reload in WoW to load it." if self.game_running else ""
            self.notify(f"WoW add-on {'installed' if 'installed' in changed else 'updated'}.{extra}")
        elif force and results and not failed:
            self.notify("WoW add-on is installed and up to date.")
        if failed:
            self.notify("Couldn't install the WoW add-on (see log). Try running WoW, then 'Reinstall WoW add-on'.")
        if not results and not quiet:
            self.notify("Couldn't find WoW: Forever yet. Start the game once and the add-on installs itself.")

    def tell_once(self, about: str, message: str) -> None:
        if about not in self.told:
            self.told.add(about)
            self.notify(message)

    def tell_addon(self) -> None:
        """Add-ons can't go online or see us: leave our version (and what's new) in its folder."""
        text = updates.app_info(VERSION, self.latest, self.news)
        for folder in self.addon_dirs:
            try:
                updates.write_info(folder, text)
            except OSError as e:
                cv.log(f"Couldn't leave a note for the add-on: {e}")

    def check_updates(self) -> None:
        """Asks GitHub, at most twice a day. Never in the way: no internet, no problem."""
        now = time.monotonic()
        if not self.cfg["check_for_updates"] or (
                self.checked_updates is not None and now - self.checked_updates < UPDATE_CHECK_SECONDS):
            return
        self.checked_updates = now
        try:
            version, news = updates.look()
        except Exception as e:
            cv.log(f"Couldn't check for a new version: {e}")
            return
        if not updates.newer(version, VERSION):
            return
        self.latest, self.news = version, news
        self.tell_addon()
        self.icon.update_menu()
        self.tell_once(version, f"Version {version} is out! " + "".join(f"\n- {n}" for n in news[:3])
                       + "\nRight-click the orc to download it.")

    def prepare_model(self) -> None:
        if cv.model_is_downloaded(self.cfg):
            return
        self.downloading = True
        self.set_state("loading", "Downloading voice model (one time)...")
        self.notify("Setting up voice: downloading the speech model (one time, about 500 MB).")
        try:
            cv.download_model(self.cfg)
            self.notify("Voice download finished.")
        except Exception as e:
            cv.log(traceback.format_exc())
            self.set_state("error", "Voice model download failed (see log)")
            self.notify(f"Voice model download failed: {e}. It will retry next start.")
            return
        finally:
            self.downloading = False
        if self.game_running:
            self.wake()
        else:
            self.set_state("sleeping", "Waiting for World of Warcraft")

    def startup_tasks(self) -> None:
        if self.config_problem:
            self.notify(f"Settings problem, using defaults: {self.config_problem}")
        self.check_updates()
        self.install_addon(quiet=False)
        self.prepare_model()

    # ---- main loop ----------------------------------------------------------

    # ---- talk button / key chosen in the game's settings ----------------------

    def saved_variables_file(self) -> Path | None:
        """The newest Comunimate.lua that WoW saved (WTF/Account/*/SavedVariables)."""
        newest = None
        for flavor in addon_installer.find_flavor_dirs(self.game_exes):
            for f in flavor.glob("WTF/Account/*/SavedVariables/Comunimate.lua"):
                if newest is None or f.stat().st_mtime > newest.stat().st_mtime:
                    newest = f
        return newest

    def read_game_settings(self) -> None:
        f = self.saved_variables_file()
        if not f:
            return
        mtime = f.stat().st_mtime
        if mtime == self.settings_mtime:
            return
        self.settings_mtime = mtime
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return
        m = re.search(r'\["talkButton"\]\s*=\s*"([^"]+)"', text)
        if m and m.group(1) in cv.WOW_PAD_SDL:
            ptt = cv.WOW_PAD_SDL[m.group(1)]
            if ptt != self.ptt:
                self.ptt = ptt
                cv.log(f"Talk button from game settings: {m.group(1)}")
        m = re.search(r'\["talkKey"\]\s*=\s*"([^"]+)"', text)
        vk = wininput.WOW_KEY_VK.get(m.group(1)) if m else None
        if vk != self.talk_vk:
            self.talk_vk = vk
            cv.log(f"Talk key from game settings: {m.group(1) if m else 'none'}")
        # How the button works. Missing (older saves): the add-on's defaults.
        m = re.search(r'\["talkMode"\]\s*=\s*"(both|tap|hold)"', text)
        self.session.talk_mode = m.group(1) if m else "both"
        m = re.search(r'\["voiceSend"\]\s*=\s*"(check|send)"', text)
        self.session.send_mode = m.group(1) if m else "check"
        m = re.search(r'\["punctuation"\]\s*=\s*"(guess|say)"', text)
        self.cfg["punctuation"] = m.group(1) if m else "guess"
        self.session.in_game_box = not re.search(r'\["voiceOpensKeyboard"\]\s*=\s*false', text)
        # A cancel button turns double-tap off.
        m = re.search(r'\["cancelButton"\]\s*=\s*"([^"]+)"', text)
        self.cancel_button = cv.WOW_PAD_SDL.get(m.group(1)) if m else None
        self.session.double_tap = self.cancel_button is None
        m = re.search(r'\["afterCancel"\]\s*=\s*"(stop|listen)"', text)
        self.session.after_cancel = m.group(1) if m else "stop"
        # Where the voice columns go: "left bottom width height" (see voice_wave.py).
        m = re.search(r'\["voiceWaveAt"\]\s*=\s*"([\d. ]+)"', text)
        at = tuple(float(v) for v in m.group(1).split()) if m else ()
        off = re.search(r'\["voiceWaves"\]\s*=\s*false', text)
        self.wave.where = at if len(at) == 4 and not off and self.session.in_game_box else None
        cv.log(f"Talking: {self.session.talk_mode}, then {self.session.send_mode}")

    def poll_talk_key(self) -> None:
        """Keyboard / mouse push-to-talk, only while WoW is in front."""
        if not self.talk_vk:
            return
        held = wininput.key_down(self.talk_vk) and cv.game_in_front(self.cfg)
        if held and not self.talk_key_held:
            self.talk_key_held = True
            self.session.press(None)
        elif not held and self.talk_key_held:
            self.talk_key_held = False
            self.session.release(None)

    def find_game(self) -> list[str]:
        names = {n.lower() for n in self.cfg["game_processes"]}
        exes = []
        for proc in psutil.process_iter(["name", "exe"]):
            name = (proc.info.get("name") or "").lower()
            if name in names:
                exes.append(proc.info.get("exe") or "")
        return exes

    def run(self) -> None:
        cv.log(f"{APP_NAME} {VERSION} started.")
        try:  # the game always comes first when the processor is busy
            # Not below normal: on a busy PC (a virus scan, say) Windows then gives us
            # almost no time, and a sentence can take minutes. The game is protected by
            # using only a few threads, in short bursts.
            psutil.Process().nice(psutil.NORMAL_PRIORITY_CLASS)
        except psutil.Error:
            pass
        threading.Thread(target=self.icon.run, daemon=True).start()
        threading.Thread(target=self.startup_tasks, daemon=True).start()

        pads = cv.ControllerReader()
        last_scan = 0.0
        while not self.quit.is_set():
            now = time.monotonic()
            if now - last_scan >= SCAN_SECONDS:
                last_scan = now
                exes = self.find_game()
                if exes and not self.game_running:
                    cv.log("WoW started.")
                    self.game_running = True
                    self.game_exes = exes
                    pads.discard()
                    threading.Thread(target=self.install_addon, kwargs={"quiet": True}, daemon=True).start()
                    threading.Thread(target=self.wake, daemon=True).start()
                    threading.Thread(target=self.check_updates, daemon=True).start()
                elif not exes and self.game_running:
                    cv.log("WoW closed.")
                    self.game_running = False
                    self.session.cancel()
                    self.sleep()

                if self.game_running:
                    self.read_game_settings()
                    self.tell_addon()  # a tiny file; CurseForge blanks it when it updates the add-on

            events = pads.poll()
            if self.game_running:
                for kind, button, pad in events:
                    if button == self.ptt:
                        if kind == "down":
                            self.session.press(pad)
                        else:
                            self.session.release(pad)
                    elif button == self.cancel_button and kind == "down" and cv.game_in_front(self.cfg):
                        self.session.cancel_press()
                self.poll_talk_key()
                self.session.tick()
            time.sleep(0.008 if self.game_running else 0.25)

        self.session.unload()
        cv.log(f"{APP_NAME} stopped.")


def main() -> None:
    if already_running():
        return
    try:
        Helper().run()
    except Exception:
        cv.log(traceback.format_exc())
        message_box(f"{APP_NAME} stopped because of an error.\n\nDetails are in:\n{cv.LOG_PATH}")


if __name__ == "__main__":
    main()
