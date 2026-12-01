let py, rt, cells;
const stage = text => postMessage({ type: "stage", text });

async function init(config) {
  const base = `https://cdn.jsdelivr.net/pyodide/v${config.pyodide}/full/`;
  stage("fetching python");
  importScripts(base + "pyodide.js");
  py = await loadPyodide({ indexURL: base });
  stage("fetching numpy");
  await py.loadPackage("numpy");
  for (const name of ["asciiplot", "livecells"]) {
    const r = await fetch(`/static/py/${name}.py?v=${config.v}`);
    if (!r.ok) throw new Error(`${name}.py: HTTP ${r.status}`);
    py.FS.writeFile(`/home/pyodide/${name}.py`, await r.text());
  }
  if (config.packages.length) {
    stage("fetching " + config.packages.map(p => p.split("==")[0]).join(", "));
    await py.loadPackage("micropip");
    const pip = py.pyimport("micropip");
    await pip.install(py.toPy(config.packages));
  }
  rt = py.pyimport("livecells");
  rt.load(JSON.stringify(cells));
  postMessage({ type: "ready" });
}

onmessage = async ({ data }) => {
  if (data.type === "init") {
    cells = data.cells;
    try { await init(data.config); } catch (e) { postMessage({ type: "fatal", text: String(e) }); }
    return;
  }
  for (let i = data.from; i < cells.length; i++) {
    if (cells[i].setup && cells[i].ran) continue;
    const result = JSON.parse(rt.run(i, JSON.stringify(data.values[i])));
    if (cells[i].setup && !result.error) cells[i].ran = true;
    postMessage({ type: "cell", index: i, result });
  }
  postMessage({ type: "done" });
};
