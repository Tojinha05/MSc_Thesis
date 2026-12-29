# =============================================================================
# wombat_setup.py — WOMBAT (O&M) part of the WAVES run (used by run_waves.py, not run on its own)
# =============================================================================
# 1. Thesis inputs: upscaled turbine (03_intermediate_results/upscaled_turbines.yaml),
#    ORBIT array layout (orbit_layout_<P>MW.csv) and export cable (orbit_setup.run_design),
#    thesis/wombat_parameters.yaml
# 2. build_library(): one WOMBAT library per size (inside the WAVES library): thesis
#    turbine, layout, power curve, hub-height weather; WOMBAT default data
#    (placeholders) for failures, vessels, port and fixed costs
#    (subassemblies in remove_subassemblies dropped); ADDED 2026-12-14: heavy lift vessel day
#    rate and weather limits = ORBIT WTIV of the size (match_hlv_to_wtiv, generated copy only;
#    wind limits converted from 10 m to hub height, R16)
# 3. seed_results() / summarize_seeds(): results of the WOMBAT runs inside WAVES (one per seed)
# 4. Means -> 03_intermediate_results/export_from_wombat.yaml, with the number of
#    replacements per Carroll group and their material rule (replacement_material, W1 2026-12-21);
#    ADDED 2026-12-14 (R13): replaced array cables per cable type (count, km), one whole
#    cable section per WOMBAT "array cable replacement" (replaced_array_cables)
#    CHANGED 2026-12-20 (om_scope: turbines, wombat_parameters.yaml): O&M of the turbines only;
#    cables and offshore substation stay in the layout with no failures and no maintenance
#
# The WOMBAT code (04_BOS (Waves)/WOMBAT/) is not modified. Based on the first
# trial of 2026-11-23 (run_wombat_15MW.py, export_thesis_for_wombat.py).
# =============================================================================

import sys
sys.dont_write_bytecode = True   # no __pycache__ files inside the original WOMBAT folder

import copy
import datetime
import importlib
import os
import shutil
import time

import numpy as np
import pandas as pd
import yaml


# =============================================================================
# Paths and settings
# =============================================================================

THESIS_DIR = os.path.dirname(os.path.abspath(__file__))          # 04_BOS (Waves)/thesis
TOOLS_DIR  = os.path.dirname(THESIS_DIR)                          # 04_BOS (Waves) (WAVES, ORBIT, WOMBAT)
ROOT       = os.path.dirname(TOOLS_DIR)                           # thesis-model

PARAMETERS_FILE = os.path.join(THESIS_DIR, "wombat_parameters.yaml")
WOMBAT_LIBRARY  = os.path.join(TOOLS_DIR, "WOMBAT", "library")
RESULTS_DIR     = os.path.join(ROOT, "03_intermediate_results")
LAYOUT_FILE     = os.path.join(RESULTS_DIR, "orbit_layout_{P:g}MW.csv")
EXPORT_FILE     = os.path.join(RESULTS_DIR, "export_from_wombat.yaml")

# Thesis modules (folder names start with a digit)
sys.path.insert(0, ROOT)
up = importlib.import_module("02_upscaling")
costs_mod = importlib.import_module("06_economic.costs")
cfp = up.upscaling.capacity_factor_package()

KW_PER_MW = 1000.0
M_PER_KM = 1000.0
POWER_CURVE_STEP = 0.5          # m/s
SUBSTATION_ID = "OSS1"
SUBSTATION_FILE = "offshore_substation.yaml"
EXPORT_CABLE_FILE = "export_cable.yaml"


