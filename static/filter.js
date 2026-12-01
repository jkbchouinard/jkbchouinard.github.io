// Search, sort and topic filter for the blog and publication lists. Lists stay readable without it.
(() => {
  const bar = document.querySelector(".filter");
  if (!bar) return;
  bar.hidden = false;
  const $ = id => document.getElementById(id);
  const list = $("items"), items = [...document.querySelectorAll("[data-topics]")];
  const text = new Map(items.map(el => [el, el.textContent.toLowerCase()]));
  function update() {
    const words = ($("search")?.value || "").toLowerCase().split(/\s+/).filter(Boolean);
    const topic = $("topic")?.value || "", kind = $("kind")?.value || "";
    let n = 0;
    for (const el of items) {
      el.hidden = !(words.every(w => text.get(el).includes(w)) && (!topic || el.dataset.topics.split("|").includes(topic)) && (!kind || el.dataset.kind === kind));
      if (!el.hidden) n++;
    }
    if ($("count")) $("count").textContent = `${n} of ${items.length}`;
    if (list && $("sort")) {
      const order = [...items], how = $("sort").value;
      if (how === "old") order.reverse();
      if (how === "title") order.sort((a, b) => a.dataset.title.localeCompare(b.dataset.title));
      list.append(...order);
    }
  }
  // Links such as /blog/?topic=neuro+AI preset the filters.
  const query = new URLSearchParams(location.search);
  for (const id of ["topic", "kind", "search"]) {
    const el = $(id), v = query.get(id);
    if (el && v !== null && (id === "search" || [...el.options].some(o => o.value === v))) el.value = v;
  }
  bar.addEventListener("input", update);
  update();
})();
