# =============================================================================
# orbit_setup.py — ORBIT part of the WAVES run (used by run_waves.py, not run on its own)
# =============================================================================
# 1. Thesis inputs ORBIT needs: upscaled turbine (03_intermediate_results/upscaled_turbines.yaml),
#    farm and site (01_inputs/other_inputs.yaml)
# 2. ORBIT config: thesis/orbit_parameters.yaml + thesis values (water depth, number of
#    turbines, turbine with dimensions scaled in thesis/turbine_geometry.py)
# 3. run_design(): ORBIT design phases only, before WAVES (array layout for WOMBAT)
#    schedule_installation(): installation dates in the representative year (CHANGED 2026-12-22;
#    was counted back from the start of operation)
#    (ORBIT with weather delays, run until the installation ends before operation starts)
# 4. Results of the ORBIT run inside WAVES -> 03_intermediate_results/export_from_orbit.yaml,
#    array layout per size -> 03_intermediate_results/orbit_layout_<P>MW.csv
#
# The ORBIT code (04_BOS (Waves)/ORBIT/) is not modified: every thesis-specific step
# (unit conversion, grouping of the installation hours, ...) is done here.
# ADDED 2026-12-14 (vessel update): vessel per turbine size (orbit_parameters.yaml >
# thesis_vessels_by_size, files in thesis/orbit_library/vessels/: brave_tern, wind_ally), vessel
# files read here (load_vessel) and passed to ORBIT as their contents, and vessel_checks (warning
# when a vessel cannot do its jobs in theory) -> export_from_orbit.yaml > VESSELS.
# CHANGED 2026-12-15 (user decision, ~740 MW farm): export cables and offshore substation from ORBIT's
# ElectricalDesign (was ExportSystemDesign + OffshoreSubstationDesign); it also gives the onshore
# substation cost. Offshore substation masses -> export_from_orbit.yaml > OFFSHORE_SUBSTATION (LCA).
# CHANGED 2026-12-21 (E1, user): ThesisElectricalDesign = ORBIT's ElectricalDesign with a fixed number
# of export cables (orbit_parameters.yaml > export_system_design > num_cables); thesis cable files
# (thesis/orbit_library/cables/) read here (load_cable) and passed to ORBIT as their contents.
# ORBIT installed: pip install -e "04_BOS (Waves)/ORBIT"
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
from ORBIT.phases.design import ElectricalDesign, CustomArraySystemDesign

from turbine_geometry import load_base_turbine, scaled_geometry
import layout_setup as ls


# =============================================================================
# Paths and settings
# =============================================================================

THESIS_DIR = os.path.dirname(os.path.abspath(__file__))          # 04_BOS (Waves)/thesis
TOOLS_DIR  = os.path.dirname(THESIS_DIR)                          # 04_BOS (Waves) (WAVES, ORBIT, WOMBAT)
ROOT       = os.path.dirname(TOOLS_DIR)                           # thesis-model

PARAMETERS_FILE   = os.path.join(THESIS_DIR, "orbit_parameters.yaml")
THESIS_LIBRARY    = os.path.join(THESIS_DIR, "orbit_library")   # thesis ORBIT files (ORBIT falls back to its own library)
ORBIT_LIBRARY     = os.path.join(TOOLS_DIR, "ORBIT", "library")  # original ORBIT library (read only)
EXPORT_FILE       = os.path.join(ROOT, "03_intermediate_results", "export_from_orbit.yaml")
# Turbine-by-turbine array layout per size (read by wombat_setup.py)
LAYOUT_FILE       = os.path.join(ROOT, "03_intermediate_results", "orbit_layout_{P:g}MW.csv")
# ORBIT array design phases: grid (ORBIT layout) or custom (thesis layout, ADDED 2026-12-25, L1)
GRID_ARRAY_DESIGN   = "ArraySystemDesign"
CUSTOM_ARRAY_DESIGN = "CustomArraySystemDesign"

# Thesis upscaling (02_upscaling): reads the saved upscaled turbines and the inputs
sys.path.insert(0, ROOT)
up = importlib.import_module("02_upscaling")
UNIT_COSTS_FILE = os.path.join(ROOT, "06_economic", "unit_costs.yaml")   # ADDED 2026-12-25 (L1): USD -> EUR factor

# ORBIT is run for every turbine of 03_intermediate_results/upscaled_turbines.yaml
# (the baseline and the upscaled turbines), so the upscaling must run first

# ORBIT MonopileDesign divides kg by 907.185 (US short tons) but labels it "t"
SHORT_TON_TO_T = 0.90718474
KG_PER_T = 1000.0
H_PER_DAY = 24.0
# ORBIT weather columns (the same as run_waves.py passes to WAVES: orbit_weather_cols)
ORBIT_WEATHER_COLUMNS = ["windspeed_100m", "windspeed_10m", "waveheight"]
ORBIT_DATE_FORMAT = "%m/%d/%Y"          # ORBIT install_phases start dates

