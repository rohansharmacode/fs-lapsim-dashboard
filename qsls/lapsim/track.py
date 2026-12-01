"""Track geometry: CSV import, uniform resampling, heading and smoothed curvature."""
import re
import numpy as np

SKIDPAD_R = 9.125  # FS skidpad centreline radius, m (15.25 m inner diameter + 3 m lane)


def parse_csv(text):
    """Parse x,y[,width] rows. Skips header and blank lines. Separators: comma, semicolon, tab, space."""
    rows = []
    for line in text.strip().splitlines():
        parts = [s for s in re.split(r'[,;\s]+', line.strip()) if s]
        try:
            rows.append([float(s) for s in parts[:3]])
        except ValueError:
            continue  # header or comment
    rows = [r for r in rows if len(r) >= 2]
    if len(rows) < 3:
        raise ValueError('Track CSV needs at least 3 rows of x,y')
    width = len(rows[0]) == 3 and all(len(r) == 3 for r in rows)
    a = np.array([r[:3] if width else r[:2] for r in rows])
    return a[:, 0], a[:, 1], (a[:, 2] if width else None)


def _smooth(k, n, closed):
    if n < 2:
        return k
    w = np.ones(n) / n
    pad = n // 2
    kp = np.concatenate([k[-pad - 1:-1], k, k[1:pad + 1]]) if closed else np.pad(k, pad, mode='edge')
    return np.convolve(kp, w, mode='same')[pad:pad + len(k)]


def build(x, y, width=None, ds=1.0, closed=None, smooth_m=5.0, name='custom'):
    """Resample to uniform ds and compute s, heading, curvature. Closed tracks repeat the start point at the end."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    keep = np.r_[True, np.hypot(np.diff(x), np.diff(y)) > 1e-9]
    x, y = x[keep], y[keep]
    width = None if width is None else np.asarray(width, float)[keep]
    gap = np.hypot(x[-1] - x[0], y[-1] - y[0])
    if closed is None:
        closed = gap < 5.0
    if closed and gap > 1e-9:
        x, y = np.r_[x, x[0]], np.r_[y, y[0]]
        width = None if width is None else np.r_[width, width[0]]
    s_raw = np.r_[0, np.cumsum(np.hypot(np.diff(x), np.diff(y)))]
    length = s_raw[-1]
    if len(x) < 3 or not np.isfinite(length) or length < ds:
        raise ValueError('Track too short or invalid')
    n = max(int(round(length / ds)), 2)
    s = np.linspace(0, length, n + 1)
    xs, ys = np.interp(s, s_raw, x), np.interp(s, s_raw, y)
    step = s[1] - s[0]
    if closed:  # central differences that wrap across the start line
        xu, yu = xs[:-1], ys[:-1]
        h = np.arctan2(np.roll(yu, -1) - np.roll(yu, 1), np.roll(xu, -1) - np.roll(xu, 1))
        k = np.angle(np.exp(1j * (np.roll(h, -1) - np.roll(h, 1)))) / (2 * step)
        heading, k = np.unwrap(np.r_[h, h[0]]), np.r_[k, k[0]]
    else:
        heading = np.unwrap(np.arctan2(np.gradient(ys), np.gradient(xs)))
        k = np.gradient(heading, step)
    k = _smooth(k, int(round(smooth_m / step)) | 1, closed)
    w = np.interp(s, s_raw, width) if width is not None else np.full_like(s, 3.0)
    return {'name': name, 'x': xs, 'y': ys, 's': s, 'heading': heading, 'k': k, 'width': w,
            'closed': bool(closed), 'length': float(length), 'ds': float(step)}


def from_segments(segs, ds=1.0, name='custom', closed=False):
    """Segments: ('S', length) straight, ('L'|'R', radius, degrees) arc. Small closure errors are spread along the lap."""
    x, y, h = [0.0], [0.0], 0.0
    for seg in segs:
        if seg[0] == 'S':
            m = max(int(seg[1] / 0.5), 1)
            dk, dl = 0.0, seg[1] / m
        else:
            ang = np.radians(seg[2]) * (1 if seg[0] == 'L' else -1)
            dl = 0.5
            m = max(int(seg[1] * abs(ang) / dl), 1)
            dl = seg[1] * abs(ang) / m
            dk = ang / m
        for _ in range(m):
            x.append(x[-1] + dl * np.cos(h + dk / 2))
            y.append(y[-1] + dl * np.sin(h + dk / 2))
            h += dk
    x, y = np.array(x), np.array(y)
    if closed:
        f = np.linspace(0, 1, len(x))
        x, y = x - f * (x[-1] - x[0]), y - f * (y[-1] - y[0])
        x, y = x[:-1], y[:-1]
    return build(x, y, ds=ds, closed=closed, name=name)


# Sample endurance lap from FS-style features: hairpins, slalom, chicanes, straights <= 80 m.
SAMPLE_ENDURANCE = [
    ('S', 60), ('L', 10, 30), ('R', 10, 60), ('L', 10, 60), ('R', 10, 60), ('L', 10, 30),  # slalom
    ('S', 66.7), ('L', 12, 90), ('S', 30), ('L', 8, 90), ('S', 45), ('R', 6, 180), ('S', 45), ('L', 8, 90),
    ('S', 30), ('R', 10, 35), ('L', 10, 70), ('R', 10, 35),  # chicane
    ('S', 30), ('L', 25, 90), ('S', 70), ('R', 8, 90), ('L', 6, 180), ('S', 20), ('R', 9, 90), ('S', 40),
    ('L', 10, 90), ('S', 40), ('L', 8, 90), ('S', 50), ('R', 6, 180), ('S', 50), ('L', 8, 90),
    ('S', 23.7), ('R', 20, 45), ('L', 20, 45), ('S', 20), ('L', 7, 90),
]


def builtin(name, ds=1.0):
    if name == 'accel':
        return from_segments([('S', 75)], ds, 'accel')
    if name == 'skidpad':  # figure of eight: right circle then left circle, each timed lap is one circle
        return from_segments([('R', SKIDPAD_R, 360), ('L', SKIDPAD_R, 360)], ds, 'skidpad', closed=True)
    if name == 'endurance':
        return from_segments(SAMPLE_ENDURANCE, ds, 'sample endurance', closed=True)
    raise ValueError('Unknown track: ' + name)


def to_csv(t):
    return 'x,y,width\n' + '\n'.join('%.3f,%.3f,%.2f' % r for r in zip(t['x'], t['y'], t['width']))
