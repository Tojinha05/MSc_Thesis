# =============================================================================
# run_mass_curves.py — Mass vs rotor diameter: scaling law, calculated and real
# =============================================================================
# For each component in COMPONENTS_TO_PLOT and each diameter approach, one chart:
#   - the scaling law curve through the calculated masses (baseline and every
#     reference turbine power, e.g. 10 -> 15 -> 22 MW)
#   - the real masses (02_upscaling/upscaling_parameters.yaml > REAL_RESULTS, plus the
#     baseline), joined by a dashed line
# Diameter approaches:
#   constant_specific_power: D from the power (SCALING.rotor_diameter_rule, as the model)
#   real_diameter:           D = the real rotor diameter of each reference turbine
# Saved to 06_outputs/fig_mass_curve_<component>_<approach>.png; a comparison
# table is printed.
#
# Run: python 05_run_model/run_mass_curves.py
# =============================================================================

import importlib
import os
import sys

import matplotlib
matplotlib.use("Agg")    # figures are only saved
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

# Repo root: to load 02_upscaling (folder name starts with a digit)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
up = importlib.import_module("02_upscaling.upscaling")

OUTPUT_DIR = os.path.join(ROOT, "06_outputs")
KG_PER_T = 1000.0
N_CURVE_POINTS = 200

COMPONENTS_TO_PLOT = ["1.1 Blades (Rotor)", "1.13 Tower"]
APPROACHES = {
    "constant_specific_power": "D from constant specific power",
    "real_diameter":           "real rotor diameters",
}

# Chart style (reference palette: categorical slots 1-2, light surface)
CALC_COLOR = "#2a78d6"    # scaling law and calculated masses
REAL_COLOR = "#eb6834"    # real reference turbines
SURFACE = "#fcfcfb"
INK, INK_2 = "#0b0b0b", "#52514e"
GRID = "#e4e3df"


# =============================================================================
# Data
# =============================================================================

def reference_turbines(inputs):
    """
    The baseline and every REAL_RESULTS turbine, by rated power.

    Returns:
        dict: {P_MW: {"name", "D_m", "masses": {component: kg or None}}}
    """
    base = inputs["BASELINE"]
    refs = {base["power_kW"] / up.KW_PER_MW: {
        "name": "baseline", "D_m": base["rotor_diameter_m"],
        "masses": {c: m for g in inputs["COMPONENTS"].values() for c, m in g.items()},
    }}
    for name, ref in inputs.get("REAL_RESULTS", {}).items():
        refs[float(ref["rated_power_MW"])] = {
            "name": name, "D_m": ref["rotor_diameter_m"],
            "masses": {c: m for g in ref["components"].values() for c, m in g.items()},
        }
    return dict(sorted(refs.items()))


def diameter(P_MW, approach, refs, inputs):
    """
    Rotor diameter (m) at P_MW: from SCALING.rotor_diameter_rule, or the real
    diameters of the reference turbines (linear in P between them).
    """
    if approach == "constant_specific_power":
        return up.size_variables(P_MW, inputs)["D_m"]
    powers = list(refs)
    return float(np.interp(P_MW, powers, [refs[P]["D_m"] for P in powers]))


def calculated_mass(component, P_MW, approach, refs, inputs):
    """Mass (kg) of one component at P_MW from its scaling law, with the approach's diameter."""
    comp = next(c for c in up.component_list(inputs) if c["name"] == component)
    sv = up.size_variables(P_MW, inputs, D_m=diameter(P_MW, approach, refs, inputs))
    return up.evaluate_rule(comp["law"], comp["m0_kg"], sv, up.baseline_size_variables(inputs), inputs)


def comparison(component, approach, refs, inputs):
    """
    Calculated vs real at every reference power (also the ones without a real mass).

    Returns:
        DataFrame: P_MW, D_calc_m, mass_calc_t, D_real_m, mass_real_t, difference_pct
    """
    rows = []
    for P, ref in refs.items():
        real = ref["masses"].get(component)
        calc = calculated_mass(component, P, approach, refs, inputs)
        rows.append({
            "P_MW":           P,
            "D_calc_m":       diameter(P, approach, refs, inputs),
            "mass_calc_t":    calc / KG_PER_T,
            "D_real_m":       ref["D_m"],
            "mass_real_t":    real / KG_PER_T if real is not None else None,
            "difference_pct": (calc / real - 1) * 100 if real else None,
        })
    return pd.DataFrame(rows)


# =============================================================================
# Figure
# =============================================================================

def _label(ax, x, y, text, above, left=False):
    """Point label above or below the point, to its right (or left)."""
    ax.annotate(text, (x, y), textcoords="offset points", xytext=(-9 if left else 9, 7 if above else -7),
                ha="right" if left else "left", va="bottom" if above else "top", fontsize=9, color=INK)


