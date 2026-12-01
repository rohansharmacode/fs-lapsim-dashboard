// FS QSS lap-sim dashboard. All physics runs in worker.js (Python via Pyodide).
const $ = (id) => document.getElementById(id);
const COL = { A: '#1aa0e0', B: '#e86a1c' };
const HAS_CHART = typeof Chart !== 'undefined';
let PARAMS = [], CHANNELS = [], DEF = {}, S = { A: {}, B: {} }, cur = 'A', last = null, mapCfg = 'A';
let trackArgs = { name: 'endurance' }, sweepRes = null;

// ---------- Worker RPC ----------
const worker = new Worker('worker.js');
const pending = new Map();
let nextId = 0, onProgress = null;
worker.onmessage = (e) => {
  const m = e.data;
  if (m.type === 'status') { $('lmsg').textContent = m.msg; $('lbar').style.width = m.pct + '%'; return; }
  if (m.type === 'progress') { if (onProgress) onProgress(m.i, m.n); return; }
  const p = pending.get(m.id); pending.delete(m.id);
  m.ok ? p.resolve(m.data) : p.reject(new Error(m.error));
};
worker.onerror = (e) => { $('lmsg').textContent = 'Worker failed: ' + (e.message || 'cannot load Pyodide (check network)'); };
const call = (type, args) => new Promise((resolve, reject) => {
  const id = ++nextId; pending.set(id, { resolve, reject }); worker.postMessage({ id, type, args });
});

// ---------- Helpers ----------
const RAMP = ['#4a1486', '#8c2981', '#de4968', '#fe9f6d', '#fcfdbf'].map((h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16)));
function ramp(t) {
  t = Math.min(Math.max(t, 0), 1) * (RAMP.length - 1);
  const i = Math.min(Math.floor(t), RAMP.length - 2), f = t - i;
  return `rgb(${RAMP[i].map((c, j) => Math.round(c + (RAMP[i + 1][j] - c) * f)).join(',')})`;
}
const fmt = (v, dp) => (typeof v === 'number' && isFinite(v) ? v.toFixed(dp) : 'n/a');
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
const P = (k) => PARAMS.find((p) => p.key === k);
const showErr = (msg) => { $('err').textContent = msg || ''; };

function setupCanvas(cv, h) {
  const W = cv.clientWidth || 600, dpr = devicePixelRatio || 1;
  cv.style.height = h + 'px'; cv.width = W * dpr; cv.height = h * dpr;
  const x = cv.getContext('2d'); x.setTransform(dpr, 0, 0, dpr, 0, 0); x.clearRect(0, 0, W, h);
  return [x, W];
}

// Draw a track polyline coloured by value t in [0, 1].
function drawTrack(cv, xs, ys, tvals) {
  const [x, W] = setupCanvas(cv, Math.round(Math.min(Math.max(cv.clientWidth * 0.55, 220), 420)));
  const H = cv.height / (devicePixelRatio || 1), pad = 16;
  const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
  const sc = Math.min((W - 2 * pad) / (x1 - x0 || 1), (H - 2 * pad) / (y1 - y0 || 1));
  const ox = (W - (x1 - x0) * sc) / 2, oy = (H - (y1 - y0) * sc) / 2;
  const pt = (i) => [ox + (xs[i] - x0) * sc, oy + (y1 - ys[i]) * sc];
  x.lineCap = x.lineJoin = 'round';
  x.strokeStyle = '#232a33'; x.lineWidth = 11; x.beginPath();
  xs.forEach((_, i) => (i ? x.lineTo(...pt(i)) : x.moveTo(...pt(i)))); x.stroke();
  x.lineWidth = 5;
  for (let i = 0; i < xs.length - 1; i++) {
    x.strokeStyle = ramp(tvals[i]); x.beginPath(); x.moveTo(...pt(i)); x.lineTo(...pt(i + 1)); x.stroke();
  }
  const [sx, sy] = pt(0);
  x.fillStyle = '#3ddc84'; x.beginPath(); x.arc(sx, sy, 5, 0, 7); x.fill();
  x.fillStyle = '#e8eaed'; x.font = '600 11px Inter,system-ui'; x.fillText('Start', sx + 8, sy - 7);
}

