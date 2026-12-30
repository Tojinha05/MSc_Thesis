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
#     turbines (extra_cells). DECISION 2026-12-27 (user, L1 item 7, closed): as all 101 layout
#     files of Mehta et al. (2024; WINDOW code, example/Input/Square_layout_*.dat; paper Sect.
#     2.4.2 "nearest possible square arrangement ... residual turbines added in an incomplete row"):
#     first one new column of up to n turbines beside the square (across the wind, on the left of
#     the wind looking downwind), the rest (at most n) in one new row behind the square (downwind);
#     e.g. 34 = 5 x 5 + 5 + 4 (6 deep x 6 wide, 2 places empty). Mehta's farm is not turned to the
#     wind (fixed -8 deg), so the paper and code give no side relative to the wind: beside first,
#     then behind, chosen here. Before 2026-12-27: extra columns of n beside the square only
#     (34: 5 deep x 7 wide); other options (along, mehta_along) removed with the setting
#     thesis_layout > extra_turbines (user: one option only);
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
#     moved half a spacing across the wind (towards the new column), to the middle of the gap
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
#   DECISION 2026-12-29 (user, L1 items 2 and 3, closed): the strings follow the Sweep heuristic of
#   Cazzaro, Fischetti & Fischetti (2020, "Heuristic algorithms for the Wind Farm Cable Routing
#   problem", Applied Energy 278, 115617, Sect. 3), a wind-farm variant of the Sweep vehicle routing
#   heuristic of Gillett & Miller (1974, Operations Research 22(2), 340-349), in its multistart form
#   (cazzaro_sweep):
#   - sweep: the turbines are ordered by their angle around the substation, starting at a starting
#     turbine and turning clockwise or anticlockwise, and cut into groups of turbines_per_string
#     (only the last group can be shorter), each group = one string (Cazzaro et al., Sect. 3, Fig. 2);
#   - multistart: every starting turbine and both directions are tried and the cheapest result is
#     kept (Cazzaro et al., Sect. 3: "We implemented Sweep within a multistart scheme. As there are
#     only O(n^2) combinations of the three parameters ... we can afford to try each of them");
#   - cost (DECISION 2026-12-29, user): total cost = sum over the sections of length x cost per km
#     of the section's cable (Cazzaro et al., Sect. 2.3, step 3); the cable of a section = the
#     smallest that carries the turbines behind it (required_cable, = ORBIT's choice and Cazzaro's
#     "cheapest cable that can support the current"); cost per km = Lundberg (2003) in EUR 2025
#     (array_cables > lundberg_cost, as passed to ORBIT); the length = ORBIT's section length
#     (orbit_section_length_km: straight distance + 2 x water depth, DECISION 2026-12-29, user, as
#     L1 item 10; Cazzaro et al. use the straight distance), so the chosen strings are the cheapest
#     in what ORBIT then costs;
#   - inside a group (CHANGED 2026-12-30, user, task L1 "nearest-neighbour chain"): a nearest-
#     neighbour chain, closer to Cazzaro et al. (Sect. 3), who connect each group with the shortest
#     links (minimum spanning tree, Prim): first section substation -> the group's turbine nearest
#     to the substation, then from the last connected turbine -> the nearest turbine of the group
#     not yet connected, until the group is done. Always from the last turbine (no branches),
#     because ORBIT's custom layout (CustomArraySystemDesign) can only model chains (each turbine has
#     one position on a string, counted from the substation): a difference from Cazzaro et al. to
#     state in the thesis. Distance = ORBIT's section length (straight distance + 2 x water depth).
#     Ties (two turbines at the same distance; DECISION 2026-12-30, user): the first in sweep order;
#     distances closer than 1 cm count as equal (TIE_TOL_KM, a technical tolerance: positions are
#     rounded to 1 mm). Step back (DECISION 2026-12-30, user, "way 1"; own rule, not in Cazzaro et
#     al. or Mehta et al., to state in the thesis): the plain nearest-neighbour chain left a
#     crossing in every size (mostly the last section running back over a turbine of its own
#     string, as a chain cannot branch); so, if a section would cross (a section of the chain or of
#     the groups placed before, or run over a turbine), the next nearest turbine is tried instead,
#     stepping back as far as needed (the first turbine stays the one nearest the substation): the
#     chain = the first crossing-free chain in nearest-neighbour order; if there is none, the plain
#     nearest-neighbour chain (its crossings get the penalty below). Was 2026-12-29: the cheapest
#     chain of all orders of the group (120 orders for 5 turbines, cost = length x cost per km),
#     avoiding sections already placed;
#   - crossings (CHANGED 2026-12-30, user): penalty of Cazzaro et al. (Sect. 2.3, step 5): score of a
#     try = cable cost (EUR) + M3 x number of crossings, M3 = 1e9 (CROSSING_PENALTY); the try with
#     the lowest score is kept. Crossings of a try = every pair of sections that cross or overlap
#     (touching at a shared end does not count) + every section that runs over a turbine that is not
#     one of its ends (within 1 cm; DECISION 2026-12-30, user). Mehta et al. (2024) do not allow
#     crossings (L1 item 12): a kept try with a crossing is reported (run_waves.py warning). Was
#     2026-12-29: ranked first by the number of crossings, then by cost (same ranking, as the
#     array cable costs ~4e7 EUR << 1e9). Every section is checked again afterwards
#     (cable_crossings, cables_over_turbines) and reported;
#   - turbines per string: fixed at turbines_per_string = 5 (Mehta et al. 2024; user, 2026-12-29).
#     Cazzaro et al. also try every number between n/C and the largest cable's capacity: not done
#     here. Their limit C on the cables at the substation is not used (no such limit in the model);
#   - ties (DECISION 2026-12-29, user): tries are made clockwise first, then anticlockwise, the
#     starting turbines in clockwise order from the dominant wind direction; of tries with the same
#     score the first is kept (the same result every run). Was before 2026-12-29: one sweep, clockwise
#     from the dominant wind direction (L1 item 2: start without a reason linked to the cables, up
#     to +11 % array cable at 25 MW);
#   - DECISION 2026-12-27 (user, L1 item 1, closed): a sweep instead of Mehta et al.'s
#     Esau-Williams heuristic (2024, Sect. 2.4.5), which gives branched strings that ORBIT's custom
#     layout cannot model (ORBIT has no Esau-Williams option); a difference from Mehta et al.;
#   - short string: when N is not a multiple of turbines_per_string, the last group of the sweep
#     (DECISION 2026-12-27, user, L1 item 4, closed; as Cazzaro et al., Sect. 3: "only the last
#     group can contain less than TPG turbines"); with the multistart its place follows from the
#     cheapest try;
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
SPACINGS    = ("A", "B", "mehta")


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


