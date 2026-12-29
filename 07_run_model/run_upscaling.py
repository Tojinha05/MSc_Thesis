# =============================================================================
# run_upscaling.py — Upscale the turbine and save the upscaled turbines
# =============================================================================
# 1. Upscale the baseline turbine to UPSCALE_TO_MW (02_upscaling/upscaling_parameters.yaml)
# 2. Save the turbine chosen by TURBINE_SOURCE (upscaled, or the stored reference
#    turbine) of every target power to 03_intermediate_results/upscaled_turbines.yaml
#    (read by 04_BOS (Waves)/thesis/run_waves.py and run_upscaled_parameters.py)
# 3. Print the size variables, component masses and mass balance
#
# Run from 07_run_model/run_model.ipynb (part 2), or alone (first step):
#   python 07_run_model/run_upscaling.py
# =============================================================================

import importlib
import os
import sys

import pandas as pd

# Repo root: to load 02_upscaling (folder name starts with a digit)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
up = importlib.import_module("02_upscaling")


def main():
    inputs = up.load_turbine_inputs()
    comp_df = up.run_upscaling(inputs)
    inv_df  = up.turbine_inventory(comp_df, inputs)

    path = up.write_upscaled_turbines(inputs, comp_df, inv_df)
    print(f"[OK] Saved {os.path.relpath(path, ROOT)} (turbine source: {up.turbine_source(inputs)})")
    # ADDED 2026-12-29 (user): constant farm size, sizes = farm / N
    for w in up.farm_capacity_check(inputs):
        print(f"[WARNING] {w}")

    pd.set_option("display.width", 200)
    print("\nSize variables:")
    cols = ["P_MW", "D_m", "hub_height_m", "rated_wind_speed_m_s", "rpm", "torque_kNm"]
    print(up.size_table(inputs)[cols].round(2).to_string(index=False))
    print("\nComponent masses of the upscaled turbines (kg per turbine):")
    print(up.component_mass_table(comp_df).to_string(float_format=lambda v: f"{v:,.0f}"))
    print("\nMass balance (materials vs components):")
    print(up.mass_balance(comp_df, inv_df).round(1).to_string(index=False))


if __name__ == "__main__":
    main()
