"""
power_curve.py — power and thrust curve of every turbine size.

ACTIVE (since 2026-12-09): the real IEA 15 MW curve, scaled to the rated power P of each size
(capacity_factor_inputs.yaml > REFERENCE_CURVE):
    P(v)  = P_IEA15(v) x P / P_IEA15,rated      (kW)
    Ct(v) = Ct_IEA15(v)                         (thrust coefficient, unchanged)
Why: the upscaled turbines keep the baseline's specific power (W/m2) and maximum tip speed
(02_upscaling), so at every wind speed they run at the same tip speed ratio, i.e. the same
Cp(v) and Ct(v); the power then scales with the rotor area, which at constant specific power
is the same as scaling with the rated power. Rated wind speed, cut-in and cut-out are those of
the IEA 15 MW at every size.
LIMITATION: same aerodynamics (Cp, Ct) at every size (no newer blade design, no Reynolds effect).
With TURBINE_SOURCE: reference (real turbine with another specific power) the scaling is only
approximate.

NOT USED (kept commented below, 2026-12-09): the generic INNWIND power curve (Cp_max up to
rated, INNWIND drivetrain efficiency).
"""
import functools
import os

import numpy as np
import pandas as pd
import yaml

from .inputs import PROJECT_ROOT


@functools.lru_cache(maxsize=None)
def _reference(file, rated_power_kW):
    """The reference turbine table: wind speed (m/s), power (kW), thrust coefficient, air density."""
    with open(os.path.join(PROJECT_ROOT, file), encoding="utf-8") as f:
        table = yaml.safe_load(f)["power_thrust_table"]
    df = pd.DataFrame({"wind_speed": table["wind_speed"], "power_kW": table["power"],
                       "thrust_coefficient": table["thrust_coefficient"]}).astype(float)
    if abs(df["power_kW"].max() - rated_power_kW) > 1e-6 * rated_power_kW:
        raise ValueError(f"{file}: maximum power {df['power_kW'].max():g} kW is not the rated power "
                         f"{rated_power_kW:g} kW of capacity_factor_inputs.yaml > REFERENCE_CURVE")
    return df, float(table["ref_air_density"])


def reference_curve(cf):
    """
    The reference turbine curve (IEA 15 MW) as in its file.

    Returns:
        tuple: (DataFrame wind_speed, power_kW, thrust_coefficient; reference air density kg/m3)
    """
    ref = cf.reference_curve
    df, rho = _reference(ref["file"], float(ref["rated_power_kW"]))
    return df.copy(), rho


def power_curve(P_kW, cf):
    """
    Power and thrust curve of a turbine of rated power P_kW, at the wind speeds of the
    reference table: power scaled by P / P_ref, thrust coefficient unchanged.

    Returns:
        DataFrame: wind_speed (m/s), power_kW, thrust_coefficient
    """
    df, _ = reference_curve(cf)
    df["power_kW"] *= P_kW / float(cf.reference_curve["rated_power_kW"])
    return df


def power_at(P_kW, wind_speeds, cf):
    """Power (kW) at the given wind speeds: linear interpolation of power_curve(), 0 outside the table."""
    df = power_curve(P_kW, cf)
    return np.interp(np.asarray(wind_speeds, dtype=float), df["wind_speed"], df["power_kW"], left=0.0, right=0.0)


def rated_wind_speed(cf):
    """Lowest wind speed of the reference table at rated power (m/s); the same for every size."""
    df, _ = reference_curve(cf)
    return float(df.loc[df["power_kW"] >= df["power_kW"].max(), "wind_speed"].min())


def cut_out(cf):
    """Highest wind speed of the reference table with power > 0 (m/s); the same for every size."""
    df, _ = reference_curve(cf)
    return float(df.loc[df["power_kW"] > 0, "wind_speed"].max())


# =============================================================================
# NOT USED (2026-12-09): generic INNWIND power curve, kept for reference.
# To use it again: uncomment this block, POWER_CURVE in capacity_factor_inputs.yaml and the
# generic fields in inputs.py (TurbineInputs, load_cf_inputs), and call it again from
# 02_upscaling/upscaling.py > rated_wind_speed and 04_BOS (Waves)/thesis/wombat_setup.py > power_curve_df.
# =============================================================================
# """
# power_curve.py — generic INNWIND power curve built from easy turbine data.
#
# Below rated:  P_aero = 1/2 rho A U^3 Cp_max
# Above rated:  P_aero = P_rated / eta_full_load  (aero power needed to give rated electrical power)
# Electrical:   P_el = min(P_aero * eta(P_aero), P_rated)
# Drivetrain efficiency (INNWIND): eta = a*exp((1 - P/Pmax)^n) + b
#     -> eta = 0 at zero load, eta_full at full load, eta_10 at 10 % load.
# """
# import math
# import numpy as np
#
# from .inputs import TurbineInputs
#
#
# def swept_area(t: TurbineInputs) -> float:
#     return math.pi * t.rotor_diameter ** 2 / 4.0
#
#
# def rated_aero_power_kW(t: TurbineInputs) -> float:
#     return t.rated_power_kW / t.eta_full_load
#
#
# def rated_wind_speed(t: TurbineInputs, rho: float) -> float:
#     """User value if given, otherwise the speed at which Cp_max * wind power reaches rated aero power."""
#     if t.rated_wind_speed is not None:
#         return t.rated_wind_speed
#     return (2.0 * rated_aero_power_kW(t) * 1000.0 / (rho * swept_area(t) * t.cp_max)) ** (1.0 / 3.0)
#
#
# def drivetrain_efficiency(p_aero, p_aero_max: float, eta_full: float, eta_10: float):
#     e = math.e
#     a = eta_full / (1.0 - e)
#     b = -e * eta_full / (1.0 - e)
#     n = math.log(math.log((e * eta_full - (e - 1.0) * eta_10) / eta_full)) / math.log(1.0 - 0.1)
#     load = np.clip(np.asarray(p_aero, dtype=float) / p_aero_max, 0.0, 1.0)
#     return a * np.exp((1.0 - load) ** n) + b
#
#
# def power_curve(t: TurbineInputs, wind_speeds, rho: float) -> dict:
#     """Aerodynamic power, drivetrain efficiency and electrical power [kW] at the given wind speeds."""
#     u = np.asarray(wind_speeds, dtype=float)
#     v_r = rated_wind_speed(t, rho)
#     p_aero_rated = rated_aero_power_kW(t)
#
#     p_aero = np.where(u <= v_r, 0.5 * rho * swept_area(t) * u ** 3 * t.cp_max / 1000.0, p_aero_rated)
#     operating = (u >= t.cut_in) & (u <= t.cut_out)
#     p_aero = np.where(operating, p_aero, 0.0)
#
#     eta = np.where(operating, drivetrain_efficiency(p_aero, p_aero_rated, t.eta_full_load, t.eta_10pct_load), 0.0)
#     p_el = np.minimum(p_aero * eta, t.rated_power_kW)
#     return {"wind_speed": u, "p_aero_kW": p_aero, "efficiency": eta, "p_el_kW": p_el, "rated_wind_speed": v_r}
