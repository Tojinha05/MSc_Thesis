"""
power_curve.py — generic INNWIND power curve built from easy turbine data.

Below rated:  P_aero = 1/2 rho A U^3 Cp_max
Above rated:  P_aero = P_rated / eta_full_load  (aero power needed to give rated electrical power)
Electrical:   P_el = min(P_aero * eta(P_aero), P_rated)
Drivetrain efficiency (INNWIND): eta = a*exp((1 - P/Pmax)^n) + b
    -> eta = 0 at zero load, eta_full at full load, eta_10 at 10 % load.
"""
import math
import numpy as np

from .inputs import TurbineInputs


def swept_area(t: TurbineInputs) -> float:
    return math.pi * t.rotor_diameter ** 2 / 4.0


def rated_aero_power_kW(t: TurbineInputs) -> float:
    return t.rated_power_kW / t.eta_full_load


def rated_wind_speed(t: TurbineInputs, rho: float) -> float:
    """User value if given, otherwise the speed at which Cp_max * wind power reaches rated aero power."""
    if t.rated_wind_speed is not None:
        return t.rated_wind_speed
    return (2.0 * rated_aero_power_kW(t) * 1000.0 / (rho * swept_area(t) * t.cp_max)) ** (1.0 / 3.0)


def drivetrain_efficiency(p_aero, p_aero_max: float, eta_full: float, eta_10: float):
    e = math.e
    a = eta_full / (1.0 - e)
    b = -e * eta_full / (1.0 - e)
    n = math.log(math.log((e * eta_full - (e - 1.0) * eta_10) / eta_full)) / math.log(1.0 - 0.1)
    load = np.clip(np.asarray(p_aero, dtype=float) / p_aero_max, 0.0, 1.0)
    return a * np.exp((1.0 - load) ** n) + b


def power_curve(t: TurbineInputs, wind_speeds, rho: float) -> dict:
    """Aerodynamic power, drivetrain efficiency and electrical power [kW] at the given wind speeds."""
    u = np.asarray(wind_speeds, dtype=float)
    v_r = rated_wind_speed(t, rho)
    p_aero_rated = rated_aero_power_kW(t)

    p_aero = np.where(u <= v_r, 0.5 * rho * swept_area(t) * u ** 3 * t.cp_max / 1000.0, p_aero_rated)
    operating = (u >= t.cut_in) & (u <= t.cut_out)
    p_aero = np.where(operating, p_aero, 0.0)

    eta = np.where(operating, drivetrain_efficiency(p_aero, p_aero_rated, t.eta_full_load, t.eta_10pct_load), 0.0)
    p_el = np.minimum(p_aero * eta, t.rated_power_kW)
    return {"wind_speed": u, "p_aero_kW": p_aero, "efficiency": eta, "p_el_kW": p_el, "rated_wind_speed": v_r}
