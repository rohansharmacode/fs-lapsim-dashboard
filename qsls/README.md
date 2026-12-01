# QSLS: FS quasi-steady-state lap sim (ICE)

A Formula Student lap-time simulation in pure Python and numpy, with a browser dashboard that runs the same Python through Pyodide. No server: GitHub Pages serves the files, the browser runs the physics in a Web Worker.

Live: https://rohansharmacode.github.io/fs-lapsim-dashboard/qsls/

## What it does

- Events: acceleration (75 m, standing start), skidpad (steady state, mean of left and right), endurance (one flying lap, scaled to the event distance).
- FS points: FS Rules 2026 v1.0, D9.1 unified formula, `SCORE = (Pmax - Pmin) * ((Tmax - Tteam) / (Tmax - Tmin))^2 + Pmin`, with Tmax and Pmin from Table 11 (accel 1.7 Tmin, skidpad 1.35 Tmin, endurance 1.5 Tmin) and Pmax from Table 3 (50, 50, 250). Tmin values are inputs. Endurance Tmin comes from a reference average speed, so it scales with the track.
- Dashboard: config A and B, presets, Overview (KPIs, speed map), Channels (any channel vs distance, delta time B minus A), Sweep (1 or 2 params, line chart or heatmap, apply best to A), Track (built-in or CSV upload).

## Model

- Track: x,y[,width] in metres, resampled to 1 m. Heading and curvature by central differences, curvature smoothed with a 5 m moving average. A track is closed if its ends are within 5 m.
- Tyres: per wheel, `mu = mu0 * (1 - k * (Fz - Fz0) / Fz0)`, separate lateral and longitudinal mu0. Friction ellipse per axle.
- Wheel loads: static split, aero downforce split by aero balance, longitudinal transfer `m * ax * h / L`, lateral transfer per axle: elastic part by roll stiffness distribution about the roll axis, geometric part through the roll centre heights.
- Aero: downforce and drag scale with v squared. Rolling drag `crr * (weight + downforce)`.
- Powertrain: torque table, power capped by choked flow through the restrictor, gearbox, primary and final drive, drivetrain efficiency, best gear at each speed. Clutch slip at launch holds peak torque rpm. Shift time (zero drive) only in the accel event. Fuel from wheel energy, drivetrain and brake thermal efficiency.
- Limits: rear-wheel drive, traction limited by the rear axle. Braking with fixed bias, limited by the first axle to saturate and by a brake system limit in g.
- Solver: steady-state corner speed at each point (bisection, needs front and rear axle balance, rear also supplies thrust against drag), forward pass with power and traction limits, backward pass with braking limits, minimum of the two. Closed laps start at the slowest corner so the lap joins up.

## Limits (read before using results)

- Point-mass dynamics with quasi-static load transfer. No yaw, no transient, no tyre slip angles, no suspension kinematics, no camber or temperature effects.
- Tyre model is a linear load-sensitivity friction model, not a Pacejka fit. Fit `mu0`, `Fz0`, `k` to TTC data for your tyre.
- No engine braking, no throttle lift, no driver model. The driver is perfect and on the limit everywhere.
- Endurance ignores the standing start, the driver change and tyre or fuel mass changes.
- Accel uses a time-step integration (4 ms). Timing starts at standstill on the line.
- Default values are typical, not Imperial car data. Validate against logged data before design decisions.

## Run tests

```
cd qsls
python -m pytest -q tests
```

Needs only numpy and pytest.

## Run locally

```
cd fs-lapsim-dashboard
python -m http.server 8000
```

Open http://localhost:8000/qsls/. First load downloads Pyodide and numpy from cdn.jsdelivr.net (about 5 to 15 s). Chart.js comes from cdnjs.cloudflare.com.

From Python:

```
from lapsim import api
r = api.run({'cla': 3.5})
print(r['events'], r['total_points'])
```

## Files

- `lapsim/schema.py` parameters (with groups, ranges, help) and output channels. The dashboard builds its form from this.
- `lapsim/track.py`, `vehicle.py`, `solver.py`, `events.py`, `points.py` the model.
- `lapsim/api.py` the interface: `run`, `sweep`, `compare`, `track_info`.
- `worker.js` loads Pyodide, copies `lapsim/*.py` into it and answers `init`, `run`, `sweep`, `track`.
- `tracks/sample_endurance.csv` the built-in sample lap as an example CSV.

## INTEGRATION with the team QSLS

The dashboard only talks to `lapsim/api.py`. To use the team code (`mainoptimisedmanual.py`, `sweep.py`):

1. Copy the team modules into `lapsim/` and add their file names to `FILES` in `worker.js`. They must import only numpy (or a package that Pyodide ships; add it to `loadPackage`).
2. Map their parameters into `schema.py`: one `PARAMS` row per input, with the same `key` their code reads. The form, presets, sweep lists and CSV export follow automatically.
3. Replace the body of `api.run()` with a call into the team QSLS. Keep the returned dict shape: `events.{accel,skidpad,endurance}.{time,points,...}`, `total_points`, `max_points`, `top_speed_kmh`, `power_kw`, `track`, `channels` (arrays vs `distance`, keys from `schema.CHANNELS`), `accel_channels`, `skidpad_loads`.
4. Keep `api.sweep()` and `api.compare()` as they are; they call `run()`.
5. Run `pytest` and compare a few runs against the team code before switching the live page.
