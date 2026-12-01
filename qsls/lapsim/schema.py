"""Input parameters and output channels. The dashboard builds its form from PARAMS."""

# key, label, unit, default, min, max, step, typical_min, typical_max, help
_GROUPS = {
    'Mass & geometry': [
        ('mass', 'Mass incl. driver', 'kg', 260, 180, 350, 1, 220, 290, 'Total running mass with a 68 kg driver and fuel.'),
        ('wheelbase', 'Wheelbase', 'm', 1.55, 1.525, 2.0, 0.005, 1.53, 1.65, 'FS rules minimum is 1.525 m.'),
        ('track_f', 'Front track', 'm', 1.22, 1.0, 1.5, 0.005, 1.15, 1.30, 'Front wheel centre to centre.'),
        ('track_r', 'Rear track', 'm', 1.18, 1.0, 1.5, 0.005, 1.12, 1.28, 'Rear wheel centre to centre.'),
        ('cg_h', 'CG height', 'm', 0.28, 0.18, 0.45, 0.005, 0.25, 0.32, 'Centre of gravity height above ground.'),
        ('wd_rear', 'Rear weight fraction', '-', 0.53, 0.4, 0.65, 0.005, 0.50, 0.58, 'Static share of weight on the rear axle.'),
    ],
    'Tyres': [
        ('mu_y', 'Lateral grip mu0', '-', 1.42, 0.8, 2.2, 0.01, 1.3, 1.7, 'Peak lateral friction at the reference load Fz0.'),
        ('mu_x', 'Longitudinal grip mu0', '-', 1.42, 0.8, 2.2, 0.01, 1.3, 1.7, 'Peak longitudinal friction at the reference load Fz0.'),
        ('fz0', 'Reference load Fz0', 'N', 700, 300, 1500, 10, 600, 900, 'Wheel load where mu = mu0.'),
        ('load_sens', 'Load sensitivity k', '-', 0.12, 0, 0.4, 0.01, 0.05, 0.2, 'mu = mu0 * (1 - k * (Fz - Fz0) / Fz0). 0 = no load sensitivity.'),
        ('r_tyre', 'Tyre loaded radius', 'm', 0.228, 0.18, 0.30, 0.001, 0.20, 0.26, '10 inch wheel: about 0.228 m. 13 inch: about 0.26 m.'),
        ('crr', 'Rolling resistance coeff.', '-', 0.015, 0, 0.04, 0.001, 0.01, 0.02, 'Rolling drag = crr * (weight + downforce).'),
    ],
    'Aero': [
        ('cla', 'Downforce ClA', 'm2', 3.0, 0, 6, 0.05, 2.0, 4.0, 'Lift coefficient times frontal area. 0 = no aero package.'),
        ('cda', 'Drag CdA', 'm2', 1.3, 0, 2.5, 0.05, 1.0, 1.6, 'Drag coefficient times frontal area.'),
        ('aero_bal', 'Aero balance (front)', '-', 0.45, 0.2, 0.7, 0.01, 0.38, 0.50, 'Share of downforce on the front axle.'),
        ('rho', 'Air density', 'kg/m3', 1.2, 1.0, 1.3, 0.01, 1.15, 1.25, 'About 1.2 at 20 C at sea level.'),
    ],
    'Powertrain (ICE)': [
        ('torque_table', 'Torque curve (rpm:Nm)', '', '3000:30, 5000:42, 7000:52, 8500:56, 10000:54, 11000:51, 12000:45, 12500:41',
         None, None, None, None, None, 'Engine torque at full throttle. Comma list of rpm:Nm pairs. Default: restricted 600 cc 4-cyl, about 59 kW.'),
        ('rev_limit', 'Rev limit', 'rpm', 12500, 8000, 15000, 100, 11000, 13500, 'Upshift point and top-gear speed limit.'),
        ('restrictor', 'Restrictor diameter', 'mm', 20, 15, 25, 0.5, 19, 20, 'FS rules: 20 mm (gasoline). Caps power through choked air mass flow.'),
        ('eta_engine', 'Brake thermal efficiency', '-', 0.27, 0.15, 0.40, 0.01, 0.22, 0.32, 'Used for the restrictor power cap and fuel use.'),
        ('afr', 'Air-fuel ratio', '-', 12.8, 11, 15, 0.1, 12.0, 13.5, 'Mass ratio at full load. Stoichiometric gasoline is 14.7.'),
        ('eta_dt', 'Drivetrain efficiency', '-', 0.88, 0.7, 0.98, 0.01, 0.85, 0.92, 'Crank to wheel efficiency.'),
    ],
    'Gearing': [
        ('gears', 'Gear ratios', '', '2.652, 1.938, 1.666, 1.474, 1.333, 1.214',
         None, None, None, None, None, 'Gearbox ratios, comma list, 1st gear first.'),
        ('primary', 'Primary reduction', '-', 2.111, 1.5, 3.0, 0.001, 1.8, 2.3, 'Crank to gearbox input ratio.'),
        ('final', 'Final drive', '-', 3.2, 2.0, 5.0, 0.01, 2.8, 4.0, 'Sprocket ratio, e.g. 40/12 = 3.33.'),
        ('shift_time', 'Shift time', 's', 0.06, 0, 0.2, 0.005, 0.03, 0.10, 'Zero drive time per upshift (accel event only).'),
    ],
    'Brakes': [
        ('brake_bias', 'Brake bias (front)', '-', 0.62, 0.4, 0.85, 0.01, 0.55, 0.70, 'Share of brake force on the front axle. Wrong bias locks one axle early.'),
        ('brake_max_g', 'Brake system limit', 'g', 2.5, 1.0, 4.0, 0.05, 1.8, 3.0, 'Hydraulic or pedal limit on total brake force.'),
    ],
    'Load transfer': [
        ('roll_f', 'Roll stiffness dist. (front)', '-', 0.52, 0.3, 0.75, 0.01, 0.45, 0.60, 'Share of elastic lateral load transfer on the front axle.'),
        ('rc_f', 'Front roll centre height', 'm', 0.03, -0.05, 0.15, 0.005, 0.0, 0.06, 'Geometric load transfer acts through the roll centres.'),
        ('rc_r', 'Rear roll centre height', 'm', 0.05, -0.05, 0.15, 0.005, 0.02, 0.08, 'Geometric load transfer acts through the roll centres.'),
    ],
    'Events & scoring': [
        ('end_dist', 'Endurance distance', 'km', 22, 1, 30, 0.5, 20, 22, 'Laps = distance / lap length, rounded.'),
        ('tmin_accel', 'Best accel time (Tmin)', 's', 3.6, 2.5, 6, 0.05, 3.2, 4.0, 'Fastest team time used for points.'),
        ('tmin_skidpad', 'Best skidpad time (Tmin)', 's', 4.9, 4, 7, 0.05, 4.6, 5.2, 'Fastest team time used for points.'),
        ('vref_end', 'Best endurance avg speed', 'km/h', 60, 30, 90, 0.5, 50, 65, 'Fastest team average speed. Tmin = laps * lap length / this speed.'),
    ],
}

