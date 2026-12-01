import os
import sys
import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from lapsim import api, points, schema, track as tr  # noqa: E402
from lapsim.solver import solve  # noqa: E402
from lapsim.vehicle import Car, G  # noqa: E402

# Point mass: no aero, no load sensitivity, no drag or rolling resistance.
POINT_MASS = dict(cla=0, cda=0, crr=0, load_sens=0, mu_x=1.4, mu_y=1.4)


def test_circle_speed_matches_analytic():
    R = 20.0
    car = Car(schema.with_defaults(POINT_MASS))
    trk = tr.from_segments([('L', R, 360)], closed=True)
    v = solve(car, trk)['speed'] / 3.6
    assert np.allclose(v, np.sqrt(1.4 * G * R), rtol=2e-3)


def test_constant_force_straight_matches_analytic():
    car = Car(schema.with_defaults(dict(POINT_MASS, mu_x=10)))  # grip never limits
    car.drive_force = lambda v: 5.0 * car.m                    # constant force: a = 5 m/s2
    ch = solve(car, tr.from_segments([('S', 100)]))
    assert ch['time'][-1] == pytest.approx(np.sqrt(2 * 100 / 5.0), rel=1e-3)
    assert ch['speed'][-1] / 3.6 == pytest.approx(np.sqrt(2 * 5.0 * 100), rel=1e-3)


def test_more_downforce_never_slower_on_skidpad():
    times = [api.run({'cla': c})['events']['skidpad']['time'] for c in (0, 1.5, 3, 4.5)]
    assert all(b <= a + 1e-9 for a, b in zip(times, times[1:]))


def test_default_results_finite_and_plausible():
    r = api.run({})
    ev = r['events']
    for e in ev.values():
        assert np.isfinite(e['time']) and e['time'] > 0
    assert 3.9 <= ev['accel']['time'] <= 4.6
    assert 4.9 <= ev['skidpad']['time'] <= 5.6
    assert 45 <= ev['endurance']['avg_kmh'] <= 60
    assert len(r['channels']['speed']) == len(r['channels']['distance'])


def test_points_max_at_tmin_and_min_at_tmax():
    for ev, (pmax, kmax, kmin) in points.RULES.items():
        assert points.score(ev, 4.0, 4.0) == pytest.approx(pmax)
        assert points.score(ev, 4.0 * kmax * 2, 4.0) == pytest.approx(kmin * pmax)


def test_sweep_and_compare():
    s = api.sweep({}, [{'key': 'cla', 'values': [2, 3]}, {'key': 'mass', 'values': [250, 270]}])
    assert len(s['rows']) == 4
    a, b = api.run({}), api.run({'mass': 280})
    d = api.compare(a, b)
    assert d['delta'][-1] > 0  # heavier car loses time


def test_csv_round_trip():
    t = tr.builtin('endurance')
    t2 = api.get_track(tr.to_csv(t))
    assert t2['closed'] and abs(t2['length'] - t['length']) < 1.0


def test_accel_car_cannot_move_raises_fast():
    import time
    t = time.perf_counter()
    with pytest.raises(ValueError):
        api.run({'gears': '0.001'})
    assert time.perf_counter() - t < 2


def test_skidpad_no_drive_force_raises():
    with pytest.raises(ValueError):
        api.run({'torque_table': '3000:0, 12000:0'})


@pytest.mark.parametrize('key', ['mass', 'wheelbase', 'track_f', 'tmin_accel', 'tmin_skidpad', 'vref_end'])
def test_non_positive_inputs_raise(key):
    with pytest.raises(ValueError):
        api.run({key: 0})


def test_degenerate_track_raises():
    with pytest.raises(ValueError):
        api.get_track('1,1\n1,1\n1,1')
