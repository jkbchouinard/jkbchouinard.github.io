"""Tiny NumPy-only plotting: draw to a greyscale array, then map grey to characters.

Ink maps to character density and background is blank, so output reads the same
in light and dark themes. Labels are placed as real text, never rasterized.

With detail > 1 the plot body is drawn with about detail x detail smaller characters per cell,
rounded so that whole characters exactly fill the frame.
render() then leaves the body blank and lists it in Axes.layers for the page to overlay.
Heatmaps also list greyscale versions of their body and colorbar in Axes.images, plus any
series drawn over them, for the page's optional greyscale view. There the page draws the frames
and ticks itself, and Axes.unframed is the text without them.
"""
import base64

import numpy as np

RAMP = " .:-=+*#%@"
GLYPHS = "*o+x#@"
# Border characters by the directions they connect: up, down, left, right.
BOX = {"ud": "│", "lr": "─", "dr": "┌", "dl": "┐", "ur": "└", "ul": "┘",
       "udr": "├", "udl": "┤", "dlr": "┬", "ulr": "┴", "udlr": "┼"}
PX, PY = 8, 16           # greyscale pixels per cell
NO_BOX = {ord(c): " " for c in BOX.values()}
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
        out = [f"{float(f'{v:.{d}g}') + 0.0:g}" for v in vals]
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


def _slot(pos, n, first=-1, last=None):
    """Cell holding a tick at pos (in cells). Ticks at the ends snap onto the border (-1 or n)."""
    if pos < 0.5:
        return first
    if pos > n - 0.5:
        return n if last is None else last
    return int(pos)


