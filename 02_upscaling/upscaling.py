# =============================================================================
# upscaling.py — turbine size and component masses at a rated power P
# =============================================================================
# Size from fixed rules (constant specific power, tip speed and tip clearance), or
# the real turbine when TURBINE_SOURCE: reference; masses from SCALING_LAWS:
# m = m0 * f(x) / f(x0). Inputs: 01_inputs/*.yaml, 02_upscaling/upscaling_parameters.yaml.
# =============================================================================

import functools
import importlib.util
import math
import os
import sys

import pandas as pd
import yaml


# =============================================================================
# Paths and unit conversions
# =============================================================================

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INPUTS_DIR = os.path.join(_ROOT, "01_inputs")
UPSCALING_DIR = os.path.dirname(os.path.abspath(__file__))
INPUT_FILES = (
    os.path.join(INPUTS_DIR, "baseline_turbine_15MW.yaml"),   # IEA 15 MW baseline: size, component masses
    os.path.join(INPUTS_DIR, "real_turbine_22MW.yaml"),       # IEA 22 MW real turbine (REAL_RESULTS)
    os.path.join(INPUTS_DIR, "other_inputs.yaml"),            # farm, site, vessel fuel, material mix
    os.path.join(UPSCALING_DIR, "upscaling_parameters.yaml"), # turbines to upscale, mass laws
)

# Capacity factor package: its power curve gives the rated wind speed
CAPACITY_FACTOR_DIR = os.path.join(INPUTS_DIR, "capacity_factor")

KW_PER_MW = 1000.0
W_PER_KW  = 1000.0
KG_PER_T  = 1000.0

# COMPONENTS groups that make up the turbine
# CHANGED 2026-12-17: group header names (were rotor / nacelle / tower). CHANGED 2026-12-19 (R24):
# full path under 1. Wind Turbine of the LCA tree: groups '1.<n> <group>', components
# '1.<n>.<m> <name>' (e.g. '1.2.5 Generator Stator'). Groups only sum masses, never in a law.
TURBINE_GROUPS = ("1.1 Rotor", "1.2 Nacelle", "1.3 Tower")


# =============================================================================
# 1. Input loading
# =============================================================================

def load_turbine_inputs(paths=None):
    """
    Load the model inputs (INPUT_FILES) and merge them into one dict.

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
    """{component: (group, value)} from a block grouped by 1.1 Rotor / 1.2 Nacelle / 1.3 Tower."""
    # A group whose entries are all commented out loads as None
    return {name: (group, value) for group, entries in block.items() for name, value in (entries or {}).items()}


def component_list(inputs):
    """
    One record per component, joining COMPONENTS (group + baseline mass) and
    BILL_OF_MATERIALS (material group) of 01_inputs with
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
    """Rotor diameter (m) at power P_kW: constant specific power, D = D0 * sqrt(P / P0)."""
    base = inputs["BASELINE"]
    return base["rotor_diameter_m"] * math.sqrt(P_kW / base["power_kW"])


def tip_speed(P_kW, inputs):
    """Maximum tip speed (m/s): the same as the baseline."""
    return inputs["BASELINE"]["max_tip_speed_m_s"]


def hub_height(D_m, inputs):
    """Hub height (m): constant tip clearance, hub = D/2 + (hub0 - D0/2)."""
    base = inputs["BASELINE"]
    return D_m / 2 + (base["hub_height_m"] - base["rotor_diameter_m"] / 2)


def capacity_factor_package():
    """The 01_inputs/capacity_factor package (loaded once from its folder)."""
    name = "capacity_factor"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(
            name, os.path.join(CAPACITY_FACTOR_DIR, "__init__.py"), submodule_search_locations=[CAPACITY_FACTOR_DIR])
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


@functools.lru_cache(maxsize=None)
def _cf_inputs():
    """capacity_factor_inputs.yaml (read once)."""
    return capacity_factor_package().load_cf_inputs()


