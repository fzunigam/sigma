from __future__ import annotations

import importlib.util
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "windows_icon", ROOT / "scripts" / "windows_icon.py"
)
windows_icon = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(windows_icon)


def test_the_windows_icon_fills_its_square_at_every_size(tmp_path):
    """A transparent margin makes Sigma look smaller than the apps next to it."""
    icon = tmp_path / "logo.ico"
    windows_icon.build(ROOT / "web" / "public" / "logo.png", icon)

    with Image.open(icon) as ico:
        assert ico.info["sizes"] == {(size, size) for size in windows_icon.SIZES}
        for size in windows_icon.SIZES:
            alpha = ico.ico.getimage((size, size)).convert("RGBA").getchannel("A")
            middle = size // 2
            edges = [(middle, 0), (middle, size - 1), (0, middle), (size - 1, middle)]
            assert all(alpha.getpixel(edge) > 200 for edge in edges), size
            assert alpha.getpixel((0, 0)) < 128, size
