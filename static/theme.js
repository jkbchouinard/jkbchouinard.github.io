// Follows the OS until the reader picks a theme; the choice is remembered.
(() => {
  const root = document.documentElement;
  const store = { get() { try { return localStorage.theme } catch { return null } }, set(v) { try { localStorage.theme = v } catch {} } };
  const saved = store.get();
  if (saved === "dark" || saved === "light") root.dataset.theme = saved;
  addEventListener("DOMContentLoaded", () => {
    document.getElementById("theme").onclick = () => {
      const now = root.dataset.theme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
      store.set(root.dataset.theme = now === "dark" ? "light" : "dark");
    };
  });
})();
