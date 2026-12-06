// Runs the page's live cells in a Pyodide worker and redraws them when controls change.
(() => {
  const config = JSON.parse(document.getElementById("live-config").textContent);
  const cells = [...document.querySelectorAll(".cell")].map(el => ({
    el, plot: el.querySelector(".plot"), controls: el.querySelector(".controls"),
    view: el.querySelector(".view"),
    error: el.querySelector(".error"), source: el.querySelector("code").textContent,
    setup: el.dataset.setup === "1", cols: +el.dataset.cols, rows: +el.dataset.rows, detail: +el.dataset.detail, values: {}, key: "",
  }));
  let stage = "starting", frame = 0, ready = false, running = false, pending = null;

  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  function spin() {
    for (const c of cells) if (c.plot?.classList.contains("loading"))
      c.plot.textContent = `${still ? "*" : "|/-\\"[frame % 4]} ${stage}`;
    frame++;
  }
  for (const c of cells) c.plot?.classList.add("loading");
  spin();
  const timer = setInterval(spin, 150);

  const worker = new Worker(`/static/worker.js?v=${config.v}`);
  function fail(msg) {
    clearInterval(timer);
    ready = false;
    for (const c of cells) if (c.plot?.classList.contains("loading")) c.plot.textContent = "could not load Python";
    const first = cells[0];
    first.error.textContent = msg;
    first.error.hidden = false;
  }
  worker.onerror = e => fail(e.message || "worker failed to start");

  // One run at a time. Changes made meanwhile collapse into a single re-run with the newest values.
  function request(from) {
    pending = pending === null ? from : Math.min(pending, from);
    pump();
  }
  function pump() {
    if (!ready || running || pending === null) return;
    running = true;
    const from = pending;
    pending = null;
    for (const c of cells.slice(from)) if (!c.setup) c.plot.classList.add("stale");
    worker.postMessage({ type: "run", from, values: cells.map(c => c.values) });
  }

  function drawControls(c, i, specs) {
    const key = JSON.stringify(specs.map(({ value, ...rest }) => rest));
    if (key === c.key) return;        // keep the same elements so a drag isn't interrupted
    c.key = key;
    c.controls.replaceChildren(...specs.map(s => {
      const label = document.createElement("label");
      const input = document.createElement(s.kind === "select" ? "select" : "input");
      const out = document.createElement("output");
      const name = document.createElement("span");
      name.textContent = s.name;
      if (s.kind === "slider") {
        input.type = "range";
        Object.assign(input, { min: s.min, max: s.max, step: s.step });
        input.value = s.value;
        out.textContent = s.value;
      } else if (s.kind === "checkbox") {
        input.type = "checkbox";
        input.checked = s.value;
      } else {
        for (const o of s.options) input.add(new Option(o, o));
        input.value = s.value;
      }
      const read = () => s.kind === "slider" ? +input.value : s.kind === "checkbox" ? input.checked : input.value;
      if (s.kind === "slider") input.addEventListener("input", () => { out.textContent = +input.value; });
      input.addEventListener(s.on_release ? "change" : "input", () => { c.values[s.name] = read(); request(i); });
      label.append(name, input);
      if (s.kind === "slider") label.append(out);
      return label;
    }));
  }

  // Plots are ASCII unless the reader asks for greyscale (heatmaps as images, line plots as vectors).
  function setView(c, grey) {
    c.plot.classList.toggle("grey", grey);
    if (c.text) c.text.data = grey ? c.texts.grey : c.texts.ascii;
    c.view.textContent = grey ? "[ASCII]" : "[Greyscale]";
    c.view.setAttribute("aria-label", `Show plot in ${grey ? "ASCII" : "greyscale"}`);
  }
  for (const c of cells) if (c.view) {
    setView(c, false);
    c.view.onclick = () => setView(c, !c.plot.classList.contains("grey"));
  }

  // Line width for greyscale frames: whole screen pixels, about 1px. Zooming fires resize.
  function rule() {
    document.documentElement.style.setProperty("--px", `${Math.max(1, Math.floor(devicePixelRatio)) / devicePixelRatio}px`);
  }
  rule();
  addEventListener("resize", rule);

  // Grey is drawn as opacity, so the image follows the theme like the text does.
  // Line plots come as polylines instead (series), drawn at screen resolution and redrawn on resize.
  function image({ row, col, w, h, pw, ph, ticks, data, frame, clip, series }) {
    const el = document.createElement("span"), canvas = document.createElement("canvas");
    el.className = series ? `image ${frame}` : "image";
    el.style.cssText = `--row:${row};--col:${col};--w:${w};--h:${h}`;
    if (series) { drawers.set(canvas, () => vectors(canvas, clip, series)); sizes.observe(canvas); }
    else {
      Object.assign(canvas, { width: pw, height: ph });
      const px = new ImageData(pw, ph), bytes = atob(data);
      for (let i = 0; i < bytes.length; i++) px.data[4 * i + 3] = bytes.charCodeAt(i);
      canvas.getContext("2d").putImageData(px, 0, 0);
    }
    el.append(canvas);
    for (const side in ticks) for (const at of ticks[side]) {
      const tick = document.createElement("i");
      tick.className = side;
      tick.style.setProperty("--at", at);
      el.append(tick);
    }
    return el;
  }

  // One observer for every vector canvas: draws each when it gets a size (shown, resized, zoomed).
  const drawers = new WeakMap();
  const sizes = new ResizeObserver(entries => { for (const e of entries) drawers.get(e.target)?.(); });

  // Greyscale series styles, in line widths: solid, dashed, dotted, dash-dot (round caps make the dots).
  const DASHES = [[], [4, 4], [0.01, 3], [4, 3, 0.01, 3]];
  function vectors(canvas, clip, series) {
    const { width, height } = canvas.getBoundingClientRect();
    if (!width || !height) return;                          // hidden: drawn when shown
    const W = canvas.width = Math.round(width * devicePixelRatio);
    const H = canvas.height = Math.round(height * devicePixelRatio);
    const g = canvas.getContext("2d"), lw = 1.4 * devicePixelRatio;
    g.beginPath();
    g.rect(clip[0] * W, clip[1] * H, (clip[2] - clip[0]) * W, (clip[3] - clip[1]) * H);
    g.clip();
    Object.assign(g, { lineWidth: lw, lineCap: "round", lineJoin: "round" });
    for (const { kind, style, points } of series) {
      g.setLineDash(kind === "line" ? DASHES[style].map(d => d * lw) : []);
      g.beginPath();
      let pen = false;
      for (const p of points) {
        if (!p) { pen = false; continue; }
        const x = p[0] * W, y = p[1] * H;
        if (kind === "scatter") { g.moveTo(x + 1.5 * lw, y); g.arc(x, y, 1.5 * lw, 0, 2 * Math.PI); }
        else if (pen) g.lineTo(x, y);
        else { g.moveTo(x, y); pen = true; }
      }
      if (kind === "scatter" && style === 0) g.fill(); else g.stroke();   // later scatter series are hollow
    }
  }

  worker.onmessage = ({ data }) => {
    if (data.type === "stage") { stage = data.text; spin(); }
    else if (data.type === "fatal") fail(data.text);
    else if (data.type === "ready") { ready = true; stage = "running"; request(0); }
    else if (data.type === "done") { running = false; pump(); }
    else if (data.type === "cell") {
      const c = cells[data.index], r = data.result;
      c.error.hidden = !r.error;
      c.error.textContent = r.error || "";
      if (c.setup) return;
      c.plot.classList.remove("loading", "stale");
      if (!r.error || r.text) {
        c.texts = { ascii: r.text, grey: r.grey };
        c.text = document.createTextNode(c.plot.classList.contains("grey") && r.images.length ? r.grey : r.text);
        for (const old of c.plot.querySelectorAll("canvas")) sizes.unobserve(old);
        c.plot.replaceChildren(c.text);
        c.plot.append(...r.images.map(image));
        c.view.hidden = !r.images.length;
        for (const { row, col, sx, sy, text, over } of r.layers) {       // dense plot bodies, laid over the frame
          const el = document.createElement("span");
          el.className = over ? "layer over" : "layer";
          el.textContent = text;
          el.style.cssText = `--row:${row};--col:${col};--sx:${sx};--sy:${sy}`;
          c.plot.append(el);
        }
        c.plot.style.setProperty("--cols", Math.max(c.cols, ...r.text.split("\n").map(l => l.length)));
      } else if (!c.key) c.plot.textContent = "";
      if (!r.error) drawControls(c, data.index, r.controls);
    }
  };
  worker.postMessage({ type: "init", config, cells: cells.map(({ source, setup, cols, rows, detail }) => ({ source, setup, cols, rows, detail })) });
})();