def extra_cells(n, extra):
    """
    Cells (i = depth along the wind, j = width across the wind) of the turbines beyond the n x n
    square, as in all 101 layout files of Mehta et al. (2024) (DECISION 2026-12-27, L1 item 7, see
    the header): first one new column of up to n turbines beside the square (j = n), the rest
    (at most n, since N < (n + 1)^2) in one new row behind it (i = n).
    """
    first = min(extra, n)
    return [(k, n) for k in range(first)] + [(n, k) for k in range(extra - first)]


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
    if spacing == "A":
        s = math.sqrt(area_km2 / N)
    elif spacing == "B":
        s = math.sqrt(area_km2) / (n - 1)
    else:                                                                      # mehta (L1 item 13)
        s = math.sqrt(area_km2) / (math.sqrt(N) - 1)

    # Local frame: u = downwind (depth, i), v = across the wind (width, j)
    cells = [(i, j) for j in range(n) for i in range(n)]                       # the square
    cells += extra_cells(n, extra)                                             # the rest (L1 item 7)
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
    info = {"n_turbines": N, "square": f"{n} x {n}", "extra": extra,
            "depth_along_wind": max(c[0] for c in cells) + 1, "width_across_wind": max(c[1] for c in cells) + 1,
            "spacing_km": s, "substation_moved_half_spacing": shifted}
    return df, info


