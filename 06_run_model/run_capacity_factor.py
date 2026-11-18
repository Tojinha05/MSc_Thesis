# =============================================================================
# run_capacity_factor.py — Capacity factor and energy yield per turbine size
# =============================================================================
# For every turbine in 03_intermediate_results/upscaled_turbines.yaml (run_upscaling.py):
# net farm CF from 01_inputs/capacity_factor (inputs: capacity_factor_inputs.yaml),
# whole number of turbines and farm energy. The same CF is used by
# run_upscaled_parameters.py; this script only shows and saves it:
#   07_outputs/capacity_factor_results.csv   (all values)
#   07_outputs/fig_capacity_factor_table.png
#   07_outputs/fig_power_curves.png
#
# Run: python 06_run_model/run_capacity_factor.py
# =============================================================================

import importlib
import os
import sys

import pandas as pd

# Repo root: to load 02_upscaling (folder name starts with a digit)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
up = importlib.import_module("02_upscaling")
cfp = up.upscaling.capacity_factor_package()
plots = importlib.import_module("capacity_factor.plots")
table_mod = importlib.import_module("capacity_factor.results_table")

OUTPUT_DIR = os.path.join(ROOT, "07_outputs")


def main():
    inputs = up.load_turbine_inputs()
    turbines = up.load_upscaled_turbines()
    cf_inputs = cfp.load_cf_inputs()

    rows = []
    for P, t in turbines.items():
        r = cfp.capacity_factor(t["SIZE"], cf_inputs)
        r["n_turbines"] = up.n_turbines(P, inputs)
        r["farm_capacity_MW"] = up.farm_capacity_MW(P, inputs)
        r["aep_net_farm_GWh"] = r["farm_capacity_MW"] * r["cf_farm_net"] * cf_inputs.numerics.hours_per_year / 1000.0
        rows.append(r)
    df = pd.DataFrame(rows)

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    csv_path = os.path.join(OUTPUT_DIR, "capacity_factor_results.csv")
    df.to_csv(csv_path, index=False)
    table = table_mod.summary_table(df)
    table_png = table_mod.save_summary_png(table, OUTPUT_DIR, "fig_capacity_factor_table.png")
    curves = [cfp.turbine_from_size(t["SIZE"], cf_inputs) for t in turbines.values()]
    curves_png = plots.plot_power_curves(curves, cf_inputs.site, OUTPUT_DIR, "fig_power_curves.png")

    table_mod.print_summary(table)
    for path in (csv_path, table_png, curves_png):
        print(f"[OK] Saved {os.path.relpath(path, ROOT)}")


if __name__ == "__main__":
    main()
