"""Runtime for live cells: shared namespace, controls, and plot collection."""
import contextlib
import io
import json
import sys
import traceback
import types

import asciiplot

# Nengo imports fcntl for file locking; Pyodide doesn't have it and doesn't need it.
if "fcntl" not in sys.modules:
    try:
        import fcntl  # noqa: F401
    except ImportError:
        _f = types.ModuleType("fcntl")
        _f.LOCK_SH, _f.LOCK_EX, _f.LOCK_NB, _f.LOCK_UN = 1, 2, 4, 8
        _f.flock = _f.lockf = _f.fcntl = lambda *a, **k: 0
        sys.modules["fcntl"] = _f

# Browsers coarsen the clock (0.1-1 ms), so short timings come out as exactly 0 and
# Nengo's optimizer divides by them. Make perf_counter strictly increasing instead.
if sys.platform == "emscripten":
    import time

    def _perf_counter(_real=time.perf_counter, _last=[0.0]):
        _last[0] = max(_real(), _last[0] + 1e-9)
        return _last[0]

    time.perf_counter = _perf_counter

_cells, _ns, _now = [], {}, {}


def _control(kind, name, default, **spec):
    if _now["setup"]:
        raise RuntimeError("setup cells run once, so they can't have controls")
    value = _now["values"].get(name, default)
    _now["controls"].append(dict(kind=kind, name=name, value=value, **spec))
    return value


def slider(name, min, max, default=None, step=None, on_release=False):
    """Number slider. on_release=True waits until the drag ends (for slow cells)."""
    ints = all(isinstance(v, int) for v in (min, max) + (() if step is None else (step,)))
    if step is None:
        step = 1 if ints else float(f"{(max - min) / 100:.2g}")
    v = _control("slider", name, min if default is None else default,
                 min=min, max=max, step=step, on_release=on_release)
    return int(v) if ints else float(v)


def select(name, options, default=None):
    options = [str(o) for o in options]
    return _control("select", name, default or options[0], options=options, on_release=False)


def checkbox(name, default=False):
    return _control("checkbox", name, default, on_release=False)


def plot(share=None, **kw):
    """New axes, sized from the cell's cols/rows unless given.

    sharex=ax / sharey=ax match another plot's limits; share=ax does both. Plots sharing x
    are stacked with aligned plot areas, and only the bottom one labels its x ticks.
    """
    if share is not None:
        kw.setdefault("sharex", share)
        kw.setdefault("sharey", share)
    for key in ("sharex", "sharey"):
        if kw.get(key) is not None and not any(kw[key] is a for a in _now["axes"]):
            raise ValueError(f"{key} must be a plot made earlier in the same cell")
    ax = asciiplot.Axes(**{"cols": _now["cols"], "rows": _now["rows"], "detail": _now["detail"], **kw})
    _now["axes"].append(ax)
    return ax


def load(cells_json):
    _cells[:] = json.loads(cells_json)
    _ns.clear()
    _ns.update(__name__="__main__", slider=slider, select=select, checkbox=checkbox, plot=plot)


def run(i, values_json):
    cell = _cells[i]
    _now.clear()
    _now.update(values=json.loads(values_json), controls=[], axes=[],
                setup=cell["setup"], cols=cell["cols"], rows=cell["rows"], detail=cell["detail"] or None)
    out, error = io.StringIO(), None
    text, grey, layers, images = "", "", [], []
    try:
        with contextlib.redirect_stdout(out):
            exec(compile(cell["source"], f"<cell {i + 1}>", "exec"), _ns)
        parts, row = [], 0
        for ax in _now["axes"]:
            parts.append(ax.render())
            layers += [dict(la, row=la["row"] + row) for la in ax.layers]
            images += [dict(im, row=im["row"] + row) for im in ax.images]
            row += parts[-1].count("\n") + 2
        text = "\n\n".join(parts)
        grey = "\n\n".join(ax.unframed for ax in _now["axes"])
    except Exception as e:
        tb = [f for f in traceback.extract_tb(e.__traceback__) if f.filename.startswith("<cell")]
        where = f" (line {tb[-1].lineno})" if tb else ""
        error = f"{type(e).__name__}{where}: {e}"
    printed = out.getvalue().rstrip()
    text, grey = ("\n".join(t for t in (s, printed) if t) for s in (text, grey))
    return json.dumps(dict(text=text, grey=grey, layers=layers, images=images, error=error, controls=_now["controls"]))
