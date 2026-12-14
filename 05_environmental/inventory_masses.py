# =============================================================================
# inventory_masses.py — Wind Farm LCA Component Masses and Quantities (thesis v1)
# =============================================================================
# Each leaf maps to a dict with three keys:
#     "per_turbine" : (quantity, unit)
#     "full_farm"   : (quantity, unit)
#     "per_FU"      : (quantity, unit)
#
# Inputs: 03_intermediate_results/technical_output_<P>MW.py (written by 03_intermediate_results/upscaled_parameters.py)
# and inputs/inventory_codes.yaml. lca_engine.py joins the masses and the codes
# on (life_stage, component_name).
#
# Life stages run: Materials (turbine; substructure and cables from ORBIT through
# technical_output; offshore and onshore substations from config.yaml), Manufacturing
# (processing of the materials, grouped by material; turbine parts and array cables replaced
# in O&M included), Installation (ORBIT vessel days, transit included, x fuel rate), Operation
# and Maintenance (WOMBAT: vessel fuel, turbine materials replaced and, ADDED 2026-12-14 (R13),
# array cable sections replaced) and End of life (recovered mass x recycling / incineration /
# landfill fractions, config.yaml > EOL_FACTORS; replaced parts included).
# Decommissioning (vessels): a mirror of the Installation (same fuel per ORBIT phase; decision
# 2026-12-09). Transport is reserved for ground transport, not modelled yet: kept commented out ("DISABLED").
#
# Scopes: full_farm = whole farm, lifetime; per_FU = full_farm x FU_FACTOR; per_turbine (R6, decision
# 2026-12-09) = the turbine only, balance of plant left out: turbine materials, their manufacturing,
# O&M replacements (/ N), turbine installation and decommissioning vessel fuel (ORBIT
# TurbineInstallation phase / N) and turbine end of life. Substructure, scour, cables, substations and
# O&M vessel fuel (WOMBAT hours not split by system) have per_turbine = None.
# Leaves with a null code in inventory_codes.yaml have a mass but no impact (no
# ecoinvent process chosen yet).
#
# Materials > "1. Wind Turbine":
# - The leaves are built from inventory_codes.yaml, so both trees always match.
# - The material of a leaf is read from its name "<code> <short name> <material>"
#   and its mass from COMPONENT_MATERIALS_KG ({component: {material: kg per turbine}}).
#   A leaf the upscaling does not provide gets 0 kg.
# - A "<code>.x" leaf takes the component mass not read by its material leaves.
# - Check (ValueError): every upscaling mass > 0 is read by a turbine leaf.
#
# File organisation:
# 1. Imports and inventory codes
# 2. Turbine helpers (technical output loader, coverage check, leaf material)
# 3. build_inventory_masses(tech): turbine Materials leaves + check
# 4. Module-level INVENTORY_MASSES
# =============================================================================


# =============================================================================
# Imports
# =============================================================================

import importlib.util
import yaml
import os

_HERE = os.path.dirname(os.path.abspath(__file__))

# LCA-specific inputs (offshore and onshore substation materials, ...)
_cfg_path = os.path.join(_HERE, "inputs", "config.yaml")
with open(_cfg_path, "r", encoding="utf-8") as _f:
    _cfg = yaml.safe_load(_f)

# The turbine leaves are built from the codes (the engine reads the codes itself)
_codes_path = os.path.join(_HERE, "inputs", "inventory_codes.yaml")
with open(_codes_path, "r", encoding="utf-8") as _f:
    _codes = yaml.safe_load(_f)

# End of life: fractions per factor id, and the factor id of each turbine material
EOL_FACTORS                    = _cfg["EOL_FACTORS"]
EOL_TURBINE_FACTORS            = _cfg["EOL_TURBINE_FACTORS"]
# (original module: INSTALLATION_ACTIVITIES = _cfg["INSTALLATION_ACTIVITIES"], [t/day, days] per
#  activity; replaced by ORBIT vessel days per phase x fuel rate per phase)
# Installation fuel: energy content and vessel time counted (the fuel rate per
# vessel comes from 01_inputs through technical_output)
ENERGY_CONTENT_FUEL_MJ_PER_KG  = _cfg["ENERGY_CONTENT_FUEL_MJ_PER_KG"]
INSTALLATION_FUEL_TIME         = _cfg["INSTALLATION_FUEL_TIME"]
# Cable material fractions (lengths, kg/m and export mass come from ORBIT through technical_output)
CABLE_FRACTION_COPPER          = _cfg["CABLE_FRACTION_COPPER"]
CABLE_FRACTION_POLYETHYLENE    = _cfg["CABLE_FRACTION_POLYETHYLENE"]
CABLE_FRACTION_LEAD            = _cfg["CABLE_FRACTION_LEAD"]
CABLE_FRACTION_STEEL           = _cfg["CABLE_FRACTION_STEEL"]
CABLE_FRACTION_LIQUIDS_OTHER   = _cfg["CABLE_FRACTION_LIQUIDS_OTHER"]   # was CABLE_FRACTION_GLASS until 2026-12-14
OSS_STEEL_UNALLOYED_T          = _cfg["OSS_STEEL_UNALLOYED_T"]
OSS_STEEL_HIGHLY_ALLOYED_T     = _cfg["OSS_STEEL_HIGHLY_ALLOYED_T"]
OSS_CAST_IRON_T                = _cfg["OSS_CAST_IRON_T"]
OSS_ALUMINIUM_T                = _cfg["OSS_ALUMINIUM_T"]
OSS_COPPER_T                   = _cfg["OSS_COPPER_T"]
OSS_ZINC_ALLOYS_T              = _cfg["OSS_ZINC_ALLOYS_T"]
OSS_POLYMER_T                  = _cfg["OSS_POLYMER_T"]
OSS_ORGANIC_MATERIALS_T        = _cfg["OSS_ORGANIC_MATERIALS_T"]
OSS_CERAMIC_GLASS_T            = _cfg["OSS_CERAMIC_GLASS_T"]
OSS_CONCRETE_T                 = _cfg["OSS_CONCRETE_T"]
OSS_SF6_GAS_T                  = _cfg["OSS_SF6_GAS_T"]
OSS_ELECTRONICS_T              = _cfg["OSS_ELECTRONICS_T"]
OSS_ELECTRICS_T                = _cfg["OSS_ELECTRICS_T"]
OSS_NOT_SPECIFIED_T            = _cfg["OSS_NOT_SPECIFIED_T"]
OSS_LUBRICANTS_T               = _cfg["OSS_LUBRICANTS_T"]
ONS_STEEL_UNALLOYED_T          = _cfg["ONS_STEEL_UNALLOYED_T"]
ONS_STEEL_HIGHLY_ALLOYED_T     = _cfg["ONS_STEEL_HIGHLY_ALLOYED_T"]
ONS_CAST_IRON_T                = _cfg["ONS_CAST_IRON_T"]
ONS_ALUMINIUM_T                = _cfg["ONS_ALUMINIUM_T"]
ONS_COPPER_T                   = _cfg["ONS_COPPER_T"]
ONS_ZINC_ALLOYS_T              = _cfg["ONS_ZINC_ALLOYS_T"]
ONS_POLYMER_T                  = _cfg["ONS_POLYMER_T"]
ONS_ORGANIC_MATERIALS_T        = _cfg["ONS_ORGANIC_MATERIALS_T"]
ONS_CERAMIC_GLASS_T            = _cfg["ONS_CERAMIC_GLASS_T"]
ONS_CONCRETE_T                 = _cfg["ONS_CONCRETE_T"]
ONS_SF6_GAS_T                  = _cfg["ONS_SF6_GAS_T"]
ONS_ELECTRONICS_T              = _cfg["ONS_ELECTRONICS_T"]
ONS_ELECTRICS_T                = _cfg["ONS_ELECTRICS_T"]
ONS_NOT_SPECIFIED_T            = _cfg["ONS_NOT_SPECIFIED_T"]
ONS_LUBRICANTS_T               = _cfg["ONS_LUBRICANTS_T"]
EXPORT_CABLE_FRACTIONS         = _cfg["EXPORT_CABLE_FRACTIONS"]
# O&M vessel fuel: density and which WOMBAT activities burn fuel (rates from technical_output)
FUEL_DENSITY_KG_PER_L          = _cfg["FUEL_DENSITY_KG_PER_L"]
OM_FUEL_ACTIVITIES             = _cfg["OM_FUEL_ACTIVITIES"]
OM_FUEL_EXCLUDED               = _cfg["OM_FUEL_EXCLUDED"]
# O&M fuel leaf of every WOMBAT vessel type (same names in inventory_codes.yaml)
OM_FUEL_LEAVES = {
    "Crew Transfer Vessel":  "1.1 Crew Transfer Vessel",
    "Heavy Lift Vessel":     "1.2 Heavy Lift Vessel",
    "Cable Laying Vessel":   "1.3 Cable Laying Vessel",
    "Diving Support Vessel": "1.4 Diving Support Vessel",
}


# =============================================================================
# Factors
# =============================================================================

# Unit conversion factor
TON_TO_KG = 1000

# Split factors for non-turbine components (unchanged from v0)
ORGANIC_KRAFT_PAPER_FRACTION   = 0.91
ORGANIC_VEGETAL_OIL_FRACTION   = 0.09
# DISABLED for now: export cables come from ORBIT (number of cables and length)
# N_EXPORT_CABLES                = 4


# =============================================================================
# Turbine helpers
# =============================================================================

# technical_output_<P>MW.py reader: the one shared with 06_economic, in
# 03_intermediate_results/read_technical_outputs.py (where the files are written)
_loader_spec = importlib.util.spec_from_file_location(
    "read_technical_outputs",
    os.path.join(os.path.dirname(_HERE), "03_intermediate_results", "read_technical_outputs.py"))
