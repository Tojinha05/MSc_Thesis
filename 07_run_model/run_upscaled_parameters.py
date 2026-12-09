# =============================================================================
# run_upscaled_parameters.py — Assemble the inputs of the LCA and the costs
# =============================================================================
# For every upscaled turbine, combine
#   - 03_intermediate_results/upscaled_turbines.yaml   (run_upscaling.py)
#   - 03_intermediate_results/export_from_orbit.yaml      (04_BOS (Waves)/thesis/run_waves.py, same power)
#   - 01_inputs/other_inputs.yaml           (farm, installation vessel fuel rates)
#   - 03_intermediate_results/export_from_wombat.yaml, export_from_waves.yaml (O&M, energy)
# with 03_intermediate_results/upscaled_parameters.py
# into 03_intermediate_results/technical_output_<P>MW.py (read by the LCA and the costs).
#
# Run from 07_run_model/run_model.ipynb (part 2), or alone:
#   python 07_run_model/run_upscaled_parameters.py  (after run_upscaling.py and run_waves.py)
# =============================================================================

import importlib
import os
import sys

# Repo root: to load 02_upscaling (folder name starts with a digit)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
up = importlib.import_module("02_upscaling")
params = importlib.import_module("03_intermediate_results.upscaled_parameters")


def main():
    inputs = up.load_turbine_inputs()
    for path in params.write_exports(inputs):
        print(f"[OK] Exported {os.path.relpath(path, ROOT)}")


if __name__ == "__main__":
    main()