def _load_yaml(path):
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def _dump_yaml(data, path):
    with open(path, "w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, sort_keys=False)


def power_key(P_MW):
    """Block name of one turbine size, e.g. '15 MW'."""
    return f"{P_MW:g} MW"


# =============================================================================
# 1. Thesis inputs
# =============================================================================

def turbine_capex_usd_per_kw(turbine, n_turbines, unit_costs):
    """Turbine cost per kW (06_economic, EUR 2025) converted to USD 2024 (WOMBAT cost basis)."""
    P_MW = turbine["SIZE"]["rated_power_MW"]
    tech = {"COMPONENT_MASSES_KG": up.component_masses_flat(turbine), "COMPONENT_MATERIALS_KG": turbine["MATERIALS"],
            "MW_PER_TURBINE": P_MW, "N_TURBINES": n_turbines}
    eur_per_kw = costs_mod.cost_table(tech, unit_costs)["cost_per_turbine"].sum() / (P_MW * KW_PER_MW)
    return eur_per_kw / unit_costs["usd_2024_to_eur_2025"]


def power_curve_df(size, cf_inputs):
    """
    Thesis power curve (01_inputs/capacity_factor: IEA 15 MW curve scaled to the rated power)
    in WOMBAT format: windspeed_ms, power_kw, every POWER_CURVE_STEP m/s up to cut-out.
    """
    P_kW = size["rated_power_MW"] * KW_PER_MW
    u = np.arange(0.0, cfp.cut_out(cf_inputs) + POWER_CURVE_STEP / 2, POWER_CURVE_STEP)
    return pd.DataFrame({"windspeed_ms": u, "power_kw": cfp.power_at(P_kW, u, cf_inputs)})
    # NOT USED (2026-12-09): generic INNWIND curve
    # t = cfp.turbine_from_size(size, cf_inputs)
    # u = np.arange(0.0, t.cut_out + POWER_CURVE_STEP / 2, POWER_CURVE_STEP)
    # pc = cfp.power_curve(t, u, cf_inputs.site.air_density)
    # return pd.DataFrame({"windspeed_ms": u, "power_kw": pc["p_el_kW"]})


def weather_df(raw, column, hub_height_m, shear):
    """
    WOMBAT weather: windspeed = the reference column (e.g. windspeed_100m)
    extrapolated to hub height with the power law, and waveheight.
    """
    ref_height = float(column.split("_")[1].rstrip("m"))
    return pd.DataFrame({
        "datetime":   raw["datetime"].dt.strftime("%Y-%m-%d %H:%M:%S"),
        "windspeed":  raw[column] * (hub_height_m / ref_height) ** shear,
        "waveheight": raw["waveheight"],
    })


def wombat_layout(P_MW, export_length_km, turbine_file, cable_prefix=""):
    """
    ORBIT layout (orbit_layout_<P>MW.csv, km) -> WOMBAT layout
    (layout_coords: distance, coordinates in m, cable lengths in km). Since 2026-12-25 (L1) the
    ORBIT layout is the thesis layout and its strings (custom layout) unless thesis_layout > method: orbit.
    cable_prefix: added to the array cable file names (WAVES: avoids a clash with
    the ORBIT cable files of the same name in a shared library).
    """
    path = LAYOUT_FILE.format(P=P_MW)
    if not os.path.isfile(path):
        raise FileNotFoundError(f"{path} not found: orbit_setup.run_design + save_layout first (run_waves.py)")
    orbit = pd.read_csv(path)
    # CHANGED 2026-12-25 (L1): substation position from the layout file (thesis layout: its real
    # position; ORBIT grid: (0, 0) as before). WOMBAT uses the cable lengths, not the coordinates.
    oss = orbit[~orbit["id"].str.startswith("t")].iloc[0]
    rows = [{"id": SUBSTATION_ID, "substation_id": SUBSTATION_ID, "name": "offshore substation",
             "type": "substation", "longitude": float(oss["longitude"]) * M_PER_KM,
             "latitude": float(oss["latitude"]) * M_PER_KM, "string": "", "order": "",
             "distance": export_length_km, "subassembly": SUBSTATION_FILE, "upstream_cable": EXPORT_CABLE_FILE}]
    for _, r in orbit[orbit["id"].str.startswith("t")].iterrows():
        rows.append({"id": f"T{int(r['id'][1:]) + 1:02d}", "substation_id": SUBSTATION_ID, "name": r["name"],
                     "type": "turbine", "longitude": float(r["longitude"]) * M_PER_KM,
                     "latitude": float(r["latitude"]) * M_PER_KM, "string": int(r["string"]),
                     "order": int(r["order"]), "distance": float(r["cable_length"]),
                     "subassembly": turbine_file, "upstream_cable": f"{cable_prefix}{r['cable_type']}.yaml"})
    return pd.DataFrame(rows)


# Carroll cost category -> WOMBAT failure level
CARROLL_LEVELS = {"minor_repair": 1, "major_repair": 2, "major_replacement": 3}
# WOMBAT's way of writing "no failures" (as in its default turbine file)
NO_FAILURE = {"description": "na", "scale": 0, "shape": 0, "time": 0, "materials": 0,
              "service_equipment": "CTV", "level": 0, "operation_reduction": 0}


def carroll_failures(wt, params):
    """
    Replace the failures of every subassembly of the turbine (a copy) with the
    Carroll et al. data (thesis/carroll_failure_data.yaml > WOMBAT_MAPPING): one
    WOMBAT failure per Carroll group and level, scale = 1 / failure rate (years),
    shape 1, time = repair time (h), materials = cost (EUR 2015 -> USD 2024; GBP 2019 -> USD 2024 where given, W1b).
    Vessel and operation_reduction per level: as in the original turbine file,
    except that every replacement (level 3) uses the heavy lift vessel (LCN).
    """
    data = _load_yaml(os.path.join(THESIS_DIR, params["carroll"]["file"]))
    fx = params["carroll"]["eur_2015_to_usd_2024"]
    fx_gbp = params["carroll"].get("gbp_2019_to_usd_2024")   # ADDED 2026-12-22 (W1b)
    mapping = data["WOMBAT_MAPPING"]
    subs = [k for k, v in wt.items() if isinstance(v, dict) and "failures" in v]
    missing = sorted(set(subs) - set(mapping))
    if missing:
        raise ValueError(f"carroll_failure_data.yaml > WOMBAT_MAPPING: no entry for {missing}")
    for sub in subs:
        template = {f.get("level"): f for f in wt[sub]["failures"] if f.get("level")}
        failures = []
        for group in mapping[sub]:
            c = data["SUBASSEMBLIES"][group]
            src = c.get("source", {})   # label of the data source (W4: Donnelly 2024 updates)
            for category, level in CARROLL_LEVELS.items():
                rate = c["failure_rate"][category]
                if not rate:
                    continue
                t = template.get(level, {})
                # Material cost in USD 2024: EUR 2015 (Carroll) or, ADDED 2026-12-22 (W1b), GBP 2019
                cost_eur = c["material_cost_EUR"][category]
                cost_gbp = (c.get("material_cost_GBP_2019") or {}).get(category)
                if cost_eur is not None:
                    cost_usd = cost_eur * fx
                elif cost_gbp is not None and fx_gbp is not None:
                    cost_usd = cost_gbp * fx_gbp
                else:
                    why = ("wombat_parameters.yaml > carroll > gbp_2019_to_usd_2024 not set" if cost_gbp is not None
                           else f"TODO in {params['carroll']['file']}")
                    print(f"  WARNING carroll_failures: no material cost for {group} {category} ({why}) -> 0 USD used")
                    cost_usd = 0
                failure = {
                    "scale":               round(1.0 / rate, 4),
                    "shape":               1,
                    "time":                c["repair_time_h"][category] or 0,
                    "materials":           round(cost_usd, 2),
                    # CHANGED 2026-12-16 (R20, user decision c): EVERY replacement (level 3) uses the heavy
                    # lift vessel (LCN), as the generator, main bearing, blades, converter, electrical and
                    # yaw replacements already did. Was: vessel of the COREWIND template level, which gave
                    # the CTV to the pitch / hyd and hub replacements (a hub of 69-107 t needs a jack-up).
                    # Conservative approach: some pitch replacements could be done without a jack-up
                    # (nacelle crane), here they always charter the heavy lift vessel.
                    # Repairs (levels 1-2) keep the template vessel.
                    "service_equipment":   "LCN" if level == 3 else t.get("service_equipment", "CTV"),
                    "operation_reduction": t.get("operation_reduction", 0),
                    "level":               level,
                    "description":         (f"{src if isinstance(src, str) else src.get(category, 'Carroll 2016')}: "
                                            f"{group} {category.replace('_', ' ')}"),
                }
                if level == 3:
                    failure["replacement"] = True
                failures.append(failure)
        wt[sub]["failures"] = failures or [dict(NO_FAILURE)]


def carroll_group(description):
    """
    ADDED 2026-12-21 (W1): Carroll group of a WOMBAT replacement failure written by carroll_failures
    ("<source>: <group> major replacement" -> "<group>").
    """
    suffix = " major replacement"
    if ": " not in description or not description.endswith(suffix):
        raise ValueError(f"Not a Carroll replacement failure: '{description}' (failure_data must be carroll)")
    return description.split(": ", 1)[1][:-len(suffix)]


def replacement_failures(wt):
    """
    {failure description: Carroll group} of the failures with replacement: true in a WOMBAT turbine.
    CHANGED 2026-12-21 (W1): Carroll group (was the WOMBAT subassembly).
    """
    return {f["description"]: carroll_group(f["description"]) for v in wt.values() if isinstance(v, dict)
            for f in v.get("failures", []) if f.get("replacement")}


# ADDED 2026-12-20 (om_scope: turbines): WOMBAT's own "no maintenance" entry (frequency 0 = never,
# as in its library file cables/osw_array.yaml)
NO_MAINTENANCE = [{"description": "n/a", "time": 0, "materials": 0, "service_equipment": "CTV", "frequency": 0}]


def om_scope(params):
    """ADDED 2026-12-20: wombat_parameters.yaml > om_scope: 'turbines' (O&M of the turbines only) or 'all'."""
    scope = params.get("om_scope", "all")
    if scope not in ("turbines", "all"):
        raise ValueError("wombat_parameters.yaml > om_scope must be turbines or all")
    return scope


def without_om(data):
    """
    ADDED 2026-12-20 (om_scope: turbines): copy of a WOMBAT cable or substation file with no
    failures and no maintenance. The cables and the substation stay in the layout (they connect
    the turbines), but WOMBAT never sends a vessel to them.
    """
    data = copy.deepcopy(data)
    parts = [data] if ("failures" in data or "maintenance" in data) else \
            [v for v in data.values() if isinstance(v, dict) and ("failures" in v or "maintenance" in v)]
    for part in parts:
        part["maintenance"] = copy.deepcopy(NO_MAINTENANCE)
        part["failures"] = []
    return data


def array_cable_sections(layout, cable_prefix, params):
    """
    ADDED 2026-12-14 (R13): the array cable sections of the WOMBAT layout and the array cable
    failures with replacement: true (WOMBAT array cable file of wombat_parameters.yaml).

    WOMBAT names a cable 'cable::<start node>::<end node>' (windfarm.py / cable.py); for an
    array cable the end node is the turbine whose layout row gives the cable (upstream_cable)
    and its length (distance, km, layout_coords: distance).

    Returns:
        dict: {"tasks": [failure descriptions], "sections": {turbine id: {"type": ORBIT cable type, "km"}}}
    """
    cable = _load_yaml(os.path.join(WOMBAT_LIBRARY, params["thesis_settings"]["base_library"], params["array_cable"]))
    tasks = [f["description"] for f in cable.get("failures", []) if f.get("replacement")]
    if om_scope(params) == "turbines":   # ADDED 2026-12-20: no array cable failures
        tasks = []
    turbines = layout[layout["type"] == "turbine"]
    sections = {r["id"]: {"type": r["upstream_cable"][len(cable_prefix):].removesuffix(".yaml"),
                          "km": float(r["distance"])}
                for _, r in turbines.iterrows()}
    return {"tasks": tasks, "sections": sections}


def check_replacement_material(wt, params, components):
    """
    CHANGED 2026-12-21 (W1, was check_replacement_mapping): every Carroll group with a replacement
    failure must be in wombat_parameters.yaml > replacement_material (carroll_cost, fraction or
    no_material), once, with thesis component names (otherwise replaced mass would be lost).
    """
    if params["failure_data"] != "carroll":
        raise ValueError("wombat_parameters.yaml > replacement_material is defined per Carroll group: "
                         "failure_data must be carroll")
    rm = params["replacement_material"]
    listed = [*rm["carroll_cost"], *rm["fraction"], *rm["no_material"]]
    twice = sorted({g for g in listed if listed.count(g) > 1})
    if twice:
        raise ValueError(f"wombat_parameters.yaml > replacement_material: group(s) listed twice {twice}")
    missing = sorted(set(replacement_failures(wt).values()) - set(listed))
    if missing:
        raise ValueError(f"wombat_parameters.yaml > replacement_material: no entry for {missing}")
    used = {c for comps in rm["carroll_cost"].values() for c in comps} | \
           {c for comps in rm["fraction"].values() for c in comps}
    unknown = sorted(used - set(components))
    if unknown:
        raise ValueError(f"wombat_parameters.yaml > replacement_material: unknown component(s) {unknown}")


# =============================================================================
# 2. WOMBAT library of one size
# =============================================================================

def clear_files(folder, retries=5):
    """
    Delete the files of an earlier library (folders are kept: OneDrive can lock
    folders, so shutil.rmtree fails with 'access denied'); retry a locked file.
    """
    for dirpath, _, files in os.walk(folder):
        for name in files:
            path = os.path.join(dirpath, name)
            for attempt in range(retries):
                try:
                    os.remove(path)
                    break
                except PermissionError:
                    if attempt == retries - 1:
                        raise
                    time.sleep(1)


# ADDED 2026-12-14 (vessel update, Q10): WOMBAT heavy lift vessel key <- ORBIT WTIV (group, key).
# ORBIT has one wave limit for every task, so both WOMBAT wave limits take it.
# CHANGED 2026-12-25 (R16): ORBIT checks the wind limits against the wind at 10 m (ORBIT
# Environment, ws_default_height = 10 m); WOMBAT checks them against its hub-height wind. The wind
# limits are therefore converted to hub height with the power law of the site (same shear
# exponent as the WOMBAT weather): limit_hub = limit_10m x (hub height / 10 m) ^ shear.
ORBIT_WIND_LIMIT_HEIGHT_M = 10.0
HLV_WIND_LIMITS = ("max_windspeed_transport", "max_windspeed_repair")
HLV_FROM_ORBIT_WTIV = {
    "equipment_rate":           ("vessel_specs", "day_rate"),
    "max_windspeed_transport":  ("transport_specs", "max_windspeed"),
    "max_windspeed_repair":     ("crane_specs", "max_windspeed"),
    "max_waveheight_transport": ("transport_specs", "max_waveheight"),
    "max_waveheight_repair":    ("transport_specs", "max_waveheight"),
}


def match_hlv_to_wtiv(lib, hlv_file, wtiv, hub_height_m, shear):
    """
    ADDED 2026-12-14. The WOMBAT heavy lift vessel of the generated library (lib/vessels/) gets
    the day rate and weather limits of the ORBIT WTIV of this size (wombat_parameters.yaml >
    hlv_matches_orbit_wtiv). The WOMBAT library file is not changed (only the generated copy).

    Args:
        lib (str): generated WAVES library of one size
        hlv_file (str | None): WOMBAT vessel file (e.g. vessels/hlv.yaml); None: no change
        wtiv (dict | None): {"file": ORBIT vessel file name, "specs": ORBIT vessel specs}
        hub_height_m (float): hub height of the WOMBAT weather (m)
        shear (float): power-law shear exponent of the WOMBAT weather (-)
    """
    if not hlv_file:
        return
    if not wtiv:
        raise ValueError("wombat_parameters.yaml > hlv_matches_orbit_wtiv is set but no ORBIT WTIV was passed")
    path = os.path.join(lib, "vessels", os.path.basename(hlv_file))
    if not os.path.isfile(path):
        raise ValueError(f"wombat_parameters.yaml > hlv_matches_orbit_wtiv: {hlv_file} is not in service_equipment")
    hlv = _load_yaml(path)
    for key, (group, spec) in HLV_FROM_ORBIT_WTIV.items():
        value = (wtiv["specs"].get(group) or {}).get(spec)
        if value is None:
            raise ValueError(f"ORBIT vessel {wtiv['file']} has no {group} > {spec} for WOMBAT {key}")
        hlv[key] = float(value)
        if key in HLV_WIND_LIMITS:          # ADDED 2026-12-25 (R16): 10 m -> hub height
            hlv[key] = round(hlv[key] * (hub_height_m / ORBIT_WIND_LIMIT_HEIGHT_M) ** shear, 2)
    # (no note key in the file: WOMBAT may reject unknown vessel keys; documented in wombat_parameters.yaml)
    _dump_yaml(hlv, path)


def build_library(P_MW, turbine, inputs, params, raw_weather, cf_inputs, unit_costs, orbit, lib,
                  cable_prefix=""):
    """
    Write the WOMBAT library of one size to lib (the WAVES library, run_waves.py) and return its config.
    orbit: export cable length and port distance (orbit_setup.design_for_wombat).
    """
    clear_files(lib)
    for sub in ("project/config", "project/plant", "project/port", "turbines", "substations",
                "cables", "vessels", "weather", "results"):
        os.makedirs(os.path.join(lib, sub), exist_ok=True)
    base = os.path.join(WOMBAT_LIBRARY, params["thesis_settings"]["base_library"])
    size = turbine["SIZE"]
    n_turbines = up.n_turbines(P_MW, inputs)
    farm_MW = n_turbines * P_MW
    port_km = orbit["port_km"]

    # Turbine: placeholder reliability data, thesis size, power curve and cost
    turbine_file = f"turbine_{P_MW:g}MW.yaml"
    curve_file = f"power_curve_{P_MW:g}MW.csv"
    power_curve_df(size, cf_inputs).to_csv(os.path.join(lib, "turbines", curve_file), index=False)
    wt = _load_yaml(os.path.join(base, params["turbine_reliability"]))
    for sub in params.get("remove_subassemblies", []):
        wt.pop(sub, None)
    # ADDED 2026-12-22 (W1d): new subassemblies (failures from carroll_failures, no maintenance)
    for sub, name in (params.get("add_subassemblies") or {}).items():
        if sub in wt:
            raise ValueError(f"wombat_parameters.yaml > add_subassemblies: '{sub}' is already in the turbine file")
        wt[sub] = {"name": name, "maintenance": copy.deepcopy(NO_MAINTENANCE), "failures": [dict(NO_FAILURE)]}
    if params["failure_data"] == "carroll":
        carroll_failures(wt, params)
    elif params["failure_data"] != "wombat_default":
        raise ValueError("wombat_parameters.yaml > failure_data must be carroll or wombat_default")
    check_replacement_material(wt, params, up.component_masses_flat(turbine))
    wt["capacity_kw"] = P_MW * KW_PER_MW
    wt["capex_kw"] = round(float(turbine_capex_usd_per_kw(turbine, n_turbines, unit_costs)), 2)
    wt["power_curve"] = {"file": curve_file, "bin_width": POWER_CURVE_STEP}
    _dump_yaml(wt, os.path.join(lib, "turbines", turbine_file))

    # Layout (ORBIT) and cables / substation (placeholders, named as in the layout)
    layout = wombat_layout(P_MW, orbit["export_length_km"], turbine_file, cable_prefix)
    layout_file = f"layout_{P_MW:g}MW.csv"
    layout.to_csv(os.path.join(lib, "project/plant", layout_file), index=False)
    # CHANGED 2026-12-20 (om_scope): with om_scope: turbines the copies have no failures and no
    # maintenance (without_om); with om_scope: all they are the library files as they are
    bos_files = [(params["substation"], os.path.join(lib, "substations", SUBSTATION_FILE)),
                 (params["export_cable"], os.path.join(lib, "cables", EXPORT_CABLE_FILE))]
    bos_files += [(params["array_cable"], os.path.join(lib, "cables", cable))
                  for cable in sorted(set(layout.loc[layout["type"] == "turbine", "upstream_cable"]))]
    for source, target in bos_files:
        data = _load_yaml(os.path.join(base, source))
        _dump_yaml(without_om(data) if om_scope(params) == "turbines" else data, target)

    # Weather at hub height
    settings = params["thesis_settings"]
    shear = cfp.load_site().shear_exponent
    weather_file = f"weather_hub{size['hub_height_m']:.0f}m.csv"
    weather = weather_df(raw_weather, settings["weather_reference_column"], size["hub_height_m"], shear)
    weather.to_csv(os.path.join(lib, "weather", weather_file), index=False)

    # Vessels, port (thesis distance), fixed costs
    service_equipment = []
    for item in params["service_equipment"]:
        file, number = (item if isinstance(item, list) else (item, 1))
        shutil.copy(os.path.join(base, file), os.path.join(lib, "vessels", os.path.basename(file)))
        service_equipment.append([os.path.basename(file), number] if number > 1 else os.path.basename(file))
    for file in params.get("port_vessels", []):
        shutil.copy(os.path.join(base, file), os.path.join(lib, "vessels", os.path.basename(file)))
    match_hlv_to_wtiv(lib, params.get("hlv_matches_orbit_wtiv"), orbit.get("wtiv"), size["hub_height_m"], shear)
    port = _load_yaml(os.path.join(base, params["port"]))
    port_file = f"port_{port_km:g}km.yaml"
    port.update({"name": port_file[:-5], "site_distance": port_km,
                 "annual_fee": params["port_annual_fee_usd_per_kw"] * farm_MW * KW_PER_MW})
    _dump_yaml(port, os.path.join(lib, "project/port", port_file))
    shutil.copy(os.path.join(base, params["fixed_costs"]), os.path.join(lib, "project/config", "fixed_costs.yaml"))

    # Project config: the operation years, counted back from the end of the weather file
    # (01_inputs/capacity_factor/inputs.py > project_period; stops with a message if too short)
    period = cfp.project_period()
    start, end = period["operation_start_year"], period["operation_end_year"]
    config = {
        "name": f"thesis_{P_MW:g}MW".replace(".", "p"),   # CHANGED 2026-12-29: no dot (17.86 -> 17p86; log file names)
        "weather": weather_file,
        "service_equipment": service_equipment,
        "layout": layout_file,
        "layout_coords": "distance",
        "fixed_costs": "fixed_costs.yaml",
        "start_year": start,
        "end_year": end,
        "project_capacity": farm_MW,
        "port_distance": port_km,
        "port": port_file,
        **params["project"],
    }
    _dump_yaml(config, os.path.join(lib, "project/config", "config.yaml"))
    return lib, config, {"n_turbines": n_turbines, "hub_height_m": size["hub_height_m"], "shear": shear,
                         "capex_usd_per_kw": wt["capex_kw"], "replacements": replacement_failures(wt),
                         # ADDED 2026-12-14: ORBIT WTIV the heavy lift vessel was matched to (None: not matched)
                         "hlv_matched_to": ((orbit.get("wtiv") or {}).get("file")
                                            if params.get("hlv_matches_orbit_wtiv") else None),
                         # ADDED 2026-12-14 (R13): array cable sections, to count the replaced cables
                         "array_cables": array_cable_sections(layout, cable_prefix, params)}


# =============================================================================
# 3. Run
# =============================================================================

def vessel_hours(m):
    """
    Lifetime hours per vessel and activity, from the event log (first trial,
    2026-11-23; Metrics.emissions() is not used: in WOMBAT 0.13.5 its 'idle at
    port' time is computed from the transit rows). Waiting with no work
    ('no requests', 'work is complete') is left out.

    Returns:
        DataFrame: index = vessel, columns = activity hours, total_h, km_travelled
    """
    ev = m.events.loc[m.events.agent.isin(m.service_equipment_names),
                      ["agent", "action", "reason", "additional", "location", "duration", "distance_km"]].copy()
    ev["distance_km"] = ev["distance_km"].replace([np.inf, -np.inf], np.nan)
    add = ev["additional"].fillna("").str.lower()
    at_site = ev.location.isin(["site", "system"])
    at_port = ev.location.eq("port")
    delay = ev.action.eq("delay")
    no_work = delay & ev.reason.isin(("no requests", "work is complete"))
    weather = add.str.contains("weather")
    shift = add.str.contains("shift") | add.str.contains("next operational period")
    ev["category"] = np.select(
        [no_work, ev.action.eq("mobilization"), ev.location.eq("enroute"), at_site & ~delay,
         at_site & delay & weather, at_site & delay, at_port & shift, at_port & weather, at_port],
        ["no_work", "mobilization_h", "transit_h", "working_h", "weather_delay_site_h", "other_waiting_site_h",
         "waiting_shift_port_h", "weather_delay_port_h", "other_port_h"],
        "other_h")
    ev = ev[ev.category != "no_work"]
    hours = ev.pivot_table(index="agent", columns="category", values="duration", aggfunc="sum", fill_value=0.0)
    hours["total_h"] = hours.sum(axis=1)
    hours["km_travelled"] = ev.loc[ev.category.eq("transit_h")].groupby("agent").distance_km.sum()
    return hours.fillna(0.0)


def replacement_counts(m, replacements):
    """Completed replacements of the whole farm per Carroll group ({group: count}; CHANGED 2026-12-21, W1:
    was per WOMBAT subassembly)."""
    done = m.request_summary().reset_index()
    done = done[done["task"].isin(replacements)]
    counts = {sub: 0 for sub in sorted(set(replacements.values()))}
    for _, r in done.iterrows():
        counts[replacements[r["task"]]] += int(r["completed_requests"])
    return counts


def replaced_array_cables(m, array_cables):
    """
    ADDED 2026-12-14 (R13, decision a): completed array cable replacements of the whole farm,
    one whole cable section (turbine to its upstream node) per replacement.

    Args:
        m: WOMBAT Metrics
        array_cables (dict): array_cable_sections() ({"tasks", "sections"})

    Returns:
        dict: {ORBIT cable type: {"count": replacements, "km": replaced length}}
    """
    sections = array_cables["sections"]
    out = {s["type"]: {"count": 0, "km": 0.0} for s in sections.values()}
    ev = m.events
    done = set(ev.loc[ev.action.isin(("repair complete", "maintenance complete")), "request_id"])
    requests = ev.loc[ev.action.eq("repair request") & ev.reason.isin(array_cables["tasks"])
                      & ev.request_id.isin(done), ["request_id", "part_id"]].drop_duplicates("request_id")
    for part_id in requests.part_id:
        end_node = str(part_id).split("::")[-1]
        if end_node not in sections:
            raise ValueError(f"Replaced array cable {part_id}: end node {end_node} is not a turbine of the layout")
        s = sections[end_node]
        out[s["type"]]["count"] += 1
        out[s["type"]]["km"] += s["km"]
    return out


def seed_results(m, replacements, array_cables=None):
    """
    Results of one WOMBAT run (m = its Metrics, here the WOMBAT run inside WAVES):
    key results, OpEx by category, cost per vessel, vessel hours, replacements and
    (ADDED 2026-12-14, R13) replaced array cables.
    """
    out = {
        "availability_time":       float(m.time_based_availability("project", "windfarm").iloc[0, 0]),
        "availability_production": float(m.production_based_availability("project", "windfarm").iloc[0, 0]),
    }
    opex = m.opex("project", by_category=True).iloc[0].astype(float).to_dict()
    vessel_costs = m.equipment_costs("project", by_equipment=True).iloc[0].astype(float).to_dict()
    cables = replaced_array_cables(m, array_cables) if array_cables else {}
    return out, opex, vessel_costs, vessel_hours(m), replacement_counts(m, replacements), cables


def summarize_seeds(seeds, config):
    """Means over the seeds (list of seed_results() outputs), and the spread of the key results."""
    n_seeds = len(seeds)
    runs, opexes, vcosts, hours, repl, cables = (list(x) for x in zip(*seeds))
    runs = pd.DataFrame(runs)
    n_years = config["end_year"] - config["start_year"] + 1
    opex = pd.DataFrame(opexes).mean()
    return {
        "key":          runs.mean().to_dict(),
        "spread":       {k: {"min": float(runs[k].min()), "max": float(runs[k].max())}
                         for k in ("availability_time", "availability_production")},
        "opex":         opex.to_dict(),
        "opex_per_year": (opex / n_years).to_dict(),
        "vessel_costs": pd.DataFrame(vcosts).mean().to_dict(),
        "vessel_hours": (pd.concat(hours).groupby(level=0).sum() / n_seeds).to_dict(orient="index"),
        "replacements": pd.DataFrame(repl).mean().to_dict(),
        # ADDED 2026-12-14 (R13): mean count and km of replaced array cables per cable type
        "replaced_array_cables": {t: {k: float(np.mean([c[t][k] for c in cables])) for k in ("count", "km")}
                                  for t in (cables[0] if cables else {})},
        "n_years":      n_years,
        "n_seeds":      n_seeds,
    }


# =============================================================================
# 4. Export
# =============================================================================

def _clean(x):
    """numpy -> python types, floats rounded, for a readable YAML."""
    if isinstance(x, dict):
        return {str(k): _clean(v) for k, v in x.items()}
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (float, np.floating)):
        return round(float(x), 4)
    return x


