# =============================================================================
# run_wombat_export.py — Everything the thesis model has for a WOMBAT O&M run
# =============================================================================
# Collects, for every input of NREL's WOMBAT (offshore wind O&M simulation),
# what the thesis model already has, where it comes from and what is missing,
# and writes it to ONE file: 07_outputs/export_for_wombat.yaml.
#
# Every item:  value / unit / status / source / note
#   AVAILABLE         in the model and usable as it is
#   NEEDS ADJUSTMENT  in the model in another form (unit, currency, height,
#                     aggregation, placeholder): raw value + the adjustment in note
#   NOT AVAILABLE     value: null (never filled with defaults or literature)
#
# Literature O&M data (failure rates, repair times and costs; Carroll et al.)
# come from 01_inputs/test_wombat.yaml when it exists.
#
# Read only: reads the saved results (03_intermediate_results/,
# 07_outputs/capacity_factor_results.csv) and the input files; calls only
# calculation functions (capacity factor power curve, 05_economic cost tables).
# Does not run the pipeline, ORBIT or the LCA.
#
# Run: python 06_run_model/run_wombat_export.py   (after run_all.py)
# =============================================================================

import sys
sys.dont_write_bytecode = True    # no __pycache__ from this script or what it imports

import datetime
import importlib
import math
import os
import re

import numpy as np
import pandas as pd
import yaml

# Repo root: to load 02_upscaling and 05_economic (folder names start with a digit)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
up = importlib.import_module("02_upscaling")
costs_mod = importlib.import_module("05_economic.costs")


# =============================================================================
# Paths
# =============================================================================

def _p(*parts):
    return os.path.join(ROOT, *parts)


UPSCALED_FILE    = _p("03_intermediate_results", "upscaled_turbines.yaml")
ORBIT_FILE       = _p("03_intermediate_results", "export_from_orbit.yaml")
CF_RESULTS_FILE  = _p("07_outputs", "capacity_factor_results.csv")
OTHER_INPUTS     = _p("01_inputs", "other_inputs.yaml")
BASELINE_FILE    = _p("01_inputs", "baseline_turbine_15MW.yaml")
REAL_22_FILE     = _p("01_inputs", "real_turbine_22MW.yaml")
CF_INPUTS_FILE   = _p("01_inputs", "capacity_factor", "capacity_factor_inputs.yaml")
ORBIT_PARAMS     = _p("08_Orbit", "thesis", "orbit_parameters.yaml")
RUN_ORBIT        = _p("08_Orbit", "thesis", "run_orbit.py")
ORBIT_THESIS_DIR = _p("08_Orbit", "thesis")
VESSEL_DIRS      = (_p("08_Orbit", "thesis", "library", "vessels"), _p("08_Orbit", "library", "vessels"))
LCA_CONFIG       = _p("04_environmental", "inputs", "config.yaml")
LCA_CODES        = _p("04_environmental", "inputs", "inventory_codes.yaml")
LCA_MASSES       = _p("04_environmental", "inventory_masses.py")
UNIT_COSTS       = _p("05_economic", "unit_costs.yaml")
TEST_WOMBAT      = _p("01_inputs", "test_wombat.yaml")
OUTPUT_FILE      = _p("07_outputs", "export_for_wombat.yaml")

AVAILABLE, ADJUST, MISSING = "AVAILABLE", "NEEDS ADJUSTMENT", "NOT AVAILABLE"
STATUSES = (AVAILABLE, ADJUST, MISSING)

KW_PER_MW = 1000.0

# WOMBAT turbine subassemblies -> thesis components (COMPONENT_MASSES_KG).
# DRAFT mapping proposed by this export (not part of the thesis model).
SUBASSEMBLY_MAP = {
    "power_converter":        [],
    "electrical_system":      ["1.12 Misc Equipment (Nacelle)"],
    "hydraulic_pitch_system": ["1.2 Hub (Rotor)"],
    "yaw_system":             ["1.11 Yaw System (Nacelle)"],
    "rotor_blades":           ["1.1 Blades (Rotor)"],
    "generator":              ["1.7 Generator Stator (Nacelle)", "1.8 Generator Rotor (Nacelle)"],
    "supporting_structure":   ["1.13 Tower", "1.9 Bedplate (Nacelle)", "1.6 Turret (Nacelle)"],
    "drive_train":            ["1.3 Main Shaft (Nacelle)", "1.4 TDO Shaft Bearing (Nacelle)",
                               "1.5 SRB Shaft Bearing (Nacelle)"],
}

MAINTENANCE_FIELDS = ("description", "time", "materials", "service_equipment", "frequency")
# Failure severity levels of test_wombat.yaml (Carroll cost categories) -> WOMBAT level
FAILURE_LEVELS = {"minor_repair": 1, "major_repair": 2, "major_replacement": 3}
FAILURE_FIELDS = ("scale", "shape", "time", "materials", "service_equipment", "operation_reduction",
                  "replacement", "level", "description")
VESSEL_CREW_FIELDS = ("day_rate", "n_day_rate", "hourly_rate", "n_hourly_rate")

# Repo search for O&M data (failure rates, repair, maintenance, fixed O&M costs)
SEARCH_PATTERNS = {
    "failure / repair / maintenance data":
        r"failure rate|\bfailures?\b|\bmttr\b|\bmtbf\b|repair time|repair cost|maintenance interval|"
        r"maintenance cost|weibull_scale_factor",
    "fixed O&M costs":
        r"insurance|\blease|operations_management|operating_facilities|fixed[_ ]costs?|\bopex\b",
    "inflation / exchange rate factor":
        r"inflation|exchange[_ ]rate|usd[_ ]?to[_ ]?eur|eur[_ ]?per[_ ]?usd|\bfx\b|\bcpi\b",
    "soft costs (development, contingency, financing)":
        r"soft costs?|contingency|financing|development cost",
}
SEARCH_EXTENSIONS = (".py", ".yaml", ".yml", ".md", ".txt", ".csv", ".ipynb")
SEARCH_SKIP_DIRS = {".git", "__pycache__", ".cache", ".ipynb_checkpoints"}


# =============================================================================
# Helpers
# =============================================================================

def rel(path):
    """Path relative to the repo root, with forward slashes."""
    return os.path.relpath(path, ROOT).replace("\\", "/")


def src(path, *keys):
    """Source text: 'file > key > key'."""
    return " > ".join([rel(path), *[str(k) for k in keys]])


def clean(x):
    """numpy -> python types, floats rounded (readable YAML)."""
    if isinstance(x, dict):
        return {str(k): clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (float, np.floating)):
        return None if math.isnan(float(x)) else round(float(x), 4)
    if isinstance(x, np.bool_):
        return bool(x)
    return x


def item(value, unit, status, source, note=""):
    """One WOMBAT input."""
    if status not in STATUSES:
        raise ValueError(f"Unknown status {status}")
    if status == MISSING and value is not None:
        raise ValueError("NOT AVAILABLE items must have value: null")
    return {"value": clean(value), "unit": unit, "status": status, "source": source, "note": note}


def missing(unit, note="", source="not in the thesis model"):
    return item(None, unit, MISSING, source, note)