def rated_wind_speed(P_kW, D_m, inputs):
    """
    Rated wind speed (m/s) of the power curve of 01_inputs/capacity_factor: the real
    IEA 15 MW curve scaled to the rated power (since 2026-12-09), so the same at every
    size (10.67 m/s, first point of the IEA table at rated power; the same curve is
    given to WOMBAT and FLORIS). Used for every turbine, also with TURBINE_SOURCE:
    reference; the IEA report values (15 MW 10.59, 22 MW 11.0 m/s) are only comments in 01_inputs.
    """
    cfp, cf = capacity_factor_package(), _cf_inputs()
    return float(cfp.rated_wind_speed(cf))
    # NOT USED (2026-12-09): generic INNWIND curve (rated speed depends on P, D and air density)
    # turbine = cfp.TurbineInputs("", P_kW, D_m, 0.0, **cf.power_curve)
    # return float(cfp.rated_wind_speed(turbine, cf.site.air_density))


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
        D_m (float): optional given rotor diameter (m) instead of constant
                     specific power (reference turbine); rotor speed and torque follow from it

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
        "rated_wind_speed_m_s": rated_wind_speed(P_kW, D, inputs),
    }


# =============================================================================
# 3. Mass law evaluation
# =============================================================================

# Size variable → size_variables() key, and → BASELINE key (its baseline value x0)
_DRIVERS       = {"P": "P_kW", "D": "D_m", "T": "torque_kNm"}
_BASELINE_KEYS = {"P": "power_kW", "D": "rotor_diameter_m", "T": "rated_torque_kNm"}


def _formula(law, inputs):
    """COMPONENT_FORMULAS entry of a law whose driver is a component name, else None."""
    if law["driver"] in _DRIVERS:
        return None
    formulas = inputs.get("COMPONENT_FORMULAS", {})
    if law["driver"] not in formulas:
        raise ValueError(f"Mass law driver '{law['driver']}' is neither P, D, T nor in COMPONENT_FORMULAS")
    return formulas[law["driver"]]


def _variable(law, inputs):
    """Size variable of a law: 'P', 'D', 'T' or 'P·D'."""
    formula = _formula(law, inputs)
    return law["driver"] if formula is None else formula["variable"]


def _value(variable, sv):
    """Value of a size variable in size_variables() sv."""
    if variable == "P·D":
        return sv["P_kW"] * sv["D_m"]
    return sv[_DRIVERS[variable]]


def _baseline_value(variable, inputs):
    """Baseline value x0 of a size variable ('P', 'D', 'T' or 'P·D')."""
    base = inputs["BASELINE"]
    if variable == "P·D":
        return base["power_kW"] * base["rotor_diameter_m"]
    return base[_BASELINE_KEYS[variable]]


def _shape(law, sv, inputs):
    """
    Shape f of a mass law at the size variables sv (the mass is proportional to it):
    x^exponent, or (a·x − b)·x^exponent for a component formula with a and b.
    """
    formula = _formula(law, inputs) or law
    x = _value(_variable(law, inputs), sv)
    shape = x ** formula["exponent"]
    if "a" in formula:
        shape *= formula["a"] * x - formula["b"]
    return shape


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
    formula = _formula(law, inputs) or law
    var = _variable(law, inputs)
    x0 = _fmt(_baseline_value(var, inputs))
    if "a" in formula:
        return (f"{_fmt(m0)}·f({var})/f({x0}), f({var}) = ({_fmt(formula['a'])}·{var} − "
                f"{_fmt(formula['b'])})·{var}^{_fmt(formula['exponent'])}")
    return f"{_fmt(m0)}·({var}/{x0})^{_fmt(formula['exponent'])}"


