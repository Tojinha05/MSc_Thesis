# =============================================================================
# run_waves.py — Run WAVES (ORBIT + WOMBAT + FLORIS) for the thesis wind farm
# =============================================================================
# 1. Read the upscaled turbines, the ORBIT results (layout) and thesis/waves_parameters.yaml
# 2. Build one WAVES library per size in thesis/generated/<P>MW/:
#      ORBIT config  <- 08_Orbit/thesis/run_orbit.py (build_config)
#      WOMBAT library <- 09_Wombat/thesis/run_wombat.py (build_library), plus the FLORIS
#                        positions in the layout and the ORBIT / FLORIS weather columns
#      FLORIS config + turbine <- here (thesis power curve, FLORIS IEA 15 MW thrust curve)
# 3. Run WAVES n_seeds times per size (WOMBAT random seeds 1..n)
#    WIND DIRECTION IS A PLACEHOLDER: the HKN weather file has no direction column, so every
#    hour gets 0, 10, ..., 350 deg in turn (waves_parameters.yaml > wind_direction)
# 4. Export the means to 03_intermediate_results/export_from_waves.yaml: energy with
#    wake, availability, environmental, technical and electrical losses (the model's
#    energy since 2026-12-05)
#
# The WAVES, ORBIT and WOMBAT code (10_Waves/, 08_Orbit/, 09_Wombat/ outside thesis/)
# is not modified.
#
# Run: python 10_Waves/thesis/run_waves.py [--seeds N]
#      (after run_upscaling.py and 08_Orbit/thesis/run_orbit.py)
# =============================================================================

import sys
sys.dont_write_bytecode = True   # no __pycache__ files inside the original WAVES / ORBIT / WOMBAT folders

import argparse
import contextlib
import datetime
import io
import os
import time
import warnings

import numpy as np
import pandas as pd
import yaml


# =============================================================================
# Paths and settings
# =============================================================================

THESIS_DIR = os.path.dirname(os.path.abspath(__file__))          # 10_Waves/thesis
WAVES_DIR  = os.path.dirname(THESIS_DIR)                          # 10_Waves
ROOT       = os.path.dirname(WAVES_DIR)                           # thesis-model

PARAMETERS_FILE = os.path.join(THESIS_DIR, "waves_parameters.yaml")
WAVES_LIBRARY   = os.path.join(WAVES_DIR, "library")
GENERATED_DIR   = os.path.join(THESIS_DIR, "generated")           # one WAVES library per size (not in git)
EXPORT_FILE     = os.path.join(ROOT, "03_intermediate_results", "export_from_waves.yaml")

# The ORBIT and WOMBAT thesis wrappers: their configs are reused, so all three runs share one logic
sys.path.insert(0, os.path.join(ROOT, "08_Orbit", "thesis"))
sys.path.insert(0, os.path.join(ROOT, "09_Wombat", "thesis"))
with contextlib.redirect_stdout(io.StringIO()):
    import run_orbit as ro
import run_wombat as rw
from waves import Project

up, cfp = rw.up, rw.cfp
KW_PER_MW = 1000.0
HOURS_PER_YEAR = 8760.0
# WOMBAT array cable files get this prefix: ORBIT reads cable files of the same name (XLPE_...)
WOMBAT_CABLE_PREFIX = "wombat_"
WIND_DIRECTION_COLUMN = "wind_direction"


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
# 1. FLORIS inputs
# =============================================================================

def floris_turbine(P_MW, size, cf_inputs, params):
    """
    FLORIS turbine of one size: thesis power curve (01_inputs/capacity_factor),
    rotor diameter and hub height; thrust curve (Ct vs wind speed), TSR and the
    other settings from the FLORIS turbine in waves_parameters.yaml (PLACEHOLDER).
    """
    import floris
    base_file = os.path.join(os.path.dirname(floris.__file__), "turbine_library",
                             f"{params['floris']['thrust_curve_turbine']}.yaml")
    base = _load_yaml(base_file)
    table = base["power_thrust_table"]
    curve = rw.power_curve_df(size, cf_inputs)
    ws = curve["windspeed_ms"].to_numpy()
    ct = np.interp(ws, table["wind_speed"], table["thrust_coefficient"])
    ct[curve["power_kw"].to_numpy() <= 0] = 0.0                 # no thrust where the turbine is stopped
    new_table = {k: v for k, v in table.items() if k not in ("wind_speed", "power", "thrust_coefficient")}
    new_table.update({"ref_air_density": cf_inputs.site.air_density,
                      "wind_speed": ws.tolist(), "power": curve["power_kw"].tolist(),
                      "thrust_coefficient": ct.tolist()})
    return {"turbine_type": f"thesis_{P_MW:g}MW", "hub_height": float(size["hub_height_m"]),
            "rotor_diameter": float(size["rotor_diameter_m"]), "TSR": base["TSR"],
            "operation_model": base["operation_model"], "power_thrust_table": new_table}


