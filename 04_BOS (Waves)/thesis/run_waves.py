# =============================================================================
# run_waves.py — Run WAVES (ORBIT + WOMBAT + FLORIS) once for the thesis wind farm
# =============================================================================
# The only tool run of the model (since 2026-12-09): ORBIT and WOMBAT run inside WAVES.
# Per turbine size:
# 0. Timeline (01_inputs/capacity_factor/inputs.py > project_period): operation years counted
#    back from the end of the weather file (raw ERA5 files, 01_inputs/other_inputs.yaml > SITE);
#    installation dates from ORBIT in the representative year 2020 (orbit_setup.schedule_installation,
#    CHANGED 2026-12-22; was: ending before operation starts)
# 1. ORBIT design phases only (orbit_setup.run_design): array layout -> orbit_layout_<P>MW.csv,
#    export cable length (WOMBAT needs both before WAVES starts)
#    ADDED 2026-12-25 (L1): thesis farm layout first (layout_setup.py, orbit_parameters.yaml >
#    thesis_layout) -> 03_intermediate_results/farm_layout_<P>MW.csv: positions (FLORIS) and array
#    cable strings (sweep); ORBIT's custom layout designs the cables (orbit_layout_<P>MW.csv, WOMBAT).
# 2. Build one WAVES library in thesis/generated/waves/<P>MW/:
#      ORBIT config   <- orbit_setup.py  (build_config; orbit_parameters.yaml)
#      WOMBAT library <- wombat_setup.py (build_library; wombat_parameters.yaml)
#      FLORIS inputs  <- floris_setup.py (build; floris_parameters.yaml): turbine, positions,
#                        wind direction (100 m, ERA5)
#      ORBIT weather columns (10 m and 100 m wind) and wind direction <- here
# 3. Run WAVES n_seeds times (WOMBAT random seeds 1..n); ORBIT and FLORIS have no
#    randomness: ORBIT runs only in seed 1, FLORIS results taken from seed 1
# 4. Export to 03_intermediate_results/:
#      export_from_orbit.yaml   ORBIT (seed 1): substructure, cables, installation, CAPEX
#      export_from_wombat.yaml  WOMBAT (mean over seeds): OPEX, vessel hours, replacements,
#                               replaced array cables (ADDED 2026-12-14, R13)
#      export_from_floris.yaml  FLORIS (seed 1): energy without / with wakes, wake losses
#      export_from_waves.yaml   WAVES (mean over seeds): net energy (the model's energy) with
#                               wake, availability, environmental, technical and electrical losses
#
# The WAVES, ORBIT and WOMBAT code (04_BOS (Waves)/WAVES, ORBIT, WOMBAT) is not modified.
# ADDED 2026-12-14 (vessel update): vessel per size (orbit_parameters.yaml > thesis_vessels_by_size),
# [WARNING] lines when a vessel cannot do its jobs in theory (orbit_setup.vessel_checks), WOMBAT heavy
# lift vessel matched to the WTIV of the size (wombat_parameters.yaml > hlv_matches_orbit_wtiv).
#
# Run: python "04_BOS (Waves)/thesis/run_waves.py" [--seeds N]   (after 07_run_model/run_upscaling.py)
# =============================================================================

import sys
sys.dont_write_bytecode = True   # no __pycache__ files inside the original WAVES / ORBIT / WOMBAT folders

import argparse
import contextlib
import copy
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

THESIS_DIR = os.path.dirname(os.path.abspath(__file__))          # 04_BOS (Waves)/thesis
TOOLS_DIR  = os.path.dirname(THESIS_DIR)                          # 04_BOS (Waves) (WAVES, ORBIT, WOMBAT, FLORIS)
ROOT       = os.path.dirname(TOOLS_DIR)                           # thesis-model

PARAMETERS_FILE = os.path.join(THESIS_DIR, "waves_parameters.yaml")
GENERATED_DIR   = os.path.join(THESIS_DIR, "generated", "waves")  # one WAVES library per size (not in git)
EXPORT_FILE     = os.path.join(ROOT, "03_intermediate_results", "export_from_waves.yaml")

# The ORBIT, WOMBAT and FLORIS parts of the run (same folder)
sys.path.insert(0, THESIS_DIR)
with contextlib.redirect_stdout(io.StringIO()):
    import orbit_setup as ro