# ADDED 2026-12-14 (vessel update). ORBIT vessels of the thesis installation, by ORBIT agent
# name (vessel type, as in export_from_orbit.yaml > INSTALLATION; 'Feeder 0' -> 'Feeder'):
# key = name in orbit_parameters.yaml > thesis_vessels_by_size, path = place in the ORBIT config,
# phases = ORBIT installation phases the vessel works in.
VESSEL_ROLES = {
    "WTIV":                             {"key": "wtiv", "path": ("wtiv",),
                                         "phases": ("MonopileInstallation", "TurbineInstallation")},
    "Heavy Lift Vessel":                {"key": "oss_install_vessel", "path": ("oss_install_vessel",),
                                         "phases": ("OffshoreSubstationInstallation",)},
    "Feeder":                           {"key": "feeder", "path": ("OffshoreSubstationInstallation", "feeder"),
                                         "phases": ("OffshoreSubstationInstallation",)},
    "Array Cable Installation Vessel":  {"key": "array_cable_install_vessel", "path": ("array_cable_install_vessel",),
                                         "phases": ("ArrayCableInstallation",)},
    "Export Cable Installation Vessel": {"key": "export_cable_install_vessel", "path": ("export_cable_install_vessel",),
                                         "phases": ("ExportCableInstallation",)},
    "Export Cable Burial Vessel":       {"key": "export_cable_bury_vessel", "path": ("export_cable_bury_vessel",),
                                         "phases": ("ExportCableInstallation",)},
    "SPI Vessel":                       {"key": "spi_vessel", "path": ("spi_vessel",),
                                         "phases": ("ScourProtectionInstallation",)},
}
# ORBIT jacks the legs down to the water depth + this air gap (core/logic/vessel_logic.py >
# jackdown_if_required: extension = site_depth + 10)
ORBIT_JACKING_AIR_GAP_M = 10.0


# =============================================================================
# 1. Thesis inputs
# =============================================================================

def _load_yaml(path):
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def hub_wind(hub_height_m):
    """
    Mean wind speed, Weibull scale C and shape k and air density at hub height, from
    01_inputs/other_inputs.yaml > SITE (wind resource of the weather, operation years).
    ADDED 2026-12-15 (O1): Weibull scale C (C = mean / Gamma(1 + 1/k), wind_resource.weibull_scale).
    """
    cfp = up.upscaling.capacity_factor_package()
    site = cfp.load_site()
    wind = cfp.hub_height_wind(site, hub_height_m)
    return {"mean_speed_m_s": wind["mean_speed"], "weibull_c_m_s": wind["C"], "weibull_k": wind["k"],
            "air_density_kg_m3": site.air_density}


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

def build_turbine(thesis, blade_stack_height=1):
    """
    ORBIT turbine: the 15MW_generic file with the thesis rotor diameter, hub
    height, rated wind speed, rating and masses, and its dimensions (blade
    length, deck spaces, tower length and sections) scaled to the rotor
    diameter (turbine_geometry.py).
    Masses for installation: blade = blades / 3, tower = tower,
    nacelle = every other component (hub included, lifted with the nacelle).
    ADDED 2026-12-14: blade deck space = footprint / blade_stack_height (blades stacked in
    racks, orbit_parameters.yaml > thesis_blade_stack_height; 1 = flat, ORBIT as delivered).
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
    turbine["blade"]["deck_space"]   = geo["blade_deck_space_m2"] / blade_stack_height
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
        tuple: (orbit_config, {"weather": thesis_weather block,
                               "vessels_by_size": thesis_vessels_by_size block,
                               "blade_stack_height": thesis_blade_stack_height,
                               "layout": thesis_layout block,
                               "line_frequency_Hz": thesis_line_frequency_Hz})
    """
    config = copy.deepcopy(_load_yaml(PARAMETERS_FILE))
    settings = {"weather":         config.pop("thesis_weather", {"include": False}),
                "vessels_by_size": config.pop("thesis_vessels_by_size", None) or {},
                # ADDED 2026-12-14: blades stacked on the WTIV deck (1 = flat, ORBIT as delivered)
                "blade_stack_height": int(config.pop("thesis_blade_stack_height", 1) or 1),
                # ADDED 2026-12-25 (L1): thesis farm layout (layout_setup.py); method orbit = ORBIT grid
                "layout": config.pop("thesis_layout", None) or {"method": "orbit"},
                # ADDED 2026-12-29 (L1 item 17): grid frequency of the thesis cables (empty = ORBIT's 60 Hz)
                "line_frequency_Hz": config.pop("thesis_line_frequency_Hz", None)}
    if settings["blade_stack_height"] < 1:
        raise ValueError("orbit_parameters.yaml > thesis_blade_stack_height must be 1 or more")
    return config, settings


def _get_path(config, path):
    for key in path[:-1]:
        config = config.get(key, {})
    return config.get(path[-1])


def _set_path(config, path, value):
    for key in path[:-1]:
        config = config.setdefault(key, {})
    config[path[-1]] = value


