"""Render build/logo.ico from web/public/logo.png. Run by build_windows_app.ps1.

The artwork follows the macOS icon grid: a tile with a transparent margin and a
shadow around it. Windows expects icons to fill their whole square, so with that
margin Sigma looks smaller than every other app. This keeps only the tile.
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw

# The tile inside the 1024 px artwork; must match the first <rect> in assets/logo.svg.
ARTWORK = 1024
MARGIN = 100
RADIUS = 185

# Includes the in-between sizes Windows asks for at 125 %, 150 % and 200 % scaling.
SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)


def windows_tile(logo: Image.Image) -> Image.Image:
    """The tile alone, edge to edge, without the margin or the shadow."""
    if logo.size != (ARTWORK, ARTWORK):
        raise ValueError(f"Expected a {ARTWORK} px logo, got {logo.size}")
    end = ARTWORK - MARGIN
    tile = logo.convert("RGBA").crop((MARGIN, MARGIN, end, end))

    # Drawn at 4x and reduced, so the rounded corners come out smooth.
    big = tile.width * 4
    mask = Image.new("L", (big, big), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, big - 1, big - 1), RADIUS * 4, fill=255)
    tile.putalpha(mask.resize(tile.size, Image.Resampling.LANCZOS))
    return tile


def build(source: Path, destination: Path) -> None:
    with Image.open(source) as logo:
        tile = windows_tile(logo)
    destination.parent.mkdir(parents=True, exist_ok=True)
    tile.save(destination, format="ICO", sizes=[(size, size) for size in SIZES])


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]))