_loader = importlib.util.module_from_spec(_loader_spec)
_loader_spec.loader.exec_module(_loader)
TECHNICAL_OUTPUT_DIR   = _loader.TECHNICAL_OUTPUT_DIR
load_technical_output  = _loader.load_technical_output
load_technical_outputs = _loader.load_technical_outputs
TURBINE_KEY = "1. Wind Turbine"

# Installation leaf of every ORBIT installation phase (same names in inventory_codes.yaml)
INSTALLATION_LEAVES = {
    "MonopileInstallation":           "1. Monopile Installation",
    "ScourProtectionInstallation":    "2. Scour Protection Installation",
    "TurbineInstallation":            "3. Turbine Installation",
    "ArrayCableInstallation":         "4. Array Cable Installation",
    "ExportCableInstallation":        "5. Export Cable Installation",
    "OffshoreSubstationInstallation": "6. Offshore Substation Installation",
}

# Decommissioning = mirror of the installation: same ORBIT phase, same fuel (leaf names in inventory_codes.yaml)
DECOMMISSIONING_LEAVES = {
    "MonopileInstallation":           "1. Monopile Decommissioning",
    "ScourProtectionInstallation":    "2. Scour Protection Decommissioning",
    "TurbineInstallation":            "3. Turbine Decommissioning",
    "ArrayCableInstallation":         "4. Array Cable Decommissioning",
    "ExportCableInstallation":        "5. Export Cable Decommissioning",
    "OffshoreSubstationInstallation": "6. Offshore Substation Decommissioning",
}

# End of life treatments: leaf name suffix in inventory_codes.yaml -> EOL_FACTORS key
EOL_TREATMENTS = {"Recycling": "recycled", "Incineration": "incineration", "Landfill": "landfill"}


def _check_upscaling_coverage(turbine_inventory_kg, used):
    """Every upscaling mass > 0 must be read by a turbine leaf, otherwise it would be lost."""
    missing = [f"{comp} / {mat}: {kg:,.0f} kg per turbine"
               for comp, materials in turbine_inventory_kg.items()
               for mat, kg in materials.items()
               if kg > 0 and (comp, mat) not in used]
    if missing:
        raise ValueError("Upscaling masses with no leaf in inventory_masses.py > Materials > "
                         f"'{TURBINE_KEY}' (add the leaf here and its UID in inventory_codes.yaml):\n  "
                         + "\n  ".join(missing))


def leaf_material(lca_component, leaf):
    """
    Material of a turbine leaf, read from its name "<code> <short name> <material>",
    with short name = component name without its code and "(...)"
    (e.g. "1.7.8 Generator Stator Electrical steel" -> "Electrical steel").
    None for a "<code>.x" leaf: the component mass not read by its material leaves.
    """
    code, _, rest = leaf.partition(" ")
    if code.endswith(".x") and not rest:
        return None
    short = lca_component.split(" ", 1)[1].rsplit(" (", 1)[0]
    if not rest.startswith(short + " "):
        raise ValueError(f"inventory_codes.yaml: leaf '{leaf}' under '{lca_component}' "
                         f"is not '<code> {short} <material>'")
    return rest[len(short) + 1:]


# =============================================================================
# Inventory construction
# =============================================================================