import wombat_setup as rw
import floris_setup as fs
import layout_setup as ls
from waves import Project

up, cfp = rw.up, rw.cfp
KW_PER_MW = 1000.0
# ACCEPTED 2026-12-09 (F5): 8,760 h per year, leap days ignored (CAPACITY_FACTOR ~0.07 % too high,
# energy in kWh not affected); same note in floris_setup.py
HOURS_PER_YEAR = 8760.0
# WOMBAT array cable files get this prefix: ORBIT reads cable files of the same name (XLPE_...)
WOMBAT_CABLE_PREFIX = "wombat_"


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
# 1. WAVES library of one size
# =============================================================================

def build_library(P_MW, turbine, inputs, floris_params, wombat_params, raw_weather, cf_inputs, unit_costs,
                  orbit_cfg, layout=None):
    """
    WAVES library of one size in generated/waves/<P>MW/: ORBIT design first (layout and
    export cable for WOMBAT), the thesis WOMBAT library (wombat_setup.py), the FLORIS
    inputs (floris_setup.py) and one weather file with the WOMBAT (hub height), ORBIT
    and FLORIS columns.

    layout: ADDED 2026-12-25 (L1): thesis layout (layout_setup.build) for the FLORIS positions;
    None = ORBIT grid positions. The array cables come from ORBIT (grid or, with the thesis
    strings, custom layout: orbit_setup.build_config).

    Returns:
        tuple: (library path, WOMBAT config, info, FLORIS config dict)
    """
    lib = os.path.join(GENERATED_DIR, f"{P_MW:g}MW")
    with contextlib.redirect_stdout(io.StringIO()):
        design = ro.run_design(orbit_cfg)
        ro.save_layout(design, P_MW)
        lib, config, info = rw.build_library(P_MW, turbine, inputs, wombat_params, raw_weather, cf_inputs,
                                             unit_costs, ro.design_for_wombat(design, orbit_cfg),
                                             lib=lib, cable_prefix=WOMBAT_CABLE_PREFIX)
    # Weather: ORBIT columns (wind at 10 m and 100 m) and wind direction (FLORIS); WOMBAT and
    # FLORIS use the hub-height wind speed column
    weather_path = os.path.join(lib, "weather", config["weather"])
    weather = pd.read_csv(weather_path)
    raw = raw_weather.set_index(raw_weather["datetime"].dt.strftime("%Y-%m-%d %H:%M:%S"))
    for col in ("windspeed_10m", "windspeed_100m", "wind_direction_100m"):
        weather[col] = weather["datetime"].map(raw[col])
    weather.to_csv(weather_path, index=False)

    positions = ls.floris_positions(layout) if layout is not None else None
    floris_cfg = fs.build(P_MW, turbine, lib, config, cf_inputs, floris_params, positions)
    return lib, config, info, floris_cfg


# =============================================================================
# 2. Run
# =============================================================================

def run_seed(lib, config, orbit_cfg, floris_cfg, params, seed, run_orbit, replacements, array_cables=None):
    """
    One WAVES run (WOMBAT random seed `seed`): ORBIT (if run_orbit; it has no randomness,
    so only in seed 1), WOMBAT, FLORIS.

    Returns:
        tuple: (WAVES energy and losses, WOMBAT seed results, FLORIS results,
                ORBIT ProjectManager or None)
    """
    config = {**config, "random_seed": seed}
    _dump_yaml(config, os.path.join(lib, "project/config", "config.yaml"))
    p = params["project"]
    with contextlib.redirect_stdout(io.StringIO()), warnings.catch_warnings():
        warnings.simplefilter("ignore")
        project = Project(
            library_path=lib,
            turbine_type=p["turbine_type"],
            weather_profile=config["weather"],
            orbit_config=copy.deepcopy(orbit_cfg),
            wombat_config="config.yaml",
            floris_config=floris_cfg,
            orbit_weather_cols=ro.ORBIT_WEATHER_COLUMNS,
            floris_windspeed="windspeed",
            floris_wind_direction=fs.WIND_DIRECTION_COLUMN,
            connect_floris_to_layout=True,
            connect_orbit_array_design=False,      # cable lengths already from ORBIT (orbit_layout_<P>MW.csv)
            environmental_loss_ratio=p["environmental_loss_ratio"],
            fixed_charge_rate=params["fixed_charge_rate"],   # = 06_economic/unit_costs.yaml (main())
        )
        # Same as project.run(), step by step: WOMBAT without log files (results kept in memory)
        t = [time.time()]
        if run_orbit:
            project.orbit.run()
        t.append(time.time())
        project.wombat.run(delete_logs=True, save_metrics_inputs=False)
        t.append(time.time())
        project.run(skip=["orbit", "wombat"], full_wind_rose=p["full_wind_rose"])
        t.append(time.time())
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
            "time_orbit_s":          t[1] - t[0],
            "time_wombat_s":         t[2] - t[1],
            "time_floris_s":         t[3] - t[2],
        }
        wombat_out = rw.seed_results(project.wombat.metrics, replacements, array_cables)   # array_cables: ADDED 2026-12-14 (R13)
        floris_out = fs.seed_results(project)
    return out, wombat_out, floris_out, (project.orbit if run_orbit else None)


