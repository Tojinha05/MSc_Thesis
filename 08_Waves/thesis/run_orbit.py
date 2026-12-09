# =============================================================================
# run_orbit.py — Run ORBIT for the thesis wind farm and export the results
# =============================================================================
# 1. Read the upscaled turbines (03_intermediate_results/upscaled_turbines.yaml, written by
#    06_run_model/run_upscaling.py: baseline and upscaled turbine, size and masses)
#    and the farm and site inputs (01_inputs/other_inputs.yaml)
# 2. Build the ORBIT config: thesis/orbit_parameters.yaml + thesis values
#    (water depth, number of turbines, turbine with dimensions scaled in
#    thesis/turbine_geometry.py)
# 3. Run ORBIT (design + installation phases), with or without weather delays
#    (orbit_parameters.yaml > thesis_weather)
# 4. Export what the thesis model needs to 03_intermediate_results/export_from_orbit.yaml,
#    and the array layout per size to 03_intermediate_results/orbit_layout_<P>MW.csv (for WOMBAT)
#
# The ORBIT code (08_Waves/ORBIT/) is not modified: every thesis-specific step
# (unit conversion, grouping of the installation hours, ...) is done here.
#
# Run: python 08_Waves/thesis/run_orbit.py   (after 06_run_model/run_upscaling.py;
#      ORBIT installed: pip install -e 08_Waves/ORBIT)
# =============================================================================

import sys
sys.dont_write_bytecode = True   # no __pycache__ files inside the original ORBIT folder

import copy
import datetime
import importlib
import os

import numpy as np
import pandas as pd
import yaml

from ORBIT import ProjectManager

from turbine_geometry import load_base_turbine, scaled_geometry


# =============================================================================
# Paths and settings
# =============================================================================

THESIS_DIR = os.path.dirname(os.path.abspath(__file__))          # 08_Waves/thesis
TOOLS_DIR  = os.path.dirname(THESIS_DIR)                          # 08_Waves (WAVES, ORBIT, WOMBAT)
ROOT       = os.path.dirname(TOOLS_DIR)                           # thesis-model

PARAMETERS_FILE   = os.path.join(THESIS_DIR, "orbit_parameters.yaml")
THESIS_LIBRARY    = os.path.join(THESIS_DIR, "orbit_library")   # thesis ORBIT files (ORBIT falls back to its own library)
EXPORT_FILE       = os.path.join(ROOT, "03_intermediate_results", "export_from_orbit.yaml")
# Turbine-by-turbine array layout per size (read by 08_Waves/thesis/run_wombat.py)
LAYOUT_FILE       = os.path.join(ROOT, "03_intermediate_results", "orbit_layout_{P:g}MW.csv")

# Thesis upscaling (02_upscaling): reads the saved upscaled turbines and the inputs
sys.path.insert(0, ROOT)
up = importlib.import_module("02_upscaling")

# ORBIT is run for every turbine of 03_intermediate_results/upscaled_turbines.yaml
# (the baseline and the upscaled turbines), so the upscaling must run first

# ORBIT MonopileDesign divides kg by 907.185 (US short tons) but labels it "t"
SHORT_TON_TO_T = 0.90718474
KG_PER_T = 1000.0
H_PER_DAY = 24.0


# =============================================================================
# 1. Thesis inputs
# =============================================================================

def _load_yaml(path):
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def hub_wind(hub_height_m):
    """
    Mean wind speed, Weibull k and air density at hub height, from
    01_inputs/other_inputs.yaml > SITE (same calculation as the capacity factor).
    """
    cfp = up.upscaling.capacity_factor_package()
    site = cfp.load_site()
    wind = cfp.hub_height_wind(site, hub_height_m)
    return {"mean_speed_m_s": wind["mean_speed"], "weibull_k": wind["k"], "air_density_kg_m3": site.air_density}


