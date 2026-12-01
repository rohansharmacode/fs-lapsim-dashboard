"""FS dynamic events: acceleration, skidpad, endurance."""
import numpy as np
from .vehicle import G
from .solver import solve
from .track import SKIDPAD_R

ACCEL_LENGTH = 75.0


def accel(car, dt=0.004):
    """Standing start over 75 m, time-domain, with zero drive force during each upshift."""
    t = x = v = 0.0
    gear, shift_end = 0, -1.0
    rows, n = [], car.Fg.shape[1]
    while x < ACCEL_LENGTH:
        if t > 60:
            raise ValueError('Car cannot complete 75 m acceleration')
        i = min(int(v * 10), n - 2)  # per-gear force, interpolated on the 0.1 m/s grid
        f = car.Fg[:, i] + (car.Fg[:, i + 1] - car.Fg[:, i]) * (v * 10 - i)
        best = int(f.argmax())
        if best > gear and t >= shift_end:
            gear, shift_end = best, t + car.p['shift_time']
        force = 0.0 if t < shift_end else float(f[gear])
        a = car.accel(v, 0.0, force)
        rows.append((x, t, v, a, gear + 1))
        v_new = max(v + a * dt, 0.0)
        x += 0.5 * (v + v_new) * dt
        v, t = v_new, t + dt
    # interpolate the exact crossing of the 75 m line
    x0, t0 = rows[-1][0], rows[-1][1]
    t_fin = t0 + (ACCEL_LENGTH - x0) / max(x - x0, 1e-9) * dt
    r = np.array(rows[::5] + [rows[-1]])
    rpm = np.array([car.rpm(vv, int(g) - 1) for vv, g in zip(r[:, 2], r[:, 4])])
    return {'time': t_fin, 'v_end_kmh': v * 3.6,
            'channels': {'distance': r[:, 0], 'time': r[:, 1], 'speed': r[:, 2] * 3.6,
                         'long_g': r[:, 3] / G, 'gear': r[:, 4], 'rpm': rpm}}


def skidpad(car):
    """Steady state on the skidpad radius; timed lap = one circle, mean of right and left."""
    times = []
    for k in (1 / SKIDPAD_R, -1 / SKIDPAD_R):
        v = float(car.corner_speed(k)[0])
        if v <= 0:
            raise ValueError('No drive force: car cannot run skidpad')
        times.append(2 * np.pi * SKIDPAD_R / v)
    v = 2 * np.pi * SKIDPAD_R / np.mean(times)
    fl, fr, rl, rr = car.loads(v, 0.0, v * v / SKIDPAD_R)
    return {'time': float(np.mean(times)), 'speed_kmh': v * 3.6, 'lat_g': v * v / SKIDPAD_R / G,
            'loads': {'fz_fl': fl, 'fz_fr': fr, 'fz_rl': rl, 'fz_rr': rr}}


def endurance(car, trk):
    """One flying lap (rolling start), scaled to the event distance."""
    ch = solve(car, trk)
    laps = max(1, int(round(car.p['end_dist'] * 1000 / trk['length'])))
    lap = ch['lap_time']
    return {'time': lap, 'laps': laps, 'total_time': lap * laps, 'avg_kmh': trk['length'] / lap * 3.6,
            'fuel_l': ch['fuel_l'] * laps, 'channels': ch}
