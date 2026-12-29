# =============================================================================
# floris_setup.py — FLORIS (wakes) part of the WAVES run (used by run_waves.py, not run on its own)
# =============================================================================
# 1. build(): FLORIS inputs inside the WAVES library of one size:
#      turbine  thesis power and thrust curve (01_inputs/capacity_factor: IEA 15 MW scaled to the
#               rated power), rotor diameter, hub height; TSR and operation model from the
#               FLORIS turbine in floris_parameters.yaml
#      layout   turbine positions (floris_x, floris_y, m): the thesis layout (layout_setup.py,
#               ADDED 2026-12-25, L1) or, with thesis_layout > method: orbit, the ORBIT layout
#      weather  wind direction column (ERA5, 100 m; floris_parameters.yaml > wind_direction)
#      config   WAVES example wake model with the thesis layout, turbine and site
#      (floris_parameters.yaml)
# 2. seed_results(): results of the FLORIS run inside WAVES (no randomness: seed 1)
# 3. Export -> 03_intermediate_results/export_from_floris.yaml: energy without and with
#    wakes (no availability or other losses), wake loss of the farm and per turbine
#
# The FLORIS code (04_BOS (Waves)/FLORIS/) is not modified. FLORIS installed: pip install -e "04_BOS (Waves)/FLORIS"
# =============================================================================

import sys
sys.dont_write_bytecode = True   # no __pycache__ files inside the original FLORIS folder

import datetime
import os

import numpy as np
import pandas as pd
import yaml

import wombat_setup as rw


# =============================================================================
# Paths and settings
# =============================================================================

THESIS_DIR = os.path.dirname(os.path.abspath(__file__))          # 04_BOS (Waves)/thesis
TOOLS_DIR  = os.path.dirname(THESIS_DIR)                          # 04_BOS (Waves) (WAVES, ORBIT, WOMBAT, FLORIS)
ROOT       = os.path.dirname(TOOLS_DIR)                           # thesis-model

PARAMETERS_FILE = os.path.join(THESIS_DIR, "floris_parameters.yaml")
WAVES_LIBRARY   = os.path.join(TOOLS_DIR, "WAVES", "library")
EXPORT_FILE     = os.path.join(ROOT, "03_intermediate_results", "export_from_floris.yaml")

cfp = rw.cfp
KW_PER_MW = 1000.0
# ACCEPTED 2026-12-09 (F5): 8,760 h per year, leap days ignored. The operation years hold 5 leap
# years (120 h, 0.07 %), so the capacity factors in export_from_floris.yaml are ~0.07 % too high
# (e.g. 54.84 % instead of ~54.80 %). Only the CF: the energy (kWh) is not affected.
HOURS_PER_YEAR = 8760.0
WIND_DIRECTION_COLUMN = "wind_direction"
# Label of the power / thrust curve in the exports
POWER_THRUST_CURVE = "IEA 15 MW (FLORIS iea_15MW.yaml), power x P / 15 MW, Ct unchanged"


