# =============================================================================
# run_wombat.py — Run WOMBAT (O&M) for the thesis wind farm and export the results
# =============================================================================
# 1. Read the upscaled turbines (03_intermediate_results/upscaled_turbines.yaml),
#    the ORBIT results (export_from_orbit.yaml, orbit_layout_<P>MW.csv) and
#    thesis/wombat_parameters.yaml
# 2. Build one WOMBAT library per size in thesis/generated/wombat/<P>MW/: thesis
#    turbine, layout, power curve, hub-height weather; WOMBAT default data
#    (placeholders) for failures, vessels, port and fixed costs
#    (subassemblies in remove_subassemblies dropped)
# 3. Run WOMBAT n_seeds times per size
# 4. Export the means to 03_intermediate_results/export_from_wombat.yaml, with the
#    number of replacements per subassembly and its thesis components (replacement_mapping)
#
# The WOMBAT code (08_Waves/WOMBAT/) is not modified. Based on the first
# trial of 2026-11-23 (run_wombat_15MW.py, export_thesis_for_wombat.py).
#
# Run: python 08_Waves/thesis/run_wombat.py [--seeds N]
#      (after run_upscaling.py and 08_Waves/thesis/run_orbit.py)
# =============================================================================

import sys
sys.dont_write_bytecode = True   # no __pycache__ files inside the original WOMBAT folder

import argparse
import datetime
import importlib
import os
import shutil
import time
import warnings

import numpy as np
import pandas as pd
import yaml

from wombat import Simulation


# =============================================================================
# Paths and settings
# =============================================================================

THESIS_DIR = os.path.dirname(os.path.abspath(__file__))          # 08_Waves/thesis
TOOLS_DIR  = os.path.dirname(THESIS_DIR)                          # 08_Waves (WAVES, ORBIT, WOMBAT)
ROOT       = os.path.dirname(TOOLS_DIR)                           # thesis-model

PARAMETERS_FILE = os.path.join(THESIS_DIR, "wombat_parameters.yaml")
WOMBAT_LIBRARY  = os.path.join(TOOLS_DIR, "WOMBAT", "library")
GENERATED_DIR   = os.path.join(THESIS_DIR, "generated", "wombat") # one WOMBAT library per size (not in git)
RESULTS_DIR     = os.path.join(ROOT, "03_intermediate_results")
ORBIT_FILE      = os.path.join(RESULTS_DIR, "export_from_orbit.yaml")
LAYOUT_FILE     = os.path.join(RESULTS_DIR, "orbit_layout_{P:g}MW.csv")
EXPORT_FILE     = os.path.join(RESULTS_DIR, "export_from_wombat.yaml")

# Thesis modules (folder names start with a digit)
sys.path.insert(0, ROOT)
up = importlib.import_module("02_upscaling")
costs_mod = importlib.import_module("05_economic.costs")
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

def orbit_block(P_MW, turbine):
    """
    ORBIT results of one size; they must be for the current upscaled turbine
    (same id as stored by run_orbit.py), since the layout comes from ORBIT.
    """
    if not os.path.isfile(ORBIT_FILE):
        raise FileNotFoundError(f"{ORBIT_FILE} not found: run 08_Waves/thesis/run_orbit.py first")
    block = _load_yaml(ORBIT_FILE).get(power_key(P_MW))
    if block is None or block["GENERAL"]["upscaled_turbine_id"] != up.turbine_fingerprint(turbine):
        raise ValueError(f"No ORBIT results for the current {P_MW:g} MW turbine: rerun 08_Waves/thesis/run_orbit.py")
    return block


def turbine_capex_usd_per_kw(turbine, n_turbines, unit_costs):
    """Turbine cost per kW (05_economic, EUR 2025) converted to USD 2024 (WOMBAT cost basis)."""
    P_MW = turbine["SIZE"]["rated_power_MW"]
    tech = {"COMPONENT_MASSES_KG": up.component_masses_flat(turbine), "COMPONENT_MATERIALS_KG": turbine["MATERIALS"],
            "MW_PER_TURBINE": P_MW, "N_TURBINES": n_turbines}
    eur_per_kw = costs_mod.cost_table(tech, unit_costs)["cost_per_turbine"].sum() / (P_MW * KW_PER_MW)
    return eur_per_kw / unit_costs["usd_2024_to_eur_2025"]


