# =============================================================================
# turbine_geometry.py — ORBIT turbine dimensions scaled to the upscaled turbine
# =============================================================================
# ORBIT's 15MW_generic turbine (04_BOS (Waves)/ORBIT/library/turbines/) gives the shape of
# the 15 MW; every other size keeps that shape (geometric similarity):
#   blade length                     ∝ D
#   blade / nacelle / tower deck space ∝ D²
#   tower length                     = hub height (as in the 15 MW file)
#   tower sections                   = ceil(tower length / longest 15 MW section)
# with D = rotor diameter of the upscaled turbine. At D = 240 m it returns the
# 15 MW file unchanged.
# Blade deck space here = footprint of one blade lying flat; orbit_setup.build_turbine divides it by
# orbit_parameters.yaml > thesis_blade_stack_height (blades stacked in racks, added 2026-12-14).
# =============================================================================

import math
import os

import yaml

THESIS_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_TURBINE_FILE = os.path.join(os.path.dirname(THESIS_DIR), "ORBIT", "library", "turbines", "15MW_generic.yaml")


def load_base_turbine(path=BASE_TURBINE_FILE):
    """ORBIT's 15MW_generic turbine (dict)."""
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def scaled_geometry(rotor_diameter_m, hub_height_m, base=None):
    """
    Dimensions ORBIT uses to plan the turbine installation, for one turbine.

    Args:
        rotor_diameter_m (float): rotor diameter of the upscaled turbine
        hub_height_m (float): hub height of the upscaled turbine
        base (dict): ORBIT base turbine (default: 15MW_generic)

    Returns:
        dict: blade_length_m, blade_deck_space_m2, nacelle_deck_space_m2,
              tower_length_m, tower_deck_space_m2, tower_sections
    """
    base = base or load_base_turbine()
    s = rotor_diameter_m / base["rotor_diameter"]      # length scale
    section_m = base["tower"]["length"] / base["tower"]["sections"]
    return {
        "blade_length_m":        base["blade"]["length"] * s,
        "blade_deck_space_m2":   base["blade"]["deck_space"] * s ** 2,
        "nacelle_deck_space_m2": base["nacelle"]["deck_space"] * s ** 2,
        "tower_length_m":        hub_height_m,
        "tower_deck_space_m2":   base["tower"]["deck_space"] * s ** 2,
        "tower_sections":        math.ceil(hub_height_m / section_m - 1e-9),
    }
