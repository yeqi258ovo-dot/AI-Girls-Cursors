"""Build four Windows character cursor themes and include the unmodified Gemini theme."""

import argparse
import hashlib
import json
import math
import struct
from pathlib import Path

from PIL import Image, ImageDraw


ROOT = Path(__file__).resolve().parent
ROLES = ("gpt", "claude", "deepseek", "grok")
SIZES = (64,)
HOTSPOTS = {
    "normal": (2, 2), "help": (2, 2), "working": (2, 2), "busy": (14, 14),
    "precision": (15, 17), "text": (11, 24), "handwriting": (2, 30),
    "unavailable": (15, 16), "resize_v": (16, 17), "resize_h": (16, 17),
    "resize_d1": (16, 17), "resize_d2": (16, 17), "move": (16, 17),
    "alternate": (14, 2), "link": (10, 3), "location": (14, 30), "person": (2, 2),
}
STATES = tuple(HOTSPOTS)
# ANI rates are integer sixtieths of a second. Frame 6 is the closed eye.
BLINK_RATES = (28, 28, 28, 28, 28, 28, 7, 28)
BUSY_RATES = (8,) * 8
ACCENTS = {
    "gpt": (139, 108, 192),
    "claude": (211, 107, 52),
    "deepseek": (58, 122, 201),
    "grok": (192, 144, 47),
}


def read_portraits(directory, role):
    images = []
    for expression in ("open", "blink"):
        with Image.open(directory / f"{role}-{expression}.png") as source:
            images.append(source.convert("RGBA"))
    if images[0].size != images[1].size:
        raise ValueError(f"{role}: both expressions must use the same canvas")
    # Ignore nearly invisible atlas-edge noise when locating the illustration.
    bounds = [im.getchannel("A").point(lambda a: 255 if a >= 8 else 0).getbbox()
              for im in images]
    if any(box is None for box in bounds):
        raise ValueError(f"{role}: a portrait is completely transparent")
    # Crop both to one rectangle to prevent movement when a character blinks.
    box = (min(b[0] for b in bounds), min(b[1] for b in bounds),
           max(b[2] for b in bounds), max(b[3] for b in bounds))
    return tuple(im.crop(box) for im in images)


def place_portrait(portrait, size):
    # Leave the upper-left area free for the functional cursor glyph.
    width = round(size * 0.80)
    height = round(size * 0.83)
    scale = min(width / portrait.width, height / portrait.height)
    dimensions = tuple(max(1, round(side * scale)) for side in portrait.size)
    rendered = portrait.resize(dimensions, Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (size, size))
    canvas.alpha_composite(rendered, (size - rendered.width - 1, size - rendered.height - 1))
    return canvas


def hotspot(state, size):
    x, y = HOTSPOTS[state]
    return round(x * size / 64), round(y * size / 64)


