# =============================================================================
# run_all.py — Run the whole model in the right order
# =============================================================================
# 1. run_upscaling.py               turbine upscaling -> 03_intermediate_results/upscaled_turbines.yaml
# 2. (not used since 2026-12-05: run_capacity_factor.py, INNWIND capacity factor; energy from WAVES)
# 3. 08_Orbit/thesis/run_orbit.py   ORBIT for every upscaled turbine (baseline and upscaled)
#                                   -> 03_intermediate_results/export_from_orbit.yaml
#                                   (skipped with --skip-orbit: reuse the last ORBIT results)
# 3b. 09_Wombat/thesis/run_wombat.py WOMBAT (O&M) for every upscaled turbine
#                                   -> 03_intermediate_results/export_from_wombat.yaml
#                                   (skipped with --skip-wombat: reuse the last WOMBAT results; slow)
# 3c. 10_Waves/thesis/run_waves.py   WAVES (ORBIT + WOMBAT + FLORIS): energy with wakes and losses
#                                   -> 03_intermediate_results/export_from_waves.yaml
#                                   (skipped with --skip-waves: reuse the last WAVES results; slow)
# 4. run_upscaled_parameters.py     turbines + CF + ORBIT + farm inputs -> technical_output_<P>MW.py
# 5. run_emissions.py               GWP100 per life stage, part and component
# 6. run_costs.py                   turbine costs
#
# Every step runs as its own script (same output as running it alone) and the
# run stops at the first step that fails.
#
# Run: python 06_run_model/run_all.py [--skip-orbit] [--skip-wombat] [--skip-waves]
# =============================================================================

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

STEPS = [
    ("Upscaling",           os.path.join("06_run_model", "run_upscaling.py")),
    # NOT USED since 2026-12-05: energy from WAVES (FLORIS) instead of the INNWIND capacity factor
    # ("Capacity factor",     os.path.join("06_run_model", "run_capacity_factor.py")),
    ("ORBIT",               os.path.join("08_Orbit", "thesis", "run_orbit.py")),
    ("WOMBAT",              os.path.join("09_Wombat", "thesis", "run_wombat.py")),
    ("WAVES",               os.path.join("10_Waves", "thesis", "run_waves.py")),
    ("Upscaled parameters", os.path.join("06_run_model", "run_upscaled_parameters.py")),
    ("Emissions",           os.path.join("06_run_model", "run_emissions.py")),
    ("Costs",               os.path.join("06_run_model", "run_costs.py")),
]


def main():
    skip = {name: f"--skip-{name.lower()}" in sys.argv[1:] for name in ("ORBIT", "WOMBAT", "WAVES")}
    for name, script in STEPS:
        if skip.get(name):
            print(f"\n##### {name}: skipped (--skip-{name.lower()}), using "
                  f"03_intermediate_results/export_from_{name.lower()}.yaml")
            continue
        print(f"\n##### {name}: python {script}", flush=True)
        result = subprocess.run([sys.executable, script], cwd=ROOT)
        if result.returncode != 0:
            sys.exit(f"[ERROR] {name} step failed ({script}); later steps not run.")
    print("\n[OK] Whole model run.")


if __name__ == "__main__":
    main()
