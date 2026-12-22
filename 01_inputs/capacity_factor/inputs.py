"""
inputs.py — power curve inputs (capacity_factor_inputs.yaml > REFERENCE_CURVE), site wind
resource and weather (01_inputs/other_inputs.yaml > FARM, SITE).
"""
import functools
import math
import os
from dataclasses import dataclass
from typing import Optional

import numpy as np
import pandas as pd
import yaml

CF_INPUTS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "capacity_factor_inputs.yaml")
# Wind resource and weather: FARM and SITE blocks (raw ERA5 weather files), shared with ORBIT, WOMBAT and FLORIS
SITE_INPUTS_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "other_inputs.yaml")
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HOURS_PER_YEAR = 8760.0


@dataclass
class SiteInputs:
    mean_wind_speed: float            # [m/s] mean wind speed at reference height (weather file)
    reference_height: float           # [m] (weather file: 100 m)
    weibull_k: float                  # [-] (fitted to the weather file)
    shear_exponent: float             # [-] power-law exponent (weather file, 10 m and 100 m)
    air_density: float                # [kg/m3]
    weather_file: str = ""            # wind file (path from the project root)


@dataclass
class TurbineInputs:
    name: str
    rated_power_kW: float             # [kW]
    rotor_diameter: float             # [m]
    hub_height: float                 # [m]
    # NOT USED (2026-12-09): generic INNWIND power curve fields (power_curve.py, commented)
    # cp_max: float = 0.478             # [-]
    # eta_full_load: float = 0.92       # [-]
    # eta_10pct_load: float = 0.85      # [-]
    # cut_in: float = 4.0               # [m/s]
    # cut_out: float = 30.0             # [m/s]
    # rated_wind_speed: Optional[float] = None  # [m/s] None -> from P, D, Cp, eta


@dataclass
class CapacityFactorInputs:
    site: SiteInputs
    reference_curve: dict             # capacity_factor_inputs.yaml > REFERENCE_CURVE (file, rated_power_kW)
    # power_curve: dict               # NOT USED (2026-12-09): generic curve (cp_max, eta, cut-in/out)


def weibull_k_fit(u):
    """Weibull shape k of hourly wind speeds (maximum likelihood, location 0, calm hours left out)."""
    from scipy.stats import weibull_min
    u = u[u > 0]
    k, _, _ = weibull_min.fit(u, floc=0)
    return float(k)


# =============================================================================
# Weather of the site (raw ERA5 files of 01_inputs/other_inputs.yaml > SITE > weather_files)
# =============================================================================

def _load_site_yaml(path=None):
    with open(path or SITE_INPUTS_FILE, encoding="utf-8") as f:
        return yaml.safe_load(f)


def _read_era5(rel_path):
    """One raw ERA5 time-series file (valid_time, variables, latitude, longitude)."""
    df = pd.read_csv(os.path.join(PROJECT_ROOT, rel_path), parse_dates=["valid_time"])
    return df.rename(columns={"valid_time": "datetime"})


@functools.lru_cache(maxsize=None)
def _wind(wind_file):
    w = _read_era5(wind_file)
    cols = ["u10", "v10", "u100", "v100"]
    n_missing = int(w[cols].isna().any(axis=1).sum())
    if n_missing:
        raise ValueError(f"The wind file ({wind_file}) has {n_missing:,} hours without u10/v10/u100/v100.")
    return pd.DataFrame({
        "datetime":            w["datetime"],
        "windspeed_10m":       np.hypot(w["u10"], w["v10"]),
        "windspeed_100m":      np.hypot(w["u100"], w["v100"]),
        # where the wind comes from (0 = north, 90 = east): direction of (-u, -v)
        "wind_direction_100m": np.degrees(np.arctan2(-w["u100"], -w["v100"])) % 360.0,
    })


def load_wind(path=None):
    """
    Hourly wind of the site from the raw ERA5 wind file: speed at 10 m and 100 m from the
    eastward (u) and northward (v) components, direction at 100 m (deg, where it comes from).
    """
    return _wind(_load_site_yaml(path)["SITE"]["weather_files"]["wind"]).copy()


