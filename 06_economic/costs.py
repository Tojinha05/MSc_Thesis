# =============================================================================
# costs.py — Turbine cost: unit costs (unit_costs.yaml) × upscaled masses
# =============================================================================
# Inputs:
#   - unit_costs.yaml: EUR/kg per component, EUR/kg per generator material,
#     EUR/kW per rated power item
#   - technical_output_<P>MW.py: one per target power, written by
#     03_intermediate_results/upscaled_parameters.py to 03_intermediate_results/ (COMPONENT_MASSES_KG, COMPONENT_MATERIALS_KG,
#     MW_PER_TURBINE, N_TURBINES)
#
# Cost per turbine = sum of:
#   per_kg:                 component mass (kg) × EUR/kg
#   per_kg_parts:           component mass (kg) × part share × EUR/kg of the part (hub)
#   generator_per_material: material mass (kg) of the generator components × EUR/kg
#   per_kw:                 rated power (kW) × EUR/kW
# Components (or generator materials) without a unit cost are not costed and
# are listed in not_costed_table().
#
# Farm CAPEX (section 4) = turbines + ORBIT balance of plant and installation
# (technical_output, 2024 USD x unit_costs.yaml > usd_2024_to_eur_2025; onshore substation included:
# ORBIT ElectricalDesign of the farm, CHANGED 2026-12-15, was the BNEF rate) + decommissioning
# (mirror of the installation: the same cost per phase; decision 2026-12-09).
# OPEX (section 4) = WOMBAT OpEx per year (technical_output, 2024 USD x the same factor).
# LCOE (section 5) = (CAPEX x fixed_charge_rate + OPEX per year) / net energy per year.
#
# Run directly: python 06_economic/costs.py  (reads every 03_intermediate_results/technical_output_<P>MW.py)
# =============================================================================

import importlib.util
import os

import pandas as pd
import yaml


_HERE = os.path.dirname(os.path.abspath(__file__))
UNIT_COSTS_FILE  = os.path.join(_HERE, "unit_costs.yaml")
# technical_output_<P>MW.py reader: the one shared with 05_environmental, in
# 03_intermediate_results/read_technical_outputs.py (where the files are written)
_loader_spec = importlib.util.spec_from_file_location(
    "read_technical_outputs",
    os.path.join(os.path.dirname(_HERE), "03_intermediate_results", "read_technical_outputs.py"))
_loader = importlib.util.module_from_spec(_loader_spec)
_loader_spec.loader.exec_module(_loader)
TECHNICAL_OUTPUT_DIR   = _loader.TECHNICAL_OUTPUT_DIR
load_technical_output  = _loader.load_technical_output
load_technical_outputs = _loader.load_technical_outputs

KW_PER_MW = 1000.0

# Components costed per material with unit_costs.yaml > generator_per_material
GENERATOR_COMPONENTS = ("1.2.5 Generator Stator", "1.2.6 Generator Rotor")


# =============================================================================
# 1. Input loading
# =============================================================================