def load_yaml(path):
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def read_text(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def comment_of(path, key):
    """Inline comment of the first line of a YAML file that starts with key (after spaces)."""
    for line in read_text(path).splitlines():
        if line.strip().startswith(key) and "#" in line:
            return line.split("#", 1)[1].strip()
    return None


def search_repo(pattern):
    """
    Files (repo-relative) with a case-insensitive match of pattern. Skips the
    original ORBIT package (only 08_Orbit/thesis is searched), this script and
    its output.
    """
    rx = re.compile(pattern, re.IGNORECASE)
    skip_files = {os.path.abspath(__file__), OUTPUT_FILE}
    hits = {}
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SEARCH_SKIP_DIRS]
        r = rel(dirpath)
        if r.startswith("08_Orbit") and not (r == "08_Orbit" or r.startswith("08_Orbit/thesis")):
            dirnames[:] = []
            continue
        for name in filenames:
            path = os.path.join(dirpath, name)
            if not name.endswith(SEARCH_EXTENSIONS) or path in skip_files or r == "08_Orbit":
                continue
            if os.path.getsize(path) > 5_000_000:     # weather file
                continue
            try:
                lines = read_text(path).splitlines()
            except UnicodeDecodeError:
                continue
            found = [i + 1 for i, line in enumerate(lines) if rx.search(line)]
            if found:
                hits[rel(path)] = found[:5]
    return hits


def search_note(label):
    """One-line result of the repo search for a SEARCH_PATTERNS group."""
    hits = SEARCH_RESULTS[label]
    if not hits:
        return f"Repo search ({label}): no match."
    files = "; ".join(f"{f} (lines {', '.join(map(str, ln))})" for f, ln in hits.items())
    return f"Repo search ({label}) matches in: {files} — not used as values by this export."


# =============================================================================
# Load the saved results and inputs
# =============================================================================

def load_all():
    data = {
        "upscaled":     load_yaml(UPSCALED_FILE),
        "orbit":        load_yaml(ORBIT_FILE),
        "other":        load_yaml(OTHER_INPUTS),
        "orbit_params": load_yaml(ORBIT_PARAMS),
        "lca_config":   load_yaml(LCA_CONFIG),
        "lca_codes":    load_yaml(LCA_CODES),
        "unit_costs":   costs_mod.load_unit_costs(UNIT_COSTS),
        "techs":        costs_mod.load_technical_outputs(),
        "cf":           pd.read_csv(CF_RESULTS_FILE),
        "om":           load_yaml(TEST_WOMBAT) if os.path.isfile(TEST_WOMBAT) else None,
    }
    weather_rel = data["orbit_params"]["thesis_weather"]["file"]
    data["weather_path"] = os.path.join(ORBIT_THESIS_DIR, weather_rel)
    data["weather"] = pd.read_csv(data["weather_path"])
    return data


def vessel_file(name):
    """ORBIT vessel file: thesis library first, then the ORBIT library (as ORBIT does)."""
    for d in VESSEL_DIRS:
        path = os.path.join(d, f"{name}.yaml")
        if os.path.isfile(path):
            return path
    return None


# =============================================================================
# A. Project configuration
# =============================================================================

def farm_project(d):
    farm = d["other"]["FARM"]
    w = d["weather"]
    years = pd.to_datetime(w["datetime"]).dt.year
    weather_file = rel(d["weather_path"])
    site = d["orbit_params"]["site"]
    return {
        "name": missing("-", "No project name in the model; choose one for the WOMBAT config."),
        "project_lifetime": item(farm["project_lifetime_y"], "years", AVAILABLE,
                                 src(OTHER_INPUTS, "FARM", "project_lifetime_y")),
        "start_year": item(int(years.min()), "year", ADJUST, f"{weather_file} > datetime (first year)",
                           "WOMBAT simulates start_year..end_year of the weather file. The file covers "
                           f"{years.min()}-{years.max()} ({years.nunique()} years) and the lifetime is "
                           f"{farm['project_lifetime_y']} years: choose the years to simulate."),
        "end_year": item(int(years.max()), "year", ADJUST, f"{weather_file} > datetime (last year)",
                         "See start_year."),
        "weather": item(weather_file, "-", ADJUST, src(ORBIT_PARAMS, "thesis_weather", "file"),
                        "Columns must be renamed to datetime, windspeed, waveheight and one wind height "
                        "chosen or extrapolated (see B_weather)."),
        "layout": missing("-", "No WOMBAT layout file (see C_layout in each turbine size)."),
        "layout_coords": missing("-", f"No coordinates in the model. ORBIT uses a '{d['orbit_params']['plant']['layout']}' "
                                      "layout with spacing in rotor diameters, so 'distance' would fit if a "
                                      "layout were generated.", src(ORBIT_PARAMS, "plant", "layout")),
        "workday_start": missing("h"),
        "workday_end": missing("h"),
        "inflation_rate": missing("-", search_note("inflation / exchange rate factor")),
        "port_distance": item(site["distance"], "km", ADJUST, src(ORBIT_PARAMS, "site", "distance"),
                              "ORBIT installation port -> site distance (PLACEHOLDER, special course). "
                              "WOMBAT needs the O&M port distance."),
        "service_equipment": missing("-", "No O&M vessel fleet in the model (see F_service_equipment)."),
        "fixed_costs": missing("-", "See H_fixed_costs."),
        "random_seed": missing("-", "Choose one for reproducible WOMBAT runs."),
    }


def size_project(d, P, tech, label):
    t = rel(TECH_PATHS[P])
    return {
        "project_capacity": item(tech["TOTAL_FARM_SIZE_MW"], "MW", AVAILABLE, f"{t} > TOTAL_FARM_SIZE_MW",
                                 "N_TURBINES x P (whole turbines)."),
        "n_turbines": item(tech["N_TURBINES"], "-", AVAILABLE, f"{t} > N_TURBINES"),
        "layout": missing("-", "Per-turbine layout file not available (see C_layout)."),
    }


# =============================================================================
# B. Weather
# =============================================================================

def wind_heights(columns):
    """{height_m: column} of the windspeed_<h>m columns."""
    out = {}
    for c in columns:
        m = re.fullmatch(r"windspeed_(\d+(?:\.\d+)?)m", c)
        if m:
            out[float(m.group(1))] = c
    return dict(sorted(out.items()))


def implied_shear(w):
    """Power-law exponent from the means of the lowest and highest wind columns, or None."""
    h = wind_heights(w.columns)
    if len(h) < 2:
        return None, None
    (h1, c1), (h2, c2) = list(h.items())[0], list(h.items())[-1]
    return math.log(w[c2].mean() / w[c1].mean()) / math.log(h2 / h1), (h1, h2)


def farm_weather(d):
    w, path = d["weather"], rel(d["weather_path"])
    dt = pd.to_datetime(w["datetime"])
    steps = dt.diff().dropna().value_counts()
    alpha, (h1, h2) = implied_shear(w)
    site_alpha = d["other"]["SITE"]["shear_exponent"]
    summary = {
        "file": path,
        "first_hour": str(dt.min()),
        "last_hour": str(dt.max()),
        "n_hours": len(w),
        "time_step_h": steps.index[0].total_seconds() / 3600 if len(steps) else None,
        "irregular_time_steps": int(len(steps) - 1),
        "columns": list(w.columns),
        "mean_values": {c: w[c].mean() for c in w.columns if c != "datetime"},
        "missing_values": {c: int(w[c].isna().sum()) for c in w.columns},
    }
    return {
        "hourly_weather": item(summary, "-", ADJUST, path,
                               "WOMBAT needs columns datetime, windspeed, waveheight with ONE windspeed "
                               "column (used for power and for vessel limits): rename and pick or "
                               "extrapolate one height (hub height per size in B_weather of each size)."),
        "wind_heights_available": item(list(wind_heights(w.columns)), "m", AVAILABLE, f"{path} > column names"),
        "shear_exponent_inputs": item(site_alpha, "-", ADJUST, src(OTHER_INPUTS, "SITE", "shear_exponent"),
                                      "INNWIND placeholder used by the capacity factor; differs from the value "
                                      "implied by the weather file."),
        "shear_exponent_weather_file": item(alpha, "-", ADJUST, f"{path} > windspeed columns",
                                            f"alpha = ln(mean U{h2:g} / mean U{h1:g}) / ln({h2:g} / {h1:g}), "
                                            "from long-term means (not fitted hour by hour)."),
    }