def project_period(path=None):
    """
    Operation years in the weather file, counted back from its last complete year
    (FARM > project_lifetime_y, the last complete years). CHANGED 2026-12-22: installation no longer
    needs a year before operation: it uses a representative year (04_BOS (Waves)/thesis/
    orbit_parameters.yaml > thesis_weather > installation_year, orbit_setup.schedule_installation).
    Decommissioning is a mirror of the installation (run_waves.py; not simulated).
    Stops with a message if the weather file is too short.

    Returns:
        dict: first / last complete year of the weather file, operation start / end year
    """
    d = _load_site_yaml(path)
    lifetime = int(d["FARM"]["project_lifetime_y"])
    # decom = int(d["FARM"].get("decommissioning_y") or 0)   # NOT USED (2026-12-09): decommissioning mirrors installation
    wind_file = d["SITE"]["weather_files"]["wind"]
    counts = _wind(wind_file)["datetime"].dt.year.value_counts()
    full = sorted(int(y) for y, n in counts.items() if n >= HOURS_PER_YEAR)     # complete years only
    last = full[-1] if full else None
    op_end = last or 0
    op_start = op_end - lifetime + 1
    needed = list(range(op_start, (last or 0) + 1))   # CHANGED 2026-12-22: was + one year before operation (installation)
    if not full or any(y not in full for y in needed):
        raise ValueError(
            f"Not enough weather data: the model needs "
            f"{lifetime} years of operation (01_inputs/other_inputs.yaml > FARM > project_lifetime_y), "
            f"counted back from the last "
            f"complete year of the weather file ({wind_file}: complete years "
            f"{full[0] if full else '-'}-{last or '-'}, {len(full)} in total). "
            f"Use a longer weather file or a shorter lifetime.")
    return {"weather_first_year": full[0], "weather_last_year": last,
            "operation_start_year": op_start, "operation_end_year": op_end}


def load_weather(path=None):
    """
    Hourly weather for ORBIT, WOMBAT and FLORIS: load_wind() + wave height (swh of the raw
    ERA5 wave file). Stops with a message if hours of the wind file have no wave height.
    """
    files = _load_site_yaml(path)["SITE"]["weather_files"]
    waves = _read_era5(files["waves"])[["datetime", "swh"]].rename(columns={"swh": "waveheight"})
    w = load_wind(path).merge(waves, on="datetime", how="left")
    n = int(w["waveheight"].isna().sum())
    if n:
        hint = (" None of them has a value: the ERA5 point is probably on land (the ERA5 wave grid is "
                "0.5 deg, coarser than the wind grid). Download swh for a point in the sea, for the "
                "same hours as the wind file." if n == len(w) else
                " Download swh for every hour of the wind file.")
        raise ValueError(f"The wave file ({files['waves']}) has no wave height (swh) for {n:,} of the "
                         f"{len(w):,} hours of the wind file ({files['wind']}).{hint}")
    return w


@functools.lru_cache(maxsize=None)
def _wind_resource(wind_file, first_year, last_year):
    w = _wind(wind_file)
    w = w[w["datetime"].dt.year.between(first_year, last_year)]
    u10, u100 = w["windspeed_10m"].mean(), w["windspeed_100m"].mean()
    return {"mean_wind_speed": float(u100), "reference_height": 100.0,
            "shear_exponent": math.log(u100 / u10) / math.log(100.0 / 10.0),
            "weibull_k": weibull_k_fit(w["windspeed_100m"].to_numpy())}


def wind_resource_from_weather(path=None):
    """
    Wind resource of the site over the operation years (project_period): mean wind at 100 m,
    shear exponent between the 10 m and 100 m means (power law, as ORBIT does) and Weibull k
    of the 100 m wind (a constant shear factor does not change k, so it holds at every height).
    """
    period = project_period(path)
    wind_file = _load_site_yaml(path)["SITE"]["weather_files"]["wind"]
    return _wind_resource(wind_file, period["operation_start_year"], period["operation_end_year"])


def load_site(path=None) -> SiteInputs:
    """Wind resource of 01_inputs/other_inputs.yaml > SITE, computed from its weather (operation years)."""
    site = _load_site_yaml(path)["SITE"]
    r = wind_resource_from_weather(path)
    return SiteInputs(r["mean_wind_speed"], r["reference_height"], r["weibull_k"], r["shear_exponent"],
                      site["air_density_kg_m3"], site["weather_files"]["wind"])


def load_cf_inputs(path=None, site_path=None) -> CapacityFactorInputs:
    """Read capacity_factor_inputs.yaml (reference power curve) and the wind resource (other_inputs.yaml > SITE)."""
    with open(path or CF_INPUTS_FILE, encoding="utf-8") as f:
        ref = yaml.safe_load(f)["REFERENCE_CURVE"]
    return CapacityFactorInputs(
        site=load_site(site_path),
        reference_curve={"file": ref["file"], "rated_power_kW": float(ref["rated_power_kW"])},
    )
    # NOT USED (2026-12-09): generic INNWIND curve
    #     pc = yaml.safe_load(f)["POWER_CURVE"]
    #     power_curve={"cp_max": pc["cp_max"], "eta_full_load": pc["eta_full_load"],
    #                  "eta_10pct_load": pc["eta_10pct_load"], "cut_in": pc["cut_in_m_s"],
    #                  "cut_out": pc["cut_out_m_s"]},


def turbine_from_size(size: dict, cf: CapacityFactorInputs) -> TurbineInputs:
    """TurbineInputs from the SIZE block of an upscaled turbine (upscaled_turbines.yaml)."""
    P_MW = size["rated_power_MW"]
    return TurbineInputs(f"{P_MW:g} MW", P_MW * 1000.0, size["rotor_diameter_m"], size["hub_height_m"])
    # NOT USED (2026-12-09): generic INNWIND curve fields: ..., **cf.power_curve)
