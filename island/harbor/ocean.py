"""Bake one shoreline distance field per mesh, so the browser can place any number of islands."""

import gzip
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent


def shoreline(polygon, size):
    # 16 texels per world unit. The first 1.2 units inside land are retained for foam.
    y, x = (np.indices((size, size), dtype=np.float32) + 0.5 - size / 2) / 16
    distance_squared = np.full_like(x, 10**2)
    inside = np.zeros_like(x, dtype=bool)
    for index, (a, b) in enumerate(polygon):
        start_x, start_y = polygon[index - 1]
        u, v = start_x - a, start_y - b
        dx, dy = x - a, y - b
        t = np.clip((dx * u + dy * v) / (u * u + v * v), 0, 1)
        distance_squared = np.minimum(distance_squared, (dx - t * u) ** 2 + (dy - t * v) ** 2)
        if v:
            inside ^= ((dy > 0) != (dy > v)) & (dx < dy * u / v)
    distance = np.sqrt(distance_squared) * np.where(inside, -1, 1)
    return np.clip((distance + 1.2) * 22, 0, 255).astype(np.uint8)


def waves():
    rng = np.random.default_rng(88)
    y, x = (np.indices((256, 256), dtype=np.float32) + 0.5) / 256

    def layer(frequency):
        px, py = x * frequency, y * frequency
        grid = rng.standard_normal((frequency, frequency))
        i, j = px.astype(int), py.astype(int)
        fx, fy = px - i, py - j
        fx *= fx * (3 - 2 * fx)
        fy *= fy * (3 - 2 * fy)
        ix, jy = (i + 1) % frequency, (j + 1) % frequency
        return (1 - fy) * (grid[j, i] * (1 - fx) + grid[j, ix] * fx) + fy * (
            grid[jy, i] * (1 - fx) + grid[jy, ix] * fx
        )

    a = layer(8) + layer(16) * 0.55 + layer(32) * 0.29 + layer(64) * 0.18 + layer(128) * 0.084
    b = layer(23) + layer(52) * 0.46 + layer(98) * 0.25
    c = layer(21) + layer(44) * 0.51 + layer(101) * 0.21
    bright = 1 / (1 + 15 * np.abs(b))
    channels = np.stack([128 + a * 39, 128 + b * 43, 128 + c * 43, bright * 255], axis=-1)
    return np.clip(channels, 0, 255).astype(np.uint8)


if __name__ == "__main__":
    coasts = json.loads((ROOT / "shores.json").read_text(encoding="utf-8"))
    # Keep this order in sync with makeRenderer() in render.js.
    tiles = [shoreline(poly, n) for poly, n in zip(coasts, [576, 288, 288, 288, 288], strict=True)]
    data = b"".join(tile.tobytes() for tile in tiles) + waves().tobytes()
    (ROOT / "ocean.gz").write_bytes(gzip.compress(data, compresslevel=9, mtime=0))
