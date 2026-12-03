"""Export Agent Auto Resume application artwork from its approved 512 px PNG master."""
from __future__ import annotations

import base64
import math
from pathlib import Path
import struct
import sys
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from codex_auto_resume import brand      # noqa: E402

SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
SUPERSAMPLE = brand.ICON_SUPERSAMPLE

BADGE_TOP = brand.rgb(brand.ICON_TOP)
BADGE_BOTTOM = brand.rgb(brand.ICON_BOTTOM)
MARK = brand.rgb(brand.ICON_MARK)
HEAD = brand.rgb(brand.ICON_ACCENT)

# The mark's geometry, in a square whose half-size is 1: brand.ICON_SHAPE, under the names
# this script has always given it. These nine numbers are the entire design; the SVG master,
# every PNG and the notification-area icon's frames are computed from them.
RING_INNER = brand.ICON_SHAPE["ring_inner"]
RING_OUTER = brand.ICON_SHAPE["ring_outer"]
ARC_START = brand.ICON_SHAPE["arc_start"]
ARC_END = brand.ICON_SHAPE["arc_end"]
HEAD_RADIUS = brand.ICON_SHAPE["head_radius"]
CORNER_LARGE = brand.ICON_SHAPE["corner_large"]
CORNER_SMALL = brand.ICON_SHAPE["corner_small"]
CORNER_THRESHOLD = brand.ICON_SHAPE["corner_threshold"]
# The plugin card's logo pair, and how wide the dark one's rim is as a fraction of the
# badge's half-size: about three pixels at this size, which reads as an edge and not as
# a border.
LOGO_SIZE = 512
LOGO_RIM = 0.012

HEAD_CENTRE = brand.icon_head_centre()


def render(size: int, rim: float = 0.0) -> bytes:
    from PIL import Image
    with Image.open(Path(__file__).with_name("agent-auto-resume.png")) as master:
        return master.convert("RGBA").resize((size, size), Image.Resampling.LANCZOS).tobytes()


def png_rgba(width: int, height: int, pixels: bytes) -> bytes:
    """A minimal 8-bit RGBA PNG. No metadata, so the bytes depend only on the pixels."""
    def chunk(tag: bytes, payload: bytes) -> bytes:
        return (struct.pack(">I", len(payload)) + tag + payload
                + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF))

    stride = width * 4
    raw = b"".join(b"\x00" + pixels[y * stride:(y + 1) * stride] for y in range(height))
    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    # mtime-free and level-pinned so the bytes are reproducible.
    body = zlib.compress(raw, 9)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", body) + chunk(b"IEND", b""))


def png(size: int, pixels: bytes) -> bytes:
    return png_rgba(size, size, pixels)


def ico(images: list[tuple[int, bytes]]) -> bytes:
    """A Vista+ .ico holding PNG-compressed entries."""
    count = len(images)
    directory = b""
    payload = b""
    offset = 6 + 16 * count
    for size, data in images:
        directory += struct.pack("<BBBBHHII", size if size < 256 else 0,
                                 size if size < 256 else 0, 0, 0, 1, 32, len(data), offset)
        payload += data
        offset += len(data)
    return struct.pack("<HHH", 0, 1, count) + directory + payload


# --- the vector master ---------------------------------------------------------------

def svg() -> str:
    data = base64.b64encode(Path(__file__).with_name("agent-auto-resume.png").read_bytes()).decode("ascii")
    return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512"><image width="512" height="512" href="data:image/png;base64,%s"/></svg>\n' % data


