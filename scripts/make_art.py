"""Paint the breeze gradient used behind the hero. Needs numpy and pillow, which the tool does not.

python scripts/make_art.py
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

SITE = Path(__file__).resolve().parent.parent / "site"

# Control points: x, y, reach, color. The light comes from the left and the shade from top right.
ABOVE = [
    (0.00, 0.95, 0.30, "#faf6ee"), (0.00, 0.45, 0.30, "#e8fff1"), (0.02, 0.00, 0.26, "#a9e3cf"),
    (0.30, 0.55, 0.22, "#c9f7de"), (0.45, 0.62, 0.16, "#b8f2d6"), (0.38, 0.12, 0.24, "#6fcdb6"),
    (0.62, 0.38, 0.18, "#3ec2a0"), (0.66, 0.00, 0.26, "#0b7a6b"), (1.00, 0.00, 0.34, "#00504a"),
    (0.95, 0.45, 0.24, "#0e8f6e"),
]  # fmt: skip
BELOW = [
    (0.00, 1.00, 0.34, "#faf6ee"), (0.25, 0.92, 0.24, "#e2f9ec"), (0.40, 0.80, 0.16, "#a6ead0"),
    (0.60, 0.70, 0.18, "#5ed8b2"), (0.55, 1.00, 0.24, "#c4f3e0"), (0.80, 0.55, 0.20, "#1fa585"),
    (1.00, 0.35, 0.30, "#067a62"), (0.90, 1.00, 0.24, "#7fe6c8"), (1.00, 0.75, 0.20, "#36c79d"),
]  # fmt: skip


def rgb(color: str) -> np.ndarray:
    return np.array([int(color[i : i + 2], 16) for i in (1, 3, 5)]) / 255


def field(points, x, y):
    total, color = np.zeros_like(x), np.zeros((*x.shape, 3))
    for px, py, reach, name in points:
        weight = np.exp(-((x - px) ** 2 + (y - py) ** 2) / (2 * reach**2))
        total += weight
        color += weight[..., None] * rgb(name) ** 2.2
    return color / total[..., None]


def paint(width: int, height: int) -> Image.Image:
    y, x = np.mgrid[0:height, 0:width].astype(float)
    x, y = x / width, y / height
    # One smooth crease that starts sharp on the left and melts away on the right.
    crease = 0.93 - 0.16 * x - 0.62 / (1 + np.exp(-(x - 0.66) * 8.5))
    softness = 0.004 + 0.5 * np.clip((x - 0.42) / 0.5, 0, 1) ** 1.8
    side = 1 / (1 + np.exp(-(y - crease) / softness * 2))
    mix = side[..., None]
    color = field(ABOVE, x, y) * (1 - mix) + field(BELOW, x, y) * mix
    glow = np.exp(-np.abs(y - crease) / 0.045) * (y < crease) * np.clip(1 - x / 0.8, 0, 1)
    color += (1 - color) * (0.55 * glow)[..., None]
    # Mixing many colors dulls them, so bring the saturation back.
    color = np.clip(color, 0, 1) ** (1 / 2.2)
    grey = color.mean(axis=2, keepdims=True)
    color = grey + (color - grey) * 1.3
    noise = np.random.default_rng(7).normal(0, 0.0035, (height, width, 1))
    return Image.fromarray((np.clip(color + noise, 0, 1) * 255).astype("uint8"))


if __name__ == "__main__":
    paint(2000, 1200).save(SITE / "brand" / "breeze.webp", quality=82, method=6)
    print((SITE / "brand" / "breeze.webp").stat().st_size, "bytes")