def load_thesis_inputs(turbine, inputs):
    """
    Thesis values ORBIT needs for one turbine.

    Args:
        turbine (dict): one upscaled turbine (up.load_upscaled_turbines())
        inputs (dict): up.load_turbine_inputs() (farm and site)

    Returns:
        dict: P_MW, rotor_diameter_m, hub_height_m, rated_wind_speed_m_s,
              water_depth_m, hub_wind, n_turbines, component_masses_kg, turbine_id
    """
    size = turbine["SIZE"]
    return {
        "P_MW":                 size["rated_power_MW"],
        # Rotor diameter, hub height and rated wind speed of the upscaled turbine
        "rotor_diameter_m":     size["rotor_diameter_m"],
        "hub_height_m":         size["hub_height_m"],
        "rated_wind_speed_m_s": size["rated_wind_speed_m_s"],
        # Water depth: a site value, the same for every turbine size
        "water_depth_m":        inputs["SITE"]["water_depth_m"],
        # Wind at hub height from the SITE wind resource, as in the capacity factor
        "hub_wind":             hub_wind(size["hub_height_m"]),
        # Whole turbines, as in the main model: round(farm_capacity_MW / P)
        "n_turbines":           up.n_turbines(size["rated_power_MW"], inputs),
        "component_masses_kg":  up.component_masses_flat(turbine),
        # Id of the upscaled turbine, stored with the results (consistency check)
        "turbine_id":           up.turbine_fingerprint(turbine),
    }


# =============================================================================
# 2. ORBIT config
# =============================================================================

def build_turbine(thesis):
    """
    ORBIT turbine: the 15MW_generic file with the thesis rotor diameter, hub
    height, rated wind speed, rating and masses, and its dimensions (blade
    length, deck spaces, tower length and sections) scaled to the rotor
    diameter (turbine_geometry.py).
    Masses for installation: blade = blades / 3, tower = tower,
    nacelle = every other component (hub included, lifted with the nacelle).
    """
    turbine = load_base_turbine()
    geo = scaled_geometry(thesis["rotor_diameter_m"], thesis["hub_height_m"], turbine)
    masses = thesis["component_masses_kg"]
    blades_kg = sum(kg for c, kg in masses.items() if "Blades" in c)
    tower_kg  = sum(kg for c, kg in masses.items() if "Tower" in c)
    nacelle_kg = sum(masses.values()) - blades_kg - tower_kg

    turbine["name"] = f"Thesis {thesis['P_MW']:g} MW turbine"
    turbine["turbine_rating"]  = thesis["P_MW"]
    turbine["rotor_diameter"]  = thesis["rotor_diameter_m"]
    turbine["hub_height"]      = thesis["hub_height_m"]
    turbine["rated_windspeed"] = thesis["rated_wind_speed_m_s"]
    turbine["blade"]["mass"]   = blades_kg / 3 / KG_PER_T
    turbine["nacelle"]["mass"] = nacelle_kg / KG_PER_T
    turbine["tower"]["mass"]   = tower_kg / KG_PER_T
    turbine["blade"]["length"]       = geo["blade_length_m"]
    turbine["blade"]["deck_space"]   = geo["blade_deck_space_m2"]
    turbine["nacelle"]["deck_space"] = geo["nacelle_deck_space_m2"]
    turbine["tower"]["length"]       = geo["tower_length_m"]
    turbine["tower"]["deck_space"]   = geo["tower_deck_space_m2"]
    turbine["tower"]["sections"]     = geo["tower_sections"]
    return turbine


def load_parameters():
    """
    orbit_parameters.yaml split into the ORBIT config and the thesis settings
    (thesis_* blocks, not passed to ORBIT).

    Returns:
        tuple: (orbit_config, {"weather": thesis_weather block})
    """
    config = copy.deepcopy(_load_yaml(PARAMETERS_FILE))
    settings = {"weather": config.pop("thesis_weather", {"include": False})}
    return config, settings


def load_weather(settings):
    """
    Hourly weather (DataFrame: datetime, windspeed_<h>m, waveheight) if
    thesis_weather > include is true, else None (no weather delays).
    """
    weather = settings["weather"]
    if not weather.get("include", False):
        return None
    path = os.path.join(THESIS_DIR, weather["file"])
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Weather file not found: {path} (orbit_parameters.yaml > thesis_weather > file)")
    return pd.read_csv(path, parse_dates=["datetime"])