# =============================================================================
# 3. Array cable strings (part 2)
# =============================================================================

def orbit_section_length_km(distance_km, water_depth_m):
    """
    ORBIT's length of one array cable section (km): straight distance + 2 x water depth
    (ArraySystemDesign._create_cable_section_lengths: distance x exclusion + 2 x free_cable_length -
    2 x touchdown; no exclusion is set, free_cable_length = water depth and touchdown = 0 for fixed-
    bottom turbines up to 60 m depth). Used for the cost of the strings (DECISION 2026-12-29, user).
    """
    if water_depth_m > 60:
        raise ValueError(f"water depth {water_depth_m} m > 60 m: ORBIT then adds a touchdown distance, "
                         "orbit_section_length_km has to follow (layout_setup.py)")
    return distance_km + 2.0 * water_depth_m / 1000.0


def string_cable_costs(per_string, P_MW, cables, cable_settings):
    """
    Cable and cost per km (EUR 2025) of a section by the number of turbines behind it (1 ..
    per_string): the smallest cable that carries them (required_cable) and its Lundberg (2003) cost
    x lundberg_cost > eur_2003_to_eur_2025 (empty = 1, as orbit_setup.thesis_array_cables).
    Returns {n_behind: (cable name, EUR per km)}.
    """
    cost = cable_settings["lundberg_cost"]
    to_2025 = cost.get("eur_2003_to_eur_2025")
    to_2025 = 1.0 if to_2025 is None else float(to_2025)
    out = {}
    for n in range(1, per_string + 1):
        name, _ = required_cable(n, P_MW, cables, cable_settings["rated_voltage_kV"], cable_settings["power_factor"])
        out[n] = (name, lundberg_cost_per_km(cables[name]["current_capacity"], cost) * to_2025)
    return out


TIE_TOL_KM = 1e-5      # 1 cm: two distances closer than this are equal (DECISION 2026-12-30, user; a
                       # technical tolerance, not from the literature: positions are rounded to 1 mm,
                       # so equal grid distances differ by up to ~1 mm in the computer)
CROSSING_PENALTY = 1e9 # M3 of Cazzaro et al. (2020), Sect. 2.3, step 5 (EUR per crossing)