def load_unit_costs(path=None):
    """Load unit_costs.yaml."""
    with open(path or UNIT_COSTS_FILE, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


# =============================================================================
# 2. Cost lines
# =============================================================================

def cost_table(tech, costs):
    """
    One row per cost line, for one rated power.

    Args:
        tech (dict): technical output (load_technical_outputs() or
                     03_intermediate_results export_dict())
        costs (dict): load_unit_costs()

    Returns:
        DataFrame: P_MW, basis, component, material, quantity, unit,
                   rate, rate_unit, cost_per_turbine, cost_farm
    """
    masses    = tech["COMPONENT_MASSES_KG"]
    materials = tech["COMPONENT_MATERIALS_KG"]
    P_MW      = tech["MW_PER_TURBINE"]
    currency  = costs["currency"]

    # A unit cost for a component the upscaling does not have is a typo
    parts = costs.get("per_kg_parts", {})
    unknown = sorted((set(costs["per_kg"]) | set(parts)) - set(masses))
    if unknown:
        raise ValueError(f"unit_costs.yaml > per_kg / per_kg_parts: component(s) not in the upscaled masses: {unknown}")
    for comp, spec in parts.items():
        total = sum(p["share"] for p in spec.values())
        if abs(total - 1.0) > 1e-3:
            raise ValueError(f"unit_costs.yaml > per_kg_parts > {comp}: shares sum to {total:.4f}, not 1")

    rows = []
    for comp, rate in costs["per_kg"].items():
        rows.append({"basis": "per_kg", "component": comp, "material": "",
                     "quantity": masses[comp], "unit": "kg", "rate": rate})

    for comp, spec in parts.items():
        for part, p in spec.items():
            rows.append({"basis": "per_kg_parts", "component": comp, "material": part,
                         "quantity": masses[comp] * p["share"], "unit": "kg", "rate": p["eur_per_kg"]})
    for comp in GENERATOR_COMPONENTS:
        for material, kg in materials.get(comp, {}).items():
            rate = costs["generator_per_material"].get(material)
            if rate is not None:
                rows.append({"basis": "generator_per_material", "component": comp, "material": material,
                             "quantity": kg, "unit": "kg", "rate": rate})

    for item, rate in costs["per_kw"].items():
        rows.append({"basis": "per_kw", "component": item, "material": "",
                     "quantity": P_MW * KW_PER_MW, "unit": "kW", "rate": rate})

    df = pd.DataFrame(rows)
    df.insert(0, "P_MW", P_MW)
    df["rate_unit"] = currency + "/" + df["unit"]
    df["cost_per_turbine"] = df["quantity"] * df["rate"]
    df["cost_farm"] = df["cost_per_turbine"] * tech["N_TURBINES"]
    return df


def eur_per_kg(tech, costs, components):
    """
    ADDED 2026-12-21 (W1): EUR per kg of one or more components of one turbine = their cost
    (cost_table: per_kg, per_kg_parts or generator_per_material) / their mass. Used for the mass of
    an O&M replacement (Carroll material cost / EUR per kg, 03_intermediate_results/upscaled_parameters.py).

    Raises:
        ValueError: a component has no unit cost
    """
    table = cost_table(tech, costs)
    costed = set(table["component"])
    missing = sorted(set(components) - costed)
    if missing:
        raise ValueError(f"unit_costs.yaml: no unit cost for {missing} (needed for the O&M replacement mass)")
    cost = table.loc[table["component"].isin(components), "cost_per_turbine"].sum()
    return float(cost / sum(tech["COMPONENT_MASSES_KG"][c] for c in components))


def not_costed_table(tech, costs):
    """
    Masses with no unit cost: components with neither a per_kg rate nor the
    generator rates, and generator materials without a rate.

    Returns:
        DataFrame: P_MW, component, material, kg_per_turbine
    """
    rows = []
    for comp, kg in tech["COMPONENT_MASSES_KG"].items():
        if comp in costs["per_kg"] or comp in costs.get("per_kg_parts", {}):
            continue
        if comp in GENERATOR_COMPONENTS:
            for material, m_kg in tech["COMPONENT_MATERIALS_KG"].get(comp, {}).items():
                if material not in costs["generator_per_material"]:
                    rows.append({"component": comp, "material": material, "kg_per_turbine": m_kg})
            continue
        rows.append({"component": comp, "material": "", "kg_per_turbine": kg})
    df = pd.DataFrame(rows, columns=["component", "material", "kg_per_turbine"])
    df.insert(0, "P_MW", tech["MW_PER_TURBINE"])
    return df


# =============================================================================
# 3. Summary
# =============================================================================

def cost_summary(tech, costs):
    """
    Totals for one rated power.

    Returns:
        dict: P_MW, n_turbines, cost_per_turbine, cost_per_kW, cost_farm,
              not_costed_kg_per_turbine, currency, price_year
    """
    lines = cost_table(tech, costs)
    per_turbine = lines["cost_per_turbine"].sum()
    P_MW = tech["MW_PER_TURBINE"]
    return {
        "P_MW":                      P_MW,
        "n_turbines":                tech["N_TURBINES"],
        "cost_per_turbine":          per_turbine,
        "cost_per_kW":               per_turbine / (P_MW * KW_PER_MW),
        "cost_farm":                 per_turbine * tech["N_TURBINES"],
        "not_costed_kg_per_turbine": not_costed_table(tech, costs)["kg_per_turbine"].sum(),
        "currency":                  costs["currency"],
        "price_year":                costs["price_year"],
    }


def cost_summary_table(techs, costs):
    """
    cost_summary() for several rated powers.

    Args:
        techs (dict): {P_MW: technical output dict} (03_intermediate_results exports_by_power())

    Returns:
        DataFrame: one row per P
    """
    return pd.DataFrame([cost_summary(tech, costs) for tech in techs.values()])


# =============================================================================
# 4. Farm CAPEX (turbines + ORBIT) and OPEX
# =============================================================================

# ADDED 2027-01-01 (R29, user): installation phases not mirrored in decommissioning (same set as
# 05_environmental/inventory_masses.py): scour protection stays on the seabed.
DECOMMISSIONING_NOT_REMOVED = {"ScourProtectionInstallation"}

CAPEX_COLUMNS = ["P_MW", "category", "item", "cost_usd_2024", "cost_eur"]


def farm_capex_table(tech, costs):
    """
    Farm CAPEX in EUR 2025, one row per item: turbines (cost_table()), ORBIT
    balance of plant, ORBIT installation per phase (2024 USD x usd_2024_to_eur_2025)
    (onshore substation included: ORBIT ElectricalDesign of the farm, CHANGED 2026-12-15)
    and decommissioning = a mirror of the installation (the same cost per phase), except
    scour protection, which stays on the seabed (R29, 2027-01-01).
    LIMITATION: the decommissioning cost is counted like the other CAPEX (no discounting
    of a cost paid after the lifetime, 25 years), so in the LCOE it is on the high side.
    Onshore substation (CHANGED 2026-12-15, user decision): ORBIT's ElectricalDesign of the farm
    (04_BOS (Waves)/thesis/orbit_setup.py > onshore_substation_cost); the LCA uses the Kröhnert et al.
    (2025) 740 MW mass (ORBIT gives no onshore masses). It is not decommissioned (decommissioning
    mirrors the ORBIT offshore installation phases only).
    (Until 2026-12-15, R3: ORBIT's commented-out BNEF rate, 0.165 M USD/MW x farm MW.)
    Soft and project costs: not included.

    Returns:
        DataFrame: P_MW, category, item, cost_usd_2024 (ORBIT rows only), cost_eur
    """
    P_MW, fx = tech["MW_PER_TURBINE"], costs["usd_2024_to_eur_2025"]
    rows = [{"category": "Turbines", "item": f"{tech['N_TURBINES']} turbines",
             "cost_usd_2024": None, "cost_eur": cost_table(tech, costs)["cost_farm"].sum()}]
    for category, key in (("Balance of plant (ORBIT)", "BOP_CAPEX_USD"),
                          ("Installation (ORBIT)", "INSTALLATION_CAPEX_USD"),
                          ("Decommissioning (mirror of installation)", "INSTALLATION_CAPEX_USD")):
        for item, usd in tech.get(key, {}).items():
            # ADDED 2027-01-01 (R29, user): scour protection stays on the seabed, so it is not
            # decommissioned (no cost), as in the LCA (Kröhnert et al. 2025, Sect. 3.5).
            # Was: every installation phase mirrored.
            if category.startswith("Decommissioning") and item in DECOMMISSIONING_NOT_REMOVED:
                continue
            rows.append({"category": category, "item": item, "cost_usd_2024": usd, "cost_eur": usd * fx})
        # CHANGED 2026-12-15: the onshore substation is in BOP_CAPEX_USD (ORBIT ElectricalDesign);
        # the BNEF rate (unit_costs.yaml > onshore_substation_usd_per_mw) is no longer used
    df = pd.DataFrame(rows)
    df.insert(0, "P_MW", P_MW)
    return df[CAPEX_COLUMNS]


def farm_opex_table(tech, costs):
    """
    Farm OPEX per year in EUR 2025, one row per WOMBAT category (2024 USD x
    usd_2024_to_eur_2025); empty if WOMBAT was not run.

    Returns:
        DataFrame: P_MW, category, cost_usd_2024_per_year, cost_eur_per_year
    """
    fx = costs["usd_2024_to_eur_2025"]
    rows = [{"P_MW": tech["MW_PER_TURBINE"], "category": c, "cost_usd_2024_per_year": usd,
             "cost_eur_per_year": usd * fx}
            for c, usd in tech.get("OM_OPEX_USD_PER_YEAR", {}).items()]
    return pd.DataFrame(rows, columns=["P_MW", "category", "cost_usd_2024_per_year", "cost_eur_per_year"])


def farm_cost_summary(tech, costs):
    """
    CAPEX and OPEX of the whole farm for one rated power (EUR 2025).
    OPEX: WOMBAT total per year (NaN if WOMBAT was not run).

    Returns:
        dict: P_MW, n_turbines, farm_MW, capex_<category> (EUR), capex_total, capex_per_kW,
              opex_per_year, opex_per_kW_year
    """
    capex = farm_capex_table(tech, costs)
    by_cat = capex.groupby("category", sort=False)["cost_eur"].sum()
    farm_kW = tech["TOTAL_FARM_SIZE_MW"] * KW_PER_MW
    return {
        "P_MW":          tech["MW_PER_TURBINE"],
        "n_turbines":    tech["N_TURBINES"],
        "farm_MW":       tech["TOTAL_FARM_SIZE_MW"],
        **{f"capex {c}": v for c, v in by_cat.items()},
        "capex_total":   by_cat.sum(),
        "capex_per_kW":  by_cat.sum() / farm_kW,
        "opex_per_year": tech.get("OM_OPEX_USD_PER_YEAR", {}).get("OpEx", float("nan"))
                         * costs["usd_2024_to_eur_2025"],
        "opex_per_kW_year": tech.get("OM_OPEX_USD_PER_YEAR", {}).get("OpEx", float("nan"))
                            * costs["usd_2024_to_eur_2025"] / farm_kW,
    }


# =============================================================================
# 5. LCOE
# =============================================================================

def lcoe(tech, costs):
    """
    Levelised cost of energy (EUR 2025 / MWh), fixed charge rate method:
    (farm CAPEX x fixed_charge_rate + OPEX per year) / net energy per year.
    Net energy: technical_output ENERGY_NET_KWH (WAVES) / LIFETIME_YEARS.

    Returns:
        dict: P_MW, capex_eur, opex_eur_per_year, aep_mwh, fixed_charge_rate,
              lcoe_capex, lcoe_opex, lcoe (EUR/MWh)
    """
    summary = farm_cost_summary(tech, costs)
    fcr = costs["fixed_charge_rate"]
    aep_mwh = tech["ENERGY_NET_KWH"] / tech["LIFETIME_YEARS"] / KW_PER_MW
    capex_part = summary["capex_total"] * fcr / aep_mwh
    opex_part = summary["opex_per_year"] / aep_mwh
    return {
        "P_MW":              tech["MW_PER_TURBINE"],
        "capex_eur":         summary["capex_total"],
        "opex_eur_per_year": summary["opex_per_year"],
        "aep_mwh":           aep_mwh,
        "fixed_charge_rate": fcr,
        "lcoe_capex":        capex_part,
        "lcoe_opex":         opex_part,
        "lcoe":              capex_part + opex_part,
    }


# =============================================================================
# Run on the exported file
# =============================================================================

if __name__ == "__main__":
    pd.set_option("display.width", 200)
    costs = load_unit_costs()
    techs = load_technical_outputs()
    for tech in techs.values():
        print(f"\n{tech['MW_PER_TURBINE']:g} MW")
        print(cost_table(tech, costs).round(2).to_string(index=False))
    print("\nSummary:")
    print(cost_summary_table(techs, costs).round(1).to_string(index=False))