def size_weather(d, P, size, label):
    w = d["weather"]
    hub = size["hub_height_m"]
    alpha, (h1, h2) = implied_shear(w)
    col = wind_heights(w.columns)[h2]
    hub_mean = w[col].mean() * (hub / h2) ** alpha
    return {
        "hub_height": item(hub, "m", AVAILABLE, src(UPSCALED_FILE, label, "SIZE", "hub_height_m")),
        "windspeed_hub_mean_estimate": item(hub_mean, "m/s", ADJUST, f"{rel(d['weather_path'])} > {col}",
                                            f"mean({col}) x (hub / {h2:g})^alpha with the alpha implied by the "
                                            "file; WOMBAT needs the full hourly series extrapolated the same way."),
    }


# =============================================================================
# C. Layout
# =============================================================================

def size_layout(d, P, size, label, orbit):
    a = orbit["ARRAY_CABLES"]
    plant = d["orbit_params"]["plant"]
    D = size["rotor_diameter_m"]
    base = f"{rel(ORBIT_FILE)} > {label} > ARRAY_CABLES"
    note_layout = ("Not in the saved ORBIT export; could come from ORBIT ArraySystemDesign.create_layout_df() "
                   "if run_orbit.py were extended.")
    out = {
        "n_turbines": item(orbit["GENERAL"]["n_turbines_orbit"], "-", AVAILABLE,
                           f"{rel(ORBIT_FILE)} > {label} > GENERAL > n_turbines_orbit"),
        "n_substations": missing("-", "ORBIT OffshoreSubstationDesign result not exported by run_orbit.py."),
        "layout_type": item(plant["layout"], "-", AVAILABLE, src(ORBIT_PARAMS, "plant", "layout")),
        "num_strings": item(a["num_strings"], "-", AVAILABLE, f"{base} > num_strings"),
        "num_full_strings": item(a["num_full_strings"], "-", AVAILABLE, f"{base} > num_full_strings"),
        "turbines_per_full_string": item(a["turbines_per_full_string"], "-", AVAILABLE,
                                         f"{base} > turbines_per_full_string"),
        "array_cable_total_length": item(a["total_length_km"], "km", AVAILABLE, f"{base} > total_length_km"),
        "array_cable_length_by_type": item({n: c["length_km"] for n, c in a["cables"].items()}, "km", AVAILABLE,
                                           f"{base} > cables > <type> > length_km"),
        "turbine_spacing": item(plant["turbine_spacing"], "rotor diameters", AVAILABLE,
                                src(ORBIT_PARAMS, "plant", "turbine_spacing"),
                                f"= {plant['turbine_spacing'] * D / 1000:.3f} km with D = {D:.1f} m (spacing x D / 1000)."),
        "row_spacing": item(plant["row_spacing"], "rotor diameters", AVAILABLE,
                            src(ORBIT_PARAMS, "plant", "row_spacing"),
                            f"= {plant['row_spacing'] * D / 1000:.3f} km with D = {D:.1f} m."),
    }
    for field in ("id", "substation_id", "name", "type", "longitude_latitude_or_x_y", "string", "order",
                  "distance", "subassembly", "upstream_cable"):
        out[field] = missing("-" if field != "distance" else "km", note_layout)
    return out


# =============================================================================
# D. Turbine
# =============================================================================

def component_costs(tech, unit_costs):
    """{component: EUR per turbine} from 05_economic cost_table (per_kg and generator lines)."""
    lines = costs_mod.cost_table(tech, unit_costs)
    lines = lines[lines["basis"] != "per_kw"]
    return lines.groupby("component")["cost_per_turbine"].sum().to_dict()


def maintenance_block(name):
    note = (f"No maintenance data for {name} in the model (01_inputs/test_wombat.yaml only has a whole-turbine "
            "annual service, see annual_service_reference_21). Possible source: WOMBAT default library. "
            + search_note("failure / repair / maintenance data"))
    return {f: missing("-", note) for f in MAINTENANCE_FIELDS}


FAILURE_UNITS = {"scale": "years", "shape": "-", "time": "h", "materials": "EUR", "operation_reduction": "-",
                 "replacement": "true/false", "level": "-", "description": "-", "service_equipment": "-"}


def carroll_level(om, groups, level):
    """
    One severity level for a set of Carroll groups: failure rates added,
    repair time / material cost / technicians weighted by the failure rate.

    Returns:
        dict: rate, time_h, cost_EUR, technicians (None when no rate or no value)
    """
    data = om["SUBASSEMBLIES"]
    rate = sum(data[g]["failure_rate"][level] for g in groups)

    def weighted(key):
        pairs = [(data[g]["failure_rate"][level], data[g][key].get(level)) for g in groups]
        pairs = [(r, v) for r, v in pairs if v is not None and r > 0]
        w = sum(r for r, _ in pairs)
        return sum(r * v for r, v in pairs) / w if w > 0 else None
    return {"rate": rate, "time_h": weighted("repair_time_h"), "cost_EUR": weighted("material_cost_EUR"),
            "technicians": weighted("technicians")}