def rule_parameters(law, m0, inputs):
    """
    Key parameters of a mass law for display tables.

    Returns:
        dict: driver, variable, anchor (baseline value x0), anchor_mass (m0), exponent
    """
    if law is None:
        return {"driver": None, "variable": None, "anchor": None, "anchor_mass": m0, "exponent": None}
    exponent = (_formula(law, inputs) or law)["exponent"]
    return {
        "driver":      law["driver"],
        "variable":    _variable(law, inputs),
        "anchor":      _baseline_value(_variable(law, inputs), inputs),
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
    """
    Target powers (MW): the override if given, else the 15 MW baseline plus
    UPSCALE_TO_MW, sorted and without repeats.
    """
    if override is not None:
        return [float(p) for p in override]
    baseline = inputs["BASELINE"]["power_kW"] / KW_PER_MW
    return sorted({float(baseline), *(float(p) for p in inputs.get("UPSCALE_TO_MW") or [])})


def run_upscaling(inputs, powers_MW=None):
    """
    Component masses for every target power, stacked in one table.

    Args:
        inputs (dict): output of load_turbine_inputs()
        powers_MW (list): optional override of target_powers()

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
        dict: name, rotor_diameter_m, hub_height_m, max_tip_speed_m_s,
              rated_rotor_speed_rpm, rated_torque_kNm, components ({group: {component: kg}})
    Raises:
        ValueError: no reference turbine stored for this rated power
    """
    base = inputs["BASELINE"]
    if math.isclose(P_MW * KW_PER_MW, base["power_kW"]):
        return {**base, "components": inputs["COMPONENTS"]}
    for name, ref in inputs.get("REAL_RESULTS", {}).items():
        if math.isclose(P_MW, ref["rated_power_MW"]):
            return {"name": name, **ref}
    raise ValueError(f"No real turbine stored for {P_MW:g} MW (01_inputs, REAL_RESULTS): "
                     "TURBINE_SOURCE: reference needs one for every target power")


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
    height, max tip speed, rated rotor speed and rated torque (error if one is
    not stored). Rated wind speed: from the power curve of 01_inputs/capacity_factor
    (IEA 15 MW scaled, the same at every size), as for the upscaled turbines (the IEA
    report values are only kept as comments in 01_inputs).
    """
    ref = reference_turbine(P_MW, inputs)
    sv = size_variables(P_MW, inputs, D_m=_reference_value(ref, "rotor_diameter_m", P_MW))
    rpm = _reference_value(ref, "rated_rotor_speed_rpm", P_MW)
    sv.update({
        "hub_height_m":         _reference_value(ref, "hub_height_m", P_MW),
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

def n_turbines(P_MW, inputs):
    """Number of turbines in the farm: whole turbines, round(farm_capacity_MW / P_MW). Since 2026-12-29
    the sizes are farm / N (UPSCALE_TO_MW), so N x P = farm_capacity_MW (farm_capacity_check)."""
    return round(inputs["FARM"]["farm_capacity_MW"] / P_MW)


def farm_capacity_MW(P_MW, inputs):
    """Installed farm capacity with whole turbines: N_TURBINES x P (e.g. 50 x 15 = 750 MW)."""
    return n_turbines(P_MW, inputs) * P_MW


def farm_capacity_check(inputs, powers_MW=None, tolerance=0.0005):
    """
    ADDED 2026-12-29 (user decision: constant farm size, whole turbines, sizes = farm / N; see
    upscaling_parameters.yaml > UPSCALE_TO_MW). Warnings for every target power whose farm
    (N x P) is more than `tolerance` (0.05 %) off FARM > farm_capacity_MW.

    Returns:
        list: warning texts (empty = every size gives the target farm)
    """
    farm = float(inputs["FARM"]["farm_capacity_MW"])
    out = []
    for P in target_powers(inputs, powers_MW):
        N = n_turbines(P, inputs)
        if abs(N * P / farm - 1) > tolerance:
            out.append(f"{P:g} MW x {N} turbines = {N * P:g} MW, not {farm:g} MW: use {farm / N:.2f} MW "
                       f"(upscaling_parameters.yaml > UPSCALE_TO_MW)")
    return out


def group_totals(comp_df, inputs):
    """
    Rotor / nacelle / tower / turbine mass per P, plus t/MW, N turbines and farm mass.

    Args:
        comp_df (DataFrame): output of run_upscaling()

    Returns:
        DataFrame: one row per P
    """
    rows = []
    for P, df in comp_df.groupby("P_MW", sort=False):
        by_group = df.groupby("group")["mass_kg"].sum()
        turbine = sum(by_group.get(g, 0.0) for g in TURBINE_GROUPS)
        n = n_turbines(P, inputs)
        rows.append({
            "P_MW":             P,
            "rotor_kg":         by_group.get(TURBINE_GROUPS[0], 0.0),
            "nacelle_kg":       by_group.get(TURBINE_GROUPS[1], 0.0),
            "tower_kg":         by_group.get(TURBINE_GROUPS[2], 0.0),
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
    """Target powers, turbine source and the fixed size rules as a two-column table."""
    rows = {
        "target_power_MW":  target_powers(inputs),
        "turbine_source":   turbine_source(inputs),
        "rotor_diameter":   "constant specific power",
        "max_tip_speed":    "constant",
        "hub_height":       "constant tip clearance",
        "rated_wind_speed": "from the power curve (01_inputs/capacity_factor)",
    }
    return pd.DataFrame([{"setting": k, "value": str(v)} for k, v in rows.items()])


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
