# =============================================================================
# inventory_masses.py — Wind Farm LCA Component Masses and Quantities (thesis v1)
# =============================================================================
# Each leaf maps to a dict with three keys:
#     "per_turbine" : (quantity, unit)
#     "full_farm"   : (quantity, unit)
#     "per_FU"      : (quantity, unit)
#
# Inputs: inputs/technical_output_<P>MW.py (written by 02_upscaling/export_masses.py)
# and inputs/inventory_codes.yaml. lca_engine.py joins the masses and the codes
# on (life_stage, component_name).
#
# Only the turbine Materials are run for now. The other life stages and the
# non-turbine materials are kept commented out ("DISABLED for now") to be
# reintegrated one at a time.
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

import glob
import importlib.util
import yaml
import os

_HERE = os.path.dirname(os.path.abspath(__file__))

# DISABLED for now: only turbine Materials is run.
# _cfg_path = os.path.join(_HERE, "inputs", "config.yaml")
# with open(_cfg_path, "r", encoding="utf-8") as _f:
#     _cfg = yaml.safe_load(_f)

# The turbine leaves are built from the codes (the engine reads the codes itself)
_codes_path = os.path.join(_HERE, "inputs", "inventory_codes.yaml")
with open(_codes_path, "r", encoding="utf-8") as _f:
    _codes = yaml.safe_load(_f)

# DISABLED for now: only turbine Materials is run.
# EOL_FACTORS                    = _cfg["EOL_FACTORS"]
# INSTALLATION_ACTIVITIES        = _cfg["INSTALLATION_ACTIVITIES"]
# ENERGY_CONTENT_FUEL_MJ_PER_KG  = _cfg["ENERGY_CONTENT_FUEL_MJ_PER_KG"]
# ARRAY_CABLE_120MM2_LENGTH_KM   = _cfg["ARRAY_CABLE_120MM2_LENGTH_KM"]
# ARRAY_CABLE_240MM2_LENGTH_KM   = _cfg["ARRAY_CABLE_240MM2_LENGTH_KM"]
# ARRAY_CABLE_500MM2_LENGTH_KM   = _cfg["ARRAY_CABLE_500MM2_LENGTH_KM"]
# ARRAY_CABLE_630MM2_LENGTH_KM   = _cfg["ARRAY_CABLE_630MM2_LENGTH_KM"]
# ARRAY_CABLE_800MM2_LENGTH_KM   = _cfg["ARRAY_CABLE_800MM2_LENGTH_KM"]
# ARRAY_CABLE_1000MM2_LENGTH_KM  = _cfg["ARRAY_CABLE_1000MM2_LENGTH_KM"]
# CABLE_FRACTION_COPPER          = _cfg["CABLE_FRACTION_COPPER"]
# CABLE_FRACTION_POLYETHYLENE    = _cfg["CABLE_FRACTION_POLYETHYLENE"]
# CABLE_FRACTION_LEAD            = _cfg["CABLE_FRACTION_LEAD"]
# CABLE_FRACTION_STEEL           = _cfg["CABLE_FRACTION_STEEL"]
# CABLE_FRACTION_GLASS           = _cfg["CABLE_FRACTION_GLASS"]
# CABLE_KGM_120MM2               = _cfg["CABLE_KGM_120MM2"]
# CABLE_KGM_240MM2               = _cfg["CABLE_KGM_240MM2"]
# CABLE_KGM_500MM2               = _cfg["CABLE_KGM_500MM2"]
# CABLE_KGM_630MM2               = _cfg["CABLE_KGM_630MM2"]
# CABLE_KGM_800MM2               = _cfg["CABLE_KGM_800MM2"]
# CABLE_KGM_1000MM2              = _cfg["CABLE_KGM_1000MM2"]
# OSS_STEEL_UNALLOYED_T          = _cfg["OSS_STEEL_UNALLOYED_T"]
# OSS_STEEL_HIGHLY_ALLOYED_T     = _cfg["OSS_STEEL_HIGHLY_ALLOYED_T"]
# OSS_CAST_IRON_T                = _cfg["OSS_CAST_IRON_T"]
# OSS_ALUMINIUM_T                = _cfg["OSS_ALUMINIUM_T"]
# OSS_COPPER_T                   = _cfg["OSS_COPPER_T"]
# OSS_ZINC_ALLOYS_T              = _cfg["OSS_ZINC_ALLOYS_T"]
# OSS_POLYMER_T                  = _cfg["OSS_POLYMER_T"]
# OSS_ORGANIC_MATERIALS_T        = _cfg["OSS_ORGANIC_MATERIALS_T"]
# OSS_CERAMIC_GLASS_T            = _cfg["OSS_CERAMIC_GLASS_T"]
# OSS_CONCRETE_T                 = _cfg["OSS_CONCRETE_T"]
# OSS_SF6_GAS_T                  = _cfg["OSS_SF6_GAS_T"]
# OSS_LUBRICANTS_T               = _cfg["OSS_LUBRICANTS_T"]
# ONS_STEEL_UNALLOYED_T          = _cfg["ONS_STEEL_UNALLOYED_T"]
# ONS_STEEL_HIGHLY_ALLOYED_T     = _cfg["ONS_STEEL_HIGHLY_ALLOYED_T"]
# ONS_CAST_IRON_T                = _cfg["ONS_CAST_IRON_T"]
# ONS_ALUMINIUM_T                = _cfg["ONS_ALUMINIUM_T"]
# ONS_COPPER_T                   = _cfg["ONS_COPPER_T"]
# ONS_ZINC_ALLOYS_T              = _cfg["ONS_ZINC_ALLOYS_T"]
# ONS_POLYMER_T                  = _cfg["ONS_POLYMER_T"]
# ONS_ORGANIC_MATERIALS_T        = _cfg["ONS_ORGANIC_MATERIALS_T"]
# ONS_CERAMIC_GLASS_T            = _cfg["ONS_CERAMIC_GLASS_T"]
# ONS_CONCRETE_T                 = _cfg["ONS_CONCRETE_T"]
# ONS_SF6_GAS_T                  = _cfg["ONS_SF6_GAS_T"]
# ONS_LUBRICANTS_T               = _cfg["ONS_LUBRICANTS_T"]
# EXPORT_CABLE_MASSES_T_PER_KM   = _cfg["EXPORT_CABLE_MASSES_T_PER_KM"]
# VESSEL_PARAMETERS              = _cfg["VESSEL_PARAMETERS"]


# =============================================================================
# Factors
# =============================================================================

# DISABLED for now: only turbine Materials is run.
# # Unit conversion factor
# TON_TO_KG = 1000

# DISABLED for now: only turbine Materials is run.
# # Split factors for non-turbine components (unchanged from v0)
# ORGANIC_KRAFT_PAPER_FRACTION   = 0.91
# ORGANIC_VEGETAL_OIL_FRACTION   = 0.09
# N_EXPORT_CABLES                = 4


# =============================================================================
# Turbine helpers
# =============================================================================

# Folder of the exported technical_output_<P>MW.py files
TECHNICAL_OUTPUT_DIR = os.path.join(_HERE, "inputs")
TURBINE_KEY = "1. Wind Turbine"

# DISABLED for now: only turbine Materials is run.
# # Turbine materials feeding each Manufacturing entry (other materials have no
# # manufacturing process yet)
# MANUFACTURING_TURBINE_MATERIALS = {
#     "1. Steel":           ["Steel"],   # sheet rolling, steel
#     "2. Chromium Steel":  [],
#     "3. Copper":          ["Cu"],      # wire drawing, copper
#     "4. Cast Iron":       [],
#     "5. Polyethylene PE": [],
# }