def failure_block(name, om, label):
    """Failures of one WOMBAT subassembly: one block per severity level (test_wombat.yaml)."""
    groups = (om or {}).get("WOMBAT_MAPPING", {}).get(name) or []
    if not groups:
        why = ("01_inputs/test_wombat.yaml not found" if om is None else
               f"no Carroll group mapped to {name} in {rel(TEST_WOMBAT)} > WOMBAT_MAPPING"
               + (f" (Gearbox: {om.get('NOT_MAPPED', {}).get('Gearbox')})" if name == "drive_train" else ""))
        note = f"No failure data for {name}: {why}. " + search_note("failure / repair / maintenance data")
        return {lvl: {f: missing(FAILURE_UNITS[f], note) for f in FAILURE_FIELDS} for lvl in FAILURE_LEVELS}

    src_sub = f"{rel(TEST_WOMBAT)} > SUBASSEMBLIES > {', '.join(groups)}"
    how = " Groups combined: rates added, values weighted by failure rate." if len(groups) > 1 else ""
    applic = f"Carroll et al.: 2-4 MW geared offshore turbines; not scaled to the {label} direct-drive turbine."
    vessels = om.get("SERVICE_EQUIPMENT_BY_LEVEL", {})

    def val(v, unit, key, lvl, note):
        source = f"{src_sub} > {key} > {lvl}"
        if v is None:
            return item(None, unit, ADJUST, source, "No value at this level (lambda = 0 or blank in the paper). " + applic)
        return item(v, unit, ADJUST, source, note + how + " " + applic)

    out = {}
    for lvl, number in FAILURE_LEVELS.items():
        c = carroll_level(om, groups, lvl)
        rate_src = f"{src_sub} > failure_rate > {lvl}"
        if c["rate"] > 0:
            scale = item(1 / c["rate"], "years", ADJUST, rate_src,
                         f"scale = 1 / lambda (lambda = {c['rate']:.3f} failures/turbine/year), valid only with "
                         f"shape = 1 (constant failure rate).{how} {applic}")
        else:
            scale = item(None, "years", ADJUST, rate_src,
                         f"lambda = 0 in Carroll: no failures at this level; leave the level out in WOMBAT. {applic}")
        if vessels.get(lvl):
            vessel = item(vessels[lvl], "-", ADJUST, f"{rel(TEST_WOMBAT)} > SERVICE_EQUIPMENT_BY_LEVEL > {lvl}",
                          "Vessels of the expert inputs quoted by Carroll (Table 1, Dinwoodie et al. 2015). WOMBAT "
                          "codes: CTV = CTV, HLV ~ LCN (assumption); FSV has no direct WOMBAT code.")
        else:
            vessel = missing("-", f"No vessel for {lvl} in {rel(TEST_WOMBAT)}.")
        out[lvl] = {
            "description": item(f"{lvl.replace('_', ' ')} (Carroll cost category: material cost "
                                f"{om['SOURCE']['cost_categories_EUR'][lvl]} EUR)", "-", AVAILABLE,
                                f"{rel(TEST_WOMBAT)} > SOURCE > cost_categories_EUR > {lvl}"),
            "level": item(number, "-", AVAILABLE, f"{rel(TEST_WOMBAT)} (order of the Carroll cost categories)",
                          "1 = minor repair, 2 = major repair, 3 = major replacement."),
            "failure_rate": item(c["rate"], "failures/turbine/year", ADJUST, rate_src,
                                 "Raw value behind scale (not a WOMBAT field)." + how + " " + applic),
            "scale": scale,
            "shape": missing("-", "Carroll gives constant failure rates, no Weibull shape; shape = 1 is implied if "
                                  "scale = 1 / lambda is used.", f"{rel(TEST_WOMBAT)} > SUBASSEMBLIES"),
            "time": val(c["time_h"], "h", "repair_time_h", lvl,
                        "Time technicians spend in the turbine (no travel or waiting)."),
            "materials": val(c["cost_EUR"], "EUR", "material_cost_EUR", lvl,
                             "Material cost only, EUR of an unstated year (paper 2015): convert to the thesis "
                             "currency (EUR 2025)."),
            "n_technicians": val(c["technicians"], "-", "technicians", lvl,
                                 "Not a WOMBAT failure field: sets the crew (labour cost) of the repair."),
            "service_equipment": vessel,
            "operation_reduction": missing("-", "Fraction of power lost while failed (1 = turbine stopped); not in "
                                                "Carroll et al."),
            "replacement": item(lvl == "major_replacement", "true/false", ADJUST,
                                f"{rel(TEST_WOMBAT)} > SOURCE > cost_categories_EUR",
                                "Interpretation: Carroll's categories are by material cost; only 'major replacement' "
                                "is read as a replacement."),
        }
    return out


def size_turbine(d, P, size, label, tech, orbit):
    uc = d["unit_costs"]
    cur = f"{uc['currency']} {uc['price_year']}"
    t = rel(TECH_PATHS[P])
    summ = costs_mod.cost_summary(tech, uc)
    not_costed = costs_mod.not_costed_table(tech, uc)
    per_kw_lines = costs_mod.cost_table(tech, uc).query("basis == 'per_kw'")
    comp_cost = component_costs(tech, uc)

    # Power curve with the thesis function (01_inputs/capacity_factor)
    cfp = up.upscaling.capacity_factor_package()
    cf_in = cfp.load_cf_inputs()
    turbine = cfp.turbine_from_size(size, cf_in)
    speeds = np.arange(0.0, turbine.cut_out + 1.0 + 1e-9, 0.5)
    pc = cfp.power_curve(turbine, speeds, cf_in.site.air_density)
    curve = [[float(u), round(float(p), 1)] for u, p in zip(speeds, pc["p_el_kW"])]

    out = {
        "capacity_kw": item(size["rated_power_MW"] * KW_PER_MW, "kW", AVAILABLE,
                            src(UPSCALED_FILE, label, "SIZE", "rated_power_MW"), "rated_power_MW x 1000"),
        "capex_kw": item(summ["cost_per_kW"], f"{cur}/kW", ADJUST,
                         "05_economic/costs.py > cost_summary() (unit_costs.yaml x technical_output masses)",
                         f"Turbine only, {cur}. Not costed (no unit cost): "
                         + ", ".join(f"{r.component}{' ' + r.material if r.material else ''} "
                                     f"{r.kg_per_turbine / 1000:,.1f} t" for r in not_costed.itertuples())
                         + f" — total {summ['not_costed_kg_per_turbine'] / 1000:,.1f} t per turbine not in the cost. "
                         "WOMBAT currency/year must match the other costs (ORBIT is USD 2024)."),
        "capex_per_kw_items": item({r.component: r.cost_per_turbine for r in per_kw_lines.itertuples()},
                                   f"{cur} per turbine", AVAILABLE, rel(UNIT_COSTS) + " > per_kw",
                                   "Electrical and controls, priced per kW (included in capex_kw)."),
        "power_curve": item(curve, "[m/s, kW]", ADJUST,
                            "01_inputs/capacity_factor/power_curve.py > power_curve() with "
                            f"{rel(CF_INPUTS_FILE)} > POWER_CURVE and the SIZE of {label}",
                            "Generic INNWIND curve (Cp_max up to rated, drivetrain efficiency, cut-out "
                            f"{turbine.cut_out:g} m/s), electrical power at hub height. WOMBAT needs a CSV "
                            "with columns windspeed_ms, power_kw."),
        "rotor_diameter": item(size["rotor_diameter_m"], "m", AVAILABLE,
                               src(UPSCALED_FILE, label, "SIZE", "rotor_diameter_m")),
        "hub_height": item(size["hub_height_m"], "m", AVAILABLE, src(UPSCALED_FILE, label, "SIZE", "hub_height_m")),
        "rated_wind_speed": item(size["rated_wind_speed_m_s"], "m/s", AVAILABLE,
                                 src(UPSCALED_FILE, label, "SIZE", "rated_wind_speed_m_s"),
                                 "From the generic power curve (the IEA 15 MW report gives 10.59 m/s)."),
        "subassemblies": {},
    }

    mapped = {c for comps in SUBASSEMBLY_MAP.values() for c in comps}
    unmapped = [c for c in tech["COMPONENT_MASSES_KG"] if c not in mapped]
    misc_note = None
    if math.isclose(P, 15):
        misc_note = f"IEA 15 MW baseline split: {comment_of(BASELINE_FILE, '1.12 Misc Equipment')}"
    elif math.isclose(P, 22):
        misc_note = (f"real IEA 22 MW split, not the upscaled turbine: "
                     f"{comment_of(REAL_22_FILE, '1.12 Misc Equipment')}")
    sub_orbit = orbit["COMPONENTS"]["substructure"]

    for sub, comps in SUBASSEMBLY_MAP.items():
        rows = []
        for c in comps:
            rows.append({
                "component": c,
                "mass_kg": tech["COMPONENT_MASSES_KG"][c],
                "materials_kg": tech["COMPONENT_MATERIALS_KG"].get(c, {}),
                "replacement_cost": comp_cost.get(c),
            })
        if sub == "supporting_structure":
            for c, kg in sub_orbit.items():
                rows.append({"component": c, "mass_kg": kg, "materials_kg": {"Steel": kg},
                             "replacement_cost": None})
        note = (f"DRAFT mapping proposed by this export (not in the thesis model). Masses and material mix "
                f"from {t} > COMPONENT_MASSES_KG / COMPONENT_MATERIALS_KG; replacement_cost = unit cost x "
                f"mass from 05_economic cost_table ({cur}, null = no unit cost).")
        if sub == "supporting_structure":
            note += (f" Monopile and transition piece from {rel(ORBIT_FILE)} > {label} > COMPONENTS > "
                     "substructure (100 % steel in the LCA; no unit cost in 05_economic).")
        if sub == "electrical_system":
            note += (f" 1.12 Misc Equipment also holds the power converter, brake, HVAC, platform and cover"
                     f"{' (' + misc_note + ')' if misc_note else ''}. Per-kW 'electrical' cost: see capex_per_kw_items.")
        if comps or sub == "supporting_structure":
            mapping = item(rows, "kg / currency", ADJUST, f"{t} > COMPONENT_MASSES_KG", note)
        else:
            mapping = missing("-", "No separate thesis component: the power converter is part of 1.12 Misc "
                                   f"Equipment{' (' + misc_note + ')' if misc_note else ''}, mapped to electrical_system.")
        out["subassemblies"][sub] = {
            "thesis_components": mapping,
            "maintenance": maintenance_block(sub),
            "failures": failure_block(sub, d["om"], label),
        }
    om = d["om"]
    if om:
        ref = om.get("REFERENCE_21_EXPERT_INPUTS", {})
        ref_note = ("Whole turbine, expert inputs quoted by Carroll et al. (Table 1, Dinwoodie et al. 2015), GBP; "
                    "not per WOMBAT subassembly.")
        extra = {"annual_service": " Could be the scheduled maintenance of the turbine (frequency 1/year).",
                 "manual_reset": " Could be a level-0 failure (restart, no materials)."}
        for key, more in extra.items():
            if key in ref:
                out[f"{key}_reference_21"] = item(ref[key], "h, -, -, 1/year, GBP", ADJUST,
                                                  f"{rel(TEST_WOMBAT)} > REFERENCE_21_EXPERT_INPUTS > {key}",
                                                  ref_note + more)
        not_mapped = {g: {"failure_rate_total": sum(v for k, v in om["SUBASSEMBLIES"][g]["failure_rate"].items()
                                                    if k in FAILURE_LEVELS),
                          "reason": why} for g, why in om.get("NOT_MAPPED", {}).items()}
        out["carroll_groups_not_mapped"] = item(not_mapped, "failures/turbine/year", ADJUST,
                                                f"{rel(TEST_WOMBAT)} > NOT_MAPPED",
                                                "Carroll failures left out of the WOMBAT subassemblies (rate = minor "
                                                "+ major repair + major replacement).")
        out["carroll_no_cost_data_rate"] = item(om["OVERALL_FAILURE_RATE"]["no_cost_data"], "failures/turbine/year",
                                                ADJUST, f"{rel(TEST_WOMBAT)} > OVERALL_FAILURE_RATE > no_cost_data",
                                                "Failures without material cost, not in any severity level above.")
    if unmapped:
        out["unmapped_components"] = item(unmapped, "-", ADJUST, f"{t} > COMPONENT_MASSES_KG",
                                          "Thesis components with no WOMBAT subassembly in the draft mapping.")
    return out