def vessel_files(P_MW):
    """
    ADDED 2026-12-14. Vessel file name per ORBIT vessel (VESSEL_ROLES) for one turbine size:
    orbit_parameters.yaml > thesis_vessels_by_size for that size, else the ORBIT keys of the file.

    Returns:
        dict: {agent: file name without .yaml}
    """
    config, settings = load_parameters()
    by_size = {float(k): v or {} for k, v in settings["vessels_by_size"].items()}
    overrides = by_size.get(float(P_MW), {})
    known = {r["key"] for r in VESSEL_ROLES.values()}
    unknown = sorted(set(overrides) - known)
    if unknown:
        raise ValueError(f"orbit_parameters.yaml > thesis_vessels_by_size > {P_MW:g}: unknown vessel key(s) "
                         f"{unknown}; use {sorted(known)}")
    return {agent: overrides.get(r["key"], _get_path(config, r["path"])) for agent, r in VESSEL_ROLES.items()}


def load_cable(name):
    """
    ADDED 2026-12-21 (E1). ORBIT cable file `name`: 04_BOS (Waves)/thesis/orbit_library/cables/ first,
    then the ORBIT library (read only); read here for the same reason as load_vessel.
    """
    for folder in (THESIS_LIBRARY, ORBIT_LIBRARY):
        path = os.path.join(folder, "cables", f"{name}.yaml")
        if os.path.isfile(path):
            return _load_yaml(path)
    raise FileNotFoundError(f"Cable file '{name}.yaml' not found in {THESIS_LIBRARY}/cables or {ORBIT_LIBRARY}/cables")


def set_line_frequency(specs, settings):
    """
    ADDED 2026-12-29 (user decision, L1 item 17): the grid frequency (orbit_parameters.yaml >
    thesis_line_frequency_Hz, 50 Hz in Europe) added to a cable's specs before they go to ORBIT,
    which otherwise uses 60 Hz (Cable.line_frequency). Empty setting = ORBIT's default kept.
    """
    if settings.get("line_frequency_Hz") is not None:
        specs["line_frequency"] = float(settings["line_frequency_Hz"])
    return specs


class ThesisElectricalDesign(ElectricalDesign):
    """
    ADDED 2026-12-21 (E1, user decision): ORBIT's ElectricalDesign, unchanged except the number of
    export cables. ORBIT computes it as ceil(plant capacity / power of one cable) (+ redundant
    cables); here it is export_system_design > num_cables when given (the real case), otherwise
    ORBIT's rule. Everything that follows (cable mass and length, substation transformers,
    switchgear, compensation, onshore costs, installation) is ORBIT's own code for that number.
    Registered with ORBIT's ProjectManager.register_design_phase (the ORBIT code is not changed).
    """

    def compute_number_cables(self):
        fixed = self._design.get("num_cables")
        if fixed is None:
            return super().compute_number_cables()
        self.num_cables = int(fixed)


ELECTRICAL_DESIGN = ThesisElectricalDesign.__name__   # name of the phase in orbit_parameters.yaml > design_phases
if ELECTRICAL_DESIGN not in [c.__name__ for c in ProjectManager._design_phases]:   # once per Python session
    ProjectManager.register_design_phase(ThesisElectricalDesign)


class ThesisCustomArraySystemDesign(CustomArraySystemDesign):
    """
    ADDED 2026-12-29 (user decision, L1 item 8): ORBIT's CustomArraySystemDesign, unchanged except the
    power factor of the array cables. ORBIT calculates it per cable from R, L, C (Cable.calc_power_factor)
    and from it the cable power in MW, which sets how many turbines a cable carries. Here every array
    cable gets the fixed array_system_design > thesis_power_factor (orbit_parameters.yaml > thesis_layout
    > array_cables > power_factor, 1 as Mehta et al. 2024) and ORBIT's own calc_cable_power is rerun,
    so ORBIT and the thesis rule (layout_setup.required_cable) use the same value. Reason and source:
    orbit_parameters.yaml, power_factor. Without thesis_power_factor ORBIT's own value is kept.
    The class keeps ORBIT's name, because WAVES looks the array phase up by that name
    (WAVES/waves/project.py); it replaces ORBIT's class in ProjectManager._design_phases (below), as
    register_design_phase refuses a second phase with the same name. ORBIT's code is not changed.
    """

    def _compute_maximum_turbines_per_cable(self):
        power_factor = self._design.get("thesis_power_factor")
        if power_factor is not None:
            for cable in self.cables.values():
                cable.power_factor = float(power_factor)
                cable.calc_cable_power()          # ORBIT: sqrt(3) x rated_voltage x current_capacity x pf / 1000
        super()._compute_maximum_turbines_per_cable()


ThesisCustomArraySystemDesign.__name__ = ThesisCustomArraySystemDesign.__qualname__ = CUSTOM_ARRAY_DESIGN
ProjectManager._design_phases = tuple(ThesisCustomArraySystemDesign if c is CustomArraySystemDesign else c
                                      for c in ProjectManager._design_phases)


def load_vessel(name):
    """
    ADDED 2026-12-14. ORBIT vessel file `name`: 04_BOS (Waves)/thesis/orbit_library/vessels/ first,
    then the ORBIT library (read only). Read here because inside WAVES ORBIT only searches the
    WAVES library (generated/waves/<P>MW) and its own one, never thesis/orbit_library.
    """
    for folder in (THESIS_LIBRARY, ORBIT_LIBRARY):
        path = os.path.join(folder, "vessels", f"{name}.yaml")
        if os.path.isfile(path):
            return _load_yaml(path)
    raise FileNotFoundError(f"Vessel file '{name}.yaml' not found in {THESIS_LIBRARY}/vessels or {ORBIT_LIBRARY}/vessels")