def plot_mass_curve(component, approach, refs, inputs):
    """One chart: law curve through the calculated masses, real masses joined by a dashed line."""
    table = comparison(component, approach, refs, inputs)
    P_curve = np.linspace(min(refs), max(refs), N_CURVE_POINTS)
    D_curve = [diameter(P, approach, refs, inputs) for P in P_curve]
    m_curve = [calculated_mass(component, P, approach, refs, inputs) / KG_PER_T for P in P_curve]
    law = next(c for c in up.component_list(inputs) if c["name"] == component)["law"]
    real = table.dropna(subset=["mass_real_t"]).sort_values("D_real_m")

    fig, ax = plt.subplots(figsize=(8.5, 5.8))
    fig.patch.set_facecolor(SURFACE)
    ax.set_facecolor(SURFACE)
    ax.plot(D_curve, m_curve, color=CALC_COLOR, linewidth=2, zorder=2,
            label=f"Scaling law (m ∝ {law['driver']}^{law['exponent']:g}), calculated")
    ax.plot(real["D_real_m"], real["mass_real_t"], color=REAL_COLOR, linewidth=2, linestyle="--",
            zorder=2, label="Real turbines")
    ax.scatter(table["D_calc_m"], table["mass_calc_t"], s=70, color=CALC_COLOR,
               edgecolor=SURFACE, linewidth=2, zorder=4)
    ax.scatter(real["D_real_m"], real["mass_real_t"], s=70, color=REAL_COLOR,
               edgecolor=SURFACE, linewidth=2, zorder=3)

    for _, r in table.iterrows():
        name = refs[r["P_MW"]]["name"]
        if name == "baseline":
            _label(ax, r["D_calc_m"], r["mass_calc_t"], f"{r['P_MW']:g} MW baseline\n{r['mass_calc_t']:,.1f} t", False)
            continue
        has_real = pd.notna(r["mass_real_t"])
        calc_above = not has_real or r["mass_calc_t"] >= r["mass_real_t"]
        _label(ax, r["D_calc_m"], r["mass_calc_t"],
               f"{r['P_MW']:g} MW calculated\n{r['mass_calc_t']:,.1f} t", calc_above)
        if has_real:
            # The smallest turbine's real label goes left, away from the lines rising to the right
            _label(ax, r["D_real_m"], r["mass_real_t"],
                   f"{name} real\n{r['mass_real_t']:,.1f} t ({r['difference_pct']:+.0f} %)", not calc_above,
                   left=r["P_MW"] == table["P_MW"].min())

    ax.set_title(f"{component}: mass vs rotor diameter\n{APPROACHES[approach]}",
                 fontsize=12, fontweight="bold", color=INK, loc="left")
    ax.set_xlabel("Rotor diameter (m)", color=INK_2)
    ax.set_ylabel("Mass per turbine (t)", color=INK_2)
    ax.tick_params(colors=INK_2)
    ax.grid(color=GRID, linewidth=0.8, zorder=0)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    # Room for the point labels on both sides, above and below
    x_lo, x_hi = ax.get_xlim()
    ax.set_xlim(x_lo - (x_hi - x_lo) * 0.16, x_hi + (x_hi - x_lo) * 0.16)
    y_lo, y_hi = ax.get_ylim()
    ax.set_ylim(y_lo - (y_hi - y_lo) * 0.12, y_hi + (y_hi - y_lo) * 0.08)
    ax.legend(frameon=False, loc="upper left", labelcolor=INK)
    fig.tight_layout()
    return fig, table


# =============================================================================
# Run
# =============================================================================

def calculated_size_inputs(inputs):
    """
    The inputs with the calculated size rules: the curves run through powers
    that have no reference turbine, and the diameter of each approach is set
    by diameter().
    """
    scaling = {**inputs["SCALING"], "rotor_diameter_rule": "constant_specific_power",
               "hub_height_rule": "constant_tip_clearance", "rated_wind_speed_rule": "constant"}
    return {**inputs, "SCALING": scaling}


def main():
    inputs = calculated_size_inputs(up.load_turbine_inputs())
    refs = reference_turbines(inputs)
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    pd.set_option("display.width", 200)

    for component in COMPONENTS_TO_PLOT:
        name = component.split(" ", 1)[1].split(" (")[0].lower().replace(" ", "_")
        for approach, title in APPROACHES.items():
            fig, table = plot_mass_curve(component, approach, refs, inputs)
            path = os.path.join(OUTPUT_DIR, f"fig_mass_curve_{name}_{approach}.png")
            fig.savefig(path, dpi=150, facecolor=SURFACE)
            plt.close(fig)
            print(f"\n{component} - {title}")
            print(table.to_string(index=False, float_format=lambda v: f"{v:,.1f}", na_rep="n/a"))
            print(f"[OK] Wrote {os.path.relpath(path, ROOT)}")


if __name__ == "__main__":
    main()