def power_curve_df(size, cf_inputs):
    """Thesis power curve (01_inputs/capacity_factor) in WOMBAT format: windspeed_ms, power_kw."""
    t = cfp.turbine_from_size(size, cf_inputs)
    u = np.arange(0.0, t.cut_out + POWER_CURVE_STEP / 2, POWER_CURVE_STEP)
    pc = cfp.power_curve(t, u, cf_inputs.site.air_density)
    return pd.DataFrame({"windspeed_ms": u, "power_kw": pc["p_el_kW"]})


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
    (layout_coords: distance, coordinates in m, cable lengths in km).
    cable_prefix: added to the array cable file names (WAVES: avoids a clash with
    the ORBIT cable files of the same name in a shared library).
    """
    path = LAYOUT_FILE.format(P=P_MW)
    if not os.path.isfile(path):
        raise FileNotFoundError(f"{path} not found: rerun 08_Waves/thesis/run_orbit.py")
    orbit = pd.read_csv(path)
    rows = [{"id": SUBSTATION_ID, "substation_id": SUBSTATION_ID, "name": "offshore substation",
             "type": "substation", "longitude": 0.0, "latitude": 0.0, "string": "", "order": "",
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
    shape 1, time = repair time (h), materials = cost (EUR 2015 -> USD 2024).
    Vessel and operation_reduction per level: as in the original turbine file.
    """
    data = _load_yaml(os.path.join(THESIS_DIR, params["carroll"]["file"]))
    fx = params["carroll"]["eur_2015_to_usd_2024"]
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
            for category, level in CARROLL_LEVELS.items():
                rate = c["failure_rate"][category]
                if not rate:
                    continue
                t = template.get(level, {})
                failure = {
                    "scale":               round(1.0 / rate, 4),
                    "shape":               1,
                    "time":                c["repair_time_h"][category] or 0,
                    "materials":           round(c["material_cost_EUR"][category] * fx, 2),
                    "service_equipment":   t.get("service_equipment", "LCN" if level == 3 else "CTV"),
                    "operation_reduction": t.get("operation_reduction", 0),
                    "level":               level,
                    "description":         f"Carroll {group} {category.replace('_', ' ')}",
                }
                if level == 3:
                    failure["replacement"] = True
                failures.append(failure)
        wt[sub]["failures"] = failures or [dict(NO_FAILURE)]


def replacement_failures(wt):
    """{failure description: subassembly} of the failures with replacement: true in a WOMBAT turbine."""
    return {f["description"]: sub for sub, v in wt.items() if isinstance(v, dict)
            for f in v.get("failures", []) if f.get("replacement")}


def check_replacement_mapping(wt, params, components):
    """
    Every subassembly with a replacement failure must be in replacement_mapping,
    with thesis component names (otherwise replaced mass would be lost).
    """
    mapping = params["replacement_mapping"]
    missing = sorted(set(replacement_failures(wt).values()) - set(mapping))
    if missing:
        raise ValueError(f"wombat_parameters.yaml > replacement_mapping: no entry for {missing}")
    unknown = sorted({c for comps in mapping.values() for c in comps} - set(components))
    if unknown:
        raise ValueError(f"wombat_parameters.yaml > replacement_mapping: unknown component(s) {unknown}")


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


