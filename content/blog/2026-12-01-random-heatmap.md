---
title: Random heatmap
date: 2026-12-01
kind: technical
keywords: [ASCII plots]
description: A placeholder post with a seeded heatmap drawn in text.
draft: true
---

Lorem ipsum dolor sit amet, consectetur adipiscing elit, sed do eiusmod tempor incididunt ut labore et dolore magna aliqua. Ut enim ad minim veniam, quis nostrud exercitation ullamco laboris.

```python {live cols=80 rows=26 alt="Heatmap of a smooth random field with a colorbar; the seed slider changes the field"}
import numpy as np

seed = slider("seed", 0, 100, 42)
rng = np.random.default_rng(seed)

# White noise, smoothed by damping high frequencies
noise = rng.standard_normal((96, 128))
fy = np.fft.fftfreq(96)[:, None]
fx = np.fft.fftfreq(128)[None, :]
smooth = np.exp(-(fx**2 + fy**2) / (2 * 0.02**2))
z = np.fft.ifft2(np.fft.fft2(noise) * smooth).real
z = (z - z.mean()) / z.std()

ax = plot(title=f"seed {seed}", xlabel="x", ylabel="y")
ax.imshow(z, extent=(0, 4, 0, 3), vmin=-2.5, vmax=2.5)
```

Duis aute irure dolor in reprehenderit in voluptate velit esse cillum dolore eu fugiat nulla pariatur. Excepteur sint occaecat cupidatat non proident, sunt in culpa qui officia deserunt mollit anim id est laborum.
