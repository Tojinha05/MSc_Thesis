# =============================================================================
# export_masses.py — Writes the upscaled masses for the environmental and economic parts
# =============================================================================
# One file per target power, technical_output_<P>MW.py, written once to
# 03_environmental/inputs/ (EXPORT_DIRS; 04_economic reads it from there). Each holds:
#   - the farm constants
#   - COMPONENT_MASSES_KG:    {component: kg per turbine} (whole mass of every component)
#   - COMPONENT_MATERIALS_KG: {component: {material: kg per turbine}} (only the
#     components with a material split in BILL_OF_MATERIALS)
#   - SUBSTRUCTURE_MONOPILE_STEEL_T, SUBSTRUCTURE_TRANSITION_STEEL_T: t per
#     turbine, from ORBIT (01_inputs/export_from_orbit.yaml, written by
#     07_Orbit/thesis/run_orbit.py, one block per rated power)
#   - ARRAY_CABLE_<size>MM2_LENGTH_KM, CABLE_KGM_<size>MM2, EXPORT_CABLE_MASS_T:
#     cables from ORBIT
#   - VESSEL_TRANSPORT_DISTANCE_KM: installation port -> site, from ORBIT
#   - INSTALLATION_DAYS: vessel days per installation phase and vessel, from ORBIT
#   - INSTALLATION_VESSEL_FUEL_T_PER_DAY: fuel rate per vessel (baseline_turbine.yaml)
# All ORBIT values come from the block of the same rated power; 0 (with a
# warning) for a power ORBIT was not run for.
# =============================================================================

import datetime
import glob
import os
import pprint
import re
import warnings

import pandas as pd
import yaml

from .materials import component_masses_dict, component_materials_dict, n_turbines
from .upscaling import KW_PER_MW, size_variables


_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Read by 03_environmental (inventory_masses.py) and 04_economic (costs.py)
EXPORT_DIRS = (
    os.path.join(_ROOT, "03_environmental", "inputs"),
)
# Exported file of one rated power, e.g. technical_output_15MW.py
EXPORT_PATTERN = "technical_output_{P:g}MW.py"

# ORBIT results (balance of plant), written by 07_Orbit/thesis/run_orbit.py
ORBIT_EXPORT_FILE = os.path.join(_ROOT, "01_inputs", "export_from_orbit.yaml")

# Array cable sizes (mm2) with a leaf in 03_environmental (inventory_masses.py / inventory_codes.yaml)
ARRAY_CABLE_SIZES_MM2 = (185, 630)

# ORBIT installation phases, in order. The first four grow with the number of
# turbines (scaled to N_TURBINES); export cables and offshore substation are
# whole-farm phases (not scaled).
INSTALLATION_PHASES = ("MonopileInstallation", "ScourProtectionInstallation", "TurbineInstallation",
                       "ArrayCableInstallation", "ExportCableInstallation", "OffshoreSubstationInstallation")
PER_TURBINE_PHASES = INSTALLATION_PHASES[:4]
# Vessel time exported (transit is not: it is in the Transport stage)
INSTALLATION_TIME_KEYS = {"operating": "operating_h", "mobilization": "mobilization_h", "delay": "delay_h"}

HOURS_PER_YEAR = 8760
HOURS_PER_DAY = 24.0
KG_PER_T = 1000.0


# =============================================================================
# Build the values
# =============================================================================

def energy_net_kwh(inputs):
    """Net farm energy over the lifetime (kWh): farm_kW × CF × 8760 × lifetime (fixed across sizes)."""
    farm = inputs["FARM"]
    return (farm["farm_capacity_MW"] * KW_PER_MW * farm["wind_farm_capacity_factor"]
            * HOURS_PER_YEAR * farm["project_lifetime_y"])


