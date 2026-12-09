"""
capacity_factor — generic turbine power curve and site wind / weather.

The energy production is NOT computed here any more (since 2026-12-05 it comes from WAVES;
the INNWIND capacity factor and loss code was removed on 2026-12-09). Still used:
  - power curve (INNWIND generic: Cp_max up to rated, drivetrain efficiency): rated wind speed
    of every size (02_upscaling) and the power curve given to WOMBAT and FLORIS
  - site wind resource (mean, shear, Weibull k at hub height: ORBIT monopile design)
  - weather (raw ERA5 files) and project timeline for ORBIT, WOMBAT and FLORIS
Inputs: capacity_factor_inputs.yaml (power curve), 01_inputs/other_inputs.yaml (FARM, SITE);
turbine size from 03_intermediate_results/upscaled_turbines.yaml.
"""
from .inputs import (
    CF_INPUTS_FILE, CapacityFactorInputs, SiteInputs, TurbineInputs,
    load_cf_inputs, load_site, load_wind, load_weather, project_period, turbine_from_size,
)
from .wind_resource import hub_height_wind
from .power_curve import power_curve, rated_wind_speed
