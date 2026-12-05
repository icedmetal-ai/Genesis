"""Draw the project's X profile photo and header from the rung-0 tape.

Both images show the world as it starts: a uniform tape, every cell holding
the same symbol, because nothing has happened yet. They are drawn directly
from the rung-0 parameters (design §4.1), not from engine output, since the
engine doesn't exist yet. Once a registered run exists, the header can be
redrawn from that run and the change announced with its run ID.

Pure standard library, deterministic: the same script always writes the same
bytes.

    uv run python observatory/brand/make_images.py
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

N0 = 256  # rung-0 tape length (proposed, design §4.1)

BACKGROUND = (17, 17, 17)
CELL = (232, 232, 226)

OUT = Path(__file__).resolve().parent


def write_png(path: Path, width: int, height: int, pixels: list[bytearray]) -> None:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    raw = b"".join(b"\x00" + bytes(row) for row in pixels)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )
    path.write_bytes(png)


def canvas(width: int, height: int) -> list[bytearray]:
    return [bytearray(BACKGROUND * width) for _ in range(height)]


def fill(pixels: list[bytearray], x0: int, y0: int, w: int, h: int, color: tuple[int, int, int]) -> None:
    for y in range(y0, y0 + h):
        pixels[y][x0 * 3:(x0 + w) * 3] = bytes(color) * w


def profile(path: Path) -> None:
    """400x400: eight cycles of an eight-cell stretch of tape, time running down.

    The grid sits well inside the circle X crops the photo to.
    """
    size, cells, pitch, gap = 400, 8, 32, 6
    pixels = canvas(size, size)
    offset = (size - cells * pitch + gap) // 2
    for row in range(cells):
        for col in range(cells):
            fill(pixels, offset + col * pitch, offset + row * pitch, pitch - gap, pitch - gap, CELL)
    write_png(path, size, size, pixels)


def header(path: Path) -> None:
    """1500x500: the whole rung-0 tape, all N0 cells, as one horizontal strip."""
    width, height, pitch, gap, cell_h = 1500, 500, 5, 2, 40
    pixels = canvas(width, height)
    x0 = (width - N0 * pitch + gap) // 2
    y0 = (height - cell_h) // 2
    for i in range(N0):
        fill(pixels, x0 + i * pitch, y0, pitch - gap, cell_h, CELL)
    write_png(path, width, height, pixels)


def main() -> None:
    profile(OUT / "profile.png")
    header(OUT / "header.png")
    print(f"Wrote {OUT / 'profile.png'} and {OUT / 'header.png'}")


if __name__ == "__main__":
    main()
