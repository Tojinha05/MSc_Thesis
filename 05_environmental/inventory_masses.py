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
# technical_output; offshore and onshore substations: Kröhnert et al. (2025) shares in config.yaml x
# ORBIT offshore mass / literature onshore mass, CHANGED 2026-12-15), Manufacturing
# (processing of the materials, grouped by material; turbine parts and array cables replaced
# in O&M included), Installation (ORBIT vessel days, transit included, x fuel rate), Operation
# and Maintenance (WOMBAT: vessel fuel, turbine materials replaced and, ADDED 2026-12-14 (R13),
# array cable sections replaced) and End of life (recovered mass x recycling / incineration /
# landfill fractions, config.yaml > EOL_RECIPES; replaced parts included).
# Decommissioning (vessels): a mirror of the Installation (same fuel per ORBIT phase; decision
# 2026-12-09), except scour protection, which stays on the seabed (R29, 2027-01-01). Transport (ADDED 2026-12-29, T1): component manufacturer -> installation port, truck and
# ship (config.yaml > TRANSPORT_DISTANCES_KM); the old sea-freight version stays commented out ("DISABLED").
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

# End of life: named recipes (fractions) and the recipe of each part
# (CHANGED 2026-12-23, R25: were numeric factor ids, EOL_FACTORS / EOL_TURBINE_FACTORS)
EOL_RECIPES                    = _cfg["EOL_RECIPES"]
EOL_ASSIGNMENT                 = _cfg["EOL_ASSIGNMENT"]
# (original module: INSTALLATION_ACTIVITIES = _cfg["INSTALLATION_ACTIVITIES"], [t/day, days] per
#  activity; replaced by ORBIT vessel days per phase x fuel rate per phase)
# Installation fuel: energy content and vessel time counted (the fuel rate per
# vessel comes from 01_inputs through technical_output)
# CHANGED 2026-12-31 (R23): density and energy content per fuel type (MGO, HFO) instead of one
# ENERGY_CONTENT_FUEL_MJ_PER_KG (42.7) and FUEL_DENSITY_KG_PER_L (0.84) for all vessels
FUELS                          = _cfg["FUELS"]
INSTALLATION_FUEL_TIME         = _cfg["INSTALLATION_FUEL_TIME"]
# Cable material fractions (lengths, kg/m and export mass come from ORBIT through technical_output)
CABLE_FRACTION_COPPER          = _cfg["CABLE_FRACTION_COPPER"]
CABLE_FRACTION_POLYETHYLENE    = _cfg["CABLE_FRACTION_POLYETHYLENE"]
CABLE_FRACTION_LEAD            = _cfg["CABLE_FRACTION_LEAD"]
CABLE_FRACTION_STEEL           = _cfg["CABLE_FRACTION_STEEL"]
CABLE_FRACTION_LIQUIDS_OTHER   = _cfg["CABLE_FRACTION_LIQUIDS_OTHER"]   # was CABLE_FRACTION_GLASS until 2026-12-14
# CHANGED 2026-12-15 (user decision): substations from Kröhnert et al. (2025), 740 MW: material shares
# (offshore: x ORBIT mass from technical_output; onshore: x ONS_TOTAL_MASS_T). Was: OSS_* / ONS_*
# special course tonnages (1,000 MW).
SUBSTATION_MATERIAL_SHARES     = _cfg["SUBSTATION_MATERIAL_SHARES"]
# ADDED 2026-12-15: turbine materials with an ecoinvent process per m3 (kg -> m3 with this density)
MATERIAL_DENSITY_KG_PER_M3     = _cfg.get("MATERIAL_DENSITY_KG_PER_M3") or {}
ONS_TOTAL_MASS_T               = _cfg["ONS_TOTAL_MASS_T"]
TRANSPORT_DISTANCES_KM         = _cfg["TRANSPORT_DISTANCES_KM"]   # ADDED 2026-12-29 (T1)
# Substation material of each Materials leaf "<code> <material>" (same names in inventory_codes.yaml)
# CHANGED 2026-12-25 (L1, part 2): array cable leaves for every size of the 132 kV ABB (2010) cables
# (any size ORBIT may pick; sizes not used have 0 kg). Leaf names without the voltage, so the 66 kV
# ORBIT cables (185 / 630 mm2, thesis_layout > array_cables > method: orbit) use the same leaves.
# Was until 2026-12-25: 3.1 Array Cables 185mm2 (66kV), 3.2 Array Cables 630mm2 (66kV), 3.3 Export Cables.
ARRAY_CABLE_SIZES_MM2 = (185, 240, 300, 400, 500, 630, 800, 1000)
ARRAY_CABLE_LEAF = {s: f"3.{i} Array Cables {s}mm2" for i, s in enumerate(ARRAY_CABLE_SIZES_MM2, 1)}
EXPORT_CABLES_NO  = f"3.{len(ARRAY_CABLE_SIZES_MM2) + 1}"                  # 3.9
EXPORT_CABLES_KEY = f"{EXPORT_CABLES_NO} Export Cables"
# Array cable materials (Struthers et al. 2023, config.yaml fractions): leaf suffix -> fraction
ARRAY_CABLE_MATERIALS = ("Copper", "Polyethylene", "Lead", "Steel", "Liquids/other")