def build_config(thesis):
    """orbit_parameters.yaml (without thesis settings) + the thesis values (depth, number of turbines, turbine)."""
    config, _ = load_parameters()
    config["site"]["depth"] = thesis["water_depth_m"]
    config["site"]["mean_windspeed"] = thesis["hub_wind"]["mean_speed_m_s"]
    config.setdefault("monopile_design", {}).update({
        "weibull_shape_factor": thesis["hub_wind"]["weibull_k"],
        "air_density":          thesis["hub_wind"]["air_density_kg_m3"],
    })
    config["plant"]["num_turbines"] = thesis["n_turbines"]
    # Dependent phases: YAML lists -> the (phase, fraction) tuples ORBIT expects
    config["install_phases"] = {k: tuple(v) if isinstance(v, list) else v
                                for k, v in config["install_phases"].items()}
    config["turbine"] = build_turbine(thesis)
    return config


# =============================================================================
# 3. Run
# =============================================================================

def run_orbit(config, weather=None):
    """Run ORBIT; weather = load_weather() (None: no weather delays)."""
    project = ProjectManager(config, library_path=THESIS_LIBRARY,
                             weather=None if weather is None else weather.copy())
    project.run()
    return project


# =============================================================================
# 4. Results
# =============================================================================

def _clean(x):
    """numpy -> python types, floats rounded, for a readable YAML."""
    if isinstance(x, dict):
        return {k: _clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (float, np.floating)):
        return round(float(x), 4)
    return x


def turbine_used(config):
    """The turbine ORBIT installed: dimensions (m, m2) and lifted masses (t)."""
    t = config["turbine"]
    return {
        "blade":   {k: t["blade"][k] for k in ("length", "deck_space", "mass")},
        "nacelle": {k: t["nacelle"][k] for k in ("deck_space", "mass")},
        "tower":   {k: t["tower"][k] for k in ("length", "deck_space", "sections", "mass")},
    }


def component_masses(project):
    """
    Component masses, kg per turbine, in the layout of baseline_turbine_15MW.yaml >
    COMPONENTS ({group: {component: kg}}), with the LCA component names.
    Monopile and TP converted from ORBIT's US short tons to metric.
    """
    mp = project.design_results["monopile"]
    tp = project.design_results["transition_piece"]
    return {
        "substructure": {
            "2.1 Monopile":            mp["mass"] * SHORT_TON_TO_T * KG_PER_T,
            "2.2 Transitioning piece": tp["mass"] * SHORT_TON_TO_T * KG_PER_T,
        },
    }


def array_cable_results(project):
    """Array cables of the farm: layout and length / mass per cable type."""
    design = project.phases["ArraySystemDesign"]
    out = project.detailed_outputs
    cables = {}
    for name, length_km in out["array_system_length_by_type"].items():
        cable = design.cables[name]
        cables[name] = {
            "conductor_size_mm2":      cable.conductor_size,
            "rated_voltage_kV":        cable.rated_voltage,
            "linear_density_t_per_km": cable.linear_density,
            "length_km":               length_km,
            "mass_t":                  length_km * cable.linear_density,
        }
    return {
        "num_strings":               out["array_system_num_strings"],
        "num_full_strings":          out["array_system_num_full_strings"],
        "turbines_per_full_string":  out["array_system_num_turbines_full_string"],
        "total_length_km":           out["array_system_total_length"],
        "total_mass_t":              sum(c["mass_t"] for c in cables.values()),
        "cables":                    cables,
    }


def export_cable_results(project, config):
    """Export cables: one cable type, number of cables and length."""
    design = project.phases["ExportSystemDesign"]
    res = project.design_results["export_system"]["cable"]
    out = project.detailed_outputs
    name = config["export_system_design"]["cables"]
    cable = design.cable
    return {
        "cable":                   name,
        "conductor_size_mm2":      cable.conductor_size,
        "rated_voltage_kV":        cable.rated_voltage,
        "cable_power_MW":          res["cable_power"],
        "number":                  res["number"],
        "length_per_cable_km":     res["sections"][0],
        "total_length_km":         out["export_system_total_length"],
        "linear_density_t_per_km": res["linear_density"],
        "total_mass_t":            out["export_system_total_mass"],
    }