# =============================================================================
# E. Offshore substation and cables
# =============================================================================

def size_electrical(d, P, label, tech, orbit):
    c = orbit["COSTS_USD"]
    o = rel(ORBIT_FILE)
    farm_kw = tech["TOTAL_FARM_SIZE_MW"] * KW_PER_MW
    a, e = orbit["ARRAY_CABLES"], orbit["EXPORT_CABLES"]
    usd = "USD 2024 (ORBIT defaults)"
    cable_mo = lambda kind: {
        "maintenance": {f: missing("-", f"No {kind} maintenance data in the model.") for f in MAINTENANCE_FIELDS},
        "failures": {f: missing("-", f"No {kind} failure data in the model.") for f in FAILURE_FIELDS},
    }
    out = {
        "substation": {
            "n_substations": missing("-", "ORBIT OffshoreSubstationDesign result not exported by run_orbit.py."),
            "capacity_kw": item(farm_kw, "kW", ADJUST, f"{rel(TECH_PATHS[P])} > TOTAL_FARM_SIZE_MW",
                                "Farm capacity (MW x 1000) used as substation rating; the ORBIT substation "
                                "rating and number are not exported."),
            "capex_kw": item(c["offshore_substation"] / farm_kw, "USD/kW", ADJUST,
                             f"{o} > {label} > COSTS_USD > offshore_substation",
                             f"offshore_substation {c['offshore_substation']:,.0f} USD / farm kW. {usd}; "
                             "convert to the thesis currency (EUR 2025)."),
            "maintenance": {f: missing("-", "No transformer / substation maintenance data in the model.")
                            for f in MAINTENANCE_FIELDS},
            "failures": {f: missing("-", "No transformer / substation failure data in the model.")
                         for f in FAILURE_FIELDS},
        },
        "array_cables": {},
        "export_cable": {},
    }
    array_cost_km = c["array_system"] / a["total_length_km"]
    for name, cab in a["cables"].items():
        base = f"{o} > {label} > ARRAY_CABLES > cables > {name}"
        out["array_cables"][name] = {
            "type": item(name, "-", AVAILABLE, base),
            "conductor_size": item(cab["conductor_size_mm2"], "mm2", AVAILABLE, f"{base} > conductor_size_mm2"),
            "rated_voltage": item(cab["rated_voltage_kV"], "kV", AVAILABLE, f"{base} > rated_voltage_kV"),
            "length": item(cab["length_km"], "km", AVAILABLE, f"{base} > length_km", "Whole farm, this type."),
            "mass": item(cab["mass_t"], "t", AVAILABLE, f"{base} > mass_t"),
            "linear_density": item(cab["linear_density_t_per_km"], "t/km", AVAILABLE,
                                   f"{base} > linear_density_t_per_km"),
            "cost_per_km": item(array_cost_km, "USD/km", ADJUST, f"{o} > {label} > COSTS_USD > array_system",
                                f"array_system {c['array_system']:,.0f} USD / total array length "
                                f"{a['total_length_km']:.2f} km: system average, not per cable type. {usd}."),
            **cable_mo("array cable"),
        }
    base = f"{o} > {label} > EXPORT_CABLES"
    out["export_cable"] = {
        "type": item(e["cable"], "-", AVAILABLE, f"{base} > cable"),
        "conductor_size": item(e["conductor_size_mm2"], "mm2", AVAILABLE, f"{base} > conductor_size_mm2"),
        "rated_voltage": item(e["rated_voltage_kV"], "kV", AVAILABLE, f"{base} > rated_voltage_kV"),
        "number": item(e["number"], "-", AVAILABLE, f"{base} > number"),
        "length_per_cable": item(e["length_per_cable_km"], "km", AVAILABLE, f"{base} > length_per_cable_km"),
        "total_length": item(e["total_length_km"], "km", AVAILABLE, f"{base} > total_length_km"),
        "mass": item(e["total_mass_t"], "t", AVAILABLE, f"{base} > total_mass_t"),
        "linear_density": item(e["linear_density_t_per_km"], "t/km", AVAILABLE, f"{base} > linear_density_t_per_km"),
        "cost_per_km": item(c["export_system"] / e["total_length_km"], "USD/km", ADJUST,
                            f"{o} > {label} > COSTS_USD > export_system",
                            f"export_system {c['export_system']:,.0f} USD / {e['total_length_km']:.2f} km "
                            f"(ORBIT system cost, may include more than the cable). {usd}."),
        **cable_mo("export cable"),
    }
    return out