def cazzaro_sweep(df, wind_from_deg, per_string, costs, water_depth_m):
    """
    String and order of every turbine (Sweep multistart of Cazzaro et al. 2020 with a nearest-
    neighbour chain per group, see the header), written into df (a copy). costs: string_cable_costs.

    Returns:
        tuple: (DataFrame: df with string (0, 1, ...) and order (0 = next to the substation),
                dict: the kept try: direction, start turbine, tries, cost EUR 2025, ORBIT length km,
                crossings, score)
    """
    df = df.copy()
    oss = df[df["id"] == df["substation_id"]].iloc[0]
    t = df[df["id"] != df["substation_id"]]
    ids = t["id"].tolist()
    o = (float(oss["longitude"]), float(oss["latitude"]))
    xy = [(float(x), float(y)) for x, y in zip(t["longitude"], t["latitude"])]
    dx = np.array([p[0] - o[0] for p in xy])
    dy = np.array([p[1] - o[1] for p in xy])
    bearing = np.round(np.degrees(np.arctan2(dx, dy)) % 360.0, 7)               # clockwise from north
    dist = np.hypot(dx, dy)
    N = len(xy)

    def section(a, b):                                                         # (length km ORBIT, (a, b))
        return orbit_section_length_km(math.hypot(b[0] - a[0], b[1] - a[1]), water_depth_m)

    def nearest_first(here, left):
        """Turbines of `left` (in sweep order) from the nearest to the farthest to `here` (ORBIT section
        length); distances within TIE_TOL_KM are equal, then the first in sweep order comes first."""
        left, out = list(left), []
        while left:
            d = [section(here, xy[k]) for k in left]
            i = next(i for i, L in enumerate(d) if L <= min(d) + TIE_TOL_KM)
            out.append(left.pop(i))
        return out

    def crosses(a, b, secs):
        """Section a-b crosses or overlaps a section of secs, or runs over a turbine (DECISION 2026-12-30)."""
        return (any(_segments_cross(a, b, p, q) for p, q in secs)
                or any(_passes_over(a, b, p) for p in xy))

    def chain_result(group, chain):
        """(cost EUR, length km, order, sections) of a chain from the substation."""
        here, secs, cost, length = o, [], 0.0, 0.0
        for pos, k in enumerate(chain):
            L = section(here, xy[k])
            cost += L * costs[len(group) - pos][1]                             # cable for the turbines behind
            length += L
            secs.append((here, xy[k]))
            here = xy[k]
        return cost, length, tuple(chain), secs

    def nn_chain(group, placed):
        """
        Nearest-neighbour chain of a group (in sweep order) with step back (DECISION 2026-12-30, user,
        "way 1"): substation -> the group's turbine nearest to it (fixed), then from the last
        connected turbine -> the nearest one not yet connected. If a section would cross (see
        crosses; sections of this chain and of the groups placed before), step back and try the
        next nearest, and so on: the first crossing-free chain in nearest-neighbour order. If there
        is none, the plain nearest-neighbour chain (its crossings get the penalty).
        """
        first = nearest_first(o, group)[0]
        plain = [first]
        while len(plain) < len(group):
            plain.append(nearest_first(xy[plain[-1]], [k for k in group if k not in plain])[0])

        def search(chain, secs):
            if len(chain) == len(group):
                return chain
            here = xy[chain[-1]]
            for k in nearest_first(here, [k for k in group if k not in chain]):
                if not crosses(here, xy[k], secs):
                    found = search(chain + [k], secs + [(here, xy[k])])
                    if found:
                        return found
            return None

        ok = not crosses(o, xy[first], placed)
        found = search([first], placed + [(o, xy[first])]) if ok else None
        return chain_result(group, found or plain)

    starts = sorted(range(N), key=lambda k: ((bearing[k] - wind_from_deg) % 360.0, dist[k]))
    best, seen, n_tries = None, set(), 0
    for direction in (1, -1):                                                  # clockwise, anticlockwise
        for k0 in starts:
            angle = (direction * (bearing - bearing[k0])) % 360.0
            order = tuple(sorted(range(N), key=lambda j: (angle[j], dist[j])))
            if order in seen:                                                  # same groups as an earlier try
                continue
            seen.add(order)
            n_tries += 1
            secs, picked, cost, length = [], [], 0.0, 0.0
            for g in range(0, N, per_string):
                c, L, chain, s = nn_chain(order[g:g + per_string], secs)
                cost, length = cost + c, length + L
                picked.append(chain)
                secs += s
            # crossings of the try: every pair of sections that cross or overlap + every section
            # over a turbine that is not one of its ends (DECISION 2026-12-30, user)
            crossings = sum(_segments_cross(*secs[i], *secs[j])
                            for i in range(len(secs)) for j in range(i + 1, len(secs)))
            crossings += sum(_passes_over(a, b, p) for a, b in secs for p in xy)
            score = cost + CROSSING_PENALTY * crossings                        # Cazzaro et al., Sect. 2.3, step 5
            if best is None or score < best["score"] - 1e-6:                   # ties: the first try is kept
                best = {"direction": "clockwise" if direction == 1 else "anticlockwise", "start": ids[k0],
                        "crossings": crossings, "cost_eur": cost, "length_km": length, "score": score,
                        "chains": picked}
    string = np.zeros(N, dtype=int)
    order_in = np.zeros(N, dtype=int)
    for s_i, chain in enumerate(best["chains"]):
        for pos, k in enumerate(chain):
            string[k], order_in[k] = s_i, pos
    df["string"] = df["string"].astype(object)
    df["order"] = df["order"].astype(object)
    df.loc[t.index, "string"] = string
    df.loc[t.index, "order"] = order_in
    best["tries"] = n_tries
    best.pop("chains")
    return df, best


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