SUBSTATION_LEAVES = {"Low-alloyed steel": "1", "Copper": "2", "Aluminium": "3",
                     "Oil": "4", "Ceramics": "5", "Other": "6"}
EXPORT_CABLE_FRACTIONS         = _cfg["EXPORT_CABLE_FRACTIONS"]
# O&M vessel fuel: which WOMBAT activities burn fuel (rates and fuel type from technical_output)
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

# (REMOVED 2026-12-15: ORGANIC_KRAFT_PAPER_FRACTION 0.91 / ORGANIC_VEGETAL_OIL_FRACTION 0.09, split of the
#  special course substation organic materials; the Kröhnert et al. (2025) substations have none)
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

# ADDED 2027-01-01 (R29, user): phases left out of the decommissioning mirror (0 MJ). Scour protection
# stays on the seabed: no removal, no vessel time and no waste treatment (Kröhnert et al. 2025,
# Sect. 3.5, pp. 32-33, as in the DETECT toolchain: Kainz 2025; Milne et al. 2021).
DECOMMISSIONING_NOT_REMOVED = {"ScourProtectionInstallation"}

# End of life treatments: leaf name suffix in inventory_codes.yaml -> EOL_RECIPES key
EOL_TREATMENTS = {"Recycling": "recycled", "Incineration": "incineration", "Landfill": "landfill"}


def _check_eol_config():
    """
    ADDED 2026-12-23 (R25): config.yaml end of life check (ValueError). Each recipe has
    recovered in [0, 1] and recycled + incineration + landfill = 1 (or all blank), and
    every name in EOL_ASSIGNMENT is a recipe.
    """
    errors = []
    for name, r in EOL_RECIPES.items():
        values = [r.get(k) for k in ("recovered", *EOL_TREATMENTS.values())]
        if all(v is None for v in values):
            continue                                       # blank recipe (to fill): no mass
        if any(v is None for v in values):
            errors.append(f"{name}: partly blank")
        elif not 0 <= r["recovered"] <= 1:
            errors.append(f"{name}: recovered {r['recovered']} not in [0, 1]")
        elif abs(sum(r[k] for k in EOL_TREATMENTS.values()) - 1) > 1e-9:
            errors.append(f"{name}: recycled + incineration + landfill = "
                          f"{sum(r[k] for k in EOL_TREATMENTS.values()):g}, not 1")
    a = EOL_ASSIGNMENT
    used = [*a["turbine"]["by_material"].values(),
            *(v for d in a["turbine"]["by_component"].values() for v in d.values()),
            *a["substructure"].values(), a["cables"], *a["substations"].values()]
    errors += [f"EOL_ASSIGNMENT uses '{u}', not in EOL_RECIPES" for u in sorted(set(used)) if u not in EOL_RECIPES]
    if errors:
        raise ValueError("config.yaml > End of life:\n  " + "\n  ".join(errors))


_check_eol_config()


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


def turbine_components(block):
    """
    ADDED 2026-12-17: {component: leaves} of a '1. Wind Turbine' block, which is grouped as
    '1.<n> <Group>' > '1.<n>.<m> <Component>' > leaves (1.1 Rotor, 1.2 Nacelle, 1.3 Tower;
    full path codes since 2026-12-19, R24).
    Group lines only hold components: every calculation is per component.
    """
    return {c: leaves for comps in (block or {}).values() for c, leaves in (comps or {}).items()}


