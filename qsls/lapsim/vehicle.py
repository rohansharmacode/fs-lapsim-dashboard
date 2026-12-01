"""Vehicle model: tyres, aero, wheel loads, ICE powertrain, traction and braking limits.

Methods use plain arithmetic so they accept floats (fast in the sequential solver loop) or numpy arrays.
Sign convention: ay > 0 is a left turn, so the right wheels are on the outside.
"""
import numpy as np

G = 9.81
LHV = 44.0e6        # gasoline lower heating value, J/kg
FUEL_RHO = 0.745    # kg/l


def _pos(x):
    return x * (x > 0)


def _min(a, b):
    return 0.5 * (a + b - abs(a - b))


def parse_pairs(text):
    try:
        pairs = sorted(tuple(float(v) for v in item.split(':')) for item in text.replace(';', ',').split(',') if item.strip())
    except ValueError:
        pairs = []
    if len(pairs) < 2 or any(len(p) != 2 for p in pairs):
        raise ValueError('Torque curve needs at least 2 rpm:Nm pairs, e.g. 5000:45, 9000:55')
    return np.array(pairs).T


def parse_list(text):
    try:
        vals = [float(v) for v in text.replace(';', ',').split(',') if v.strip()]
    except ValueError:
        vals = []
    if not vals or min(vals) <= 0:
        raise ValueError('Gear ratios must be a list of positive numbers')
    return np.array(vals)


def restrictor_power(p):
    """Max engine power from choked air flow through the restrictor (ideal nozzle, 1 atm, 20 C)."""
    area = np.pi * (p['restrictor'] / 2000) ** 2
    mdot = area * 101325 * np.sqrt(1.4 / (287 * 293)) * (2 / 2.4) ** 3
    return mdot / p['afr'] * LHV * p['eta_engine']


