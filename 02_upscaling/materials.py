# =============================================================================
# materials.py — Component masses × BoM shares → material masses per component
# =============================================================================
# Each component inherits the material mix of its BoM group
# (BILL_OF_MATERIALS in baseline_turbine.yaml). A component in no BoM group
# has no material split: only its whole mass is exported.
#
# Documented assumption: every part inherits its group's mix (e.g. the bedplate
# carries 0.5 % NdFeB). Group totals are unaffected.
#
# File organisation:
# 1. BoM shares (with "Unspecified" remainder)
# 2. Material masses per component
# 3. Checks and views
# =============================================================================

import pandas as pd

from .upscaling import KG_PER_T


# Percent → fraction
PCT = 100.0

# Name of the remainder material when a BoM group sums to less than 100 %
UNSPECIFIED = "Unspecified"

# Rounding guard: remainders below this (in %) are treated as float noise
_PCT_TOLERANCE = 1e-9

# Columns of the material inventory (also when it is empty)
INVENTORY_COLUMNS = ["scenario", "P_MW", "component", "bom_group", "material", "share_pct",
                     "mass_kg_per_turbine", "n_turbines", "mass_kg_farm"]


# =============================================================================
# 1. BoM shares
# =============================================================================

def bom_shares(inputs):
    """
    BoM shares per group (in %), with 'Unspecified' = 100 − sum when a group
    does not reach 100 %. Shares are not renormalised.

    Returns:
        dict: {bom_group: {material: share_pct}}
    """
    out = {}
    for group, spec in inputs["BILL_OF_MATERIALS"].items():
        shares = dict(spec["shares"])
        remainder = PCT - sum(shares.values())
        if remainder > _PCT_TOLERANCE:
            shares[UNSPECIFIED] = remainder
        elif remainder < -_PCT_TOLERANCE:
            raise ValueError(f"BoM group '{group}' sums to more than 100 % ({PCT - remainder:.4f} %)")
        out[group] = shares
    return out


def bom_shares_table(inputs):
    """
    BoM shares as a table (groups × materials, %), with the row sum.

    Returns:
        DataFrame
    """
    df = pd.DataFrame(bom_shares(inputs)).T.fillna(0.0)
    df["Sum (%)"] = df.sum(axis=1)
    return df


# =============================================================================
# 2. Material masses per component
# =============================================================================

def n_turbines(P_MW, inputs):
    """Number of turbines in the farm, not rounded (farm_capacity_MW / P_MW)."""
    return inputs["FARM"]["farm_capacity_MW"] / P_MW


def turbine_inventory(comp_df, inputs):
    """
    Split every component mass into materials using its BoM group shares
    (only components in a BoM group, only materials with share > 0).

    Args:
        comp_df (DataFrame): output of upscaling.run_upscaling()

    Returns:
        DataFrame (long): scenario, P_MW, component, bom_group, material,
                          share_pct, mass_kg_per_turbine, n_turbines, mass_kg_farm
    """
    shares = bom_shares(inputs)
    rows = []
    for _, c in comp_df[comp_df["bom_group"].notna()].iterrows():
        n = n_turbines(c["P_MW"], inputs)
        for material, share in shares[c["bom_group"]].items():
            if share <= 0:
                continue
            mass = c["mass_kg"] * share / PCT
            rows.append({
                "scenario":            c["scenario"],
                "P_MW":                c["P_MW"],
                "component":           c["component"],
                "bom_group":           c["bom_group"],
                "material":            material,
                "share_pct":           share,
                "mass_kg_per_turbine": mass,
                "n_turbines":          n,
                "mass_kg_farm":        mass * n,
            })
    return pd.DataFrame(rows, columns=INVENTORY_COLUMNS)


def component_masses_dict(comp_df, P_MW, scenario=None):
    """
    {component: kg per turbine} for one P: the whole mass of every component.

    Returns:
        dict
    """
    df = comp_df[comp_df["P_MW"] == P_MW]
    if scenario is not None:
        df = df[df["scenario"] == scenario]
    return {r["component"]: float(r["mass_kg"]) for _, r in df.iterrows()}


def component_materials_dict(inv_df, P_MW, scenario=None):
    """
    {component: {material: kg per turbine}} for one P: only the components
    with a material split.

    Returns:
        dict
    """
    df = inv_df[inv_df["P_MW"] == P_MW]
    if scenario is not None:
        df = df[df["scenario"] == scenario]
    out = {}
    for comp, g in df.groupby("component", sort=False):
        out[comp] = {r["material"]: float(r["mass_kg_per_turbine"])
                     for _, r in g.iterrows() if r["mass_kg_per_turbine"] > 0}
    return out


# =============================================================================
# 3. Checks and views
# =============================================================================

def material_pivot(inv_df, P_MW):
    """
    Component × material (kg per turbine) for one P, with row and column totals.

    Returns:
        DataFrame
    """
    df = inv_df[inv_df["P_MW"] == P_MW]
    piv = df.pivot_table(index="component", columns="material",
                         values="mass_kg_per_turbine", aggfunc="sum", fill_value=0.0, sort=False)
    piv["Total"] = piv.sum(axis=1)
    piv.loc["Total"] = piv.sum(axis=0)
    return piv


def mass_balance(comp_df, inv_df):
    """
    Sum of materials vs sum of the component masses that have a material split, for each P.

    Returns:
        DataFrame: P_MW, components_kg, components_with_bom_kg, materials_kg,
                   unspecified_kg, difference_kg
    """
    rows = []
    for P, c in comp_df.groupby("P_MW", sort=False):
        i = inv_df[inv_df["P_MW"] == P]
        with_bom = c.loc[c["bom_group"].notna(), "mass_kg"].sum()
        rows.append({
            "P_MW":                  P,
            "components_kg":         c["mass_kg"].sum(),
            "components_with_bom_kg": with_bom,
            "materials_kg":          i["mass_kg_per_turbine"].sum(),
            "unspecified_kg":        i.loc[i["material"] == UNSPECIFIED, "mass_kg_per_turbine"].sum(),
            "difference_kg":         i["mass_kg_per_turbine"].sum() - with_bom,
        })
    return pd.DataFrame(rows)


def farm_material_totals(inv_df, P_MW):
    """
    Farm totals per material for one P (kg and t).

    Returns:
        DataFrame: material, kg_per_turbine, n_turbines, kg_farm, t_farm
    """
    df = inv_df[inv_df["P_MW"] == P_MW]
    out = df.groupby("material", sort=False).agg(
        kg_per_turbine=("mass_kg_per_turbine", "sum"),
        n_turbines=("n_turbines", "first"),
        kg_farm=("mass_kg_farm", "sum"),
    ).sort_values("kg_per_turbine", ascending=False)
    out["t_farm"] = out["kg_farm"] / KG_PER_T
    return out.reset_index()
