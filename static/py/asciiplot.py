"""Tiny NumPy-only plotting: draw to a greyscale array, then map grey to characters.

Ink maps to character density and background is blank, so output reads the same
in light and dark themes. Labels are placed as real text, never rasterized.
"""
import numpy as np

RAMP = " .:-=+*#%@"
GLYPHS = "*o+x#@"
SX, SY = 4, 8            # subpixels per character cell (cells are twice as tall as wide)


def _to_chars(grey):
    """Values in 0..1 -> ramp characters. NaN -> blank."""
    g = np.clip(np.nan_to_num(grey), 0, 1)
    return np.array(list(RAMP))[np.minimum((g * len(RAMP)).astype(int), len(RAMP) - 1)]


def _cell_mean(img):
    """Average a (rows*SY, cols*SX) image over character cells, ignoring NaN."""
    h, w = img.shape[0] // SY, img.shape[1] // SX
    blocks = img.reshape(h, SY, w, SX)
    ok = np.isfinite(blocks)
    n = ok.sum((1, 3))
    total = np.where(ok, blocks, 0).sum((1, 3))
    return np.where(n > 0, total / np.maximum(n, 1), np.nan)


def ticks(lo, hi, n):
    """Round tick positions within [lo, hi] (either order)."""
    a, b = min(lo, hi), max(lo, hi)
    raw = (b - a) / max(n, 1)
    mag = 10.0 ** np.floor(np.log10(raw))
    step = next((m * mag for m in (1, 2, 5, 10) if m * mag >= raw * 0.999), 10 * mag)
    k = np.arange(np.ceil(a / step - 1e-9), np.floor(b / step + 1e-9) + 1)
    return k * step


def labels(vals):
    """Shortest common formatting that keeps tick labels distinct."""
    if len(vals) == 0:
        return []
    for d in range(1, 9):
        out = [f"{v + 0.0:.{d}g}" for v in vals]
        if len(set(out)) == len(vals) and np.allclose([float(o) for o in out], vals, rtol=1e-6, atol=1e-12):
            return out
    return [f"{v:.4g}" for v in vals]


def _edges(c, n):
    """n+1 ascending-or-descending edges from edges or centers."""
    c = np.asarray(c, float)
    if len(c) == n + 1:
        return c
    if len(c) != n:
        raise ValueError(f"expected {n} centers or {n + 1} edges, got {len(c)}")
    if n == 1:
        return np.array([c[0] - 0.5, c[0] + 0.5])
    mid = (c[1:] + c[:-1]) / 2
    return np.r_[2 * c[0] - mid[0], mid, 2 * c[-1] - mid[-1]]