def build_inventory_masses(tech):
    """
    Build the full INVENTORY_MASSES tree for one technical output.

    Args:
        tech (dict): technical output values (load_technical_outputs() or
                     03_intermediate_results upscaled_parameters.export_dict())

    Returns:
        dict: {life_stage: nested components with per_turbine / full_farm / per_FU}
    Raises:
        ValueError: an upscaling mass has no turbine leaf, or a turbine leaf
                    name in inventory_codes.yaml has no material
    """
    # --- Technical output values ---------------------------------------------
    N_TURBINES                      = tech["N_TURBINES"]
    ENERGY_NET_KWH                  = tech["ENERGY_NET_KWH"]
    # DISABLED for now: only turbine Materials is run.
    # LIFETIME_YEARS                  = tech["LIFETIME_YEARS"]
    # N_INTERVENTIONS                 = tech["N_INTERVENTIONS"]
    # VESSEL_HOURS_BY_TYPE            = tech["VESSEL_HOURS_BY_TYPE"]
    # DISTANCE_TO_SHORE_KM            = tech["DISTANCE_TO_SHORE_KM"]
    # PORT_DISTANCE_CTV_KM            = tech["PORT_DISTANCE_CTV_KM"]
    # PORT_DISTANCE_HLV_KM            = tech["PORT_DISTANCE_HLV_KM"]
    # PORT_DISTANCE_FSV_KM            = tech["PORT_DISTANCE_FSV_KM"]
    SUBSTRUCTURE_MONOPILE_STEEL_T   = tech["SUBSTRUCTURE_MONOPILE_STEEL_T"]
    SUBSTRUCTURE_TRANSITION_STEEL_T = tech["SUBSTRUCTURE_TRANSITION_STEEL_T"]
    SUBSTRUCTURE_SCOUR_ROCK_T       = tech["SUBSTRUCTURE_SCOUR_ROCK_T"]
    # Cables from ORBIT: array cable length (km, whole farm) and linear density (kg/m)
    # per size, export cable total mass (t)
    ARRAY_CABLE_185MM2_LENGTH_KM    = tech["ARRAY_CABLE_185MM2_LENGTH_KM"]
    ARRAY_CABLE_630MM2_LENGTH_KM    = tech["ARRAY_CABLE_630MM2_LENGTH_KM"]
    CABLE_KGM_185MM2                = tech["CABLE_KGM_185MM2"]
    CABLE_KGM_630MM2                = tech["CABLE_KGM_630MM2"]
    EXPORT_CABLE_MASS_T             = tech["EXPORT_CABLE_MASS_T"]
    # ADDED 2026-12-14 (R13): array cable km replaced in O&M (WOMBAT, one whole section per
    # replacement), whole farm, lifetime; 0 in technical outputs written before this addition
    OM_REPLACED_ARRAY_CABLE_185MM2_KM = tech.get("OM_REPLACED_ARRAY_CABLE_185MM2_KM", 0.0)
    OM_REPLACED_ARRAY_CABLE_630MM2_KM = tech.get("OM_REPLACED_ARRAY_CABLE_630MM2_KM", 0.0)
    # Installation: vessel days per ORBIT phase and vessel
    # {phase: {vessel: {operating, transit, mobilization, delay}}} and fuel rate per vessel and
    # time (t/day): {vessel: {file, operating, transit, mobilization, delay}} (changed 2026-12-14)
    INSTALLATION_DAYS                  = tech["INSTALLATION_DAYS"]
    INSTALLATION_VESSEL_FUEL_T_PER_DAY = tech["INSTALLATION_VESSEL_FUEL_T_PER_DAY"]
    COMPONENT_MATERIALS_KG          = tech["COMPONENT_MATERIALS_KG"]

    # FU factor (ENERGY_NET_KWH from the farm CF and lifetime in 01_inputs)
    FU_FACTOR = 1 / ENERGY_NET_KWH

    # --- Turbine leaves --------------------------------------------------------
    # (lca_component, material) pairs read by a leaf, checked against the upscaling at the end
    _used = set()

    def _scopes(kg):
        """per_turbine / full_farm / per_FU entry for a turbine mass (kg per turbine)."""
        return {
            "per_turbine": (kg,                          "kg"),
            "full_farm":   (kg * N_TURBINES,             "kg"),
            "per_FU":      (kg * N_TURBINES * FU_FACTOR, "kg"),
        }

    def _leaf(materials_kg, used, lca_component, material):
        """Turbine leaf: one material of one component (0 kg if there is none)."""
        used.add((lca_component, material))
        return _scopes(materials_kg.get(lca_component, {}).get(material, 0.0))

    def _leaf_rest(materials_kg, used, lca_component):
        """'<code>.x' leaf: the component mass not read by its material leaves (0 kg if they read it all)."""
        rest = {m: kg for m, kg in materials_kg.get(lca_component, {}).items()
                if (lca_component, m) not in used}
        used.update((lca_component, m) for m in rest)
        return _scopes(sum(rest.values()))

    def _turbine_leaves(materials_kg=None, used=None):
        """
        '1. Wind Turbine' tree: every leaf of inventory_codes.yaml with its mass
        (default: the upscaled turbine, COMPONENT_MATERIALS_KG, kg per turbine).
        """
        materials_kg = COMPONENT_MATERIALS_KG if materials_kg is None else materials_kg
        used = _used if used is None else used
        tree = {}
        for lca_component, leaves in _codes["Materials"][TURBINE_KEY].items():
            materials = {leaf: leaf_material(lca_component, leaf) for leaf in (leaves or {})}
            tree[lca_component] = {leaf: _leaf(materials_kg, used, lca_component, m)
                                   for leaf, m in materials.items() if m}
            # '<code>.x' leaves last: they take what the material leaves did not read
            tree[lca_component].update({leaf: _leaf_rest(materials_kg, used, lca_component)
                                        for leaf, m in materials.items() if not m})
            tree[lca_component] = {leaf: tree[lca_component][leaf] for leaf in materials}   # codes order
        return tree

    # O&M vessel fuel (MJ, whole farm, lifetime): WOMBAT hours per vessel and activity x
    # fuel rate (sailing / working, l/h) x kg/l x MJ/kg; activities in OM_FUEL_EXCLUDED burn none
    OM_VESSEL_HOURS        = tech.get("OM_VESSEL_HOURS", {})
    OM_VESSEL_FUEL_L_PER_H = tech.get("OM_VESSEL_FUEL_L_PER_H", {})
    OM_FUEL_MJ = {leaf: 0.0 for leaf in OM_FUEL_LEAVES.values()}
    for vessel, hours in OM_VESSEL_HOURS.items():
        vtype = vessel.rstrip("0123456789 ")
        if vtype not in OM_FUEL_LEAVES:
            raise ValueError(f"WOMBAT vessel '{vessel}' has no O&M fuel leaf: add it to OM_FUEL_LEAVES "
                             "and inventory_codes.yaml")
        for activity, h in hours.items():
            if not activity.endswith("_h") or activity in ("total_h",) or activity in OM_FUEL_EXCLUDED:
                continue
            if activity not in OM_FUEL_ACTIVITIES:
                raise ValueError(f"WOMBAT activity '{activity}' is neither in OM_FUEL_ACTIVITIES nor in "
                                 "OM_FUEL_EXCLUDED (config.yaml)")
            l_per_h = OM_VESSEL_FUEL_L_PER_H[vtype][OM_FUEL_ACTIVITIES[activity]]
            OM_FUEL_MJ[OM_FUEL_LEAVES[vtype]] += h * l_per_h * FUEL_DENSITY_KG_PER_L * ENERGY_CONTENT_FUEL_MJ_PER_KG

    # O&M material replacements (WOMBAT): whole farm, lifetime -> kg per turbine equivalent
    OM_REPLACED_MATERIALS_KG = tech.get("OM_REPLACED_MATERIALS_KG", {})
    _om_per_turbine = {c: {m: kg / N_TURBINES for m, kg in mats.items()}
                       for c, mats in OM_REPLACED_MATERIALS_KG.items()}
    _om_used = set()


    # =========================================================================
    # MATERIALS
    # =========================================================================
    _MAT = {
        # One leaf per component x material, built from inventory_codes.yaml (same names).
        # Leaves the upscaling does not provide get 0 kg.
        "1. Wind Turbine": _turbine_leaves(),

        # Substructure steel from ORBIT (technical_output <- 03_intermediate_results/export_from_orbit.yaml).
        # Balance of plant, not part of the turbine: no per_turbine value (R6, decision 2026-12-09)
        "2. Substructure": {
            "2.1 Monopile": {
                "2.1.1 Monopile Steel": {
                    "per_turbine": (None,                                             "kg"),
                    "full_farm":   (SUBSTRUCTURE_MONOPILE_STEEL_T * TON_TO_KG * N_TURBINES,        "kg"),
                    "per_FU":      (SUBSTRUCTURE_MONOPILE_STEEL_T * TON_TO_KG * N_TURBINES * FU_FACTOR,  "kg"),
                },
            },
            "2.2 Transitioning piece": {
                "2.2.1 Transitioning piece Steel": {
                    "per_turbine": (None,                                             "kg"),
                    "full_farm":   (SUBSTRUCTURE_TRANSITION_STEEL_T * TON_TO_KG * N_TURBINES,        "kg"),
                    "per_FU":      (SUBSTRUCTURE_TRANSITION_STEEL_T * TON_TO_KG * N_TURBINES * FU_FACTOR,  "kg"),
                },
            },
            # Scour protection rock around each monopile (ORBIT ScourProtectionDesign). Its
            # placement is in Installation (2. Scour Protection Installation, vessel fuel) and its
            # removal in Decommissioning (mirror); End of life: ADDED 2026-12-14 (R10), factor 14
            # and codes to fill; cost in the ORBIT balance of plant (06_economic).
            "2.3 Scour protection": {
                "2.3.1 Scour protection Rock": {
                    "per_turbine": (None,                                             "kg"),
                    "full_farm":   (SUBSTRUCTURE_SCOUR_ROCK_T * TON_TO_KG * N_TURBINES,        "kg"),
                    "per_FU":      (SUBSTRUCTURE_SCOUR_ROCK_T * TON_TO_KG * N_TURBINES * FU_FACTOR,  "kg"),
                },
            },
        },
        # Cables from ORBIT (technical_output <- 03_intermediate_results/export_from_orbit.yaml):
        # array cables: length (km) x linear density (kg/m) x material fraction (config.yaml);
        # km x 1000 (m/km, written TON_TO_KG) x kg/m = kg. Only the sizes ORBIT uses have a leaf.
        # Export cables: total mass (t) x material fraction (config.yaml > EXPORT_CABLE_FRACTIONS).
        # LIMITATION (R18, 2026-12-14): ORBIT's export cable length includes the onshore section landfall ->
        # onshore substation (landfall > interconnection_distance, 3 km per cable); it is counted here as
        # subsea cable (armour, lead sheath), although a land cable is lighter (~1,380 t, ~2.7 % of the mass).
        "3. Electrical Infrastructure": {
            "3.1 Array Cables 185mm2 (66kV)": {
                "3.1.1 Copper": {
                    "per_turbine": (None, "kg"),
                    "full_farm":   (ARRAY_CABLE_185MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_185MM2 * CABLE_FRACTION_COPPER, "kg"),
                    "per_FU":      (ARRAY_CABLE_185MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_185MM2 * CABLE_FRACTION_COPPER * FU_FACTOR, "kg"),
                },
                "3.1.2 Polyethylene": {
                    "per_turbine": (None, "kg"),
                    "full_farm":   (ARRAY_CABLE_185MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_185MM2 * CABLE_FRACTION_POLYETHYLENE, "kg"),
                    "per_FU":      (ARRAY_CABLE_185MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_185MM2 * CABLE_FRACTION_POLYETHYLENE * FU_FACTOR, "kg"),
                },
                "3.1.3 Lead": {
                    "per_turbine": (None, "kg"),
                    "full_farm":   (ARRAY_CABLE_185MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_185MM2 * CABLE_FRACTION_LEAD, "kg"),
                    "per_FU":      (ARRAY_CABLE_185MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_185MM2 * CABLE_FRACTION_LEAD * FU_FACTOR, "kg"),
                },
                "3.1.4 Steel": {
                    "per_turbine": (None, "kg"),
                    "full_farm":   (ARRAY_CABLE_185MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_185MM2 * CABLE_FRACTION_STEEL, "kg"),
                    "per_FU":      (ARRAY_CABLE_185MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_185MM2 * CABLE_FRACTION_STEEL * FU_FACTOR, "kg"),
                },
                "3.1.5 Liquids/other": {
                    "per_turbine": (None, "kg"),
                    "full_farm":   (ARRAY_CABLE_185MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_185MM2 * CABLE_FRACTION_LIQUIDS_OTHER, "kg"),
                    "per_FU":      (ARRAY_CABLE_185MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_185MM2 * CABLE_FRACTION_LIQUIDS_OTHER * FU_FACTOR, "kg"),
                },
            },
            "3.2 Array Cables 630mm2 (66kV)": {
                "3.2.1 Copper": {
                    "per_turbine": (None, "kg"),
                    "full_farm":   (ARRAY_CABLE_630MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_630MM2 * CABLE_FRACTION_COPPER, "kg"),
                    "per_FU":      (ARRAY_CABLE_630MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_630MM2 * CABLE_FRACTION_COPPER * FU_FACTOR, "kg"),
                },
                "3.2.2 Polyethylene": {
                    "per_turbine": (None, "kg"),
                    "full_farm":   (ARRAY_CABLE_630MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_630MM2 * CABLE_FRACTION_POLYETHYLENE, "kg"),
                    "per_FU":      (ARRAY_CABLE_630MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_630MM2 * CABLE_FRACTION_POLYETHYLENE * FU_FACTOR, "kg"),
                },
                "3.2.3 Lead": {
                    "per_turbine": (None, "kg"),
                    "full_farm":   (ARRAY_CABLE_630MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_630MM2 * CABLE_FRACTION_LEAD, "kg"),
                    "per_FU":      (ARRAY_CABLE_630MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_630MM2 * CABLE_FRACTION_LEAD * FU_FACTOR, "kg"),
                },
                "3.2.4 Steel": {
                    "per_turbine": (None, "kg"),
                    "full_farm":   (ARRAY_CABLE_630MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_630MM2 * CABLE_FRACTION_STEEL, "kg"),
                    "per_FU":      (ARRAY_CABLE_630MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_630MM2 * CABLE_FRACTION_STEEL * FU_FACTOR, "kg"),
                },
                "3.2.5 Liquids/other": {
                    "per_turbine": (None, "kg"),
                    "full_farm":   (ARRAY_CABLE_630MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_630MM2 * CABLE_FRACTION_LIQUIDS_OTHER, "kg"),
                    "per_FU":      (ARRAY_CABLE_630MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_630MM2 * CABLE_FRACTION_LIQUIDS_OTHER * FU_FACTOR, "kg"),
                },
            },
            "3.3 Export Cables": {
                "3.3.1 Copper": {
                    "per_turbine": (None, "kg"),
                    "full_farm":   (EXPORT_CABLE_MASS_T * TON_TO_KG * EXPORT_CABLE_FRACTIONS["Copper"], "kg"),
                    "per_FU":      (EXPORT_CABLE_MASS_T * TON_TO_KG * EXPORT_CABLE_FRACTIONS["Copper"] * FU_FACTOR, "kg"),
                },
                "3.3.2 Lead": {
                    "per_turbine": (None, "kg"),
                    "full_farm":   (EXPORT_CABLE_MASS_T * TON_TO_KG * EXPORT_CABLE_FRACTIONS["Lead"], "kg"),
                    "per_FU":      (EXPORT_CABLE_MASS_T * TON_TO_KG * EXPORT_CABLE_FRACTIONS["Lead"] * FU_FACTOR, "kg"),
                },
                "3.3.3 Steel": {
                    "per_turbine": (None, "kg"),
                    "full_farm":   (EXPORT_CABLE_MASS_T * TON_TO_KG * EXPORT_CABLE_FRACTIONS["Steel"], "kg"),
                    "per_FU":      (EXPORT_CABLE_MASS_T * TON_TO_KG * EXPORT_CABLE_FRACTIONS["Steel"] * FU_FACTOR, "kg"),
                },
                "3.3.4 Polyethylene": {   # PP/PE
                    "per_turbine": (None, "kg"),
                    "full_farm":   (EXPORT_CABLE_MASS_T * TON_TO_KG * EXPORT_CABLE_FRACTIONS["Polyethylene"], "kg"),
                    "per_FU":      (EXPORT_CABLE_MASS_T * TON_TO_KG * EXPORT_CABLE_FRACTIONS["Polyethylene"] * FU_FACTOR, "kg"),
                },
                # ADDED 2026-12-14 (export cable mix, user's Table B: Kröhnert et al. 2025)
                "3.3.5 Bitumen": {
                    "per_turbine": (None, "kg"),
                    "full_farm":   (EXPORT_CABLE_MASS_T * TON_TO_KG * EXPORT_CABLE_FRACTIONS["Bitumen"], "kg"),
                    "per_FU":      (EXPORT_CABLE_MASS_T * TON_TO_KG * EXPORT_CABLE_FRACTIONS["Bitumen"] * FU_FACTOR, "kg"),
                },
            },
        },
        "4. Offshore Substation": {
            "4.1 Steel": {
                "per_turbine": (None,                                                                    "kg"),
                "full_farm":   ((OSS_STEEL_UNALLOYED_T + OSS_STEEL_HIGHLY_ALLOYED_T) * TON_TO_KG,            "kg"),
                "per_FU":      ((OSS_STEEL_UNALLOYED_T + OSS_STEEL_HIGHLY_ALLOYED_T) * TON_TO_KG * FU_FACTOR,      "kg"),
            },
            "4.2 Copper": {
                "per_turbine": (None,                            "kg"),
                "full_farm":   (OSS_COPPER_T * TON_TO_KG,            "kg"),
                "per_FU":      (OSS_COPPER_T * TON_TO_KG * FU_FACTOR,      "kg"),
            },
            "4.3 Aluminium": {
                "per_turbine": (None,                            "kg"),
                "full_farm":   (OSS_ALUMINIUM_T * TON_TO_KG,         "kg"),
                "per_FU":      (OSS_ALUMINIUM_T * TON_TO_KG * FU_FACTOR,   "kg"),
            },
            "4.4 Polyethylene": {
                "per_turbine": (None,                            "kg"),
                "full_farm":   (OSS_POLYMER_T * TON_TO_KG,           "kg"),
                "per_FU":      (OSS_POLYMER_T * TON_TO_KG * FU_FACTOR,     "kg"),
            },
            "4.5 Lubricating oil": {
                "per_turbine": (None,                            "kg"),
                "full_farm":   (OSS_LUBRICANTS_T * TON_TO_KG,        "kg"),
                "per_FU":      (OSS_LUBRICANTS_T * TON_TO_KG * FU_FACTOR,  "kg"),
            },
            "4.6 Cast Iron": {
                "per_turbine": (None,                            "kg"),
                "full_farm":   (OSS_CAST_IRON_T * TON_TO_KG,         "kg"),
                "per_FU":      (OSS_CAST_IRON_T * TON_TO_KG * FU_FACTOR,   "kg"),
            },
            "4.7 Modified organic natural materials": {
                "4.7.1 Kraft paper": {
                    "per_turbine": (None,                                                                                   "kg"),
                    "full_farm":   (OSS_ORGANIC_MATERIALS_T * TON_TO_KG * ORGANIC_KRAFT_PAPER_FRACTION,                    "kg"),
                    "per_FU":      (OSS_ORGANIC_MATERIALS_T * TON_TO_KG * ORGANIC_KRAFT_PAPER_FRACTION * FU_FACTOR,        "kg"),
                },
                "4.7.2 Vegetable oil methyl ester": {
                    "per_turbine": (None,                                                                                   "kg"),
                    "full_farm":   (OSS_ORGANIC_MATERIALS_T * TON_TO_KG * ORGANIC_VEGETAL_OIL_FRACTION,                    "kg"),
                    "per_FU":      (OSS_ORGANIC_MATERIALS_T * TON_TO_KG * ORGANIC_VEGETAL_OIL_FRACTION * FU_FACTOR,        "kg"),
                },
            },
            "4.8 Ceramic / glass": {
                "per_turbine": (None,                                "kg"),
                "full_farm":   (OSS_CERAMIC_GLASS_T * TON_TO_KG,         "kg"),
                "per_FU":      (OSS_CERAMIC_GLASS_T * TON_TO_KG * FU_FACTOR,   "kg"),
            },
            "4.9 SF6 Gas": {
                "per_turbine": (None,                            "kg"),
                "full_farm":   (OSS_SF6_GAS_T * TON_TO_KG,           "kg"),
                "per_FU":      (OSS_SF6_GAS_T * TON_TO_KG * FU_FACTOR,     "kg"),
            },
            "4.10 Zinc alloys": {
                "per_turbine": (None,                            "kg"),
                "full_farm":   (OSS_ZINC_ALLOYS_T * TON_TO_KG,       "kg"),
                "per_FU":      (OSS_ZINC_ALLOYS_T * TON_TO_KG * FU_FACTOR, "kg"),
            },
            # No ecoinvent process yet (null code in inventory_codes.yaml)
            "4.11 Concrete": {
                "per_turbine": (None,                            "kg"),
                "full_farm":   (OSS_CONCRETE_T * TON_TO_KG,            "kg"),
                "per_FU":      (OSS_CONCRETE_T * TON_TO_KG * FU_FACTOR,      "kg"),
            },
            "4.12 Electronics": {
                "per_turbine": (None,                            "kg"),
                "full_farm":   (OSS_ELECTRONICS_T * TON_TO_KG,            "kg"),
                "per_FU":      (OSS_ELECTRONICS_T * TON_TO_KG * FU_FACTOR,      "kg"),
            },
            "4.13 Electrics": {
                "per_turbine": (None,                            "kg"),
                "full_farm":   (OSS_ELECTRICS_T * TON_TO_KG,            "kg"),
                "per_FU":      (OSS_ELECTRICS_T * TON_TO_KG * FU_FACTOR,      "kg"),
            },
            "4.14 Not specified": {
                "per_turbine": (None,                            "kg"),
                "full_farm":   (OSS_NOT_SPECIFIED_T * TON_TO_KG,            "kg"),
                "per_FU":      (OSS_NOT_SPECIFIED_T * TON_TO_KG * FU_FACTOR,      "kg"),
            },
        },
        "5. Onshore Substation": {
            "5.1 Steel": {
                "per_turbine": (None,                                                                    "kg"),
                "full_farm":   ((ONS_STEEL_UNALLOYED_T + ONS_STEEL_HIGHLY_ALLOYED_T) * TON_TO_KG,            "kg"),
                "per_FU":      ((ONS_STEEL_UNALLOYED_T + ONS_STEEL_HIGHLY_ALLOYED_T) * TON_TO_KG * FU_FACTOR,      "kg"),
            },
            "5.2 Copper": {
                "per_turbine": (None,                            "kg"),
                "full_farm":   (ONS_COPPER_T * TON_TO_KG,            "kg"),
                "per_FU":      (ONS_COPPER_T * TON_TO_KG * FU_FACTOR,      "kg"),
            },
            "5.3 Aluminium": {
                "per_turbine": (None,                            "kg"),
                "full_farm":   (ONS_ALUMINIUM_T * TON_TO_KG,         "kg"),
                "per_FU":      (ONS_ALUMINIUM_T * TON_TO_KG * FU_FACTOR,   "kg"),
            },
            "5.4 Polyethylene": {
                "per_turbine": (None,                            "kg"),
                "full_farm":   (ONS_POLYMER_T * TON_TO_KG,           "kg"),
                "per_FU":      (ONS_POLYMER_T * TON_TO_KG * FU_FACTOR,     "kg"),
            },
            "5.5 Lubricating oil": {
                "per_turbine": (None,                                        "kg"),
                "full_farm":   (ONS_LUBRICANTS_T * TON_TO_KG,               "kg"),
                "per_FU":      (ONS_LUBRICANTS_T * TON_TO_KG * FU_FACTOR,   "kg"),
            },
            "5.6 Cast Iron": {
                "per_turbine": (None,                            "kg"),
                "full_farm":   (ONS_CAST_IRON_T * TON_TO_KG,         "kg"),
                "per_FU":      (ONS_CAST_IRON_T * TON_TO_KG * FU_FACTOR,   "kg"),
            },
            "5.7 Modified organic natural materials": {
                "5.7.1 Kraft paper": {
                    "per_turbine": (None,                                                                                   "kg"),
                    "full_farm":   (ONS_ORGANIC_MATERIALS_T * TON_TO_KG * ORGANIC_KRAFT_PAPER_FRACTION,                    "kg"),
                    "per_FU":      (ONS_ORGANIC_MATERIALS_T * TON_TO_KG * ORGANIC_KRAFT_PAPER_FRACTION * FU_FACTOR,        "kg"),
                },
                "5.7.2 Vegetable oil methyl ester": {
                    "per_turbine": (None,                                                                                   "kg"),
                    "full_farm":   (ONS_ORGANIC_MATERIALS_T * TON_TO_KG * ORGANIC_VEGETAL_OIL_FRACTION,                    "kg"),
                    "per_FU":      (ONS_ORGANIC_MATERIALS_T * TON_TO_KG * ORGANIC_VEGETAL_OIL_FRACTION * FU_FACTOR,        "kg"),
                },
            },
            "5.8 Ceramic / glass": {
                "per_turbine": (None,                                "kg"),
                "full_farm":   (ONS_CERAMIC_GLASS_T * TON_TO_KG,         "kg"),
                "per_FU":      (ONS_CERAMIC_GLASS_T * TON_TO_KG * FU_FACTOR,   "kg"),
            },
            "5.9 SF6 Gas": {
                "per_turbine": (None,                            "kg"),
                "full_farm":   (ONS_SF6_GAS_T * TON_TO_KG,           "kg"),
                "per_FU":      (ONS_SF6_GAS_T * TON_TO_KG * FU_FACTOR,     "kg"),
            },
            "5.10 Concrete": {
                "per_turbine": (None,                            "kg"),
                "full_farm":   (ONS_CONCRETE_T * TON_TO_KG,          "kg"),
                "per_FU":      (ONS_CONCRETE_T * TON_TO_KG * FU_FACTOR,    "kg"),
            },
            # No ecoinvent process yet (null code in inventory_codes.yaml)
            "5.11 Zinc alloys": {
                "per_turbine": (None,                            "kg"),
                "full_farm":   (ONS_ZINC_ALLOYS_T * TON_TO_KG,            "kg"),
                "per_FU":      (ONS_ZINC_ALLOYS_T * TON_TO_KG * FU_FACTOR,      "kg"),
            },
            "5.12 Electronics": {
                "per_turbine": (None,                            "kg"),
                "full_farm":   (ONS_ELECTRONICS_T * TON_TO_KG,            "kg"),
                "per_FU":      (ONS_ELECTRONICS_T * TON_TO_KG * FU_FACTOR,      "kg"),
            },
            "5.13 Electrics": {
                "per_turbine": (None,                            "kg"),
                "full_farm":   (ONS_ELECTRICS_T * TON_TO_KG,            "kg"),
                "per_FU":      (ONS_ELECTRICS_T * TON_TO_KG * FU_FACTOR,      "kg"),
            },
            "5.14 Not specified": {
                "per_turbine": (None,                            "kg"),
                "full_farm":   (ONS_NOT_SPECIFIED_T * TON_TO_KG,            "kg"),
                "per_FU":      (ONS_NOT_SPECIFIED_T * TON_TO_KG * FU_FACTOR,      "kg"),
            },
        },
    }

    # =========================================================================
    # Preliminary calculations - Materials (accessors)
    # =========================================================================

    # Shorthand accessors to keep Transport / Manufacturing references concise
    _T   = _MAT["1. Wind Turbine"]
    _SUB = _MAT["2. Substructure"]
    _EI  = _MAT["3. Electrical Infrastructure"]
    _OSS = _MAT["4. Offshore Substation"]
    _ONS = _MAT["5. Onshore Substation"]

    def _ff(d):
        """Return the full_farm numeric value from a leaf materials entry."""
        return d["full_farm"][0]

    def _pt(d):
        """Return the per_turbine numeric value from a leaf materials entry."""
        return d["per_turbine"][0]

    def _leaves(node):
        """Every leaf {name: entry} below a Materials node."""
        out = {}
        for k, v in node.items():
            if isinstance(v, dict) and "full_farm" in v:
                out[k] = v
            elif isinstance(v, dict):
                out.update(_leaves(v))
        return out

    def _farm(kg):
        """per_turbine / full_farm / per_FU entry for a whole-farm mass (kg)."""
        return {
            "per_turbine": (None,           "kg"),
            "full_farm":   (kg,             "kg"),
            "per_FU":      (kg * FU_FACTOR, "kg"),
        }

    # Turbine materials replaced in O&M (WOMBAT), per turbine, same leaves as Materials
    _OM_T = _turbine_leaves(_om_per_turbine, _om_used)

    # ADDED 2026-12-14 (R13, decision a): array cables replaced in O&M (WOMBAT), whole farm: the
    # Materials leaves of each array cable size x replaced km / installed km (same kg/m and
    # material fractions); same leaf names and codes as Materials (inventory_codes.yaml alias)
    _OM_ARRAY_KM = {"3.1 Array Cables 185mm2 (66kV)": (OM_REPLACED_ARRAY_CABLE_185MM2_KM, ARRAY_CABLE_185MM2_LENGTH_KM),
                    "3.2 Array Cables 630mm2 (66kV)": (OM_REPLACED_ARRAY_CABLE_630MM2_KM, ARRAY_CABLE_630MM2_LENGTH_KM)}
    for _name, (_km, _installed) in _OM_ARRAY_KM.items():
        if _km > 0 and _installed <= 0:
            raise ValueError(f"O&M replaced {_km:.1f} km of '{_name}' but ORBIT installed none")
    _OM_CABLES = {name: {leaf: _farm(_ff(e) * km / installed if installed > 0 else 0.0)
                         for leaf, e in _EI[name].items()}
                  for name, (km, installed) in _OM_ARRAY_KM.items()}

    # =========================================================================
    # Preliminary calculations - installation/decommissioning
    # =========================================================================

    # Installation fuel energy (MJ) per ORBIT phase: sum over its vessels and over the time types
    # in INSTALLATION_FUEL_TIME of vessel days × vessel t/day of that time × kg/t × MJ/kg.
    # CHANGED 2026-12-14 (vessel update, Q5): the t/day depends on the time type (transit:
    # transit rate; operating: crane work; delay: standby; mobilization not counted since R5b), see
    # 01_inputs/other_inputs.yaml > INSTALLATION_FUEL_ACTIVITY_RATE; vessels with one rate use it for all.
    # (original module: sum over INSTALLATION_ACTIVITIES of t/day × days × kg/t × MJ/kg)
    INSTALLATION_ENERGY_MJ = {
        phase: sum(days[t] * INSTALLATION_VESSEL_FUEL_T_PER_DAY[vessel][t]
                   for vessel, days in INSTALLATION_DAYS.get(phase, {}).items()
                   for t in INSTALLATION_FUEL_TIME)
               * TON_TO_KG * ENERGY_CONTENT_FUEL_MJ_PER_KG
        for phase in INSTALLATION_LEAVES
    }
    INSTALLATION_ENERGY_TOTAL_MJ = sum(INSTALLATION_ENERGY_MJ.values())

    # Per turbine scope (R6, decision 2026-12-09): only the turbine phase (TurbineInstallation,
    # whole phase / N_TURBINES); foundations, scour, cables and substation are balance of plant
    TURBINE_PHASES = {"TurbineInstallation"}

    def _vessel_fuel(phase):
        """Installation / Decommissioning leaf (MJ) of an ORBIT phase."""
        mj = INSTALLATION_ENERGY_MJ[phase]
        return {
            "per_turbine": (mj / N_TURBINES if phase in TURBINE_PHASES else None, "MJ"),
            "full_farm":   (mj,                                                   "MJ"),
            "per_FU":      (mj * FU_FACTOR,                                       "MJ"),
        }

    # DISABLED: the Transport stage is kept for ground transport (factory -> port), not
    # modelled yet. Vessel sailing port <-> site is in the Installation stage (ORBIT transit days).
    # Old sea-freight version (mass x ORBIT port -> site distance, t·km), kept for reference:
    # # =========================================================================
    # # Preliminary calculations - Transport
    # # =========================================================================

    # # Vessel travel distance: installation port -> site, from ORBIT (site.distance)
    # # (original module: max(PORT_DISTANCE_CTV_KM, PORT_DISTANCE_HLV_KM, PORT_DISTANCE_FSV_KM))
    # VESSEL_TRANSPORT_DISTANCE_KM = tech["VESSEL_TRANSPORT_DISTANCE_KM"]

    # # Turbine transport mass (kg): total of the turbine Materials leaves
    # _TRANSPORT_WT_PT_KG = sum(_pt(leaf) for comp in _T.values() for leaf in comp.values())
    # _TRANSPORT_WT_KG    = _TRANSPORT_WT_PT_KG * N_TURBINES

    # _TRANSPORT_SUB_KG = (
    #     _ff(_SUB["2.1 Monopile"]["2.1.1 Monopile Steel"])                                     +
    #     _ff(_SUB["2.2 Transitioning piece"]["2.2.1 Transitioning piece Steel"])
    # )

    # # Cable transport masses (kg): every material leaf of the array cables / export cables
    # _TRANSPORT_ARRAY_KG = sum(_ff(leaf) for name, cable in _EI.items() if "Array Cables" in name
    #                           for leaf in cable.values())
    # _TRANSPORT_EXPORT_KG = sum(_ff(leaf) for leaf in _EI["3.3 Export Cables"].values())

    # _TRANSPORT_OSS_KG = (
    #     _ff(_OSS["4.1 Steel"])                                                                +
    #     _ff(_OSS["4.2 Copper"])                                                               +
    #     _ff(_OSS["4.3 Aluminium"])                                                            +
    #     _ff(_OSS["4.4 Polyethylene"])                                                         +
    #     _ff(_OSS["4.5 Lubricating oil"])                                                      +
    #     _ff(_OSS["4.6 Cast Iron"])                                                            +
    #     _ff(_OSS["4.7 Modified organic natural materials"]["4.7.1 Kraft paper"])              +
    #     _ff(_OSS["4.7 Modified organic natural materials"]["4.7.2 Vegetable oil methyl ester"]) +
    #     _ff(_OSS["4.8 Ceramic / glass"])                                                      +
    #     _ff(_OSS["4.9 SF6 Gas"])                                                              +
    #     _ff(_OSS["4.10 Zinc alloys"])
    # )

    # _TRANSPORT_SUB_PT_KG = (
    #     _pt(_SUB["2.1 Monopile"]["2.1.1 Monopile Steel"])                                     +
    #     _pt(_SUB["2.2 Transitioning piece"]["2.2.1 Transitioning piece Steel"])
    # )

    # =========================================================================
    # Preliminary calculations - Manufacturing
    # =========================================================================
    # Processing of the materials (e.g. steel: sheet rolling), grouped by material over
    # all parts. Turbine: upscaled turbine (per turbine) + parts replaced in O&M (WOMBAT).
    # Entries 1-7: special course; 8-27: added, no process yet (null code in inventory_codes.yaml).

    def _turbine_kg(materials):
        """kg per turbine of the given turbine materials (all components)."""
        return sum(kg for mats in COMPONENT_MATERIALS_KG.values() for m, kg in mats.items() if m in materials)

    def _replaced_kg(materials):
        """kg, whole farm, of the given turbine materials replaced in O&M (WOMBAT)."""
        return sum(kg for mats in OM_REPLACED_MATERIALS_KG.values() for m, kg in mats.items() if m in materials)

    def _farm_kg(node, *materials):
        """kg, whole farm, of the leaves '<code> <material>' below a Materials node."""
        return sum(_ff(e) for name, e in _leaves(node).items() if name.split(" ", 1)[1] in materials)

    def _subst(*materials):
        """kg, whole farm, offshore + onshore substations."""
        return _farm_kg(_OSS, *materials) + _farm_kg(_ONS, *materials)

    def _array(material):
        """kg, whole farm, all array cable sizes (installed + replaced in O&M: ADDED 2026-12-14, R13)."""
        return (sum(_farm_kg(cable, material) for name, cable in _EI.items() if "Array Cables" in name)
                + sum(_farm_kg(cable, material) for cable in _OM_CABLES.values()))

    def _export(material):
        """kg, whole farm, export cables."""
        return _farm_kg(_EI["3.3 Export Cables"], material)

    def _manuf(turbine_materials, other_kg):
        """
        Manufacturing leaf: per_turbine = turbine + its O&M replacements / N_TURBINES (turbine
        only, R6); full_farm adds the other parts (substructure, cables, substations).
        """
        pt = _turbine_kg(turbine_materials) + _replaced_kg(turbine_materials) / N_TURBINES
        ff = pt * N_TURBINES + other_kg
        return {
            "per_turbine": (pt,             "kg"),
            "full_farm":   (ff,             "kg"),
            "per_FU":      (ff * FU_FACTOR, "kg"),
        }

    _SUBSTRUCTURE_STEEL_KG = (_ff(_SUB["2.1 Monopile"]["2.1.1 Monopile Steel"])
                              + _ff(_SUB["2.2 Transitioning piece"]["2.2.1 Transitioning piece Steel"]))

    # {leaf: (turbine materials, other parts kg whole farm)}
    # CHANGED 2026-12-14 (turbine material mix, user's Table B): new turbine material names; 23-27 added
    MANUFACTURING_MATERIALS = {
        "1. Steel":                       (["Steel", "Low-alloyed steel"], _SUBSTRUCTURE_STEEL_KG + _subst("Steel")),
        "2. Chromium Steel":              (["Chromium steel"],   0.0),
        "3. Copper":                      (["Cu"],               _subst("Copper")),
        "4. Cast Iron":                   (["Cast iron"],        _subst("Cast Iron")),
        "5. Polyethylene PE":             ([],                   _subst("Polyethylene")),
        "8. Electrical steel":            (["Electrical steel"], 0.0),
        "9. NdFeB":                       (["NdFeB"],            0.0),
        "10. Epoxy resin":                (["Epoxy resin"],      0.0),
        "11. Glass fibre":                (["Glass fibre"],      0.0),
        "12. Balsa":                      (["Balsa"],            0.0),
        "13. Aluminium":                  (["Aluminium"],        _subst("Aluminium")),
        "14. Zinc alloys":                ([],                   _subst("Zinc alloys")),
        "15. Kraft paper":                ([],                   _subst("Kraft paper")),
        "16. Vegetable oil methyl ester": ([],                   _subst("Vegetable oil methyl ester")),
        "17. Ceramic / glass":            ([],                   _subst("Ceramic / glass")),
        "18. Concrete":                   ([],                   _subst("Concrete")),
        "19. SF6 Gas":                    ([],                   _subst("SF6 Gas")),
        "20. Lubricating oil":            ([],                   _subst("Lubricating oil")),
        "21. Electronics and electrics":  (["Electronics"],      _subst("Electronics", "Electrics")),
        "22. Unspecified":                (["Unspecified"],      _subst("Not specified")),
        "23. Carbon fibre":               (["Carbon fibre"],     0.0),
        "24. Polymers":                   (["Polymers"],         0.0),
        "25. Paint":                      (["Paint"],            0.0),
        "26. GFRP":                       (["GFRP"],             0.0),
        "27. Transformer":                (["Transformer"],      0.0),
    }
    # Check: every turbine material (upscaling or O&M) is in a Manufacturing entry
    _manuf_turbine = {m for mats, _ in MANUFACTURING_MATERIALS.values() for m in mats}
    _manuf_missing = {m for tree in (COMPONENT_MATERIALS_KG, OM_REPLACED_MATERIALS_KG)
                      for mats in tree.values() for m, kg in mats.items() if kg > 0} - _manuf_turbine
    if _manuf_missing:
        raise ValueError(f"Turbine materials with no Manufacturing entry (inventory_masses.py > "
                         f"MANUFACTURING_MATERIALS): {sorted(_manuf_missing)}")

    MANUFACTURING = {leaf: _manuf(*spec) for leaf, spec in MANUFACTURING_MATERIALS.items()}
    MANUFACTURING["6. Inter-array cables"] = {
        "6.1 Copper":          _farm(_array("Copper")),
        "6.2 Steel":           _farm(_array("Steel")),
        "6.3 Polyethylene PE": _farm(_array("Polyethylene")),
        "6.4 Lead":            _farm(_array("Lead")),
        "6.5 Liquids/other":   _farm(_array("Liquids/other")),   # was 6.5 Glass until 2026-12-14
    }
    MANUFACTURING["7. Export Cables"] = {
        "7.1 Copper":          _farm(_export("Copper")),
        "7.2 Steel":           _farm(_export("Steel")),
        "7.3 Polyethylene PE": _farm(_export("Polyethylene")),
        "7.4 Lead":            _farm(_export("Lead")),
        "7.5 Bitumen":         _farm(_export("Bitumen")),        # ADDED 2026-12-14
    }

    # =========================================================================
    # Preliminary calculations - End of Life
    # =========================================================================
    # Mass x recovered x fraction of the treatment (config.yaml > EOL_FACTORS).

    # Flat lookup: Materials leaf name -> entry; cables: one entry per cable (all its materials)
    _MAT_FLAT = _leaves(_MAT)
    for _name, _cable in _EI.items():
        _MAT_FLAT[_name] = _farm(sum(_ff(e) for e in _cable.values())
                                 # ADDED 2026-12-14 (R13): + array cable replaced in O&M
                                 + sum(_ff(e) for e in _OM_CABLES.get(_name, {}).values()))

    def _eol(material_key, factor_id, scenario, n_interventions=0):
        """EOL mass per foundation: (full_farm mass / N_TURBINES) x (1 + n_interventions/N_TURBINES) x recovered x scenario fraction."""
        pt_mass = _ff(_MAT_FLAT[material_key]) / N_TURBINES
        return pt_mass * (1 + n_interventions / N_TURBINES) * EOL_FACTORS[factor_id]["recovered"] * EOL_FACTORS[factor_id][scenario]

    def _eol_ff(material_key, factor_id, scenario):
        """Full-farm EOL mass: full_farm_mass x recovered x scenario fraction."""
        return _ff(_MAT_FLAT[material_key]) * EOL_FACTORS[factor_id]["recovered"] * EOL_FACTORS[factor_id][scenario]

    def _eol_farm(material_key, factor_id, scenario):
        """End of life leaf for a whole-farm material."""
        return _farm(_eol_ff(material_key, factor_id, scenario))

    _NO_MASS = {"per_turbine": (None, "kg"), "full_farm": (None, "kg"), "per_FU": (None, "kg")}

    def _eol_rock(scenario):
        """
        ADDED 2026-12-14 (R10): End of life leaf of the scour protection rock (factor 14,
        config.yaml). No mass while the factor values are blank (to be filled by the user).
        """
        f = EOL_FACTORS[14]
        if f["recovered"] is None or f[scenario] is None:
            return _NO_MASS
        return _bop(_eol("2.3.1 Scour protection Rock", 14, scenario))

    def _bop(kg):
        """End of life leaf for a balance-of-plant mass given per foundation: no per_turbine value (R6)."""
        return _farm(kg * N_TURBINES)

    def _eol_turbine_factor(lca_component, material):
        """EOL factor id of a turbine material (config.yaml > EOL_TURBINE_FACTORS)."""
        by_component = EOL_TURBINE_FACTORS["by_component"].get(lca_component, {})
        return by_component.get(material, EOL_TURBINE_FACTORS["by_material"][material])

    def _eol_turbine_kg(lca_component, base):
        """kg per turbine of a Materials leaf: upscaled turbine + O&M replacements."""
        return _pt(_T[lca_component][base]) + _pt(_OM_T[lca_component][base])

    def _eol_turbine_leaves():
        """
        '1. Wind Turbine' end of life, built from inventory_codes.yaml: leaves
        '<Materials leaf> Recycling|Incineration|Landfill'. Check (ValueError): every
        turbine material with mass and a treatment fraction > 0 has its leaf.
        """
        tree, covered = {}, set()
        for lca_component, leaves in ((_codes.get("End of life") or {}).get(TURBINE_KEY) or {}).items():
            tree[lca_component] = {}
            for leaf in (leaves or {}):
                base, _, treatment = leaf.rpartition(" ")
                if treatment not in EOL_TREATMENTS or base not in _T.get(lca_component, {}):
                    raise ValueError(f"inventory_codes.yaml > End of life: leaf '{leaf}' is not "
                                     "'<Materials leaf> Recycling|Incineration|Landfill'")
                f = EOL_FACTORS[_eol_turbine_factor(lca_component, leaf_material(lca_component, base) or "rest")]
                kg = _eol_turbine_kg(lca_component, base) * f["recovered"] * f[EOL_TREATMENTS[treatment]]
                tree[lca_component][leaf] = _scopes(kg)
                covered.add((lca_component, base, treatment))
        missing = []
        for lca_component, leaves in _T.items():
            for base in leaves:
                if _eol_turbine_kg(lca_component, base) <= 0:
                    continue
                f = EOL_FACTORS[_eol_turbine_factor(lca_component, leaf_material(lca_component, base) or "rest")]
                missing += [f"{lca_component} > {base} {t}" for t, key in EOL_TREATMENTS.items()
                            if f[key] > 0 and (lca_component, base, t) not in covered]
        if missing:
            raise ValueError("Turbine materials with no End of life leaf (add them to inventory_codes.yaml > "
                             "End of life > '1. Wind Turbine', code may be null):\n  " + "\n  ".join(missing))
        return tree

    INVENTORY_MASSES = {

        "Materials": _MAT,

        # =========================================================================
        # OPERATION AND MAINTENANCE — turbine materials replaced (WOMBAT replacements
        # x replacement_mapping), same leaves and codes as Materials > 1. Wind Turbine.
        # per_turbine = whole farm / N_TURBINES. Vessel fuel: WOMBAT vessel hours (MJ, whole farm); no
        # per_turbine value, because WOMBAT also maintains the cables and the substation and its vessel
        # hours are not split by system (R6).
        # =========================================================================
        "Operation and Maintenance": {
            "1. Vessel Fuel": {
                leaf: {
                    "per_turbine": (None,                 "MJ"),
                    "full_farm":   (mj,                   "MJ"),
                    "per_FU":      (mj * FU_FACTOR,       "MJ"),
                }
                for leaf, mj in OM_FUEL_MJ.items()
            },
            "2. Material Replacements": {
                "2.1 Wind Turbine": _OM_T,
                # ADDED 2026-12-14 (R13): array cable sections replaced (WOMBAT), whole farm; no per_turbine (R6)
                "2.2 Array Cables": _OM_CABLES,
            },
        },

        # =========================================================================
        # MANUFACTURING — processing of the materials (see MANUFACTURING_MATERIALS)
        # =========================================================================
        "Manufacturing": MANUFACTURING,

        # DISABLED: Transport = ground transport (factory -> port), not modelled yet;
        # port <-> site sailing is in Installation. Old sea-freight version kept for reference:
        # # =========================================================================
        # # TRANSPORT
        # # =========================================================================
        # "Transport": {
        #     "1. Wind Turbine": {
        #         "per_turbine": (_TRANSPORT_WT_PT_KG  * VESSEL_TRANSPORT_DISTANCE_KM / TON_TO_KG,                    "metric ton*km"),
        #         "full_farm":   (_TRANSPORT_WT_KG     * VESSEL_TRANSPORT_DISTANCE_KM / TON_TO_KG,                    "metric ton*km"),
        #         "per_FU":      (_TRANSPORT_WT_KG     * VESSEL_TRANSPORT_DISTANCE_KM / TON_TO_KG * FU_FACTOR,        "metric ton*km"),
        #     },
        #     "2. Substructure": {
        #         "per_turbine": (_TRANSPORT_SUB_PT_KG * VESSEL_TRANSPORT_DISTANCE_KM / TON_TO_KG,                    "metric ton*km"),
        #         "full_farm":   (_TRANSPORT_SUB_KG    * VESSEL_TRANSPORT_DISTANCE_KM / TON_TO_KG,                    "metric ton*km"),
        #         "per_FU":      (_TRANSPORT_SUB_KG    * VESSEL_TRANSPORT_DISTANCE_KM / TON_TO_KG * FU_FACTOR,        "metric ton*km"),
        #     },
        #     "3.1 Array Cables": {
        #         "per_turbine": (None,                                                                             "metric ton*km"),
        #         "full_farm":   (_TRANSPORT_ARRAY_KG * VESSEL_TRANSPORT_DISTANCE_KM / TON_TO_KG,                  "metric ton*km"),
        #         "per_FU":      (_TRANSPORT_ARRAY_KG * VESSEL_TRANSPORT_DISTANCE_KM / TON_TO_KG * FU_FACTOR,      "metric ton*km"),
        #     },
        #     "3.2 Export Cables": {
        #         "per_turbine": (None,                                                                             "metric ton*km"),
        #         "full_farm":   (_TRANSPORT_EXPORT_KG * VESSEL_TRANSPORT_DISTANCE_KM / TON_TO_KG,                 "metric ton*km"),
        #         "per_FU":      (_TRANSPORT_EXPORT_KG * VESSEL_TRANSPORT_DISTANCE_KM / TON_TO_KG * FU_FACTOR,     "metric ton*km"),
        #     },
        #     "3.3 Offshore Substation": {
        #         "per_turbine": (None,                                                                             "metric ton*km"),
        #         "full_farm":   (_TRANSPORT_OSS_KG   * VESSEL_TRANSPORT_DISTANCE_KM / TON_TO_KG,                  "metric ton*km"),
        #         "per_FU":      (_TRANSPORT_OSS_KG   * VESSEL_TRANSPORT_DISTANCE_KM / TON_TO_KG * FU_FACTOR,      "metric ton*km"),
        #     },
        # },

        # =========================================================================
        # INSTALLATION — vessel fuel per ORBIT installation phase
        # (original module: one leaf "1. Total Vessel Fuel Consumption")
        # =========================================================================
        "Installation": {leaf: _vessel_fuel(phase) for phase, leaf in INSTALLATION_LEAVES.items()},

        # # =========================================================================
        # # OPERATION
        # # =========================================================================
        # "Operation and Maintenance": {
        #         "1. Routine Maintenance and Inspection": {
        #             "1.1 CTV Vessel Operation and Maintenance": {
        #                 "per_turbine": (None, "MJ"),
        #                 "full_farm":   ((VESSEL_HOURS_BY_TYPE["CTV"] / LIFETIME_YEARS)
        #                                 * (  VESSEL_PARAMETERS["CTV"]["fuel_use_transiting_l_per_h"] * VESSEL_PARAMETERS["CTV"]["fraction_transiting"]
        #                                    + VESSEL_PARAMETERS["CTV"]["fuel_use_loitering_l_per_h"]  * VESSEL_PARAMETERS["CTV"]["fraction_loitering"])
        #                                 * VESSEL_PARAMETERS["CTV"]["energy_content_fuel_MJ_per_kg"]
        #                                 * VESSEL_PARAMETERS["CTV"]["density_kg_per_L"]
        #                                 * LIFETIME_YEARS,                   "MJ"),
        #                 "per_FU":      ((VESSEL_HOURS_BY_TYPE["CTV"] / LIFETIME_YEARS)
        #                                 * (  VESSEL_PARAMETERS["CTV"]["fuel_use_transiting_l_per_h"] * VESSEL_PARAMETERS["CTV"]["fraction_transiting"]
        #                                    + VESSEL_PARAMETERS["CTV"]["fuel_use_loitering_l_per_h"]  * VESSEL_PARAMETERS["CTV"]["fraction_loitering"])
        #                                 * VESSEL_PARAMETERS["CTV"]["energy_content_fuel_MJ_per_kg"]
        #                                 * VESSEL_PARAMETERS["CTV"]["density_kg_per_L"]
        #                                 * LIFETIME_YEARS * FU_FACTOR,       "MJ"),
        #             },
        #             "1.2 LCN Vessel Operation and Maintenance": {
        #                 "per_turbine": (None, "MJ"),
        #                 "full_farm":   ((VESSEL_HOURS_BY_TYPE["LCN"] / LIFETIME_YEARS)
        #                                 * (  VESSEL_PARAMETERS["LLCN"]["fuel_use_transiting_l_per_h"] * VESSEL_PARAMETERS["LLCN"]["fraction_transiting"]
        #                                    + VESSEL_PARAMETERS["LLCN"]["fuel_use_loitering_l_per_h"]  * VESSEL_PARAMETERS["LLCN"]["fraction_loitering"])
        #                                 * VESSEL_PARAMETERS["LLCN"]["energy_content_fuel_MJ_per_kg"]
        #                                 * VESSEL_PARAMETERS["LLCN"]["density_kg_per_L"]
        #                                 * LIFETIME_YEARS,                   "MJ"),
        #                 "per_FU":      ((VESSEL_HOURS_BY_TYPE["LCN"] / LIFETIME_YEARS)
        #                                 * (  VESSEL_PARAMETERS["LLCN"]["fuel_use_transiting_l_per_h"] * VESSEL_PARAMETERS["LLCN"]["fraction_transiting"]
        #                                    + VESSEL_PARAMETERS["LLCN"]["fuel_use_loitering_l_per_h"]  * VESSEL_PARAMETERS["LLCN"]["fraction_loitering"])
        #                                 * VESSEL_PARAMETERS["LLCN"]["energy_content_fuel_MJ_per_kg"]
        #                                 * VESSEL_PARAMETERS["LLCN"]["density_kg_per_L"]
        #                                 * LIFETIME_YEARS * FU_FACTOR,       "MJ"),
        #             },
        #         },
        #         "2. Material Replacements": {
        #             # TODO v2: turbine replacements for the upscaling components
        #             # (original module: Special Course - LCA/winpact/LCA_module)
        #             "2.1 Wind Turbine": {},
        #             "2.2 Substructure": {
        #                 "2.2.1 Monopile": {
        #                     "2.2.1.1 Monopile Steel": {
        #                         "per_turbine": (None, "kg"),
        #                         "full_farm":   (_pt(_SUB["2.1 Monopile"]["2.1.1 Monopile Steel"]) * ZERO_INTERVENTIONS, "kg"),
        #                         "per_FU":      (_pt(_SUB["2.1 Monopile"]["2.1.1 Monopile Steel"]) * ZERO_INTERVENTIONS * FU_FACTOR, "kg"),
        #                     },
        #                 },
        #                 "2.2.2 Transitioning piece": {
        #                     "2.2.2.1 Transitioning piece Steel": {
        #                         "per_turbine": (0, "kg"),
        #                         "full_farm":   (_pt(_SUB["2.2 Transitioning piece"]["2.2.1 Transitioning piece Steel"]) * ZERO_INTERVENTIONS, "kg"),
        #                         "per_FU":      (_pt(_SUB["2.2 Transitioning piece"]["2.2.1 Transitioning piece Steel"]) * ZERO_INTERVENTIONS * FU_FACTOR, "kg"),
        #                     },
        #                 },
        #             },
        #         },
        #     },
        # =========================================================================
        # DECOMMISSIONING — mirror of the installation (decision 2026-12-09, S2): the same
        # vessel fuel per ORBIT phase as Installation (whole farm, MJ)
        # =========================================================================
        "Decommissioning": {leaf: _vessel_fuel(phase) for phase, leaf in DECOMMISSIONING_LEAVES.items()},

        # # =========================================================================
        # # DECOMMISSIONING — original module (special course), kept for reference
        # # =========================================================================
        # "Decommissioning": {
        #     "1. Total Vessel Fuel Consumption": {
        #         "per_turbine": (None,                                           "MJ"),
        #         "full_farm":   (INSTALLATION_ENERGY_TOTAL_MJ,                   "MJ"),
        #         "per_FU":      (INSTALLATION_ENERGY_TOTAL_MJ * FU_FACTOR,       "MJ"),
        #     },
        # },

        # =========================================================================
        # END OF LIFE — recovered mass x treatment fraction (config.yaml > EOL_FACTORS).
        # Leaves added in the thesis have a null code in inventory_codes.yaml.
        # =========================================================================
        "End of life": {
            "1. Wind Turbine": _eol_turbine_leaves(),
            # Substructure: balance of plant, no per_turbine value (R6)
            "2. Substructure": {
                # Factor 11 (80 % left in the seabed) as in the special course; factor 9 is 'Monopile (32 %)'
                "2.1 Monopile": {
                    "2.1.1 Monopile Steel Recycling":            _bop(_eol("2.1.1 Monopile Steel",            11, "recycled")),
                    "2.1.1 Monopile Steel Landfill":             _bop(_eol("2.1.1 Monopile Steel",            11, "landfill")),
                },
                "2.2 Transitioning piece": {
                    "2.2.1 Transitioning piece Steel Recycling": _bop(_eol("2.2.1 Transitioning piece Steel", 1, "recycled")),
                    "2.2.1 Transitioning piece Steel Landfill":  _bop(_eol("2.2.1 Transitioning piece Steel", 1, "landfill")),
                },
                # ADDED 2026-12-14 (R10): scour protection rock, factor 14 and codes to fill
                "2.3 Scour protection": {
                    "2.3.1 Scour protection Rock Recycling":     _eol_rock("recycled"),
                    "2.3.1 Scour protection Rock Landfill":      _eol_rock("landfill"),
                },
            },
            # Cables (ORBIT sizes): whole cable, factor 8; array cables + the sections replaced in O&M (R13)
            "3. Electrical Infrastructure": {name: _eol_farm(name, 8, "recycled") for name in _EI},
            "4. Offshore Substation": {
                "4.1 Offshore Substation Steel Recycling":              _eol_farm("4.1 Steel", 3, "recycled"),
                "4.1 Offshore Substation Steel Landfill":               _eol_farm("4.1 Steel", 3, "landfill"),
                "4.2 Offshore Substation Copper Recycling":             _eol_farm("4.2 Copper", 3, "recycled"),
                "4.2 Offshore Substation Copper Landfill":              _eol_farm("4.2 Copper", 3, "landfill"),
                "4.3 Offshore Substation Aluminium Recycling":          _eol_farm("4.3 Aluminium", 3, "recycled"),
                "4.3 Offshore Substation Aluminium Landfill":           _eol_farm("4.3 Aluminium", 3, "landfill"),
                "4.4 Offshore Substation Polyethylene Incineration":    _eol_farm("4.4 Polyethylene", 6, "incineration"),
                "4.4 Offshore Substation Polyethylene Landfill":        _eol_farm("4.4 Polyethylene", 6, "landfill"),
                "4.5 Offshore Substation Lubricating Oil Incineration": _eol_farm("4.5 Lubricating oil", 5, "incineration"),
                "4.6 Offshore Substation Cast Iron Recycling":          _eol_farm("4.6 Cast Iron", 3, "recycled"),
                "4.6 Offshore Substation Cast Iron Landfill":           _eol_farm("4.6 Cast Iron", 3, "landfill"),
                "4.7 Modified Organic Natural Materials": {
                    "4.7.1 Kraft Paper":                                _NO_MASS,   # no factor (special course)
                    "4.7.2 Vegetable Oil Methyl Ester Incineration":    _eol_farm("4.7.2 Vegetable oil methyl ester", 5, "incineration"),
                },
                "4.8 Offshore Substation Ceramic / Glass Landfill":     _eol_farm("4.8 Ceramic / glass", 13, "landfill"),
                "4.9 Offshore Substation SF6 Gas":                      _NO_MASS,   # no factor (special course)
                "4.10 Offshore Substation Zinc Alloys Recycling":       _eol_farm("4.10 Zinc alloys", 3, "recycled"),
                "4.10 Offshore Substation Zinc Alloys Landfill":        _eol_farm("4.10 Zinc alloys", 3, "landfill"),
                # Added (not in the special course): factors as the same material elsewhere / 7 other materials
                "4.11 Offshore Substation Concrete Recycling":          _eol_farm("4.11 Concrete", 12, "recycled"),
                "4.11 Offshore Substation Concrete Landfill":           _eol_farm("4.11 Concrete", 12, "landfill"),
                "4.12 Offshore Substation Electronics Landfill":        _eol_farm("4.12 Electronics", 7, "landfill"),
                "4.13 Offshore Substation Electrics Landfill":          _eol_farm("4.13 Electrics", 7, "landfill"),
                "4.14 Offshore Substation Not Specified Landfill":      _eol_farm("4.14 Not specified", 7, "landfill"),
            },
            "5. Onshore Substation": {
                "5.1 Onshore Substation Steel Recycling":               _eol_farm("5.1 Steel", 3, "recycled"),
                "5.1 Onshore Substation Steel Landfill":                _eol_farm("5.1 Steel", 3, "landfill"),
                "5.2 Onshore Substation Copper Recycling":              _eol_farm("5.2 Copper", 3, "recycled"),
                "5.2 Onshore Substation Copper Landfill":               _eol_farm("5.2 Copper", 3, "landfill"),
                "5.3 Onshore Substation Aluminium Recycling":           _eol_farm("5.3 Aluminium", 3, "recycled"),
                "5.3 Onshore Substation Aluminium Landfill":            _eol_farm("5.3 Aluminium", 3, "landfill"),
                "5.4 Onshore Substation Polyethylene Incineration":     _eol_farm("5.4 Polyethylene", 4, "incineration"),
                "5.4 Onshore Substation Polyethylene Landfill":         _eol_farm("5.4 Polyethylene", 4, "landfill"),
                "5.5 Onshore Substation Lubricating Oil Incineration":  _eol_farm("5.5 Lubricating oil", 5, "incineration"),
                "5.6 Onshore Substation Cast Iron Recycling":           _eol_farm("5.6 Cast Iron", 3, "recycled"),
                "5.6 Onshore Substation Cast Iron Landfill":            _eol_farm("5.6 Cast Iron", 3, "landfill"),
                "5.7 Modified Organic Natural Materials": {
                    "5.7.1 Kraft Paper":                                _NO_MASS,   # no factor (special course)
                    "5.7.2 Vegetable Oil Methyl Ester Incineration":    _eol_farm("5.7.2 Vegetable oil methyl ester", 5, "incineration"),
                },
                "5.8 Onshore Substation Ceramic / Glass Landfill":      _eol_farm("5.8 Ceramic / glass", 13, "landfill"),
                "5.9 Onshore Substation SF6 Gas":                       _NO_MASS,   # no factor (special course)
                "5.10 Onshore Substation Concrete Landfill":            _eol_farm("5.10 Concrete", 12, "landfill"),
                # Added (not in the special course): factors as the same material elsewhere / 7 other materials
                "5.10 Onshore Substation Concrete Recycling":           _eol_farm("5.10 Concrete", 12, "recycled"),
                "5.11 Onshore Substation Zinc Alloys Recycling":        _eol_farm("5.11 Zinc alloys", 3, "recycled"),
                "5.11 Onshore Substation Zinc Alloys Landfill":         _eol_farm("5.11 Zinc alloys", 3, "landfill"),
                "5.12 Onshore Substation Electronics Landfill":         _eol_farm("5.12 Electronics", 7, "landfill"),
                "5.13 Onshore Substation Electrics Landfill":           _eol_farm("5.13 Electrics", 7, "landfill"),
                "5.14 Onshore Substation Not Specified Landfill":       _eol_farm("5.14 Not specified", 7, "landfill"),
            },
        },
    }

    # =========================================================================
    # Check: no upscaling mass lost
    # =========================================================================
    _check_upscaling_coverage(COMPONENT_MATERIALS_KG, _used)
    _check_upscaling_coverage(_om_per_turbine, _om_used)

    return INVENTORY_MASSES


# =============================================================================
# Module-level inventory (used by lca_analysis.ipynb)
# =============================================================================
# Built from the exported file of the smallest target power
INVENTORY_MASSES = build_inventory_masses(next(iter(load_technical_outputs().values())))