class Axes:
    def __init__(self, cols=80, rows=24, title="", xlabel="", ylabel="", xlim=None, ylim=None, detail=None):
        if detail is not None and not 1 <= detail <= 4:
            raise ValueError("detail must be between 1 and 4")
        self.cols, self.rows = cols, rows
        self.title, self.xlabel, self.ylabel = title, xlabel, ylabel
        self.xlim, self.ylim = xlim, ylim
        self.detail = detail                 # None: 1.5 for heatmaps, 1 otherwise
        self.series, self.mesh, self.layers, self.images = [], None, [], []
        self.unframed = ""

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

    def _sample(self, W, H, x0, x1, y0, y1):
        """Heatmap values on a W x H grid over the limits (top row first), NaN outside the mesh."""
        ex, ey, z = self.mesh[:3]
        xv = x0 + (np.arange(W) + 0.5) / W * (x1 - x0)
        yv = y1 - (np.arange(H) + 0.5) / H * (y1 - y0)
        ci, ri = np.searchsorted(ex, xv, "right") - 1, np.searchsorted(ey, yv, "right") - 1
        inside = ((ri >= 0) & (ri < z.shape[0]))[:, None] & ((ci >= 0) & (ci < z.shape[1]))[None]
        img = z[np.clip(ri, 0, z.shape[0] - 1)[:, None], np.clip(ci, 0, z.shape[1] - 1)[None]]
        return np.where(inside, img, np.nan)

    @staticmethod
    def _image(grey, row, col, w, h, **ticks):
        """A 0..1 array as 8-bit grey, with its place in cells and its ticks as fractions of each side."""
        px = np.round(np.clip(np.nan_to_num(grey), 0, 1) * 255).astype(np.uint8)
        return dict(row=row, col=col, w=w, h=h, pw=px.shape[1], ph=px.shape[0], ticks=ticks,
                    data=base64.b64encode(px.tobytes()).decode())

    def _colorbar(self, h, n, wide_fill, dense):
        """Framed bar for the right edge: h + 2 strings, their total width, the fill, and tick rows."""
        lo, hi = self.mesh[3:]
        span = (hi - lo) or 1.0
        fill = _to_chars(1 - (np.arange(n) + 0.5) / n)
        vals = ticks(lo, lo + span, max(h // 4, 1))
        at = {_slot((lo + span - v) / span * h, h): s for v, s in zip(vals, labels(vals))}
        wide = max((len(s) for s in at.values()), default=0)
        rows = []
        for r in range(-1, h + 1):
            tick = "r" if r in at else ""
            if r == -1:
                left, mid, right = BOX["dr"], BOX["lr"] * 2, BOX["dl" + tick]
            elif r == h:
                left, mid, right = BOX["ur"], BOX["lr"] * 2, BOX["ul" + tick]
            else:
                left, mid, right = BOX["ud"], "  " if dense else fill[r] * 2, BOX["ud" + tick]
            rows.append(f"  {left}{mid}{right} {at.get(r, '')}")
        return rows, 7 + wide, [c * wide_fill for c in fill], list(at)

    def render(self):
        x0, x1 = self._limits(0, self.xlim)
        y0, y1 = self._limits(1, self.ylim)
        legend = [s for s in self.series if s[3]]
        framed = self.mesh is not None        # heatmaps get a closed frame
        top = bool(self.title) + bool(self.ylabel) + bool(legend) + framed
        bottom = 2 + bool(self.xlabel)
        h = max(self.rows - top - bottom, 3)
        yt = ticks(y0, y1, max(h // 4, 1))
        yl = labels(yt)
        left = max((len(s) for s in yl), default=0) + 2
        k = self.detail or (1.5 if framed else 1)
        nh = round(h * k)                     # body size in (possibly smaller) characters
        barw = round(2 * k)
        bar, right, fill, bar_at = self._colorbar(h, nh, barw, k > 1) if framed else ([""] * (h + 2), 0, [], [])
        w = max(self.cols - left - 1 - right, 8)
        nw = round(w * k)
        W, H = nw * SX, nh * SY
        fx = lambda v: (np.asarray(v) - x0) / (x1 - x0) * W
        fy = lambda v: (y1 - np.asarray(v)) / (y1 - y0) * H
        canvas = np.full((nh, nw), " ")

        if self.mesh is not None:
            lo, hi = self.mesh[3:]
            grey = (_cell_mean(self._sample(W, H, x0, x1, y0, y1)) - lo) / ((hi - lo) or 1.0)
            canvas = _to_chars(grey)

        marks, over = [], np.full((nh, nw), " ")       # over: glyphs drawn on top of a heatmap
        single = len(self.series) == 1 and self.mesh is None
        for i, (kind, x, y, _, glyph) in enumerate(self.series):
            ink = _cell_mean(self._raster(kind, fx(x), fy(y), W, H))
            if single and glyph is None:
                peak = ink.max()
                canvas = np.where(ink > 0, _to_chars(0.1 + 0.9 * ink / (peak or 1)), canvas)
                marks.append("#")
            else:
                g = glyph or GLYPHS[i % len(GLYPHS)]
                canvas, over = np.where(ink > 0.12, g, canvas), np.where(ink > 0.12, g, over)
                marks.append(g)

        lines = []
        if self.title:
            lines.append(" " * left + self.title.center(w).rstrip())
        if legend:
            lines.append(" " * left + "   ".join(f"{m} {s[3]}" for m, s in zip(marks, self.series) if s[3]))
        if self.ylabel:
            lines.append(" " * max(left - 1, 0) + self.ylabel)
        yat = {_slot(fy(v) / H * h, h, first=-1 if framed else 0): s for v, s in zip(yt, yl)}
        xt = ticks(x0, x1, max(w // 12, 1))
        xl = labels(xt)
        xat = {_slot(fx(v) / W * w, w, last=w if framed else w - 1): s for v, s in zip(xt, xl)}

        def ylab(r):
            return f"{yat.get(r, ''):>{left - 2}} "

        def ytick(r):
            return "l" if r in yat else ""

        if framed:
            lines.append(ylab(-1) + BOX["d" + ytick(-1) + "r"] + BOX["lr"] * w + BOX["dl"] + bar[0])
        body = ["".join(row) for row in canvas]
        self.layers, self.images = [], []
        if framed:                            # greyscale reaches the frame lines, half a cell further out
            lo, hi = self.mesh[3:]
            body_img = (self._sample(w * PX, h * PY, x0, x1, y0, y1) - lo) / ((hi - lo) or 1.0)
            bar_img = np.linspace(1, 0, h * PY)[:, None]
            at = len(lines) - 0.5
            self.images = [self._image(body_img, at, left - 0.5, w + 1, h + 1,
                                       left=[(r + 1) / (h + 1) for r in yat],
                                       bottom=[(c + 1) / (w + 1) for c in xat]),
                           self._image(bar_img, at, left + w + 3.5, 3, h + 1,
                                       right=[(r + 1) / (h + 1) for r in bar_at])]
            if self.series:
                self.layers.append(dict(row=len(lines), col=left, sx=w / nw, sy=h / nh, over=True,
                                        text="\n".join("".join(row) for row in over)))
        if k > 1:
            self.layers.append(dict(row=len(lines), col=left, sx=w / nw, sy=h / nh, text="\n".join(body)))
            if framed:
                self.layers.append(dict(row=len(lines), col=left + w + 4, sx=2 / barw, sy=h / nh,
                                        text="\n".join(fill)))
            body = [" " * w] * h
        for r in range(h):
            edge = BOX["ud"] if framed else ""
            lines.append(ylab(r) + BOX["ud" + ytick(r)] + body[r] + edge + bar[r + 1])
        corner = BOX["u" + ("d" if -1 in xat else "") + ytick(h) + "r"]
        axis = "".join(BOX["dlr" if c in xat else "lr"] for c in range(w))
        end = BOX["u" + ("d" if w in xat else "") + "l"] if framed else ""
        lines.append(ylab(h) + corner + axis + end + bar[h + 1])
        text, free = [" "] * (left + w + 1), 0
        for c, s in xat.items():
            start = min(max(left + c - len(s) // 2, 0), left + w + 1 - len(s))
            if start >= free:
                text[start:start + len(s)] = s
                free = start + len(s) + 1
        lines.append("".join(text))
        if self.xlabel:
            lines.append(" " * left + self.xlabel.center(w))
        out = "\n".join(s.rstrip() for s in lines)
        self.unframed = out.translate(NO_BOX) if framed else out
        return out
