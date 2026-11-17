# =============================================================================
# upscaling.py — Turbine size variables and component masses
# =============================================================================
# Re-evaluates the component mass laws at a new rated power P. The size of the
# turbine at P (rotor diameter, rotor speed, torque, hub height, rated wind
# speed) follows the SCALING rules (constant specific power, constant tip speed
# and tip clearance, constant rated wind speed). The stored reference turbine of
# the same power (REAL_RESULTS) can be used instead (TURBINE_SOURCE: reference). The
# baseline turbine (parameters, component baseline masses, material mix) comes
# from 01_inputs/baseline_turbine.yaml, the farm from 01_inputs/other_inputs.yaml;
# the sizes to scale to, the size rules, the mass laws and the reference turbines
# from 02_upscaling/upscaling_parameters.yaml.
#
# A component without a law in SCALING_LAWS is not upscaled: it keeps its
# baseline mass at every P.
#
# File organisation:
# 1. Input loading
# 2. Size variables (D, omega, torque, hub height, rated wind speed)
# 3. Mass law evaluation
# 4. Component masses for one or many P
# 4b. Reference turbine (TURBINE_SOURCE: reference)
# 5. Group totals
# 6. Tables for display
# =============================================================================

import math
import os

import pandas as pd
import yaml


# =============================================================================
# Paths and unit conversions
# =============================================================================

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INPUTS_DIR = os.path.join(_ROOT, "01_inputs")
UPSCALING_DIR = os.path.dirname(os.path.abspath(__file__))
INPUT_FILES = (
    os.path.join(INPUTS_DIR, "baseline_turbine.yaml"),        # the IEA 15 MW baseline turbine: size, component masses, material mix
    os.path.join(INPUTS_DIR, "other_inputs.yaml"),            # farm, site and installation vessel inputs
    os.path.join(UPSCALING_DIR, "upscaling_parameters.yaml"), # target sizes, size rules, mass laws, reference turbines
)

KW_PER_MW = 1000.0
W_PER_KW  = 1000.0
KG_PER_T  = 1000.0

# COMPONENTS groups that make up the turbine
TURBINE_GROUPS = ("rotor", "nacelle", "tower")


# =============================================================================
# 1. Input loading
# =============================================================================

def load_turbine_inputs(paths=None):
    """
    Load the model inputs and merge them into one dict:
    01_inputs/baseline_turbine.yaml, 01_inputs/other_inputs.yaml and
    02_upscaling/upscaling_parameters.yaml.

    Args:
        paths (list): optional alternative input files (default INPUT_FILES)

    Returns:
        dict: all top-level blocks of the files
    """
    inputs = {}
    for path in (paths or INPUT_FILES):
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        # A block defined in two files would silently override the other
        clash = set(data) & set(inputs)
        if clash:
            raise ValueError(f"{path}: block(s) {sorted(clash)} already defined in another input file")
        inputs.update(data)
    return inputs


def _grouped(block):
    """{component: (group, value)} from a block grouped by rotor / nacelle / tower."""
    # A group whose entries are all commented out loads as None
    return {name: (group, value) for group, entries in block.items() for name, value in (entries or {}).items()}


def component_list(inputs):
    """
    One record per component, joining COMPONENTS (group + baseline mass) and
    BILL_OF_MATERIALS (material group) of baseline_turbine.yaml with
    SCALING_LAWS (mass law) of upscaling_parameters.yaml.

    Returns:
        list of dict: name, group, m0_kg, law (None = not upscaled),
                      bom_group (None = no material split)
    """
    laws = _grouped(inputs["SCALING_LAWS"])
    bom_of = {}
    for bom_group, spec in inputs["BILL_OF_MATERIALS"].items():
        for name in spec["components"]:
            if name in bom_of:
                raise ValueError(f"'{name}' is in two BILL_OF_MATERIALS groups")
            bom_of[name] = bom_group

    records = []
    for group, masses in inputs["COMPONENTS"].items():
        for name, m0 in masses.items():
            law_group, law = laws.pop(name, (group, None))
            if law_group != group:
                raise ValueError(f"'{name}' is under '{group}' in COMPONENTS but under '{law_group}' in SCALING_LAWS")
            records.append({"name": name, "group": group, "m0_kg": m0, "law": law,
                            "bom_group": bom_of.pop(name, None)})
    # Names left over are typos (not in COMPONENTS)
    unknown = sorted(set(laws) | set(bom_of))
    if unknown:
        raise ValueError(f"Component name(s) not in COMPONENTS (SCALING_LAWS / BILL_OF_MATERIALS): {unknown}")
    return records


