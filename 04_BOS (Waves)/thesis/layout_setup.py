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
#     turbines by thesis_layout > extra_turbines (CHANGED 2026-12-27, L1 item 7; extra_cells):
#     across (as before): extra columns of n beside the square (34 = 5 x 5 + 5 + 4: 7 wide across
#     the wind, 5 deep along it), always on the left of the wind; along: extra rows of n behind the
#     square (downwind); mehta_across / mehta_along: nearest square as in Mehta et al. (2024), one
#     new line beside / behind first, the rest in one new line on the other side (34 = 6 x 6 - 2);
#   - spacing A: every turbine gets an equal square cell of the farm area (s = sqrt(area / N));
#     spacing B: the outer turbines of the square lie on the edges of the square farm area
#     (s = sqrt(area) / (n - 1)); spacing mehta (DECISION 2026-12-27, user, L1 item 13, default):
#     s = sqrt(area) / (sqrt(N) - 1), the spacing of all 101 layout files of Mehta et al. (2024)
#     (WINDOW code, example/Input/Square_layout_*.dat, 150 km2; fitted from the files, within
#     0.3 %: the paper states no formula, only that the spacing follows from N and the fixed area,
#     Sect. 2.3 / 3.2). A grid of sqrt(N) turbines per side would fill the area exactly; the real
#     grid (whole lines) overshoots slightly when N is not a square (Mehta's files: up to +6 %;
#     here 15 MW 99 km2 = +6 %, 22 MW 94-96 km2 = +1 to +3 % of 93.7 km2). Spacing A used only
#     73 / 65 km2 (22 % / 30 % of the area unused, different per size);
#   - orientation: the columns of the square face the dominant wind direction (most frequent
#     sector of the ERA5 wind rose at 100 m, thesis_layout > wind_rose_sectors, operation years).
#     DECISION 2026-12-27 (user, L1 item 5, closed): as Mehta et al. (2024, Sect. 2.6), whose
#     reference layout "is oriented towards the southwest direction", the dominant wind direction
#     of their site (their code uses a fixed -8 deg rotation instead; not followed);
#   - offshore substation at the centre of the square; if that point is a turbine (n odd), it is
#     moved half a spacing across the wind (towards the extra columns), to the middle of the gap
#     between two turbines. DECISION 2026-12-27 (user, L1 item 14, closed): one central
#     substation. Mehta et al. (2024) give no rule in the paper; their WINDOW code
#     (example/Input/farm_parameters.py, central_platform, number_substations = 2) uses two
#     substations at fixed, hand-placed coordinates (one 1 km outside the corner turbine "no. 1",
#     one inside the farm), the same for every layout, each turbine connected to the nearest. Not
#     copied: there is no rule to follow, a corner substation lengthens the array cables (estimate
#     with this sweep: +45 to +60 % at 15 MW, +26 to +36 % at 22 MW) without a gain in the model
#     (ORBIT's export cable length comes from the distance to shore, not from the substation
#     position), and the model uses one 740 MW offshore substation (Kroehnert).
#
# Part 2 — array cable strings (thesis_layout > array_cables):
#   - sweep: the turbines are taken by their bearing from the substation, clockwise, starting at
#     the dominant wind direction, and grouped in strings of turbines_per_string (Mehta et al.
#     2024: 5). DECISION 2026-12-27 (user, L1 item 1, closed): sweep instead of Mehta et al.'s
#     Esau-Williams heuristic (2024, Sect. 2.4.5), which gives branched strings: ORBIT's custom
#     layout (CustomArraySystemDesign) can only model chains (each turbine has one position on a
#     string, counted from the substation) and ORBIT has no Esau-Williams option; a difference from
#     Mehta et al. to state in the thesis;
#   - short string: when N is not a multiple of turbines_per_string, the last group of the sweep
#     (the turbines just before the start direction, coming round clockwise) is the short string
#     (22 MW: 34 = 6 x 5 + 4). DECISION 2026-12-27 (user, L1 item 4, closed): no literature rule;
#     Mehta et al. have none either (their Esau-Williams heuristic forms the short strings itself);
#   - order inside a string (nearest neighbour): first the turbine nearest the substation, then
#     always the nearest turbine of the string not yet connected (a chain from the substation
#     outwards, as ORBIT's custom layout requires: no branches); with array_cables >
#     refuse_crossings (CHANGED 2026-12-27, L1 item 12) a section that would cross one already
#     placed is refused and the next-nearest turbine is taken (Mehta et al. 2024, WINDOW code);
#   - cable per section (ORBIT CustomArraySystemDesign picks it; check_cable_choice compares): the
#     smallest cable whose ampacity is not exceeded, current = turbines behind x rated power /
#     (sqrt(3) x rated voltage x power factor);
#   - section length (ORBIT, not set here): straight distance + 2 x water depth, ORBIT's rule "to
#     account for the water depth at each turbine" (ArraySystemDesign, sections_cable_lengths; no
#     touchdown length for fixed-bottom turbines up to 60 m depth). Mehta et al. (2024, WINDOW code,
#     ElectricalCollection/hybrid_heuristic.py) use the straight distance only (no water depth).
#     DECISION 2026-12-27 (user, L1 item 10, closed): ORBIT's rule kept, because the cable runs
#     down to the seabed at one turbine and up at the next; Mehta's straight line leaves that out
#     (here +45.4 m per section at 22.7 m depth, ~3 % of the array cable length). Mehta's approach
#     could be used without changing ORBIT by writing the straight distance into cable_length;
#   - crossings: every pair of cable sections is checked afterwards (cable_crossings) and reported.
#
# Output: 03_intermediate_results/farm_layout_<P>MW.csv, same columns as ORBIT's layout file
# (orbit_layout_<P>MW.csv), positions in km; string and order filled when array_cables > method is
# thesis (ORBIT then writes the cable types and lengths into orbit_layout_<P>MW.csv). All coordinates
# are > 0: ORBIT's CustomArraySystemDesign treats a coordinate of exactly 0 as "no turbine".
# =============================================================================

