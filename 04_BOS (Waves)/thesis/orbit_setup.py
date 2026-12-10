# =============================================================================
# orbit_setup.py — ORBIT part of the WAVES run (used by run_waves.py, not run on its own)
# =============================================================================
# 1. Thesis inputs ORBIT needs: upscaled turbine (03_intermediate_results/upscaled_turbines.yaml),
#    farm and site (01_inputs/other_inputs.yaml)
# 2. ORBIT config: thesis/orbit_parameters.yaml + thesis values (water depth, number of
#    turbines, turbine with dimensions scaled in thesis/turbine_geometry.py)
# 3. run_design(): ORBIT design phases only, before WAVES (array layout for WOMBAT)
#    schedule_installation(): installation dates counted back from the start of operation
#    (ORBIT with weather delays, run until the installation ends before operation starts)
# 4. Results of the ORBIT run inside WAVES -> 03_intermediate_results/export_from_orbit.yaml,
#    array layout per size -> 03_intermediate_results/orbit_layout_<P>MW.csv
#
# The ORBIT code (04_BOS (Waves)/ORBIT/) is not modified: every thesis-specific step
# (unit conversion, grouping of the installation hours, ...) is done here.
# ORBIT installed: pip install -e "04_BOS (Waves)/ORBIT"
# =============================================================================

import sys
sys.dont_write_bytecode = True   # no __pycache__ files inside the original ORBIT folder

import contextlib
import copy
import datetime
import io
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

THESIS_DIR = os.path.dirname(os.path.abspath(__file__))          # 04_BOS (Waves)/thesis
TOOLS_DIR  = os.path.dirname(THESIS_DIR)                          # 04_BOS (Waves) (WAVES, ORBIT, WOMBAT)
ROOT       = os.path.dirname(TOOLS_DIR)                           # thesis-model

PARAMETERS_FILE   = os.path.join(THESIS_DIR, "orbit_parameters.yaml")
THESIS_LIBRARY    = os.path.join(THESIS_DIR, "orbit_library")   # thesis ORBIT files (ORBIT falls back to its own library)
EXPORT_FILE       = os.path.join(ROOT, "03_intermediate_results", "export_from_orbit.yaml")
# Turbine-by-turbine array layout per size (read by wombat_setup.py)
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
# ORBIT weather columns (the same as run_waves.py passes to WAVES: orbit_weather_cols)
ORBIT_WEATHER_COLUMNS = ["windspeed_100m", "windspeed_10m", "waveheight"]
ORBIT_DATE_FORMAT = "%m/%d/%Y"          # ORBIT install_phases start dates
MAX_SCHEDULE_RUNS = 20


# =============================================================================
# 1. Thesis inputs
# =============================================================================

