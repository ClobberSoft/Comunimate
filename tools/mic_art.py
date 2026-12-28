"""Turn the voice bar's mic picture into Media/mic_gold.tga.

    ComunimateVoice\\.venv\\Scripts\\python.exe tools\\mic_art.py [picture]

With a picture, it's saved as art/mic/mic.png first.
"""
import sys
from pathlib import Path

from PIL import Image

from make_icons import write_tga

ROOT = Path(__file__).resolve().parent.parent
ART = ROOT / "art" / "mic" / "mic.png"

if len(sys.argv) > 1:
    Image.open(sys.argv[1]).convert("RGBA").save(ART)
img = Image.open(ART).convert("RGBA")
# Crop to the mic itself, ignoring nearly invisible specks, then center it.
img = img.crop(img.getchannel("A").point(lambda a: 255 if a > 40 else 0).getbbox())
side = round(max(img.size) * 1.04)
square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
square.alpha_composite(img, ((side - img.width) // 2, (side - img.height) // 2))
write_tga(square.resize((128, 128), Image.LANCZOS), ROOT / "Comunimate" / "Media" / "mic_gold.tga")
print("wrote mic_gold.tga")
