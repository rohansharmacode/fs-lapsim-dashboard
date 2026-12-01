"""Public interface used by the dashboard (via Pyodide) and by scripts.

INTEGRATION: replace the body of run() with a call into the team QSLS; keep the returned dict shape.
All returned values are JSON-ready (lists and floats). Channel keys follow schema.CHANNELS.
"""
import itertools
import numpy as np
from . import schema, track as tr, events, points
from .vehicle import Car

MAX_COMBOS = 400


def _clean(x):
    """numpy to JSON-ready lists, finite numbers only."""
    if isinstance(x, dict):
        return {k: _clean(v) for k, v in x.items()}
    if isinstance(x, (bool, np.bool_)):
        return bool(x)
    if isinstance(x, (list, tuple, np.ndarray)):
        return np.round(np.nan_to_num(np.asarray(x, float), posinf=0, neginf=0), 4).tolist()
    if isinstance(x, (float, np.floating, int, np.integer)):
        return round(float(np.nan_to_num(x)), 5)
    return x


def get_track(track_csv=None, track_name='endurance'):
    if track_csv:
        x, y, w = tr.parse_csv(track_csv)
        return tr.build(x, y, w, name='custom CSV')
    return tr.builtin(track_name)


def track_info(track_csv=None, track_name='endurance'):
    t = get_track(track_csv, track_name)
    kmax = float(np.abs(t['k']).max())
    return _clean({'name': t['name'], 'length': t['length'], 'closed': t['closed'], 'n': len(t['s']),
                   'min_radius': 1 / kmax if kmax > 0 else 0, 'x': t['x'], 'y': t['y'], 's': t['s'], 'k': t['k']})


def run(params, track_csv=None, track_name='endurance'):
    """Run accel, skidpad and endurance for one configuration."""
    p = schema.with_defaults(params)
    car = Car(p)
    trk = get_track(track_csv, track_name)
    acc, skid, end = events.accel(car), events.skidpad(car), events.endurance(car, trk)
    tmin_end = end['laps'] * trk['length'] / (p['vref_end'] / 3.6)
    ev = {
        'accel': {'time': acc['time'], 'points': points.score('accel', acc['time'], p['tmin_accel']),
                  'v_end_kmh': acc['v_end_kmh']},
        'skidpad': {'time': skid['time'], 'points': points.score('skidpad', skid['time'], p['tmin_skidpad']),
                    'speed_kmh': skid['speed_kmh'], 'lat_g': skid['lat_g']},
        'endurance': {'time': end['time'], 'points': points.score('endurance', end['total_time'], tmin_end),
                      'total_time': end['total_time'], 'laps': end['laps'], 'avg_kmh': end['avg_kmh'],
                      'fuel_l': end['fuel_l']},
    }
    ch = end['channels']
    return _clean({
        'events': ev,
        'total_points': sum(e['points'] for e in ev.values()),
        'max_points': points.MAX_POINTS,
        'top_speed_kmh': car.v_top * 3.6,
        'power_kw': float(np.max(car.Fd * car.vg)) / p['eta_dt'] / 1000,
        'track': {'name': trk['name'], 'length': trk['length'], 'closed': trk['closed'], 'x': trk['x'], 'y': trk['y']},
        'channels': {k: v for k, v in ch.items() if k not in ('lap_time', 'fuel_l')},
        'accel_channels': acc['channels'],
        'skidpad_loads': skid['loads'],
    })


METRICS = {
    'endurance': lambda r: r['events']['endurance']['time'],
    'accel': lambda r: r['events']['accel']['time'],
    'skidpad': lambda r: r['events']['skidpad']['time'],
    'total_points': lambda r: r['total_points'],
}


def sweep(params, sweeps, track_csv=None, track_name='endurance', progress=None):
    """Run every combination of 1 or 2 swept params. sweeps: [{'key': k, 'values': [...]}, ...]."""
    if not 1 <= len(sweeps) <= 2:
        raise ValueError('Sweep 1 or 2 parameters')
    combos = list(itertools.product(*[s['values'] for s in sweeps]))
    if len(combos) > MAX_COMBOS:
        raise ValueError('Too many combinations (%d > %d)' % (len(combos), MAX_COMBOS))
    rows = []
    for i, combo in enumerate(combos):
        p = dict(params, **{s['key']: v for s, v in zip(sweeps, combo)})
        try:
            r = run(p, track_csv, track_name)
            rows.append(list(combo) + [f(r) for f in METRICS.values()])
        except (ValueError, ZeroDivisionError):
            rows.append(list(combo) + [None] * len(METRICS))
        if progress:
            progress(i + 1, len(combos))
    return {'keys': [s['key'] for s in sweeps], 'metrics': list(METRICS), 'rows': rows}


def compare(a, b):
    """Time delta B minus A vs A's distance (positive = B slower). Takes two run() results."""
    ca, cb = a['channels'], b['channels']
    da, db = np.asarray(ca['distance']), np.asarray(cb['distance'])
    tb = np.interp(da / da[-1], db / db[-1], cb['time'])
    return _clean({'distance': da, 'delta': tb - np.asarray(ca['time'])})
