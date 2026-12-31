# =============================================================================
# upscaled_parameters.py — writes technical_output_<P>MW.py for 05_environmental and 06_economic
# =============================================================================
# Per target power: farm constants, capacity factor (01_inputs/capacity_factor),
# turbine masses and materials (upscaled_turbines.yaml), ORBIT substructure,
# cables, installation days and CAPEX in USD (export_from_orbit.yaml), O&M
# (export_from_wombat.yaml),
# vessel fuel rates (other_inputs.yaml).
# =============================================================================

import datetime
import glob
import importlib
import importlib.util
import os
import pprint
import re
import sys
import warnings

import pandas as pd
import yaml

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Repo root: to load 02_upscaling (folder name starts with a digit)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)
up = importlib.import_module("02_upscaling")
component_masses_flat, load_upscaled_turbines, turbine_fingerprint = (
    up.component_masses_flat, up.load_upscaled_turbines, up.turbine_fingerprint)
KW_PER_MW, farm_capacity_MW, n_turbines = up.upscaling.KW_PER_MW, up.farm_capacity_MW, up.n_turbines

# Read from here by 05_environmental (inventory_masses.py) and 06_economic (costs.py)
EXPORT_DIRS = (
    os.path.dirname(os.path.abspath(__file__)),
)
# Exported file of one rated power, e.g. technical_output_15MW.py
EXPORT_PATTERN = "technical_output_{P:g}MW.py"

# ORBIT results (balance of plant), written by 04_BOS (Waves)/thesis/run_waves.py (ORBIT inside WAVES)
ORBIT_EXPORT_FILE = os.path.join(_ROOT, "03_intermediate_results", "export_from_orbit.yaml")
# WOMBAT results (O&M), written by 04_BOS (Waves)/thesis/run_waves.py (WOMBAT inside WAVES)
WOMBAT_EXPORT_FILE = os.path.join(_ROOT, "03_intermediate_results", "export_from_wombat.yaml")
# WAVES results (energy with wakes and losses), written by 04_BOS (Waves)/thesis/run_waves.py
WAVES_EXPORT_FILE = os.path.join(_ROOT, "03_intermediate_results", "export_from_waves.yaml")

# Array cable sizes (mm2) with a leaf in 05_environmental (inventory_masses.py / inventory_codes.yaml)
# CHANGED 2026-12-25 (L1): the 8 sizes of the 132 kV ABB (2010) cables (was 185, 630: ORBIT 66 kV)
ARRAY_CABLE_SIZES_MM2 = (185, 240, 300, 400, 500, 630, 800, 1000)

# ORBIT installation phases, in order
INSTALLATION_PHASES = ("MonopileInstallation", "ScourProtectionInstallation", "TurbineInstallation",
                       "ArrayCableInstallation", "ExportCableInstallation", "OffshoreSubstationInstallation")
# Vessel time exported (all of it belongs to the Installation stage)
INSTALLATION_TIME_KEYS = {"operating": "operating_h", "transit": "transit_h",
                          "mobilization": "mobilization_h", "delay": "delay_h"}

HOURS_PER_YEAR = 8760
HOURS_PER_DAY = 24.0
KG_PER_T = 1000.0


# =============================================================================
# Build the values
# =============================================================================

# Energy and losses come from WAVES (FLORIS wakes, WOMBAT availability, WAVES environmental /
# technical / electrical losses), see waves_energy(). The INNWIND capacity factor was removed.


def waves_energy(P_MW, turbine, inputs):
    """
    Net capacity factor and net farm energy over the lifetime (kWh) from WAVES
    (export_from_waves.yaml). Like ORBIT, the results must be for the current
    turbine and number of turbines.

    Returns:
        tuple: (net capacity factor, net energy kWh)
    Raises:
        FileNotFoundError / ValueError: WAVES not run, or run for another turbine or farm
    """
    rerun = "rerun 04_BOS (Waves)/thesis/run_waves.py (run_model.ipynb, part 2b)"
    data = load_orbit_export(WAVES_EXPORT_FILE)
    block = (data or {}).get(f"{P_MW:g} MW")
    if block is None:
        raise FileNotFoundError(f"No WAVES results for {P_MW:g} MW in {os.path.basename(WAVES_EXPORT_FILE)}: {rerun}")
    if block["GENERAL"]["upscaled_turbine_id"] != turbine_fingerprint(turbine):
        raise ValueError(f"The WAVES results for {P_MW:g} MW were computed for another upscaled turbine: {rerun}")
    if block["GENERAL"]["n_turbines"] != n_turbines(P_MW, inputs):
        raise ValueError(f"The WAVES results for {P_MW:g} MW are for another number of turbines: {rerun}")
    return block["CAPACITY_FACTOR"]["net"], block["ENERGY_KWH"]["net"]