PARAMS = []
for _g, _rows in _GROUPS.items():
    for _r in _rows:
        _k = dict(zip(('key', 'label', 'unit', 'default', 'min', 'max', 'step', 'typical_min', 'typical_max', 'help'), _r))
        _k['group'] = _g
        _k['type'] = 'text' if isinstance(_k['default'], str) else 'number'
        PARAMS.append(_k)

DEFAULTS = {p['key']: p['default'] for p in PARAMS}

CHANNELS = [
    {'key': 'speed', 'label': 'Speed', 'unit': 'km/h'},
    {'key': 'time', 'label': 'Elapsed time', 'unit': 's'},
    {'key': 'long_g', 'label': 'Longitudinal accel', 'unit': 'g'},
    {'key': 'lat_g', 'label': 'Lateral accel', 'unit': 'g'},
    {'key': 'gear', 'label': 'Gear', 'unit': '-'},
    {'key': 'rpm', 'label': 'Engine speed', 'unit': 'rpm'},
    {'key': 'throttle', 'label': 'Throttle', 'unit': '%'},
    {'key': 'brake', 'label': 'Brake', 'unit': '%'},
    {'key': 'fz_fl', 'label': 'Wheel load FL', 'unit': 'N'},
    {'key': 'fz_fr', 'label': 'Wheel load FR', 'unit': 'N'},
    {'key': 'fz_rl', 'label': 'Wheel load RL', 'unit': 'N'},
    {'key': 'fz_rr', 'label': 'Wheel load RR', 'unit': 'N'},
    {'key': 'downforce', 'label': 'Downforce', 'unit': 'N'},
    {'key': 'drag', 'label': 'Drag', 'unit': 'N'},
]


def with_defaults(params):
    """Return a full parameter dict: defaults overridden by params, numbers as float."""
    p = dict(DEFAULTS)
    p.update(params or {})
    p = {k: (v if isinstance(DEFAULTS.get(k), str) else float(v)) for k, v in p.items()}
    for q in PARAMS:  # params with a positive minimum are used as divisors or must be physical
        if q['type'] == 'number' and q['min'] > 0 and not p[q['key']] > 0:
            raise ValueError('%s must be greater than 0' % q['label'])
    return p
