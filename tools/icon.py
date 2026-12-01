#!/usr/bin/env python3
"""Regenerates the tab icons from static/brain/points.bin. Not part of the site build.

  pip install numpy scipy pillow
  python tools/icon.py

Output: static/brain/icon.png (still) and static/brain/icon-frames.png (one row of frames).
Grey fill with a dark rim, so it shows on light and dark tab bars.
"""
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as nd

DIR = Path(__file__).resolve().parent.parent / "static" / "brain"
FRAMES, SIZE, SUPER = 36, 32, 4
PTS = np.fromfile(DIR / "points.bin", np.int8).reshape(-1, 7).astype(float)


def frame(yaw, size):
    n = size * SUPER
    s, c = np.sin(yaw), np.cos(yaw)
    P, N, fold = PTS[:, :3], PTS[:, 3:6] / 127, PTS[:, 6] / 127
    x, y, z = P[:, 0] * s - P[:, 1] * c, P[:, 2], -P[:, 0] * c - P[:, 1] * s
    nx, ny, nz = N[:, 0] * s - N[:, 1] * c, N[:, 2], -N[:, 0] * c - N[:, 1] * s
    k = n / 2 / 136
    col, row = (n / 2 + x * k).astype(int), (n / 2 - y * k).astype(int)
    ok = (nz > -0.1) & (col >= 0) & (col < n) & (row >= 0) & (row < n)
    at, z = row[ok] * n + col[ok], z[ok]
    depth = np.full(n * n, -1e9)
    np.maximum.at(depth, at, z)
    depth = nd.maximum_filter(depth.reshape(n, n), SUPER).ravel()
    near = z > depth[at] - 14
    light = np.clip(0.15 + 0.85 * (-0.35 * nx + 0.5 * ny + 0.79 * nz), 0, 1) * np.clip(0.75 - 0.7 * fold, 0.02, 1.3)
    total, count = np.zeros(n * n), np.zeros(n * n)
    np.add.at(total, at[near], light[ok][near])
    np.add.at(count, at[near], 1)
    total, count = total.reshape(n, n), count.reshape(n, n)
    shape = nd.binary_fill_holes(nd.binary_closing(np.pad(count > 0, 8), iterations=3))[8:-8, 8:-8]
    blur = SUPER * 0.4
    shade = nd.gaussian_filter(total, blur) / np.maximum(nd.gaussian_filter(count, blur), 1e-6)
    grey = 60 + 195 * np.clip((shade - 0.08) / 0.72, 0, 1)
    inner = nd.binary_erosion(shape, iterations=SUPER // 2)
    grey = np.where(inner, grey, 45)
    rgb = (grey * shape).reshape(size, SUPER, size, SUPER).mean((1, 3))
    alpha = shape.astype(float).reshape(size, SUPER, size, SUPER).mean((1, 3))
    grey = rgb / np.maximum(alpha, 1e-6)
    return np.stack([grey, alpha * 255], -1).round().astype(np.uint8)


Image.fromarray(frame(0, 64), "LA").save(DIR / "icon.png", optimize=True)
row = np.concatenate([frame(2 * np.pi * i / FRAMES, SIZE) for i in range(FRAMES)], 1)
Image.fromarray(row, "LA").save(DIR / "icon-frames.png", optimize=True)