# =============================================================================
# 2. Size variables
# =============================================================================

def rotor_diameter(P_kW, inputs):
    """Rotor diameter (m) at power P_kW following SCALING.rotor_diameter_rule."""
    base = inputs["BASELINE"]
    rule = inputs["SCALING"]["rotor_diameter_rule"]
    if rule == "constant_specific_power":
        # Same rated power per swept area as the baseline turbine
        return base["rotor_diameter_m"] * math.sqrt(P_kW / base["power_kW"])
    raise ValueError(f"Unknown rotor_diameter_rule '{rule}'")


def tip_speed(P_kW, inputs):
    """Maximum tip speed (m/s) at power P_kW following SCALING.tip_speed_rule."""
    rule = inputs["SCALING"]["tip_speed_rule"]
    if rule == "constant":
        return inputs["BASELINE"]["max_tip_speed_m_s"]
    raise ValueError(f"Unknown tip_speed_rule '{rule}'")


def hub_height(D_m, inputs):
    """Hub height (m) for rotor diameter D_m following SCALING.hub_height_rule."""
    base = inputs["BASELINE"]
    rule = inputs["SCALING"]["hub_height_rule"]
    if rule == "constant_tip_clearance":
        # Same clearance between the lowest blade tip and the sea as the baseline turbine
        return D_m / 2 + (base["hub_height_m"] - base["rotor_diameter_m"] / 2)
    raise ValueError(f"Unknown hub_height_rule '{rule}'")


def rated_wind_speed(P_kW, inputs):
    """Rated wind speed (m/s) at power P_kW following SCALING.rated_wind_speed_rule."""
    rule = inputs["SCALING"]["rated_wind_speed_rule"]
    if rule == "constant":
        return inputs["BASELINE"]["rated_wind_speed_m_s"]
    raise ValueError(f"Unknown rated_wind_speed_rule '{rule}'")


def rotor_speed(P_kW, inputs):
    """Rated rotor speed omega (rad/s) at power P_kW: tip speed / rotor radius."""
    return tip_speed(P_kW, inputs) / (rotor_diameter(P_kW, inputs) / 2)


def rated_torque(P_kW, inputs):
    """
    Rated torque (kNm) at power P_kW, scaled from the baseline turbine:
    T = T_base * (P / P_base) * (omega_base / omega). Gives
    BASELINE.rated_torque_kNm at P_base.
    """
    base = inputs["BASELINE"]
    P0 = base["power_kW"]
    return base["rated_torque_kNm"] * (P_kW / P0) * (rotor_speed(P0, inputs) / rotor_speed(P_kW, inputs))


def size_variables(P_MW, inputs, D_m=None):
    """
    Size variables for one rated power.

    Args:
        P_MW (float): rated power (MW)
        inputs (dict): output of load_turbine_inputs()
        D_m (float): optional given rotor diameter (m) instead of
                     SCALING.rotor_diameter_rule; rotor speed and torque follow from it

    Returns:
        dict: P_MW, P_kW, D_m, specific_power_W_m2, tip_speed_m_s,
              omega_rad_s, rpm, torque_kNm, hub_height_m, rated_wind_speed_m_s
    """
    P_kW  = P_MW * KW_PER_MW
    if D_m is None:
        D      = rotor_diameter(P_kW, inputs)
        omega  = rotor_speed(P_kW, inputs)
        torque = rated_torque(P_kW, inputs)
    else:
        base   = inputs["BASELINE"]
        D      = D_m
        omega  = tip_speed(P_kW, inputs) / (D / 2)
        torque = (base["rated_torque_kNm"] * (P_kW / base["power_kW"])
                  * rotor_speed(base["power_kW"], inputs) / omega)
    area  = math.pi * D ** 2 / 4
    return {
        "P_MW":                P_MW,
        "P_kW":                P_kW,
        "D_m":                 D,
        "specific_power_W_m2": P_kW * W_PER_KW / area,
        "tip_speed_m_s":       tip_speed(P_kW, inputs),
        "omega_rad_s":         omega,
        "rpm":                 omega * 60 / (2 * math.pi),
        "torque_kNm":          torque,
        "hub_height_m":         hub_height(D, inputs),
        "rated_wind_speed_m_s": rated_wind_speed(P_kW, inputs),
    }


# =============================================================================
# 3. Mass law evaluation
# =============================================================================

# Law driver → size_variables() key, and → BASELINE key (its baseline value x0)
_DRIVERS       = {"P": "P_kW", "D": "D_m", "T": "torque_kNm"}
_BASELINE_KEYS = {"P": "power_kW", "D": "rotor_diameter_m", "T": "rated_torque_kNm"}