# =============================================================================
# F. Service equipment
# =============================================================================

# WOMBAT vessel type -> ORBIT vessel key in orbit_parameters.yaml (None: no ORBIT vessel)
VESSEL_TYPES = {
    "CTV": None,
    "LCN": "wtiv",
    "CAB": "array_cable_install_vessel",
    "DSV": None,
}


def farm_service_equipment(d):
    params = d["orbit_params"]
    hubs = {label: t["SIZE"]["hub_height_m"] for label, t in d["upscaled"].items()}
    port = params["site"]["distance"]
    out = {}
    for code, key in VESSEL_TYPES.items():
        name = params.get(key) if key else None
        path = vessel_file(name) if name else None
        if path is None:
            note = (f"No {code} vessel in the model (ORBIT models installation only)." if key is None
                    else f"ORBIT vessel file '{name}' not found.")
            fields = ("name", "capability", "equipment_rate", "mobilization_cost", "mobilization_days", "speed",
                      "strategy", "strategy_threshold", "charter_days", "max_windspeed_transport",
                      "max_windspeed_repair", "max_waveheight_transport", "max_waveheight_repair", "onsite",
                      "port_distance", "crew_transfer_time", "n_crews")
            block = {f: missing("-", note) for f in fields}
            block["crew"] = {f: missing("currency", note) for f in VESSEL_CREW_FIELDS}
            out[code] = block
            continue

        v = load_yaml(path)
        vs, ts, cs = v.get("vessel_specs", {}), v.get("transport_specs", {}), v.get("crane_specs", {})
        f = rel(path)
        inst = (f"ORBIT installation vessel '{name}' ({src(ORBIT_PARAMS, key)}), not an O&M vessel: "
                "check the value for O&M use.")
        get = lambda block, k, unit, sec: (item(block[k], unit, ADJUST, f"{f} > {sec} > {k}", inst)
                                           if k in block else missing(unit, f"Not in {f} > {sec}."))
        mob_days = vs.get("mobilization_days")
        mob_mult = vs.get("mobilization_mult")
        if mob_days is not None and mob_mult is not None and "day_rate" in vs:
            mob_cost = item(vs["day_rate"] * mob_days * mob_mult, "USD", ADJUST,
                            f"{f} > vessel_specs > day_rate, mobilization_days, mobilization_mult",
                            f"day_rate x mobilization_days x mobilization_mult (as ORBIT). {inst}")
        else:
            mob_cost = missing("USD", f"mobilization_days / mobilization_mult not in {f} (ORBIT would use its "
                                      "code defaults).")
        block = {
            "name": item(name, "-", ADJUST, src(ORBIT_PARAMS, key), inst),
            "capability": item(code, "-", ADJUST, f"assigned by this export from {src(ORBIT_PARAMS, key)}",
                               "Mapping of the ORBIT installation vessel to a WOMBAT capability code is an "
                               "assumption of this export."),
            "equipment_rate": get(vs, "day_rate", "USD/day", "vessel_specs"),
            "mobilization_cost": mob_cost,
            "mobilization_days": get(vs, "mobilization_days", "days", "vessel_specs"),
            "speed": get(ts, "transit_speed", "km/h", "transport_specs"),
            "strategy": missing("-", "scheduled / requests / downtime: an O&M choice, not in the model."),
            "strategy_threshold": missing("-"),
            "charter_days": missing("days"),
            "max_windspeed_transport": get(ts, "max_windspeed", "m/s", "transport_specs"),
            "max_windspeed_repair": get(cs, "max_windspeed", "m/s", "crane_specs"),
            "max_waveheight_transport": get(ts, "max_waveheight", "m", "transport_specs"),
            "max_waveheight_repair": missing("m", "ORBIT vessel files have no separate wave limit for work at "
                                                  "site."),
            "onsite": missing("true/false"),
            "port_distance": item(port, "km", ADJUST, src(ORBIT_PARAMS, "site", "distance"),
                                  "ORBIT installation port distance (PLACEHOLDER); WOMBAT needs the O&M port."),
            "crew_transfer_time": missing("h"),
            "n_crews": missing("-"),
            "crew": {fld: missing("currency" if "rate" in fld else "-") for fld in VESSEL_CREW_FIELDS},
        }
        if "max_hook_height" in cs:
            below = [lbl for lbl, h in hubs.items() if cs["max_hook_height"] < h]
            block["crane_max_hook_height_vs_hub_height"] = item(
                {"max_hook_height_m": cs["max_hook_height"], "hub_height_m": hubs}, "m", ADJUST,
                f"{f} > crane_specs > max_hook_height; {rel(UPSCALED_FILE)} > <size> > SIZE > hub_height_m",
                (f"Hook height below the hub height of {', '.join(below)}: the vessel could not reach the "
                 "nacelle (ORBIT does not check this)." if below else "Hook height above every hub height."))
        if "max_lift" in cs:
            block["crane_max_lift"] = item(cs["max_lift"], "t", ADJUST, f"{f} > crane_specs > max_lift", inst)
        out[code] = block
    return out


# =============================================================================
# G. Port, H. Fixed costs
# =============================================================================

def farm_port(d):
    note = "Port block is for tow-to-port (floating turbines); not needed for monopiles, apart from an optional annual port fee."
    return {
        "site_distance": item(d["orbit_params"]["site"]["distance"], "km", ADJUST,
                              src(ORBIT_PARAMS, "site", "distance"),
                              "ORBIT installation port distance (PLACEHOLDER). " + note),
        "annual_fee": missing("currency/year", note),
        "tugboats": missing("-", note),
        "max_operations": missing("-", note),
        "n_crews": missing("-", note),
    }


def farm_fixed_costs():
    note = search_note("fixed O&M costs")
    return {k: missing("currency/kW/year", note) for k in
            ("labor", "operations_management_administration", "operating_facilities", "insurance",
             "annual_leases_fees")}


# =============================================================================
# I. Thesis post-processing
# =============================================================================

def material_uids(codes):
    """
    {material: ecoinvent UID} from Materials > 1. Wind Turbine leaves of
    inventory_codes.yaml (material = end of the leaf name), and any conflicts.
    """
    shares = {m for g in load_yaml(OTHER_INPUTS)["BILL_OF_MATERIALS"].values() for m in g["shares"]}
    materials = sorted(shares | {"Unspecified"}, key=len, reverse=True)
    uids, conflicts = {}, []
    for comp, leaves in codes["Materials"]["1. Wind Turbine"].items():
        for leaf, uid in (leaves or {}).items():
            mat = next((m for m in materials if leaf.endswith(" " + m)), None)
            if mat is None:
                continue
            if mat in uids and uids[mat] != uid:
                conflicts.append(f"{leaf}: {uid} vs {uids[mat]}")
            uids.setdefault(mat, uid)
    return uids, conflicts


