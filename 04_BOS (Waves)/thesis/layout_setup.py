# =============================================================================
# layout_setup.py — Thesis farm layout: turbine / substation positions and array cable strings
# =============================================================================
# ADDED 2026-12-25 (L1). Replaces ORBIT's grid layout (orbit_parameters.yaml > thesis_layout;
# method: orbit switches back to the ORBIT grid). Decisions to verify: L1 table.
#
# Part 1 — positions (Mehta et al. 2024, Sect. 2.4.2 and 2.6):
#   - farm area (thesis_layout > farm_area_km2) and N = round(farm / P) turbines
#     (01_inputs/other_inputs.yaml > FARM > farm_capacity_MW);
#   - the largest full square of turbines (n x n, n = floor(sqrt(N))) first, then the remaining
#     turbines in extra columns of n, only the last column incomplete (e.g. 34 = 5 x 5 + 5 + 4).
#     The extra columns go on the side that puts fewer turbines behind each other: across the wind
#     (34 turbines: 7 wide across the wind, 5 deep along it), always on the left of the wind;
#   - spacing A: every turbine gets an equal square cell of the farm area (s = sqrt(area / N));
#     spacing B: the outer turbines of the square lie on the edges of the square farm area
#     (s = sqrt(area) / (n - 1));
#   - orientation: the columns of the square face the dominant wind direction (most frequent
#     sector of the ERA5 wind rose at 100 m, thesis_layout > wind_rose_sectors, operation years);
#   - offshore substation at the centre of the square; if that point is a turbine (n odd), it is
#     moved half a spacing across the wind (towards the extra columns), to the middle of the gap
#     between two turbines.
#
# Part 2 — array cable strings (thesis_layout > array_cables):
#   - sweep: the turbines are taken by their bearing from the substation, clockwise, starting at
#     the dominant wind direction, and grouped in strings of turbines_per_string (Mehta et al.
#     2024: 5); the last string of the sweep has the remaining turbines;
#   - order inside a string (nearest neighbour): first the turbine nearest the substation, then
#     always the nearest turbine of the string not yet connected (a chain from the substation
#     outwards, as ORBIT's custom layout requires: no branches);
#   - cable per section (ORBIT CustomArraySystemDesign picks it; check_cable_choice compares): the
#     smallest cable whose ampacity is not exceeded, current = turbines behind x rated power /
#     (sqrt(3) x rated voltage x power factor);
#   - crossings: every pair of cable sections is checked (cable_crossings), reported, not changed.
#
# Output: 03_intermediate_results/farm_layout_<P>MW.csv, same columns as ORBIT's layout file
# (orbit_layout_<P>MW.csv), positions in km; string and order filled when array_cables > method is
# thesis (ORBIT then writes the cable types and lengths into orbit_layout_<P>MW.csv). All coordinates
# are > 0: ORBIT's CustomArraySystemDesign treats a coordinate of exactly 0 as "no turbine".
# =============================================================================

import math
import os

import numpy as np
import pandas as pd

THESIS_DIR  = os.path.dirname(os.path.abspath(__file__))
ROOT        = os.path.dirname(os.path.dirname(THESIS_DIR))
LAYOUT_FILE = os.path.join(ROOT, "03_intermediate_results", "farm_layout_{P:g}MW.csv")
COLUMNS     = ["id", "substation_id", "name", "latitude", "longitude", "string", "order",
               "cable_type", "euclidean_distance", "cable_length"]
METHODS     = ("thesis", "orbit")
SPACINGS    = ("A", "B")


# =============================================================================
# 1. Settings
# =============================================================================