# Special drivers (SPECIAL_DRIVERS in upscaling_parameters.yaml) and the variable they use
# (generator_torque: the product P·D, i.e. the torque at constant tip speed)
_SPECIAL_VARIABLE = {"main_bearing": "D", "generator_torque": "P·D"}


def _variable(law):
    """Size variable of a law: its driver, or the variable of a special driver."""
    return _SPECIAL_VARIABLE.get(law["driver"], law["driver"])


def _baseline_value(variable, inputs):
    """Baseline value x0 of a size variable ('P', 'D', 'T' or 'P·D')."""
    base = inputs["BASELINE"]
    if variable == "P·D":
        return base["power_kW"] * base["rotor_diameter_m"]
    return base[_BASELINE_KEYS[variable]]


def _shape(law, sv, inputs):
    """Shape of a mass law at the size variables sv (the mass is proportional to it)."""
    driver = law["driver"]
    if driver in _DRIVERS:
        return sv[_DRIVERS[driver]] ** law["exponent"]
    if driver == "main_bearing":
        p = inputs["SPECIAL_DRIVERS"]["main_bearing"]
        D = sv["D_m"]
        return (p["a"] * D - p["b"]) * D ** p["exponent"]
    if driver == "generator_torque":
        # INNWIND-EIC direct-drive generator: mass ∝ torque^exponent, torque ∝ P·D at constant tip speed
        p = inputs["SPECIAL_DRIVERS"]["generator_torque"]
        return (sv["P_kW"] * sv["D_m"]) ** p["exponent"]
    raise ValueError(f"Unknown mass law driver '{driver}'")


def baseline_size_variables(inputs):
    """size_variables() at the baseline rated power: the anchors x0 of the mass laws."""
    return size_variables(inputs["BASELINE"]["power_kW"] / KW_PER_MW, inputs)


def evaluate_rule(law, m0, sv, sv0, inputs):
    """
    Mass of one component: m0 * shape(sv) / shape(sv0), so the component has
    its baseline mass m0 at the baseline size. No law: m0 (not upscaled).

    Args:
        law (dict): mass law from SCALING_LAWS, or None
        m0 (float): baseline mass (kg), from COMPONENTS
        sv (dict): size_variables() of the target
        sv0 (dict): baseline_size_variables()

    Returns:
        float: mass (kg)
    """
    if law is None:
        return m0
    return m0 * _shape(law, sv, inputs) / _shape(law, sv0, inputs)


def _fmt(x):
    """Compact number formatting for rule descriptions (whole numbers in full, e.g. 195750)."""
    return str(int(x)) if float(x).is_integer() else f"{x:g}"


def describe_rule(law, m0, inputs):
    """
    Human-readable text of a mass law, e.g. '195750·(D/240)^2.32'.

    Returns:
        str
    """
    if law is None:
        return f"{_fmt(m0)} (not upscaled)"
    driver = law["driver"]
    x0 = _fmt(_baseline_value(_variable(law), inputs))
    if driver in _DRIVERS:
        return f"{_fmt(m0)}·({driver}/{x0})^{_fmt(law['exponent'])}"
    if driver == "main_bearing":
        p = inputs["SPECIAL_DRIVERS"]["main_bearing"]
        return (f"{_fmt(m0)}·f(D)/f({x0}), f(D) = ({_fmt(p['a'])}·D − {_fmt(p['b'])})"
                f"·D^{_fmt(p['exponent'])}")
    if driver == "generator_torque":
        p = inputs["SPECIAL_DRIVERS"]["generator_torque"]
        return f"{_fmt(m0)}·(P·D/{x0})^{_fmt(p['exponent'])}"
    return driver


def rule_parameters(law, m0, inputs):
    """
    Key parameters of a mass law for display tables.

    Returns:
        dict: driver, variable, anchor (baseline value x0), anchor_mass (m0), exponent
    """
    if law is None:
        return {"driver": None, "variable": None, "anchor": None, "anchor_mass": m0, "exponent": None}
    exponent = law.get("exponent", inputs["SPECIAL_DRIVERS"].get(law["driver"], {}).get("exponent"))
    return {
        "driver":      law["driver"],
        "variable":    _variable(law),
        "anchor":      _baseline_value(_variable(law), inputs),
        "anchor_mass": m0,
        "exponent":    exponent,
    }


# =============================================================================
# 4. Component masses
# =============================================================================

