# =============================================================================
# run_emissions.py — Wind farm emissions (GWP100) for every target power
# =============================================================================
# 1. Read the technical outputs: 03_intermediate_results/technical_output_<P>MW.py
#    (written by run_upscaled_parameters.py; turbine masses + ORBIT balance of plant)
# 2. Load the ecoinvent database (cached) and check the UIDs of inventory_codes.yaml
# 3. Run the LCA (life stages in STAGES) per rated power
# 4. Print, for the whole farm:
#    - per life stage, one table per rated power
#    - per life stage, part and component, one table per rated power
#    - a comparison between the first and the last rated power
#
# Run: python 06_run_model/run_emissions.py  (after run_upscaled_parameters.py, or run_all.py)
# =============================================================================

import os
import sys

import pandas as pd

# 04_environmental is a folder of scripts: put it on the path
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "04_environmental"))
import lca_engine
import lca_runner
from inventory_masses import load_technical_outputs

KG_PER_T = 1000.0
G_PER_KG = 1000.0
STAGES = ["Materials", "Installation", "Operation and Maintenance"]   # Transport: reserved for ground transport (not modelled yet)
TURBINE_PART = "1. Wind Turbine"

GWP_COL   = "GWP (t CO2-eq)"
SHARE_COL = "Share (%)"
FU_COL    = "g CO2-eq/kWh"


# =============================================================================
# Result tables
# =============================================================================

def labelled_results(long):
    """
    Farm (full_farm) and per-kWh (per_FU) rows with their part and component:
    - part: '1. Wind Turbine', '2. Substructure', ..., or the Installation phase
    - component: the turbine component (1.1 ... 1.13) for the turbine, the
      levels below the part for the other parts (e.g.
      '3.2 Array Cables 185mm2 (66kV) > 3.2.1 Copper'), '' if none

    Returns:
        DataFrame
    """
    df = long[long["scope"].isin(["full_farm", "per_FU"])].copy()
    # Turbine Materials rows carry the turbine component (1.1 ... 1.13) as lca_component
    turbine = (df["life_stage"] == "Materials") & df["lca_component"].str.match(r"1\.\d")
    df["part"] = df["lca_component"].mask(turbine, TURBINE_PART)
    below_part = df["path"].str.split(" > ", n=1).str[1].fillna(df["component_name"])
    component = df["lca_component"].where(turbine, below_part)
    df["component"] = component.where(component != df["part"], "")
    return df


def gwp_table(df, P_MW, index):
    """
    GWP of the whole farm for one rated power, grouped by `index`, with the
    share of the total and the intensity per kWh, and a 'Total' row.

    Args:
        df (DataFrame): labelled_results()
        index (list): grouping columns, e.g. ["life_stage"]

    Returns:
        DataFrame: GWP (t CO2-eq), Share (%), g CO2-eq/kWh
    """
    d = df[df["P_MW"] == P_MW]
    t = d.pivot_table(index=index, columns="scope", values="gwp_kgCO2e", aggfunc="sum", sort=False)
    table = pd.DataFrame({GWP_COL: t["full_farm"] / KG_PER_T, FU_COL: t["per_FU"] * G_PER_KG})
    total = table.sum(axis=0)
    table[SHARE_COL] = table[GWP_COL] / total[GWP_COL] * 100
    total_key = "Total" if len(index) == 1 else ("Total",) + ("",) * (len(index) - 1)
    table.loc[total_key, :] = [total[GWP_COL], total[FU_COL], 100.0]
    return table[[GWP_COL, SHARE_COL, FU_COL]]


def comparison_table(df, powers):
    """
    Whole-farm GWP (t CO2-eq) per life stage and part for every rated power,
    with the change between the first and the last power, a 'Total' row and
    the intensity (g CO2-eq/kWh). A part missing for a power shows 0.

    Returns:
        DataFrame
    """
    ff = df[df["scope"] == "full_farm"]
    table = ff.pivot_table(index=["life_stage", "part"], columns="P_MW", values="gwp_kgCO2e",
                           aggfunc="sum", sort=False).reindex(columns=powers).fillna(0.0) / KG_PER_T
    table.loc[("Total (t CO2-eq)", ""), :] = table.sum(axis=0)
    fu = df[df["scope"] == "per_FU"].groupby("P_MW")["gwp_kgCO2e"].sum() * G_PER_KG
    table.loc[("Intensity (g CO2-eq/kWh)", ""), :] = fu.reindex(powers).values
    first, last = powers[0], powers[-1]
    table["Change (%)"] = (table[last] / table[first].where(table[first] != 0) - 1) * 100
    table.columns = [f"{c:g} MW" if isinstance(c, float) else c for c in table.columns]
    return table


# =============================================================================
# Run
# =============================================================================

def _title(text):
    line = "=" * 100
    print(f"\n{line}\n{text}\n{line}")


def main():
    # 1. Technical outputs
    techs = load_technical_outputs()
    powers = list(techs)
    diameters = {P: tech["ROTOR_DIAMETER_M"] for P, tech in techs.items()}
    print("[OK] Read technical outputs for " + ", ".join(f"{P:g} MW" for P in powers))

    # 2. Database and UID check
    ecoinvent_db, _ = lca_runner.load_ecoinvent()
    codes = lca_runner.load_inventory_codes()
    for name, stage, uid in lca_engine.validate_inventory_coverage(codes, ecoinvent_db):
        print(f"  [WARNING] UID not in database: {name} ({stage}): {uid}")

    # 3. LCA per P
    lca = lca_runner.run_lca_for_powers(techs, diameters, ecoinvent_db, stages=STAGES, verbose=False)
    df = labelled_results(lca["long"])

    # 4. Tables
    pd.set_option("display.width", 250)
    pd.set_option("display.max_colwidth", 70)
    fmt = lambda v: f"{v:,.2f}"
    stages = ", ".join(STAGES)

    for P in powers:
        _title(f"{P:g} MW - GWP100 of the whole farm per life stage ({stages})")
        print(gwp_table(df, P, ["life_stage"]).to_string(float_format=fmt))

    for P in powers:
        _title(f"{P:g} MW - GWP100 of the whole farm per life stage, part and component")
        print(gwp_table(df, P, ["life_stage", "part", "component"]).to_string(float_format=fmt))

    _title(f"Comparison {powers[0]:g} MW vs {powers[-1]:g} MW - GWP100 of the whole farm "
           "(t CO2-eq) per life stage and part")
    print(comparison_table(df, powers).to_string(float_format=fmt))


if __name__ == "__main__":
    main()