// ---------- Form ----------
const PRESETS = {
  'Defaults': {},
  'High downforce': { cla: 4.2, cda: 1.65, aero_bal: 0.44 },
  'Low drag / no wings': { cla: 0.4, cda: 0.85, aero_bal: 0.45, mass: 250 },
  'Lightweight (-15 kg)': { mass: 245 },
  'Short gearing': { final: 3.7 },
  'Single-cylinder (450 cc)': { torque_table: '3000:38, 5000:44, 6500:47, 8000:45, 9500:40, 10500:35', rev_limit: 10500, gears: '2.41, 1.76, 1.37, 1.13, 0.96', primary: 2.6, final: 3.4, mass: 230 },
};

function buildForm() {
  let h = '', g = null;
  PARAMS.forEach((p) => {
    if (p.group !== g) {
      h += `${g ? '</div></details>' : ''}<details class="sec"${innerWidth > 1080 && p.group !== 'Events & scoring' ? ' open' : ''}><summary>${esc(p.group)}</summary><div class="body">`;
      g = p.group;
    }
    const lab = `<label for="f_${p.key}">${esc(p.label)} <span class="hlp" title="${esc(p.help)}">?</span><i class="dot" id="d_${p.key}"></i></label>`;
    if (p.type === 'text') {
      h += `<div class="fld" id="x_${p.key}"><div class="flt">${lab}</div><input type="text" id="f_${p.key}" data-k="${p.key}"><small class="warn" id="w_${p.key}"></small></div>`;
      return;
    }
    const pc = (v) => (((v - p.min) / (p.max - p.min)) * 100).toFixed(1) + '%';
    h += `<div class="fld" id="x_${p.key}"><div class="flt">${lab}
      <span class="nb"><input type="number" step="any" inputmode="decimal" id="f_${p.key}" data-k="${p.key}"><em>${esc(p.unit)}</em></span></div>
      <input type="range" id="s_${p.key}" data-k="${p.key}" min="${p.min}" max="${p.max}" step="${p.step}" style="--lo:${pc(p.typical_min)};--hi:${pc(p.typical_max)}" aria-label="${esc(p.label)}">
      <small class="warn" id="w_${p.key}"></small></div>`;
  });
  $('form').innerHTML = h + '</div></details>';
  $('preset').innerHTML += Object.keys(PRESETS).map((n) => `<option>${esc(n)}</option>`).join('');
}

function check(p, v) {
  if (p.type === 'text') return '';
  if (!isFinite(v)) return 'Not a number';
  if (v < p.min || v > p.max) return `Outside allowed range ${p.min} to ${p.max}`;
  if (v < p.typical_min || v > p.typical_max) return `Outside typical FS range ${p.typical_min} to ${p.typical_max}`;
  return '';
}

function fillForm() {
  document.documentElement.style.setProperty('--acc', COL[cur]);
  PARAMS.forEach((p) => {
    const v = S[cur][p.key];
    $('f_' + p.key).value = v;
    if (p.type !== 'text') $('s_' + p.key).value = v;
    const w = check(p, v);
    $('w_' + p.key).textContent = w; $('x_' + p.key).classList.toggle('w', !!w);
  });
  document.querySelectorAll('#cfgSeg button').forEach((b) => b.classList.toggle('on', b.dataset.v === cur));
  diffDots();
}

function diffDots() {
  let n = 0;
  PARAMS.forEach((p) => { const d = S.A[p.key] !== S.B[p.key]; n += d; $('d_' + p.key).classList.toggle('on', d); });
  $('ndiff').textContent = n || '';
}