def component_masses(P_MW, inputs):
    """
    Mass of every component at one rated power.

    Returns:
        DataFrame: P_MW, D_m, omega_rad_s, torque_kNm, component,
                   group, mass_rule, mass_kg, bom_group, status
                   (status: 'scaled' or 'not_upscaled')
    """
    sv  = size_variables(P_MW, inputs)
    sv0 = baseline_size_variables(inputs)
    common = {
        "P_MW":        P_MW,
        "D_m":         sv["D_m"],
        "omega_rad_s": sv["omega_rad_s"],
        "torque_kNm":  sv["torque_kNm"],
    }
    rows = []
    for comp in component_list(inputs):
        rows.append({
            **common,
            "component": comp["name"],
            "group":     comp["group"],
            "mass_rule": describe_rule(comp["law"], comp["m0_kg"], inputs),
            "mass_kg":   evaluate_rule(comp["law"], comp["m0_kg"], sv, sv0, inputs),
            "bom_group": comp["bom_group"],
            "status":    "scaled" if comp["law"] else "not_upscaled",
        })
    return pd.DataFrame(rows)


def target_powers(inputs, override=None):
    """List of target powers (MW): the override if given, else SCALING.target_power_MW."""
    powers = override if override is not None else inputs["SCALING"]["target_power_MW"]
    return [float(p) for p in powers]


def run_upscaling(inputs, powers_MW=None):
    """
    Component masses for every target power, stacked in one table.

    Args:
        inputs (dict): output of load_turbine_inputs()
        powers_MW (list): optional override of SCALING.target_power_MW

    Returns:
        DataFrame: concatenation of component_masses() for each P
    """
    frames = [component_masses(P, inputs) for P in target_powers(inputs, powers_MW)]
    return pd.concat(frames, ignore_index=True)


def size_table(inputs, powers_MW=None):
    """
    Size variables for every target power.

    Returns:
        DataFrame: one row per P
    """
    return pd.DataFrame([size_variables(P, inputs) for P in target_powers(inputs, powers_MW)])


# =============================================================================
# 4b. Reference turbine (TURBINE_SOURCE: reference)
# =============================================================================

TURBINE_SOURCES = ("upscaled", "reference")


def turbine_source(inputs):
    """TURBINE_SOURCE of upscaling_parameters.yaml: 'upscaled' (default) or 'reference'."""
    source = inputs.get("TURBINE_SOURCE", "upscaled")
    if source not in TURBINE_SOURCES:
        raise ValueError(f"TURBINE_SOURCE must be one of {TURBINE_SOURCES}, not '{source}'")
    return source


def reference_turbine(P_MW, inputs):
    """
    The stored reference turbine of rated power P_MW: the baseline turbine
    (BASELINE + COMPONENTS) at the baseline power, otherwise the REAL_RESULTS
    entry with this rated power.

    Returns:
        dict: name, rotor_diameter_m, hub_height_m, rated_wind_speed_m_s,
              components ({group: {component: kg}})
    Raises:
        ValueError: no reference turbine stored for this rated power
    """
    base = inputs["BASELINE"]
    if math.isclose(P_MW * KW_PER_MW, base["power_kW"]):
        return {**base, "components": inputs["COMPONENTS"]}
    for name, ref in inputs.get("REAL_RESULTS", {}).items():
        if math.isclose(P_MW, ref["rated_power_MW"]):
            return {"name": name, **ref}
    raise ValueError(f"No reference turbine stored for {P_MW:g} MW (02_upscaling/upscaling_parameters.yaml > "
                     "REAL_RESULTS): TURBINE_SOURCE: reference needs one for every target power")


def _reference_value(ref, key, P_MW):
    """One value of a reference turbine (error if it is not stored)."""
    value = ref.get(key)
    if value is None:
        raise ValueError(f"The {P_MW:g} MW reference turbine ({ref['name']}) has no '{key}' in "
                         "REAL_RESULTS (needed by TURBINE_SOURCE: reference)")
    return value


def reference_size_variables(P_MW, inputs):
    """
    size_variables() of the reference turbine: its stored rotor diameter, hub
    height, rated wind speed, max tip speed, rated rotor speed and rated torque
    (error if one is not stored).
    """
    ref = reference_turbine(P_MW, inputs)
    sv = size_variables(P_MW, inputs, D_m=_reference_value(ref, "rotor_diameter_m", P_MW))
    rpm = _reference_value(ref, "rated_rotor_speed_rpm", P_MW)
    sv.update({
        "hub_height_m":         _reference_value(ref, "hub_height_m", P_MW),
        "rated_wind_speed_m_s": _reference_value(ref, "rated_wind_speed_m_s", P_MW),
        "tip_speed_m_s":        _reference_value(ref, "max_tip_speed_m_s", P_MW),
        "rpm":                  rpm,
        "omega_rad_s":          rpm * 2 * math.pi / 60,
        "torque_kNm":           _reference_value(ref, "rated_torque_kNm", P_MW),
    })
    return sv