def check_settings(settings):
    """orbit_parameters.yaml > thesis_layout (ValueError if a value is not allowed)."""
    cables = settings.get("array_cables") or {"method": "orbit"}
    if settings["method"] not in METHODS or cables["method"] not in METHODS:
        raise ValueError(f"orbit_parameters.yaml > thesis_layout: method and array_cables > method must be one of {METHODS}")
    if settings["method"] == "orbit":
        if cables["method"] == "thesis":
            raise ValueError("orbit_parameters.yaml > thesis_layout: array_cables > method: thesis needs method: thesis "
                             "(the strings are made from the thesis positions)")
        return
    if settings["spacing"] not in SPACINGS:
        raise ValueError(f"orbit_parameters.yaml > thesis_layout > spacing must be one of {SPACINGS}")
    if not settings["farm_area_km2"] > 0:
        raise ValueError("orbit_parameters.yaml > thesis_layout > farm_area_km2 must be > 0")
    if int(settings["wind_rose_sectors"]) < 1:
        raise ValueError("orbit_parameters.yaml > thesis_layout > wind_rose_sectors must be 1 or more")
    if cables["method"] == "thesis" and int(cables["turbines_per_string"]) < 1:
        raise ValueError("orbit_parameters.yaml > thesis_layout > array_cables > turbines_per_string must be 1 or more")


def cables_thesis(settings):
    """True when the array cable strings come from the thesis layout (part 2)."""
    return settings["method"] == "thesis" and (settings.get("array_cables") or {}).get("method") == "thesis"


# =============================================================================
# 2. Positions (part 1)
# =============================================================================

def dominant_wind_direction(raw_weather, column, sectors, first_year, last_year):
    """
    Most frequent wind direction (deg, where the wind comes from, clockwise from north): the
    centre of the most frequent sector of the wind rose (`sectors` equal sectors, the first
    centred on north) over the operation years.

    Returns:
        tuple: (direction deg, share of the hours in that sector)
    """
    w = raw_weather[raw_weather["datetime"].dt.year.between(first_year, last_year)]
    width = 360.0 / sectors
    sector = np.floor(((w[column].to_numpy() % 360.0) + width / 2) / width).astype(int) % sectors
    counts = np.bincount(sector, minlength=sectors)
    best = int(np.argmax(counts))
    return best * width, float(counts[best] / counts.sum())