def load_orbit_export(path=None):
    """01_inputs/export_from_orbit.yaml, or None if ORBIT has not been run."""
    path = path or ORBIT_EXPORT_FILE
    if not os.path.isfile(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def orbit_results(P_MW, orbit=None):
    """
    Block of one turbine size ('15 MW', ...) in the ORBIT export, or None
    with a warning if ORBIT was not run for this rated power (its ORBIT
    values are then 0).
    """
    orbit = orbit if orbit is not None else load_orbit_export()
    block = (orbit or {}).get(f"{P_MW:g} MW")
    if block is None:
        warnings.warn(f"No ORBIT results for {P_MW:g} MW in {os.path.basename(ORBIT_EXPORT_FILE)}: "
                      "substructure, cables, transport distance and installation set to 0 "
                      "(run 07_Orbit/thesis/run_orbit.py)", stacklevel=2)
    return block


def orbit_substructure_t(block):
    """
    Monopile and transition piece steel (t per turbine).

    Args:
        block (dict): orbit_results() of the rated power (None: 0)

    Returns:
        tuple: (monopile_t, transition_piece_t)
    """
    if block is None:
        return 0.0, 0.0
    sub = block["COMPONENTS"]["substructure"]
    return sub["2.1 Monopile"] / KG_PER_T, sub["2.2 Transitioning piece"] / KG_PER_T


def orbit_cables(block, n_turbines_thesis):
    """
    Cables of the farm. Array cables: length per size, scaled from ORBIT's
    integer number of turbines to N_TURBINES, and linear density (ORBIT t/km
    = kg/m); 0 for sizes ORBIT does not use. Export cables: total mass (t).

    Args:
        block (dict): orbit_results() of the rated power (None: 0)

    Returns:
        tuple: ({size_mm2: length_km}, {size_mm2: kg_per_m}, export_mass_t)
    Raises:
        ValueError: ORBIT uses an array cable size with no LCA leaf
    """
    length_km = {s: 0.0 for s in ARRAY_CABLE_SIZES_MM2}
    kg_per_m  = {s: 0.0 for s in ARRAY_CABLE_SIZES_MM2}
    if block is None:
        return length_km, kg_per_m, 0.0
    scale = n_turbines_thesis / block["GENERAL"]["n_turbines_orbit"]
    for name, cable in block["ARRAY_CABLES"]["cables"].items():
        size = cable["conductor_size_mm2"]
        if size not in length_km:
            raise ValueError(f"ORBIT array cable {name} ({size} mm2) has no LCA leaf: add the size to "
                             "ARRAY_CABLE_SIZES_MM2 and to inventory_masses.py / inventory_codes.yaml")
        length_km[size] += cable["length_km"] * scale
        kg_per_m[size] = float(cable["linear_density_t_per_km"])
    return length_km, kg_per_m, float(block["EXPORT_CABLES"]["total_mass_t"])


def vessel_type(agent):
    """ORBIT agent -> vessel type of INSTALLATION_VESSEL_FUEL_T_PER_DAY ('Feeder 0' -> 'Feeder')."""
    return re.sub(r"\s+\d+$", "", agent)


def orbit_installation_days(block, n_turbines_thesis):
    """
    Vessel days per ORBIT installation phase and vessel type: operating,
    mobilization and delay (transit is in the Transport stage). Phases that
    grow with the number of turbines are scaled from ORBIT's integer number of
    turbines to N_TURBINES (operating and delay; mobilization is once per vessel).

    Args:
        block (dict): orbit_results() of the rated power (None: no days)

    Returns:
        dict: {phase: {vessel_type: {"operating": days, "mobilization": days, "delay": days}}}
    """
    days = {ph: {} for ph in INSTALLATION_PHASES}
    if block is None:
        return days
    scale = n_turbines_thesis / block["GENERAL"]["n_turbines_orbit"]
    for phase, res in block["INSTALLATION"]["phases"].items():
        if phase not in days:
            raise ValueError(f"ORBIT installation phase {phase} unknown: add it to INSTALLATION_PHASES "
                             "and to inventory_masses.py")
        per_turbine = phase in PER_TURBINE_PHASES
        for agent, hours in res["vessels"].items():
            vessel = days[phase].setdefault(vessel_type(agent), {k: 0.0 for k in INSTALLATION_TIME_KEYS})
            for key, col in INSTALLATION_TIME_KEYS.items():
                factor = scale if per_turbine and key != "mobilization" else 1.0
                vessel[key] += hours[col] / HOURS_PER_DAY * factor
    return days


def installation_vessel_fuel(inputs, installation_days):
    """
    Fuel rate (t/day) per vessel type from 01_inputs/baseline_turbine.yaml >
    INSTALLATION_VESSEL_FUEL_T_PER_DAY.

    Raises:
        ValueError: an ORBIT vessel has no fuel rate
    """
    rates = inputs["INSTALLATION_VESSEL_FUEL_T_PER_DAY"]
    missing = sorted({v for vessels in installation_days.values() for v in vessels} - set(rates))
    if missing:
        raise ValueError(f"ORBIT vessel(s) {missing} have no fuel rate in baseline_turbine.yaml > "
                         "INSTALLATION_VESSEL_FUEL_T_PER_DAY")
    return {v: float(t) for v, t in rates.items()}


def orbit_transport_distance_km(block):
    """Installation port -> site distance (km); 0 if block is None."""
    return 0.0 if block is None else float(block["TRANSPORT"]["distance_port_to_site_km"])


def export_dict(inputs, comp_df, inv_df, P_MW):
    """
    All exported values for one rated power.

    Args:
        inputs (dict): output of load_turbine_inputs()
        comp_df (DataFrame): output of upscaling.run_upscaling()
        inv_df (DataFrame): output of materials.turbine_inventory()
        P_MW (float): rated power to export

    Returns:
        dict: {VARIABLE_NAME: value}
    """
    farm = inputs["FARM"]
    scenario = inputs["SCENARIO"]
    orbit = orbit_results(float(P_MW))
    monopile_t, tp_t = orbit_substructure_t(orbit)
    array_km, array_kgm, export_t = orbit_cables(orbit, n_turbines(P_MW, inputs))
    cables = {}
    cables.update({f"ARRAY_CABLE_{s}MM2_LENGTH_KM": km for s, km in array_km.items()})
    cables.update({f"CABLE_KGM_{s}MM2": kgm for s, kgm in array_kgm.items()})
    cables["EXPORT_CABLE_MASS_T"] = export_t
    installation_days = orbit_installation_days(orbit, n_turbines(P_MW, inputs))
    return {
        "SCENARIO":               scenario,
        "N_TURBINES":             n_turbines(P_MW, inputs),
        "MW_PER_TURBINE":         float(P_MW),
        "ROTOR_DIAMETER_M":       size_variables(P_MW, inputs)["D_m"],
        "TOTAL_FARM_SIZE_MW":     float(farm["farm_capacity_MW"]),
        "CAPACITY_FACTOR":        farm["wind_farm_capacity_factor"],
        "LIFETIME_YEARS":         farm["project_lifetime_y"],
        "ENERGY_NET_KWH":         energy_net_kwh(inputs),
        "COMPONENT_MASSES_KG":    component_masses_dict(comp_df, P_MW, scenario),
        "COMPONENT_MATERIALS_KG": component_materials_dict(inv_df, P_MW, scenario),
        "SUBSTRUCTURE_MONOPILE_STEEL_T":   monopile_t,
        "SUBSTRUCTURE_TRANSITION_STEEL_T": tp_t,
        **cables,
        "VESSEL_TRANSPORT_DISTANCE_KM":    orbit_transport_distance_km(orbit),
        "INSTALLATION_DAYS":               installation_days,
        "INSTALLATION_VESSEL_FUEL_T_PER_DAY": installation_vessel_fuel(inputs, installation_days),
    }


def exports_by_power(inputs, comp_df, inv_df):
    """
    export_dict() for every rated power in the upscaling, for the in-memory runs.

    Returns:
        dict: {P_MW: export dict}
    """
    powers = list(dict.fromkeys(comp_df["P_MW"]))
    return {P: export_dict(inputs, comp_df, inv_df, P) for P in powers}


# =============================================================================
# Write the files
# =============================================================================

def _render(tech, inputs, P_MW):
    """Text of the exported file."""
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines = [
        "# =============================================================================",
        f"# {EXPORT_PATTERN.format(P=P_MW)} -- AUTO-GENERATED by 02_upscaling/export_masses.py",
        "# Do not edit manually. Re-run 05_run_model/run_upscaling.py.",
        f"# Generated on: {now}",
        f"# Source: 01_inputs/ (baseline_turbine + upscaling_parameters + export_from_orbit), "
        f"scenario '{inputs['SCENARIO']}', P = {P_MW} MW",
        "# =============================================================================",
        "",
        "# =========================================================================",
        "# General Information",
        "# =========================================================================",
        f"SCENARIO                = {tech['SCENARIO']!r}",
        f"N_TURBINES              = {tech['N_TURBINES']!r}   # farm_capacity_MW / P_MW (not rounded)",
        f"MW_PER_TURBINE          = {tech['MW_PER_TURBINE']!r}",
        f"ROTOR_DIAMETER_M        = {tech['ROTOR_DIAMETER_M']!r}",
        f"TOTAL_FARM_SIZE_MW      = {tech['TOTAL_FARM_SIZE_MW']!r}",
        f"CAPACITY_FACTOR         = {tech['CAPACITY_FACTOR']!r}",
        f"LIFETIME_YEARS          = {tech['LIFETIME_YEARS']!r}",
        f"ENERGY_NET_KWH          = {tech['ENERGY_NET_KWH']!r}   # farm_kW x CF x 8760 x lifetime",
        "",
        "# =========================================================================",
        "# COMPONENT MASSES — whole mass, kg per turbine: {component: kg}",
        "# =========================================================================",
        "COMPONENT_MASSES_KG = " + pprint.pformat(tech["COMPONENT_MASSES_KG"], indent=4, width=100, sort_dicts=False),
        "",
        "# =========================================================================",
        "# COMPONENT MATERIALS — kg per turbine: {component: {material: kg}}",
        "# (only components with a material split in BILL_OF_MATERIALS)",
        "# =========================================================================",
        "COMPONENT_MATERIALS_KG = " + pprint.pformat(tech["COMPONENT_MATERIALS_KG"], indent=4, width=100, sort_dicts=False),
        "",
        "# =========================================================================",
        "# SUBSTRUCTURE — steel, t per turbine, from ORBIT (01_inputs/export_from_orbit.yaml)",
        "# (from the ORBIT block of this rated power; 0 if ORBIT was not run for it)",
        "# =========================================================================",
        f"SUBSTRUCTURE_MONOPILE_STEEL_T   = {tech['SUBSTRUCTURE_MONOPILE_STEEL_T']!r}",
        f"SUBSTRUCTURE_TRANSITION_STEEL_T = {tech['SUBSTRUCTURE_TRANSITION_STEEL_T']!r}",
        "",
        "# =========================================================================",
        "# CABLES — from ORBIT (01_inputs/export_from_orbit.yaml)",
        "# Array cables per size: length (km, whole farm, scaled to N_TURBINES) and linear",
        "# density (kg/m); 0 for sizes ORBIT does not use or a power ORBIT was not run for.",
        "# Export cables: total mass (t, whole farm)",
        "# =========================================================================",
        *[f"{f'ARRAY_CABLE_{s}MM2_LENGTH_KM':<31} = {tech[f'ARRAY_CABLE_{s}MM2_LENGTH_KM']!r}"
          for s in ARRAY_CABLE_SIZES_MM2],
        *[f"{f'CABLE_KGM_{s}MM2':<31} = {tech[f'CABLE_KGM_{s}MM2']!r}" for s in ARRAY_CABLE_SIZES_MM2],
        f"{'EXPORT_CABLE_MASS_T':<31} = {tech['EXPORT_CABLE_MASS_T']!r}",
        "",
        "# =========================================================================",
        "# TRANSPORT — installation port -> site distance (km), from ORBIT",
        "# (01_inputs/export_from_orbit.yaml)",
        "# =========================================================================",
        f"VESSEL_TRANSPORT_DISTANCE_KM    = {tech['VESSEL_TRANSPORT_DISTANCE_KM']!r}",
        "",
        "# =========================================================================",
        "# INSTALLATION — vessel days per ORBIT installation phase and vessel, whole farm",
        "# (01_inputs/export_from_orbit.yaml; transit excluded: it is in the Transport stage)",
        "# and fuel rate per vessel, t/day (01_inputs/baseline_turbine.yaml, PLACEHOLDERS)",
        "# =========================================================================",
        "INSTALLATION_DAYS = " + pprint.pformat(tech["INSTALLATION_DAYS"], indent=4, width=100, sort_dicts=False),
        "",
        "INSTALLATION_VESSEL_FUEL_T_PER_DAY = " + pprint.pformat(tech["INSTALLATION_VESSEL_FUEL_T_PER_DAY"],
                                                                indent=4, width=100, sort_dicts=False),
        "",
    ]
    return "\n".join(lines)


def write_exports(inputs, comp_df, inv_df, dirs=None):
    """
    Write technical_output_<P>MW.py for every rated power of the upscaling to
    every folder in EXPORT_DIRS. Exported files of earlier runs (other powers)
    are removed first, so the folders hold exactly the current target powers.

    Args:
        dirs (list): output folders; defaults to EXPORT_DIRS

    Returns:
        list: paths written
    """
    paths = []
    for folder in (dirs or EXPORT_DIRS):
        for old in glob.glob(os.path.join(folder, "technical_output*.py")):
            os.remove(old)
        for P, tech in exports_by_power(inputs, comp_df, inv_df).items():
            path = os.path.join(folder, EXPORT_PATTERN.format(P=P))
            with open(path, "w", encoding="utf-8") as f:
                f.write(_render(tech, inputs, P))
            paths.append(path)
    return paths


# =============================================================================
# Tables for display
# =============================================================================

def farm_constants_table(inputs, powers_MW):
    """
    Farm and energy constants for each rated power (N turbines changes, energy does not).

    Returns:
        DataFrame: P_MW, n_turbines, farm_capacity_MW, capacity_factor, lifetime_y, energy_net_kWh
    """
    farm = inputs["FARM"]
    return pd.DataFrame([{
        "P_MW":             P,
        "n_turbines":       n_turbines(P, inputs),
        "farm_capacity_MW": farm["farm_capacity_MW"],
        "capacity_factor":  farm["wind_farm_capacity_factor"],
        "lifetime_y":       farm["project_lifetime_y"],
        "energy_net_kWh":   energy_net_kwh(inputs),
    } for P in powers_MW])


def export_general_table(tech):
    """Scalar values of an export (general constants)."""
    return pd.DataFrame([{"variable": k, "value": v} for k, v in tech.items() if not isinstance(v, dict)])


def export_component_table(tech):
    """
    One row per component: whole mass and its material split (kg per turbine).
    Components without a split have blank material columns.

    Returns:
        DataFrame
    """
    df = pd.DataFrame(tech["COMPONENT_MATERIALS_KG"]).T
    df = df.reindex(list(tech["COMPONENT_MASSES_KG"]))
    df.insert(0, "Total (kg)", pd.Series(tech["COMPONENT_MASSES_KG"]))
    return df