def load_technical_output(path):
    """
    Load one exported technical_output_<P>MW.py as a dict of its UPPERCASE names.

    Loaded by file path (not 'from inputs.technical_output import ...') so it
    works whatever the current working directory is.
    """
    spec = importlib.util.spec_from_file_location("_technical_output", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return {k: getattr(module, k) for k in dir(module) if k.isupper()}


def load_technical_outputs(folder=None):
    """
    Every exported technical_output_<P>MW.py of the folder (written by
    05_run_model/run_upscaling.py), by rated power.

    Returns:
        dict: {P_MW: technical output dict}, smallest P first
    """
    paths = glob.glob(os.path.join(folder or TECHNICAL_OUTPUT_DIR, "technical_output_*MW.py"))
    if not paths:
        raise FileNotFoundError(f"No technical_output_<P>MW.py in {folder or TECHNICAL_OUTPUT_DIR}: "
                                "run 05_run_model/run_upscaling.py first")
    techs = [load_technical_output(p) for p in paths]
    return {t["MW_PER_TURBINE"]: t for t in sorted(techs, key=lambda t: t["MW_PER_TURBINE"])}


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
                     02_upscaling export_masses.export_dict())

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
    # SUBSTRUCTURE_MONOPILE_STEEL_T   = tech["SUBSTRUCTURE_MONOPILE_STEEL_T"]
    # SUBSTRUCTURE_TRANSITION_STEEL_T = tech["SUBSTRUCTURE_TRANSITION_STEEL_T"]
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

    def _leaf(lca_component, material):
        """Turbine leaf: one material of one component (0 kg if the upscaling has none)."""
        _used.add((lca_component, material))
        return _scopes(COMPONENT_MATERIALS_KG.get(lca_component, {}).get(material, 0.0))

    def _leaf_rest(lca_component):
        """'<code>.x' leaf: the component mass not read by its material leaves (0 kg if they read it all)."""
        rest = {m: kg for m, kg in COMPONENT_MATERIALS_KG.get(lca_component, {}).items()
                if (lca_component, m) not in _used}
        _used.update((lca_component, m) for m in rest)
        return _scopes(sum(rest.values()))

    def _turbine_leaves():
        """'1. Wind Turbine' tree: every leaf of inventory_codes.yaml with its upscaled mass."""
        tree = {}
        for lca_component, leaves in _codes["Materials"][TURBINE_KEY].items():
            materials = {leaf: leaf_material(lca_component, leaf) for leaf in (leaves or {})}
            tree[lca_component] = {leaf: _leaf(lca_component, m) for leaf, m in materials.items() if m}
            # '<code>.x' leaves last: they take what the material leaves did not read
            tree[lca_component].update({leaf: _leaf_rest(lca_component) for leaf, m in materials.items() if not m})
            tree[lca_component] = {leaf: tree[lca_component][leaf] for leaf in materials}   # codes order
        return tree


    # =========================================================================
    # MATERIALS
    # =========================================================================
    _MAT = {
        # One leaf per component x material, built from inventory_codes.yaml (same names).
        # Leaves the upscaling does not provide get 0 kg.
        "1. Wind Turbine": _turbine_leaves(),

        # DISABLED for now: only turbine Materials is run.
        # "2. Substructure": {
        #     "2.1 Monopile": {
        #         "2.1.1 Monopile Steel": {
        #             "per_turbine": (SUBSTRUCTURE_MONOPILE_STEEL_T * TON_TO_KG,             "kg"),
        #             "full_farm":   (SUBSTRUCTURE_MONOPILE_STEEL_T * TON_TO_KG * N_TURBINES,        "kg"),
        #             "per_FU":      (SUBSTRUCTURE_MONOPILE_STEEL_T * TON_TO_KG * N_TURBINES * FU_FACTOR,  "kg"),
        #         },
        #     },
        #     "2.2 Transitioning piece": {
        #         "2.2.1 Transitioning piece Steel": {
        #             "per_turbine": (SUBSTRUCTURE_TRANSITION_STEEL_T * TON_TO_KG,             "kg"),
        #             "full_farm":   (SUBSTRUCTURE_TRANSITION_STEEL_T * TON_TO_KG * N_TURBINES,        "kg"),
        #             "per_FU":      (SUBSTRUCTURE_TRANSITION_STEEL_T * TON_TO_KG * N_TURBINES * FU_FACTOR,  "kg"),
        #         },
        #     },
        # },
        # "3. Electrical Infrastructure": {
        #     "3.1 Array Cables 120mm2 (66kV)": {
        #         "3.1.1 Copper": {
        #             "per_turbine": (None,                                                                                        "kg"),
        #             "full_farm":   (ARRAY_CABLE_120MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_120MM2 * CABLE_FRACTION_COPPER,             "kg"),
        #             "per_FU":      (ARRAY_CABLE_120MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_120MM2 * CABLE_FRACTION_COPPER * FU_FACTOR,       "kg"),
        #         },
        #         "3.1.2 Polyethylene": {
        #             "per_turbine": (None,                                                                                        "kg"),
        #             "full_farm":   (ARRAY_CABLE_120MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_120MM2 * CABLE_FRACTION_POLYETHYLENE,       "kg"),
        #             "per_FU":      (ARRAY_CABLE_120MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_120MM2 * CABLE_FRACTION_POLYETHYLENE * FU_FACTOR, "kg"),
        #         },
        #         "3.1.3 Lead": {
        #             "per_turbine": (None,                                                                                        "kg"),
        #             "full_farm":   (ARRAY_CABLE_120MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_120MM2 * CABLE_FRACTION_LEAD,               "kg"),
        #             "per_FU":      (ARRAY_CABLE_120MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_120MM2 * CABLE_FRACTION_LEAD * FU_FACTOR,         "kg"),
        #         },
        #         "3.1.4 Steel": {
        #             "per_turbine": (None,                                                                                        "kg"),
        #             "full_farm":   (ARRAY_CABLE_120MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_120MM2 * CABLE_FRACTION_STEEL,              "kg"),
        #             "per_FU":      (ARRAY_CABLE_120MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_120MM2 * CABLE_FRACTION_STEEL * FU_FACTOR,        "kg"),
        #         },
        #         "3.1.5 Glass": {
        #             "per_turbine": (None,                                                                                        "kg"),
        #             "full_farm":   (ARRAY_CABLE_120MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_120MM2 * CABLE_FRACTION_GLASS,              "kg"),
        #             "per_FU":      (ARRAY_CABLE_120MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_120MM2 * CABLE_FRACTION_GLASS * FU_FACTOR,        "kg"),
        #         },
        #     },
        #     "3.2 Array Cables 240mm2 (66kV)": {
        #         "3.2.1 Copper": {
        #             "per_turbine": (None,                                                                                        "kg"),
        #             "full_farm":   (ARRAY_CABLE_240MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_240MM2 * CABLE_FRACTION_COPPER,             "kg"),
        #             "per_FU":      (ARRAY_CABLE_240MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_240MM2 * CABLE_FRACTION_COPPER * FU_FACTOR,       "kg"),
        #         },
        #         "3.2.2 Polyethylene": {
        #             "per_turbine": (None,                                                                                        "kg"),
        #             "full_farm":   (ARRAY_CABLE_240MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_240MM2 * CABLE_FRACTION_POLYETHYLENE,       "kg"),
        #             "per_FU":      (ARRAY_CABLE_240MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_240MM2 * CABLE_FRACTION_POLYETHYLENE * FU_FACTOR, "kg"),
        #         },
        #         "3.2.3 Lead": {
        #             "per_turbine": (None,                                                                                        "kg"),
        #             "full_farm":   (ARRAY_CABLE_240MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_240MM2 * CABLE_FRACTION_LEAD,               "kg"),
        #             "per_FU":      (ARRAY_CABLE_240MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_240MM2 * CABLE_FRACTION_LEAD * FU_FACTOR,         "kg"),
        #         },
        #         "3.2.4 Steel": {
        #             "per_turbine": (None,                                                                                        "kg"),
        #             "full_farm":   (ARRAY_CABLE_240MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_240MM2 * CABLE_FRACTION_STEEL,              "kg"),
        #             "per_FU":      (ARRAY_CABLE_240MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_240MM2 * CABLE_FRACTION_STEEL * FU_FACTOR,        "kg"),
        #         },
        #         "3.2.5 Glass": {
        #             "per_turbine": (None,                                                                                        "kg"),
        #             "full_farm":   (ARRAY_CABLE_240MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_240MM2 * CABLE_FRACTION_GLASS,              "kg"),
        #             "per_FU":      (ARRAY_CABLE_240MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_240MM2 * CABLE_FRACTION_GLASS * FU_FACTOR,        "kg"),
        #         },
        #     },
        #     "3.3 Array Cables 500mm2 (66kV)": {
        #         "3.3.1 Copper": {
        #             "per_turbine": (None,                                                                                        "kg"),
        #             "full_farm":   (ARRAY_CABLE_500MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_500MM2 * CABLE_FRACTION_COPPER,             "kg"),
        #             "per_FU":      (ARRAY_CABLE_500MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_500MM2 * CABLE_FRACTION_COPPER * FU_FACTOR,       "kg"),
        #         },
        #         "3.3.2 Polyethylene": {
        #             "per_turbine": (None,                                                                                        "kg"),
        #             "full_farm":   (ARRAY_CABLE_500MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_500MM2 * CABLE_FRACTION_POLYETHYLENE,       "kg"),
        #             "per_FU":      (ARRAY_CABLE_500MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_500MM2 * CABLE_FRACTION_POLYETHYLENE * FU_FACTOR, "kg"),
        #         },
        #         "3.3.3 Lead": {
        #             "per_turbine": (None,                                                                                        "kg"),
        #             "full_farm":   (ARRAY_CABLE_500MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_500MM2 * CABLE_FRACTION_LEAD,               "kg"),
        #             "per_FU":      (ARRAY_CABLE_500MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_500MM2 * CABLE_FRACTION_LEAD * FU_FACTOR,         "kg"),
        #         },
        #         "3.3.4 Steel": {
        #             "per_turbine": (None,                                                                                        "kg"),
        #             "full_farm":   (ARRAY_CABLE_500MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_500MM2 * CABLE_FRACTION_STEEL,              "kg"),
        #             "per_FU":      (ARRAY_CABLE_500MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_500MM2 * CABLE_FRACTION_STEEL * FU_FACTOR,        "kg"),
        #         },
        #         "3.3.5 Glass": {
        #             "per_turbine": (None,                                                                                        "kg"),
        #             "full_farm":   (ARRAY_CABLE_500MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_500MM2 * CABLE_FRACTION_GLASS,              "kg"),
        #             "per_FU":      (ARRAY_CABLE_500MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_500MM2 * CABLE_FRACTION_GLASS * FU_FACTOR,        "kg"),
        #         },
        #     },
        #     "3.4 Array Cables 630mm2 (66kV)": {
        #         "3.4.1 Copper": {
        #             "per_turbine": (None,                                                                                        "kg"),
        #             "full_farm":   (ARRAY_CABLE_630MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_630MM2 * CABLE_FRACTION_COPPER,             "kg"),
        #             "per_FU":      (ARRAY_CABLE_630MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_630MM2 * CABLE_FRACTION_COPPER * FU_FACTOR,       "kg"),
        #         },
        #         "3.4.2 Polyethylene": {
        #             "per_turbine": (None,                                                                                        "kg"),
        #             "full_farm":   (ARRAY_CABLE_630MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_630MM2 * CABLE_FRACTION_POLYETHYLENE,       "kg"),
        #             "per_FU":      (ARRAY_CABLE_630MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_630MM2 * CABLE_FRACTION_POLYETHYLENE * FU_FACTOR, "kg"),
        #         },
        #         "3.4.3 Lead": {
        #             "per_turbine": (None,                                                                                        "kg"),
        #             "full_farm":   (ARRAY_CABLE_630MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_630MM2 * CABLE_FRACTION_LEAD,               "kg"),
        #             "per_FU":      (ARRAY_CABLE_630MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_630MM2 * CABLE_FRACTION_LEAD * FU_FACTOR,         "kg"),
        #         },
        #         "3.4.4 Steel": {
        #             "per_turbine": (None,                                                                                        "kg"),
        #             "full_farm":   (ARRAY_CABLE_630MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_630MM2 * CABLE_FRACTION_STEEL,              "kg"),
        #             "per_FU":      (ARRAY_CABLE_630MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_630MM2 * CABLE_FRACTION_STEEL * FU_FACTOR,        "kg"),
        #         },
        #         "3.4.5 Glass": {
        #             "per_turbine": (None,                                                                                        "kg"),
        #             "full_farm":   (ARRAY_CABLE_630MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_630MM2 * CABLE_FRACTION_GLASS,              "kg"),
        #             "per_FU":      (ARRAY_CABLE_630MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_630MM2 * CABLE_FRACTION_GLASS * FU_FACTOR,        "kg"),
        #         },
        #     },
        #     "3.5 Array Cables 800mm2 (66kV)": {
        #         "3.5.1 Copper": {
        #             "per_turbine": (None,                                                                                        "kg"),
        #             "full_farm":   (ARRAY_CABLE_800MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_800MM2 * CABLE_FRACTION_COPPER,             "kg"),
        #             "per_FU":      (ARRAY_CABLE_800MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_800MM2 * CABLE_FRACTION_COPPER * FU_FACTOR,       "kg"),
        #         },
        #         "3.5.2 Polyethylene": {
        #             "per_turbine": (None,                                                                                        "kg"),
        #             "full_farm":   (ARRAY_CABLE_800MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_800MM2 * CABLE_FRACTION_POLYETHYLENE,       "kg"),
        #             "per_FU":      (ARRAY_CABLE_800MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_800MM2 * CABLE_FRACTION_POLYETHYLENE * FU_FACTOR, "kg"),
        #         },
        #         "3.5.3 Lead": {
        #             "per_turbine": (None,                                                                                        "kg"),
        #             "full_farm":   (ARRAY_CABLE_800MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_800MM2 * CABLE_FRACTION_LEAD,               "kg"),
        #             "per_FU":      (ARRAY_CABLE_800MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_800MM2 * CABLE_FRACTION_LEAD * FU_FACTOR,         "kg"),
        #         },
        #         "3.5.4 Steel": {
        #             "per_turbine": (None,                                                                                        "kg"),
        #             "full_farm":   (ARRAY_CABLE_800MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_800MM2 * CABLE_FRACTION_STEEL,              "kg"),
        #             "per_FU":      (ARRAY_CABLE_800MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_800MM2 * CABLE_FRACTION_STEEL * FU_FACTOR,        "kg"),
        #         },
        #         "3.5.5 Glass": {
        #             "per_turbine": (None,                                                                                        "kg"),
        #             "full_farm":   (ARRAY_CABLE_800MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_800MM2 * CABLE_FRACTION_GLASS,              "kg"),
        #             "per_FU":      (ARRAY_CABLE_800MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_800MM2 * CABLE_FRACTION_GLASS * FU_FACTOR,        "kg"),
        #         },
        #     },
        #     "3.6 Array Cables 1000mm2 (66kV)": {
        #         "3.6.1 Copper": {
        #             "per_turbine": (None,                                                                                        "kg"),
        #             "full_farm":   (ARRAY_CABLE_1000MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_1000MM2 * CABLE_FRACTION_COPPER,             "kg"),
        #             "per_FU":      (ARRAY_CABLE_1000MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_1000MM2 * CABLE_FRACTION_COPPER * FU_FACTOR,       "kg"),
        #         },
        #         "3.6.2 Polyethylene": {
        #             "per_turbine": (None,                                                                                        "kg"),
        #             "full_farm":   (ARRAY_CABLE_1000MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_1000MM2 * CABLE_FRACTION_POLYETHYLENE,       "kg"),
        #             "per_FU":      (ARRAY_CABLE_1000MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_1000MM2 * CABLE_FRACTION_POLYETHYLENE * FU_FACTOR, "kg"),
        #         },
        #         "3.6.3 Lead": {
        #             "per_turbine": (None,                                                                                        "kg"),
        #             "full_farm":   (ARRAY_CABLE_1000MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_1000MM2 * CABLE_FRACTION_LEAD,               "kg"),
        #             "per_FU":      (ARRAY_CABLE_1000MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_1000MM2 * CABLE_FRACTION_LEAD * FU_FACTOR,         "kg"),
        #         },
        #         "3.6.4 Steel": {
        #             "per_turbine": (None,                                                                                        "kg"),
        #             "full_farm":   (ARRAY_CABLE_1000MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_1000MM2 * CABLE_FRACTION_STEEL,              "kg"),
        #             "per_FU":      (ARRAY_CABLE_1000MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_1000MM2 * CABLE_FRACTION_STEEL * FU_FACTOR,        "kg"),
        #         },
        #         "3.6.5 Glass": {
        #             "per_turbine": (None,                                                                                        "kg"),
        #             "full_farm":   (ARRAY_CABLE_1000MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_1000MM2 * CABLE_FRACTION_GLASS,              "kg"),
        #             "per_FU":      (ARRAY_CABLE_1000MM2_LENGTH_KM * TON_TO_KG * CABLE_KGM_1000MM2 * CABLE_FRACTION_GLASS * FU_FACTOR,        "kg"),
        #         },
        #     },
        #     "3.7 Export Cables": {
        #         "3.7.1 Copper": {
        #             "per_turbine": (None, "kg"),
        #             "full_farm":   (EXPORT_CABLE_MASSES_T_PER_KM["Copper"]  * DISTANCE_TO_SHORE_KM * TON_TO_KG * N_EXPORT_CABLES, "kg"),
        #             "per_FU":      (EXPORT_CABLE_MASSES_T_PER_KM["Copper"]  * DISTANCE_TO_SHORE_KM * TON_TO_KG * N_EXPORT_CABLES * FU_FACTOR, "kg"),
        #         },
        #         "3.7.2 Lead": {
        #             "per_turbine": (None, "kg"),
        #             "full_farm":   (EXPORT_CABLE_MASSES_T_PER_KM["Lead"]    * DISTANCE_TO_SHORE_KM * TON_TO_KG * N_EXPORT_CABLES, "kg"),
        #             "per_FU":      (EXPORT_CABLE_MASSES_T_PER_KM["Lead"]    * DISTANCE_TO_SHORE_KM * TON_TO_KG * N_EXPORT_CABLES * FU_FACTOR, "kg"),
        #         },
        #         "3.7.3 Steel": {
        #             "per_turbine": (None, "kg"),
        #             "full_farm":   (EXPORT_CABLE_MASSES_T_PER_KM["Steel"]   * DISTANCE_TO_SHORE_KM * TON_TO_KG * N_EXPORT_CABLES, "kg"),
        #             "per_FU":      (EXPORT_CABLE_MASSES_T_PER_KM["Steel"]   * DISTANCE_TO_SHORE_KM * TON_TO_KG * N_EXPORT_CABLES * FU_FACTOR, "kg"),
        #         },
        #         "3.7.4 Polyethylene": {
        #             "per_turbine": (None, "kg"),
        #             "full_farm":   (EXPORT_CABLE_MASSES_T_PER_KM["Polyethylene"] * DISTANCE_TO_SHORE_KM * TON_TO_KG * N_EXPORT_CABLES, "kg"),
        #             "per_FU":      (EXPORT_CABLE_MASSES_T_PER_KM["Polyethylene"] * DISTANCE_TO_SHORE_KM * TON_TO_KG * N_EXPORT_CABLES * FU_FACTOR, "kg"),
        #         },
        #     },
        # },
        # "4. Offshore Substation": {
        #     "4.1 Steel": {
        #         "per_turbine": (None,                                                                    "kg"),
        #         "full_farm":   ((OSS_STEEL_UNALLOYED_T + OSS_STEEL_HIGHLY_ALLOYED_T) * TON_TO_KG,            "kg"),
        #         "per_FU":      ((OSS_STEEL_UNALLOYED_T + OSS_STEEL_HIGHLY_ALLOYED_T) * TON_TO_KG * FU_FACTOR,      "kg"),
        #     },
        #     "4.2 Copper": {
        #         "per_turbine": (None,                            "kg"),
        #         "full_farm":   (OSS_COPPER_T * TON_TO_KG,            "kg"),
        #         "per_FU":      (OSS_COPPER_T * TON_TO_KG * FU_FACTOR,      "kg"),
        #     },
        #     "4.3 Aluminium": {
        #         "per_turbine": (None,                            "kg"),
        #         "full_farm":   (OSS_ALUMINIUM_T * TON_TO_KG,         "kg"),
        #         "per_FU":      (OSS_ALUMINIUM_T * TON_TO_KG * FU_FACTOR,   "kg"),
        #     },
        #     "4.4 Polyethylene": {
        #         "per_turbine": (None,                            "kg"),
        #         "full_farm":   (OSS_POLYMER_T * TON_TO_KG,           "kg"),
        #         "per_FU":      (OSS_POLYMER_T * TON_TO_KG * FU_FACTOR,     "kg"),
        #     },
        #     "4.5 Lubricating oil": {
        #         "per_turbine": (None,                            "kg"),
        #         "full_farm":   (OSS_LUBRICANTS_T * TON_TO_KG,        "kg"),
        #         "per_FU":      (OSS_LUBRICANTS_T * TON_TO_KG * FU_FACTOR,  "kg"),
        #     },
        #     "4.6 Cast Iron": {
        #         "per_turbine": (None,                            "kg"),
        #         "full_farm":   (OSS_CAST_IRON_T * TON_TO_KG,         "kg"),
        #         "per_FU":      (OSS_CAST_IRON_T * TON_TO_KG * FU_FACTOR,   "kg"),
        #     },
        #     "4.7 Modified organic natural materials": {
        #         "4.7.1 Kraft paper": {
        #             "per_turbine": (None,                                                                                   "kg"),
        #             "full_farm":   (OSS_ORGANIC_MATERIALS_T * TON_TO_KG * ORGANIC_KRAFT_PAPER_FRACTION,                    "kg"),
        #             "per_FU":      (OSS_ORGANIC_MATERIALS_T * TON_TO_KG * ORGANIC_KRAFT_PAPER_FRACTION * FU_FACTOR,        "kg"),
        #         },
        #         "4.7.2 Vegetable oil methyl ester": {
        #             "per_turbine": (None,                                                                                   "kg"),
        #             "full_farm":   (OSS_ORGANIC_MATERIALS_T * TON_TO_KG * ORGANIC_VEGETAL_OIL_FRACTION,                    "kg"),
        #             "per_FU":      (OSS_ORGANIC_MATERIALS_T * TON_TO_KG * ORGANIC_VEGETAL_OIL_FRACTION * FU_FACTOR,        "kg"),
        #         },
        #     },
        #     "4.8 Ceramic / glass": {
        #         "per_turbine": (None,                                "kg"),
        #         "full_farm":   (OSS_CERAMIC_GLASS_T * TON_TO_KG,         "kg"),
        #         "per_FU":      (OSS_CERAMIC_GLASS_T * TON_TO_KG * FU_FACTOR,   "kg"),
        #     },
        #     "4.9 SF6 Gas": {
        #         "per_turbine": (None,                            "kg"),
        #         "full_farm":   (OSS_SF6_GAS_T * TON_TO_KG,           "kg"),
        #         "per_FU":      (OSS_SF6_GAS_T * TON_TO_KG * FU_FACTOR,     "kg"),
        #     },
        #     "4.10 Zinc alloys": {
        #         "per_turbine": (None,                            "kg"),
        #         "full_farm":   (OSS_ZINC_ALLOYS_T * TON_TO_KG,       "kg"),
        #         "per_FU":      (OSS_ZINC_ALLOYS_T * TON_TO_KG * FU_FACTOR, "kg"),
        #     },
        # },
        # "5. Onshore Substation": {
        #     "5.1 Steel": {
        #         "per_turbine": (None,                                                                    "kg"),
        #         "full_farm":   ((ONS_STEEL_UNALLOYED_T + ONS_STEEL_HIGHLY_ALLOYED_T) * TON_TO_KG,            "kg"),
        #         "per_FU":      ((ONS_STEEL_UNALLOYED_T + ONS_STEEL_HIGHLY_ALLOYED_T) * TON_TO_KG * FU_FACTOR,      "kg"),
        #     },
        #     "5.2 Copper": {
        #         "per_turbine": (None,                            "kg"),
        #         "full_farm":   (ONS_COPPER_T * TON_TO_KG,            "kg"),
        #         "per_FU":      (ONS_COPPER_T * TON_TO_KG * FU_FACTOR,      "kg"),
        #     },
        #     "5.3 Aluminium": {
        #         "per_turbine": (None,                            "kg"),
        #         "full_farm":   (ONS_ALUMINIUM_T * TON_TO_KG,         "kg"),
        #         "per_FU":      (ONS_ALUMINIUM_T * TON_TO_KG * FU_FACTOR,   "kg"),
        #     },
        #     "5.4 Polyethylene": {
        #         "per_turbine": (None,                            "kg"),
        #         "full_farm":   (ONS_POLYMER_T * TON_TO_KG,           "kg"),
        #         "per_FU":      (ONS_POLYMER_T * TON_TO_KG * FU_FACTOR,     "kg"),
        #     },
        #     "5.5 Lubricating oil": {
        #         "per_turbine": (None,                                        "kg"),
        #         "full_farm":   (ONS_LUBRICANTS_T * TON_TO_KG,               "kg"),
        #         "per_FU":      (ONS_LUBRICANTS_T * TON_TO_KG * FU_FACTOR,   "kg"),
        #     },
        #     "5.6 Cast Iron": {
        #         "per_turbine": (None,                            "kg"),
        #         "full_farm":   (ONS_CAST_IRON_T * TON_TO_KG,         "kg"),
        #         "per_FU":      (ONS_CAST_IRON_T * TON_TO_KG * FU_FACTOR,   "kg"),
        #     },
        #     "5.7 Modified organic natural materials": {
        #         "5.7.1 Kraft paper": {
        #             "per_turbine": (None,                                                                                   "kg"),
        #             "full_farm":   (ONS_ORGANIC_MATERIALS_T * TON_TO_KG * ORGANIC_KRAFT_PAPER_FRACTION,                    "kg"),
        #             "per_FU":      (ONS_ORGANIC_MATERIALS_T * TON_TO_KG * ORGANIC_KRAFT_PAPER_FRACTION * FU_FACTOR,        "kg"),
        #         },
        #         "5.7.2 Vegetable oil methyl ester": {
        #             "per_turbine": (None,                                                                                   "kg"),
        #             "full_farm":   (ONS_ORGANIC_MATERIALS_T * TON_TO_KG * ORGANIC_VEGETAL_OIL_FRACTION,                    "kg"),
        #             "per_FU":      (ONS_ORGANIC_MATERIALS_T * TON_TO_KG * ORGANIC_VEGETAL_OIL_FRACTION * FU_FACTOR,        "kg"),
        #         },
        #     },
        #     "5.8 Ceramic / glass": {
        #         "per_turbine": (None,                                "kg"),
        #         "full_farm":   (ONS_CERAMIC_GLASS_T * TON_TO_KG,         "kg"),
        #         "per_FU":      (ONS_CERAMIC_GLASS_T * TON_TO_KG * FU_FACTOR,   "kg"),
        #     },
        #     "5.9 SF6 Gas": {
        #         "per_turbine": (None,                            "kg"),
        #         "full_farm":   (ONS_SF6_GAS_T * TON_TO_KG,           "kg"),
        #         "per_FU":      (ONS_SF6_GAS_T * TON_TO_KG * FU_FACTOR,     "kg"),
        #     },
        #     "5.10 Concrete": {
        #         "per_turbine": (None,                            "kg"),
        #         "full_farm":   (ONS_CONCRETE_T * TON_TO_KG,          "kg"),
        #         "per_FU":      (ONS_CONCRETE_T * TON_TO_KG * FU_FACTOR,    "kg"),
        #     },
        # },
    }

    # =========================================================================
    # Preliminary calculations - Materials (accessors)
    # =========================================================================

    # DISABLED for now: only turbine Materials is run.
    # # Shorthand accessors to keep Manufacturing references concise
    # _T   = _MAT["1. Wind Turbine"]
    # _SUB = _MAT["2. Substructure"]
    # _EI  = _MAT["3. Electrical Infrastructure"]
    # _OSS = _MAT["4. Offshore Substation"]
    # _ONS = _MAT["5. Onshore Substation"]

    # DISABLED for now: only turbine Materials is run.
    # def _ff(d):
    #     """Return the full_farm numeric value from a leaf materials entry."""
    #     return d["full_farm"][0]

    # def _pt(d):
    #     """Return the per_turbine numeric value from a leaf materials entry."""
    #     return d["per_turbine"][0]

    # # Flat lookup: leaf key name → leaf mass dict, built from turbine and substructure materials
    # _MAT_FLAT = {}
    # def _build_mat_flat(d):
    #     for k, v in d.items():
    #         if isinstance(v, dict) and "per_turbine" in v:
    #             _MAT_FLAT[k] = v
    #         elif isinstance(v, dict):
    #             _build_mat_flat(v)
    # _build_mat_flat(_T)
    # _build_mat_flat(_SUB)
    # _build_mat_flat(_OSS)
    # _build_mat_flat(_ONS)

    # DISABLED for now: only Materials is run. Reintegrate the other life stages one at a time.
    # # =========================================================================
    # # Preliminary calculations - installation/decommissioning
    # # =========================================================================

    # # Total installation/decommissioning energy (MJ): sum of t/day × days × kg/t × MJ/kg across all activities
    # INSTALLATION_ENERGY_TOTAL_MJ = sum(
    #     t_per_day * days * TON_TO_KG * ENERGY_CONTENT_FUEL_MJ_PER_KG
    #     for t_per_day, days in INSTALLATION_ACTIVITIES.values()
    # )

    # # =========================================================================
    # # Preliminary calculations - Transport
    # # =========================================================================

    # # Vessel travel distance: the furthest any vessel sails from port to the site
    # VESSEL_TRANSPORT_DISTANCE_KM = max(PORT_DISTANCE_CTV_KM, PORT_DISTANCE_HLV_KM, PORT_DISTANCE_FSV_KM)

    # # Turbine transport mass (kg): total of the turbine Materials leaves
    # _TRANSPORT_WT_PT_KG = sum(_pt(leaf) for comp in _T.values() for leaf in comp.values())
    # _TRANSPORT_WT_KG    = _TRANSPORT_WT_PT_KG * N_TURBINES

    # _TRANSPORT_SUB_KG = (
    #     _ff(_SUB["2.1 Monopile"]["2.1.1 Monopile Steel"])                                     +
    #     _ff(_SUB["2.2 Transitioning piece"]["2.2.1 Transitioning piece Steel"])
    # )

    # _TRANSPORT_ARRAY_KG = (
    #     _ff(_EI["3.1 Array Cables 120mm2 (66kV)"]["3.1.1 Copper"])                            +
    #     _ff(_EI["3.1 Array Cables 120mm2 (66kV)"]["3.1.2 Polyethylene"])                      +
    #     _ff(_EI["3.1 Array Cables 120mm2 (66kV)"]["3.1.3 Lead"])                              +
    #     _ff(_EI["3.1 Array Cables 120mm2 (66kV)"]["3.1.4 Steel"])                             +
    #     _ff(_EI["3.1 Array Cables 120mm2 (66kV)"]["3.1.5 Glass"])                             +
    #     _ff(_EI["3.2 Array Cables 240mm2 (66kV)"]["3.2.1 Copper"])                            +
    #     _ff(_EI["3.2 Array Cables 240mm2 (66kV)"]["3.2.2 Polyethylene"])                      +
    #     _ff(_EI["3.2 Array Cables 240mm2 (66kV)"]["3.2.3 Lead"])                              +
    #     _ff(_EI["3.2 Array Cables 240mm2 (66kV)"]["3.2.4 Steel"])                             +
    #     _ff(_EI["3.2 Array Cables 240mm2 (66kV)"]["3.2.5 Glass"])                             +
    #     _ff(_EI["3.3 Array Cables 500mm2 (66kV)"]["3.3.1 Copper"])                            +
    #     _ff(_EI["3.3 Array Cables 500mm2 (66kV)"]["3.3.2 Polyethylene"])                      +
    #     _ff(_EI["3.3 Array Cables 500mm2 (66kV)"]["3.3.3 Lead"])                              +
    #     _ff(_EI["3.3 Array Cables 500mm2 (66kV)"]["3.3.4 Steel"])                             +
    #     _ff(_EI["3.3 Array Cables 500mm2 (66kV)"]["3.3.5 Glass"])                             +
    #     _ff(_EI["3.4 Array Cables 630mm2 (66kV)"]["3.4.1 Copper"])                            +
    #     _ff(_EI["3.4 Array Cables 630mm2 (66kV)"]["3.4.2 Polyethylene"])                      +
    #     _ff(_EI["3.4 Array Cables 630mm2 (66kV)"]["3.4.3 Lead"])                              +
    #     _ff(_EI["3.4 Array Cables 630mm2 (66kV)"]["3.4.4 Steel"])                             +
    #     _ff(_EI["3.4 Array Cables 630mm2 (66kV)"]["3.4.5 Glass"])                             +
    #     _ff(_EI["3.5 Array Cables 800mm2 (66kV)"]["3.5.1 Copper"])                            +
    #     _ff(_EI["3.5 Array Cables 800mm2 (66kV)"]["3.5.2 Polyethylene"])                      +
    #     _ff(_EI["3.5 Array Cables 800mm2 (66kV)"]["3.5.3 Lead"])                              +
    #     _ff(_EI["3.5 Array Cables 800mm2 (66kV)"]["3.5.4 Steel"])                             +
    #     _ff(_EI["3.5 Array Cables 800mm2 (66kV)"]["3.5.5 Glass"])                             +
    #     _ff(_EI["3.6 Array Cables 1000mm2 (66kV)"]["3.6.1 Copper"])                           +
    #     _ff(_EI["3.6 Array Cables 1000mm2 (66kV)"]["3.6.2 Polyethylene"])                     +
    #     _ff(_EI["3.6 Array Cables 1000mm2 (66kV)"]["3.6.3 Lead"])                             +
    #     _ff(_EI["3.6 Array Cables 1000mm2 (66kV)"]["3.6.4 Steel"])                            +
    #     _ff(_EI["3.6 Array Cables 1000mm2 (66kV)"]["3.6.5 Glass"])
    # )

    # _TRANSPORT_EXPORT_KG = (
    #     _ff(_EI["3.7 Export Cables"]["3.7.1 Copper"])                                         +
    #     _ff(_EI["3.7 Export Cables"]["3.7.2 Lead"])                                           +
    #     _ff(_EI["3.7 Export Cables"]["3.7.3 Steel"])                                          +
    #     _ff(_EI["3.7 Export Cables"]["3.7.4 Polyethylene"])
    # )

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

    # # =========================================================================
    # # Preliminary calculations - Operation and Maintenance
    # # =========================================================================

    # ZERO_INTERVENTIONS = 0  # No intervention data available for this component

    # # =========================================================================
    # # Preliminary calculations - End of Life
    # # =========================================================================

    # def _eol(material_key, factor_id, scenario, n_interventions=0):
    #     """Return the per-turbine EOL mass including O&M replacements: per_turbine_mass × (1 + n_interventions/N_TURBINES) × recovered × scenario_fraction."""
    #     pt_mass = _pt(_MAT_FLAT[material_key])
    #     return pt_mass * (1 + n_interventions / N_TURBINES) * EOL_FACTORS[factor_id]["recovered"] * EOL_FACTORS[factor_id][scenario]

    # def _eol_ff(material_key, factor_id, scenario):
    #     """Return the full-farm EOL mass for whole-farm materials: full_farm_mass × recovered × scenario_fraction."""
    #     ff_mass = _ff(_MAT_FLAT[material_key])
    #     return ff_mass * EOL_FACTORS[factor_id]["recovered"] * EOL_FACTORS[factor_id][scenario]

    # # Cable full-farm mass sums (kg) — used for EOL calculations
    # _EOL_ARRAY_120_KG = (
    #     _ff(_EI["3.1 Array Cables 120mm2 (66kV)"]["3.1.1 Copper"])                            +
    #     _ff(_EI["3.1 Array Cables 120mm2 (66kV)"]["3.1.2 Polyethylene"])                      +
    #     _ff(_EI["3.1 Array Cables 120mm2 (66kV)"]["3.1.3 Lead"])                              +
    #     _ff(_EI["3.1 Array Cables 120mm2 (66kV)"]["3.1.4 Steel"])                             +
    #     _ff(_EI["3.1 Array Cables 120mm2 (66kV)"]["3.1.5 Glass"])
    # )

    # _EOL_ARRAY_240_KG = (
    #     _ff(_EI["3.2 Array Cables 240mm2 (66kV)"]["3.2.1 Copper"])                            +
    #     _ff(_EI["3.2 Array Cables 240mm2 (66kV)"]["3.2.2 Polyethylene"])                      +
    #     _ff(_EI["3.2 Array Cables 240mm2 (66kV)"]["3.2.3 Lead"])                              +
    #     _ff(_EI["3.2 Array Cables 240mm2 (66kV)"]["3.2.4 Steel"])                             +
    #     _ff(_EI["3.2 Array Cables 240mm2 (66kV)"]["3.2.5 Glass"])
    # )

    # _EOL_ARRAY_500_KG = (
    #     _ff(_EI["3.3 Array Cables 500mm2 (66kV)"]["3.3.1 Copper"])                            +
    #     _ff(_EI["3.3 Array Cables 500mm2 (66kV)"]["3.3.2 Polyethylene"])                      +
    #     _ff(_EI["3.3 Array Cables 500mm2 (66kV)"]["3.3.3 Lead"])                              +
    #     _ff(_EI["3.3 Array Cables 500mm2 (66kV)"]["3.3.4 Steel"])                             +
    #     _ff(_EI["3.3 Array Cables 500mm2 (66kV)"]["3.3.5 Glass"])
    # )

    # _EOL_ARRAY_630_KG = (
    #     _ff(_EI["3.4 Array Cables 630mm2 (66kV)"]["3.4.1 Copper"])                            +
    #     _ff(_EI["3.4 Array Cables 630mm2 (66kV)"]["3.4.2 Polyethylene"])                      +
    #     _ff(_EI["3.4 Array Cables 630mm2 (66kV)"]["3.4.3 Lead"])                              +
    #     _ff(_EI["3.4 Array Cables 630mm2 (66kV)"]["3.4.4 Steel"])                             +
    #     _ff(_EI["3.4 Array Cables 630mm2 (66kV)"]["3.4.5 Glass"])
    # )

    # _EOL_ARRAY_800_KG = (
    #     _ff(_EI["3.5 Array Cables 800mm2 (66kV)"]["3.5.1 Copper"])                            +
    #     _ff(_EI["3.5 Array Cables 800mm2 (66kV)"]["3.5.2 Polyethylene"])                      +
    #     _ff(_EI["3.5 Array Cables 800mm2 (66kV)"]["3.5.3 Lead"])                              +
    #     _ff(_EI["3.5 Array Cables 800mm2 (66kV)"]["3.5.4 Steel"])                             +
    #     _ff(_EI["3.5 Array Cables 800mm2 (66kV)"]["3.5.5 Glass"])
    # )

    # _EOL_ARRAY_1000_KG = (
    #     _ff(_EI["3.6 Array Cables 1000mm2 (66kV)"]["3.6.1 Copper"])                           +
    #     _ff(_EI["3.6 Array Cables 1000mm2 (66kV)"]["3.6.2 Polyethylene"])                     +
    #     _ff(_EI["3.6 Array Cables 1000mm2 (66kV)"]["3.6.3 Lead"])                             +
    #     _ff(_EI["3.6 Array Cables 1000mm2 (66kV)"]["3.6.4 Steel"])                            +
    #     _ff(_EI["3.6 Array Cables 1000mm2 (66kV)"]["3.6.5 Glass"])
    # )

    # # Register cable totals in _MAT_FLAT so _eol_ff() can look them up like any other material
    # _MAT_FLAT["3.1 Array Cables 120mm2 (66kV)"]  = {"per_turbine": (None, "kg"), "full_farm": (_EOL_ARRAY_120_KG, "kg"), "per_FU": (_EOL_ARRAY_120_KG * FU_FACTOR, "kg")}
    # _MAT_FLAT["3.2 Array Cables 240mm2 (66kV)"]  = {"per_turbine": (None, "kg"), "full_farm": (_EOL_ARRAY_240_KG, "kg"), "per_FU": (_EOL_ARRAY_240_KG * FU_FACTOR, "kg")}
    # _MAT_FLAT["3.3 Array Cables 500mm2 (66kV)"]  = {"per_turbine": (None, "kg"), "full_farm": (_EOL_ARRAY_500_KG, "kg"), "per_FU": (_EOL_ARRAY_500_KG * FU_FACTOR, "kg")}
    # _MAT_FLAT["3.4 Array Cables 630mm2 (66kV)"]  = {"per_turbine": (None, "kg"), "full_farm": (_EOL_ARRAY_630_KG, "kg"), "per_FU": (_EOL_ARRAY_630_KG * FU_FACTOR, "kg")}
    # _MAT_FLAT["3.5 Array Cables 800mm2 (66kV)"]  = {"per_turbine": (None, "kg"), "full_farm": (_EOL_ARRAY_800_KG, "kg"), "per_FU": (_EOL_ARRAY_800_KG * FU_FACTOR, "kg")}
    # _MAT_FLAT["3.6 Array Cables 1000mm2 (66kV)"] = {"per_turbine": (None, "kg"), "full_farm": (_EOL_ARRAY_1000_KG, "kg"), "per_FU": (_EOL_ARRAY_1000_KG * FU_FACTOR, "kg")}
    # _MAT_FLAT["3.7 Export Cables"]               = {"per_turbine": (None, "kg"), "full_farm": (_TRANSPORT_EXPORT_KG, "kg"), "per_FU": (_TRANSPORT_EXPORT_KG * FU_FACTOR, "kg")}


    # # =========================================================================
    # # Preliminary calculations - Manufacturing (turbine part, v1)
    # # =========================================================================

    # _MANUF_KEYS = ["1. Steel", "2. Chromium Steel", "3. Copper", "4. Cast Iron", "5. Polyethylene PE"]

    # # Turbine kg per turbine feeding each entry (MANUFACTURING_TURBINE_MATERIALS:
    # # Steel → 1. Steel, Cu → 3. Copper; other entries get 0 turbine contribution)
    # _MANUF_TURBINE_PT = {
    #     key: sum(kg for materials in TURBINE_INVENTORY_KG.values()
    #              for m, kg in materials.items() if m in MANUFACTURING_TURBINE_MATERIALS[key])
    #     for key in _MANUF_KEYS
    # }

    # def _tm(lca_component, material):
    #     """kg per turbine of one material in one LCA component of the upscaling (0 if absent)."""
    #     return TURBINE_INVENTORY_KG.get(lca_component, {}).get(material, 0.0)

    # # O&M replacement terms (farm level), kept from v0 but mapped to the new
    # # component split. All 0 in v1 (N_INTERVENTIONS = 0).
    # _MANUF_REPLACEMENTS = {
    #     "1. Steel": (
    #         _tm("1.3 Main Shaft and Bearings", "Steel") * N_INTERVENTIONS["drive_train"]            +
    #         _tm("1.4 Generator", "Steel")               * N_INTERVENTIONS["generator"]              +
    #         _tm("1.5 Brake", "Steel")                   * N_INTERVENTIONS["hydraulic_pitch_system"] +
    #         _tm("1.8 Yaw System (Nacelle)", "Steel")    * N_INTERVENTIONS["yaw_system"]
    #     ),
    #     # v0: generator electrical steel × generator interventions (no separate electrical steel in the v1 BoM)
    #     "2. Chromium Steel": 0.0,
    #     "3. Copper": (
    #         _tm("1.4 Generator", "Cu")                      * N_INTERVENTIONS["generator"]          +
    #         _tm("1.10 HVAC_and_auxiliarie (Nacelle)", "Cu") * N_INTERVENTIONS["electrical_system"]
    #     ),
    #     "4. Cast Iron": 0.0,
    #     # v0: internal cabling plastic × electrical_system interventions (no plastic in the v1 BoM)
    #     "5. Polyethylene PE": 0.0,
    # }

    # # Non-turbine terms (farm level), unchanged from v0
    # _MANUF_NON_TURBINE = {
    #     "1. Steel": (
    #         _ff(_SUB["2.1 Monopile"]["2.1.1 Monopile Steel"])                       +
    #         _ff(_SUB["2.2 Transitioning piece"]["2.2.1 Transitioning piece Steel"]) +
    #         _ff(_OSS["4.1 Steel"])                                                  +
    #         _ff(_ONS["5.1 Steel"])
    #     ),
    #     "2. Chromium Steel":  0.0,
    #     "3. Copper":          _ff(_OSS["4.2 Copper"]) + _ff(_ONS["5.2 Copper"]),
    #     "4. Cast Iron":       _ff(_OSS["4.6 Cast Iron"]) + _ff(_ONS["5.6 Cast Iron"]),
    #     "5. Polyethylene PE": _ff(_OSS["4.4 Polyethylene"]) + _ff(_ONS["5.4 Polyethylene"]),
    # }

    # def _manuf_entry(key):
    #     """Manufacturing leaf: per_turbine = turbine only; full_farm adds replacements and non-turbine terms."""
    #     ff = _MANUF_TURBINE_PT[key] * N_TURBINES + _MANUF_REPLACEMENTS[key] + _MANUF_NON_TURBINE[key]
    #     return {
    #         "per_turbine": (_MANUF_TURBINE_PT[key], "kg"),
    #         "full_farm":   (ff,                     "kg"),
    #         "per_FU":      (ff * FU_FACTOR,         "kg"),
    #     }


    INVENTORY_MASSES = {

        "Materials": _MAT,

        # DISABLED for now: only Materials is run. Reintegrate the other life stages one at a time.
        # # =========================================================================
        # # MANUFACTURING
        # # =========================================================================
        # "Manufacturing": {
        #     "1. Steel":           _manuf_entry("1. Steel"),
        #     "2. Chromium Steel":  _manuf_entry("2. Chromium Steel"),
        #     "3. Copper":          _manuf_entry("3. Copper"),
        #     "4. Cast Iron":       _manuf_entry("4. Cast Iron"),
        #     "5. Polyethylene PE": _manuf_entry("5. Polyethylene PE"),
        #     "6. Inter-array cables": {
        #         "6.1 Copper": {
        #             "per_turbine": (None, "kg"),
        #             "full_farm": (
        #                 _ff(_EI["3.1 Array Cables 120mm2 (66kV)"]["3.1.1 Copper"]) +
        #                 _ff(_EI["3.2 Array Cables 240mm2 (66kV)"]["3.2.1 Copper"]) +
        #                 _ff(_EI["3.3 Array Cables 500mm2 (66kV)"]["3.3.1 Copper"]) +
        #                 _ff(_EI["3.4 Array Cables 630mm2 (66kV)"]["3.4.1 Copper"]) +
        #                 _ff(_EI["3.5 Array Cables 800mm2 (66kV)"]["3.5.1 Copper"]) +
        #                 _ff(_EI["3.6 Array Cables 1000mm2 (66kV)"]["3.6.1 Copper"]),
        #                 "kg",
        #             ),
        #             "per_FU": (
        #                 (
        #                 _ff(_EI["3.1 Array Cables 120mm2 (66kV)"]["3.1.1 Copper"]) +
        #                 _ff(_EI["3.2 Array Cables 240mm2 (66kV)"]["3.2.1 Copper"]) +
        #                 _ff(_EI["3.3 Array Cables 500mm2 (66kV)"]["3.3.1 Copper"]) +
        #                 _ff(_EI["3.4 Array Cables 630mm2 (66kV)"]["3.4.1 Copper"]) +
        #                 _ff(_EI["3.5 Array Cables 800mm2 (66kV)"]["3.5.1 Copper"]) +
        #                 _ff(_EI["3.6 Array Cables 1000mm2 (66kV)"]["3.6.1 Copper"])
        #                 ) * FU_FACTOR,
        #                 "kg",
        #             ),
        #         },
        #         "6.2 Steel": {
        #             "per_turbine": (None, "kg"),
        #             "full_farm": (
        #                 _ff(_EI["3.1 Array Cables 120mm2 (66kV)"]["3.1.4 Steel"]) +
        #                 _ff(_EI["3.2 Array Cables 240mm2 (66kV)"]["3.2.4 Steel"]) +
        #                 _ff(_EI["3.3 Array Cables 500mm2 (66kV)"]["3.3.4 Steel"]) +
        #                 _ff(_EI["3.4 Array Cables 630mm2 (66kV)"]["3.4.4 Steel"]) +
        #                 _ff(_EI["3.5 Array Cables 800mm2 (66kV)"]["3.5.4 Steel"]) +
        #                 _ff(_EI["3.6 Array Cables 1000mm2 (66kV)"]["3.6.4 Steel"]),
        #                 "kg",
        #             ),
        #             "per_FU": (
        #                 (
        #                 _ff(_EI["3.1 Array Cables 120mm2 (66kV)"]["3.1.4 Steel"]) +
        #                 _ff(_EI["3.2 Array Cables 240mm2 (66kV)"]["3.2.4 Steel"]) +
        #                 _ff(_EI["3.3 Array Cables 500mm2 (66kV)"]["3.3.4 Steel"]) +
        #                 _ff(_EI["3.4 Array Cables 630mm2 (66kV)"]["3.4.4 Steel"]) +
        #                 _ff(_EI["3.5 Array Cables 800mm2 (66kV)"]["3.5.4 Steel"]) +
        #                 _ff(_EI["3.6 Array Cables 1000mm2 (66kV)"]["3.6.4 Steel"])
        #                 ) * FU_FACTOR,
        #                 "kg",
        #             ),
        #         },
        #         "6.3 Polyethylene PE": {
        #             "per_turbine": (None, "kg"),
        #             "full_farm": (
        #                 _ff(_EI["3.1 Array Cables 120mm2 (66kV)"]["3.1.2 Polyethylene"]) +
        #                 _ff(_EI["3.2 Array Cables 240mm2 (66kV)"]["3.2.2 Polyethylene"]) +
        #                 _ff(_EI["3.3 Array Cables 500mm2 (66kV)"]["3.3.2 Polyethylene"]) +
        #                 _ff(_EI["3.4 Array Cables 630mm2 (66kV)"]["3.4.2 Polyethylene"]) +
        #                 _ff(_EI["3.5 Array Cables 800mm2 (66kV)"]["3.5.2 Polyethylene"]) +
        #                 _ff(_EI["3.6 Array Cables 1000mm2 (66kV)"]["3.6.2 Polyethylene"]),
        #                 "kg",
        #             ),
        #             "per_FU": (
        #                 (
        #                 _ff(_EI["3.1 Array Cables 120mm2 (66kV)"]["3.1.2 Polyethylene"]) +
        #                 _ff(_EI["3.2 Array Cables 240mm2 (66kV)"]["3.2.2 Polyethylene"]) +
        #                 _ff(_EI["3.3 Array Cables 500mm2 (66kV)"]["3.3.2 Polyethylene"]) +
        #                 _ff(_EI["3.4 Array Cables 630mm2 (66kV)"]["3.4.2 Polyethylene"]) +
        #                 _ff(_EI["3.5 Array Cables 800mm2 (66kV)"]["3.5.2 Polyethylene"]) +
        #                 _ff(_EI["3.6 Array Cables 1000mm2 (66kV)"]["3.6.2 Polyethylene"])
        #                 ) * FU_FACTOR,
        #                 "kg",
        #             ),
        #         },
        #     },
        #     "7. Export Cables": {
        #         "7.1 Copper": {
        #             "per_turbine": (None, "kg"),
        #             "full_farm":   (_ff(_EI["3.7 Export Cables"]["3.7.1 Copper"]),        "kg"),
        #             "per_FU":      (_ff(_EI["3.7 Export Cables"]["3.7.1 Copper"]) * FU_FACTOR,  "kg"),
        #         },
        #         "7.2 Steel": {
        #             "per_turbine": (None, "kg"),
        #             "full_farm":   (_ff(_EI["3.7 Export Cables"]["3.7.3 Steel"]),         "kg"),
        #             "per_FU":      (_ff(_EI["3.7 Export Cables"]["3.7.3 Steel"]) * FU_FACTOR,   "kg"),
        #         },
        #         "7.3 Polyethylene PE": {
        #             "per_turbine": (None, "kg"),
        #             "full_farm":   (_ff(_EI["3.7 Export Cables"]["3.7.4 Polyethylene"]),       "kg"),
        #             "per_FU":      (_ff(_EI["3.7 Export Cables"]["3.7.4 Polyethylene"]) * FU_FACTOR, "kg"),
        #         },
        #     },
        # },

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

        # # =========================================================================
        # # INSTALLATION
        # # =========================================================================
        # "Installation": {
        #     "1. Total Vessel Fuel Consumption": {
        #         "per_turbine": (None,                                           "MJ"),
        #         "full_farm":   (INSTALLATION_ENERGY_TOTAL_MJ,                   "MJ"),
        #         "per_FU":      (INSTALLATION_ENERGY_TOTAL_MJ * FU_FACTOR,       "MJ"),
        #     },
        # },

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
        # # =========================================================================
        # # DECOMMISSIONING
        # # =========================================================================
        # "Decommissioning": {
        #     "1. Total Vessel Fuel Consumption": {
        #         "per_turbine": (None,                                           "MJ"),
        #         "full_farm":   (INSTALLATION_ENERGY_TOTAL_MJ,                   "MJ"),
        #         "per_FU":      (INSTALLATION_ENERGY_TOTAL_MJ * FU_FACTOR,       "MJ"),
        #     },
        # },

        # # =========================================================================
        # # END OF LIFE
        # # =========================================================================
        # "End of life": {
        #         # TODO v2: turbine end of life for the upscaling components
        #         # (original module: Special Course - LCA/winpact/LCA_module)
        #         "1. Wind Turbine": {},
        #         "2. Substructure": {
        #             "2.1 Monopile": {
        #                 "2.1.1 Monopile Steel Recycling": {
        #                     "per_turbine": (_eol("2.1.1 Monopile Steel",                   11, "recycled"),                        "kg"),
        #                     "full_farm":   (_eol("2.1.1 Monopile Steel",                   11, "recycled") * N_TURBINES,           "kg"),
        #                     "per_FU":      (_eol("2.1.1 Monopile Steel",                   11, "recycled") * N_TURBINES * FU_FACTOR, "kg"),
        #                 },
        #                 "2.1.1 Monopile Steel Landfill": {
        #                     "per_turbine": (_eol("2.1.1 Monopile Steel",                   11, "landfill"),                        "kg"),
        #                     "full_farm":   (_eol("2.1.1 Monopile Steel",                   11, "landfill") * N_TURBINES,           "kg"),
        #                     "per_FU":      (_eol("2.1.1 Monopile Steel",                   11, "landfill") * N_TURBINES * FU_FACTOR, "kg"),
        #                 },
        #             },
        #             "2.2 Transitioning piece": {
        #                 "2.2.1 Transitioning piece Steel Recycling": {
        #                     "per_turbine": (_eol("2.2.1 Transitioning piece Steel",        1, "recycled"),                        "kg"),
        #                     "full_farm":   (_eol("2.2.1 Transitioning piece Steel",        1, "recycled") * N_TURBINES,           "kg"),
        #                     "per_FU":      (_eol("2.2.1 Transitioning piece Steel",        1, "recycled") * N_TURBINES * FU_FACTOR, "kg"),
        #                 },
        #                 "2.2.1 Transitioning piece Steel Landfill": {
        #                     "per_turbine": (_eol("2.2.1 Transitioning piece Steel",        1, "landfill"),                        "kg"),
        #                     "full_farm":   (_eol("2.2.1 Transitioning piece Steel",        1, "landfill") * N_TURBINES,           "kg"),
        #                     "per_FU":      (_eol("2.2.1 Transitioning piece Steel",        1, "landfill") * N_TURBINES * FU_FACTOR, "kg"),
        #                 },
        #             },
        #         },
        #         "3. Electrical Infrastructure": {
        #             "3.1 Array Cables 120mm2 (66kV)": {
        #                 "per_turbine": (None,                                                                        "kg"),
        #                 "full_farm":   (_eol_ff("3.1 Array Cables 120mm2 (66kV)", 8, "recycled"),                   "kg"),
        #                 "per_FU":      (_eol_ff("3.1 Array Cables 120mm2 (66kV)", 8, "recycled") * FU_FACTOR,       "kg"),
        #             },
        #             "3.2 Array Cables 240mm2 (66kV)": {
        #                 "per_turbine": (None,                                                                        "kg"),
        #                 "full_farm":   (_eol_ff("3.2 Array Cables 240mm2 (66kV)", 8, "recycled"),                   "kg"),
        #                 "per_FU":      (_eol_ff("3.2 Array Cables 240mm2 (66kV)", 8, "recycled") * FU_FACTOR,       "kg"),
        #             },
        #             "3.3 Array Cables 500mm2 (66kV)": {
        #                 "per_turbine": (None,                                                                        "kg"),
        #                 "full_farm":   (_eol_ff("3.3 Array Cables 500mm2 (66kV)", 8, "recycled"),                   "kg"),
        #                 "per_FU":      (_eol_ff("3.3 Array Cables 500mm2 (66kV)", 8, "recycled") * FU_FACTOR,       "kg"),
        #             },
        #             "3.4 Array Cables 630mm2 (66kV)": {
        #                 "per_turbine": (None,                                                                        "kg"),
        #                 "full_farm":   (_eol_ff("3.4 Array Cables 630mm2 (66kV)", 8, "recycled"),                   "kg"),
        #                 "per_FU":      (_eol_ff("3.4 Array Cables 630mm2 (66kV)", 8, "recycled") * FU_FACTOR,       "kg"),
        #             },
        #             "3.5 Array Cables 800mm2 (66kV)": {
        #                 "per_turbine": (None,                                                                        "kg"),
        #                 "full_farm":   (_eol_ff("3.5 Array Cables 800mm2 (66kV)", 8, "recycled"),                   "kg"),
        #                 "per_FU":      (_eol_ff("3.5 Array Cables 800mm2 (66kV)", 8, "recycled") * FU_FACTOR,       "kg"),
        #             },
        #             "3.6 Array Cables 1000mm2 (66kV)": {
        #                 "per_turbine": (None,                                                                        "kg"),
        #                 "full_farm":   (_eol_ff("3.6 Array Cables 1000mm2 (66kV)", 8, "recycled"),                  "kg"),
        #                 "per_FU":      (_eol_ff("3.6 Array Cables 1000mm2 (66kV)", 8, "recycled") * FU_FACTOR,      "kg"),
        #             },
        #             "3.7 Export Cables": {
        #                 "per_turbine": (None,                                                                        "kg"),
        #                 "full_farm":   (_eol_ff("3.7 Export Cables",               8, "recycled"),                   "kg"),
        #                 "per_FU":      (_eol_ff("3.7 Export Cables",               8, "recycled") * FU_FACTOR,       "kg"),
        #             },
        #             "3.8 Offshore Substation": {
        #                 "3.8.1 Offshore Substation Steel Recycling": {
        #                     "per_turbine": (None,                                                               "kg"),
        #                     "full_farm":   (_eol_ff("4.1 Steel", 3, "recycled"),                               "kg"),
        #                     "per_FU":      (_eol_ff("4.1 Steel", 3, "recycled") * FU_FACTOR,                   "kg"),
        #                 },
        #                 "3.8.1 Offshore Substation Steel Landfill": {
        #                     "per_turbine": (None,                                                               "kg"),
        #                     "full_farm":   (_eol_ff("4.1 Steel", 3, "landfill"),                               "kg"),
        #                     "per_FU":      (_eol_ff("4.1 Steel", 3, "landfill") * FU_FACTOR,                   "kg"),
        #                 },
        #                 "3.8.2 Offshore Substation Copper Recycling": {
        #                     "per_turbine": (None,                                                               "kg"),
        #                     "full_farm":   (_eol_ff("4.2 Copper", 3, "recycled"),                              "kg"),
        #                     "per_FU":      (_eol_ff("4.2 Copper", 3, "recycled") * FU_FACTOR,                  "kg"),
        #                 },
        #                 "3.8.2 Offshore Substation Copper Landfill": {
        #                     "per_turbine": (None,                                                               "kg"),
        #                     "full_farm":   (_eol_ff("4.2 Copper", 3, "landfill"),                              "kg"),
        #                     "per_FU":      (_eol_ff("4.2 Copper", 3, "landfill") * FU_FACTOR,                  "kg"),
        #                 },
        #                 "3.8.3 Offshore Substation Aluminium Recycling": {
        #                     "per_turbine": (None,                                                               "kg"),
        #                     "full_farm":   (_eol_ff("4.3 Aluminium", 3, "recycled"),                           "kg"),
        #                     "per_FU":      (_eol_ff("4.3 Aluminium", 3, "recycled") * FU_FACTOR,               "kg"),
        #                 },
        #                 "3.8.3 Offshore Substation Aluminium Landfill": {
        #                     "per_turbine": (None,                                                               "kg"),
        #                     "full_farm":   (_eol_ff("4.3 Aluminium", 3, "landfill"),                           "kg"),
        #                     "per_FU":      (_eol_ff("4.3 Aluminium", 3, "landfill") * FU_FACTOR,               "kg"),
        #                 },
        #                 "3.8.4 Offshore Substation Polyethylene Incineration": {
        #                     "per_turbine": (None,                                                               "kg"),
        #                     "full_farm":   (_eol_ff("4.4 Polyethylene", 6, "incineration"),                    "kg"),
        #                     "per_FU":      (_eol_ff("4.4 Polyethylene", 6, "incineration") * FU_FACTOR,        "kg"),
        #                 },
        #                 "3.8.4 Offshore Substation Polyethylene Landfill": {
        #                     "per_turbine": (None,                                                               "kg"),
        #                     "full_farm":   (_eol_ff("4.4 Polyethylene", 6, "landfill"),                        "kg"),
        #                     "per_FU":      (_eol_ff("4.4 Polyethylene", 6, "landfill") * FU_FACTOR,            "kg"),
        #                 },
        #                 "3.8.5 Offshore Substation Lubricating Oil Incineration": {
        #                     "per_turbine": (None,                                                               "kg"),
        #                     "full_farm":   (_eol_ff("4.5 Lubricating oil", 5, "incineration"),                 "kg"),
        #                     "per_FU":      (_eol_ff("4.5 Lubricating oil", 5, "incineration") * FU_FACTOR,     "kg"),
        #                 },
        #                 "3.8.6 Offshore Substation Cast Iron Recycling": {
        #                     "per_turbine": (None,                                                               "kg"),
        #                     "full_farm":   (_eol_ff("4.6 Cast Iron", 3, "recycled"),                           "kg"),
        #                     "per_FU":      (_eol_ff("4.6 Cast Iron", 3, "recycled") * FU_FACTOR,               "kg"),
        #                 },
        #                 "3.8.6 Offshore Substation Cast Iron Landfill": {
        #                     "per_turbine": (None,                                                               "kg"),
        #                     "full_farm":   (_eol_ff("4.6 Cast Iron", 3, "landfill"),                           "kg"),
        #                     "per_FU":      (_eol_ff("4.6 Cast Iron", 3, "landfill") * FU_FACTOR,               "kg"),
        #                 },
        #                 "3.8.7 Modified Organic Natural Materials": {
        #                     "3.8.7.1 Kraft Paper": {
        #                         "per_turbine": (None,       "kg"),
        #                         "full_farm":   (None,       "kg"),
        #                         "per_FU":      (None,       "kg"),
        #                     },
        #                     "3.8.7.2 Vegetable Oil Methyl Ester Incineration": {
        #                         "per_turbine": (None,                                                                               "kg"),
        #                         "full_farm":   (_eol_ff("4.7.2 Vegetable oil methyl ester", 5, "incineration"),                    "kg"),
        #                         "per_FU":      (_eol_ff("4.7.2 Vegetable oil methyl ester", 5, "incineration") * FU_FACTOR,        "kg"),
        #                     },
        #                 },
        #                 "3.8.8 Ceramic / Glass Landfill": {
        #                     "per_turbine": (None,                                                               "kg"),
        #                     "full_farm":   (_eol_ff("4.8 Ceramic / glass", 13, "landfill"),                    "kg"),
        #                     "per_FU":      (_eol_ff("4.8 Ceramic / glass", 13, "landfill") * FU_FACTOR,        "kg"),
        #                 },
        #                 "3.8.9 SF6 Gas": {
        #                     "per_turbine": (None,       "kg"),
        #                     "full_farm":   (None,       "kg"),
        #                     "per_FU":      (None,       "kg"),
        #                 },
        #                 "3.8.10 Offshore Substation Zinc Alloys Recycling": {
        #                     "per_turbine": (None,                                                               "kg"),
        #                     "full_farm":   (_eol_ff("4.10 Zinc alloys", 3, "recycled"),                        "kg"),
        #                     "per_FU":      (_eol_ff("4.10 Zinc alloys", 3, "recycled") * FU_FACTOR,            "kg"),
        #                 },
        #                 "3.8.10 Offshore Substation Zinc Alloys Landfill": {
        #                     "per_turbine": (None,                                                               "kg"),
        #                     "full_farm":   (_eol_ff("4.10 Zinc alloys", 3, "landfill"),                        "kg"),
        #                     "per_FU":      (_eol_ff("4.10 Zinc alloys", 3, "landfill") * FU_FACTOR,            "kg"),
        #                 },
        #             },
        #             "3.9 Onshore Substation": {
        #                 "3.9.1 Onshore Substation Steel Recycling": {
        #                     "per_turbine": (None,                                                               "kg"),
        #                     "full_farm":   (_eol_ff("5.1 Steel", 3, "recycled"),                               "kg"),
        #                     "per_FU":      (_eol_ff("5.1 Steel", 3, "recycled") * FU_FACTOR,                   "kg"),
        #                 },
        #                 "3.9.1 Onshore Substation Steel Landfill": {
        #                     "per_turbine": (None,                                                               "kg"),
        #                     "full_farm":   (_eol_ff("5.1 Steel", 3, "landfill"),                               "kg"),
        #                     "per_FU":      (_eol_ff("5.1 Steel", 3, "landfill") * FU_FACTOR,                   "kg"),
        #                 },
        #                 "3.9.2 Onshore Substation Copper Recycling": {
        #                     "per_turbine": (None,                                                               "kg"),
        #                     "full_farm":   (_eol_ff("5.2 Copper", 3, "recycled"),                              "kg"),
        #                     "per_FU":      (_eol_ff("5.2 Copper", 3, "recycled") * FU_FACTOR,                  "kg"),
        #                 },
        #                 "3.9.2 Onshore Substation Copper Landfill": {
        #                     "per_turbine": (None,                                                               "kg"),
        #                     "full_farm":   (_eol_ff("5.2 Copper", 3, "landfill"),                              "kg"),
        #                     "per_FU":      (_eol_ff("5.2 Copper", 3, "landfill") * FU_FACTOR,                  "kg"),
        #                 },
        #                 "3.9.3 Onshore Substation Aluminium Recycling": {
        #                     "per_turbine": (None,                                                               "kg"),
        #                     "full_farm":   (_eol_ff("5.3 Aluminium", 3, "recycled"),                           "kg"),
        #                     "per_FU":      (_eol_ff("5.3 Aluminium", 3, "recycled") * FU_FACTOR,               "kg"),
        #                 },
        #                 "3.9.3 Onshore Substation Aluminium Landfill": {
        #                     "per_turbine": (None,                                                               "kg"),
        #                     "full_farm":   (_eol_ff("5.3 Aluminium", 3, "landfill"),                           "kg"),
        #                     "per_FU":      (_eol_ff("5.3 Aluminium", 3, "landfill") * FU_FACTOR,               "kg"),
        #                 },
        #                 "3.9.4 Onshore Substation Polyethylene Incineration": {
        #                     "per_turbine": (None,                                                               "kg"),
        #                     "full_farm":   (_eol_ff("5.4 Polyethylene", 4, "incineration"),                    "kg"),
        #                     "per_FU":      (_eol_ff("5.4 Polyethylene", 4, "incineration") * FU_FACTOR,        "kg"),
        #                 },
        #                 "3.9.4 Onshore Substation Polyethylene Landfill": {
        #                     "per_turbine": (None,                                                               "kg"),
        #                     "full_farm":   (_eol_ff("5.4 Polyethylene", 4, "landfill"),                        "kg"),
        #                     "per_FU":      (_eol_ff("5.4 Polyethylene", 4, "landfill") * FU_FACTOR,            "kg"),
        #                 },
        #                 "3.9.5 Onshore Substation Lubricating Oil Incineration": {
        #                     "per_turbine": (None,                                                               "kg"),
        #                     "full_farm":   (_eol_ff("5.5 Lubricating oil", 5, "incineration"),                 "kg"),
        #                     "per_FU":      (_eol_ff("5.5 Lubricating oil", 5, "incineration") * FU_FACTOR,     "kg"),
        #                 },
        #                 "3.9.6 Onshore Substation Cast Iron Recycling": {
        #                     "per_turbine": (None,                                                               "kg"),
        #                     "full_farm":   (_eol_ff("5.6 Cast Iron", 3, "recycled"),                           "kg"),
        #                     "per_FU":      (_eol_ff("5.6 Cast Iron", 3, "recycled") * FU_FACTOR,               "kg"),
        #                 },
        #                 "3.9.6 Onshore Substation Cast Iron Landfill": {
        #                     "per_turbine": (None,                                                               "kg"),
        #                     "full_farm":   (_eol_ff("5.6 Cast Iron", 3, "landfill"),                           "kg"),
        #                     "per_FU":      (_eol_ff("5.6 Cast Iron", 3, "landfill") * FU_FACTOR,               "kg"),
        #                 },
        #                 "3.9.7 Modified Organic Natural Materials": {
        #                     "3.9.7.1 Kraft Paper": {
        #                         "per_turbine": (None,       "kg"),
        #                         "full_farm":   (None,       "kg"),
        #                         "per_FU":      (None,       "kg"),
        #                     },
        #                     "3.9.7.2 Vegetable Oil Methyl Ester Incineration": {
        #                         "per_turbine": (None,                                                                               "kg"),
        #                         "full_farm":   (_eol_ff("5.7.2 Vegetable oil methyl ester", 5, "incineration"),                    "kg"),
        #                         "per_FU":      (_eol_ff("5.7.2 Vegetable oil methyl ester", 5, "incineration") * FU_FACTOR,        "kg"),
        #                     },
        #                 },
        #                 "3.9.8 Ceramic / Glass Landfill": {
        #                     "per_turbine": (None,                                                               "kg"),
        #                     "full_farm":   (_eol_ff("5.8 Ceramic / glass", 13, "landfill"),                    "kg"),
        #                     "per_FU":      (_eol_ff("5.8 Ceramic / glass", 13, "landfill") * FU_FACTOR,        "kg"),
        #                 },
        #                 "3.9.9 SF6 Gas": {
        #                     "per_turbine": (None,       "kg"),
        #                     "full_farm":   (None,       "kg"),
        #                     "per_FU":      (None,       "kg"),
        #                 },
        #                 "3.9.10 Onshore Substation Concrete Landfill": {
        #                     "per_turbine": (None,                                                               "kg"),
        #                     "full_farm":   (_eol_ff("5.10 Concrete", 12, "landfill"),                          "kg"),
        #                     "per_FU":      (_eol_ff("5.10 Concrete", 12, "landfill") * FU_FACTOR,              "kg"),
        #                 },
        #             },
        #         },
        #     },
    }

    # =========================================================================
    # Check: no upscaling mass lost
    # =========================================================================
    _check_upscaling_coverage(COMPONENT_MATERIALS_KG, _used)

    return INVENTORY_MASSES


# =============================================================================
# Module-level inventory (used by lca_analysis.ipynb)
# =============================================================================
# Built from the exported file of the smallest target power
INVENTORY_MASSES = build_inventory_masses(next(iter(load_technical_outputs().values())))