def commented_om_block(text):
    """Lines of the commented 'Operation and Maintenance' block in inventory_codes.yaml, with line numbers."""
    lines = text.splitlines()
    start = next((i for i, l in enumerate(lines) if re.match(r"#\s*Operation and Maintenance:", l)), None)
    if start is None:
        return []
    block = []
    for i in range(start, len(lines)):
        if i > start and re.match(r"#\s*#\s*=+", lines[i]):
            break
        block.append((i + 1, lines[i]))
    return block


def disabled_om_inputs(text):
    """Keys the disabled O&M code of inventory_masses.py reads, with line numbers."""
    lines = text.splitlines()

    def keys(pattern):
        found = {}
        for i, l in enumerate(lines):
            if l.lstrip().startswith("#"):
                for k in re.findall(pattern, l):
                    found.setdefault(k, i + 1)
        return found
    return {
        "VESSEL_HOURS_BY_TYPE": keys(r'VESSEL_HOURS_BY_TYPE\["([^"]+)"\]'),
        "VESSEL_PARAMETERS": keys(r'VESSEL_PARAMETERS\["([^"]+)"\]'),
        "N_INTERVENTIONS": keys(r'N_INTERVENTIONS\["([^"]+)"\]'),
        "components_in_replacements": keys(r'_tm\("([^"]+)"'),
        "other_tech_inputs": keys(r'#\s*(LIFETIME_YEARS|N_INTERVENTIONS|VESSEL_HOURS_BY_TYPE|'
                                  r'PORT_DISTANCE_\w+|DISTANCE_TO_SHORE_KM)\s+=\s*tech'),
    }


def farm_post_processing(d):
    cfg, codes = d["lca_config"], d["lca_codes"]
    vp = cfg.get("VESSEL_PARAMETERS", {})
    masses_text, codes_text = read_text(LCA_MASSES), read_text(LCA_CODES)
    dis = disabled_om_inputs(masses_text)
    om_block = commented_om_block(codes_text)
    om_uids = {}
    for ln, l in om_block:
        m = re.match(r'#\s+(1\.\d [^:]+):\s*"([^"]+)"', l)
        if m:
            om_uids[m.group(1)] = {"uid": m.group(2), "line": ln}
    empty_leaf = next(((ln, l) for ln, l in om_block if "2.1 Wind Turbine" in l), None)
    mat_uids, conflicts = material_uids(codes)
    uc = d["unit_costs"]
    run_orbit_text = read_text(RUN_ORBIT)
    orbit_year = re.search(r"(\d{4}) USD", run_orbit_text)
    fx_comment = comment_of(UNIT_COSTS, "1.1 Blades (Rotor)")

    params_keys, hours_keys = set(dis["VESSEL_PARAMETERS"]), set(dis["VESSEL_HOURS_BY_TYPE"])
    out = {}
    for vessel, fields in vp.items():
        zero = all(v == 0 for v in fields.values())
        out[f"vessel_fuel_{vessel}"] = item(fields, "l/h, -, MJ/kg, kg/L", ADJUST,
                                            src(LCA_CONFIG, "VESSEL_PARAMETERS", vessel),
                                            ("All values are 0 (placeholders): fuel use in transit and at site, "
                                             "time fractions, energy content and density needed." if zero
                                             else "Check values."))
    out["vessel_key_names"] = item(
        {"config_VESSEL_PARAMETERS": sorted(vp), "code_VESSEL_PARAMETERS": dis["VESSEL_PARAMETERS"],
         "code_VESSEL_HOURS_BY_TYPE": dis["VESSEL_HOURS_BY_TYPE"],
         "inventory_codes_O&M_leaves": sorted(om_uids)},
        "-", ADJUST, f"{rel(LCA_CONFIG)} > VESSEL_PARAMETERS; {rel(LCA_MASSES)} (commented O&M code, line numbers)",
        f"VESSEL_PARAMETERS keys {sorted(vp)}; the disabled code reads VESSEL_PARAMETERS{sorted(params_keys)} "
        f"and VESSEL_HOURS_BY_TYPE{sorted(hours_keys)}. The large vessel is 'LLCN' in the parameters but 'LCN' "
        "in the vessel hours and the inventory leaf name: one name must be chosen (WOMBAT uses LCN).")
    out["fuel_energy_content_installation"] = item(cfg["ENERGY_CONTENT_FUEL_MJ_PER_KG"], "MJ/kg", AVAILABLE,
                                                   src(LCA_CONFIG, "ENERGY_CONTENT_FUEL_MJ_PER_KG"),
                                                   "Marine diesel, used for installation fuel; could be reused for O&M.")
    out["installation_vessel_fuel_rates"] = item(d["other"]["INSTALLATION_VESSEL_FUEL_T_PER_DAY"], "t/day", ADJUST,
                                                 src(OTHER_INPUTS, "INSTALLATION_VESSEL_FUEL_T_PER_DAY"),
                                                 "Installation vessels, PLACEHOLDERS (special course); not O&M rates.")
    if om_uids:
        out["ecoinvent_om_vessel_fuel"] = item(om_uids, "-", ADJUST,
                                               f"{rel(LCA_CODES)} > Operation and Maintenance (commented out)",
                                               "Same process as installation fuel (diesel, burned in fishing "
                                               "vessel); block is commented out and must be enabled.")
    else:
        out["ecoinvent_om_vessel_fuel"] = missing("-", f"No O&M block found in {rel(LCA_CODES)}.")
    out["ecoinvent_turbine_materials"] = item(mat_uids, "-", AVAILABLE if not conflicts else ADJUST,
                                              f"{rel(LCA_CODES)} > Materials > 1. Wind Turbine (leaf name ends with "
                                              "the material)",
                                              "Per material; usable for replaced parts. 'Unspecified' has no UID "
                                              "(counts as zero). Electrical steel uses the steel UID (proxy, as noted "
                                              "in inventory_codes.yaml)." + (f" Conflicts: {conflicts}" if conflicts else ""))
    out["ecoinvent_om_replacement_leaf_2_1_wind_turbine"] = missing(
        "-", "Leaf '2.1 Wind Turbine' of the commented O&M block is empty ({}) "
             f"({rel(LCA_CODES)} line {empty_leaf[0] if empty_leaf else '?'}).", src(LCA_CODES, "Operation and Maintenance"))
    out["disabled_om_code_inputs"] = item(
        {k: v for k, v in dis.items()}, "-", ADJUST,
        f"{rel(LCA_MASSES)} (commented O&M code; key: first line number)",
        "The O&M code is disabled. It expects in technical_output: VESSEL_HOURS_BY_TYPE (h over the lifetime per "
        "vessel type), N_INTERVENTIONS (replacements per subassembly, farm) and LIFETIME_YEARS. The replacement "
        "terms use component names from the old turbine split, which no longer exist in COMPONENT_MASSES_KG.")
    out["currency_thesis"] = item(f"{uc['currency']} {uc['price_year']}", "-", AVAILABLE,
                                  src(UNIT_COSTS, "currency, price_year"))
    out["currency_orbit"] = item(f"USD {orbit_year.group(1)}" if orbit_year else "USD", "-",
                                 AVAILABLE if orbit_year else ADJUST,
                                 f"{rel(RUN_ORBIT)} > cost_results() docstring; {rel(ORBIT_FILE)} header",
                                 "ORBIT default unit costs.")
    out["usd_to_eur_and_inflation_factor"] = missing(
        "-", "No conversion factor in the code. Only a comment in unit_costs.yaml "
             f"({fx_comment}) documents how one EUR rate was made. " + search_note("inflation / exchange rate factor"))
    return out


