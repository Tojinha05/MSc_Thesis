"""
plots.py — power curves and hub-height Weibull distributions.
"""
import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from .power_curve import power_curve
from .wind_resource import hub_height_wind, weibull_pdf


def plot_power_curves(turbines, site, out_dir: str, filename: str = "power_curves.png") -> str:
    u = np.linspace(0, 32, 641)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.5))

    for t in turbines:
        pc = power_curve(t, u, site.air_density)
        ax1.plot(u, pc["p_el_kW"] / 1000.0, label=t.name)
        w = hub_height_wind(site, t.hub_height)
        ax2.plot(u, weibull_pdf(np.maximum(u, 1e-6), w["C"], w["k"]),
                 label=f'{t.name} (U={w["mean_speed"]:.2f} m/s)')

    ax1.set(xlabel="Wind speed at hub height [m/s]", ylabel="Electrical power [MW]", title="Generic power curves")
    ax2.set(xlabel="Wind speed at hub height [m/s]", ylabel="Probability density [-]", title="Weibull at hub height")
    for ax in (ax1, ax2):
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8)
    fig.tight_layout()

    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, filename)
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path