import itertools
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
SPACINGS    = ("A", "B", "mehta")
EXTRA_TURBINES = ("across", "along", "mehta_across", "mehta_along")           # extra_cells (L1 item 7)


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
    if settings.get("extra_turbines", "across") not in EXTRA_TURBINES:
        raise ValueError(f"orbit_parameters.yaml > thesis_layout > extra_turbines must be one of {EXTRA_TURBINES}")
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


def extra_cells(n, extra, how):
    """
    Cells (i = depth along the wind, j = width across the wind) of the turbines beyond the n x n
    square, by thesis_layout > extra_turbines (CHANGED 2026-12-27, L1 item 7; see EXTRA_TURBINES):
      across: extra columns of n beside the square (across the wind), only the last one incomplete;
      along:  extra rows of n behind the square (downwind), only the last one incomplete;
      mehta_across / mehta_along: nearest square, as in all 101 layout files of Mehta et al. (2024)
        (WINDOW code, example/Input/Square_layout_*.dat; paper Sect. 2.4.2 and 2.6): first one new
        line of up to n turbines on one side (mehta_across: beside, mehta_along: behind), the rest
        (at most n) in one new line on the other side.
    """
    if how == "across":
        return [(k % n, n + k // n) for k in range(extra)]
    if how == "along":
        return [(n + k // n, k % n) for k in range(extra)]
    first = min(extra, n)
    if how == "mehta_across":
        return [(k, n) for k in range(first)] + [(n, k) for k in range(extra - first)]
    return [(n, k) for k in range(first)] + [(k, n) for k in range(extra - first)]


def farm_layout(n_turbines, area_km2, spacing, wind_from_deg, extra_turbines="across"):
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
    if spacing == "A":
        s = math.sqrt(area_km2 / N)
    elif spacing == "B":
        s = math.sqrt(area_km2) / (n - 1)
    else:                                                                      # mehta (L1 item 13)
        s = math.sqrt(area_km2) / (math.sqrt(N) - 1)

    # Local frame: u = downwind (depth, i), v = across the wind (width, j)
    cells = [(i, j) for j in range(n) for i in range(n)]                       # the square
    cells += extra_cells(n, extra, extra_turbines)                             # the rest (L1 item 7)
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
    info = {"n_turbines": N, "square": f"{n} x {n}", "extra_turbines": extra_turbines, "extra": extra,
            "depth_along_wind": max(c[0] for c in cells) + 1, "width_across_wind": max(c[1] for c in cells) + 1,
            "spacing_km": s, "substation_moved_half_spacing": shifted}
    return df, info


# =============================================================================
# 3. Array cable strings (part 2)
# =============================================================================

def sweep_strings(df, wind_from_deg, per_string, refuse_crossings=False):
    """
    String and order of every turbine (sweep, see the header), written into df (a copy).
    refuse_crossings (CHANGED 2026-12-27, L1 item 12): a section that would cross a section already
    placed (any string) is refused and the next-nearest turbine is taken instead, as Mehta et al.
    (2024) do in WINDOW (ElectricalCollection/hybrid_heuristic.py: an arc is accepted only if
    edge_crossings(...) is False). Our strings are fixed groups (sweep) and ORBIT needs chains, so
    the nearest-neighbour order can get stuck (every remaining turbine would cross); only for such a
    string, every order of its turbines is tried and the shortest chain without crossings is used.
    If no order is free of crossings, the nearest-neighbour chain is kept (its crossing sections are
    counted in the returned fallbacks; cable_crossings then reports them).

    Returns:
        tuple: (DataFrame: df with string (0, 1, ...) and order (0 = next to the substation),
                int: sections placed although they cross)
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
    start = (float(oss["longitude"]), float(oss["latitude"]))
    placed, fallbacks = [], 0                                                  # sections already placed
    for g in range(0, len(sweep), per_string):
        group = list(sweep[g:g + per_string])
        chain, crossed = _nearest_chain(group, start, xy, placed, refuse_crossings)
        if refuse_crossings and crossed:
            best = _shortest_free_chain(group, start, xy, placed)
            if best is not None:
                chain, crossed = best, 0
        fallbacks += crossed
        here = start
        for pos, k in enumerate(chain):
            string[k], order[k] = g // per_string, pos
            placed.append((here, tuple(xy[k])))
            here = tuple(xy[k])
    df["string"] = df["string"].astype(object)
    df["order"] = df["order"].astype(object)
    df.loc[t.index, "string"] = string
    df.loc[t.index, "order"] = order
    return df, fallbacks


def _crosses_any(a, b, sections):
    return any(_segments_cross(a, b, p, q) for p, q in sections)


def _nearest_chain(group, start, xy, placed, refuse):
    """Nearest-neighbour chain from start; with refuse, the nearest turbine whose section crosses
    nothing placed (other strings and this chain). Returns (chain, sections that cross anyway)."""
    left, here, own, chain, crossed = list(group), start, [], [], 0
    while left:
        ranked = sorted(left, key=lambda k: (math.hypot(xy[k][0] - here[0], xy[k][1] - here[1]), k))
        nxt = ranked[0]
        if refuse:
            free = [k for k in ranked if not _crosses_any(here, tuple(xy[k]), placed + own)]
            if free:
                nxt = free[0]
            else:
                crossed += 1
        left.remove(nxt)
        chain.append(nxt)
        own.append((here, tuple(xy[nxt])))
        here = tuple(xy[nxt])
    return chain, crossed


def _shortest_free_chain(group, start, xy, placed):
    """Shortest order of the group's turbines (chain from start) with no crossing; None if none."""
    best, best_len = None, math.inf
    for perm in itertools.permutations(group):
        here, own, length, ok = start, [], 0.0, True
        for k in perm:
            b = tuple(xy[k])
            if _crosses_any(here, b, placed + own):
                ok = False
                break
            own.append((here, b))
            length += math.hypot(b[0] - here[0], b[1] - here[1])
            here = b
        if ok and length < best_len - 1e-12:
            best, best_len = list(perm), length
    return best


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
    df, info = farm_layout(n_turbines, settings["farm_area_km2"], settings["spacing"], direction,
                           settings.get("extra_turbines", "across"))
    if cables_thesis(settings):
        per = int(settings["array_cables"]["turbines_per_string"])
        refuse = bool(settings["array_cables"].get("refuse_crossings", False))
        df, fallbacks = sweep_strings(df, direction, per, refuse)
        crossings = cable_crossings(df)
        info.update({"strings": int(math.ceil(n_turbines / per)), "turbines_per_string": per,
                     "refuse_crossings": refuse, "crossing_fallbacks": fallbacks,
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