$('form').addEventListener('input', (e) => {
  const k = e.target.dataset.k; if (!k) return;
  const p = P(k), raw = e.target.value;
  const v = p.type === 'text' ? raw : parseFloat(raw);
  if (p.type !== 'text') { if (!isFinite(v)) return; (e.target.type === 'range' ? $('f_' + k) : $('s_' + k)).value = v; }
  S[cur][k] = v;
  const w = check(p, v); $('w_' + k).textContent = w; $('x_' + k).classList.toggle('w', !!w);
  diffDots(); schedule();
});
$('cfgSeg').addEventListener('click', (e) => { const b = e.target.closest('button'); if (b) { cur = b.dataset.v; fillForm(); } });
$('preset').addEventListener('change', (e) => {
  const pr = PRESETS[e.target.value]; e.target.value = ''; if (!pr) return;
  S[cur] = { ...DEF, ...pr }; fillForm(); schedule();
});
$('reset').onclick = () => { S[cur] = { ...DEF }; fillForm(); schedule(); };
$('copyAB').onclick = () => { S.B = { ...S.A }; fillForm(); schedule(); };
$('swap').onclick = () => { [S.A, S.B] = [S.B, S.A]; fillForm(); schedule(); };

// ---------- Run ----------
let timer = null, running = false, again = false;
function schedule() { clearTimeout(timer); timer = setTimeout(runSim, 300); }
async function runSim() {
  if (running) { again = true; return; }
  running = true; $('busy').textContent = 'Running...';
  try {
    last = await call('run', { a: S.A, b: S.B, ...trackArgs });
    showErr(''); render();
  } catch (err) { showErr('Simulation error: ' + err.message); }
  running = false; $('busy').textContent = '';
  if (again) { again = false; runSim(); }
}

// ---------- Overview ----------
const KPI = [
  ['Acceleration 75 m', (r) => r.events.accel.time, 's', 3, (r) => r.events.accel.points],
  ['Skidpad', (r) => r.events.skidpad.time, 's', 3, (r) => r.events.skidpad.points],
  ['Endurance lap', (r) => r.events.endurance.time, 's', 2, (r) => r.events.endurance.points],
  ['Total points', (r) => r.total_points, 'pts', 1, null],
];
function chip(d, dp, lowerBetter, u) {
  if (!isFinite(d) || Math.abs(d) < 0.5 * 10 ** -dp) return '<span class="chip">same</span>';
  const good = lowerBetter ? d < 0 : d > 0;
  return `<span class="chip ${good ? 'good' : 'bad'}">${d > 0 ? '+' : ''}${d.toFixed(dp)} ${u}</span>`;
}
function render() {
  const { a, b } = last;
  $('kpis').innerHTML = KPI.map(([lab, f, u, dp, pts]) => `<div class="kpi"><div class="kl">${lab}</div>
    <div class="kmain"><i class="sw"></i><span class="va">${fmt(f(a), dp)}</span><span class="u">${u}</span></div>
    ${pts ? `<div class="pts">A ${fmt(pts(a), 1)} pts / B ${fmt(pts(b), 1)} pts</div>` : `<div class="pts">of ${a.max_points} (accel, skidpad, endurance)</div>`}
    <div class="kfoot"><span><i class="sw b"></i>B <b class="vb">${fmt(f(b), dp)}</b></span>${chip(f(b) - f(a), dp, u !== 'pts', u)}</div></div>`).join('');
  $('res').innerHTML = rows().map(([lab, va, vb, dp, lower]) => {
    const d = vb - va, cls = Math.abs(d) < 0.5 * 10 ** -dp || lower === null ? '' : (lower ? d < 0 : d > 0) ? 'good' : 'bad';
    return `<tr><td>${lab}</td><td>${fmt(va, dp)}</td><td>${fmt(vb, dp)}</td><td class="${cls}">${d > 0 ? '+' : ''}${fmt(d, dp)}</td></tr>`;
  }).join('');
  const t = a.track;
  $('trackNote').textContent = `Track: ${t.name}, ${t.length.toFixed(0)} m, ${t.closed ? 'closed lap (rolling start)' : 'open (standing start)'}. Endurance ${a.events.endurance.laps} laps.`;
  drawMap(); drawChannels();
}
function rows() {
  const { a, b } = last, E = (r) => r.events;
  const R = [
    ['Accel time (s)', (r) => E(r).accel.time, 3, true], ['Accel points', (r) => E(r).accel.points, 1, false],
    ['Accel speed at 75 m (km/h)', (r) => E(r).accel.v_end_kmh, 1, null],
    ['Skidpad time (s)', (r) => E(r).skidpad.time, 3, true], ['Skidpad points', (r) => E(r).skidpad.points, 1, false],
    ['Skidpad lateral accel (g)', (r) => E(r).skidpad.lat_g, 2, null],
    ['Endurance lap (s)', (r) => E(r).endurance.time, 2, true], ['Endurance total (s)', (r) => E(r).endurance.total_time, 1, true],
    ['Endurance points', (r) => E(r).endurance.points, 1, false], ['Endurance avg speed (km/h)', (r) => E(r).endurance.avg_kmh, 1, null],
    ['Endurance fuel (l)', (r) => E(r).endurance.fuel_l, 2, true],
    ['Top speed (km/h)', (r) => r.top_speed_kmh, 1, null], ['Peak engine power (kW)', (r) => r.power_kw, 1, null],
    ['Total points', (r) => r.total_points, 1, false],
  ];
  return R.map(([lab, f, dp, lower]) => [lab, f(a), f(b), dp, lower]);
}
function drawMap() {
  if (!last) return;
  const r = last[mapCfg.toLowerCase()], v = r.channels.speed, all = [...last.a.channels.speed, ...last.b.channels.speed];
  const lo = Math.min(...all), hi = Math.max(...all);
  drawTrack($('map'), r.track.x, r.track.y, v.map((s) => (s - lo) / (hi - lo || 1)));
  $('mlo').textContent = lo.toFixed(0); $('mhi').textContent = hi.toFixed(0);
}
$('mapSeg').addEventListener('click', (e) => {
  const b = e.target.closest('button'); if (!b) return;
  mapCfg = b.dataset.v; $('mapSeg').querySelectorAll('button').forEach((x) => x.classList.toggle('on', x === b)); drawMap();
});