def draw_glyph(canvas, state, frame, accent):
    size = canvas.width
    pen = ImageDraw.Draw(canvas)
    dark = (28, 28, 43, 255)
    white = (255, 253, 251, 255)

    def points(coords):
        return [(round(x * size / 64), round(y * size / 64)) for x, y in coords]

    def stroke(coords, color, width):
        pen.line(points(coords), fill=color, width=max(1, round(width * size / 64)))

    def shape(coords, fill=white):
        pen.polygon(points(coords), fill=fill)
        stroke(coords + [coords[0]], dark, 2)

    def ellipse(box, fill, outline=dark, width=2):
        pen.ellipse(points([(box[0], box[1]), (box[2], box[3])]), fill=fill,
                    outline=outline, width=width)

    def spinner(cx, cy, orbit, dot):
        radius = max(1, round(dot * size / 64))
        for i in range(8):
            angle = math.tau * i / 8 - math.pi / 2
            x, y = points([(cx + orbit * math.cos(angle), cy + orbit * math.sin(angle))])[0]
            mix = ((frame - i) % 8) / 8
            fill = tuple(round(value * (1 - mix) + 250 * mix) for value in accent)
            pen.ellipse((x - radius, y - radius, x + radius, y + radius),
                        fill=fill, outline=dark, width=max(1, round(size / 48)))

    if state == "normal":
        arrow = [(2, 2), (2, 35), (10, 28), (16, 39), (22, 36),
                 (16, 25), (28, 25), (2, 2)]
        pen.polygon(points(arrow), fill=white)
        stroke(arrow, dark, 3)
    elif state == "text":
        # The selected insertion point is in the middle of the I-beam.
        strokes = [[(11, 8), (11, 40)], [(4, 7), (11, 9), (18, 7)],
                   [(4, 41), (11, 39), (18, 41)]]
        for color, width in [(dark, 6), (white, 2)]:
            for line in strokes:
                stroke(line, color, width)
    elif state == "busy":
        spinner(14, 14, 10, 3.5)
    elif state in ("help", "working", "person"):
        shape([(2, 2), (2, 27), (8, 21), (13, 30), (18, 27), (13, 18), (21, 18)])
        if state == "working":
            spinner(27, 9, 6, 2.2)
        elif state == "help":
            ellipse((18, 0, 36, 18), white)
            stroke([(23, 6), (24, 4), (28, 4), (30, 6), (30, 8), (27, 10),
                    (27, 12)], dark, 2)
            pen.point(points([(27, 14), (28, 14), (27, 15), (28, 15)]), fill=dark)
        else:
            shape([(18, 22), (19, 17), (22, 14), (30, 14), (34, 17), (35, 22)])
            ellipse((21, 2, 32, 14), white)
    elif state == "precision":
        for color, width in [(dark, 5), (white, 1)]:
            stroke([(15, 2), (15, 32)], color, width)
            stroke([(1, 17), (29, 17)], color, width)
    elif state == "handwriting":
        shape([(2, 30), (5, 20), (22, 3), (25, 2), (29, 6), (29, 9), (12, 26)])
        stroke([(5, 20), (12, 26)], dark, 2)
        stroke([(20, 5), (27, 12)], dark, 2)
        stroke([(4, 28), (6, 26)], dark, 2)
    elif state == "unavailable":
        ellipse((1, 2, 29, 30), dark)
        ellipse((3, 4, 27, 28), (226, 79, 77), None)
        ellipse((7, 8, 23, 24), white)
        stroke([(6, 8), (24, 25)], dark, 6)
        stroke([(6, 8), (24, 25)], (226, 79, 77), 3)
    elif state.startswith("resize_"):
        angle = {"resize_h": 0, "resize_v": math.pi / 2, "resize_d1": math.pi / 4,
                 "resize_d2": -math.pi / 4}[state]
        arrow = [(-15, 0), (-7, -7), (-7, -3), (7, -3), (7, -7),
                 (15, 0), (7, 7), (7, 3), (-7, 3), (-7, 7)]
        shape([(16 + x * math.cos(angle) - y * math.sin(angle),
                17 + x * math.sin(angle) + y * math.cos(angle)) for x, y in arrow])
    elif state == "move":
        arm = [(0, -15), (6, -8), (2, -8), (2, -2), (8, -2), (8, -6)]
        border = []
        for _ in range(4):
            border.extend((16 + x, 17 + y) for x, y in arm)
            arm = [(-y, x) for x, y in arm]
        shape(border)
    elif state == "alternate":
        shape([(14, 2), (2, 16), (9, 16), (9, 31), (19, 31), (19, 16), (26, 16)])
    elif state == "link":
        shape([(10, 3), (13, 3), (14, 5), (14, 14), (16, 12), (18, 12),
               (20, 14), (22, 13), (24, 14), (25, 16), (27, 16), (29, 18),
               (29, 24), (26, 31), (13, 31), (10, 27), (3, 19), (3, 17),
               (5, 15), (7, 15), (10, 18)])
        stroke([(19, 14), (19, 19)], dark, 1)
        stroke([(24, 16), (24, 20)], dark, 1)
    elif state == "location":
        shape([(14, 30), (5, 18), (3, 12), (4, 7), (8, 3), (13, 2), (18, 3),
               (22, 6), (24, 10), (24, 15), (21, 20)], fill=white)
        ellipse((9, 7, 18, 16), accent)
    else:
        raise ValueError(f"Unknown state: {state}")