def run_size(lib, config, orbit_cfg, floris_cfg, params, n_seeds, replacements, array_cables=None):
    """
    n_seeds WAVES runs of one size.

    Returns:
        tuple: (WAVES means, energy min / max, list of WOMBAT seed results,
                FLORIS results of seed 1, ORBIT ProjectManager of seed 1)
    """
    runs, wombat_seeds, floris_out, orbit_project = [], [], None, None
    for seed in range(1, n_seeds + 1):
        t0 = time.time()
        r, w, f, pm = run_seed(lib, config, orbit_cfg, floris_cfg, params, seed, seed == 1, replacements,
                               array_cables)
        runs.append(r)
        wombat_seeds.append(w)
        floris_out = floris_out or f
        orbit_project = orbit_project or pm
        print(f"     seed {seed}: energy {r['energy_production_kwh'] / 1e9:,.2f} TWh, wake loss "
              f"{r['loss_wake']:.1%}, availability loss {r['loss_availability']:.1%}, {time.time() - t0:,.0f} s "
              f"(ORBIT {r['time_orbit_s']:,.0f} s, WOMBAT {r['time_wombat_s']:,.0f} s, FLORIS {r['time_floris_s']:,.0f} s)")
    runs = pd.DataFrame(runs)
    return (runs.mean().to_dict(), {"min": float(runs["energy_production_kwh"].min()),
                                    "max": float(runs["energy_production_kwh"].max())},
            wombat_seeds, floris_out, orbit_project)


