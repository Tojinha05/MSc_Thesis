# =============================================================================
# run_upscaling.py — Upscale the turbine and export the masses
# =============================================================================
# 1. Upscale the baseline turbine to SCALING.target_power_MW (02_upscaling)
# 2. Write technical_output_<P>MW.py for every target power to
#    03_environmental/inputs/ (read by run_emissions.py and run_costs.py)
# 3. Print the size variables, component masses and mass balance
#
# Run: python 05_run_model/run_upscaling.py  (after 07_Orbit/thesis/run_orbit.py; then
#      run_emissions.py / run_costs.py) - or everything with run_all.py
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

    for path in up.write_exports(inputs, comp_df, inv_df):
        print(f"[OK] Exported {os.path.relpath(path, ROOT)}")

    pd.set_option("display.width", 200)
    print("\nSize variables:")
    print(up.size_table(inputs)[["P_MW", "D_m", "rpm", "torque_kNm"]].round(2).to_string(index=False))
    print("\nComponent masses (kg per turbine):")
    print(up.component_mass_table(comp_df).to_string(float_format=lambda v: f"{v:,.0f}"))
    print("\nMass balance (materials vs components):")
    print(up.mass_balance(comp_df, inv_df).round(1).to_string(index=False))


if __name__ == "__main__":
    main()
