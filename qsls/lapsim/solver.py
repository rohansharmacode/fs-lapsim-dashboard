"""Quasi-steady-state solver: corner speed limit, forward (accel) and backward (braking) passes."""
import numpy as np
from .vehicle import G, LHV, FUEL_RHO


def solve(car, trk, v_start=None):
    """Speed profile on a track. Closed tracks use a rolling start; open tracks start at v_start (default 0)."""
    k, ds = trk['k'], trk['ds']
    vlat = car.corner_speed(k)
    if trk['closed']:  # start the passes at the slowest corner so the lap joins up
        n = len(k) - 1
        i0 = int(np.argmin(vlat[:n]))
        order = np.r_[np.roll(np.arange(n), -i0), i0]
    else:
        order = np.arange(len(k))
    kk, vmax = k[order], vlat[order]
    v = vmax.copy()
    if not trk['closed']:
        v[0] = 0.0 if v_start is None else min(v_start, v[0])
    for i in range(len(v) - 1):
        a = car.accel(v[i], v[i] * v[i] * kk[i])
        v[i + 1] = min(v[i + 1], max(v[i] * v[i] + 2 * a * ds, 0.0) ** 0.5)
    for i in range(len(v) - 2, -1, -1):
        d = car.decel(v[i + 1], v[i + 1] * v[i + 1] * kk[i + 1])
        v[i] = min(v[i], (v[i + 1] * v[i + 1] + 2 * d * ds) ** 0.5)
    if trk['closed']:
        out = np.empty_like(v)
        out[order[:-1]] = v[:-1]
        out[-1] = out[0]
        v = out
    return channels(car, trk, v)


def channels(car, trk, v):
    """All output channels from a speed profile (SI internally, dashboard units out)."""
    p, ds, k = car.p, trk['ds'], trk['k']
    dt = 2 * ds / np.maximum(v[:-1] + v[1:], 1e-3)
    t = np.r_[0, np.cumsum(dt)]
    ax = np.r_[(v[1:] ** 2 - v[:-1] ** 2) / (2 * ds), 0.0]
    ay = v * v * k
    fl, fr, rl, rr = car.loads(v, ax, ay)
    f_req = car.m * ax + car.drag(v) + car.rolling(v)
    f_avail = np.interp(v, car.vg, car.Fd)
    throttle = np.clip(f_req / np.maximum(f_avail, 1.0), 0, 1)
    brake = np.clip(-f_req / (p['brake_max_g'] * car.W), 0, 1)
    gear = np.interp(v, car.vg, car.gear, right=len(car.ratios)).round().astype(int)
    rpm = car.rpm(v, gear - 1)
    # fuel: positive wheel power / drivetrain eff / engine eff / LHV, per segment
    p_eng = np.maximum(f_req, 0) * v / p['eta_dt']
    fuel_kg = float(np.sum(0.5 * (p_eng[:-1] + p_eng[1:]) * dt) / (p['eta_engine'] * LHV))
    return {
        'distance': trk['s'], 'time': t, 'speed': v * 3.6, 'long_g': ax / G, 'lat_g': ay / G,
        'gear': gear, 'rpm': rpm, 'throttle': throttle * 100, 'brake': brake * 100,
        'fz_fl': fl, 'fz_fr': fr, 'fz_rl': rl, 'fz_rr': rr,
        'downforce': car.downforce(v), 'drag': car.drag(v),
        'lap_time': float(t[-1]), 'fuel_l': fuel_kg / FUEL_RHO,
    }