# =============================================================================
# 3. Export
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
# export_from_waves.yaml — AUTO-GENERATED by 04_BOS (Waves)/thesis/run_waves.py ({date})
# Do not edit. Re-run: python "04_BOS (Waves)/thesis/run_waves.py"
# =============================================================================
# One block per turbine size, means over the random seeds. Energy in kWh over the
# simulated lifetime, whole farm. Net energy = potential (FLORIS, no wakes) x
# (1 - environmental) x (1 - availability) x (1 - wake) x (1 - technical) x (1 - electrical).
# Weather: raw ERA5 files (GENERAL > weather); wind direction: GENERAL > wind_direction.
# =============================================================================
"""
SEPARATOR = "# " + "=" * 73


def collect_results(P_MW, turbine, info, mean, spread, params, floris_params, farm_MW, timeline):
    """Everything exported to export_from_waves.yaml for one size."""
    wd = floris_params["wind_direction"]
    years = mean["operations_years"]
    return _clean({
        "GENERAL": {
            "P_MW":                P_MW,
            "upscaled_turbine_id": up.turbine_fingerprint(turbine),
            "n_turbines":          info["n_turbines"],
            "farm_MW":             farm_MW,
            "n_seeds":             params["thesis_settings"]["n_seeds"],
            "weather":             timeline["weather"],
            "installation":        timeline["installation"],
            "operation":           timeline["operation"],
            "decommissioning":     timeline["decommissioning"],
            "operations_years":    years,
            "wind_direction":      wd["column"] or f"PLACEHOLDER: {wd['placeholder']}",
            "power_thrust_curve":  fs.POWER_THRUST_CURVE,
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
    parser = argparse.ArgumentParser(description="Run WAVES (ORBIT + WOMBAT + FLORIS) for every upscaled turbine")
    parser.add_argument("--seeds", type=int, help="number of random seeds (default: waves_parameters.yaml)")
    args = parser.parse_args()

    params = _load_yaml(PARAMETERS_FILE)
    if args.seeds:
        params["thesis_settings"]["n_seeds"] = args.seeds
    n_seeds = params["thesis_settings"]["n_seeds"]
    # Fixed charge rate: one value for the model, in 06_economic/unit_costs.yaml (WAVES LCOE only, not used)
    params["fixed_charge_rate"] = rw.costs_mod.load_unit_costs()["fixed_charge_rate"]
    wombat_params = rw._load_yaml(rw.PARAMETERS_FILE)
    floris_params = fs.load_parameters()
    _, orbit_settings = ro.load_parameters()
    if not orbit_settings["weather"].get("include"):
        raise ValueError("orbit_parameters.yaml > thesis_weather > include must be true (WAVES always uses the weather)")
    inputs = up.load_turbine_inputs()
    turbines = up.load_upscaled_turbines()
    cf_inputs = cfp.load_cf_inputs()
    unit_costs = rw.costs_mod.load_unit_costs()
    raw_weather = cfp.load_weather()          # raw ERA5 wind + waves (stops with a message if incomplete)
    period = cfp.project_period()             # operation years (stops with a message if too short)
    weather_files = ", ".join(inputs["SITE"]["weather_files"].values())
    print(f"[..] Weather: {weather_files}; operation {period['operation_start_year']}-"
          f"{period['operation_end_year']}; installation in the representative year "
          f"{orbit_settings['weather']['installation_year']}, decommissioning = mirror of the installation")

    waves_results, orbit_results, wombat_results, floris_results = {}, {}, {}, {}
    for P_MW, turbine in turbines.items():
        thesis = ro.load_thesis_inputs(turbine, inputs)
        # ADDED 2026-12-25 (L1): thesis farm layout (positions; strings when array_cables > method: thesis)
        # CHANGED 2026-12-29 (L1 items 2 and 3): array cables and water depth passed for the cost of the strings
        layout, layout_info = ls.build(P_MW, thesis["n_turbines"], thesis["rotor_diameter_m"],
                                       orbit_settings["layout"], raw_weather, period,
                                       {n: ro.load_cable(n) for n in orbit_settings["layout"]["array_cables"]["cables"]}
                                       if ls.cables_thesis(orbit_settings["layout"]) else None,
                                       thesis["water_depth_m"])
        if layout_info:
            print(f"     Layout ({layout_info['spacing']}): {layout_info['n_turbines']} turbines = "
                  f"{layout_info['square']} + {layout_info['extra']} extra "
                  f"({layout_info['depth_along_wind']} deep, {layout_info['width_across_wind']} wide), spacing "
                  f"{layout_info['spacing_km']:.3f} km ({layout_info['spacing_D']:.2f} D), dominant wind from "
                  f"{layout_info['wind_from_deg']:.1f} deg ({layout_info['wind_sector_share']:.1%} of hours)")
            if "strings" in layout_info:
                print(f"     Strings (Cazzaro sweep, {layout_info['sweep_tries']} tries, kept: start "
                      f"{layout_info['sweep_start_turbine']} {layout_info['sweep_direction']}): {layout_info['strings']} "
                      f"(last one {layout_info['last_string']} turbines), {layout_info['array_cable_length_km']:.1f} km, "
                      f"{layout_info['array_cable_cost_meur_2025']:.1f} MEUR 2025; cable crossings: {len(layout_info['crossings'])}")
                for c in layout_info["crossings"]:
                    print(f"[WARNING] cable crossing: {c}")
                # ADDED 2026-12-27 (L1 item 11): printed here, ORBIT's set-up below runs without output
                if orbit_settings["layout"]["array_cables"]["lundberg_cost"].get("eur_2003_to_eur_2025") is None:
                    print("[WARNING] orbit_parameters.yaml > thesis_layout > array_cables > lundberg_cost > "
                          "eur_2003_to_eur_2025 is empty (TO FILL): array cable cost kept in 2003 prices")
        with contextlib.redirect_stdout(io.StringIO()):
            orbit_cfg = ro.build_config(thesis, layout, layout_info)
        # CHANGED 2026-12-22: installation dates in the representative year (2020, from 1 June; ORBIT
        # with weather delays). Was: counted back from the start of operation
        orbit_cfg["install_phases"] = ro.schedule_installation(orbit_cfg, orbit_settings["weather"], raw_weather)
        lib, config, info, floris_cfg = build_library(
            P_MW, turbine, inputs, floris_params, wombat_params, raw_weather, cf_inputs, unit_costs, orbit_cfg,
            layout)
        if layout_info and "strings" in layout_info:
            # ADDED 2026-12-25 (L1): ORBIT's cable per section vs the thesis rule (smallest cable that fits)
            ac = orbit_settings["layout"]["array_cables"]
            diff = ls.check_cable_choice(pd.read_csv(ro.LAYOUT_FILE.format(P=P_MW)), P_MW,
                                         {n: ro.load_cable(n) for n in ac["cables"]},
                                         ac["rated_voltage_kV"], ac["power_factor"])
            layout_info["cable_choice_differences"] = diff
            for d in diff:
                print(f"[WARNING] array cable choice differs from the thesis rule: {d}")
        farm_MW = info["n_turbines"] * P_MW
        print(f"[..] Running WAVES: {info['n_turbines']} x {P_MW:g} MW, {n_seeds} seed(s), "
              f"wind direction: {floris_params['wind_direction']['column'] or 'PLACEHOLDER ' + floris_params['wind_direction']['placeholder']}")
        mean, spread, wombat_seeds, floris_out, orbit_project = run_size(
            lib, config, orbit_cfg, floris_cfg, params, n_seeds, info["replacements"],
            info["array_cables"])   # ADDED 2026-12-14 (R13): replaced array cables

        # ORBIT and FLORIS (seed 1) and WOMBAT (mean over seeds) results of the WAVES runs
        orbit_results[P_MW] = ro.collect_results(orbit_project, orbit_cfg, thesis, orbit_settings)
        if layout_info:
            orbit_results[P_MW]["LAYOUT"] = layout_info          # ADDED 2026-12-25 (L1)
        ro.save_layout(orbit_project, P_MW)
        wombat_res = rw.summarize_seeds(wombat_seeds, config)
        wombat_results[P_MW] = rw.collect_results(P_MW, turbine, config, info, wombat_res, wombat_params)
        floris_results[P_MW] = fs.collect_results(P_MW, turbine, info["n_turbines"], floris_out, floris_params, farm_MW)
        inst = orbit_results[P_MW]["INSTALLATION"]
        # Decommissioning (S2, 2026-12-09): mirror of the installation, same duration, starting on
        # 1 January after the last operation year (not simulated; fuel and cost: 05_environmental, 06_economic)
        # (nominal dates: since 2026-12-22 the installation it mirrors has the weather of the representative year)
        decom_start = pd.Timestamp(period["operation_end_year"] + 1, 1, 1)
        decom_end = decom_start + (pd.Timestamp(inst["end"]) - pd.Timestamp(inst["start"]))
        timeline = {
            "weather":         weather_files,
            "installation":    f"{inst['start']} to {inst['end']} (ORBIT, weather delays; representative year)",
            "operation":       f"{period['operation_start_year']}-{period['operation_end_year']}",
            "decommissioning": (f"{decom_start:%Y-%m-%d %H:%M} to {decom_end:%Y-%m-%d %H:%M} "
                                "(mirror of the installation: same duration, fuel and cost)"),
        }
        waves_results[P_MW] = collect_results(P_MW, turbine, info, mean, spread, params, floris_params, farm_MW,
                                              timeline)
        print(f"     Timeline: installation {timeline['installation']}, operation {timeline['operation']}")

        ro.print_summary(orbit_results[P_MW], P_MW)
        ro.print_vessel_warnings(orbit_results[P_MW]["VESSELS"], P_MW)   # ADDED 2026-12-14
        rw.print_summary(wombat_res)
        fs.print_summary(floris_results[P_MW])
        cf = waves_results[P_MW]["CAPACITY_FACTOR"]
        print(f"     WAVES: net energy {mean['energy_production_kwh'] / 1e9:,.2f} TWh, "
              f"CF gross {cf['gross']:.1%} / net {cf['net']:.1%}, total losses {mean['loss_total']:.1%}")

    ro.export_results(orbit_results)
    rw.export_results(wombat_results)
    fs.export_results(floris_results)
    export_results(waves_results)
    sizes = ", ".join(power_key(P) for P in waves_results)
    print(f"[OK] Exported {sizes} to 03_intermediate_results/export_from_orbit.yaml, "
          f"export_from_wombat.yaml, export_from_floris.yaml and export_from_waves.yaml")


if __name__ == "__main__":
    main()
