"""
inputs.py — input objects of the capacity factor, read from capacity_factor_inputs.yaml.
"""
import os
from dataclasses import dataclass
from typing import Optional, Union

import yaml

CF_INPUTS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "capacity_factor_inputs.yaml")
# Wind resource: SITE block, shared with ORBIT
SITE_INPUTS_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "other_inputs.yaml")
HOURS_PER_YEAR = 8760.0


@dataclass
class SiteInputs:
    mean_wind_speed: float = 9.0      # [m/s] annual mean wind speed at reference height
    reference_height: float = 106.0   # [m]
    weibull_k: float = 2.0            # [-]
    shear_exponent: float = 0.11      # [-] power-law exponent
    air_density: float = 1.225        # [kg/m3]


@dataclass
class TurbineInputs:
    name: str
    rated_power_kW: float             # [kW]
    rotor_diameter: float             # [m]
    hub_height: float                 # [m]
    cp_max: float = 0.478             # [-]
    eta_full_load: float = 0.92       # [-]
    eta_10pct_load: float = 0.85      # [-]
    cut_in: float = 4.0               # [m/s]
    cut_out: float = 30.0             # [m/s]
    rated_wind_speed: Optional[float] = None  # [m/s] None -> from P, D, Cp, eta


@dataclass
class LossInputs:
    wake_loss: float = 0.09
    electrical_loss: float = 0.02
    availability: Union[str, float] = "innwind"  # "innwind" or a fixed fraction
    reliability_surcharge: float = 0.0


@dataclass
class NumericalSettings:
    bin_width: float = 1.0            # [m/s]
    max_wind_speed: float = 40.0      # [m/s]
    hours_per_year: float = HOURS_PER_YEAR


@dataclass
class CapacityFactorInputs:
    site: SiteInputs
    power_curve: dict                 # TurbineInputs keyword arguments (cp_max, eta, cut-in/out)
    losses: LossInputs
    numerics: NumericalSettings


def load_site(path=None) -> SiteInputs:
    """Wind resource from 01_inputs/other_inputs.yaml > SITE."""
    with open(path or SITE_INPUTS_FILE, encoding="utf-8") as f:
        w = yaml.safe_load(f)["SITE"]
    return SiteInputs(w["mean_wind_speed_m_s"], w["wind_reference_height_m"], w["weibull_k"],
                      w["shear_exponent"], w["air_density_kg_m3"])


def load_cf_inputs(path=None, site_path=None) -> CapacityFactorInputs:
    """Read capacity_factor_inputs.yaml and the wind resource (other_inputs.yaml > SITE)."""
    with open(path or CF_INPUTS_FILE, encoding="utf-8") as f:
        d = yaml.safe_load(f)
    pc, l, n = d["POWER_CURVE"], d["LOSSES"], d["NUMERICS"]
    return CapacityFactorInputs(
        site=load_site(site_path),
        power_curve={"cp_max": pc["cp_max"], "eta_full_load": pc["eta_full_load"],
                     "eta_10pct_load": pc["eta_10pct_load"], "cut_in": pc["cut_in_m_s"],
                     "cut_out": pc["cut_out_m_s"]},
        losses=LossInputs(l["wake"], l["electrical"], l["availability"], l["reliability_surcharge"]),
        numerics=NumericalSettings(n["bin_width_m_s"], n["max_wind_speed_m_s"]),
    )


def turbine_from_size(size: dict, cf: CapacityFactorInputs) -> TurbineInputs:
    """TurbineInputs from the SIZE block of an upscaled turbine (upscaled_turbines.yaml)."""
    P_MW = size["rated_power_MW"]
    return TurbineInputs(f"{P_MW:g} MW", P_MW * 1000.0, size["rotor_diameter_m"], size["hub_height_m"],
                         **cf.power_curve)
