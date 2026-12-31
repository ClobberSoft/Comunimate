"""Is there a newer Comunimate? And telling the add-on about it.

Asks GitHub for the latest release's version and notes. That's an ordinary
web request: nothing about you or your PC is added to it.
"""
from __future__ import annotations

import json
import re
import urllib.request
from pathlib import Path

LATEST = "https://api.github.com/repos/ClobberSoft/Comunimate/releases/latest"
DOWNLOAD_URL = "https://github.com/ClobberSoft/Comunimate/releases/latest"
INFO_FILE = "AppInfo.lua"


def numbers(version: str | None) -> tuple[int, ...]:
    found = [int(n) for n in re.findall(r"\d+", version or "")[:3]]
    return tuple(found + [0] * (3 - len(found)))


def newer(a: str | None, b: str | None) -> bool:
    return numbers(a) > numbers(b)


def boosts(notes: str, most: int = 5) -> list[str]:
    """The first bullets of the release notes, short: their bold part, or first sentence."""
    out = []
    for line in notes.splitlines():
        m = re.match(r"\s*[-*]\s+(.*)", line)
        if not m:
            continue
        text = m.group(1)
        bold = re.search(r"\*\*(.+?)\*\*", text)
        text = bold.group(1) if bold else re.split(r"(?<=[.!?])\s", text)[0]
        text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
        text = re.sub(r"[^ -~]", "", text)        # no emoji: WoW's font has none
        text = re.sub(r'[*`"\\|]', "", text).strip(" .:")
        if text:
            out.append(text[:100])
        if len(out) == most:
            break
    return out


def look(timeout: float = 10) -> tuple[str, list[str]]:
    """-> (latest version, what's new)"""
    request = urllib.request.Request(LATEST, headers={
        "User-Agent": "Comunimate-update-check", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(request, timeout=timeout) as reply:
        release = json.loads(reply.read(1_000_000))
    version = ".".join(map(str, numbers(release["tag_name"])))
    return version, boosts(release.get("body") or "")


def app_info(version: str, latest: str | None, news: list[str]) -> str:
    lines = ["-- Written by the Comunimate app: its version, and what's new if a newer one is out.",
             "local _, ns = ...",
             f'ns.app = {{ version = "{version}"']
    if latest and newer(latest, version):
        lines[-1] += f', latest = "{latest}", news = {{'
        lines += [f'\t"{line}",' for line in news] + ["} }"]
    else:
        lines[-1] += " }"
    return "\n".join(lines) + "\n"


def write_info(addon: Path, text: str) -> bool:
    """Leave the note in the add-on's folder. True if it changed. Only where the add-on knows about it."""
    target = addon / INFO_FILE
    if not target.is_file():
        return False
    if target.read_text(encoding="utf-8", errors="replace") == text:
        return False
    target.write_text(text, encoding="utf-8", newline="\n")
    return True
