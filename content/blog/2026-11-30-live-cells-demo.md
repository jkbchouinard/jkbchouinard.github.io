---
title: Live cells demo
kind: technical
keywords: [demo]
draft: true
packages: [nengo]
---

A test page for every kind of live cell. It is a draft, so it is never deployed.

A leaky integrator obeys $\tau \dot{v} = -v + J$, so for constant input

$$ v(t) = J \left( 1 - e^{-t/\tau} \right). $$

```python {live cols=80 rows=18 detail=1.5 alt="Exponential approach to a constant, with adjustable time constant"}
import numpy as np
tau = slider("tau", 0.05, 1.0, 0.3)
t = np.linspace(0, 2, 400)
v = 1 - np.exp(-t / tau)
ax = plot(xlabel="t (s)", ylabel="v", ylim=(0, 1.05))
ax.line(t, v, label="v", glyph='*')
```

This cell reuses `t` and `v`, so it follows the slider above.

```python {live cols=80 rows=18 detail=1.5 alt="Two curves, the response and its derivative"}
ax = plot(title="shared variables")
ax.line(t, v, label="v")
ax.line(t, np.gradient(v, t) * tau, label="tau dv/dt")
```

```python {live cols=80 rows=26 alt="Two-dimensional interference pattern"}
k = slider("k", 1, 12, 5)
kind = select("field", ["rings", "grid"])
x, y = np.linspace(-2, 2, 120), np.linspace(-2, 2, 100)
X, Y = np.meshgrid(x, y)
Z = np.cos(k * np.hypot(X, Y)) if kind == "rings" else np.cos(k * X) * np.cos(k * Y)
plot(xlabel="x", ylabel="y", aspect="equal").pcolormesh(x, y, Z, vmin=-1, vmax=1)
```

```python {live setup}
import nengo
freq = [1.0]   # changed below without rebuilding the network
with nengo.Network(seed=0) as model:
    stim = nengo.Node(lambda t: np.sin(2 * np.pi * freq[0] * t))
    ens = nengo.Ensemble(200, 1)
    nengo.Connection(stim, ens)
    probe = nengo.Probe(ens)
sim = nengo.Simulator(model, progress_bar=False)
```

```python {live cols=80 rows=24 detail=1.5 alt="Input sine wave above the decoded output of a spiking ensemble, on shared axes"}
freq[0] = slider("freq (Hz)", 0.5, 4.0, 1.0, step=0.5, on_release=True)
sim.reset()
sim.run(1.0)
top = plot(rows=11, ylabel="input", ylim=(-1.5, 1.5), yticks=[-1, 0, 1])
top.line(sim.trange(), np.sin(2 * np.pi * freq[0] * sim.trange()))
bottom = plot(rows=13, ylabel="decoded", xlabel="t (s)", share=top)
bottom.line(sim.trange(), sim.data[probe][:, 0])
```