def leaf_material(lca_component, leaf):
    """
    Material of a turbine leaf, read from its name "<code> <short name> <material>",
    with short name = component name without its code and "(...)"
    (e.g. "1.2.5.8 Generator Stator Electrical steel" -> "Electrical steel").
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
    # CHANGED 2026-12-25 (L1): every size of ARRAY_CABLE_SIZES_MM2 (0 if not in technical_output)
    ARRAY_CABLE_LENGTH_KM = {s: tech.get(f"ARRAY_CABLE_{s}MM2_LENGTH_KM", 0.0) for s in ARRAY_CABLE_SIZES_MM2}
    CABLE_KGM             = {s: tech.get(f"CABLE_KGM_{s}MM2", 0.0) for s in ARRAY_CABLE_SIZES_MM2}
    EXPORT_CABLE_MASS_T             = tech["EXPORT_CABLE_MASS_T"]
    # ADDED 2026-12-15: offshore substation(s), whole farm, t (ORBIT ElectricalDesign: topside + substructure)
    OSS_TOTAL_MASS_T                = tech["OSS_TOTAL_MASS_T"]
    # ADDED 2026-12-14 (R13): array cable km replaced in O&M (WOMBAT, one whole section per
    # replacement), whole farm, lifetime; 0 in technical outputs written before this addition
    OM_REPLACED_ARRAY_CABLE_KM = {s: tech.get(f"OM_REPLACED_ARRAY_CABLE_{s}MM2_KM", 0.0) for s in ARRAY_CABLE_SIZES_MM2}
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
        # CHANGED 2026-12-17: grouped as in inventory_codes.yaml ('1.1 Rotor' > '1.1.1 Blades' > leaves)
        for group, components in _codes["Materials"][TURBINE_KEY].items():
            tree[group] = {}
            for lca_component, leaves in (components or {}).items():
                materials = {leaf: leaf_material(lca_component, leaf) for leaf in (leaves or {})}
                comp = {leaf: _leaf(materials_kg, used, lca_component, m)
                        for leaf, m in materials.items() if m}
                # '<code>.x' leaves last: they take what the material leaves did not read
                comp.update({leaf: _leaf_rest(materials_kg, used, lca_component)
                             for leaf, m in materials.items() if not m})
                tree[group][lca_component] = {leaf: comp[leaf] for leaf in materials}   # codes order
        return tree

    # O&M vessel fuel (MJ, whole farm, lifetime): WOMBAT hours per vessel and activity x
    # fuel rate (sailing / working, l/h) x kg/l x MJ/kg of the vessel's fuel (FUELS; CHANGED 2026-12-31,
    # R23); activities in OM_FUEL_EXCLUDED burn none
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
            rates = OM_VESSEL_FUEL_L_PER_H[vtype]
            # CHANGED 2026-12-15 (R14): no standby rate (all but the heavy lift vessel) -> working rate
            l_per_h = rates.get(OM_FUEL_ACTIVITIES[activity], rates["working"])
            fuel = FUELS[rates["fuel"]]
            OM_FUEL_MJ[OM_FUEL_LEAVES[vtype]] += h * l_per_h * fuel["density_kg_per_l"] * fuel["energy_MJ_per_kg"]

    # O&M material replacements (WOMBAT): whole farm, lifetime -> kg per turbine equivalent
    OM_REPLACED_MATERIALS_KG = tech.get("OM_REPLACED_MATERIALS_KG", {})
    _om_per_turbine = {c: {m: kg / N_TURBINES for m, kg in mats.items()}
                       for c, mats in OM_REPLACED_MATERIALS_KG.items()}
    _om_used = set()

    def _array_cable(i, size):
        """
        CHANGED 2026-12-25 (L1): Materials leaves of one array cable size (was written out for 185 and
        630 mm2): length (km) x 1000 (m/km, written TON_TO_KG) x kg/m x material fraction (config.yaml).
        """
        fraction = {"Copper": CABLE_FRACTION_COPPER, "Polyethylene": CABLE_FRACTION_POLYETHYLENE,
                    "Lead": CABLE_FRACTION_LEAD, "Steel": CABLE_FRACTION_STEEL,
                    "Liquids/other": CABLE_FRACTION_LIQUIDS_OTHER}
        kg = ARRAY_CABLE_LENGTH_KM[size] * TON_TO_KG * CABLE_KGM[size]
        return {f"3.{i}.{k} {m}": {"per_turbine": (None, "kg"),
                                   "full_farm":   (kg * fraction[m], "kg"),
                                   "per_FU":      (kg * fraction[m] * FU_FACTOR, "kg")}
                for k, m in enumerate(ARRAY_CABLE_MATERIALS, 1)}

    def _substation_leaf(total_t, share):
        """ADDED 2026-12-15: whole-farm substation material = substation mass (t) x share; no per_turbine (R6)."""
        kg = total_t * share * TON_TO_KG
        return {"per_turbine": (None, "kg"), "full_farm": (kg, "kg"), "per_FU": (kg * FU_FACTOR, "kg")}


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
            # placement is in Installation (2. Scour Protection Installation, vessel fuel). CHANGED 2027-01-01
            # (R29): it stays on the seabed (Kröhnert et al. 2025, Sect. 3.5): no decommissioning vessel fuel and
            # recovered = 0 in recipe scour_rock (no end-of-life mass). Cost in the ORBIT balance of plant (06_economic).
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
        # km x 1000 (m/km, written TON_TO_KG) x kg/m = kg. One leaf per ABB size (0 kg if not used).
        # Export cables: total mass (t) x material fraction (config.yaml > EXPORT_CABLE_FRACTIONS).
        # LIMITATION (R18, 2026-12-14): ORBIT's export cable length includes the onshore section landfall ->
        # onshore substation (landfall > interconnection_distance, 1.8 km per cable since 2026-12-22, was 3);
        # it is counted here as subsea cable (armour, lead sheath), although a land cable is lighter
        # (2 cables x 1.8 km x 104 t/km ~ 375 t; user decision 2026-12-22: keep it as sea cable).
        "3. Electrical Infrastructure": {
            **{ARRAY_CABLE_LEAF[s]: _array_cable(i, s) for i, s in enumerate(ARRAY_CABLE_SIZES_MM2, 1)},
            EXPORT_CABLES_KEY: {
                f"{EXPORT_CABLES_NO}.1 Copper": {
                    "per_turbine": (None, "kg"),
                    "full_farm":   (EXPORT_CABLE_MASS_T * TON_TO_KG * EXPORT_CABLE_FRACTIONS["Copper"], "kg"),
                    "per_FU":      (EXPORT_CABLE_MASS_T * TON_TO_KG * EXPORT_CABLE_FRACTIONS["Copper"] * FU_FACTOR, "kg"),
                },
                f"{EXPORT_CABLES_NO}.2 Lead": {
                    "per_turbine": (None, "kg"),
                    "full_farm":   (EXPORT_CABLE_MASS_T * TON_TO_KG * EXPORT_CABLE_FRACTIONS["Lead"], "kg"),
                    "per_FU":      (EXPORT_CABLE_MASS_T * TON_TO_KG * EXPORT_CABLE_FRACTIONS["Lead"] * FU_FACTOR, "kg"),
                },
                f"{EXPORT_CABLES_NO}.3 Steel": {
                    "per_turbine": (None, "kg"),
                    "full_farm":   (EXPORT_CABLE_MASS_T * TON_TO_KG * EXPORT_CABLE_FRACTIONS["Steel"], "kg"),
                    "per_FU":      (EXPORT_CABLE_MASS_T * TON_TO_KG * EXPORT_CABLE_FRACTIONS["Steel"] * FU_FACTOR, "kg"),
                },
                f"{EXPORT_CABLES_NO}.4 Polyethylene": {   # PP/PE
                    "per_turbine": (None, "kg"),
                    "full_farm":   (EXPORT_CABLE_MASS_T * TON_TO_KG * EXPORT_CABLE_FRACTIONS["Polyethylene"], "kg"),
                    "per_FU":      (EXPORT_CABLE_MASS_T * TON_TO_KG * EXPORT_CABLE_FRACTIONS["Polyethylene"] * FU_FACTOR, "kg"),
                },
                # ADDED 2026-12-14 (export cable mix, user's Table B: Kröhnert et al. 2025)
                f"{EXPORT_CABLES_NO}.5 Bitumen": {
                    "per_turbine": (None, "kg"),
                    "full_farm":   (EXPORT_CABLE_MASS_T * TON_TO_KG * EXPORT_CABLE_FRACTIONS["Bitumen"], "kg"),
                    "per_FU":      (EXPORT_CABLE_MASS_T * TON_TO_KG * EXPORT_CABLE_FRACTIONS["Bitumen"] * FU_FACTOR, "kg"),
                },
            },
        },
        # CHANGED 2026-12-15 (user decision): Kröhnert et al. (2025), 740 MW, Table 18 shares
        # (config.yaml > SUBSTATION_MATERIAL_SHARES) x substation mass: offshore = ORBIT ElectricalDesign
        # (OSS_TOTAL_MASS_T, whole farm), onshore = ONS_TOTAL_MASS_T (Kröhnert). Leaves "<n>.<i> <material>".
        "4. Offshore Substation": {
            f"4.{i} {m}": _substation_leaf(OSS_TOTAL_MASS_T, SUBSTATION_MATERIAL_SHARES["offshore"][m])
            for m, i in SUBSTATION_LEAVES.items()
        },
        "5. Onshore Substation": {
            f"5.{i} {m}": _substation_leaf(ONS_TOTAL_MASS_T, SUBSTATION_MATERIAL_SHARES["onshore"][m])
            for m, i in SUBSTATION_LEAVES.items()
        },
    }

    # =========================================================================
    # Preliminary calculations - Materials (accessors)
    # =========================================================================

    # Shorthand accessors to keep Transport / Manufacturing references concise
    _T   = turbine_components(_MAT["1. Wind Turbine"])   # {component: leaves} (groups flattened, 2026-12-17)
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
    _OM_T_TREE = _turbine_leaves(_om_per_turbine, _om_used)   # grouped, as in inventory_codes.yaml
    _OM_T = turbine_components(_OM_T_TREE)                      # {component: leaves} (2026-12-17)

    # ADDED 2026-12-14 (R13, decision a): array cables replaced in O&M (WOMBAT), whole farm: the
    # Materials leaves of each array cable size x replaced km / installed km (same kg/m and
    # material fractions); same leaf names and codes as Materials (inventory_codes.yaml alias)
    _OM_ARRAY_KM = {ARRAY_CABLE_LEAF[s]: (OM_REPLACED_ARRAY_CABLE_KM[s], ARRAY_CABLE_LENGTH_KM[s])
                    for s in ARRAY_CABLE_SIZES_MM2}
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
    # in INSTALLATION_FUEL_TIME of vessel days × vessel t/day of that time × kg/t × MJ/kg of the
    # vessel's fuel (FUELS; CHANGED 2026-12-31, R23: was 42.7 MJ/kg for all; non-vessels: 0).
    # CHANGED 2026-12-14 (vessel update, Q5): the t/day depends on the time type (transit:
    # transit rate; operating: crane work; delay: standby; mobilization not counted since R5b), see
    # 01_inputs/other_inputs.yaml > INSTALLATION_FUEL_ACTIVITY_RATE; vessels with one rate use it for all.
    # (original module: sum over INSTALLATION_ACTIVITIES of t/day × days × kg/t × MJ/kg)
    INSTALLATION_ENERGY_MJ = {
        phase: sum(days[t] * INSTALLATION_VESSEL_FUEL_T_PER_DAY[vessel][t] * TON_TO_KG
                   * (FUELS[INSTALLATION_VESSEL_FUEL_T_PER_DAY[vessel]["fuel"]]["energy_MJ_per_kg"]
                      if INSTALLATION_VESSEL_FUEL_T_PER_DAY[vessel].get("fuel") else 0.0)
                   for vessel, days in INSTALLATION_DAYS.get(phase, {}).items()
                   for t in INSTALLATION_FUEL_TIME)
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
    # _TRANSPORT_EXPORT_KG = sum(_ff(leaf) for leaf in _EI[EXPORT_CABLES_KEY].values())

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
    # Preliminary calculations - Transport (ADDED 2026-12-29, user, T1)
    # =========================================================================
    # Component manufacturer -> installation port (report Sect. 6.6, stage 2; Carbon Trust 2024
    # module A4): mass (t) x distance (km) per mode, distances Allekotte and Garrett (2024),
    # config.yaml > TRANSPORT_DISTANCES_KM (mapping and scope: see there). Parts replaced in O&M
    # travel the same way (user, 2026-12-29). Scopes as the other stages: per_turbine = the turbine
    # rows (turbine + its O&M replacements / N), None for the balance of plant.

    def _turbine_row(row):
        """Row of Table 26 of a turbine component (by its code), None if not a turbine row."""
        code = row.split(" ")[0]
        if code == "1.1.1":
            return "Blades"
        if code == "1.1.2" or code.startswith("1.2."):
            return "Nacelle (incl. hub)"
        if code.startswith("1.3."):
            return "Tower"
        return None

    _unmapped = [c for c in _T if _turbine_row(c) is None]
    if _unmapped:
        raise ValueError(f"Transport: turbine component(s) {_unmapped} in no row of TRANSPORT_DISTANCES_KM "
                         "(inventory_masses.py > _turbine_row)")

    def _turbine_transport_kg(row):
        """(kg per turbine, kg whole farm) of a turbine row: Materials + O&M replacements."""
        comps = [c for c in _T if _turbine_row(c) == row]
        pt = sum(_pt(e) for c in comps for e in _T[c].values())
        pt += sum(_pt(e) for c in comps for e in _OM_T.get(c, {}).values())
        ff = sum(_ff(e) for c in comps for e in _T[c].values())
        ff += sum(_ff(e) for c in comps for e in _OM_T.get(c, {}).values())
        return pt, ff

    def _node_kg(*nodes):
        """kg, whole farm, of every Materials leaf below the given nodes."""
        return sum(_ff(e) for n in nodes for e in _leaves(n).values())

    TRANSPORT_MASS_KG = {                                  # row: (kg per turbine or None, kg whole farm)
        "Nacelle (incl. hub)":           _turbine_transport_kg("Nacelle (incl. hub)"),
        "Blades":                        _turbine_transport_kg("Blades"),
        "Tower":                         _turbine_transport_kg("Tower"),
        "Foundation":                    (None, _node_kg(_SUB["2.1 Monopile"], _SUB["2.2 Transitioning piece"])),
        "Offshore substation":           (None, _node_kg(_OSS)),
        "Site cables":                   (None, _node_kg(_EI, _OM_CABLES)),
        # 0 for now: no onshore foundation materials in the inventory (row kept, user 2026-12-29)
        "Onshore substation foundation": (None, 0.0),
        "Onshore substation equipment":  (None, _node_kg(_ONS)),
    }
    if set(TRANSPORT_MASS_KG) != set(TRANSPORT_DISTANCES_KM):
        raise ValueError(f"config.yaml > TRANSPORT_DISTANCES_KM rows {sorted(TRANSPORT_DISTANCES_KM)} must be "
                         f"{sorted(TRANSPORT_MASS_KG)}")

    def _tkm(row, mode):
        """Transport leaf (metric ton*km) of a row and mode (truck / ship)."""
        km = float(TRANSPORT_DISTANCES_KM[row][mode])
        pt_kg, ff_kg = TRANSPORT_MASS_KG[row]
        ff = ff_kg / TON_TO_KG * km
        return {
            "per_turbine": (pt_kg / TON_TO_KG * km if pt_kg is not None else None, "metric ton*km"),
            "full_farm":   (ff,                                                     "metric ton*km"),
            "per_FU":      (ff * FU_FACTOR,                                         "metric ton*km"),
        }

    TRANSPORT = {
        f"{i}. {row}": {f"{i}.1 Truck": _tkm(row, "truck"), f"{i}.2 Ship": _tkm(row, "ship")}
        for i, row in enumerate(TRANSPORT_MASS_KG, start=1)
    }

    # =========================================================================
    # Preliminary calculations - Manufacturing
    # =========================================================================
    # Processing of the materials (e.g. steel: sheet rolling), grouped by material over
    # all parts. Turbine: upscaled turbine (per turbine) + parts replaced in O&M (WOMBAT).
    # Entries 1-7: special course; 8-27: added in the thesis. Processes (CHANGED 2026-12-29, M1):
    # Kröhnert et al. (2025), Annex; entries without a processing step have a null code with the
    # reason in inventory_codes.yaml > Manufacturing (impact 0, the mass is still computed).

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
        return _farm_kg(_EI[EXPORT_CABLES_KEY], material)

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
        "1. Steel":                       (["Steel", "Low-alloyed steel"], _SUBSTRUCTURE_STEEL_KG + _subst("Low-alloyed steel")),
        "2. Chromium Steel":              (["Chromium steel"],   0.0),
        "3. Copper":                      (["Cu"],               _subst("Copper")),
        "4. Cast Iron":                   (["Cast iron"],        0.0),
        "8. Electrical steel":            (["Electrical steel"], 0.0),
        "9. NdFeB":                       (["NdFeB"],            0.0),
        "10. Epoxy resin":                (["Epoxy resin"],      0.0),
        "11. Glass fibre":                (["Glass fibre"],      0.0),
        "12. Balsa":                      (["Balsa"],            0.0),
        "13. Aluminium":                  (["Aluminium"],        _subst("Aluminium")),
        # CHANGED 2026-12-15 (substations: Kröhnert et al. 2025): 5 PE, 14 zinc, 15 kraft paper, 16 vegetable
        # oil, 18 concrete, 19 SF6 removed (no part has them); 17, 20, 21, 22 renamed (inventory_codes.yaml)
        "17. Ceramics":                   ([],                   _subst("Ceramics")),
        "20. Oil":                        ([],                   _subst("Oil")),
        "21. Electronics":                (["Electronics"],      0.0),
        "22. Other":                      (["Unspecified"],      _subst("Other")),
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
    # Mass x recovered x fraction of the treatment (config.yaml > EOL_RECIPES; recipe of
    # each part in EOL_ASSIGNMENT).

    # Flat lookup: Materials leaf name -> entry; cables: one entry per cable (all its materials)
    _MAT_FLAT = _leaves(_MAT)
    for _name, _cable in _EI.items():
        _MAT_FLAT[_name] = _farm(sum(_ff(e) for e in _cable.values())
                                 # ADDED 2026-12-14 (R13): + array cable replaced in O&M
                                 + sum(_ff(e) for e in _OM_CABLES.get(_name, {}).values()))

    def _eol(material_key, recipe, scenario, n_interventions=0):
        """EOL mass per foundation: (full_farm mass / N_TURBINES) x (1 + n_interventions/N_TURBINES) x recovered x scenario fraction."""
        pt_mass = _ff(_MAT_FLAT[material_key]) / N_TURBINES
        return pt_mass * (1 + n_interventions / N_TURBINES) * EOL_RECIPES[recipe]["recovered"] * EOL_RECIPES[recipe][scenario]

    def _eol_ff(material_key, recipe, scenario):
        """Full-farm EOL mass: full_farm_mass x recovered x scenario fraction."""
        return _ff(_MAT_FLAT[material_key]) * EOL_RECIPES[recipe]["recovered"] * EOL_RECIPES[recipe][scenario]

    def _eol_farm(material_key, recipe, scenario):
        """End of life leaf for a whole-farm material."""
        return _farm(_eol_ff(material_key, recipe, scenario))

    def _eol_sub(material, n, scenario):
        """End of life leaf of a substation material (recipe: EOL_ASSIGNMENT > substations)."""
        return _eol_farm(f"{n}.{_SUB_INDEX[material]} {material}", EOL_ASSIGNMENT["substations"][material], scenario)

    _SUB_INDEX = {"Low-alloyed steel": 1, "Copper": 2, "Aluminium": 3, "Oil": 4, "Ceramics": 5, "Other": 6}

    _NO_MASS = {"per_turbine": (None, "kg"), "full_farm": (None, "kg"), "per_FU": (None, "kg")}

    def _eol_bop(material_key, scenario):
        """
        End of life leaf of a substructure part (recipe: EOL_ASSIGNMENT > substructure).
        No mass while the recipe values are blank (ADDED 2026-12-14 (R10), scour rock: to be
        filled by the user).
        """
        recipe = EOL_ASSIGNMENT["substructure"][material_key]
        f = EOL_RECIPES[recipe]
        if f["recovered"] is None or f[scenario] is None:
            return _NO_MASS
        return _bop(_eol(material_key, recipe, scenario))

    def _bop(kg):
        """End of life leaf for a balance-of-plant mass given per foundation: no per_turbine value (R6)."""
        return _farm(kg * N_TURBINES)

    def _eol_turbine_recipe(lca_component, material):
        """EOL recipe of a turbine material (config.yaml > EOL_ASSIGNMENT > turbine)."""
        turbine = EOL_ASSIGNMENT["turbine"]
        by_component = turbine["by_component"].get(lca_component, {})
        return by_component.get(material, turbine["by_material"][material])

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
        # CHANGED 2026-12-17: grouped as in inventory_codes.yaml ('1.1 Rotor' > '1.1.1 Blades' > leaves)
        for group, components in ((_codes.get("End of life") or {}).get(TURBINE_KEY) or {}).items():
            tree[group] = {}
            for lca_component, leaves in (components or {}).items():
                tree[group][lca_component] = {}
                for leaf in (leaves or {}):
                    base, _, treatment = leaf.rpartition(" ")
                    if treatment not in EOL_TREATMENTS or base not in _T.get(lca_component, {}):
                        raise ValueError(f"inventory_codes.yaml > End of life: leaf '{leaf}' is not "
                                         "'<Materials leaf> Recycling|Incineration|Landfill'")
                    f = EOL_RECIPES[_eol_turbine_recipe(lca_component, leaf_material(lca_component, base) or "rest")]
                    kg = _eol_turbine_kg(lca_component, base) * f["recovered"] * f[EOL_TREATMENTS[treatment]]
                    tree[group][lca_component][leaf] = _scopes(kg)
                    covered.add((lca_component, base, treatment))
        missing = []
        for lca_component, leaves in _T.items():
            for base in leaves:
                if _eol_turbine_kg(lca_component, base) <= 0:
                    continue
                f = EOL_RECIPES[_eol_turbine_recipe(lca_component, leaf_material(lca_component, base) or "rest")]
                missing += [f"{lca_component} > {base} {t}" for t, key in EOL_TREATMENTS.items()
                            if f[key] > 0 and (lca_component, base, t) not in covered]
        if missing:
            raise ValueError("Turbine materials with no End of life leaf (add them to inventory_codes.yaml > "
                             "End of life > '1. Wind Turbine', code may be null):\n  " + "\n  ".join(missing))
        return tree

    def _volume_tree(tree):
        """
        ADDED 2026-12-15: copy of a '1. Wind Turbine' tree with the leaves of a material in
        MATERIAL_DENSITY_KG_PER_M3 (Balsa) in m3 (kg / density), because their ecoinvent process is
        per m3 (lca_engine skips a unit mismatch). The kg trees stay for Manufacturing and End of life.
        """
        out = {}
        for group, components in tree.items():   # grouped tree (CHANGED 2026-12-17)
            out[group] = {}
            for lca_component, leaves in components.items():
                out[group][lca_component] = {}
                for leaf, entry in leaves.items():
                    rho = MATERIAL_DENSITY_KG_PER_M3.get(leaf_material(lca_component, leaf))
                    out[group][lca_component][leaf] = entry if rho is None else {
                        scope: (None if q is None else q / rho, "m3") for scope, (q, _) in entry.items()}
        return out

    INVENTORY_MASSES = {

        "Materials": {**_MAT, "1. Wind Turbine": _volume_tree(_MAT["1. Wind Turbine"])},

        # =========================================================================
        # OPERATION AND MAINTENANCE — turbine materials replaced (WOMBAT replacements
        # x replacement_material: Carroll material cost / EUR per kg, W1 2026-12-21), same leaves and
        # codes as Materials > 1. Wind Turbine.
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
                "2.1 Wind Turbine": _volume_tree(_OM_T_TREE),   # balsa in m3 (ADDED 2026-12-15)
                # ADDED 2026-12-14 (R13): array cable sections replaced (WOMBAT), whole farm; no per_turbine (R6)
                "2.2 Array Cables": _OM_CABLES,
            },
        },

        # =========================================================================
        # MANUFACTURING — processing of the materials (see MANUFACTURING_MATERIALS)
        # =========================================================================
        "Manufacturing": MANUFACTURING,

        # =========================================================================
        # TRANSPORT — component manufacturer -> installation port (ADDED 2026-12-29, T1)
        # =========================================================================
        "Transport": TRANSPORT,

        # DISABLED (replaced 2026-12-29 by the Transport above): old sea-freight version (mass x
        # ORBIT port -> site distance), kept for reference; port <-> site sailing is in Installation:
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
        # CHANGED 2027-01-01 (R29): phases in DECOMMISSIONING_NOT_REMOVED get 0 MJ (scour protection stays on
        # the seabed). Was: every phase mirrored.
        "Decommissioning": {leaf: (_vessel_fuel(phase) if phase not in DECOMMISSIONING_NOT_REMOVED else
                                   {"per_turbine": (None, "MJ"), "full_farm": (0.0, "MJ"), "per_FU": (0.0, "MJ")})
                            for phase, leaf in DECOMMISSIONING_LEAVES.items()},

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
        # END OF LIFE — recovered mass x treatment fraction (config.yaml > EOL_RECIPES;
        # recipe of each part in EOL_ASSIGNMENT).
        # Leaves added in the thesis have a null code in inventory_codes.yaml.
        # =========================================================================
        "End of life": {
            "1. Wind Turbine": _eol_turbine_leaves(),
            # Substructure: balance of plant, no per_turbine value (R6)
            "2. Substructure": {
                "2.1 Monopile": {
                    "2.1.1 Monopile Steel Recycling":            _eol_bop("2.1.1 Monopile Steel",            "recycled"),
                    "2.1.1 Monopile Steel Landfill":             _eol_bop("2.1.1 Monopile Steel",            "landfill"),
                },
                "2.2 Transitioning piece": {
                    "2.2.1 Transitioning piece Steel Recycling": _eol_bop("2.2.1 Transitioning piece Steel", "recycled"),
                    "2.2.1 Transitioning piece Steel Landfill":  _eol_bop("2.2.1 Transitioning piece Steel", "landfill"),
                },
                # ADDED 2026-12-14 (R10): scour protection rock, recipe values and codes to fill
                "2.3 Scour protection": {
                    "2.3.1 Scour protection Rock Recycling":     _eol_bop("2.3.1 Scour protection Rock",     "recycled"),
                    "2.3.1 Scour protection Rock Landfill":      _eol_bop("2.3.1 Scour protection Rock",     "landfill"),
                },
            },
            # Cables (ORBIT sizes): whole cable; array cables + the sections replaced in O&M (R13)
            "3. Electrical Infrastructure": {name: _eol_farm(name, EOL_ASSIGNMENT["cables"], "recycled") for name in _EI},
            # CHANGED 2026-12-15 (Kröhnert et al. 2025 materials): same recipes as the old leaves of the same material
            **{f"{n}. {name} Substation": {
                f"{n}.1 {name} Substation Low-alloyed Steel Recycling": _eol_sub("Low-alloyed steel", n, "recycled"),
                f"{n}.1 {name} Substation Low-alloyed Steel Landfill":  _eol_sub("Low-alloyed steel", n, "landfill"),
                f"{n}.2 {name} Substation Copper Recycling":            _eol_sub("Copper", n, "recycled"),
                f"{n}.2 {name} Substation Copper Landfill":             _eol_sub("Copper", n, "landfill"),
                f"{n}.3 {name} Substation Aluminium Recycling":         _eol_sub("Aluminium", n, "recycled"),
                f"{n}.3 {name} Substation Aluminium Landfill":          _eol_sub("Aluminium", n, "landfill"),
                f"{n}.4 {name} Substation Oil Incineration":            _eol_sub("Oil", n, "incineration"),
                f"{n}.5 {name} Substation Ceramics Landfill":           _eol_sub("Ceramics", n, "landfill"),
                f"{n}.6 {name} Substation Other Landfill":              _eol_sub("Other", n, "landfill"),
            } for n, name in ((4, "Offshore"), (5, "Onshore"))},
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
