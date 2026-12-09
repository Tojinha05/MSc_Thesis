# =============================================================================
# run_costs.py — Turbine and farm costs for every target power
# =============================================================================
# 1. Read 03_intermediate_results/technical_output_<P>MW.py (upscaled masses,
#    ORBIT CAPEX; written by run_upscaled_parameters.py)
# 2. Cost every piece with a unit cost (06_economic/costs.py) per P
# 3. Print the cost per piece, the totals and the masses without a unit cost
# 4. Print the farm CAPEX (turbines + ORBIT balance of plant and installation) and OPEX (WOMBAT)
#
# Run: python 07_run_model/run_costs.py  (after run_upscaled_parameters.py); also used by run_model.ipynb
# =============================================================================

import importlib
import os
import sys

import pandas as pd

# Repo root: to load 06_economic (folder name starts with a digit)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
costs = importlib.import_module("06_economic.costs")

# Names of the per-kW cost lines in the piece table
PER_KW_LABELS = {"electrical": "Electrical (per kW)", "controls": "Controls (per kW)"}


def piece_costs(techs, unit_costs):
    """
    Cost per turbine of every costed piece (rows) for every P (columns), EUR.
    Generator materials are summed into their component.

    Returns:
        DataFrame: index = piece, columns = '<P> MW (EUR)', plus 'Change (%)'
                   between the first and last P, and a 'Total' row
    """
    lines = pd.concat([costs.cost_table(tech, unit_costs) for tech in techs.values()], ignore_index=True)
    lines["piece"] = lines["component"].replace(PER_KW_LABELS)
    order = list(dict.fromkeys(lines["piece"]))
    table = lines.pivot_table(index="piece", columns="P_MW", values="cost_per_turbine",
                              aggfunc="sum", sort=False).reindex(order)
    table.loc["Total"] = table.sum(axis=0)
    first, last = table.columns[0], table.columns[-1]
    table["Change (%)"] = (table[last] / table[first] - 1) * 100
    table.columns = [f"{c:g} MW (EUR)" if isinstance(c, float) else c for c in table.columns]
    return table


def main():
    unit_costs = costs.load_unit_costs()
    techs = costs.load_technical_outputs()
    print("[OK] Read masses for " + ", ".join(f"{P:g} MW" for P in techs))

    table = piece_costs(techs, unit_costs)
    summary = costs.cost_summary_table(techs, unit_costs)
    not_costed = pd.concat([costs.not_costed_table(t, unit_costs) for t in techs.values()], ignore_index=True)

    pd.set_option("display.width", 200)
    print(f"\nCost per turbine per piece ({unit_costs['currency']} {unit_costs['price_year']}):")
    print(table.to_string(float_format=lambda v: f"{v:,.1f}"))
    print("\nTotals:")
    print(summary.drop(columns=["currency", "price_year"]).to_string(index=False, float_format=lambda v: f"{v:,.1f}"))
    print("\nNot costed (no unit cost), kg per turbine:")
    print(not_costed.to_string(index=False, float_format=lambda v: f"{v:,.0f}"))

    # Farm CAPEX: turbines + ORBIT balance of plant and installation (EUR 2025)
    capex = pd.concat([costs.farm_capex_table(t, unit_costs) for t in techs.values()], ignore_index=True)
    capex["item"] = capex["item"].where(capex["category"] != "Turbines", "Turbines")
    farm = capex.pivot_table(index=["category", "item"], columns="P_MW", values="cost_eur",
                             aggfunc="sum", sort=False) / 1e6
    farm.loc[("Total", ""), :] = farm.sum(axis=0)
    first, last = farm.columns[0], farm.columns[-1]
    farm["Change (%)"] = (farm[last] / farm[first] - 1) * 100
    farm.columns = [f"{c:g} MW (M EUR)" if isinstance(c, float) else c for c in farm.columns]
    print(f"\nFarm CAPEX (M EUR {unit_costs['price_year']}; ORBIT USD 2024 x {unit_costs['usd_2024_to_eur_2025']}):")
    print(farm.to_string(float_format=lambda v: f"{v:,.1f}"))

    # Farm OPEX per year: WOMBAT categories (EUR 2025)
    opex = pd.concat([costs.farm_opex_table(t, unit_costs) for t in techs.values()], ignore_index=True)
    if not opex.empty:
        per_year = opex.pivot_table(index="category", columns="P_MW", values="cost_eur_per_year",
                                    aggfunc="sum", sort=False) / 1e6
        per_year["Change (%)"] = (per_year[per_year.columns[-1]] / per_year[per_year.columns[0]] - 1) * 100
        per_year.columns = [f"{c:g} MW (M EUR/yr)" if isinstance(c, float) else c for c in per_year.columns]
        print("\nFarm OPEX per year (WOMBAT, default data = placeholders; M EUR 2025/yr):")
        print(per_year.to_string(float_format=lambda v: f"{v:,.2f}"))

    summary = pd.DataFrame([costs.farm_cost_summary(t, unit_costs) for t in techs.values()])
    print("\nFarm CAPEX and OPEX (EUR 2025):")
    print(summary[["P_MW", "n_turbines", "farm_MW", "capex_total", "capex_per_kW", "opex_per_year",
                   "opex_per_kW_year"]]
          .to_string(index=False, float_format=lambda v: f"{v:,.1f}", na_rep="not run (WOMBAT)"))


if __name__ == "__main__":
    main()