def load_orbit_export(path=None):
    """03_intermediate_results/export_from_orbit.yaml, or None if ORBIT has not been run."""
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
                      "substructure, cables and installation set to 0 "
                      "(run 04_BOS (Waves)/thesis/run_waves.py)", stacklevel=2)
    return block


def check_orbit_turbine(block, turbine, P_MW, inputs):
    """
    The ORBIT results must come from the current farm: the turbine id stored by
    run_waves.py (ORBIT) must equal the id of the turbine in upscaled_turbines.yaml, and
    ORBIT's number of turbines must equal N_TURBINES. Otherwise (the upscaling
    or the farm size changed after ORBIT ran) the run stops instead of mixing
    new inputs with old ORBIT results.

    Raises:
        ValueError: the ORBIT results are from another turbine or farm
    """
    if block is None:
        return
    rerun = "rerun 04_BOS (Waves)/thesis/run_waves.py (run_model.ipynb, part 2b)"
    if block["GENERAL"].get("upscaled_turbine_id") != turbine_fingerprint(turbine):
        raise ValueError(f"The ORBIT results for {P_MW:g} MW in {os.path.basename(ORBIT_EXPORT_FILE)} "
                         f"were computed for another upscaled turbine (the upscaling changed since ORBIT ran): {rerun}")
    if block["GENERAL"]["n_turbines_orbit"] != n_turbines(P_MW, inputs):
        raise ValueError(f"The ORBIT results for {P_MW:g} MW are for {block['GENERAL']['n_turbines_orbit']} turbines, "
                         f"the farm has {n_turbines(P_MW, inputs)} (the farm size changed since ORBIT ran): {rerun}")


def orbit_substructure_t(block):
    """
    Monopile and transition piece steel and scour protection rock (t per turbine).

    Args:
        block (dict): orbit_results() of the rated power (None: 0)

    Returns:
        tuple: (monopile_t, transition_piece_t, scour_rock_t)
    """
    if block is None:
        return 0.0, 0.0, 0.0
    sub = block["COMPONENTS"]["substructure"]
    if "2.3 Scour protection" not in sub:
        raise ValueError("export_from_orbit.yaml has no scour protection mass (COMPONENTS > substructure > "
                         "2.3 Scour protection): rerun 04_BOS (Waves)/thesis/run_waves.py")
    return (sub["2.1 Monopile"] / KG_PER_T, sub["2.2 Transitioning piece"] / KG_PER_T,
            sub["2.3 Scour protection"] / KG_PER_T)


