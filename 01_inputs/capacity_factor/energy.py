"""
energy.py — turbine capacity factor, farm losses, energy per turbine.

Gross CF = E[P_el] / P_rated, with E[P_el] = sum over bins of
           (P(u_i) + P(u_{i-1}))/2 * pdf(bin midpoint) * du        (INNWIND trapezoid rule)
Net CF   = gross CF * (1 - wake) * (1 - electrical) * (1 - availability)
AEP      = P * CF * 8760
"""
import numpy as np

from .inputs import SiteInputs, TurbineInputs, LossInputs, NumericalSettings, load_cf_inputs, turbine_from_size
from .wind_resource import hub_height_wind, weibull_pdf
from .power_curve import power_curve


def availability_loss(t: TurbineInputs, losses: LossInputs) -> float:
    """INNWIND: loss = (100 - (93.7 - 5*surcharge + 0.05*(P_MW - 4)))/100 -> ~6 %, falls slightly with size."""
    if losses.availability != "innwind":
        return float(losses.availability)
    p_mw = t.rated_power_kW / 1000.0
    return (100.0 - (93.7 - 0.05 * losses.reliability_surcharge * 100.0 + 0.05 * (p_mw - 4.0))) / 100.0


def turbine_capacity_factor(t: TurbineInputs, site: SiteInputs, num: NumericalSettings) -> dict:
    wind = hub_height_wind(site, t.hub_height)
    edges = np.arange(num.bin_width, num.max_wind_speed + 1e-9, num.bin_width)
    pc = power_curve(t, edges, site.air_density)

    mids = (edges[1:] + edges[:-1]) / 2.0
    pdf_mid = weibull_pdf(mids, wind["C"], wind["k"])
    p_bin = (pc["p_el_kW"][1:] + pc["p_el_kW"][:-1]) / 2.0
    mean_power = float(np.sum(p_bin * pdf_mid * num.bin_width))

    return {
        "hub_mean_speed": wind["mean_speed"],
        "weibull_C": wind["C"],
        "weibull_k": wind["k"],
        "rated_wind_speed": pc["rated_wind_speed"],
        "mean_power_kW": mean_power,
        "cf_turbine": mean_power / t.rated_power_kW,
    }


def run_case(t: TurbineInputs, site: SiteInputs, losses: LossInputs, num: NumericalSettings) -> dict:
    """Full chain for one turbine: gross CF -> losses -> net CF -> AEP per turbine."""
    r = turbine_capacity_factor(t, site, num)
    avail = availability_loss(t, losses)
    cf_net = r["cf_turbine"] * (1 - losses.wake_loss) * (1 - losses.electrical_loss) * (1 - avail)
    P_MW = t.rated_power_kW / 1000.0
    return {
        "turbine": t.name,
        "rated_power_MW": P_MW,
        "rotor_diameter_m": t.rotor_diameter,
        "hub_height_m": t.hub_height,
        "specific_power_W_m2": t.rated_power_kW * 1000.0 / (np.pi * t.rotor_diameter ** 2 / 4.0),
        "hub_mean_speed_m_s": r["hub_mean_speed"],
        "weibull_C_m_s": r["weibull_C"],
        "weibull_k": r["weibull_k"],
        "rated_wind_speed_m_s": r["rated_wind_speed"],
        "cf_turbine_gross": r["cf_turbine"],
        "wake_loss": losses.wake_loss,
        "electrical_loss": losses.electrical_loss,
        "availability_loss": avail,
        "cf_farm_net": cf_net,
        "aep_gross_turbine_MWh": P_MW * r["cf_turbine"] * num.hours_per_year,
        "aep_net_turbine_MWh": P_MW * cf_net * num.hours_per_year,
    }


def capacity_factor(size: dict, cf=None) -> dict:
    """run_case() for the SIZE block of an upscaled turbine; cf = load_cf_inputs() (default: read the file)."""
    cf = cf or load_cf_inputs()
    return run_case(turbine_from_size(size, cf), cf.site, cf.losses, cf.numerics)
