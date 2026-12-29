# =============================================================================
# run_validation.py — Upscaled masses vs real reference turbine masses
# =============================================================================
# 1. Read the upscaled masses: 03_intermediate_results/technical_output_<P>MW.py
#    (written by run_upscaled_parameters.py)
# 2. Read the real masses: 01_inputs/real_turbine_22MW.yaml (REAL_RESULTS)
# 3. For every reference turbine with a modelled size within 1 % of its rated power (CHANGED
#    2026-12-29: the nearest one, e.g. IEA 22 MW vs the modelled 22.06 MW), print the
#    rotor diameter and the mass of every component and of every validation
#    group (upscaling_parameters.yaml > VALIDATION_GROUPS), upscaled vs real
#
# Run: python 07_run_model/run_validation.py  (after run_upscaled_parameters.py); also used by run_model.ipynb
# =============================================================================

import importlib
import os
import sys

import pandas as pd

# Repo root: to load 02_upscaling and 06_economic (folder names start with a digit)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
up    = importlib.import_module("02_upscaling")
costs = importlib.import_module("06_economic.costs")

KG_PER_T = 1000.0
MATCH_TOLERANCE = 0.01   # ADDED 2026-12-29: reference vs nearest modelled size, at most 1 % apart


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
        # no percentage against a real mass of 0 (e.g. a component missing in the reference turbine)
        "Difference (%)": (df["upscaled_kg"] / df["real_kg"].where(df["real_kg"] != 0) - 1) * 100,
        "Mass law":       df["law"],
    })
    out.index.name = None
    return out


def group_table(tech, reference, inputs):
    """
    Masses per VALIDATION_GROUP (upscaling_parameters.yaml), upscaled vs real
    (t per turbine): the reference reports do not split every part the same way,
    so groups are the like-for-like comparison. A group with a component without
    a real mass is shown as n/a and left out of the total.

    Returns:
        DataFrame: index = group; columns upscaled (t), real (t), difference (t), difference (%)
    Raises:
        ValueError: a component in no group, or a group naming an unknown component
    """
    upscaled = tech["COMPONENT_MASSES_KG"]
    real = {c: kg for comps in reference["components"].values() for c, kg in comps.items()}
    groups = inputs["VALIDATION_GROUPS"]
    grouped = [c for comps in groups.values() for c in comps]
    unknown = sorted(set(grouped) - set(upscaled))
    ungrouped = sorted(set(upscaled) - set(grouped))
    if unknown or ungrouped:
        raise ValueError(f"VALIDATION_GROUPS: unknown component(s) {unknown}, component(s) in no group {ungrouped}")

    rows = {}
    for group, comps in groups.items():
        complete = all(real.get(c) is not None for c in comps)
        rows[group] = (sum(upscaled[c] for c in comps), sum(real[c] for c in comps) if complete else None)
    compared = [v for v in rows.values() if v[1] is not None]
    rows["Total turbine"] = (sum(u for u, _ in compared), sum(r for _, r in compared))

    df = pd.DataFrame(rows, index=["upscaled_kg", "real_kg"]).T
    df["real_kg"] = pd.to_numeric(df["real_kg"])
    return pd.DataFrame({
        "Upscaled (t)":   df["upscaled_kg"] / KG_PER_T,
        "Real (t)":       df["real_kg"] / KG_PER_T,
        "Difference (t)": (df["upscaled_kg"] - df["real_kg"]) / KG_PER_T,
        "Difference (%)": (df["upscaled_kg"] / df["real_kg"].where(df["real_kg"] != 0) - 1) * 100,
    })


def main():
    inputs = up.load_turbine_inputs()
    techs = costs.load_technical_outputs()
    references = inputs.get("REAL_RESULTS", {})
    print("[OK] Read upscaled masses for " + ", ".join(f"{P:g} MW" for P in techs))

    pd.set_option("display.width", 200)
    for name, ref in references.items():
        P = float(ref["rated_power_MW"])
        # CHANGED 2026-12-29 (user): sizes = farm / N (22.06 MW, not 22 MW, is run), so a reference
        # turbine is compared with the modelled size nearest to its rated power, if within
        # MATCH_TOLERANCE (22 MW -> 22.06 MW, +0.27 %); was: only an exact match, else skipped
        P_model = min(techs, key=lambda p: abs(p - P))
        if abs(P_model / P - 1) > MATCH_TOLERANCE:
            print(f"\n[SKIPPED] {name}: no modelled size within {MATCH_TOLERANCE:.0%} of {P:g} MW")
            continue
        tech = techs[P_model]
        if P_model != P:
            print(f"\n[..] {name} ({P:g} MW) compared with the modelled {P_model:g} MW turbine "
                  f"({(P_model / P - 1) * 100:+.2f} % rated power)")
        print(f"\n{'=' * 80}\n{name} ({P:g} MW, real) vs upscaled {P_model:g} MW\n{'=' * 80}")
        D_up, D_real = tech["ROTOR_DIAMETER_M"], ref["rotor_diameter_m"]
        print(f"Rotor diameter: upscaled {D_up:.1f} m, real {D_real:g} m "
              f"({(D_up / D_real - 1) * 100:+.1f} %)\n")

        fmt = lambda v: f"{v:,.1f}"
        print("Per component (the reports split some parts differently: see the groups below)")
        print(comparison_table(tech, ref, inputs).to_string(float_format=fmt, na_rep="n/a"))
        print("\nPer validation group (like-for-like: upscaling_parameters.yaml > VALIDATION_GROUPS)")
        print(group_table(tech, ref, inputs).to_string(float_format=fmt, na_rep="n/a"))

        missing = [c for comps in ref["components"].values() for c, kg in comps.items() if kg is None]
        if missing:
            print(f"\nNo real mass (left out of subtotals and total): {', '.join(missing)}")


if __name__ == "__main__":
    main()