class Axes:
    def __init__(self, cols=80, rows=24, title="", xlabel="", ylabel="", xlim=None, ylim=None):
        self.cols, self.rows = cols, rows
        self.title, self.xlabel, self.ylabel = title, xlabel, ylabel
        self.xlim, self.ylim = xlim, ylim
        self.series, self.mesh = [], None

    # ---- drawing calls

    def line(self, x, y=None, label="", glyph=None):
        self._add("line", x, y, label, glyph)

    def scatter(self, x, y=None, label="", glyph=None):
        self._add("scatter", x, y, label, glyph)

    def _add(self, kind, x, y, label, glyph):
        if y is None:
            x, y = np.arange(len(x)), x
        x, y = np.asarray(x, float).ravel(), np.asarray(y, float).ravel()
        if len(x) != len(y):
            raise ValueError(f"x has {len(x)} points but y has {len(y)}")
        self.series.append((kind, x, y, label, glyph))

    def pcolormesh(self, x, y, z, vmin=None, vmax=None):
        """x and y may be centers or edges, evenly spaced or not."""
        z = np.asarray(z, float)
        x, y = _edges(x, z.shape[1]), _edges(y, z.shape[0])
        if x[0] > x[-1]:
            x, z = x[::-1], z[:, ::-1]
        if y[0] > y[-1]:
            y, z = y[::-1], z[::-1]
        ok = z[np.isfinite(z)]
        lo = vmin if vmin is not None else (ok.min() if ok.size else 0.0)
        hi = vmax if vmax is not None else (ok.max() if ok.size else 1.0)
        self.mesh = (x, y, z, float(lo), float(hi))

    def imshow(self, z, extent=None, origin="upper", vmin=None, vmax=None):
        """As in matplotlib, row 0 is at the top unless origin='lower'."""
        z = np.asarray(z, float)
        r, c = z.shape
        if extent is None:
            extent = (-0.5, c - 0.5, -0.5, r - 0.5)
            if origin == "upper" and self.ylim is None:
                self.ylim = (r - 0.5, -0.5)
        elif origin == "upper":
            z = z[::-1]
        x0, x1, y0, y1 = extent
        self.pcolormesh(np.linspace(x0, x1, c + 1), np.linspace(y0, y1, r + 1), z, vmin, vmax)

    # ---- rendering

    def _limits(self, axis, given):
        if given is not None:
            lo, hi = map(float, given)
        elif self.mesh is not None:
            lo, hi = self.mesh[axis][0], self.mesh[axis][-1]
        else:
            vals = np.concatenate([s[1 + axis] for s in self.series] or [np.zeros(0)])
            vals = vals[np.isfinite(vals)]
            lo, hi = (vals.min(), vals.max()) if vals.size else (0.0, 1.0)
            if axis == 1 and hi > lo:
                pad = 0.04 * (hi - lo)
                lo, hi = lo - pad, hi + pad
        if lo == hi:
            lo, hi = lo - 0.5, hi + 0.5
        return float(lo), float(hi)

    def _raster(self, kind, px, py, W, H):
        """Draw one series, in subpixel coordinates, as 0/1 ink."""
        img = np.zeros((H, W))
        if kind == "line" and len(px) > 1:
            xs, ys = [], []
            for x0, y0, x1, y1 in zip(px[:-1], py[:-1], px[1:], py[1:]):
                if not np.isfinite([x0, y0, x1, y1]).all():
                    continue
                t0, t1 = 0.0, 1.0           # clip the segment to the canvas
                for p, d, top in ((x0, x1 - x0, W), (y0, y1 - y0, H)):
                    if d == 0:
                        if not 0 <= p <= top:
                            t1 = -1.0
                        continue
                    a, b = sorted(((0 - p) / d, (top - p) / d))
                    t0, t1 = max(t0, a), min(t1, b)
                if t1 < t0:
                    continue
                n = int(max(abs(x1 - x0), abs(y1 - y0)) * (t1 - t0) * 2) + 2
                t = np.linspace(t0, t1, n)
                xs.append(x0 + (x1 - x0) * t)
                ys.append(y0 + (y1 - y0) * t)
            if not xs:
                return img
            px, py = np.concatenate(xs), np.concatenate(ys)
        ok = np.isfinite(px) & np.isfinite(py)
        px, py = px[ok], py[ok]
        ok = (px >= 0) & (px <= W) & (py >= 0) & (py <= H)
        ix = np.minimum(px[ok].astype(int), W - 1)
        iy = np.minimum(py[ok].astype(int), H - 1)
        r = 1 if kind == "line" else 2
        for dy in range(-r, r + 1):
            for dx in range(-(r // 2), r // 2 + 1):
                img[np.clip(iy + dy, 0, H - 1), np.clip(ix + dx, 0, W - 1)] = 1
        return img

    def _colorbar(self, h):
        """One string per row for the bar at the right edge, and its total width."""
        lo, hi = self.mesh[3:]
        span = (hi - lo) or 1.0
        fill = _to_chars(1 - (np.arange(h) + 0.5) / h)
        vals = ticks(lo, lo + span, max(h // 4, 1))
        at = {min(max(int((lo + span - v) / span * h), 0), h - 1): s for v, s in zip(vals, labels(vals))}
        wide = max((len(s) for s in at.values()), default=0)
        rows = [f"  |{c * 2}{'+' if r in at else '|'} {at.get(r, ''):<{wide}}" for r, c in enumerate(fill)]
        return rows, 7 + wide

    def render(self):
        x0, x1 = self._limits(0, self.xlim)
        y0, y1 = self._limits(1, self.ylim)
        legend = [s for s in self.series if s[3]]
        top = bool(self.title) + bool(self.ylabel) + bool(legend)
        bottom = 2 + bool(self.xlabel)
        h = max(self.rows - top - bottom, 3)
        yt = ticks(y0, y1, max(h // 4, 1))
        yl = labels(yt)
        left = max((len(s) for s in yl), default=0) + 2
        bar, right = self._colorbar(h) if self.mesh is not None else ([""] * h, 0)
        w = max(self.cols - left - 1 - right, 8)
        W, H = w * SX, h * SY
        fx = lambda v: (np.asarray(v) - x0) / (x1 - x0) * W
        fy = lambda v: (y1 - np.asarray(v)) / (y1 - y0) * H
        canvas = np.full((h, w), " ")

        if self.mesh is not None:
            ex, ey, z, lo, hi = self.mesh
            xv = x0 + (np.arange(W) + 0.5) / W * (x1 - x0)
            yv = y1 - (np.arange(H) + 0.5) / H * (y1 - y0)
            ci, ri = np.searchsorted(ex, xv, "right") - 1, np.searchsorted(ey, yv, "right") - 1
            inside = ((ri >= 0) & (ri < z.shape[0]))[:, None] & ((ci >= 0) & (ci < z.shape[1]))[None]
            img = z[np.clip(ri, 0, z.shape[0] - 1)[:, None], np.clip(ci, 0, z.shape[1] - 1)[None]]
            grey = (_cell_mean(np.where(inside, img, np.nan)) - lo) / ((hi - lo) or 1.0)
            canvas = _to_chars(grey)

        marks = []
        single = len(self.series) == 1 and self.mesh is None
        for i, (kind, x, y, _, glyph) in enumerate(self.series):
            ink = _cell_mean(self._raster(kind, fx(x), fy(y), W, H))
            if single and glyph is None:
                peak = ink.max()
                canvas = np.where(ink > 0, _to_chars(0.1 + 0.9 * ink / (peak or 1)), canvas)
                marks.append("#")
            else:
                g = glyph or GLYPHS[i % len(GLYPHS)]
                canvas = np.where(ink > 0.12, g, canvas)
                marks.append(g)

        lines = []
        if self.title:
            lines.append(" " * left + self.title.center(w).rstrip())
        if legend:
            lines.append(" " * left + "   ".join(f"{m} {s[3]}" for m, s in zip(marks, self.series) if s[3]))
        if self.ylabel:
            lines.append(" " * max(left - 1, 0) + self.ylabel)
        at = {min(max(int(fy(v) / SY), 0), h - 1): s for v, s in zip(yt, yl)}
        for r in range(h):
            lab = at.get(r, "")
            lines.append(f"{lab:>{left - 2}} " + ("+" if lab else "|") + "".join(canvas[r]) + bar[r])
        xt = ticks(x0, x1, max(w // 12, 1))
        axis, text = ["-"] * w, [" "] * (left + w + 1)
        free = 0
        for v, s in zip(xt, labels(xt)):
            c = min(max(int(fx(v) / SX), 0), w - 1)
            axis[c] = "+"
            start = min(max(left + c - len(s) // 2, 0), left + w + 1 - len(s))
            if start >= free:
                text[start:start + len(s)] = s
                free = start + len(s) + 1
        lines.append(" " * (left - 1) + "+" + "".join(axis))
        lines.append("".join(text))
        if self.xlabel:
            lines.append(" " * left + self.xlabel.center(w))
        return "\n".join(s.rstrip() for s in lines)