def orbit_cables(block):
    """
    Cables of the farm. Array cables: length per size and linear density
    (ORBIT t/km = kg/m); 0 for sizes ORBIT does not use. Export cables:
    total mass (t).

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
    for name, cable in block["ARRAY_CABLES"]["cables"].items():
        size = cable["conductor_size_mm2"]
        if size not in length_km:
            raise ValueError(f"ORBIT array cable {name} ({size} mm2) has no LCA leaf: add the size to "
                             "ARRAY_CABLE_SIZES_MM2 and to inventory_masses.py / inventory_codes.yaml")
        length_km[size] += cable["length_km"]
        kg_per_m[size] = float(cable["linear_density_t_per_km"])
    return length_km, kg_per_m, float(block["EXPORT_CABLES"]["total_mass_t"])


def orbit_offshore_substation_t(block):
    """
    ADDED 2026-12-15: offshore substation mass (t, whole farm: topside + substructure, ORBIT
    ElectricalDesign), split into materials in the LCA (Kröhnert et al. 2025 shares).

    Args:
        block (dict): orbit_results() of the rated power (None: 0)
    Raises:
        ValueError: export_from_orbit.yaml is from before the ElectricalDesign switch
    """
    if block is None:
        return 0.0
    if "OFFSHORE_SUBSTATION" not in block:
        raise ValueError("export_from_orbit.yaml has no OFFSHORE_SUBSTATION (ORBIT ElectricalDesign, "
                         "2026-12-15): rerun 04_BOS (Waves)/thesis/run_waves.py")
    return float(block["OFFSHORE_SUBSTATION"]["total_mass_t"])


def vessel_type(agent):
    """ORBIT agent -> vessel type ('Feeder 0' -> 'Feeder')."""
    return re.sub(r"\s+\d+$", "", agent)


def orbit_installation_days(block):
    """
    Vessel days per ORBIT installation phase and vessel type, whole farm:
    operating, transit (port <-> site), mobilization and delay.

    Args:
        block (dict): orbit_results() of the rated power (None: no days)

    Returns:
        dict: {phase: {vessel_type: {"operating": days, "transit": days, "mobilization": days, "delay": days}}}
    """
    days = {ph: {} for ph in INSTALLATION_PHASES}
    if block is None:
        return days
    for phase, res in block["INSTALLATION"]["phases"].items():
        if phase not in days:
            raise ValueError(f"ORBIT installation phase {phase} unknown: add it to INSTALLATION_PHASES "
                             "and to inventory_masses.py")
        for agent, hours in res["vessels"].items():
            vessel = days[phase].setdefault(vessel_type(agent), {k: 0.0 for k in INSTALLATION_TIME_KEYS})
            for key, col in INSTALLATION_TIME_KEYS.items():
                vessel[key] += hours[col] / HOURS_PER_DAY
    return days


# ADDED 2026-12-15 (R14): O&M rate <- installation rate of the WTIV (INSTALLATION_VESSEL_FUEL)
OM_RATE_FROM_WTIV = {"sailing": "transit", "working": "crane_work", "standby": "standby"}
# Fuel properties of the LCA (05_environmental/inputs/config.yaml > FUELS): density used to turn l/h into
# t/day (installation) and t/day into l/h (O&M heavy lift vessel); the LCA multiplies back by the same density
_ENV_CONFIG = os.path.join(_ROOT, "05_environmental", "inputs", "config.yaml")


def _fuels():
    """{fuel: {density_kg_per_l, energy_MJ_per_kg}} (config.yaml > FUELS; CHANGED 2026-12-31, R23)."""
    with open(_ENV_CONFIG, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)["FUELS"]


def vessel_fuel_t_per_day(entry, name):
    """
    ADDED 2026-12-31 (R23): one vessel of other_inputs.yaml > INSTALLATION_VESSEL_FUEL ->
    (fuel, rate in t/day: one number or {activity: t/day}). l_per_h x density x 24 h / 1000.
    """
    fuels = _fuels()
    if not isinstance(entry, dict) or entry.get("fuel") not in fuels or ("t_per_day" in entry) == ("l_per_h" in entry):
        raise ValueError(f"other_inputs.yaml > INSTALLATION_VESSEL_FUEL > {name}: give fuel ({' | '.join(fuels)}) "
                         "and either t_per_day or l_per_h")
    fuel = entry["fuel"]
    if "t_per_day" in entry:
        return fuel, entry["t_per_day"]
    to_t_day = fuels[fuel]["density_kg_per_l"] * HOURS_PER_DAY / KG_PER_T
    rate = entry["l_per_h"]
    return fuel, ({a: float(r) * to_t_day for a, r in rate.items()} if isinstance(rate, dict) else float(rate) * to_t_day)


def om_vessel_fuel(inputs, om_vessel_hours, wombat_block=None):
    """
    Fuel rates (l/h: sailing / working, and standby for the heavy lift vessel) and fuel type per WOMBAT
    vessel type from 01_inputs/other_inputs.yaml > OM_VESSEL_FUEL_L_PER_H. CHANGED 2026-12-15 (R14): a vessel
    given as "from_orbit_wtiv" (heavy lift vessel) takes the rates of the ORBIT WTIV WOMBAT matched it
    to (export_from_wombat.yaml > GENERAL > heavy_lift_vessel_matched_to_orbit_wtiv), from
    INSTALLATION_VESSEL_FUEL (t/day / 24 h x 1000 / density of its fuel = l/h; OM_RATE_FROM_WTIV).
    CHANGED 2026-12-31 (R23): every vessel has a fuel type ("fuel": MGO | HFO).

    Raises:
        ValueError: a WOMBAT vessel has no fuel rate, or no matched WTIV with fuel rates
    """
    rates = inputs["OM_VESSEL_FUEL_L_PER_H"]
    fuels = _fuels()
    missing = sorted({vessel_type(v) for v in om_vessel_hours} - set(rates))
    if missing:
        raise ValueError(f"WOMBAT vessel(s) {missing} have no fuel rate in other_inputs.yaml > OM_VESSEL_FUEL_L_PER_H")
    out = {}
    for v, r in rates.items():
        if r == "from_orbit_wtiv":
            wtiv = ((wombat_block or {}).get("GENERAL") or {}).get("heavy_lift_vessel_matched_to_orbit_wtiv")
            entry = inputs["INSTALLATION_VESSEL_FUEL"].get(wtiv)
            if entry is None:
                if not om_vessel_hours:
                    continue   # WOMBAT not run: no O&M hours, no rate needed
                raise ValueError(f"OM_VESSEL_FUEL_L_PER_H > {v}: from_orbit_wtiv, but the WTIV WOMBAT matched it to "
                                 f"({wtiv}) has no rate in INSTALLATION_VESSEL_FUEL: rerun run_waves.py")
            fuel, t_day = vessel_fuel_t_per_day(entry, wtiv)
            l_per_h = KG_PER_T / HOURS_PER_DAY / fuels[fuel]["density_kg_per_l"]
            out[v] = {k: float((t_day[src] if isinstance(t_day, dict) else t_day) * l_per_h)
                      for k, src in OM_RATE_FROM_WTIV.items()}
            out[v].update({"fuel": fuel, "from_orbit_wtiv": wtiv})
        else:
            if r.get("fuel") not in fuels:
                raise ValueError(f"other_inputs.yaml > OM_VESSEL_FUEL_L_PER_H > {v}: fuel must be one of {list(fuels)}")
            out[v] = {k: (x if k == "fuel" else float(x)) for k, x in r.items()}
    return out


# ORBIT agents that are not vessels: no fuel (0 h in practice)
NON_VESSEL_AGENTS = ("Onshore Construction",)


def installation_vessel_fuel(inputs, installation_days, block):
    """
    Fuel rate (t/day) per ORBIT vessel type and vessel time (operating, transit, mobilization,
    delay). CHANGED 2026-12-14 (vessel update): the rates are given per vessel FILE in
    01_inputs/other_inputs.yaml > INSTALLATION_VESSEL_FUEL, either one number (all
    times) or per activity {transit, standby, crane_work}, mapped to the ORBIT times by
    INSTALLATION_FUEL_ACTIVITY_RATE. The file each ORBIT vessel used: export_from_orbit.yaml >
    VESSELS (the WTIV depends on the turbine size). CHANGED 2026-12-31 (R23): with the fuel type
    and in t/day or l/h (vessel_fuel_t_per_day).

    Args:
        inputs (dict): 01_inputs/other_inputs.yaml
        installation_days (dict): orbit_installation_days()
        block (dict): orbit_results() of the rated power (None: no vessels)

    Returns:
        dict: {vessel_type: {"file": vessel file, "fuel": MGO | HFO (None: not a vessel),
                             "operating": t/day, "transit": t/day, "mobilization": t/day, "delay": t/day}}

    Raises:
        ValueError: a vessel has no file in the ORBIT export, or its file no fuel rate
    """
    rates = inputs["INSTALLATION_VESSEL_FUEL"]
    activity_rate = inputs["INSTALLATION_FUEL_ACTIVITY_RATE"]
    if set(activity_rate) != set(INSTALLATION_TIME_KEYS):
        raise ValueError(f"other_inputs.yaml > INSTALLATION_FUEL_ACTIVITY_RATE must give {sorted(INSTALLATION_TIME_KEYS)}")
    files = {agent: v["file"] for agent, v in ((block or {}).get("VESSELS") or {}).items()}
    out = {}
    for vessel in sorted({v for vessels in installation_days.values() for v in vessels}):
        if vessel in NON_VESSEL_AGENTS:
            out[vessel] = {"file": None, "fuel": None, **{t: 0.0 for t in INSTALLATION_TIME_KEYS}}
            continue
        if vessel not in files:
            raise ValueError(f"ORBIT vessel {vessel} has no vessel file in export_from_orbit.yaml > VESSELS "
                             "(rerun 04_BOS (Waves)/thesis/run_waves.py)")
        entry = rates.get(files[vessel])
        if entry is None:
            raise ValueError(f"Vessel file {files[vessel]} ({vessel}) has no fuel rate in other_inputs.yaml > "
                             "INSTALLATION_VESSEL_FUEL")
        fuel, rate = vessel_fuel_t_per_day(entry, files[vessel])
        if isinstance(rate, dict):
            missing = sorted(set(activity_rate.values()) - set(rate))
            if missing:
                raise ValueError(f"other_inputs.yaml > INSTALLATION_VESSEL_FUEL > {files[vessel]}: "
                                 f"missing {missing}")
            out[vessel] = {"file": files[vessel], "fuel": fuel, **{t: float(rate[a]) for t, a in activity_rate.items()}}
        else:
            out[vessel] = {"file": files[vessel], "fuel": fuel, **{t: float(rate) for t in INSTALLATION_TIME_KEYS}}
    return out


# ORBIT CAPEX items exported (export_from_orbit.yaml > COSTS_USD key -> name in technical_output)
BOP_CAPEX_ITEMS = {
    "substructure":        "Substructure (monopile + TP)",
    "scour_protection":    "Scour protection",
    "array_system":        "Array cables",
    "export_system":       "Export cables",
    "offshore_substation": "Offshore substation",
    # ADDED 2026-12-15: ORBIT ElectricalDesign of the farm (was unit_costs.yaml > onshore_substation_usd_per_mw)
    "onshore_substation":  "Onshore substation",
}


def orbit_capex_usd(block):
    """
    ORBIT CAPEX of the whole farm, in ORBIT's 2024 USD (converted to EUR in 06_economic).

    Args:
        block (dict): orbit_results() of the rated power (None: empty)

    Returns:
        tuple: ({BoP item: USD}, {installation phase: USD})
    """
    if block is None:
        return {}, {}
    usd = block["COSTS_USD"]
    bop = {name: float(usd[key]["total"] if isinstance(usd[key], dict) else usd[key])
           for key, name in BOP_CAPEX_ITEMS.items()}
    installation = {ph: float(v) for ph, v in usd["installation"].items() if ph != "total"}
    return bop, installation


def wombat_results(P_MW, turbine, inputs):
    """
    WOMBAT block of one size, or None with a warning if WOMBAT was not run
    (its O&M values are then empty). Like ORBIT, the results must be for the
    current turbine and number of turbines.

    Raises:
        ValueError: the WOMBAT results are from another turbine or farm
    """
    data = load_orbit_export(WOMBAT_EXPORT_FILE)
    block = (data or {}).get(f"{P_MW:g} MW")
    if block is None:
        warnings.warn(f"No WOMBAT results for {P_MW:g} MW in {os.path.basename(WOMBAT_EXPORT_FILE)}: "
                      "O&M values empty (run 04_BOS (Waves)/thesis/run_waves.py)", stacklevel=2)
        return None
    rerun = "rerun 04_BOS (Waves)/thesis/run_waves.py (run_model.ipynb, part 2b)"
    if block["GENERAL"]["upscaled_turbine_id"] != turbine_fingerprint(turbine):
        raise ValueError(f"The WOMBAT results for {P_MW:g} MW were computed for another upscaled turbine: {rerun}")
    if block["GENERAL"]["n_turbines"] != n_turbines(P_MW, inputs):
        raise ValueError(f"The WOMBAT results for {P_MW:g} MW are for {block['GENERAL']['n_turbines']} turbines, "
                         f"the farm has {n_turbines(P_MW, inputs)}: {rerun}")
    return block


def _costs_module():
    """06_economic/costs.py (folder name starts with a digit: loaded from its path)."""
    spec = importlib.util.spec_from_file_location("costs", os.path.join(_ROOT, "06_economic", "costs.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def replaced_materials_kg(block, turbine, P_MW, inputs):
    """
    Turbine materials replaced during O&M, whole farm, lifetime, per Carroll group
    (export_from_wombat.yaml > REPLACEMENTS; rules in 04_BOS (Waves)/thesis/wombat_parameters.yaml >
    replacement_material). CHANGED 2026-12-21 (W1, method of Kröhnert, Frehner & Stucki 2025, Annex VII):
      carroll_cost: mass per replacement = Carroll material cost (EUR 2025) / EUR per kg of the
                    components (06_economic/unit_costs.yaml, costs.eur_per_kg), split over their
                    materials as in the turbine (more than one component: in proportion to their masses)
      fraction:     count x fraction x the materials of each component (as before)
      no_material:  none (repairs have no material either: vessel emissions only)
    Was (until 2026-12-21): count x fraction for every WOMBAT subassembly (replacement_mapping).

    Returns:
        dict: {component: {material: kg}}
    """
    masses = component_masses_flat(turbine)
    tech = {"COMPONENT_MASSES_KG": masses, "COMPONENT_MATERIALS_KG": turbine["MATERIALS"],
            "MW_PER_TURBINE": float(P_MW), "N_TURBINES": n_turbines(P_MW, inputs)}
    costs = _costs_module()
    unit_costs = costs.load_unit_costs()
    out = {}
    for group, r in block.get("REPLACEMENTS", {}).items():
        method = r.get("method")
        if method == "carroll_cost":
            comps = r["components"]
            kg_each = r["material_cost_eur_2025"] / costs.eur_per_kg(tech, unit_costs, comps)
            fractions = {c: kg_each / sum(masses[x] for x in comps) for c in comps}
        elif method == "fraction":
            fractions = r["components"]
        elif method == "no_material":
            continue
        else:
            raise ValueError(f"export_from_wombat.yaml > REPLACEMENTS > {group}: unknown method {method!r} "
                             "(rerun 04_BOS (Waves)/thesis/run_waves.py)")
        for comp, fraction in fractions.items():
            for material, kg in turbine["MATERIALS"].get(comp, {}).items():
                mats = out.setdefault(comp, {})
                mats[material] = mats.get(material, 0.0) + r["count"] * fraction * kg
    return out


def om_replaced_array_cable_km(wombat_block, orbit_block):
    """
    ADDED 2026-12-14 (R13, decision a): array cable length replaced during O&M per size, whole
    farm, lifetime (WOMBAT: one whole cable section per completed array cable replacement,
    export_from_wombat.yaml > REPLACED_ARRAY_CABLES). The size of each ORBIT cable type comes
    from export_from_orbit.yaml > ARRAY_CABLES.

    Returns:
        dict: {size_mm2: km} (0 for every size if WOMBAT was not run)

    Raises:
        ValueError: a replaced cable type is not an ORBIT array cable of this size
    """
    km = {s: 0.0 for s in ARRAY_CABLE_SIZES_MM2}
    replaced = (wombat_block or {}).get("REPLACED_ARRAY_CABLES") or {}
    if replaced and orbit_block is None:
        raise ValueError("WOMBAT replaced array cables but there are no ORBIT results (cable sizes)")
    cables = (orbit_block or {}).get("ARRAY_CABLES", {}).get("cables", {})
    for cable_type, r in replaced.items():
        if cable_type not in cables:
            raise ValueError(f"WOMBAT replaced array cable type {cable_type} is not in export_from_orbit.yaml > "
                             "ARRAY_CABLES: rerun 04_BOS (Waves)/thesis/run_waves.py")
        km[cables[cable_type]["conductor_size_mm2"]] += float(r["km"])
    return km


def wombat_om(block, turbine, P_MW, inputs):
    """
    O&M values of one size from WOMBAT (empty if block is None).

    Returns:
        tuple: (OpEx per year by category {category: USD 2024}, production-based
                availability, lifetime vessel hours {vessel: {activity: h}},
                replaced materials {component: {material: kg}}, whole farm)
    """
    if block is None:
        return {}, None, {}, {}
    return (block["OPEX_USD"]["per_year"], block["AVAILABILITY"]["production_based"]["mean"],
            block["VESSEL_HOURS"], replaced_materials_kg(block, turbine, P_MW, inputs))


def export_dict(inputs, turbine, P_MW):
    """
    All exported values for one rated power.

    Args:
        inputs (dict): output of load_turbine_inputs()
        turbine (dict): the upscaled turbine of this power (load_upscaled_turbines())
        P_MW (float): rated power to export

    Returns:
        dict: {VARIABLE_NAME: value}
    """
    farm = inputs["FARM"]
    cf, energy_kwh = waves_energy(P_MW, turbine, inputs)
    orbit = orbit_results(float(P_MW))
    check_orbit_turbine(orbit, turbine, P_MW, inputs)
    monopile_t, tp_t, scour_t = orbit_substructure_t(orbit)
    array_km, array_kgm, export_t = orbit_cables(orbit)
    cables = {}
    cables.update({f"ARRAY_CABLE_{s}MM2_LENGTH_KM": km for s, km in array_km.items()})
    cables.update({f"CABLE_KGM_{s}MM2": kgm for s, kgm in array_kgm.items()})
    cables["EXPORT_CABLE_MASS_T"] = export_t
    cables["OSS_TOTAL_MASS_T"] = orbit_offshore_substation_t(orbit)   # ADDED 2026-12-15
    installation_days = orbit_installation_days(orbit)
    bop_usd, installation_usd = orbit_capex_usd(orbit)
    wombat = wombat_results(P_MW, turbine, inputs)
    opex_usd, availability, om_vessel_hours, om_replaced = wombat_om(wombat, turbine, P_MW, inputs)
    om_cable_km = om_replaced_array_cable_km(wombat, orbit)   # ADDED 2026-12-14 (R13)
    return {
        "N_TURBINES":             n_turbines(P_MW, inputs),
        "MW_PER_TURBINE":         float(P_MW),
        "ROTOR_DIAMETER_M":       turbine["SIZE"]["rotor_diameter_m"],
        "TOTAL_FARM_SIZE_MW":     float(farm_capacity_MW(P_MW, inputs)),
        "CAPACITY_FACTOR":        cf,
        "LIFETIME_YEARS":         farm["project_lifetime_y"],
        "ENERGY_NET_KWH":         energy_kwh,
        "COMPONENT_MASSES_KG":    component_masses_flat(turbine),
        "COMPONENT_MATERIALS_KG": turbine["MATERIALS"],
        "SUBSTRUCTURE_MONOPILE_STEEL_T":   monopile_t,
        "SUBSTRUCTURE_TRANSITION_STEEL_T": tp_t,
        "SUBSTRUCTURE_SCOUR_ROCK_T":       scour_t,
        **cables,
        "INSTALLATION_DAYS":               installation_days,
        "INSTALLATION_VESSEL_FUEL_T_PER_DAY": installation_vessel_fuel(inputs, installation_days, orbit),
        "BOP_CAPEX_USD":                   bop_usd,
        "INSTALLATION_CAPEX_USD":          installation_usd,
        "OM_OPEX_USD_PER_YEAR":            opex_usd,
        "OM_AVAILABILITY_WOMBAT":          availability,
        "OM_VESSEL_HOURS":                 om_vessel_hours,
        "OM_VESSEL_FUEL_L_PER_H":          om_vessel_fuel(inputs, om_vessel_hours, wombat),   # R14: HLV = WTIV
        "OM_REPLACED_MATERIALS_KG":        om_replaced,
        # ADDED 2026-12-14 (R13): array cable km replaced in O&M per size, whole farm, lifetime
        **{f"OM_REPLACED_ARRAY_CABLE_{s}MM2_KM": km for s, km in om_cable_km.items()},
    }


def exports_by_power(inputs, turbines=None):
    """
    export_dict() for every upscaled turbine.

    Args:
        turbines (dict): load_upscaled_turbines() (default: read the file)

    Returns:
        dict: {P_MW: export dict}
    """
    turbines = turbines if turbines is not None else load_upscaled_turbines()
    return {P: export_dict(inputs, t, P) for P, t in turbines.items()}


# =============================================================================
# Write the files
# =============================================================================

def _render(tech, inputs, P_MW):
    """Text of the exported file."""
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines = [
        "# =============================================================================",
        f"# {EXPORT_PATTERN.format(P=P_MW)} -- AUTO-GENERATED by 03_intermediate_results/upscaled_parameters.py ({now})",
        "# Do not edit. Re-run: python 07_run_model/run_upscaled_parameters.py (or run_model.ipynb)",
        "# =============================================================================",
        "",
        "# General",
        f"N_TURBINES              = {tech['N_TURBINES']!r}   # round(farm_capacity_MW / P_MW)",
        f"MW_PER_TURBINE          = {tech['MW_PER_TURBINE']!r}",
        f"ROTOR_DIAMETER_M        = {tech['ROTOR_DIAMETER_M']!r}",
        f"TOTAL_FARM_SIZE_MW      = {tech['TOTAL_FARM_SIZE_MW']!r}   # N_TURBINES x P_MW",
        f"CAPACITY_FACTOR         = {tech['CAPACITY_FACTOR']!r}   # net farm CF (WAVES: wakes + all losses)",
        f"LIFETIME_YEARS          = {tech['LIFETIME_YEARS']!r}",
        f"ENERGY_NET_KWH          = {tech['ENERGY_NET_KWH']!r}   # WAVES net energy, whole farm, lifetime",
        "",
        "# Turbine: kg per turbine",
        "COMPONENT_MASSES_KG = " + pprint.pformat(tech["COMPONENT_MASSES_KG"], indent=4, width=100, sort_dicts=False),
        "",
        "COMPONENT_MATERIALS_KG = " + pprint.pformat(tech["COMPONENT_MATERIALS_KG"], indent=4, width=100, sort_dicts=False),
        "",
        "# Substructure (ORBIT): steel and scour protection rock, t per turbine",
        f"SUBSTRUCTURE_MONOPILE_STEEL_T   = {tech['SUBSTRUCTURE_MONOPILE_STEEL_T']!r}",
        f"SUBSTRUCTURE_TRANSITION_STEEL_T = {tech['SUBSTRUCTURE_TRANSITION_STEEL_T']!r}",
        f"SUBSTRUCTURE_SCOUR_ROCK_T       = {tech['SUBSTRUCTURE_SCOUR_ROCK_T']!r}",
        "",
        "# Cables (ORBIT), whole farm: array length (km) and kg/m per size, export mass (t)",
        *[f"{f'ARRAY_CABLE_{s}MM2_LENGTH_KM':<31} = {tech[f'ARRAY_CABLE_{s}MM2_LENGTH_KM']!r}"
          for s in ARRAY_CABLE_SIZES_MM2],
        *[f"{f'CABLE_KGM_{s}MM2':<31} = {tech[f'CABLE_KGM_{s}MM2']!r}" for s in ARRAY_CABLE_SIZES_MM2],
        f"{'EXPORT_CABLE_MASS_T':<31} = {tech['EXPORT_CABLE_MASS_T']!r}",
        "",
        "# Offshore substation(s) (ORBIT ElectricalDesign), whole farm: topside + substructure (t)",
        f"{'OSS_TOTAL_MASS_T':<31} = {tech['OSS_TOTAL_MASS_T']!r}",
        "",
        "# Installation (ORBIT), whole farm: vessel days per phase (operating, transit, mobilization,",
        "# delay); fuel type and t/day per vessel and time (vessel file: export_from_orbit.yaml > VESSELS)",
        "INSTALLATION_DAYS = " + pprint.pformat(tech["INSTALLATION_DAYS"], indent=4, width=100, sort_dicts=False),
        "",
        "INSTALLATION_VESSEL_FUEL_T_PER_DAY = " + pprint.pformat(tech["INSTALLATION_VESSEL_FUEL_T_PER_DAY"],
                                                                indent=4, width=100, sort_dicts=False),
        "",
        "# CAPEX (ORBIT, default costs = 2024 USD), whole farm: balance of plant and installation per phase",
        "BOP_CAPEX_USD = " + pprint.pformat(tech["BOP_CAPEX_USD"], indent=4, width=100, sort_dicts=False),
        "",
        "INSTALLATION_CAPEX_USD = " + pprint.pformat(tech["INSTALLATION_CAPEX_USD"], indent=4, width=100,
                                                     sort_dicts=False),
        "",
        "# O&M (WOMBAT, default data = placeholders), whole farm: OpEx per year by category (USD 2024),",
        "# production-based availability (information: the energy uses WAVES' own WOMBAT run), lifetime vessel hours",
        "OM_OPEX_USD_PER_YEAR = " + pprint.pformat(tech["OM_OPEX_USD_PER_YEAR"], indent=4, width=100, sort_dicts=False),
        "",
        f"OM_AVAILABILITY_WOMBAT = {tech['OM_AVAILABILITY_WOMBAT']!r}",
        "",
        "OM_VESSEL_HOURS = " + pprint.pformat(tech["OM_VESSEL_HOURS"], indent=4, width=100, sort_dicts=False),
        "",
        "OM_VESSEL_FUEL_L_PER_H = " + pprint.pformat(tech["OM_VESSEL_FUEL_L_PER_H"], indent=4, width=100,
                                                     sort_dicts=False) + "   # l/h and fuel type (R23: Arvesen et al. 2013; HLV = its WTIV)",
        "",
        "# O&M replacements (WOMBAT per Carroll group x replacement_material, W1): turbine materials replaced, kg, whole farm, lifetime",
        "OM_REPLACED_MATERIALS_KG = " + pprint.pformat(tech["OM_REPLACED_MATERIALS_KG"], indent=4, width=100,
                                                       sort_dicts=False),
        "",
        "# ADDED 2026-12-14 (R13): array cable replaced in O&M (WOMBAT, one whole section per replacement),",
        "# km per size, whole farm, lifetime (same kg/m and materials as the installed cable)",
        *[f"{f'OM_REPLACED_ARRAY_CABLE_{s}MM2_KM':<35} = {tech[f'OM_REPLACED_ARRAY_CABLE_{s}MM2_KM']!r}"
          for s in ARRAY_CABLE_SIZES_MM2],
        "",
    ]
    return "\n".join(lines)


def write_exports(inputs, turbines=None, dirs=None):
    """
    Write technical_output_<P>MW.py for every upscaled turbine to every folder
    in EXPORT_DIRS. Exported files of earlier runs (other powers) are removed
    first, so the folders hold exactly the current target powers.

    Args:
        turbines (dict): load_upscaled_turbines() (default: read the file)
        dirs (list): output folders; defaults to EXPORT_DIRS

    Returns:
        list: paths written
    """
    paths = []
    for folder in (dirs or EXPORT_DIRS):
        for old in glob.glob(os.path.join(folder, "technical_output_*MW.py")):
            os.remove(old)
        for P, tech in exports_by_power(inputs, turbines).items():
            path = os.path.join(folder, EXPORT_PATTERN.format(P=P))
            with open(path, "w", encoding="utf-8") as f:
                f.write(_render(tech, inputs, P))
            paths.append(path)
    return paths


# =============================================================================
# Tables for display
# =============================================================================

def farm_constants_table(inputs, turbines=None):
    """
    Farm and energy constants for each upscaled turbine.

    Args:
        turbines (dict): load_upscaled_turbines() (default: read the file)

    Returns:
        DataFrame: P_MW, n_turbines, farm_capacity_MW, capacity_factor, lifetime_y, energy_net_kWh
    """
    turbines = turbines if turbines is not None else load_upscaled_turbines()
    rows = []
    for P, t in turbines.items():
        cf, energy_kwh = waves_energy(P, t, inputs)
        rows.append({
            "P_MW":             P,
            "n_turbines":       n_turbines(P, inputs),
            "farm_capacity_MW": farm_capacity_MW(P, inputs),
            "capacity_factor":  cf,
            "lifetime_y":       inputs["FARM"]["project_lifetime_y"],
            "energy_net_kWh":   energy_kwh,
        })
    return pd.DataFrame(rows)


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
