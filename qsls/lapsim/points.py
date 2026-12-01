"""FS points, FS Rules 2026 v1.0, D9.1 (unified scoring) and Table 3 / Table 11.

SCORE = (Pmax - Pmin) * ((Tmax - Tteam) / (Tmax - Tmin))^2 + Pmin, Tteam capped to Tmax.
"""

# event: (Pmax, Tmax / Tmin, Pmin / Pmax)
RULES = {
    'accel': (50, 1.7, 0.05),
    'skidpad': (50, 1.35, 0.05),
    'endurance': (250, 1.5, 0.10),
}


def score(event, t, tmin):
    pmax, kmax, kmin = RULES[event]
    tmax, pmin = kmax * tmin, kmin * pmax
    t = min(max(t, tmin), tmax)  # faster than the reference: this car sets Tmin
    return (pmax - pmin) * ((tmax - t) / (tmax - tmin)) ** 2 + pmin


MAX_POINTS = sum(r[0] for r in RULES.values())
