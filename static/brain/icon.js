// Rotating tab icon. Frames come from tools/icon.py. Without this script the icon is a still image.
// Stops when paused on the home page (remembered), for reduced motion, and in background tabs.
(async () => {
  const link = document.getElementById("icon"), still = link.href, MS_PER_FRAME = 250;
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  const saved = () => { try { return localStorage.brainPaused } catch { return null } };
  let paused = saved() === "1" || (saved() == null && reduced.matches);
  let frames, i = 0, timer = 0;

  async function load() {
    const img = new Image();
    img.src = "/static/brain/icon-frames.png";
    await img.decode();
    const n = img.height, canvas = document.createElement("canvas"), g = canvas.getContext("2d");
    canvas.width = canvas.height = n;
    return Array.from({ length: img.width / n }, (_, k) => {
      g.clearRect(0, 0, n, n);
      g.drawImage(img, k * n, 0, n, n, 0, 0, n, n);
      return canvas.toDataURL("image/png");
    });
  }
  async function update() {
    clearInterval(timer);
    timer = 0;
    if (paused || document.hidden) return;
    try { frames ||= await load(); } catch { return; }
    if (paused || document.hidden || timer) return;
    timer = setInterval(() => { link.href = frames[i = (i + 1) % frames.length]; }, MS_PER_FRAME);
  }
  addEventListener("brainpause", e => { paused = e.detail; if (paused) link.href = still; update(); });
  document.addEventListener("visibilitychange", update);
  update();
})();