def _passes_over(a, b, p, tol=TIE_TOL_KM):
    """
    True if section a-b runs over turbine p (p within tol of the section, not at one of its ends).
    ADDED 2026-12-30 (user): counted as a crossing.
    """
    L = math.hypot(b[0] - a[0], b[1] - a[1])
    if L <= tol or math.hypot(p[0] - a[0], p[1] - a[1]) <= tol or math.hypot(p[0] - b[0], p[1] - b[1]) <= tol:
        return False
    along = ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / L
    return 0.0 < along < L and abs(_cross(a, b, p)) / L <= tol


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


def cables_over_turbines(df):
    """Cable sections over a turbine that is not one of their ends: [((string, order), turbine id, (x, y))]."""
    t = df[df["id"] != df["substation_id"]]
    pts = [(r["id"], (float(r["longitude"]), float(r["latitude"]))) for _, r in t.iterrows()]
    return [((s, o_), k, p) for s, o_, a, b in cable_sections(df) for k, p in pts
            if _passes_over((float(a[0]), float(a[1])), (float(b[0]), float(b[1])), p)]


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

def build(P_MW, n_turbines, rotor_diameter_m, settings, raw_weather, period, cables=None, water_depth_m=None):
    """
    Thesis layout of one size -> LAYOUT_FILE. Returns (DataFrame, info) or (None, None) when
    thesis_layout > method is 'orbit' (ORBIT grid, as before 2026-12-25). cables ({name: specs},
    array_cables > cables) and water_depth_m: CHANGED 2026-12-29 (L1 items 2 and 3), needed for the
    cost of the strings (cazzaro_sweep).
    """
    check_settings(settings)
    if settings["method"] == "orbit":
        return None, None
    direction, share = dominant_wind_direction(
        raw_weather, settings["wind_direction_column"], int(settings["wind_rose_sectors"]),
        period["operation_start_year"], period["operation_end_year"])
    df, info = farm_layout(n_turbines, settings["farm_area_km2"], settings["spacing"], direction)
    if cables_thesis(settings):
        if cables is None or water_depth_m is None:
            raise ValueError("thesis array cables: build needs cables and water_depth_m (cost of the strings)")
        ac = settings["array_cables"]
        per = int(ac["turbines_per_string"])
        costs = string_cable_costs(per, P_MW, cables, ac)
        df, best = cazzaro_sweep(df, direction, per, costs, water_depth_m)
        crossings = [f"string {a[0]} order {a[1]} x string {b[0]} order {b[1]}" for a, b in cable_crossings(df)]
        crossings += [f"string {s[0]} order {s[1]} over turbine {k}" for s, k, _ in cables_over_turbines(df)]
        info.update({"strings": int(math.ceil(n_turbines / per)), "turbines_per_string": per,
                     "string_method": "Sweep multistart, Cazzaro et al. (2020), nearest-neighbour chain per group",
                     "sweep_tries": best["tries"], "sweep_direction": best["direction"],
                     "sweep_start_turbine": best["start"],
                     "array_cable_cost_meur_2025": round(best["cost_eur"] / 1e6, 3),
                     "array_cable_length_km": round(best["length_km"], 3),
                     "last_string": n_turbines - per * (math.ceil(n_turbines / per) - 1),
                     "crossings": crossings})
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