def floris_config(layout, turbine_name, params, site):
    """FLORIS configuration: WAVES example wake model with the thesis layout, turbine and site."""
    path = os.path.join(WAVES_LIBRARY, params["thesis_settings"]["base_library"], params["floris"]["config"])
    cfg = _load_yaml(path)
    turbines = layout[layout["type"] == "turbine"]
    cfg["name"] = f"thesis {turbine_name}"
    cfg["farm"]["layout_x"] = turbines["floris_x"].astype(float).tolist()
    cfg["farm"]["layout_y"] = turbines["floris_y"].astype(float).tolist()
    cfg["farm"]["turbine_type"] = [turbine_name] * len(turbines)
    cfg["flow_field"].update({
        "air_density": site.air_density,
        "wind_shear": site.shear_exponent,
        "reference_wind_height": -1,               # hub height
        "turbulence_intensities": [params["floris"]["turbulence_intensity"]],
        "wind_directions": [270.0],                # replaced by the weather in the wind rose run
        "wind_speeds": [8.0],
    })
    return cfg


def wind_direction(weather, params):
    """
    Wind direction (deg) per hour: the weather column, or - PLACEHOLDER while the
    weather file has no direction - 'uniform': 0, 10, ..., 350 deg in turn, hour by hour.
    """
    wd = params["wind_direction"]
    if wd["column"]:
        return weather[wd["column"]]
    if wd["placeholder"] == "uniform":
        return pd.Series((np.arange(len(weather)) % 36) * 10.0, index=weather.index)
    raise ValueError("waves_parameters.yaml > wind_direction: give a column or placeholder: uniform")


# =============================================================================
# 2. WAVES library of one size
# =============================================================================

def build_library(P_MW, turbine, inputs, params, wombat_params, raw_weather, cf_inputs, unit_costs):
    """
    WAVES library of one size in generated/<P>MW/: the thesis WOMBAT library
    (09_Wombat/thesis) plus the FLORIS turbine, the FLORIS positions in the layout
    and one weather file with the WOMBAT (hub height), ORBIT and FLORIS columns.

    Returns:
        tuple: (library path, WOMBAT config, info, ORBIT config dict, FLORIS config dict)
    """
    lib = os.path.join(GENERATED_DIR, f"{P_MW:g}MW")
    with contextlib.redirect_stdout(io.StringIO()):
        lib, config, info = rw.build_library(P_MW, turbine, inputs, wombat_params, raw_weather, cf_inputs,
                                             unit_costs, lib=lib, cable_prefix=WOMBAT_CABLE_PREFIX)
    site = cfp.load_site()

    # Layout: FLORIS positions (m) = the turbine positions of the WOMBAT layout (from ORBIT)
    layout_path = os.path.join(lib, "project/plant", config["layout"])
    layout = pd.read_csv(layout_path)
    is_turbine = layout["type"] == "turbine"
    layout["floris_x"] = layout["longitude"].where(is_turbine)
    layout["floris_y"] = layout["latitude"].where(is_turbine)
    layout.to_csv(layout_path, index=False)

    # Weather: WOMBAT columns (windspeed at hub height, waveheight) + ORBIT + FLORIS columns
    weather_path = os.path.join(lib, "weather", config["weather"])
    weather = pd.read_csv(weather_path)
    raw = raw_weather.set_index(raw_weather["datetime"].dt.strftime("%Y-%m-%d %H:%M:%S"))
    for col in ("windspeed_10m", "windspeed_100m"):
        weather[col] = weather["datetime"].map(raw[col])
    weather[WIND_DIRECTION_COLUMN] = wind_direction(weather, params).to_numpy()
    weather.to_csv(weather_path, index=False)

    # FLORIS turbine (turbines/ is FLORIS's turbine library in WAVES)
    ft = floris_turbine(P_MW, turbine["SIZE"], cf_inputs, params)
    _dump_yaml(ft, os.path.join(lib, "turbines", f"{ft['turbine_type']}.yaml"))
    floris_cfg = floris_config(layout, ft["turbine_type"], params, site)

    # ORBIT: the thesis config (08_Orbit/thesis); vessels / cables found in ORBIT's own library
    with contextlib.redirect_stdout(io.StringIO()):
        orbit_cfg = ro.build_config(ro.load_thesis_inputs(turbine, inputs))
    return lib, config, info, orbit_cfg, floris_cfg