def farm_layout(n_turbines, area_km2, spacing, wind_from_deg):
    """
    Turbine and substation positions (km) of the thesis layout (see the header).

    Returns:
        tuple: (DataFrame with COLUMNS, info dict)
    """
    N = int(n_turbines)
    n = math.isqrt(N)
    if n < 2:
        raise ValueError(f"thesis layout: {N} turbines, at least 4 needed for a square")
    extra = N - n * n
    s = math.sqrt(area_km2 / N) if spacing == "A" else math.sqrt(area_km2) / (n - 1)

    # Local frame: u = downwind (depth, i), v = across the wind (width, j)
    cells = [(i, j) for j in range(n) for i in range(n)]                       # the square
    cells += [(k % n, n + k // n) for k in range(extra)]                       # extra columns, across the wind
    u = np.array([c[0] for c in cells], dtype=float) * s
    v = np.array([c[1] for c in cells], dtype=float) * s
    centre = (n - 1) / 2 * s
    oss_u, oss_v = centre, centre
    shifted = n % 2 == 1                                                       # centre on a turbine
    if shifted:
        oss_v += s / 2                                                         # half a spacing across the wind

    # Rotate: u along the wind (blowing towards wind_from + 180 deg), v 90 deg anticlockwise of u
    # (the left of the wind, looking downwind)
    th = math.radians(wind_from_deg)
    du = np.array([-math.sin(th), -math.cos(th)])                              # (east, north)
    dv = np.array([-du[1], du[0]])
    xy = np.outer(u, du) + np.outer(v, dv)
    oss = oss_u * du + oss_v * dv
    # Shift: smallest coordinate = one spacing (all > 0, see the header)
    offset = s - np.minimum(xy.min(axis=0), oss)
    xy, oss = np.round(xy + offset, 6), np.round(oss + offset, 6)            # km, rounded to 1 mm

    rows = [["oss1", "oss1", "substation-1", oss[1], oss[0], "", "", "", "", ""]]
    rows += [[f"t{k}", "oss1", f"turbine-{k}", xy[k, 1], xy[k, 0], "", "", "", "", ""] for k in range(N)]
    df = pd.DataFrame(rows, columns=COLUMNS)
    info = {"n_turbines": N, "square": f"{n} x {n}", "extra_columns": math.ceil(extra / n),
            "last_column": (extra % n or n) if extra else 0,
            "depth_along_wind": n, "width_across_wind": n + math.ceil(extra / n),
            "spacing_km": s, "substation_moved_half_spacing": shifted}
    return df, info


# =============================================================================
# 3. Array cable strings (part 2)
# =============================================================================

def sweep_strings(df, wind_from_deg, per_string):
    """
    String and order of every turbine (sweep, see the header), written into df (a copy).

    Returns:
        DataFrame: df with string (0, 1, ...) and order (0 = next to the substation)
    """
    df = df.copy()
    oss = df[df["id"] == df["substation_id"]].iloc[0]
    t = df[df["id"] != df["substation_id"]]
    dx = t["longitude"].to_numpy() - oss["longitude"]
    dy = t["latitude"].to_numpy() - oss["latitude"]
    bearing = np.degrees(np.arctan2(dx, dy)) % 360.0                          # clockwise from north
    key = (bearing - wind_from_deg) % 360.0
    dist = np.hypot(dx, dy)
    sweep = sorted(range(len(t)), key=lambda k: (round(key[k], 9), dist[k]))
    xy = np.column_stack([t["longitude"].to_numpy(), t["latitude"].to_numpy()])
    string = np.zeros(len(t), dtype=int)
    order = np.zeros(len(t), dtype=int)
    for g in range(0, len(sweep), per_string):
        group = list(sweep[g:g + per_string])
        here = np.array([oss["longitude"], oss["latitude"]])
        for pos in range(len(group)):                                          # nearest neighbour chain
            nxt = min(group, key=lambda k: (np.hypot(*(xy[k] - here)), k))
            group.remove(nxt)
            string[nxt], order[nxt] = g // per_string, pos
            here = xy[nxt]
    df["string"] = df["string"].astype(object)
    df["order"] = df["order"].astype(object)
    df.loc[t.index, "string"] = string
    df.loc[t.index, "order"] = order
    return df


def cable_sections(df):
    """Cable sections [(string, order, (x0, y0), (x1, y1))]: substation -> order 0 -> order 1 ..."""
    oss = df[df["id"] == df["substation_id"]].iloc[0]
    t = df[df["id"] != df["substation_id"]]
    out = []
    for s, g in t.groupby("string"):
        prev = (oss["longitude"], oss["latitude"])
        for _, r in g.sort_values("order").iterrows():
            here = (r["longitude"], r["latitude"])
            out.append((int(s), int(r["order"]), prev, here))
            prev = here
    return out


def _cross(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _segments_cross(p1, p2, q1, q2, tol=1e-9):
    """True if segments p1-p2 and q1-q2 cross or overlap (touching at a shared end point does not count)."""
    shared = {p1, p2} & {q1, q2}
    d1, d2 = _cross(q1, q2, p1), _cross(q1, q2, p2)
    d3, d4 = _cross(p1, p2, q1), _cross(p1, p2, q2)
    if ((d1 > tol and d2 < -tol) or (d1 < -tol and d2 > tol)) and \
       ((d3 > tol and d4 < -tol) or (d3 < -tol and d4 > tol)):
        return True                                                            # proper crossing
    if all(abs(d) <= tol for d in (d1, d2)):                                   # collinear: overlap?
        ax = 0 if abs(p2[0] - p1[0]) >= abs(p2[1] - p1[1]) else 1
        lo1, hi1 = sorted((p1[ax], p2[ax]))
        lo2, hi2 = sorted((q1[ax], q2[ax]))
        overlap = min(hi1, hi2) - max(lo1, lo2)
        return overlap > tol and not (shared and overlap <= tol)
    return False


def cable_crossings(df):
    """Pairs of cable sections that cross: [((string, order), (string, order))]."""
    sec = cable_sections(df)
    out = []
    for i in range(len(sec)):
        for j in range(i + 1, len(sec)):
            (s1, o1, a1, b1), (s2, o2, a2, b2) = sec[i], sec[j]
            if _segments_cross(a1, b1, a2, b2):
                out.append(((s1, o1), (s2, o2)))
    return out


def required_cable(n_behind, P_MW, cables, voltage_kV, power_factor):
    """Smallest cable (by ampacity) for n_behind turbines; current = n x P / (sqrt(3) x V x pf)."""
    current_A = n_behind * P_MW * 1e3 / (math.sqrt(3) * voltage_kV * power_factor)
    fits = [(c["current_capacity"], name) for name, c in cables.items() if c["current_capacity"] >= current_A]
    if not fits:
        raise ValueError(f"no array cable carries {current_A:,.0f} A ({n_behind} x {P_MW:g} MW)")
    return min(fits)[1], current_A


def check_cable_choice(layout, P_MW, cables, voltage_kV, power_factor):
    """
    ORBIT's cable per section (orbit_layout: string, order, cable_type) against the thesis rule
    (required_cable). Returns the list of differences (empty = same choice).
    """
    t = layout[layout["id"].astype(str).str.startswith("t")]
    out = []
    for s, g in t.groupby("string"):
        n = len(g)
        for _, r in g.iterrows():
            need, current = required_cable(n - int(r["order"]), P_MW, cables, voltage_kV, power_factor)
            if r["cable_type"] != need:
                out.append(f"string {int(s)}, order {int(r['order'])}: ORBIT {r['cable_type']}, rule {need} ({current:,.0f} A)")
    return out


def lundberg_cost_per_km(ampacity_A, cost):
    """Cable cost (2003 prices, EUR/km): Lundberg (2003), cost [kEUR/km] = a + b x exp(c x ampacity)."""
    return 1e3 * (cost["a_keur_per_km"] + cost["b_keur_per_km"] * math.exp(cost["c_per_A"] * ampacity_A))


# =============================================================================
# 4. Build (run_waves.py)
# =============================================================================

def build(P_MW, n_turbines, rotor_diameter_m, settings, raw_weather, period):
    """
    Thesis layout of one size -> LAYOUT_FILE. Returns (DataFrame, info) or (None, None) when
    thesis_layout > method is 'orbit' (ORBIT grid, as before 2026-12-25).
    """
    check_settings(settings)
    if settings["method"] == "orbit":
        return None, None
    direction, share = dominant_wind_direction(
        raw_weather, settings["wind_direction_column"], int(settings["wind_rose_sectors"]),
        period["operation_start_year"], period["operation_end_year"])
    df, info = farm_layout(n_turbines, settings["farm_area_km2"], settings["spacing"], direction)
    if cables_thesis(settings):
        per = int(settings["array_cables"]["turbines_per_string"])
        df = sweep_strings(df, direction, per)
        crossings = cable_crossings(df)
        info.update({"strings": int(math.ceil(n_turbines / per)), "turbines_per_string": per,
                     "last_string": n_turbines - per * (math.ceil(n_turbines / per) - 1),
                     "crossings": [f"string {a[0]} order {a[1]} x string {b[0]} order {b[1]}" for a, b in crossings]})
    path = LAYOUT_FILE.format(P=P_MW)
    df.to_csv(path, index=False)
    info.update({"spacing": settings["spacing"], "spacing_D": info["spacing_km"] * 1000.0 / rotor_diameter_m,
                 "wind_from_deg": direction, "wind_sector_share": share,
                 "wind_rose_sectors": int(settings["wind_rose_sectors"]),
                 "file": os.path.relpath(path, ROOT).replace(os.sep, "/")})
    return df, info


def floris_positions(df):
    """
    Turbine positions (m) of a layout by WOMBAT turbine id (t0 -> T01, as
    wombat_setup.wombat_layout numbers them): DataFrame [floris_x, floris_y].
    Rounded to 1 mm: WAVES matches FLORIS and WOMBAT turbines by exact equality of these values and
    WOMBAT reads them back from the layout CSV (pyarrow parser), so short decimals are needed.
    """
    t = df[df["id"].str.startswith("t")]
    ids = [f"T{int(i[1:]) + 1:02d}" for i in t["id"]]
    return pd.DataFrame({"floris_x": np.round(t["longitude"].to_numpy(dtype=float) * 1000.0, 3),
                         "floris_y": np.round(t["latitude"].to_numpy(dtype=float) * 1000.0, 3)}, index=ids)