def _hours(df):
    """Vessel hours split into transit, mobilization, delay and operating (everything else)."""
    transit = df.loc[df["action"] == "Transit", "duration"].sum()
    mobil   = df.loc[df["action"] == "Mobilize", "duration"].sum()
    delay   = df.loc[df["action"].str.startswith("Delay"), "duration"].sum()
    total   = df["duration"].sum()
    return {
        "total_h":        total,
        "transit_h":      transit,
        "mobilization_h": mobil,
        "delay_h":        delay,
        "operating_h":    total - transit - mobil - delay,
    }


def installation_results(project):
    """
    Vessel hours per installation phase and per vessel, split into
    operating, transit (port <-> site), mobilization and delay. All of them
    belong to the Installation stage (04 config: INSTALLATION_FUEL_TIME).
    """
    df = pd.DataFrame(project.actions)
    phases = {}
    for phase, d_phase in df.groupby("phase", sort=False):
        entry = _hours(d_phase)
        entry["vessels"] = {agent: _hours(d) for agent, d in d_phase.groupby("agent", sort=False)}
        phases[phase] = entry
    return {
        "installation_time_h":    project.installation_time,
        "installation_time_days": project.installation_time / H_PER_DAY,
        "phases":                 phases,
    }


def cost_results(project, config):
    """
    ORBIT CAPEX in USD, whole farm (ORBIT default costs, documented as 2024 USD):
    procurement of the substructure, scour protection, array and export cables
    and offshore substation, and installation per ORBIT phase (vessel day rates
    x days + mobilization). Not exported: turbine (thesis has its own costs),
    onshore substation (not computed here), soft and project costs.
    """
    out = project.detailed_outputs
    capex = project.capex_breakdown
    # Installation cost per phase: ORBIT books it as "<category> Installation"
    installation = {phase: capex[f"{category} Installation"]
                    for phase, category in project._capex_categories.items()
                    if phase in config["install_phases"]}
    installation["total"] = project.installation_capex
    return {
        "substructure": {
            "monopile":         out["total_monopile_cost"],
            "transition_piece": out["total_transition_piece_cost"],
            "total":            capex["Substructure"],
        },
        "scour_protection":    capex["Scour Protection"],
        "array_system":        capex["Array System"],
        "export_system":       capex["Export System"],
        "offshore_substation": capex["Offshore Substation"],
        "installation":        installation,
    }


def collect_results(project, config, thesis, settings):
    """Everything exported to export_from_orbit.yaml."""
    n_orbit = config["plant"]["num_turbines"]
    return _clean({
        # The farm ORBIT was run for (power, id of the upscaled turbine and
        # number of turbines), checked when the results are used
        "GENERAL": {
            "P_MW":                thesis["P_MW"],
            "upscaled_turbine_id": thesis["turbine_id"],
            "n_turbines_orbit":    n_orbit,
            "mean_windspeed_hub_m_s": config["site"]["mean_windspeed"],
            "weather":             (settings["weather"]["file"] if settings["weather"].get("include")
                                    else "none (no weather delays)"),
        },
        "TURBINE":             turbine_used(config),
        "COMPONENTS":          component_masses(project),
        "ARRAY_CABLES":        array_cable_results(project),
        "EXPORT_CABLES":       export_cable_results(project, config),
        "TRANSPORT": {
            "distance_port_to_site_km": config["site"]["distance"],
        },
        "INSTALLATION":        installation_results(project),
        "COSTS_USD":           cost_results(project, config),
    })


HEADER = """# =============================================================================
# export_from_orbit.yaml — AUTO-GENERATED by 08_Waves/thesis/run_orbit.py ({date})
# Do not edit. Re-run: python 08_Waves/thesis/run_orbit.py
# =============================================================================
# One block per turbine size. COMPONENTS in kg per turbine; other masses in t,
# lengths in km, times in h, costs in USD. Cables, installation and costs are for
# the ORBIT farm of n_turbines_orbit turbines. Transit hours (port <-> site) are
# part of Installation. Weather (delays) or none: GENERAL > weather.
# =============================================================================

"""