def reference_component_masses(P_MW, inputs):
    """
    Same table as component_masses() with the masses of the reference turbine.

    Raises:
        ValueError: no reference turbine for P_MW, or no mass stored for a component
    """
    ref = reference_turbine(P_MW, inputs)
    real = {c: kg for comps in ref["components"].values() for c, kg in (comps or {}).items()}
    sv = reference_size_variables(P_MW, inputs)
    rows = []
    for comp in component_list(inputs):
        kg = real.get(comp["name"])
        if kg is None:
            raise ValueError(f"The {P_MW:g} MW reference turbine ({ref['name']}) has no mass for "
                             f"'{comp['name']}' in REAL_RESULTS (needed by TURBINE_SOURCE: reference)")
        rows.append({
            "P_MW":        P_MW,
            "D_m":         sv["D_m"],
            "omega_rad_s": sv["omega_rad_s"],
            "torque_kNm":  sv["torque_kNm"],
            "component":   comp["name"],
            "group":       comp["group"],
            "mass_rule":   f"reference ({ref['name']})",
            "mass_kg":     float(kg),
            "bom_group":   comp["bom_group"],
            "status":      "reference",
        })
    return pd.DataFrame(rows)


# =============================================================================
# 5. Group totals
# =============================================================================

def group_totals(comp_df, inputs):
    """
    Rotor / nacelle / tower / turbine mass per P, plus t/MW, N turbines and farm mass.

    Args:
        comp_df (DataFrame): output of run_upscaling()

    Returns:
        DataFrame: one row per P
    """
    farm_MW = inputs["FARM"]["farm_capacity_MW"]
    rows = []
    for P, df in comp_df.groupby("P_MW", sort=False):
        by_group = df.groupby("group")["mass_kg"].sum()
        turbine = sum(by_group.get(g, 0.0) for g in TURBINE_GROUPS)
        n = farm_MW / P
        rows.append({
            "P_MW":             P,
            "rotor_kg":         by_group.get("rotor", 0.0),
            "nacelle_kg":       by_group.get("nacelle", 0.0),
            "tower_kg":         by_group.get("tower", 0.0),
            "turbine_kg":       turbine,
            "turbine_t_per_MW": turbine / KG_PER_T / P,
            "n_turbines":       n,
            "farm_mass_t":      turbine * n / KG_PER_T,
        })
    return pd.DataFrame(rows)


# =============================================================================
# 6. Tables for display
# =============================================================================

def inputs_overview_table(inputs):
    """
    Baseline turbine and farm inputs in one table.

    Returns:
        DataFrame: block, input, value
    """
    rows = []
    for block in ("BASELINE", "FARM"):
        for key, value in inputs.get(block, {}).items():
            rows.append({"block": block, "input": key, "value": value})
    return pd.DataFrame(rows)


def scaling_settings_table(inputs):
    """SCALING block as a two-column table."""
    return pd.DataFrame([{"setting": k, "value": str(v)} for k, v in inputs["SCALING"].items()])


def component_rules_table(inputs):
    """
    One row per component: law text and parameters (anchor = baseline value,
    anchor_mass = baseline mass), BoM group and status.

    Returns:
        DataFrame
    """
    rows = []
    for comp in component_list(inputs):
        rows.append({
            "component": comp["name"],
            "rule":      describe_rule(comp["law"], comp["m0_kg"], inputs),
            **rule_parameters(comp["law"], comp["m0_kg"], inputs),
            "bom_group": comp["bom_group"],
            "status":    "scaled" if comp["law"] else "not_upscaled",
        })
    return pd.DataFrame(rows)


def component_mass_table(comp_df):
    """
    Component masses: rows = components, columns = P (kg), plus status.

    Returns:
        DataFrame
    """
    order = list(dict.fromkeys(comp_df["component"]))
    piv = comp_df.pivot_table(index="component", columns="P_MW", values="mass_kg", aggfunc="sum", sort=False)
    piv.columns = [f"{p:g} MW (kg)" for p in piv.columns]
    piv = piv.reindex(order)
    piv["status"] = comp_df.groupby("component", sort=False)["status"].first().reindex(order)
    return piv
