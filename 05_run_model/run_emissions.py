# =============================================================================
# run_emissions.py — Turbine emissions (Materials life stage) for every target power
# =============================================================================
# Same steps as 03_environmental/lca_analysis.ipynb, for every rated power:
# 1. Read the upscaled masses: 03_environmental/inputs/technical_output_<P>MW.py
#    (written by run_upscaling.py)
# 2. Load the ecoinvent database (cached) and check the UIDs of inventory_codes.yaml
# 3. Show the methodology and the ecoinvent process used for every material
# 4. Run the LCA (Materials, turbine only) per P and print GWP per component × material
#
# Run: python 05_run_model/run_emissions.py  (after run_upscaling.py)
# =============================================================================

import os
import sys

import pandas as pd

# 03_environmental is a folder of scripts: put it on the path
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "03_environmental"))
import lca_engine
import lca_runner
from inventory_masses import load_technical_outputs

KG_PER_T = 1000.0
STAGES = ["Materials"]


# =============================================================================
# Methodology and processes
# =============================================================================

def methodology(n_processes, missing_uids):
    """
    Methodology of the assessment as (item, value) rows.

    Returns:
        list of tuple
    """
    gwp = lca_runner.gwp_label()
    impact = lca_engine.IMPACT_COLUMNS[gwp]
    return [
        ("Database",            f"{os.path.basename(lca_engine.ECOINVENT_FILE)} "
                                f"(sheet '{lca_engine.ECOINVENT_SHEET}', {n_processes:,} processes)"),
        ("Impact method",       impact["method"]),
        ("Impact category",     f"{impact['category']} — {impact['indicator']}"),
        ("Unit",                impact["unit"]),
        ("Life stage",          ", ".join(STAGES) + " (turbine only)"),
        ("Scopes",              "per turbine, full farm, per functional unit"),
        ("Functional unit",     "1 kWh of net electricity over the farm lifetime"),
        ("Inventory",           "03_environmental/inputs/inventory_codes.yaml (UIDs) × upscaled masses"),
        ("UIDs not in database", str(len(missing_uids))),
    ]


def processes_table(codes, ecoinvent_db, tech):
    """
    One row per material × ecoinvent process used by the turbine leaves
    (null UIDs grouped as 'not assessed').

    Returns:
        DataFrame: material, ecoinvent_process, ref_unit, ef_kgCO2e_per_unit, n_leaves
    """
    rc = lca_runner.resolved_codes_table(codes, ecoinvent_db, tech)
    rc["material"] = rc["material"].replace("", "(no material split)")
    return (rc.groupby(["material", "ecoinvent_process", "ref_unit"], dropna=False, sort=False)
              .agg(ef_kgCO2e_per_unit=("ef_kgCO2e_per_unit", "first"), n_leaves=("leaf", "count"))
              .reset_index())


# =============================================================================
# Result tables
# =============================================================================

def _with_change(table):
    """Add 'Change (%)' between the first and last P and name the columns '<P> MW (t CO2-eq)'."""
    first, last = table.columns[0], table.columns[-1]
    table["Change (%)"] = (table[last] / table[first].where(table[first] != 0) - 1) * 100
    table.columns = [f"{c:g} MW (t CO2-eq)" if isinstance(c, float) else c for c in table.columns]
    return table


def emissions_by_material(long):
    """
    GWP per turbine (t CO2-eq) per component × material (rows) and P (columns).

    Returns:
        DataFrame
    """
    pt = long[long["scope"] == "per_turbine"]
    table = pt.pivot_table(index=["lca_component", "material"], columns="P_MW", values="gwp_kgCO2e",
                           aggfunc="sum", sort=False) / KG_PER_T
    return _with_change(table)


def emissions_by_component(long, components):
    """
    GWP per turbine (t CO2-eq) per component (rows) and P (columns), with a 'Total' row.
    Components with no assessed material show 0.

    Args:
        components (list): every turbine component, in order

    Returns:
        DataFrame
    """
    pt = long[long["scope"] == "per_turbine"]
    table = pt.pivot_table(index="lca_component", columns="P_MW", values="gwp_kgCO2e",
                           aggfunc="sum", sort=False) / KG_PER_T
    table = table.reindex(components, fill_value=0.0)
    table.loc["Total"] = table.sum(axis=0)
    return _with_change(table)


# =============================================================================
# Run
# =============================================================================

def main():
    # 1. Upscaled masses
    techs = load_technical_outputs()
    diameters = {P: tech["ROTOR_DIAMETER_M"] for P, tech in techs.items()}
    print("[OK] Read masses for " + ", ".join(f"{P:g} MW" for P in techs))

    # 2. Database and UID check
    ecoinvent_db, n_processes = lca_runner.load_ecoinvent()
    codes = lca_runner.load_inventory_codes()
    missing = lca_engine.validate_inventory_coverage(codes, ecoinvent_db)
    for name, stage, uid in missing:
        print(f"  [WARNING] UID not in database: {name} ({stage}): {uid}")

    # 3. Methodology and processes
    method = methodology(n_processes, missing)
    processes = processes_table(codes, ecoinvent_db, next(iter(techs.values())))
    print("\nMethodology:")
    for k, v in method:
        print(f"  {k:<22} {v}")
    print("\nEcoinvent processes used:")
    print(processes.to_string(index=False, float_format=lambda v: f"{v:.3f}"))

    # 4. LCA per P
    print()
    scenario = next(iter(techs.values()))["SCENARIO"]
    lca = lca_runner.run_lca_for_powers(techs, diameters, ecoinvent_db, scenario, stages=STAGES)
    components = list(next(iter(techs.values()))["COMPONENT_MASSES_KG"])
    by_comp = emissions_by_component(lca["long"], components)
    by_mat  = emissions_by_material(lca["long"])

    # 5. Print
    pd.set_option("display.width", 200)
    t = lambda v: f"{v:,.1f}"
    summary = lca["summary"].set_index("P_MW")
    totals = pd.DataFrame({
        "Turbine mass (t)":           summary["turbine_mass_t"],
        "GWP per turbine (t CO2-eq)": summary["gwp_per_turbine"] / KG_PER_T,
        "GWP per MW (t CO2-eq)":      summary["gwp_per_MW"] / KG_PER_T,
        "GWP farm (t CO2-eq)":        summary["gwp_farm"] / KG_PER_T,
        "GWP (g CO2-eq/kWh)":         summary["gwp_g_per_kWh"],
        "Not assessed (% of mass)":   summary["not_assessed_pct_of_mass"],
    })
    print("\nTotals:")
    print(totals.to_string(float_format=lambda v: f"{v:,.2f}"))
    print("\nGWP100 per turbine (t CO2-eq), per component:")
    print(by_comp.to_string(float_format=t))
    print("\nGWP100 per turbine (t CO2-eq), per component and material:")
    print(by_mat.to_string(float_format=t))
    print("\nNot assessed (null UID: mass counted, no GWP), kg per turbine:")
    na = lca["not_assessed"][["P_MW", "lca_component", "leaf", "kg_per_turbine"]]
    print(na.to_string(index=False, float_format=lambda v: f"{v:,.0f}"))


if __name__ == "__main__":
    main()