def _load_yaml(path):
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def _dump_yaml(data, path):
    with open(path, "w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, sort_keys=False)


def load_parameters():
    return _load_yaml(PARAMETERS_FILE)


def power_key(P_MW):
    """Block name of one turbine size, e.g. '15 MW'."""
    return f"{P_MW:g} MW"


# =============================================================================
# 1. FLORIS inputs
# =============================================================================

def floris_turbine(P_MW, size, cf_inputs, params):
    """
    FLORIS turbine of one size: thesis power and thrust curve (01_inputs/capacity_factor:
    the IEA 15 MW table, power x P / 15 MW, Ct unchanged, its reference air density),
    rotor diameter and hub height; TSR and the other settings from the FLORIS turbine in
    floris_parameters.yaml.
    """
    import floris
    base_file = os.path.join(os.path.dirname(floris.__file__), "turbine_library",
                             f"{params['base_turbine']}.yaml")
    base = _load_yaml(base_file)
    table = base["power_thrust_table"]
    curve = cfp.power_curve(size["rated_power_MW"] * KW_PER_MW, cf_inputs)
    _, ref_air_density = cfp.reference_curve(cf_inputs)
    new_table = {k: v for k, v in table.items() if k not in ("wind_speed", "power", "thrust_coefficient")}
    new_table.update({"ref_air_density": ref_air_density,
                      "wind_speed": curve["wind_speed"].tolist(), "power": curve["power_kW"].tolist(),
                      "thrust_coefficient": curve["thrust_coefficient"].tolist()})
    # NOT USED (2026-12-09): generic INNWIND power curve with the Ct of the FLORIS turbine
    # curve = rw.power_curve_df(size, cf_inputs)
    # ws = curve["windspeed_ms"].to_numpy()
    # ct = np.interp(ws, table["wind_speed"], table["thrust_coefficient"])
    # ct[curve["power_kw"].to_numpy() <= 0] = 0.0                 # no thrust where the turbine is stopped
    # new_table.update({"ref_air_density": cf_inputs.site.air_density,
    #                   "wind_speed": ws.tolist(), "power": curve["power_kw"].tolist(),
    #                   "thrust_coefficient": ct.tolist()})
    # CHANGED 2026-12-29 (sizes = farm / N, e.g. 17.86 MW): no dot in the name, FLORIS finds the file
    # with Path(name).with_suffix(".yaml"), which cuts the name at a dot (thesis_17.86MW -> thesis_17.yaml)
    return {"turbine_type": f"thesis_{P_MW:g}MW".replace(".", "p"), "hub_height": float(size["hub_height_m"]),
            "rotor_diameter": float(size["rotor_diameter_m"]), "TSR": base["TSR"],
            "operation_model": base["operation_model"], "power_thrust_table": new_table}


def floris_config(layout, turbine_name, params, site):
    """FLORIS configuration: WAVES example wake model with the thesis layout, turbine and site."""
    cfg = _load_yaml(os.path.join(WAVES_LIBRARY, params["base_library"], params["config"]))
    turbines = layout[layout["type"] == "turbine"]
    cfg["name"] = f"thesis {turbine_name}"
    cfg["farm"]["layout_x"] = turbines["floris_x"].astype(float).tolist()
    cfg["farm"]["layout_y"] = turbines["floris_y"].astype(float).tolist()
    cfg["farm"]["turbine_type"] = [turbine_name] * len(turbines)
    cfg["flow_field"].update({
        "air_density": site.air_density,
        "wind_shear": site.shear_exponent,
        "reference_wind_height": -1,               # hub height
        "turbulence_intensities": [params["turbulence_intensity"]],
        "wind_directions": [270.0],                # replaced by the weather in the wind rose run
        "wind_speeds": [8.0],
    })
    return cfg


def wind_direction(weather, params):
    """
    Wind direction (deg) per hour: the weather column (ERA5), or - PLACEHOLDER if no
    column is given - 'uniform': 0, 10, ..., 350 deg in turn, hour by hour.
    """
    wd = params["wind_direction"]
    if wd["column"]:
        return weather[wd["column"]]
    if wd["placeholder"] == "uniform":
        return pd.Series((np.arange(len(weather)) % 36) * 10.0, index=weather.index)
    raise ValueError("floris_parameters.yaml > wind_direction: give a column or placeholder: uniform")


def build(P_MW, turbine, lib, config, cf_inputs, params, positions=None):
    """
    FLORIS inputs inside the WAVES library `lib` (WOMBAT part already built, config =
    its WOMBAT config): FLORIS positions in the layout, wind direction in the weather,
    FLORIS turbine file. Returns the FLORIS config (dict).
    positions: ADDED 2026-12-25 (L1): FLORIS positions (m) by WOMBAT turbine id
    (layout_setup.floris_positions); None = the turbine positions of the WOMBAT layout (ORBIT).
    """
    site = cfp.load_site()

    # Layout: FLORIS positions (m) = the thesis layout (CHANGED 2026-12-25, L1) or the turbine
    # positions of the WOMBAT layout (ORBIT grid). WAVES matches FLORIS to the WOMBAT turbines by
    # the floris_x / floris_y columns (connect_floris_to_layout).
    layout_path = os.path.join(lib, "project/plant", config["layout"])
    layout = pd.read_csv(layout_path)
    is_turbine = layout["type"] == "turbine"
    if positions is None:
        layout["floris_x"] = layout["longitude"].where(is_turbine)
        layout["floris_y"] = layout["latitude"].where(is_turbine)
    else:
        ids = layout.loc[is_turbine, "id"]
        if set(ids) != set(positions.index):
            raise ValueError(f"thesis layout ({len(positions)} turbines) does not match the WOMBAT layout "
                             f"({len(ids)} turbines)")
        layout["floris_x"] = layout["id"].map(positions["floris_x"]).where(is_turbine)
        layout["floris_y"] = layout["id"].map(positions["floris_y"]).where(is_turbine)
    layout.to_csv(layout_path, index=False)

    # Weather: wind direction column (FLORIS uses the WOMBAT hub-height wind speed)
    weather_path = os.path.join(lib, "weather", config["weather"])
    weather = pd.read_csv(weather_path)
    weather[WIND_DIRECTION_COLUMN] = wind_direction(weather, params).to_numpy()
    weather.to_csv(weather_path, index=False)

    # FLORIS turbine (turbines/ is FLORIS's turbine library in WAVES)
    ft = floris_turbine(P_MW, turbine["SIZE"], cf_inputs, params)
    _dump_yaml(ft, os.path.join(lib, "turbines", f"{ft['turbine_type']}.yaml"))
    return floris_config(layout, ft["turbine_type"], params, site)


# =============================================================================
# 2. Results
# =============================================================================

def seed_results(project):
    """
    FLORIS results of one WAVES run (project = the WAVES Project after running):
    farm energy without and with wakes (kWh, operation years), wake loss per turbine.
    """
    potential = float(project.energy_potential(units="kw"))
    wake_loss = float(project.wake_losses(units="kw"))
    per_turbine = project.wake_losses(by="turbine", ratio=True).iloc[0]
    rose = project.project_wind_rose
    return {
        "energy_potential_kwh": potential,
        "energy_waked_kwh":     potential - wake_loss,
        "wake_loss":            wake_loss / potential,
        "wake_loss_turbine":    {str(k): float(v) for k, v in per_turbine.items()},
        "operations_years":     float(project.operations_years),
        "n_wind_directions":    int(len(rose.wind_directions)),
        "n_wind_speeds":        int(len(rose.wind_speeds)),
    }


def _clean(x):
    if isinstance(x, dict):
        return {str(k): _clean(v) for k, v in x.items()}
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (float, np.floating)):
        return round(float(x), 6)
    return x


