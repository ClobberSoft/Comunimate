"""Zip the add-on for CurseForge / GitHub releases: release/Comunimate-addon-<version>.zip

    ComunimateVoice\\.venv\\Scripts\\python.exe tools\\make_addon_zip.py

The zip holds one top-level "Comunimate" folder with standard forward-slash
paths (Windows PowerShell's Compress-Archive writes backslashes, which some
add-on sites and Linux tools read as odd file names instead of folders).
"""
from __future__ import annotations

import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ADDON = ROOT / "Comunimate"


def version() -> str:
    for line in (ADDON / "Comunimate.toc").read_text(encoding="utf-8").splitlines():
        if line.startswith("## Version:"):
            return line.split(":", 1)[1].strip()
    raise SystemExit("no ## Version: in Comunimate.toc")


def main() -> None:
    out = ROOT / "release" / f"Comunimate-addon-{version()}.zip"
    out.parent.mkdir(exist_ok=True)
    files = sorted(p for p in ADDON.rglob("*") if p.is_file())
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in files:
            z.write(p, "Comunimate/" + p.relative_to(ADDON).as_posix())
    print(f"wrote {out.name}: {len(files)} files, {out.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