class Car:
    def __init__(self, p):
        self.p = p
        m, wd, h, L = p['mass'], p['wd_rear'], p['cg_h'], p['wheelbase']
        self.m, self.W = m, m * G
        self.Wf, self.Wr = self.W * (1 - wd), self.W * wd
        self.kx = m * h / L                       # long. transfer to rear per unit ax
        hrc = p['rc_f'] + (p['rc_r'] - p['rc_f']) * wd
        self.kyf = m * ((h - hrc) * p['roll_f'] + (1 - wd) * p['rc_f']) / p['track_f']
        self.kyr = m * ((h - hrc) * (1 - p['roll_f']) + wd * p['rc_r']) / p['track_r']
        self.cz, self.cx = 0.5 * p['rho'] * p['cla'], 0.5 * p['rho'] * p['cda']
        self.bal = p['aero_bal']
        self._powertrain()

    def _powertrain(self):
        p = self.p
        self.erpm, self.etq = parse_pairs(p['torque_table'])
        self.ratios = p['primary'] * parse_list(p['gears']) * p['final']
        self.p_cap = restrictor_power(p)
        self.rpm_launch = self.erpm[np.argmax(self.etq)]   # clutch slip holds peak torque rpm at launch
        self.v_rev = p['rev_limit'] / self.ratios[-1] * np.pi / 30 * p['r_tyre']
        self.vg = np.arange(0, self.v_rev + 0.1, 0.1)
        self.Fg = np.array([self.gear_force(self.vg, i) for i in range(len(self.ratios))])
        self.Fd = self.Fg.max(axis=0)
        self.gear = self.Fg.argmax(axis=0) + 1
        resist = self.drag(self.vg) + self.rolling(self.vg)
        ok = np.nonzero(self.Fd > resist)[0]
        self.v_top = float(self.vg[ok[-1]]) if len(ok) else 0.0

    def rpm(self, v, gear):
        return v / self.p['r_tyre'] * self.ratios[gear] * 30 / np.pi

    def gear_force(self, v, gear):
        rpm = self.rpm(v, gear)
        rpm_eng = np.maximum(rpm, self.rpm_launch) if gear == 0 else np.maximum(rpm, self.erpm[0])
        tq = np.interp(rpm_eng, self.erpm, self.etq)
        tq = np.minimum(tq, self.p_cap / (rpm_eng * np.pi / 30))
        f = tq * self.ratios[gear] * self.p['eta_dt'] / self.p['r_tyre']
        return np.where(rpm <= self.p['rev_limit'], f, 0.0)

    def drive_force(self, v):
        i = int(v * 10)
        return float(self.Fd[i]) if i < len(self.Fd) else 0.0

    def downforce(self, v):
        return self.cz * v * v

    def drag(self, v):
        return self.cx * v * v

    def rolling(self, v):
        return self.p['crr'] * (self.W + self.cz * v * v)

    def loads(self, v, ax, ay):
        """Wheel loads FL, FR, RL, RR in N."""
        dn = self.cz * v * v
        dx = self.kx * ax
        ff = 0.5 * (self.Wf + dn * self.bal - dx)
        fr = 0.5 * (self.Wr + dn * (1 - self.bal) + dx)
        yf, yr = self.kyf * ay, self.kyr * ay
        return _pos(ff - yf), _pos(ff + yf), _pos(fr - yr), _pos(fr + yr)

    def grip(self, fz, mu0):
        """Peak tyre force with linear load sensitivity of the friction coefficient."""
        k, f0 = self.p['load_sens'], self.p['fz0']
        return fz * mu0 * _pos(1 - k * (fz - f0) / f0)

    def axle_state(self, v, ax, ay):
        """Lateral usage of each axle and the longitudinal force left on each axle (friction ellipse)."""
        fl, fr, rl, rr = self.loads(v, ax, ay)
        p = self.p
        fy_req = abs(self.m * ay)
        uf = fy_req * (1 - p['wd_rear']) / (self.grip(fl, p['mu_y']) + self.grip(fr, p['mu_y']) + 1e-9)
        ur = fy_req * p['wd_rear'] / (self.grip(rl, p['mu_y']) + self.grip(rr, p['mu_y']) + 1e-9)
        fxf = self.grip(fl, p['mu_x']) + self.grip(fr, p['mu_x'])
        fxr = self.grip(rl, p['mu_x']) + self.grip(rr, p['mu_x'])
        return uf, ur, fxf * _pos(1 - uf * uf) ** 0.5, fxr * _pos(1 - ur * ur) ** 0.5

    def lateral_margin(self, v, k):
        """> 0 when steady cornering at speed v on curvature k is possible (rear also supplies thrust)."""
        ay = v * v * k
        uf, ur, _, _ = self.axle_state(v, 0.0, ay)
        fl, fr, rl, rr = self.loads(v, 0.0, ay)
        fxr = self.grip(rl, self.p['mu_x']) + self.grip(rr, self.p['mu_x']) + 1e-9
        ux = (self.drag(v) + self.rolling(v)) / fxr
        return 1 - np.maximum(uf, (ur * ur + ux * ux) ** 0.5)

    def corner_speed(self, k, iters=30):
        """Max steady-state speed for each curvature, by bisection (vectorised)."""
        k = np.atleast_1d(np.asarray(k, float))
        lo, hi = np.zeros_like(k), np.full_like(k, self.v_top)
        ok = self.lateral_margin(hi, k) >= 0
        for _ in range(iters):
            mid = 0.5 * (lo + hi)
            good = self.lateral_margin(mid, k) >= 0
            lo, hi = np.where(good, mid, lo), np.where(good, hi, mid)
        return np.where(ok, self.v_top, lo)

    def accel(self, v, ay, force=None):
        """Max forward acceleration: engine force limited by rear traction (RWD), minus drag and rolling."""
        f_eng = self.drive_force(v) if force is None else force
        ax = 0.0
        for _ in range(2):
            fxr = self.axle_state(v, ax, ay)[3]
            ax = (_min(f_eng, fxr) - self.drag(v) - self.rolling(v)) / self.m
        return ax

    def decel(self, v, ay):
        """Max deceleration (positive number): brake force limited by bias and per-axle grip."""
        p, d = self.p, 1.0 * G
        for _ in range(2):
            _, _, fxf, fxr = self.axle_state(v, -d, ay)
            fb = _min(_min(fxf / p['brake_bias'], fxr / (1 - p['brake_bias'])), p['brake_max_g'] * self.W)
            d = (fb + self.drag(v) + self.rolling(v)) / self.m
        return d
