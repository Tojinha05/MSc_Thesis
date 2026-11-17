# =============================================================================
# run_validation.py — Upscaled masses vs real reference turbine masses
# =============================================================================
# 1. Read the upscaled masses: 02_upscaling/technical_output_<P>MW.py
#    (written by run_upscaled_parameters.py)
# 2. Read the real masses: 02_upscaling/upscaling_parameters.yaml > REAL_RESULTS
# 3. For every reference turbine whose rated power was upscaled, print the
#    rotor diameter and the mass of every component, upscaled vs real
#
# Run: python 05_run_model/run_validation.py  (after run_upscaled_parameters.py, or run_all.py)
# =============================================================================

import importlib
import os
import sys

import pandas as pd

# Repo root: to load 02_upscaling and 04_economic (folder names start with a digit)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
up    = importlib.import_module("02_upscaling")
costs = importlib.import_module("04_economic.costs")

KG_PER_T = 1000.0


def comparison_table(tech, reference, inputs):
    """
    Component masses, upscaled vs real, for one reference turbine (t per turbine).
    Group subtotals and the total only count components with a real mass.

    Args:
        tech (dict): exported technical output of the same rated power
        reference (dict): one entry of REAL_RESULTS
        inputs (dict): up.load_turbine_inputs() (for the mass law of each component)

    Returns:
        DataFrame: index = component / subtotal; columns upscaled (t), real (t),
                   difference (t), difference (%), mass law
    """
    upscaled = tech["COMPONENT_MASSES_KG"]
    has_law = {c["name"]: c["law"] is not None for c in up.component_list(inputs)}

    rows = []
    for group, components in reference["components"].items():
        group_rows = []
        for comp, real in components.items():
            row = {
                "component":   comp,
                "upscaled_kg": upscaled[comp],
                "real_kg":     real,
                "law":         "scaled" if has_law.get(comp) else "not upscaled (baseline)",
            }
            group_rows.append(row)
        compared = [r for r in group_rows if r["real_kg"] is not None]
        rows += group_rows
        rows.append({"component": f"Subtotal {group}",
                     "upscaled_kg": sum(r["upscaled_kg"] for r in compared),
                     "real_kg": sum(r["real_kg"] for r in compared), "law": ""})
    compared = [r for r in rows if r["real_kg"] is not None and not r["component"].startswith("Subtotal")]
    rows.append({"component": "Total turbine",
                 "upscaled_kg": sum(r["upscaled_kg"] for r in compared),
                 "real_kg": sum(r["real_kg"] for r in compared), "law": ""})

    df = pd.DataFrame(rows).set_index("component")
    df["real_kg"] = pd.to_numeric(df["real_kg"])
    out = pd.DataFrame({
        "Upscaled (t)":   df["upscaled_kg"] / KG_PER_T,
        "Real (t)":       df["real_kg"] / KG_PER_T,
        "Difference (t)": (df["upscaled_kg"] - df["real_kg"]) / KG_PER_T,
        # no percentage against a real mass of 0 (e.g. no flange in the reference turbine)
        "Difference (%)": (df["upscaled_kg"] / df["real_kg"].where(df["real_kg"] != 0) - 1) * 100,
        "Mass law":       df["law"],
    })
    out.index.name = None
    return out


def main():
    inputs = up.load_turbine_inputs()
    techs = costs.load_technical_outputs()
    references = inputs.get("REAL_RESULTS", {})
    print("[OK] Read upscaled masses for " + ", ".join(f"{P:g} MW" for P in techs))

    pd.set_option("display.width", 200)
    for name, ref in references.items():
        P = float(ref["rated_power_MW"])
        if P not in techs:
            print(f"\n[SKIPPED] {name}: {P:g} MW is not in SCALING.target_power_MW")
            continue
        tech = techs[P]

        print(f"\n{'=' * 80}\n{name} ({P:g} MW): upscaled vs real\n{'=' * 80}")
        D_up, D_real = tech["ROTOR_DIAMETER_M"], ref["rotor_diameter_m"]
        print(f"Rotor diameter: upscaled {D_up:.1f} m, real {D_real:g} m "
              f"({(D_up / D_real - 1) * 100:+.1f} %)\n")

        table = comparison_table(tech, ref, inputs)
        print(table.to_string(float_format=lambda v: f"{v:,.1f}", na_rep="n/a"))

        missing = [c for comps in ref["components"].values() for c, kg in comps.items() if kg is None]
        if missing:
            print(f"\nNo real mass (left out of subtotals and total): {', '.join(missing)}")


if __name__ == "__main__":
    main()
