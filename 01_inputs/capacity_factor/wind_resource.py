"""
wind_resource.py — wind resource at hub height: shear correction and Weibull scale.
"""
import math

from .inputs import SiteInputs


def wind_speed_at_height(site: SiteInputs, height: float) -> float:
    """Power-law shear: U(h) = U_ref * (h / h_ref)^alpha."""
    return site.mean_wind_speed * (height / site.reference_height) ** site.shear_exponent


def weibull_scale(mean_speed: float, k: float) -> float:
    """Weibull scale C from mean speed and shape k: C = U / Gamma(1 + 1/k) (as in the Excel)."""
    return mean_speed / math.gamma(1.0 + 1.0 / k)


def hub_height_wind(site: SiteInputs, hub_height: float) -> dict:
    """Mean speed, Weibull C and k at hub height (k assumed height-independent)."""
    U = wind_speed_at_height(site, hub_height)
    return {"mean_speed": U, "C": weibull_scale(U, site.weibull_k), "k": site.weibull_k}