def build_library(P_MW, turbine, inputs, params, raw_weather, cf_inputs, unit_costs, lib=None, cable_prefix=""):
    """
    Write the WOMBAT library of one size to generated/wombat/<P>MW/ (or to lib, e.g. a
    WAVES library: 08_Waves/thesis/run_waves.py) and return its config.
    """
    lib = lib or os.path.join(GENERATED_DIR, f"{P_MW:g}MW")
    clear_files(lib)
    for sub in ("project/config", "project/plant", "project/port", "turbines", "substations",
                "cables", "vessels", "weather", "results"):
        os.makedirs(os.path.join(lib, sub), exist_ok=True)
    base = os.path.join(WOMBAT_LIBRARY, params["thesis_settings"]["base_library"])
    size = turbine["SIZE"]
    orbit = orbit_block(P_MW, turbine)
    n_turbines = up.n_turbines(P_MW, inputs)
    farm_MW = n_turbines * P_MW
    port_km = float(orbit["TRANSPORT"]["distance_port_to_site_km"])

    # Turbine: placeholder reliability data, thesis size, power curve and cost
    turbine_file = f"turbine_{P_MW:g}MW.yaml"
    curve_file = f"power_curve_{P_MW:g}MW.csv"
    power_curve_df(size, cf_inputs).to_csv(os.path.join(lib, "turbines", curve_file), index=False)
    wt = _load_yaml(os.path.join(base, params["turbine_reliability"]))
    for sub in params.get("remove_subassemblies", []):
        wt.pop(sub, None)
    if params["failure_data"] == "carroll":
        carroll_failures(wt, params)
    elif params["failure_data"] != "wombat_default":
        raise ValueError("wombat_parameters.yaml > failure_data must be carroll or wombat_default")
    check_replacement_mapping(wt, params, up.component_masses_flat(turbine))
    wt["capacity_kw"] = P_MW * KW_PER_MW
    wt["capex_kw"] = round(float(turbine_capex_usd_per_kw(turbine, n_turbines, unit_costs)), 2)
    wt["power_curve"] = {"file": curve_file, "bin_width": POWER_CURVE_STEP}
    _dump_yaml(wt, os.path.join(lib, "turbines", turbine_file))

    # Layout (ORBIT) and cables / substation (placeholders, named as in the layout)
    layout = wombat_layout(P_MW, float(orbit["EXPORT_CABLES"]["length_per_cable_km"]), turbine_file, cable_prefix)
    layout_file = f"layout_{P_MW:g}MW.csv"
    layout.to_csv(os.path.join(lib, "project/plant", layout_file), index=False)
    shutil.copy(os.path.join(base, params["substation"]), os.path.join(lib, "substations", SUBSTATION_FILE))
    shutil.copy(os.path.join(base, params["export_cable"]), os.path.join(lib, "cables", EXPORT_CABLE_FILE))
    for cable in sorted(set(layout.loc[layout["type"] == "turbine", "upstream_cable"])):
        shutil.copy(os.path.join(base, params["array_cable"]), os.path.join(lib, "cables", cable))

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
    port = _load_yaml(os.path.join(base, params["port"]))
    port_file = f"port_{port_km:g}km.yaml"
    port.update({"name": port_file[:-5], "site_distance": port_km,
                 "annual_fee": params["port_annual_fee_usd_per_kw"] * farm_MW * KW_PER_MW})
    _dump_yaml(port, os.path.join(lib, "project/port", port_file))
    shutil.copy(os.path.join(base, params["fixed_costs"]), os.path.join(lib, "project/config", "fixed_costs.yaml"))

    # Project config: first project_lifetime_y years of the weather file
    years = raw_weather["datetime"].dt.year
    start = int(years.min())
    end = min(int(years.max()), start + int(inputs["FARM"]["project_lifetime_y"]) - 1)
    config = {
        "name": f"thesis_{P_MW:g}MW",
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
                         "capex_usd_per_kw": wt["capex_kw"], "replacements": replacement_failures(wt)}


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
    """Completed replacements of the whole farm per subassembly ({subassembly: count})."""
    done = m.request_summary().reset_index()
    done = done[done["task"].isin(replacements)]
    counts = {sub: 0 for sub in sorted(set(replacements.values()))}
    for _, r in done.iterrows():
        counts[replacements[r["task"]]] += int(r["completed_requests"])
    return counts


def run_seed(lib, seed, replacements):
    """One WOMBAT simulation: key results, OpEx by category, cost per vessel, vessel hours, replacements."""
    sim = Simulation(lib, "config.yaml", random_seed=seed)
    sim.run(delete_logs=True, save_metrics_inputs=False)
    m = sim.metrics
    out = {
        "availability_time":       float(m.time_based_availability("project", "windfarm").iloc[0, 0]),
        "availability_production": float(m.production_based_availability("project", "windfarm").iloc[0, 0]),
        "capacity_factor_gross":   float(m.capacity_factor("gross", "project", "windfarm").iloc[0, 0]),
        "capacity_factor_net":     float(m.capacity_factor("net", "project", "windfarm").iloc[0, 0]),
        "energy_lifetime_GWh":     float(m.power_production("project", "windfarm", units="gwh").iloc[0, 0]),
    }
    opex = m.opex("project", by_category=True).iloc[0].astype(float).to_dict()
    vessel_costs = m.equipment_costs("project", by_equipment=True).iloc[0].astype(float).to_dict()
    return out, opex, vessel_costs, vessel_hours(m), replacement_counts(m, replacements)