# =============================================================================
# 3. Run
# =============================================================================

def run_seed(lib, config, orbit_cfg, floris_cfg, params, seed):
    """One WAVES run (WOMBAT random seed `seed`): energy, losses and availability."""
    config = {**config, "random_seed": seed}
    _dump_yaml(config, os.path.join(lib, "project/config", "config.yaml"))
    p = params["project"]
    with contextlib.redirect_stdout(io.StringIO()), warnings.catch_warnings():
        warnings.simplefilter("ignore")
        project = Project(
            library_path=lib,
            turbine_type=p["turbine_type"],
            weather_profile=config["weather"],
            orbit_config=dict(orbit_cfg),
            wombat_config="config.yaml",
            floris_config=floris_cfg,
            orbit_weather_cols=["windspeed_100m", "windspeed_10m", "waveheight"],
            floris_windspeed="windspeed",
            floris_wind_direction=WIND_DIRECTION_COLUMN,
            connect_floris_to_layout=True,
            connect_orbit_array_design=False,      # cable lengths already from ORBIT (orbit_layout_<P>MW.csv)
            environmental_loss_ratio=p["environmental_loss_ratio"],
            fixed_charge_rate=p["fixed_charge_rate"],
        )
        project.run(full_wind_rose=p["full_wind_rose"])
        losses = project.loss_ratio(breakdown=True)["Loss Ratio (%)"] / 100.0
        out = {
            "energy_potential_kwh":  float(project.energy_potential(units="kw")),
            "energy_production_kwh": float(project.energy_production(units="kw")),
            "loss_environmental":    float(losses["Environmental Losses"]),
            "loss_availability":     float(losses["Availability Losses"]),
            "loss_wake":             float(losses["Wake Losses"]),
            "loss_technical":        float(losses["Technical Losses"]),
            "loss_electrical":       float(losses["Electrical Losses"]),
            "loss_total":            float(losses["Total Losses"]),
            "availability_time":     float(project.availability("time")),
            "operations_years":      float(project.operations_years),
        }
    return out


def run_size(lib, config, orbit_cfg, floris_cfg, params, n_seeds):
    """n_seeds WAVES runs of one size; means and min / max of the energy."""
    runs = []
    for seed in range(1, n_seeds + 1):
        t0 = time.time()
        r = run_seed(lib, config, orbit_cfg, floris_cfg, params, seed)
        runs.append(r)
        print(f"     seed {seed}: energy {r['energy_production_kwh'] / 1e9:,.2f} TWh, wake loss "
              f"{r['loss_wake']:.1%}, availability loss {r['loss_availability']:.1%}, {time.time() - t0:,.0f} s")
    runs = pd.DataFrame(runs)
    return runs.mean().to_dict(), {"min": float(runs["energy_production_kwh"].min()),
                                   "max": float(runs["energy_production_kwh"].max())}


# =============================================================================
# 4. Export
# =============================================================================

def _clean(x):
    if isinstance(x, dict):
        return {str(k): _clean(v) for k, v in x.items()}
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (float, np.floating)):
        return round(float(x), 6)
    return x


HEADER = """# =============================================================================
# export_from_waves.yaml — AUTO-GENERATED by 10_Waves/thesis/run_waves.py ({date})
# Do not edit. Re-run: python 10_Waves/thesis/run_waves.py
# =============================================================================
# One block per turbine size, means over the random seeds. Energy in kWh over the
# simulated lifetime, whole farm. Net energy = potential (FLORIS, no wakes) x
# (1 - environmental) x (1 - availability) x (1 - wake) x (1 - technical) x (1 - electrical).
# Wind direction: see GENERAL > wind_direction (PLACEHOLDER while the weather has none).
# =============================================================================
"""
SEPARATOR = "# " + "=" * 73