def thesis_array_cables(config, settings, layout, layout_info):
    """
    ADDED 2026-12-25 (L1, part 2): ORBIT's custom layout (CustomArraySystemDesign) with the thesis
    layout and its strings (layout_setup.py) and the thesis array cables (thesis_layout >
    array_cables > cables, passed as their contents). ORBIT computes each section length (distance
    + 2 x water depth, no touchdown up to 60 m depth) and picks each section's cable (the smallest
    that carries the turbines behind it). Cost per km: Lundberg (2003), 2003 prices x
    lundberg_cost > eur_2003_to_eur_2025 (CHANGED 2026-12-27, L1 item 11; was C2 option b, 2003
    value kept; while the factor is empty the 2003 value is used and a warning printed). ORBIT costs
    are taken as 2024 USD and 06_economic multiplies them by usd_2024_to_eur_2025, so the cost passed
    to ORBIT is the EUR 2025 value / usd_2024_to_eur_2025: the EUR cost in the results is EUR 2025.
    The grid settings are replaced: ORBIT gets turbine_distance = the thesis spacing (km; used by its
    cable code and by the scour protection vessel transit) and turbine_spacing = the same spacing in
    rotor diameters (ScourProtectionInstallation requires the key, although turbine_distance overrides
    it); row_spacing and substation_distance (grid / ring only) are removed.
    """
    ac = settings["layout"]["array_cables"]
    usd_to_eur = float(_load_yaml(UNIT_COSTS_FILE)["usd_2024_to_eur_2025"])
    to_2025 = ac["lundberg_cost"].get("eur_2003_to_eur_2025")
    if to_2025 is None:                     # empty (TO FILL): 2003 value kept, run_waves.py prints the warning
        to_2025 = 1.0
    cables = {}
    for name in ac["cables"]:
        specs = set_line_frequency(load_cable(name), settings)   # ADDED 2026-12-29: 50 Hz (L1 item 17)
        specs["cost_per_km"] = (ls.lundberg_cost_per_km(specs["current_capacity"], ac["lundberg_cost"])
                                * float(to_2025) / usd_to_eur)
        cables[name] = specs
    location = layout.drop(columns=["cable_type", "euclidean_distance"])     # ORBIT's columns only
    location["cable_length"] = location["cable_length"].replace("", 0.0)    # 0 = ORBIT computes it
    location["bury_speed"] = [""] + [0.0] * (len(location) - 1)
    config["array_system_design"] = {"cables": cables, "location_data": location, "distance": True,
                                     # ADDED 2026-12-29 (L1 item 8): fixed power factor, see ThesisCustomArraySystemDesign
                                     "thesis_power_factor": ac["power_factor"]}
    config["design_phases"] = [CUSTOM_ARRAY_DESIGN if p == GRID_ARRAY_DESIGN else p for p in config["design_phases"]]
    plant = config["plant"]
    for key in ("row_spacing", "substation_distance"):
        plant.pop(key, None)
    plant["layout"] = "custom"
    plant["turbine_distance"] = layout_info["spacing_km"]
    plant["turbine_spacing"] = layout_info["spacing_D"]


def build_config(thesis, layout=None, layout_info=None):
    """
    orbit_parameters.yaml (without thesis settings) + the thesis values (depth, number of turbines,
    turbine) + the vessels of this size (vessel_files), passed to ORBIT as their file contents.
    layout, layout_info: ADDED 2026-12-25 (L1): thesis layout (layout_setup.build); with
    thesis_layout > array_cables > method: thesis, ORBIT's custom layout and the thesis cables
    (thesis_array_cables); otherwise ORBIT's grid (the array cables of array_system_design).
    """
    config, settings = load_parameters()
    if ls.cables_thesis(settings["layout"]):
        if layout is None:
            raise ValueError("thesis_layout > array_cables > method: thesis but no thesis layout was passed")
        thesis_array_cables(config, settings, layout, layout_info)
    for agent, name in vessel_files(thesis["P_MW"]).items():
        _set_path(config, VESSEL_ROLES[agent]["path"], load_vessel(name))
    # ADDED 2026-12-21 (E1): export cable file passed as its contents ({name: specs}, as ORBIT accepts)
    export = config["export_system_design"]
    if isinstance(export["cables"], str):
        # CHANGED 2026-12-29 (L1 item 17): with the grid frequency (50 Hz), see set_line_frequency
        export["cables"] = {export["cables"]: set_line_frequency(load_cable(export["cables"]), settings)}
    config["site"]["depth"] = thesis["water_depth_m"]
    config["site"]["mean_windspeed"] = thesis["hub_wind"]["mean_speed_m_s"]
    # FIXED 2026-12-15 (O1): the Weibull scale is passed too. Without it ORBIT's MonopileDesign
    # (calculate_50year_extreme_ws) uses the mean wind speed as the scale, ~13 % too low for
    # k = 2.19, so the 50-year extreme wind (and the monopile) came out too small.
    config.setdefault("monopile_design", {}).update({
        "weibull_scale_factor": thesis["hub_wind"]["weibull_c_m_s"],
        "weibull_shape_factor": thesis["hub_wind"]["weibull_k"],
        "air_density":          thesis["hub_wind"]["air_density_kg_m3"],
    })
    config["plant"]["num_turbines"] = thesis["n_turbines"]
    # Dependent phases: YAML lists -> the (phase, fraction) tuples ORBIT expects
    config["install_phases"] = {k: tuple(v) if isinstance(v, list) else v
                                for k, v in config["install_phases"].items()}
    config["turbine"] = build_turbine(thesis, settings["blade_stack_height"])
    # ADDED 2026-12-15: ElectricalDesign needs the plant capacity (MW) = whole turbines x rated power
    # (the same product ORBIT's ProjectManager checks, so no mismatch)
    config["plant"]["capacity"] = thesis["n_turbines"] * config["turbine"]["turbine_rating"]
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


