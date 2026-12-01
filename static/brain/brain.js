// Rotating ASCII brain on the home page. Points come from tools/brain.py.
(async () => {
  const fig = document.getElementById("brain"), pre = fig.querySelector("pre"), button = fig.querySelector("button");
  const RAMP = " .:-=+*#%@", FPS = 12, SECONDS_PER_TURN = 30;
  const LO = 0.06, HI = 0.88;                 // brightness range mapped onto the ramp
  const osDark = matchMedia("(prefers-color-scheme: dark)");
  const saved = (() => { try { return localStorage.brainPaused } catch { return null } })();
  let paused = saved === "1" || (saved == null && matchMedia("(prefers-reduced-motion: reduce)").matches), visible = false, pts, yaw = 0, last = 0, timer = 0;

  function draw() {
    const theme = document.documentElement.dataset.theme;
    const dark = theme ? theme === "dark" : osDark.matches;
    const cols = fig.clientWidth < 560 ? 64 : 92, rows = Math.round(cols * 0.42);
    fig.style.setProperty("--cols", cols);
    const n = pts.length / 7, s = Math.sin(yaw), c = Math.cos(yaw), k = cols / 2 / 132;
    const size = cols * rows, depth = new Float32Array(size).fill(-1e9), sum = new Float32Array(size), cnt = new Uint16Array(size);
    const cell = new Int32Array(n), zs = new Float32Array(n);
    for (let i = 0, j = 0; i < n; i++, j += 7) {
      const x = pts[j], y = pts[j + 1], nx = pts[j + 3], ny = pts[j + 4];
      cell[i] = -1;
      if (-nx * c - ny * s < -13) continue;                       // faces away
      const col = Math.floor(cols / 2 + (x * s - y * c) * k), row = Math.floor(rows / 2 - pts[j + 2] * k / 2);
      if (col < 0 || col >= cols || row < 0 || row >= rows) continue;
      cell[i] = row * cols + col;
      zs[i] = -x * c - y * s;
      if (zs[i] > depth[cell[i]]) depth[cell[i]] = zs[i];
    }
    for (let i = 0, j = 0; i < n; i++, j += 7) {
      const at = cell[i];
      if (at < 0 || zs[i] < depth[at] - 9) continue;              // hidden behind something nearer
      const nx = pts[j + 3], ny = pts[j + 4];
      const light = (-0.35 * (nx * s - ny * c) + 0.55 * pts[j + 5] + 0.76 * (-nx * c - ny * s)) / 127;
      sum[at] += Math.min(1, Math.max(0, 0.15 + 0.85 * light)) * Math.min(1.3, Math.max(0.03, 0.72 - 0.75 * pts[j + 6] / 127));
      cnt[at]++;
    }
    let out = "";
    for (let r = 0; r < rows; r++) {
      for (let q = 0; q < cols; q++) {
        const at = r * cols + q;
        let m = -1;
        if (cnt[at]) m = sum[at] / cnt[at];
        else if (r && q && r < rows - 1 && q < cols - 1) {        // fill pinholes from neighbors
          let t = 0, w = 0;
          for (const d of [at - 1, at + 1, at - cols, at + cols]) if (cnt[d]) { t += sum[d] / cnt[d]; w++; }
          if (w >= 3) m = t / w;
        }
        if (m < 0) { out += " "; continue; }
        let g = Math.min(1, Math.max(0, (m - LO) / (HI - LO)));
        if (!dark) g = 1 - g;                                     // dark ink: shadows are dense
        out += RAMP[1 + Math.round(g * 8)];
      }
      out += "\n";
    }
    pre.textContent = out;
  }

  function tick(now) {
    timer = 0;
    if (paused || !visible || document.hidden) return;
    if (now - last >= 1000 / FPS) {
      yaw += 2 * Math.PI * Math.min(now - last, 200) / 1000 / SECONDS_PER_TURN;
      last = now;
      draw();
    }
    timer = requestAnimationFrame(tick);
  }
  function update() {
    button.textContent = paused ? "[Play]" : "[Pause]";
    button.setAttribute("aria-label", paused ? "Play brain rotation" : "Pause brain rotation");
    if (!timer && !paused && visible && !document.hidden) { last = performance.now(); timer = requestAnimationFrame(tick); }
  }

  try {
    const r = await fetch("/static/brain/points.bin");
    if (!r.ok) throw new Error(r.status);
    pts = new Int8Array(await r.arrayBuffer());
  } catch { return; }                                             // decorative: stay hidden
  fig.hidden = false;
  draw();
  update();
  button.onclick = () => {
    paused = !paused;
    try { localStorage.brainPaused = paused ? "1" : "0"; } catch {}
    dispatchEvent(new CustomEvent("brainpause", { detail: paused }));   // the tab icon listens too
    update();
  };
  document.addEventListener("visibilitychange", update);
  new IntersectionObserver(e => { visible = e[e.length - 1].isIntersecting; update(); }).observe(fig);
  new MutationObserver(draw).observe(document.documentElement, { attributeFilter: ["data-theme"] });
  osDark.addEventListener("change", draw);
  addEventListener("resize", draw);
})();