def run_size(lib, config, n_seeds, replacements):
    """n_seeds simulations of one size; means (and spread of the key results)."""
    runs, opexes, vcosts, hours, repl = [], [], [], [], []
    for seed in range(1, n_seeds + 1):
        t0 = time.time()
        out, opex, vc, vh, rc = run_seed(lib, seed, replacements)
        runs.append(out), opexes.append(opex), vcosts.append(vc), hours.append(vh), repl.append(rc)
        print(f"     seed {seed}: availability {out['availability_time']:.3f} (time), "
              f"OpEx {opex['OpEx'] / 1e6:,.1f} M USD, {time.time() - t0:,.0f} s")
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
        "n_years":      n_years,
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
# export_from_wombat.yaml — AUTO-GENERATED by 08_Waves/thesis/run_wombat.py ({date})
# Do not edit. Re-run: python 08_Waves/thesis/run_wombat.py
# =============================================================================
# One block per turbine size, means over the random seeds. Costs in USD 2024
# (WOMBAT default cost data = PLACEHOLDERS), hours and km over the whole
# simulated lifetime. WOMBAT energy and capacity factors include availability
# only (no wake or electrical losses).
# =============================================================================
"""
SECTION_TITLES = {
    "GENERAL":           "GENERAL — farm WOMBAT was run for, seeds, years, weather",
    "AVAILABILITY":      "AVAILABILITY — time- and production-based (mean, min, max over seeds)",
    "ENERGY":            "ENERGY — capacity factors and lifetime energy (availability losses only)",
    "OPEX_USD":          "OPEX — by category, whole farm, lifetime and per year (USD 2024)",
    "VESSEL_COSTS_USD":  "VESSEL COSTS — per vessel, whole farm, lifetime (USD 2024)",
    "VESSEL_HOURS":      "VESSEL HOURS — per vessel and activity, whole farm, lifetime (h, km)",
    "REPLACEMENTS":      "REPLACEMENTS — completed per subassembly, whole farm, lifetime; thesis components x fraction",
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
            "n_seeds":             params["thesis_settings"]["n_seeds"],
            "years":               f"{config['start_year']}-{config['end_year']}",
            "n_years":             res["n_years"],
            "weather":             (f"{params['thesis_settings']['weather_reference_column']} extrapolated to hub "
                                    f"height {info['hub_height_m']:.1f} m (shear {info['shear']})"),
            "turbine_capex_usd_per_kw": info["capex_usd_per_kw"],
            "failure_data":        params["failure_data"],
        },
        "AVAILABILITY": {
            "time_based":       {"mean": key["availability_time"], **res["spread"]["availability_time"]},
            "production_based": {"mean": key["availability_production"], **res["spread"]["availability_production"]},
        },
        "ENERGY": {k: key[k] for k in ("capacity_factor_gross", "capacity_factor_net", "energy_lifetime_GWh")},
        "OPEX_USD": {"lifetime": res["opex"], "per_year": res["opex_per_year"]},
        "VESSEL_COSTS_USD": res["vessel_costs"],
        "VESSEL_HOURS": res["vessel_hours"],
        "REPLACEMENTS": {sub: {"count": n, "components": params["replacement_mapping"][sub]}
                         for sub, n in res["replacements"].items()},
    })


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


# =============================================================================
# Run
# =============================================================================

def main():
    parser = argparse.ArgumentParser(description="Run WOMBAT for every upscaled turbine")
    parser.add_argument("--seeds", type=int, help="number of random seeds (default: wombat_parameters.yaml)")
    args = parser.parse_args()
    warnings.filterwarnings("ignore")

    params = _load_yaml(PARAMETERS_FILE)
    if args.seeds:
        params["thesis_settings"]["n_seeds"] = args.seeds
    n_seeds = params["thesis_settings"]["n_seeds"]
    inputs = up.load_turbine_inputs()
    turbines = up.load_upscaled_turbines()
    cf_inputs = cfp.load_cf_inputs()
    unit_costs = costs_mod.load_unit_costs()
    raw_weather = pd.read_csv(os.path.join(THESIS_DIR, params["thesis_settings"]["weather_file"]),
                              parse_dates=["datetime"])

    results_by_power = {}
    for P_MW, turbine in turbines.items():
        lib, config, info = build_library(P_MW, turbine, inputs, params, raw_weather, cf_inputs, unit_costs)
        print(f"[..] Running WOMBAT: {info['n_turbines']} x {P_MW:g} MW, {config['start_year']}-{config['end_year']}, "
              f"{n_seeds} seed(s), hub {info['hub_height_m']:.1f} m")
        res = run_size(lib, config, n_seeds, info["replacements"])
        results_by_power[P_MW] = collect_results(P_MW, turbine, config, info, res, params)
        print(f"     Mean: availability {res['key']['availability_time']:.3f} (time) / "
              f"{res['key']['availability_production']:.3f} (production), "
              f"OpEx {res['opex_per_year']['OpEx'] / 1e6:,.1f} M USD/yr")

    export_results(results_by_power)
    print(f"[OK] Exported {', '.join(power_key(P) for P in results_by_power)} to {os.path.relpath(EXPORT_FILE, ROOT)}")


if __name__ == "__main__":
    main()