// ---------- Channels ----------
if (HAS_CHART) Object.assign(Chart.defaults, { color: '#8f9aa8', borderColor: '#262d37', animation: false, maintainAspectRatio: false });
const charts = {};
function lineChart(id, datasets, xlab, ylab, extra = {}) {
  if (!HAS_CHART) { $(id).parentElement.innerHTML = '<p class="mut">Chart.js did not load (check network).</p>'; return; }
  if (charts[id]) charts[id].destroy();
  charts[id] = new Chart($(id), {
    type: 'line',
    data: { datasets },
    options: {
      parsing: false, normalized: true, interaction: { mode: 'nearest', axis: 'x', intersect: false },
      elements: { point: { radius: 0 }, line: { borderWidth: 1.6 } },
      plugins: { legend: { labels: { boxWidth: 10 } }, tooltip: { callbacks: { title: (it) => `${xlab} ${it[0].parsed.x.toFixed(1)}` } } },
      scales: { x: { type: 'linear', title: { display: true, text: xlab } }, y: { title: { display: true, text: ylab } } },
      ...extra,
    },
  });
}
const xy = (xs, ys) => xs.map((x, i) => ({ x, y: ys[i] }));
function buildChannelSelects() {
  const opts = (sel) => '<option value="">(none)</option>' + CHANNELS.map((c) => `<option value="${c.key}"${c.key === sel ? ' selected' : ''}>${esc(c.label)} (${esc(c.unit)})</option>`).join('');
  $('chSel').innerHTML = ['speed', 'long_g', 'gear'].map((s, i) => `<label>Channel ${i + 1}<select data-i="${i}">${opts(s)}</select></label>`).join('');
  $('chSel').addEventListener('change', drawChannels);
}
function drawChannels() {
  if (!last || $('t_channels').hidden) return;
  const keys = [...$('chSel').querySelectorAll('select')].map((s) => s.value).filter(Boolean);
  $('chCharts').innerHTML = keys.map((k, i) => `<div class="cw"><canvas id="ch_${i}"></canvas></div>`).join('');
  Object.keys(charts).filter((k) => k.startsWith('ch_')).forEach((k) => { charts[k].destroy(); delete charts[k]; });
  keys.forEach((k, i) => {
    const c = CHANNELS.find((x) => x.key === k), step = k === 'gear' ? { stepped: true } : {};
    lineChart('ch_' + i, ['a', 'b'].map((cfg) => ({
      label: `${cfg.toUpperCase()} ${c.label}`, borderColor: COL[cfg.toUpperCase()], ...step,
      data: xy(last[cfg].channels.distance, last[cfg].channels[k]),
    })), 'Distance (m)', `${c.label} (${c.unit})`);
  });
  const d = last.delta;
  lineChart('deltaChart', [{
    label: 'B minus A (s)', data: xy(d.distance, d.delta), borderColor: '#8f9aa8',
    segment: { borderColor: (ctx) => (ctx.p1.parsed.y > ctx.p0.parsed.y ? '#ff5c5c' : '#3ddc84') },
  }], 'Distance (m)', 'Delta time (s)');
}