def schedule_installation(config, weather_settings, weather):
    """
    CHANGED 2026-12-22 (user decision): installation dates in the representative year
    (orbit_parameters.yaml > thesis_weather > installation_year, installation_start). The first dated
    phase of install_phases starts on that day; the other dated phases keep their gaps (PLACEHOLDER
    schedule). ORBIT then runs with the weather from those dates on (weather delays), into the next
    year if needed. Was (until 2026-12-22): dates counted back from the start of operation so that the
    installation ended before it (several ORBIT runs).

    Args:
        config (dict): ORBIT config (build_config)
        weather_settings (dict): load_parameters()[1]["weather"]
        weather (DataFrame): hourly weather (datetime column)

    Returns:
        dict: install_phases with the moved dates (for the ORBIT config)
    """
    phases = config["install_phases"]
    year = int(weather_settings["installation_year"])
    month, day = (int(x) for x in str(weather_settings["installation_start"]).split("-"))
    start = pd.Timestamp(year, month, day)
    first_w, last_w = weather["datetime"].iloc[0], weather["datetime"].iloc[-1]
    if not first_w <= start <= last_w:
        raise ValueError(f"orbit_parameters.yaml > thesis_weather: installation start {start:%Y-%m-%d} is outside "
                         f"the weather file ({first_w:%Y-%m-%d} to {last_w:%Y-%m-%d})")
    dated = {k: datetime.datetime.strptime(v, ORBIT_DATE_FORMAT) for k, v in phases.items() if isinstance(v, str)}
    first = min(dated.values())
    return {**phases, **{k: (start + (d - first)).strftime(ORBIT_DATE_FORMAT) for k, d in dated.items()}}