def encode_cur(image, hot):
    """Encode one Windows cursor image as a 32-bit DIB and a padded 1-bit AND mask."""
    width, height = image.size
    bottom_up = image.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    pixels = bottom_up.tobytes("raw", "BGRA")
    alpha = bottom_up.getchannel("A").tobytes()
    stride = ((width + 31) // 32) * 4
    mask = bytearray(stride * height)
    for y in range(height):
        for x in range(width):
            if alpha[y * width + x] == 0:
                mask[y * stride + x // 8] |= 0x80 >> (x % 8)
    dib_header = struct.pack("<IiiHHIIiiII", 40, width, height * 2, 1, 32, 0,
                             len(pixels), 0, 0, 0, 0)
    dib = dib_header + pixels + mask
    entry = struct.pack("<BBBBHHII", width, height, 0, 0, *hot, len(dib), 22)
    return struct.pack("<HHH", 0, 2, 1) + entry + dib


def chunk(tag, payload):
    pad = b"\0" if len(payload) % 2 else b""
    return tag + struct.pack("<I", len(payload)) + payload + pad


def encode_ani(frames, rates):
    header = struct.pack("<9I", 36, len(frames), len(rates), 0, 0, 0, 0, rates[0], 1)
    rate_data = struct.pack(f"<{len(rates)}I", *rates)
    icons = b"".join(chunk(b"icon", frame) for frame in frames)
    return chunk(b"RIFF", b"ACON" + chunk(b"anih", header) + chunk(b"rate", rate_data)
                 + chunk(b"LIST", b"fram" + icons))


def read_gemini(assets):
    directory = assets / "gemini"
    records = json.loads((directory / "upstream-files.json").read_text(encoding="utf-8-sig"))
    expected = {f"{state}.{ext}" for state in STATES for ext in ("ani", "cur")}
    if len(records) != len(expected) or {r["File"] for r in records} != expected:
        raise ValueError("Gemini source manifest must contain exactly 17 ANI/CUR pairs")
    files = {}
    for record in records:
        name = record["File"]
        data = (directory / "64" / name).read_bytes()
        if hashlib.sha256(data).hexdigest().lower() != record["SHA256"].lower():
            raise ValueError(f"Gemini source differs from release asset: {name}")
        files[name] = data
    return files


def build(assets, output, previews=None):
    portraits = {role: read_portraits(assets, role) for role in ROLES}
    originals = read_gemini(assets)
    for role, pair in portraits.items():
        for size in SIZES:
            open_face, blink_face = (place_portrait(face, size) for face in pair)
            folder = output / role / str(size)
            folder.mkdir(parents=True, exist_ok=True)
            if previews:
                preview_dir = previews / role / str(size)
                preview_dir.mkdir(parents=True, exist_ok=True)
            for state in STATES:
                frames = []
                for index in range(8):
                    face = blink_face if state not in ("busy", "working") and index == 6 else open_face
                    canvas = face.copy()
                    draw_glyph(canvas, state, index, ACCENTS[role])
                    frames.append(encode_cur(canvas, hotspot(state, size)))
                    if previews:
                        canvas.save(preview_dir / f"{state}-{index}.png")
                rates = BUSY_RATES if state in ("busy", "working") else BLINK_RATES
                (folder / f"{state}.ani").write_bytes(encode_ani(frames, rates))
                (folder / f"{state}.cur").write_bytes(frames[0])
    gemini = output / "gemini" / "64"
    gemini.mkdir(parents=True, exist_ok=True)
    for name, data in originals.items():
        (gemini / name).write_bytes(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assets", type=Path, default=ROOT / "assets")
    parser.add_argument("--output", type=Path, default=ROOT / "output" / "cursors")
    parser.add_argument("--previews", type=Path, help="Optional output for individual PNG frames")
    args = parser.parse_args()
    build(args.assets, args.output, args.previews)
    print(f"Prepared {(len(ROLES) + 1) * len(SIZES) * len(STATES)} ANI/CUR pairs in {args.output}")
