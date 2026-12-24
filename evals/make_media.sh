#!/bin/sh
# Makes the synthetic voice notes and photos in datasets/media. Needs macOS voices and ffmpeg; the files are committed, so this is rarely run.
set -e
cd "$(dirname "$0")/datasets/media"
voice() { say -v "$2" -o tmp.aiff "$3" && ffmpeg -loglevel error -y -i tmp.aiff -ac 1 -c:a libopus -b:a 24k "$1.ogg" && rm tmp.aiff; }
voice hi_46000 Lekha "भाई साहब, छियालीस हज़ार फाइनल, टोल शामिल है"
voice hi_48500 Lekha "साढ़े अड़तालीस हज़ार लगेगा, टोल अलग"
voice hi_146000 Lekha "एक लाख छियालीस हज़ार टोटल लगेगा"
voice hi_no_price Lekha "गाड़ी है भाई, थोड़ी देर में रेट बताता हूँ"
voice kn_45000 Soumya "ಸರ್, ನಲವತ್ತೈದು ಸಾವಿರ ಆಗುತ್ತೆ, ಟೋಲ್ ಸೇರಿ"
voice en_44500 Rishi "Peenya to Bhiwandi, forty four thousand five hundred total, all inclusive"
uv run --no-project --with pillow python - <<'PY'
import random
from PIL import Image, ImageDraw, ImageFilter, ImageFont
random.seed(1)
font = lambda size: ImageFont.truetype("/System/Library/Fonts/Supplemental/Bradley Hand Bold.ttf", size)
def slip(name, lines, smudge=None):
    im = Image.new("RGB", (900, 560), (236, 228, 208)); d = ImageDraw.Draw(im)
    for i, line in enumerate(lines): d.text((60, 50 + i * 95), line, font=font(58), fill=(28, 34, 92))
    if smudge: im.paste(im.crop(smudge).filter(ImageFilter.GaussianBlur(26)), smudge)
    im.rotate(1.6, fillcolor=(90, 80, 70)).filter(ImageFilter.GaussianBlur(0.8)).save(f"{name}.jpg", quality=72)
slip("slip_46000", ["Sharma Road Carriers", "Peenya - Bhiwandi", "32 ft MXL  14 Ton", "Rs 46,000/- toll incl."])
slip("slip_per_ton", ["Bellary to Chennai", "18 T steel coil", "Rate 1,850 per ton"])
slip("slip_smudged", ["Peenya - Bhiwandi", "14 Ton pharma", "Rs 47,500/- final"], smudge=(40, 225, 480, 330))
Image.effect_noise((640, 480), 40).convert("RGB").save("nothing.jpg", quality=40)
PY