HEADER = """# =============================================================================
# export_from_wombat.yaml — AUTO-GENERATED by 04_BOS (Waves)/thesis/run_waves.py ({date})
# Do not edit. Re-run: python "04_BOS (Waves)/thesis/run_waves.py" (WOMBAT run inside WAVES)
# =============================================================================
# One block per turbine size, means over the random seeds. Costs in USD 2024
# (WOMBAT default cost data = PLACEHOLDERS), hours and km over the whole
# simulated lifetime. Energy and capacity factor: not here (WOMBAT's would include
# availability losses only); the model's energy is in export_from_waves.yaml.
# =============================================================================
"""
SECTION_TITLES = {
    "GENERAL":           "GENERAL — farm WOMBAT was run for, seeds, years, weather",
    "AVAILABILITY":      "AVAILABILITY — time- and production-based (mean, min, max over seeds)",
    "OPEX_USD":          "OPEX — by category, whole farm, lifetime and per year (USD 2024)",
    "VESSEL_COSTS_USD":  "VESSEL COSTS — per vessel, whole farm, lifetime (USD 2024)",
    "VESSEL_HOURS":      "VESSEL HOURS — per vessel and activity, whole farm, lifetime (h, km)",
    "REPLACEMENTS":      ("REPLACEMENTS — completed per Carroll group, whole farm, lifetime; material per replacement "
                          "(W1): carroll_cost = Carroll material cost (EUR 2025) / EUR per kg of the components, "
                          "fraction = components x fraction, no_material = none"),
    "REPLACED_ARRAY_CABLES": ("REPLACED ARRAY CABLES — ADDED 2026-12-14 (R13): completed array cable replacements per "
                              "ORBIT cable type, whole farm, lifetime; one whole section (turbine to upstream node) each"),
}
SEPARATOR = "# " + "=" * 73


