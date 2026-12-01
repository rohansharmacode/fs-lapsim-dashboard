// Runs the Python lap sim in Pyodide, off the main thread.
// Messages in: {id, type: 'init'|'run'|'sweep'|'track', args}. Out: {id, ok, data|error} or {type: 'status'|'progress'}.
importScripts('https://cdn.jsdelivr.net/pyodide/v0.26.4/full/pyodide.js');

const FILES = ['__init__.py', 'schema.py', 'track.py', 'vehicle.py', 'solver.py', 'events.py', 'points.py', 'api.py'];
const status = (msg, pct) => postMessage({ type: 'status', msg, pct });

const ready = (async () => {
  status('Loading Python runtime (Pyodide)...', 10);
  const py = await loadPyodide();
  status('Loading numpy...', 55);
  await py.loadPackage('numpy');
  status('Loading lap sim code...', 85);
  py.FS.mkdirTree('/home/pyodide/lapsim');
  for (const f of FILES) {
    const r = await fetch('lapsim/' + f, { cache: 'no-cache' });
    if (!r.ok) throw new Error('Cannot fetch lapsim/' + f);
    py.FS.writeFile('/home/pyodide/lapsim/' + f, await r.text());
  }
  py.runPython('import sys, json\nsys.path.insert(0, "/home/pyodide")\nfrom lapsim import api, schema');
  py.globals.set('progress', (i, n) => postMessage({ type: 'progress', i, n }));
  status('Ready', 100);
  return py;
})();

const CODE = {
  init: 'json.dumps({"params": schema.PARAMS, "channels": schema.CHANNELS})',
  run: 'ra = api.run(A["a"], A.get("csv"), A.get("name", "endurance"))\n' +
       'rb = api.run(A["b"], A.get("csv"), A.get("name", "endurance"))\n' +
       'json.dumps({"a": ra, "b": rb, "delta": api.compare(ra, rb)})',
  sweep: 'json.dumps(api.sweep(A["params"], A["sweeps"], A.get("csv"), A.get("name", "endurance"), progress))',
  track: 'json.dumps(api.track_info(A.get("csv"), A.get("name", "endurance")))',
};

onmessage = async (e) => {
  const { id, type, args } = e.data;
  try {
    const py = await ready;
    py.globals.set('ARGS', JSON.stringify(args || {}));
    const out = py.runPython('A = json.loads(ARGS)\n' + CODE[type]);
    postMessage({ id, ok: true, data: JSON.parse(out) });
  } catch (err) {
    const msg = String(err.message || err).trim().split('\n').pop();
    postMessage({ id, ok: false, error: msg });
  }
};
