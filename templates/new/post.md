---
title: __TITLE__
date: __DATE__
kind: technical      # technical or non-technical
keywords: []         # e.g. [neuro AI, symbolic AI]; same spelling fixes as publications (site.yml)
draft: true          # delete this line to publish
# description: one sentence for search results and the feed
# packages: [nengo]  # only if a live cell imports it
---

Text in Markdown. Inline math $x^2$, and display math:

$$ \tau \dot{v} = -v + J $$

<!-- Live cells share variables, in page order. cols/rows set the size. detail=1..4 sets how fine
     the plot body is (fractions allowed; default: 1.5 for heatmaps, 1 for lines). -->

```python {live cols=80 rows=20 alt="Describe the plot for screen readers"}
import numpy as np
tau = slider("tau", 0.05, 1.0, 0.3)
t = np.linspace(0, 2, 400)
ax = plot(xlabel="t", ylabel="v")
ax.line(t, np.exp(-t / tau))
```

<!-- {live setup} cells run once, e.g. to build a Nengo network. -->