def collect_results(P_MW, turbine, config, info, res, params):
    """Everything exported to export_from_wombat.yaml for one size."""
    key = res["key"]
    return _clean({
        "GENERAL": {
            "P_MW":                P_MW,
            "upscaled_turbine_id": up.turbine_fingerprint(turbine),
            "n_turbines":          info["n_turbines"],
            "n_seeds":             res["n_seeds"],
            "years":               f"{config['start_year']}-{config['end_year']}",
            "n_years":             res["n_years"],
            "weather":             (f"{params['thesis_settings']['weather_reference_column']} extrapolated to hub "
                                    f"height {info['hub_height_m']:.1f} m (shear {info['shear']})"),
            "turbine_capex_usd_per_kw": info["capex_usd_per_kw"],
            "failure_data":        params["failure_data"],
            # ADDED 2026-12-14: day rate and weather limits of the heavy lift vessel = this ORBIT WTIV
            "heavy_lift_vessel_matched_to_orbit_wtiv": info.get("hlv_matched_to"),
        },
        "AVAILABILITY": {
            "time_based":       {"mean": key["availability_time"], **res["spread"]["availability_time"]},
            "production_based": {"mean": key["availability_production"], **res["spread"]["availability_production"]},
        },
        "OPEX_USD": {"lifetime": res["opex"], "per_year": res["opex_per_year"]},
        "VESSEL_COSTS_USD": res["vessel_costs"],
        "VESSEL_HOURS": res["vessel_hours"],
        "REPLACEMENTS": replacement_material(res["replacements"], params),
        "REPLACED_ARRAY_CABLES": res["replaced_array_cables"],
    })


