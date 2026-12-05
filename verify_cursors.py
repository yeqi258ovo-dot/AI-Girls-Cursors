"""Check the Windows cursor resources and load every file without applying a scheme."""

import argparse
import ctypes
import json
import os
import struct
from pathlib import Path


ROOT = Path(__file__).resolve().parent
EXPECTED = {
    "normal": (2, 2), "help": (2, 2), "working": (2, 2), "busy": (14, 14),
    "precision": (15, 17), "text": (11, 24), "handwriting": (2, 30),
    "unavailable": (15, 16), "resize_v": (16, 17), "resize_h": (16, 17),
    "resize_d1": (16, 17), "resize_d2": (16, 17), "move": (16, 17),
    "alternate": (14, 2), "link": (10, 3), "location": (14, 30), "person": (2, 2),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def chunks(data):
    index = 0
    while index < len(data):
        require(index + 8 <= len(data), "truncated chunk header")
        tag, size = struct.unpack_from("<4sI", data, index)
        start = index + 8
        index = start + size + size % 2
        require(index <= len(data), "truncated chunk payload or padding")
        yield tag, data[start:start + size]


def verify_cur(data, size, hot, upstream=False):
    require(struct.unpack_from("<3H", data) == (0, 2, 1), "invalid ICONDIR")
    width, height, colors, reserved, x, y, length, offset = struct.unpack_from("<4B2H2I", data, 6)
    require((width, height, colors, reserved) == (size, size, 0, 0), "incorrect CUR dimensions")
    require(0 <= x < size and 0 <= y < size, "hotspot outside cursor canvas")
    require(hot is None or (x, y) == hot, "incorrect hotspot")
    require(offset == 22 and offset + length == len(data), "incorrect image offset or size")
    dib = data[offset:]
    require(struct.unpack_from("<IiiHHI", dib) == (40, size, size * 2, 1, 32, 0), "invalid 32-bit DIB")
    mask_stride = ((size + 31) // 32) * 4
    pixels = dib[40:40 + size * size * 4]
    mask = dib[40 + len(pixels):]
    require(len(mask) == mask_stride * size, "incorrect AND mask length")
    alpha = pixels[3::4]
    require(min(alpha) == 0 and max(alpha) == 255, "expected both transparent and opaque pixels")
    if not upstream:
        for row in range(size):
            for col in range(size):
                bit = mask[row * mask_stride + col // 8] & (0x80 >> (col % 8))
                require(bool(bit) == (alpha[row * size + col] == 0), "AND mask and alpha disagree")
    return x, y


def verify_ani(data, size, hot, state, static_cursor, upstream=False):
    top = list(chunks(data))
    require(len(top) == 1 and top[0][0] == b"RIFF" and top[0][1][:4] == b"ACON", "invalid ACON")
    sections = dict(chunks(top[0][1][4:]))
    header = struct.unpack("<9I", sections[b"anih"])
    cb, frame_count, step_count, cx, cy, bits, planes, default_rate, flags = header
    require((cb, frame_count, step_count) == (36, 8, 8) and flags & 1 and
            cx in (0, size) and cy in (0, size),
            "unexpected ANI frame structure")
    rates = struct.unpack("<8I", sections[b"rate"]) if b"rate" in sections else (default_rate,) * 8
    require(min(rates) > 0, "invalid frame timing")
    if flags & 2:
        steps = struct.unpack("<8I", sections[b"seq "])
        require(max(steps) < frame_count, "frame sequence points outside animation")
    if not upstream:
        expected_rates = (8,) * 8 if state in ("busy", "working") else (28, 28, 28, 28, 28, 28, 7, 28)
        require(rates == expected_rates and default_rate == rates[0], "unexpected blink or spinner speed")
    require(sections[b"LIST"][:4] == b"fram", "missing frames list")
    entries = list(chunks(sections[b"LIST"][4:]))
    require(len(entries) == frame_count, "incorrect frame count")
    for tag, frame in entries:
        require(tag == b"icon", "unexpected frame type")
        verify_cur(frame, size, hot, upstream)
    frames = [frame for _, frame in entries]
    if not upstream:
        require(frames[0] == static_cursor, "static fallback differs from first frame")
        require(len(set(frames)) == (8 if state in ("busy", "working") else 2),
                "flat or inconsistent animation")
    return rates


def windows_loader():
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    load = user32.LoadCursorFromFileW
    load.argtypes = (ctypes.c_wchar_p,)
    load.restype = ctypes.c_void_p
    destroy = user32.DestroyCursor
    destroy.argtypes = (ctypes.c_void_p,)
    destroy.restype = ctypes.c_int

    def check(path):
        handle = load(str(path.resolve()))
        if not handle:
            raise ctypes.WinError(ctypes.get_last_error())
        if not destroy(handle):
            raise ctypes.WinError(ctypes.get_last_error())

    return check


def verify(output, local_only=False, metadata=None):
    loader = windows_loader() if os.name == "nt" else None
    count = 0
    result = {}
    roles = ["gpt", "claude", "deepseek", "grok"]
    if not local_only:
        roles.append("gemini")
    for role in roles:
        folder = output / role / "64"
        require({f.stem for f in folder.glob("*.ani")} == set(EXPECTED), f"{folder}: ANI role list differs")
        require({f.stem for f in folder.glob("*.cur")} == set(EXPECTED), f"{folder}: CUR role list differs")
        upstream = role == "gemini"
        result[role] = {}
        for state, expected_hot in EXPECTED.items():
            static_path = folder / f"{state}.cur"
            animated_path = folder / f"{state}.ani"
            try:
                cursor = static_path.read_bytes()
                hot = verify_cur(cursor, 64, None if upstream else expected_hot, upstream)
                rates = verify_ani(animated_path.read_bytes(), 64, hot, state, cursor, upstream)
                if loader:
                    loader(static_path)
                    loader(animated_path)
            except (KeyError, OSError, ValueError, struct.error) as error:
                raise SystemExit(f"{folder}/{state}: {error}") from error
            result[role][state] = {"hotspot": hot, "rates_jiffies": rates}
            count += 2
    if metadata:
        metadata.write_text(json.dumps(result, separators=(",", ":")), encoding="utf-8")
    detail = "including LoadCursorFromFileW" if loader else "Windows loading not tested on this OS"
    print(f"Verified {count} files ({detail}); no cursor scheme applied.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "output" / "cursors")
    parser.add_argument("--local-only", action="store_true", help="Only check the four locally built roles")
    parser.add_argument("--metadata", type=Path, help="Optional JSON of verified hotspots and timing")
    args = parser.parse_args()
    verify(args.output, args.local_only, args.metadata)