def _load_yaml(path):
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def hub_wind(hub_height_m):
    """
    Mean wind speed, Weibull k and air density at hub height, from
    01_inputs/other_inputs.yaml > SITE (wind resource of the weather, operation years).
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
        # Wind at hub height from the SITE wind resource (weather files, operation years)
        "hub_wind":             hub_wind(size["hub_height_m"]),
        # Whole turbines, as in the main model: round(farm_capacity_MW / P)
        "n_turbines":           up.n_turbines(size["rated_power_MW"], inputs),
        "component_masses_kg":  up.component_masses_flat(turbine),
        # Id of the upscaled turbine, stored with the results (consistency check)
        "turbine_id":           up.turbine_fingerprint(turbine),
        "weather_file":         ", ".join(inputs["SITE"]["weather_files"].values()),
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

def run_design(config):
    """
    ORBIT design phases only (no installation, no weather), run before WAVES:
    the array layout (save_layout) and export cable that WOMBAT needs.
    The full ORBIT run (design + installation) happens inside WAVES.
    """
    project = ProjectManager(copy.deepcopy(config), library_path=THESIS_LIBRARY)
    for phase in config["design_phases"]:
        project.run_design_phase(phase)
    return project


def schedule_installation(config, weather, operation_start_year):
    """
    Installation dates counted back from the start of operation (1 January of
    operation_start_year, 01_inputs/capacity_factor/inputs.py > project_period), with
    ORBIT's weather delays. The dated phases of orbit_parameters.yaml > install_phases keep
    their order and the gaps between them (PLACEHOLDER schedule) and are moved so that the
    whole installation ends before operation starts. The weather delays depend on the
    dates, so ORBIT is run again (moved earlier by the overrun, to the day) until it fits.

    Args:
        config (dict): ORBIT config (build_config)
        weather (DataFrame): hourly weather (datetime + ORBIT_WEATHER_COLUMNS)
        operation_start_year (int)

    Returns:
        dict: install_phases with the moved dates (for the ORBIT config)
    """
    phases = config["install_phases"]
    dated = {k: datetime.datetime.strptime(v, ORBIT_DATE_FORMAT) for k, v in phases.items() if isinstance(v, str)}
    first = min(dated.values())
    offsets = {k: d - first for k, d in dated.items()}
    operation_start = pd.Timestamp(operation_start_year, 1, 1)
    w = weather[["datetime", *ORBIT_WEATHER_COLUMNS]]

    def run(start):
        install = {**phases, **{k: (start + o).strftime(ORBIT_DATE_FORMAT) for k, o in offsets.items()}}
        if start < w["datetime"].iloc[0]:
            raise ValueError(
                f"Not enough weather data before operation ({operation_start_year}) for the installation: "
                f"it would have to start on {start:%Y-%m-%d}, before the weather file starts "
                f"({w['datetime'].iloc[0]:%Y-%m-%d}). Use a longer weather file or a shorter lifetime.")
        with contextlib.redirect_stdout(io.StringIO()):
            project = ProjectManager({**copy.deepcopy(config), "install_phases": install},
                                     library_path=THESIS_LIBRARY, weather=w)
            project.run()
        return install, max(pd.Timestamp(d["end"]) for d in project.phase_dates.values())

    # First run from the start of operation: only to know how long the installation takes
    start = operation_start
    install, end = run(start)
    for _ in range(MAX_SCHEDULE_RUNS):
        start = (start - (end - operation_start)).floor("D")
        install, end = run(start)
        if end <= operation_start:
            return install
    raise RuntimeError(f"No installation start found that ends before {operation_start:%Y-%m-%d} "
                       f"in {MAX_SCHEDULE_RUNS} ORBIT runs")


def design_for_wombat(project, config):
    """Export cable length (km) and port distance (km) from run_design(), for wombat_setup.build_library."""
    return {"export_length_km": float(project.design_results["export_system"]["cable"]["sections"][0]),
            "port_km":          float(config["site"]["distance"])}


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
    Monopile and TP converted from ORBIT's US short tons to metric. Scour protection:
    rock around each monopile (ScourProtectionDesign: DNV OS-J101 scour radius x
    scour_protection_depth x rock density 2,600 kg/m3), already in metric tonnes.

    LIMITATION (O2, accepted 2026-12-10): the transition piece (TP) is ORBIT's simplified
    design (MonopileDesign.design_transition_piece, Arany 2016), not a load-based design:
    a plain steel tube, diameter just above the monopile, wall thickness = monopile wall
    thickness, length fixed at 25 m (same at every turbine size and water depth). Its
    mass is that tube's steel only; secondary steel (platform, boat landing, ladders,
    J-tubes) is not counted separately, so the LCA sees plain steel. Its cost is that mass
    x one default price (ORBIT common_costs.yaml: tp_steel_cost 9,926 USD/short ton,
    ~10,940 USD/t, ~2.7x the monopile price), which covers the extra fabrication and
    equipment. Result: TP 438 t (15 MW) / 597 t (22 MW) per turbine, ~1/3 of the
    monopile mass but almost the same cost (~9 % of farm CAPEX). To state in the thesis.
    """
    mp = project.design_results["monopile"]
    tp = project.design_results["transition_piece"]
    return {
        "substructure": {
            "2.1 Monopile":            mp["mass"] * SHORT_TON_TO_T * KG_PER_T,
            "2.2 Transitioning piece": tp["mass"] * SHORT_TON_TO_T * KG_PER_T,
            "2.3 Scour protection":    project.design_results["scour_protection"]["tonnes_per_substructure"] * KG_PER_T,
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
    belong to the Installation stage (05_environmental config: INSTALLATION_FUEL_TIME).
    """
    df = pd.DataFrame(project.actions)
    phases = {}
    for phase, d_phase in df.groupby("phase", sort=False):
        entry = _hours(d_phase)
        entry["vessels"] = {agent: _hours(d) for agent, d in d_phase.groupby("agent", sort=False)}
        phases[phase] = entry
    dates = project.phase_dates
    return {
        # Calendar dates (weather file): first start and last end of all phases, and per phase
        "start":                  min(pd.Timestamp(d["start"]) for d in dates.values()).strftime("%Y-%m-%d %H:%M"),
        "end":                    max(pd.Timestamp(d["end"]) for d in dates.values()).strftime("%Y-%m-%d %H:%M"),
        "phase_dates":            {k: {"start": pd.Timestamp(d["start"]).strftime("%Y-%m-%d %H:%M"),
                                       "end": pd.Timestamp(d["end"]).strftime("%Y-%m-%d %H:%M")}
                                   for k, d in dates.items()},
        # Sum of the phase durations (phases overlap, so longer than end - start)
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
            "weibull_k":           config["monopile_design"]["weibull_shape_factor"],
            "weather":             (thesis["weather_file"] if settings["weather"].get("include")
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
# export_from_orbit.yaml — AUTO-GENERATED by 04_BOS (Waves)/thesis/run_waves.py ({date})
# Do not edit. Re-run: python "04_BOS (Waves)/thesis/run_waves.py" (ORBIT run inside WAVES)
# =============================================================================
# One block per turbine size. COMPONENTS in kg per turbine; other masses in t,
# lengths in km, times in h, costs in USD. Cables, installation and costs are for
# the ORBIT farm of n_turbines_orbit turbines. Transit hours (port <-> site) are
# part of Installation. Weather (delays) or none: GENERAL > weather.
# NOT IN THE MODEL'S CAPEX (decision 2026-12-09): ORBIT's soft and project costs.
#   The thesis CAPEX (06_economic/costs.py) = turbines + balance of plant + installation.
#   ORBIT's total CAPEX also adds (ORBIT defaults, ProjectManager > project_parameters):
#   - project costs, fixed: site auction 105 M + site assessment 200 M + construction
#     plan 25 M + installation plan 25 M = 355 M USD, whatever the farm size;
#   - soft costs: construction insurance 2.07 % and commissioning 1.15 % of (turbine +
#     BoP + project), procurement contingency 5.75 %, installation contingency 34.5 %
#     and decommissioning 20 % of installation, construction financing (interest
#     during construction).
#   Rough size: ~600-700 M EUR (~ +25-30 % CAPEX, ~ +10-12 EUR/MWh LCOE) without financing;
#   nearly the same for 15 and 22 MW. ORBIT would use its default turbine cost (1,300 $/kW)
#   unless ours is passed. To state in the thesis: CAPEX excludes development, soft and
#   financing costs.
# =============================================================================

"""


# Title of each section of export_from_orbit.yaml (written above it)
SECTION_TITLES = {
    "GENERAL":       "GENERAL — turbine and number of turbines ORBIT was run for, weather used",
    "TURBINE":       "TURBINE — dimensions (m, m2) and lifted masses (t) ORBIT installed (turbine_geometry.py)",
    "COMPONENTS":    "COMPONENTS — substructure steel and scour protection rock (kg per turbine)",
    "ARRAY_CABLES":  "ARRAY CABLES — layout, length (km) and mass (t) per cable type, whole farm",
    "EXPORT_CABLES": "EXPORT CABLES — number, length (km) and mass (t), whole farm",
    "TRANSPORT":     "TRANSPORT — installation port -> site distance (km)",
    "INSTALLATION":  "INSTALLATION — dates (counted back from the start of operation), vessel hours per phase and vessel, whole farm",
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
    LIMITATION (O6, accepted 2026-12-09, no effect on the results): ORBIT's grid layout
    writes the substation row at (0, 0), while the turbine positions start one turbine
    spacing away along each string, so the distance substation -> first turbine read from
    the coordinates does not match ORBIT's cable length for that section. ORBIT designs the
    array cables from the spacing (cable lengths), not from these coordinates, and the
    coordinates of this file are not used for distances: WOMBAT takes the cable lengths
    (layout_coords: distance) and FLORIS only the turbine positions (spacing correct). The
    substation position only matters for a plot of the layout.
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


def print_summary(results, P_MW):
    """Short summary of the ORBIT results of one size (printed by run_waves.py)."""
    s, a, e = results["COMPONENTS"]["substructure"], results["ARRAY_CABLES"], results["EXPORT_CABLES"]
    print(f"     ORBIT: monopile {s['2.1 Monopile'] / KG_PER_T:,.0f} t, TP {s['2.2 Transitioning piece'] / KG_PER_T:,.0f} t "
          f"per turbine; array cables {a['total_length_km']:,.1f} km, export {e['number']} x "
          f"{e['length_per_cable_km']:,.1f} km; installation {results['INSTALLATION']['installation_time_days']:,.0f} days")