# Title of each section of export_from_orbit.yaml (written above it)
SECTION_TITLES = {
    "GENERAL":       "GENERAL — turbine and number of turbines ORBIT was run for, weather used",
    "TURBINE":       "TURBINE — dimensions (m, m2) and lifted masses (t) ORBIT installed (turbine_geometry.py)",
    "COMPONENTS":    "COMPONENTS — substructure mass (kg per turbine)",
    "ARRAY_CABLES":  "ARRAY CABLES — layout, length (km) and mass (t) per cable type, whole farm",
    "EXPORT_CABLES": "EXPORT CABLES — number, length (km) and mass (t), whole farm",
    "TRANSPORT":     "TRANSPORT — installation port -> site distance (km)",
    "INSTALLATION":  "INSTALLATION — vessel hours per phase and vessel, whole farm",
    "COSTS_USD":     "COSTS — ORBIT CAPEX (USD, ORBIT defaults = 2024 USD), whole farm",
}
SEPARATOR = "# " + "=" * 73


def power_key(P_MW):
    """Block name of one turbine size in export_from_orbit.yaml, e.g. '15 MW'."""
    return f"{P_MW:g} MW"


def save_layout(project, P_MW):
    """
    ORBIT's array layout of one size (ArraySystemDesign.create_layout_df(): one
    row per substation / turbine with position (km), string, order, cable type
    and cable length (km)) to 03_intermediate_results/orbit_layout_<P>MW.csv.
    """
    path = LAYOUT_FILE.format(P=P_MW)
    project.phases["ArraySystemDesign"].create_layout_df().to_csv(path, index=False)
    return path


def export_results(results_by_power, path=EXPORT_FILE):
    """
    Write export_from_orbit.yaml: one block per turbine size ('15 MW', ...),
    each with one titled section per result.
    """
    big = "# " + "#" * 73
    with open(path, "w", encoding="utf-8") as f:
        f.write(HEADER.format(date=datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        for P, results in results_by_power.items():
            f.write(f"\n\n{big}\n# {power_key(P)} TURBINE\n{big}\n{power_key(P)}:\n")
            for key, block in results.items():
                f.write(f"\n  {SEPARATOR}\n  # {SECTION_TITLES.get(key, key)}\n  {SEPARATOR}\n")
                text = yaml.safe_dump({key: block}, sort_keys=False, allow_unicode=True, width=120)
                f.write("".join("  " + line for line in text.splitlines(keepends=True)))


# =============================================================================
# Run
# =============================================================================

def main():
    inputs = up.load_turbine_inputs()
    turbines = up.load_upscaled_turbines()
    _, settings = load_parameters()
    weather = load_weather(settings)
    print(f"[..] Weather: {settings['weather']['file'] if weather is not None else 'none (no weather delays)'}")
    powers = list(turbines)
    results_by_power = {}
    for P_MW, turbine in turbines.items():
        thesis = load_thesis_inputs(turbine, inputs)
        config = build_config(thesis)
        print(f"[..] Running ORBIT: {config['plant']['num_turbines']} x {P_MW:g} MW, "
              f"D {thesis['rotor_diameter_m']:.1f} m, hub {thesis['hub_height_m']:.1f} m, "
              f"depth {config['site']['depth']} m, wind {config['site']['mean_windspeed']:.2f} m/s at hub")
        project = run_orbit(config, weather)
        results = collect_results(project, config, thesis, settings)
        results_by_power[P_MW] = results
        save_layout(project, P_MW)

        s, a, e = results["COMPONENTS"]["substructure"], results["ARRAY_CABLES"], results["EXPORT_CABLES"]
        print(f"     Monopile {s['2.1 Monopile'] / KG_PER_T:,.0f} t, "
              f"TP {s['2.2 Transitioning piece'] / KG_PER_T:,.0f} t per turbine")
        print(f"     Array cables {a['total_length_km']:,.1f} km ({a['total_mass_t']:,.0f} t), "
              f"export {e['number']} x {e['length_per_cable_km']:,.1f} km ({e['total_mass_t']:,.0f} t)")
        print(f"     Installation time {results['INSTALLATION']['installation_time_days']:,.0f} days")

    export_results(results_by_power)
    print(f"[OK] Exported {', '.join(power_key(P) for P in powers)} to {os.path.relpath(EXPORT_FILE, ROOT)}")


if __name__ == "__main__":
    main()