def frame_rows(frames):
    """The frames a person should look at, as (what, [BGRA frames]): watching's breath and a turn, one
    sweep each of recovering and a failure as the frame timer steps them, attention's breath, and
    paused at rest. Nothing is drawn on the mark since v0.6.8."""
    from codex_auto_resume import tray
    top = tray.ICON_MOTION["levels"] - 1
    accent = tray.icon_head_colour("watching")
    breath = list(range(top, -1, -1)) + list(range(1, top + 1))
    rows = [("watching: the breath", [frames.compose(0, tray.icon_level_colour(accent, level))
                                      for level in breath]),
            ("watching: one turn", [frames.compose(position, accent)
                                    for position in range(tray.ICON_MOTION["positions"])])]
    motion, step = tray.ICON_MOTION, tray.ICON_MOTION["turn_frame_ms"]
    for state in ("recovering", "failed"):
        slot = brand.GLOW["monitoring_ms"] * (motion["failed_slot"] if state == "failed" else 1)
        cycle = slot * (2 * motion["sweep_out"] + motion["sweep_hold"] + motion["recover_rest"])
        rows.append(("%s: one sweep" % state,
                     [frames.compose(*_frame(tray, state, elapsed)) for elapsed in range(0, int(cycle), step)]))
    amber = tray.icon_head_colour("attention")
    rows.append(("attention: the breath", [frames.compose(0, tray.icon_level_colour(amber, level))
                                           for level in breath]))
    rows.append(("idle", [frames.compose(0, tray.icon_head_colour("idle"))]))
    return rows


def _frame(tray, state, elapsed):
    position, level = tray.icon_frame(state, elapsed)
    return position, tray.icon_level_colour(tray.icon_head_colour(state), level)


def contact_sheet(out: Path) -> Path:
    """Every frame at FRAME_SIZES on a light and a dark taskbar, as one PNG in `out`."""
    from codex_auto_resume import tray
    pad = 4
    blocks = []
    for size in FRAME_SIZES:
        frames = tray.IconFrames(size)
        rows = frame_rows(frames)
        for ground in TASKBARS.values():
            blocks.append((size, brand.rgb(ground), rows))
    cell = max(FRAME_SIZES) + 2 * pad
    columns = max(len(row) for _, _, rows in blocks for _, row in rows)
    width = columns * cell
    height = sum(len(rows) * cell for _, _, rows in blocks)
    canvas = bytearray(b"\xff" * (width * height * 4))
    top = 0
    for size, ground, rows in blocks:
        for _, row in rows:
            for column, pixels in enumerate(row):
                left = column * cell
                for y in range(cell):
                    for x in range(cell):
                        colour = ground
                        fx, fy = x - pad, y - pad
                        if 0 <= fx < size and 0 <= fy < size:
                            index = (fy * size + fx) * 4
                            alpha = pixels[index + 3] / 255.0
                            source = (pixels[index + 2], pixels[index + 1], pixels[index])
                            colour = tuple(int(round(g + (s - g) * alpha)) for g, s in zip(ground, source))
                        at = ((top + y) * width + left + x) * 4
                        canvas[at:at + 4] = bytes(colour) + b"\xff"
            top += cell
    out.mkdir(parents=True, exist_ok=True)
    target = out / "icon-motion-frames.png"
    target.write_bytes(png_rgba(width, height, bytes(canvas)))
    return target


def main(argv=None) -> int:
    argv = list(argv or [])
    if argv[:1] == ["--frames"]:
        if len(argv) < 2:
            print("usage: make_icon.py --frames <dir>")
            return 2
        print("wrote %s" % contact_sheet(Path(argv[1])))
        return 0
    out = Path(argv[0]) if argv else Path(__file__).resolve().parent
    out.mkdir(parents=True, exist_ok=True)
    images = []
    for size in SIZES:
        data = png(size, render(size))
        images.append((size, data))
        if size == 256:
            # Two names for one image: the historical one, and the one the Codex plugin
            # manifest points `interface.composerIcon` at.
            (out / "agent-auto-resume-256.png").write_bytes(data)
            (out / "icon.png").write_bytes(data)
    (out / "agent-auto-resume.ico").write_bytes(ico(images))
    # The plugin card's logo pair. Same mark, and the dark one carries a rim so the
    # badge does not dissolve into a near-black panel.
    (out / "logo.png").write_bytes(png(LOGO_SIZE, render(LOGO_SIZE)))
    (out / "logo-dark.png").write_bytes(png(LOGO_SIZE, render(LOGO_SIZE, rim=LOGO_RIM)))
    vector = out / "brand" / "icon.svg"
    vector.parent.mkdir(parents=True, exist_ok=True)
    vector.write_text(svg(), encoding="utf-8")
    print("wrote %s (%d sizes), icon.png, agent-auto-resume-256.png, "
          "logo.png, logo-dark.png and brand/icon.svg"
          % (out / "agent-auto-resume.ico", len(images)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