def size_post_processing(d, P, label, tech, orbit):
    t = rel(TECH_PATHS[P])
    cf = d["cf"]
    row = cf[np.isclose(cf["rated_power_MW"], P)]
    c_src = rel(CF_RESULTS_FILE)
    uc = d["unit_costs"]
    summ = costs_mod.cost_summary(tech, uc)
    c = orbit["COSTS_USD"]
    o = f"{rel(ORBIT_FILE)} > {label} > COSTS_USD"
    out = {
        "energy_net_kwh": item(tech["ENERGY_NET_KWH"], "kWh (lifetime, farm)", AVAILABLE, f"{t} > ENERGY_NET_KWH",
                               "Functional unit basis: N x P x CF x 8760 x lifetime."),
        "lifetime": item(tech["LIFETIME_YEARS"], "years", AVAILABLE, f"{t} > LIFETIME_YEARS"),
        "capacity_factor_net": item(tech["CAPACITY_FACTOR"], "-", AVAILABLE, f"{t} > CAPACITY_FACTOR",
                                    "INNWIND method; availability loss is a fixed formula, not from O&M "
                                    "(WOMBAT would give availability)."),
    }
    if len(row):
        r = row.iloc[0]
        for k in ("cf_turbine_gross", "wake_loss", "electrical_loss", "availability_loss"):
            out[k] = item(r[k], "-", AVAILABLE, f"{c_src} > {label} > {k}")
    else:
        for k in ("cf_turbine_gross", "wake_loss", "electrical_loss", "availability_loss"):
            out[k] = missing("-", f"No row for {label} in {c_src}.")
    out["capex_turbines_farm"] = item(summ["cost_farm"], f"{uc['currency']} {uc['price_year']}", ADJUST,
                                      "05_economic/costs.py > cost_summary() > cost_farm",
                                      f"Turbines only; {summ['not_costed_kg_per_turbine'] / 1000:,.1f} t per turbine "
                                      "not costed (hub, misc equipment).")
    capex_orbit = {
        "substructure": c["substructure"]["total"],
        "scour_protection": c["scour_protection"],
        "array_system": c["array_system"],
        "export_system": c["export_system"],
        "offshore_substation": c["offshore_substation"],
        "installation": c["installation"]["total"],
    }
    out["capex_orbit"] = item(capex_orbit, "USD 2024", ADJUST, o,
                              "Whole farm, ORBIT default costs: convert to EUR 2025 to add to the turbine CAPEX. "
                              "Turbine and onshore substation not included.")
    out["capex_soft_costs"] = missing("currency", "Development, contingency and financing not in the model "
                                                  "(run_orbit.py cost_results(): 'soft and project costs' not "
                                                  "exported). " + search_note("soft costs (development, contingency, financing)"))
    return out


# =============================================================================
# Assemble, summary, write
# =============================================================================

TECH_PATHS = {}


def build(d):
    for P in d["techs"]:
        TECH_PATHS[P] = os.path.join(costs_mod.TECHNICAL_OUTPUT_DIR, f"technical_output_{P:g}MW.py")
    doc = {
        "farm": {
            "A_project_configuration": farm_project(d),
            "B_weather": farm_weather(d),
            "F_service_equipment": farm_service_equipment(d),
            "G_port": farm_port(d),
            "H_fixed_costs": farm_fixed_costs(),
            "I_thesis_post_processing": farm_post_processing(d),
        }
    }
    for label, turbine in d["upscaled"].items():
        size = turbine["SIZE"]
        P = float(size["rated_power_MW"])
        tech = d["techs"].get(P)
        orbit = d["orbit"].get(label)
        if tech is None or orbit is None:
            raise ValueError(f"{label}: no technical output or ORBIT block; run 06_run_model/run_all.py")
        doc[label] = {
            "A_project_configuration": size_project(d, P, tech, label),
            "B_weather": size_weather(d, P, size, label),
            "C_layout": size_layout(d, P, size, label, orbit),
            "D_turbine": size_turbine(d, P, size, label, tech, orbit),
            "E_substation_and_cables": size_electrical(d, P, label, tech, orbit),
            "I_thesis_post_processing": size_post_processing(d, P, label, tech, orbit),
        }
    doc["summary"] = summary(doc)
    return doc


def walk_items(node, path=()):
    """(path, item) of every item (dict with a 'status' key) under node."""
    if isinstance(node, dict):
        if "status" in node and "value" in node:
            yield path, node
            return
        for k, v in node.items():
            yield from walk_items(v, path + (k,))


def summary(doc):
    counts, not_available = {}, []
    for path, it in walk_items({k: v for k, v in doc.items() if k != "summary"}):
        section = next(p for p in path if re.match(r"[A-I]_", str(p)))
        counts.setdefault(section, {s: 0 for s in STATUSES})[it["status"]] += 1
        if it["status"] == MISSING:
            not_available.append(" > ".join(map(str, path)))
    counts = dict(sorted(counts.items()))
    total = {s: sum(c[s] for c in counts.values()) for s in STATUSES}
    return {"counts_per_section": counts, "counts_total": total, "not_available": not_available}


HEADER = """# =============================================================================
# export_for_wombat.yaml — AUTO-GENERATED by 06_run_model/run_wombat_export.py ({date})
# Do not edit. Re-run: python 06_run_model/run_wombat_export.py
# =============================================================================
# Every WOMBAT input: value / unit / status / source / note.
#   AVAILABLE         in the thesis model, usable as it is
#   NEEDS ADJUSTMENT  in the model in another form (see note)
#   NOT AVAILABLE     not in the model (value: null; never filled with defaults)
# Blocks: farm (shared), one block per turbine size, summary.
# Sections: A project configuration, B weather, C layout, D turbine,
# E substation and cables, F service equipment, G port, H fixed costs,
# I thesis post-processing.
# =============================================================================

"""


def write(doc, path=OUTPUT_FILE):
    with open(path, "w", encoding="utf-8") as f:
        f.write(HEADER.format(date=datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        for key, block in doc.items():
            f.write(f"\n# {'#' * 73}\n# {key}\n# {'#' * 73}\n")
            f.write(yaml.safe_dump({key: block}, sort_keys=False, allow_unicode=True, width=120,
                                   default_flow_style=None))
    return path


def print_summary(s):
    w = max(len(k) for k in s["counts_per_section"]) + 2
    print(f"\n{'Section':<{w}}{'AVAILABLE':>11}{'NEEDS ADJ.':>12}{'NOT AVAIL.':>12}")
    for sec, c in s["counts_per_section"].items():
        print(f"{sec:<{w}}{c[AVAILABLE]:>11}{c[ADJUST]:>12}{c[MISSING]:>12}")
    t = s["counts_total"]
    print(f"{'Total':<{w}}{t[AVAILABLE]:>11}{t[ADJUST]:>12}{t[MISSING]:>12}")


def main():
    global SEARCH_RESULTS
    SEARCH_RESULTS = {label: search_repo(p) for label, p in SEARCH_PATTERNS.items()}
    d = load_all()
    doc = build(d)
    path = write(doc)
    print(f"[OK] Wrote {rel(path)}")
    print_summary(doc["summary"])
    print(f"\n{len(doc['summary']['not_available'])} NOT AVAILABLE items (listed under summary > not_available).")


SEARCH_RESULTS = {}

if __name__ == "__main__":
    main()