// ---------- Tabs ----------
$('tabs').addEventListener('click', (e) => {
  const b = e.target.closest('button'); if (!b) return;
  $('tabs').querySelectorAll('button').forEach((x) => x.classList.toggle('on', x === b));
  document.querySelectorAll('.tab').forEach((s) => { s.hidden = s.id !== 't_' + b.dataset.t; });
  if (b.dataset.t === 'overview') drawMap();
  if (b.dataset.t === 'channels') drawChannels();
  if (b.dataset.t === 'track') previewTrack();
  if (b.dataset.t === 'sweep' && sweepRes) drawSweep();
});
addEventListener('resize', () => { drawMap(); if (!$('t_track').hidden) previewTrack(); if (sweepRes && !$('t_sweep').hidden) drawSweep(); });

// ---------- Sweep ----------
function buildSweepForm() {
  const num = PARAMS.filter((p) => p.type === 'number');
  const opts = (none) => (none ? '<option value="">(none)</option>' : '') + num.map((p) => `<option value="${p.key}">${esc(p.group)}: ${esc(p.label)}</option>`).join('');
  $('sp1').innerHTML = opts(false); $('sp2').innerHTML = opts(true);
  $('sp1').value = 'cla';
  const fill = (i) => {
    const p = P($('sp' + i).value);
    $('sf' + i).value = p ? p.typical_min : ''; $('st' + i).value = p ? p.typical_max : '';
    ['sf', 'st', 'sn'].forEach((f) => { $(f + i).disabled = !p; });
  };
  $('sp1').onchange = () => fill(1); $('sp2').onchange = () => fill(2); fill(1); fill(2);
}
const linspace = (a, b, n) => Array.from({ length: n }, (_, i) => +(a + ((b - a) * i) / (n - 1)).toPrecision(6));
$('sRun').onclick = async () => {
  const sweeps = [1, 2].filter((i) => $('sp' + i).value).map((i) => ({
    key: $('sp' + i).value, values: linspace(+$('sf' + i).value, +$('st' + i).value, Math.max(2, Math.round(+$('sn' + i).value))),
  }));
  if (sweeps.length === 2 && sweeps[0].key === sweeps[1].key) { $('sInfo').textContent = 'Pick two different parameters.'; return; }
  const n = sweeps.reduce((m, s) => m * s.values.length, 1);
  if (n > 400) { $('sInfo').textContent = `${n} combinations: reduce steps (max 400).`; return; }
  $('sRun').disabled = true; $('sApply').disabled = true;
  const t0 = performance.now();
  onProgress = (i, n) => { $('sbar').style.width = (100 * i) / n + '%'; $('sInfo').textContent = `Running ${i} of ${n}...`; };
  try {
    sweepRes = await call('sweep', { params: S.A, sweeps, ...trackArgs });
    sweepRes.sweeps = sweeps;
    $('sInfo').textContent = `${n} runs in ${((performance.now() - t0) / 1000).toFixed(1)} s.`;
    drawSweep();
  } catch (err) { $('sInfo').textContent = 'Sweep error: ' + err.message; }
  $('sRun').disabled = false; onProgress = null;
};
$('smet').onchange = () => sweepRes && drawSweep();
function sweepBest() {
  const m = $('smet').value, mi = sweepRes.keys.length + sweepRes.metrics.indexOf(m), lower = m !== 'total_points';
  let best = null;
  sweepRes.rows.forEach((r) => { if (r[mi] !== null && (!best || (lower ? r[mi] < best[mi] : r[mi] > best[mi]))) best = r; });
  return [mi, best];
}
function drawSweep() {
  const [mi, best] = sweepBest(), ks = sweepRes.keys, met = $('smet').selectedOptions[0].text;
  const curv = ks.map((k) => S.A[k]);
  $('sApply').disabled = !best;
  if (best) $('sInfo').textContent = `Best ${met}: ${best[mi].toFixed(3)} at ` + ks.map((k, i) => `${P(k).label} = ${best[i]} ${P(k).unit}`).join(', ') + '.';
  $('sLineW').hidden = ks.length === 2; $('sHeat').hidden = ks.length === 1;
  if (ks.length === 1) {
    const p = P(ks[0]), ys = sweepRes.rows.map((r) => r[mi]).filter((v) => v !== null);
    lineChart('sLine', [
      { label: met, data: sweepRes.rows.filter((r) => r[mi] !== null).map((r) => ({ x: r[0], y: r[mi] })), borderColor: COL.A, pointRadius: 3 },
      { label: 'Current A value', data: [{ x: curv[0], y: Math.min(...ys) }, { x: curv[0], y: Math.max(...ys) }], borderColor: '#ffcc4d', borderDash: [5, 4] },
    ], `${p.label} (${p.unit})`, met);
    return;
  }
  // heatmap: rows = values of param 2, cols = param 1
  const [v1, v2] = sweepRes.sweeps.map((s) => s.values), vals = sweepRes.rows.map((r) => r[mi]).filter((v) => v !== null);
  const lo = Math.min(...vals), hi = Math.max(...vals), lower = $('smet').value !== 'total_points';
  const [x, W] = setupCanvas($('sHeat'), 360), H = 360, L = 70, B = 40, T = 10, R = 10;
  const cw = (W - L - R) / v1.length, ch = (H - T - B) / v2.length;
  x.font = '11px JetBrains Mono,monospace'; x.textAlign = 'center';
  sweepRes.rows.forEach((r) => {
    const i = v1.indexOf(r[0]), j = v2.indexOf(r[1]), cx = L + i * cw, cy = H - B - (j + 1) * ch;
    const t = r[mi] === null ? null : (r[mi] - lo) / (hi - lo || 1), u = lower ? 1 - t : t; // bright = better
    x.fillStyle = t === null ? '#333' : ramp(u); x.fillRect(cx + 1, cy + 1, cw - 2, ch - 2);
    if (cw > 44 && ch > 16 && t !== null) { x.fillStyle = u > 0.6 ? '#111' : '#eee'; x.fillText(r[mi].toFixed(2), cx + cw / 2, cy + ch / 2 + 4); }
    if (r === best) { x.strokeStyle = '#3ddc84'; x.lineWidth = 3; x.strokeRect(cx + 2, cy + 2, cw - 4, ch - 4); }
  });
  x.fillStyle = '#8f9aa8';
  v1.forEach((v, i) => x.fillText(+v.toPrecision(4), L + (i + 0.5) * cw, H - B + 14));
  x.textAlign = 'right'; v2.forEach((v, j) => x.fillText(+v.toPrecision(4), L - 6, H - B - (j + 0.5) * ch + 4));
  x.textAlign = 'center'; x.fillText(`${P(ks[0]).label} (${P(ks[0]).unit})`, L + (W - L - R) / 2, H - 6);
  x.save(); x.translate(12, (H - B) / 2); x.rotate(-Math.PI / 2); x.fillText(P(ks[1]).label, 0, 0); x.restore();
  // current A value crosshair (linear position between grid centres)
  const pos = (v, arr, n, size) => (arr.length > 1 ? ((v - arr[0]) / (arr[arr.length - 1] - arr[0])) * (n - 1) + 0.5 : 0.5) * size;
  const px = L + pos(curv[0], v1, v1.length, cw), py = H - B - pos(curv[1], v2, v2.length, ch);
  x.strokeStyle = '#ffcc4d'; x.setLineDash([5, 4]); x.lineWidth = 1.5;
  x.beginPath(); x.moveTo(px, T); x.lineTo(px, H - B); x.moveTo(L, py); x.lineTo(W - R, py); x.stroke(); x.setLineDash([]);
}
$('sApply').onclick = () => {
  const [, best] = sweepBest(); if (!best) return;
  sweepRes.keys.forEach((k, i) => { S.A[k] = best[i]; });
  cur = 'A'; fillForm(); schedule(); drawSweep();
};