def design_for_wombat(project, config):
    """
    Export cable length (km) and port distance (km) from run_design(), and (ADDED 2026-12-14) the
    WTIV of this size (file name and specs: the WOMBAT heavy lift vessel is matched to it),
    for wombat_setup.build_library.
    """
    return {"export_length_km": float(project.design_results["export_system"]["cable"]["sections"][0]),
            "port_km":          float(config["site"]["distance"]),
            "wtiv": {"file":  vessel_files(config["turbine"]["turbine_rating"])["WTIV"],
                     "specs": copy.deepcopy(config["wtiv"])}}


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
    """
    The turbine ORBIT installed: dimensions (m, m2) and lifted masses (t). Blade deck_space = what
    ORBIT used per blade (footprint / stack height, ADDED 2026-12-14: stack_height and footprint).
    """
    t = config["turbine"]
    stack = load_parameters()[1]["blade_stack_height"]
    return {
        "blade":   {**{k: t["blade"][k] for k in ("length", "deck_space", "mass")},
                    "stack_height": stack, "footprint_m2": t["blade"]["deck_space"] * stack},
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


def array_design(project):
    """ADDED 2026-12-25 (L1): the ORBIT array design phase that ran (grid or custom)."""
    for name in (CUSTOM_ARRAY_DESIGN, GRID_ARRAY_DESIGN):
        if name in project.phases:
            return project.phases[name]
    raise ValueError("ORBIT ran no array design phase (ArraySystemDesign or CustomArraySystemDesign)")


def array_cable_results(project):
    """Array cables of the farm: layout and length / mass per cable type."""
    design = array_design(project)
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
    if isinstance(design, CustomArraySystemDesign):
        # ADDED 2026-12-25 (L1): ORBIT's 'full strings' of a custom layout come from its grid rule;
        # counted here from the thesis strings instead
        per_string = design.location_data.groupby("string").size()
        full = int((per_string == per_string.max()).sum())
    else:
        full = out["array_system_num_full_strings"]
    return {
        "num_strings":               out["array_system_num_strings"],
        "num_full_strings":          full,
        "turbines_per_full_string":  out["array_system_num_turbines_full_string"],
        "total_length_km":           out["array_system_total_length"],
        "total_mass_t":              sum(c["mass_t"] for c in cables.values()),
        "cables":                    cables,
    }


def export_cable_results(project, config):
    """Export cables: one cable type, number of cables and length (ElectricalDesign since 2026-12-15)."""
    design = project.phases[ELECTRICAL_DESIGN]
    res = project.design_results["export_system"]["cable"]
    out = project.detailed_outputs
    name = design.cable.name   # CHANGED 2026-12-21: the cables are passed as {name: specs}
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


def offshore_substation_results(project):
    """
    ADDED 2026-12-15 (user decision): offshore substation(s) designed by ORBIT's ElectricalDesign
    (Maness et al. 2017): number, and per substation the topside (3.85 x MPT rating x number of
    MPTs / substations + 285 t) and substructure (0.4 x topside + piles 8 x (0.4 x topside)^0.5574 t)
    masses. total_mass_t (whole farm, topside + substructure) is split into materials in the LCA
    with the Kröhnert et al. (2025) shares (05_environmental/inputs/config.yaml >
    SUBSTATION_MATERIAL_SHARES): Kröhnert gives one material list per substation (topside and
    jacket together, also scaled with Maness et al. 2017), not split into topside / substructure.
    """
    design = project.phases[ELECTRICAL_DESIGN]
    n = int(design.num_substations)
    return {
        "num_substations":          n,
        "num_mpt":                  int(design.num_mpt),
        "mpt_rating_MVA":           float(design.mpt_rating),
        "topside_mass_t":           float(design.topside_mass),        # per substation
        "substructure_mass_t":      float(design.substructure_mass),   # per substation, piles included
        "total_mass_t":             n * float(design.topside_mass + design.substructure_mass),
        "plant_capacity_MW":        float(design._plant_capacity),
    }


def onshore_substation_cost(project):
    """
    CHANGED 2026-12-15 (user decision): onshore substation cost (USD, ORBIT defaults = 2024 USD) from
    the ElectricalDesign of this ORBIT run (ProjectManager capex "Onshore Substation";
    ElectricalDesign.calc_onshore_cost: converter (0 for HVAC), switchgear per export cable,
    construction, reactive compensation incl. shunt reactors, main power transformer). Was
    (until 2026-12-15) a separate ElectricalDesign run for a 1,000 MW target farm.
    ORBIT counts the main power transformer cost onshore with the offshore MPT unit cost.
    The LCA uses the literature mass for the onshore substation (Kröhnert et al. 2025, 740 MW:
    05_environmental/inputs/config.yaml > ONS_TOTAL_MASS_T): ORBIT gives no onshore masses.

    Returns:
        dict: {cost item: USD, "total": USD}
    """
    out = project.phases[ELECTRICAL_DESIGN].detailed_output
    return {
        "converter":    out["onshore_converter_cost"],
        "switchgear":   out["onshore_switchgear_cost"],
        "construction": out["onshore_construction_cost"],
        "compensation": out["onshore_compensation_cost"],   # includes the shunt reactors
        "mpt":          out["onshore_mpt_cost"],
        # CHANGED 2026-12-21 (E1): read from the design output, as ORBIT's ProjectManager does
        # (onshore_substation_capex), because ORBIT only looks it up under the name "ElectricalDesign"
        "total":        out["export_system"]["onshore_substation_costs"],
    }


def cost_results(project, config, thesis):
    """
    ORBIT CAPEX in USD, whole farm (ORBIT default costs, documented as 2024 USD):
    procurement of the substructure, scour protection, array and export cables
    and offshore substation, and installation per ORBIT phase (vessel day rates
    x days + mobilization); onshore substation (ADDED 2026-12-15) from the ElectricalDesign
    of this run (onshore_substation_cost). Not exported: turbine (thesis
    has its own costs), soft and project costs.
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
        "onshore_substation":  onshore_substation_cost(project),   # ADDED 2026-12-15
        "installation":        installation,
    }


# =============================================================================
# ADDED 2026-12-14: vessel checks (warning only; ORBIT itself is not changed)
# =============================================================================
# ORBIT runs with any vessel: it never compares the crane (max_lift, max_hook_height) with the
# components, and when one set does not fit the deck / cargo it only writes a debug log and
# loads it anyway. These checks say, per vessel of the run, whether it could do its jobs in
# theory. Physical masses in metric tonnes (ORBIT's monopile / TP design masses are US short
# tons, converted). Hook height: hub height with NO allowance for rigging or the nacelle above
# the hub (ORBIT has no rule, so none is set: decision 2026-12-14, Q7).

def _check(required, available, unit, what):
    """One check: required <= available. available None: the vessel file does not give it."""
    return {"required": float(required), "available": None if available is None else float(available),
            "unit": unit, "what": what,
            "ok": None if available is None else bool(required <= available + 1e-9)}


def _spec(specs, group, key):
    return (specs.get(group) or {}).get(key)


def _jacking_checks(specs, depth):
    """Water depth and leg extension (ORBIT stops with an error itself if they are exceeded)."""
    if not specs.get("jacksys_specs"):
        return {}
    return {
        "water_depth_m":   _check(depth, _spec(specs, "jacksys_specs", "max_depth"), "m", "site water depth"),
        "leg_extension_m": _check(depth + ORBIT_JACKING_AIR_GAP_M, _spec(specs, "jacksys_specs", "max_extension"),
                                  "m", f"leg extension (depth + {ORBIT_JACKING_AIR_GAP_M:g} m, ORBIT)"),
    }


def vessel_checks(project, config, thesis):
    """
    Can every vessel of the run do its jobs in theory? (warning only, ORBIT has run anyway)

    Checks per vessel (VESSEL_ROLES):
      WTIV          heaviest single lift (monopile, TP, nacelle, tower section, blade) <= max_lift;
                    hub height <= max_hook_height; one turbine set and one monopile + TP set fit
                    max_deck_space / max_cargo; water depth and leg extension
      Heavy Lift    heaviest substation lift (topside, substructure) <= max_lift; depth, extension.
                    Not checked: deck (ORBIT gives the substation 1 m2) and hook height (no lift height)
      Feeder        topside + substructure <= max_cargo; depth, extension (deck: as above)
      Array / Export cable vessels   heaviest array cable section / one export cable <= cable max_mass
                    (ORBIT splits a longer export cable into several trips: a cable joint is needed)
      Burial vessel nothing carried or lifted: no check
      SPI vessel    scour rock of one substructure <= max_cargo

    Returns:
        dict: {agent: {file, day_rate_usd, phases, checks: {name: check}, notes, warnings: [text]}}
    """
    d = project.design_results
    files = vessel_files(thesis["P_MW"])
    depth = config["site"]["depth"]
    t = config["turbine"]
    n_sec = t["tower"].get("sections", 1)
    hub = t["hub_height"]
    mp_t = d["monopile"]["mass"] * SHORT_TON_TO_T
    tp_t = d["transition_piece"]["mass"] * SHORT_TON_TO_T
    lifts = {"monopile": mp_t, "transition piece": tp_t, "nacelle": t["nacelle"]["mass"],
             "tower section": t["tower"]["mass"] / n_sec, "blade": t["blade"]["mass"]}
    heaviest = max(lifts, key=lifts.get)
    # One turbine set as ORBIT loads it (TurbineInstallation.initialize_turbines: tower in
    # sections of ceil(value / sections), nacelle, 3 blades)
    set_deck = (n_sec * np.ceil(t["tower"]["deck_space"] / n_sec) + t["nacelle"]["deck_space"]
                + 3 * t["blade"]["deck_space"])
    set_mass = t["tower"]["mass"] + t["nacelle"]["mass"] + 3 * t["blade"]["mass"]
    top_t = d["offshore_substation_topside"]["mass"]
    sub_t = d["offshore_substation_substructure"]["mass"]
    exp = d["export_system"]["cable"]
    export_t = exp["sections"][0] * exp["linear_density"]
    array_t = max(length * c["linear_density"]
                  for c in d["array_system"]["cables"].values() for length, _ in c["cable_sections"])
    rock_t = d["scour_protection"]["tonnes_per_substructure"]

    out = {}
    for agent, role in VESSEL_ROLES.items():
        s = _get_path(config, role["path"])
        checks, notes = {}, []
        if agent == "WTIV":
            checks = {
                "crane_lift_t":         _check(lifts[heaviest], _spec(s, "crane_specs", "max_lift"), "t",
                                               f"heaviest single lift ({heaviest})"),
                "hook_height_m":        _check(hub, _spec(s, "crane_specs", "max_hook_height"), "m",
                                               "hub height (no rigging allowance)"),
                "turbine_set_deck_m2":  _check(set_deck, _spec(s, "storage_specs", "max_deck_space"), "m2",
                                               "deck space of one turbine set"),
                "turbine_set_cargo_t":  _check(set_mass, _spec(s, "storage_specs", "max_cargo"), "t",
                                               "mass of one turbine set"),
                "monopile_set_deck_m2": _check(d["monopile"]["deck_space"] + d["transition_piece"]["deck_space"],
                                               _spec(s, "storage_specs", "max_deck_space"), "m2",
                                               "deck space of one monopile + TP"),
                "monopile_set_cargo_t": _check(mp_t + tp_t, _spec(s, "storage_specs", "max_cargo"), "t",
                                               "mass of one monopile + TP"),
                **_jacking_checks(s, depth),
            }
            stack = load_parameters()[1]["blade_stack_height"]
            if stack > 1:
                notes.append(f"blades stacked {stack} high in racks (US 10,385,827 B2): deck space per blade = "
                             f"footprint / {stack}; rack mass and footprint not counted")
            notes.append(f"deck shape not checked (areas only): blades {t['blade']['length']:.0f} m long "
                         "overhang the deck (information, no warning)")
        elif agent == "Heavy Lift Vessel":
            name = "topside" if top_t >= sub_t else "substructure"
            checks = {"crane_lift_t": _check(max(top_t, sub_t), _spec(s, "crane_specs", "max_lift"), "t",
                                             f"heaviest substation lift ({name})"),
                      **_jacking_checks(s, depth)}
            notes.append("deck not checked (ORBIT gives the substation 1 m2); hook height not checked "
                         "(ORBIT has no lift height for the substation)")
        elif agent == "Feeder":
            checks = {"cargo_t": _check(top_t + sub_t, _spec(s, "storage_specs", "max_cargo"), "t",
                                        "substation topside + substructure"),
                      **_jacking_checks(s, depth)}
            notes.append("deck not checked (ORBIT gives the substation 1 m2)")
        elif agent == "Array Cable Installation Vessel":
            checks = {"cable_t": _check(array_t, _spec(s, "cable_storage", "max_mass"), "t",
                                        "heaviest array cable section")}
        elif agent == "Export Cable Installation Vessel":
            checks = {"cable_t": _check(export_t, _spec(s, "cable_storage", "max_mass"), "t", "one export cable")}
            notes.append("if exceeded, ORBIT carries the cable in several trips (a cable joint is needed)")
        elif agent == "Export Cable Burial Vessel":
            notes.append("burial only, nothing carried or lifted: no check")
        elif agent == "SPI Vessel":
            checks = {"cargo_t": _check(rock_t, _spec(s, "storage_specs", "max_cargo"), "t",
                                        "scour rock of one substructure")}
        warnings_ = []
        for c in checks.values():
            if c["ok"] is False:
                warnings_.append(f"{c['what']} {c['required']:,.1f} {c['unit']} > {c['available']:,.1f} {c['unit']}")
            elif c["ok"] is None:
                warnings_.append(f"{c['what']} {c['required']:,.1f} {c['unit']}: the vessel file gives no limit")
        out[agent] = {
            "file":         files[agent],
            "day_rate_usd": _spec(s, "vessel_specs", "day_rate"),
            "phases":       list(role["phases"]),
            "checks":       checks,
            "notes":        notes,
            "warnings":     warnings_,
        }
    return out


def print_vessel_warnings(vessels, P_MW):
    """ADDED 2026-12-14. Print the vessels that cannot do their jobs in theory (run_waves.py)."""
    found = False
    for agent, v in vessels.items():
        for w in v["warnings"]:
            print(f"     [WARNING] {P_MW:g} MW, {agent} ({v['file']}): {w} - ORBIT ran anyway")
            found = True
    if not found:
        print(f"     Vessels: every vessel can do its jobs in theory (export_from_orbit.yaml > VESSELS)")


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
            "weibull_c_m_s":       config["monopile_design"]["weibull_scale_factor"],   # ADDED 2026-12-15 (O1)
            "weibull_k":           config["monopile_design"]["weibull_shape_factor"],
            "weather":             (thesis["weather_file"] if settings["weather"].get("include")
                                    else "none (no weather delays)"),
        },
        "TURBINE":             turbine_used(config),
        "COMPONENTS":          component_masses(project),
        "ARRAY_CABLES":        array_cable_results(project),
        "EXPORT_CABLES":       export_cable_results(project, config),
        "OFFSHORE_SUBSTATION": offshore_substation_results(project),   # ADDED 2026-12-15
        "TRANSPORT": {
            "distance_port_to_site_km": config["site"]["distance"],
        },
        "INSTALLATION":        installation_results(project),
        "VESSELS":             vessel_checks(project, config, thesis),   # ADDED 2026-12-14
        "COSTS_USD":           cost_results(project, config, thesis),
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
    "OFFSHORE_SUBSTATION": "OFFSHORE SUBSTATION — ElectricalDesign: number, masses (t) per substation and whole farm",
    "TRANSPORT":     "TRANSPORT — installation port -> site distance (km)",
    "INSTALLATION":  "INSTALLATION — dates (counted back from the start of operation), vessel hours per phase and vessel, whole farm",
    "VESSELS":       "VESSELS — file, day rate and checks per vessel: can it do its jobs in theory? (warning only, ORBIT ran anyway)",
    "COSTS_USD":     "COSTS — ORBIT CAPEX (USD, ORBIT defaults = 2024 USD), whole farm; onshore substation: ElectricalDesign of this run",
    "LAYOUT":        "LAYOUT — thesis farm layout (layout_setup.py): arrangement, spacing, dominant wind, strings, cable crossings",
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
    CHANGED 2026-12-25 (L1): with the thesis layout (CustomArraySystemDesign) the file has the
    thesis positions, strings and ORBIT's cable per section (custom_layout_df); the limitation
    above then no longer applies (substation and turbines at their real positions).
    """
    path = LAYOUT_FILE.format(P=P_MW)
    design = array_design(project)
    if isinstance(design, CustomArraySystemDesign):
        custom_layout_df(design).to_csv(path, index=False)
    else:
        design.create_layout_df().to_csv(path, index=False)
    return path


def custom_layout_df(design):
    """
    ADDED 2026-12-25 (L1): layout of ORBIT's custom array design in the columns of
    ArraySystemDesign.create_layout_df (ORBIT's own create_layout_df of the custom design returns
    the input without the cable types and lengths): positions (km), string, order, cable type,
    distance and cable length (km) of the section ending at each turbine.
    """
    d = design.location_data
    rows = [["oss1", "oss1", "substation-1", float(d["substation_latitude"].iloc[0]),
             float(d["substation_longitude"].iloc[0]), "", "", "", "", ""]]
    for _, r in d.iterrows():
        s, o = int(r["string"]), int(r["order"])
        rows.append([r["id"], r["substation_id"], r["turbine_name"], float(r["turbine_latitude"]),
                     float(r["turbine_longitude"]), s, o, design.sections_cables[s, o],
                     float(design.sections_distance[s, o]), float(design.sections_cable_lengths[s, o])])
    df = pd.DataFrame(rows, columns=ls.COLUMNS)
    order = ["oss1"] + sorted(df["id"][1:], key=lambda i: int(i[1:]))
    return df.set_index("id").loc[order].reset_index()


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