def collect_results(P_MW, turbine, n_turbines, res, params, farm_MW):
    """Everything exported to export_from_floris.yaml for one size."""
    wd = params["wind_direction"]
    hours = farm_MW * KW_PER_MW * HOURS_PER_YEAR * res["operations_years"]
    per_turbine = pd.Series(res["wake_loss_turbine"])
    return _clean({
        "GENERAL": {
            "P_MW":                P_MW,
            "upscaled_turbine_id": rw.up.turbine_fingerprint(turbine),
            "n_turbines":          n_turbines,
            "farm_MW":             farm_MW,
            "operations_years":    res["operations_years"],
            "wind_direction":      wd["column"] or f"PLACEHOLDER: {wd['placeholder']}",
            "power_thrust_curve":  POWER_THRUST_CURVE,
            "wake_model":          f"PLACEHOLDER: {params['config']}",
            "turbulence_intensity": params["turbulence_intensity"],
            "wind_rose_bins":      f"{res['n_wind_directions']} directions x {res['n_wind_speeds']} wind speeds",
        },
        "ENERGY_KWH": {
            "potential": res["energy_potential_kwh"],
            "waked":     res["energy_waked_kwh"],
        },
        "CAPACITY_FACTOR": {
            "potential": res["energy_potential_kwh"] / hours,
            "waked":     res["energy_waked_kwh"] / hours,
        },
        "WAKE_LOSS": {
            "farm":        res["wake_loss"],
            "turbine_min": float(per_turbine.min()),
            "turbine_max": float(per_turbine.max()),
            "per_turbine": res["wake_loss_turbine"],
        },
    })


HEADER = """# =============================================================================
# export_from_floris.yaml — AUTO-GENERATED by 04_BOS (Waves)/thesis/run_waves.py ({date})
# Do not edit. Re-run: python "04_BOS (Waves)/thesis/run_waves.py" (FLORIS run inside WAVES)
# =============================================================================
# One block per turbine size. FLORIS wind rose over the operation years (no randomness:
# WAVES seed 1). Energy in kWh, whole farm, over the operation years, WITHOUT availability,
# environmental, technical or electrical losses (those are in export_from_waves.yaml).
# Wind direction (ERA5), power / thrust curve and wake model (PLACEHOLDERS): see GENERAL.
# =============================================================================
"""
SECTION_TITLES = {
    "GENERAL":         "GENERAL — farm FLORIS was run for, wind data and wake model",
    "ENERGY_KWH":      "ENERGY — without wakes (potential) and with wakes, whole farm, operation years (kWh)",
    "CAPACITY_FACTOR": "CAPACITY FACTOR — without and with wakes (no other losses)",
    "WAKE_LOSS":       "WAKE LOSS — share of the potential energy lost to wakes, farm and per turbine",
}
SEPARATOR = "# " + "=" * 73


def export_results(results_by_power, path=EXPORT_FILE):
    """Write export_from_floris.yaml: one block per size, one titled section per result."""
    big = "# " + "#" * 73
    with open(path, "w", encoding="utf-8") as f:
        f.write(HEADER.format(date=datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        for P, results in results_by_power.items():
            f.write(f"\n\n{big}\n# {power_key(P)} TURBINE\n{big}\n{power_key(P)}:\n")
            for k, block in results.items():
                f.write(f"\n  {SEPARATOR}\n  # {SECTION_TITLES.get(k, k)}\n  {SEPARATOR}\n")
                text = yaml.safe_dump({k: block}, sort_keys=False, allow_unicode=True, width=120)
                f.write("".join("  " + line for line in text.splitlines(keepends=True)))


def print_summary(results):
    """Short summary of the FLORIS results of one size (printed by run_waves.py)."""
    w, cf = results["WAKE_LOSS"], results["CAPACITY_FACTOR"]
    print(f"     FLORIS: wake loss {w['farm']:.1%} (turbines {w['turbine_min']:.1%}-{w['turbine_max']:.1%}), "
          f"CF without / with wakes {cf['potential']:.1%} / {cf['waked']:.1%}")