// ---------- Track ----------
async function previewTrack() {
  try {
    const t = await call('track', trackArgs), kmax = Math.max(...t.k.map(Math.abs)) || 1;
    $('trInfo').textContent = `${t.name}: ${t.length.toFixed(0)} m, ${t.closed ? 'closed' : 'open'}, ${t.n} points, min radius ${t.min_radius.toFixed(1)} m` + (t.min_radius < 4.5 ? ' (tighter than FS hairpins: check units or smoothing)' : '');
    drawTrack($('trMap'), t.x, t.y, t.k.map((k) => Math.abs(k) / kmax));
    $('trK').textContent = `radius ${(1 / kmax).toFixed(1)} m`;
  } catch (err) { $('trInfo').textContent = 'Track error: ' + err.message; }
}
function setTrack(args) { trackArgs = args; $('trSel').value = args.name || ''; previewTrack(); schedule(); }
$('trSel').onchange = (e) => setTrack({ name: e.target.value });
$('trFile').onchange = async (e) => { const f = e.target.files[0]; if (f) { $('trText').value = await f.text(); setTrack({ csv: $('trText').value }); } };
$('trUse').onclick = () => { if ($('trText').value.trim()) setTrack({ csv: $('trText').value }); };

// ---------- Export ----------
function summaryCsv() {
  const L = [['output', 'A', 'B', 'B_minus_A'].join(',')];
  rows().forEach(([lab, a, b]) => L.push([`"${lab}"`, a, b, +(b - a).toFixed(6)].join(',')));
  L.push('', 'parameter,A,B');
  PARAMS.forEach((p) => L.push([p.key, `"${S.A[p.key]}"`, `"${S.B[p.key]}"`].join(',')));
  return L.join('\n');
}
async function copyText(t) {
  try { await navigator.clipboard.writeText(t); return true; } catch (e) {
    const ta = document.createElement('textarea'); ta.value = t; document.body.appendChild(ta); ta.select();
    const ok = document.execCommand('copy'); ta.remove(); return ok;
  }
}
$('copyCsv').onclick = async () => {
  if (!last) return;
  const ok = await copyText(summaryCsv());
  $('copyCsv').textContent = ok ? 'Copied' : 'Copy failed'; setTimeout(() => { $('copyCsv').textContent = 'Copy CSV'; }, 1500);
};
$('dlCsv').onclick = () => {
  if (!last) return;
  const keys = CHANNELS.map((c) => c.key), a = last.a.channels, b = last.b.channels;
  const head = ['distance_m', ...keys.map((k) => 'A_' + k), ...keys.map((k) => 'B_' + k), 'delta_B_minus_A_s'];
  const lines = a.distance.map((d, i) => [d, ...keys.map((k) => a[k][i]), ...keys.map((k) => (b[k] || [])[i] ?? ''), last.delta.delta[i]].join(','));
  const url = URL.createObjectURL(new Blob([head.join(',') + '\n' + lines.join('\n')], { type: 'text/csv' }));
  Object.assign(document.createElement('a'), { href: url, download: 'qsls_channels.csv' }).click();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
};

// ---------- Start ----------
(async () => {
  try {
    const s = await call('init');
    PARAMS = s.params; CHANNELS = s.channels;
    PARAMS.forEach((p) => { DEF[p.key] = p.default; });
    S = { A: { ...DEF }, B: { ...DEF } };
    buildForm(); fillForm(); buildChannelSelects(); buildSweepForm();
    await runSim();
    $('loader').classList.add('done');
  } catch (err) {
    $('lmsg').textContent = 'Could not start the simulator: ' + err.message;
  }
})();
