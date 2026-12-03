"""Load the RGBA PNG entries written by assets/make_icon.py without a runtime image dependency."""
from functools import lru_cache
import struct
import zlib

from ..config import PROJECT_ROOT


@lru_cache(maxsize=12)
def pixels(size):
    if size <= 0:
        raise ValueError("icon size must be positive")
    data = (PROJECT_ROOT / "assets" / "agent-auto-resume.ico").read_bytes()
    count = struct.unpack_from("<H", data, 4)[0]
    entries = {}
    for index in range(count):
        side, length, offset = struct.unpack_from("<B7xII", data, 6 + 16 * index)
        entries[side or 256] = (offset, length)
    side = next((n for n in sorted(entries) if n >= size), max(entries))
    start, length = entries[side]
    png = data[start:start + length]
    # The exporter writes IHDR, one IDAT with filter 0 on every row, then IEND.
    if png[37:41] != b"IDAT":
        raise ValueError("unexpected application icon encoding")
    raw = zlib.decompress(png[41:41 + int.from_bytes(png[33:37], "big")])
    stride = side * 4 + 1
    if len(raw) != side * stride or any(raw[::stride]):
        raise ValueError("unexpected application icon scanlines")
    rows = [raw[y * stride + 1:(y + 1) * stride] for y in range(side)]
    if size == side:
        return b"".join(rows)
    return b"".join(rows[y * side // size][x * side // size * 4:x * side // size * 4 + 4]
                    for y in range(size) for x in range(size))
