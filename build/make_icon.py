"""Generate the Inbox Brief app icon.

Run with the build virtualenv:  python build/make_icon.py
Creates assets/app_icon.png (used in the UI and bundled in the app),
build/AppIcon.icns on macOS (used for the .app bundle and DMG volume icon),
and build/AppIcon.ico on every platform (used for the Windows executable and
installer).
"""

from __future__ import annotations

import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFilter

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(BASE_DIR)
ASSETS_DIR = os.path.join(PROJECT_DIR, "assets")
ICON_PNG = os.path.join(ASSETS_DIR, "app_icon.png")
ICONSET_DIR = os.path.join(BASE_DIR, "AppIcon.iconset")
ICNS_PATH = os.path.join(BASE_DIR, "AppIcon.icns")
ICO_PATH = os.path.join(BASE_DIR, "AppIcon.ico")

SIZE = 1024
SCALE = 2  # draw at 2x and downsample for crisp edges


def _s(value: float) -> int:
    return int(round(value * SCALE))


def _box(left: float, top: float, right: float, bottom: float) -> list[int]:
    return [_s(left), _s(top), _s(right), _s(bottom)]


def _vertical_gradient(size: int, top: tuple[int, int, int], bottom: tuple[int, int, int]) -> Image.Image:
    gradient = Image.new("RGB", (1, size))
    pixels = gradient.load()
    for y in range(size):
        t = y / max(1, size - 1)
        pixels[0, y] = tuple(int(top[i] * (1 - t) + bottom[i] * t) for i in range(3))
    return gradient.resize((size, size))


def build_icon() -> Image.Image:
    canvas = SIZE * SCALE

    # Rounded-square background with a deep forest gradient.
    gradient = _vertical_gradient(canvas, (0x2A, 0x62, 0x4D), (0x0D, 0x27, 0x1D))
    mask = Image.new("L", (canvas, canvas), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        _box(42, 42, 982, 982), radius=_s(220), fill=255
    )
    icon = Image.new("RGBA", (canvas, canvas), (0, 0, 0, 0))
    icon.paste(gradient, (0, 0), mask)

    draw = ImageDraw.Draw(icon, "RGBA")

    # Soft inner edge highlight.
    draw.rounded_rectangle(
        _box(42, 42, 982, 982),
        radius=_s(220),
        outline=(255, 255, 255, 38),
        width=_s(6),
    )

    # Warm glow behind the paper card (top-left).
    glow = Image.new("RGBA", (canvas, canvas), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse(_box(100, 60, 660, 620), fill=(242, 180, 94, 30))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=_s(70)))
    icon = Image.alpha_composite(icon, glow)
    draw = ImageDraw.Draw(icon, "RGBA")

    # Paper card with a soft drop shadow.
    draw.rounded_rectangle(
        _box(228, 196, 796, 846), radius=_s(64), fill=(5, 18, 13, 110)
    )
    draw.rounded_rectangle(
        _box(222, 180, 790, 830), radius=_s(64), fill=(0xFB, 0xF8, 0xF1, 255)
    )

    # Amber header pill.
    draw.rounded_rectangle(_box(288, 248, 560, 306), radius=_s(29), fill=(0xF2, 0xB4, 0x5E, 255))
    draw.ellipse(_box(694, 252, 730, 288), fill=(0x14, 0x3D, 0x2F, 255))

    # Headline bar in deep forest.
    draw.rounded_rectangle(_box(288, 376, 724, 420), radius=_s(22), fill=(0x14, 0x3D, 0x2F, 255))

    # Body lines.
    body_color = (0xC9, 0xC2, 0xB2, 255)
    for index, (right, width) in enumerate(
        [(690, 34), (724, 34), (624, 34), (668, 34)]
    ):
        top = 478 + index * 78
        draw.rounded_rectangle(
            _box(288, top, right, top + width), radius=_s(width / 2), fill=body_color
        )

    # Amber seal with an envelope glyph, overlapping the bottom-right corner.
    center_x, center_y, radius = 748, 764, 118
    draw.ellipse(
        _box(center_x - radius - 10, center_y - radius - 10, center_x + radius + 10, center_y + radius + 10),
        fill=(0xFB, 0xF8, 0xF1, 255),
    )
    draw.ellipse(
        _box(center_x - radius, center_y - radius, center_x + radius, center_y + radius),
        fill=(0xF2, 0xB4, 0x5E, 255),
    )

    # Envelope: forest body, amber flap line.
    draw.rounded_rectangle(
        _box(center_x - 66, center_y - 44, center_x + 66, center_y + 44),
        radius=_s(12),
        fill=(0x14, 0x3D, 0x2F, 255),
    )
    flap = [
        (_s(center_x - 58), _s(center_y - 32)),
        (_s(center_x), _s(center_y + 8)),
        (_s(center_x + 58), _s(center_y - 32)),
    ]
    draw.line(flap, fill=(0xF2, 0xB4, 0x5E, 255), width=_s(11), joint="curve")

    return icon.resize((SIZE, SIZE), Image.LANCZOS)


def build_iconset() -> None:
    os.makedirs(ICONSET_DIR, exist_ok=True)
    for name in os.listdir(ICONSET_DIR):
        os.remove(os.path.join(ICONSET_DIR, name))

    sizes = {
        "icon_16x16.png": 16,
        "icon_16x16@2x.png": 32,
        "icon_32x32.png": 32,
        "icon_32x32@2x.png": 64,
        "icon_128x128.png": 128,
        "icon_128x128@2x.png": 256,
        "icon_256x256.png": 256,
        "icon_256x256@2x.png": 512,
        "icon_512x512.png": 512,
        "icon_512x512@2x.png": 1024,
    }
    for filename, size in sizes.items():
        subprocess.run(
            [
                "sips",
                "-z",
                str(size),
                str(size),
                ICON_PNG,
                "--out",
                os.path.join(ICONSET_DIR, filename),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    subprocess.run(
        ["iconutil", "-c", "icns", ICONSET_DIR, "-o", ICNS_PATH],
        check=True,
    )


def build_ico(icon: Image.Image) -> None:
    icon.save(
        ICO_PATH,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )


def main() -> None:
    os.makedirs(ASSETS_DIR, exist_ok=True)
    icon = build_icon()
    # Keep a full-resolution PNG for the build and a compact one for the UI.
    icon.save(ICON_PNG)
    icon.resize((256, 256), Image.LANCZOS).save(
        os.path.join(ASSETS_DIR, "app_icon_256.png")
    )
    build_ico(icon)
    print(f"Icon created: {ICON_PNG}")
    print(f"ICO created: {ICO_PATH}")
    if sys.platform == "darwin":
        build_iconset()
        print(f"ICNS created: {ICNS_PATH}")
    else:
        print("Skipping .icns (macOS iconutil is only available on macOS).")


if __name__ == "__main__":
    main()
