#!/usr/bin/env python3
"""Put the before / bumped / fixed screenshots side by side, one sheet per device.

    python scripts/demo_contact_sheet.py <screenshots folder> <output folder> [name=Label ...]

The screenshots folder holds one subfolder per device, each with before.png,
bumped.png and fixed.png (as written by scripts/demo_screenshots.sh).
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

LABELS = [("before", "Before: target 35"), ("bumped", "Only SDK raised to 37"), ("fixed", "After mvpsync fix")]


def sheet(folder: Path, out: Path, height: int = 900, labels=LABELS) -> None:
    shots = []
    for name, label in labels:
        img = Image.open(folder / f"{name}.png").convert("RGB")
        scale = height / img.height
        shots.append((label, img.resize((int(img.width * scale), height))))
    pad, top = 24, 70
    width = sum(i.width for _, i in shots) + pad * (len(shots) + 1)
    canvas = Image.new("RGB", (width, height + top + pad), "white")
    draw = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype("DejaVuSans-Bold.ttf", 28)
    except OSError:
        font = ImageFont.load_default()
    x = pad
    for label, img in shots:
        draw.text((x, 22), label, fill="black", font=font)
        canvas.paste(img, (x, top))
        x += img.width + pad
    canvas.save(out)


def main() -> int:
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    labels = [tuple(a.split("=", 1)) for a in sys.argv[3:]] or LABELS
    dst.mkdir(parents=True, exist_ok=True)
    for folder in sorted(p for p in src.iterdir() if p.is_dir()):
        if all((folder / f"{n}.png").exists() for n, _ in labels):
            sheet(folder, dst / f"{folder.name}.png", labels=labels)
            print(f"wrote {dst / (folder.name + '.png')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