def collect_results(P_MW, turbine, info, mean, spread, params, farm_MW):
    """Everything exported to export_from_waves.yaml for one size."""
    wd = params["wind_direction"]
    years = mean["operations_years"]
    return _clean({
        "GENERAL": {
            "P_MW":                P_MW,
            "upscaled_turbine_id": up.turbine_fingerprint(turbine),
            "n_turbines":          info["n_turbines"],
            "farm_MW":             farm_MW,
            "n_seeds":             params["thesis_settings"]["n_seeds"],
            "operations_years":    years,
            "wind_direction":      wd["column"] or f"PLACEHOLDER: {wd['placeholder']}",
            "thrust_curve":        f"PLACEHOLDER: FLORIS {params['floris']['thrust_curve_turbine']}",
        },
        "ENERGY_KWH": {
            "potential":             mean["energy_potential_kwh"],
            "net":                   mean["energy_production_kwh"],
            "net_min_over_seeds":    spread["min"],
            "net_max_over_seeds":    spread["max"],
        },
        "LOSSES": {k[5:]: mean[k] for k in mean if k.startswith("loss_")},
        "CAPACITY_FACTOR": {
            "gross": mean["energy_potential_kwh"] / (farm_MW * KW_PER_MW * HOURS_PER_YEAR * years),
            "net":   mean["energy_production_kwh"] / (farm_MW * KW_PER_MW * HOURS_PER_YEAR * years),
        },
        "AVAILABILITY_TIME": mean["availability_time"],
    })


def export_results(results_by_power, path=EXPORT_FILE):
    big = "# " + "#" * 73
    with open(path, "w", encoding="utf-8") as f:
        f.write(HEADER.format(date=datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        for P, results in results_by_power.items():
            f.write(f"\n\n{big}\n# {power_key(P)} TURBINE\n{big}\n{power_key(P)}:\n")
            for k, block in results.items():
                f.write(f"\n  {SEPARATOR}\n  # {k}\n  {SEPARATOR}\n")
                text = yaml.safe_dump({k: block}, sort_keys=False, allow_unicode=True, width=120)
                f.write("".join("  " + line for line in text.splitlines(keepends=True)))


# =============================================================================
# Run
# =============================================================================

def main():
    parser = argparse.ArgumentParser(description="Run WAVES for every upscaled turbine")
    parser.add_argument("--seeds", type=int, help="number of random seeds (default: waves_parameters.yaml)")
    args = parser.parse_args()

    params = _load_yaml(PARAMETERS_FILE)
    if args.seeds:
        params["thesis_settings"]["n_seeds"] = args.seeds
    n_seeds = params["thesis_settings"]["n_seeds"]
    wombat_params = rw._load_yaml(rw.PARAMETERS_FILE)
    inputs = up.load_turbine_inputs()
    turbines = up.load_upscaled_turbines()
    cf_inputs = cfp.load_cf_inputs()
    unit_costs = rw.costs_mod.load_unit_costs()
    raw_weather = pd.read_csv(os.path.join(rw.THESIS_DIR, wombat_params["thesis_settings"]["weather_file"]),
                              parse_dates=["datetime"])

    results_by_power = {}
    for P_MW, turbine in turbines.items():
        lib, config, info, orbit_cfg, floris_cfg = build_library(
            P_MW, turbine, inputs, params, wombat_params, raw_weather, cf_inputs, unit_costs)
        farm_MW = info["n_turbines"] * P_MW
        print(f"[..] Running WAVES: {info['n_turbines']} x {P_MW:g} MW, {n_seeds} seed(s), "
              f"wind direction: {params['wind_direction']['column'] or 'PLACEHOLDER ' + params['wind_direction']['placeholder']}")
        mean, spread = run_size(lib, config, orbit_cfg, floris_cfg, params, n_seeds)
        results_by_power[P_MW] = collect_results(P_MW, turbine, info, mean, spread, params, farm_MW)
        cf = results_by_power[P_MW]["CAPACITY_FACTOR"]
        print(f"     Mean: net energy {mean['energy_production_kwh'] / 1e9:,.2f} TWh, "
              f"CF gross {cf['gross']:.1%} / net {cf['net']:.1%}, total losses {mean['loss_total']:.1%}")

    export_results(results_by_power)
    print(f"[OK] Exported {', '.join(power_key(P) for P in results_by_power)} to {os.path.relpath(EXPORT_FILE, ROOT)}")


if __name__ == "__main__":
    main()