def replacement_material(counts, params):
    """
    ADDED 2026-12-21 (W1, method of Kröhnert, Frehner & Stucki 2025, Annex VII): per Carroll group the
    completed replacements and the rule for their material (wombat_parameters.yaml > replacement_material).
    carroll_cost: Carroll major_replacement material cost, EUR 2015 x eur_2015_to_eur_2025 (EUR 2025);
    the mass (cost / EUR per kg of the components) is computed in 03_intermediate_results/upscaled_parameters.py.
    """
    rm = params["replacement_material"]
    data = _load_yaml(os.path.join(THESIS_DIR, params["carroll"]["file"]))["SUBASSEMBLIES"]
    out = {}
    for group, n in counts.items():
        if group in rm["carroll_cost"]:
            eur_2015 = data[group]["material_cost_EUR"]["major_replacement"]
            out[group] = {"count": n, "method": "carroll_cost",
                          "material_cost_eur_2015": eur_2015,
                          "material_cost_eur_2025": round(eur_2015 * rm["eur_2015_to_eur_2025"], 2),
                          "components": list(rm["carroll_cost"][group])}
        elif group in rm["fraction"]:
            out[group] = {"count": n, "method": "fraction", "components": dict(rm["fraction"][group])}
        else:
            out[group] = {"count": n, "method": "no_material"}
    return out


def export_results(results_by_power, path=EXPORT_FILE):
    """Write export_from_wombat.yaml: one block per size, one titled section per result."""
    big = "# " + "#" * 73
    with open(path, "w", encoding="utf-8") as f:
        f.write(HEADER.format(date=datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        for P, results in results_by_power.items():
            f.write(f"\n\n{big}\n# {power_key(P)} TURBINE\n{big}\n{power_key(P)}:\n")
            for k, block in results.items():
                f.write(f"\n  {SEPARATOR}\n  # {SECTION_TITLES.get(k, k)}\n  {SEPARATOR}\n")
                text = yaml.safe_dump({k: block}, sort_keys=False, allow_unicode=True, width=120)
                f.write("".join("  " + line for line in text.splitlines(keepends=True)))


def print_summary(res):
    """Short summary of the WOMBAT results of one size (printed by run_waves.py)."""
    print(f"     WOMBAT: availability {res['key']['availability_time']:.3f} (time) / "
          f"{res['key']['availability_production']:.3f} (production), "
          f"OpEx {res['opex_per_year']['OpEx'] / 1e6:,.1f} M USD/yr")
