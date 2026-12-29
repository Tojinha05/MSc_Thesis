# =============================================================================
# plot_results.py — Main results of every turbine size, as a table and as charts
# =============================================================================
# ADDED 2026-12-27 (six sizes 15, 18, 20, 22, 25, 30 MW: 02_upscaling/upscaling_parameters.yaml >
# UPSCALE_TO_MW). Reads, for every size that has been run:
#   03_intermediate_results/technical_output_<P>MW.py   (turbines, energy, CAPEX/OPEX inputs)
#   03_intermediate_results/export_from_waves.yaml      (wake loss)
#   03_intermediate_results/export_from_orbit.yaml      (installation time, array cable length, WTIV)
#   06_economic (CAPEX, OPEX, LCOE) and the LCA module (GWP100, all life stages; needs the
#   ecoinvent file, git-ignored; --no-lca skips it)
# Writes:
#   08_outputs/results_by_size.csv   one row per size (the table behind the charts)
#   08_outputs/results_by_size.png   one small chart per result against the rated power
# Run: python 07_run_model/plot_results.py [--no-lca]   (after run_costs.py)
# =============================================================================

import argparse
import contextlib
import importlib
import io
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [ROOT, HERE, os.path.join(ROOT, "05_environmental")]
costs = importlib.import_module("06_economic.costs")

RESULTS = os.path.join(ROOT, "03_intermediate_results")
OUT_DIR = os.path.join(ROOT, "08_outputs")
OUT_CSV = os.path.join(OUT_DIR, "results_by_size.csv")
OUT_PNG = os.path.join(OUT_DIR, "results_by_size.png")
LCA_STAGES = ["Materials", "Manufacturing", "Transport", "Installation", "Operation and Maintenance",
              "Decommissioning", "End of life"]   # Transport ADDED 2026-12-29 (T1)

# Colours (dataviz reference palette): one series per chart -> one hue; text in the text inks
SERIES = "#1b64be"
TEXT_PRIMARY, TEXT_SECONDARY, GRID = "#191919", "#666666", "#e6e6e6"

# (column, chart title, number format)
CHARTS = [
    ("Turbines",                         "Turbines in the farm",            "{:.0f}"),
    ("Wake loss (%)",                    "Wake loss (%)",                   "{:.1f}"),
    ("Net capacity factor (%)",          "Net capacity factor (%)",         "{:.1f}"),
    ("Installation (days)",              "Installation time (days)",        "{:.0f}"),
    ("CAPEX (EUR/kW)",                   "CAPEX (EUR 2025 / kW)",           "{:,.0f}"),
    ("OPEX (EUR/kW/yr)",                 "OPEX (EUR 2025 / kW / year)",     "{:.1f}"),
    ("LCOE (EUR/MWh)",                   "LCOE (EUR 2025 / MWh)",           "{:.1f}"),
    ("GWP100 (g CO2-eq/kWh)",            "GWP100 (g CO2-eq / kWh)",         "{:.2f}"),
]


def _load(name):
    return yaml.safe_load(open(os.path.join(RESULTS, f"{name}.yaml"), encoding="utf-8"))


def lca_per_size(techs):
    """GWP100 per size: whole farm (t CO2-eq) and per kWh (g), all life stages (lca_runner)."""
    import lca_runner as lr
    cwd = os.getcwd()
    os.chdir(HERE)                                   # the LCA module reads its inputs relative to 07_run_model
    try:
        db, _ = lr.load_ecoinvent(verbose=False)
        gwp = lr.gwp_label()
        out = {}
        for P, tech in techs.items():
            with contextlib.redirect_stdout(io.StringIO()):
                run = lr.run_lca(tech, db, LCA_STAGES, ["full_farm", "per_FU"])
            out[P] = {"GWP100 farm (t CO2-eq)": run["results"]["full_farm"]["grand_total"][gwp] / 1000.0,
                      "GWP100 (g CO2-eq/kWh)": run["results"]["per_FU"]["grand_total"][gwp] * 1000.0}
        return out
    finally:
        os.chdir(cwd)


def results_table(with_lca=True):
    """One row per rated power with the main results (DataFrame, index = P_MW)."""
    unit_costs = costs.load_unit_costs()
    techs = dict(sorted(costs.load_technical_outputs().items()))
    waves, orbit = _load("export_from_waves"), _load("export_from_orbit")
    gwp = lca_per_size(techs) if with_lca else {}
    rows = {}
    for P, t in techs.items():
        key = f"{P:g} MW"
        s = costs.farm_cost_summary(t, unit_costs)
        o = orbit[key]
        rows[P] = {
            "Turbines": t["N_TURBINES"],
            "Farm (MW)": t["TOTAL_FARM_SIZE_MW"],
            "Rotor diameter (m)": t["ROTOR_DIAMETER_M"],
            "WTIV": o["VESSELS"]["WTIV"]["file"] if "WTIV" in o.get("VESSELS", {}) else "",
            "Spacing (D)": o.get("LAYOUT", {}).get("spacing_D", float("nan")),
            "Array cables (km)": o["ARRAY_CABLES"]["total_length_km"],
            "Wake loss (%)": 100 * waves[key]["LOSSES"]["wake"],
            "Net capacity factor (%)": 100 * t["CAPACITY_FACTOR"],
            "Net energy (GWh/yr)": t["ENERGY_NET_KWH"] / t["LIFETIME_YEARS"] / 1e6,
            "Installation (days)": o["INSTALLATION"]["installation_time_days"],
            "CAPEX (EUR/kW)": s["capex_per_kW"],
            "OPEX (EUR/kW/yr)": s["opex_per_kW_year"],
            "LCOE (EUR/MWh)": costs.lcoe(t, unit_costs)["lcoe"],
            **gwp.get(P, {}),
        }
    df = pd.DataFrame(rows).T
    df.index.name = "P_MW"
    return df


def wtiv_change(df):
    """Rated power between which the WTIV changes (first change only), or None."""
    w = df["WTIV"].tolist()
    for i in range(1, len(w)):
        if w[i] != w[i - 1]:
            return (df.index[i - 1] + df.index[i]) / 2, w[i - 1], w[i]
    return None


def plot(df):
    charts = [c for c in CHARTS if c[0] in df.columns]
    cols = 4
    rows = -(-len(charts) // cols)
    fig, axes = plt.subplots(rows, cols, figsize=(4.1 * cols, 3.2 * rows + 0.5), dpi=170, squeeze=False)
    axes = axes.ravel()
    for ax in axes[len(charts):]:
        ax.set_visible(False)
    change = wtiv_change(df)
    x = df.index.astype(float)
    for ax, (col, title, fmt) in zip(axes, charts):
        y = df[col].astype(float)
        ax.plot(x, y, color=SERIES, lw=2, marker="o", ms=6, mec="white", mew=1.5, zorder=3)
        # Selective labels: first and last size only (the table holds every value)
        for xi, yi, ha in ((x[0], y.iloc[0], "left"), (x[-1], y.iloc[-1], "right")):
            ax.annotate(fmt.format(yi), (xi, yi), xytext=(0, 8), textcoords="offset points", ha=ha,
                        fontsize=8, color=TEXT_PRIMARY)
        if change:
            ax.axvline(change[0], color=TEXT_SECONDARY, lw=0.8, ls=":", zorder=1)
        ax.set_title(title, fontsize=9.5, color=TEXT_PRIMARY, loc="left")
        ax.set_xticks(x)
        ax.set_xticklabels([f"{p:g}" for p in x])
        ax.set_xlabel("Rated power (MW)", fontsize=8, color=TEXT_SECONDARY)
        lo, hi = y.min(), y.max()
        pad = (hi - lo) * 0.25 or abs(hi) * 0.05 or 1.0
        ax.set_ylim(lo - pad, hi + pad)
        ax.tick_params(colors=TEXT_SECONDARY, labelsize=8)
        ax.grid(axis="y", color=GRID, lw=0.6, zorder=0)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color(GRID)
    note = "Dotted line: installation vessel changes ({} up to {:g} MW, {} from {:g} MW).".format(
        change[1], df.index[df["WTIV"] == change[1]].max(), change[2], df.index[df["WTIV"] == change[2]].min()) \
        if change else ""
    fig.suptitle("Main results per turbine size (750 MW farm, whole turbines)", fontsize=12,
                 color=TEXT_PRIMARY, x=0.02, ha="left")
    if note:
        fig.text(0.02, 0.01, note, fontsize=8, color=TEXT_SECONDARY)
    fig.tight_layout(rect=(0, 0.03, 1, 0.96))
    fig.savefig(OUT_PNG, facecolor="white")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-lca", action="store_true", help="skip the LCA (no GWP chart)")
    args = parser.parse_args()
    os.makedirs(OUT_DIR, exist_ok=True)
    df = results_table(with_lca=not args.no_lca)
    df.to_csv(OUT_CSV, float_format="%.4f")
    plot(df)
    pd.set_option("display.width", 250)
    print(df.to_string(float_format=lambda v: f"{v:,.2f}"))
    print(f"[OK] {os.path.relpath(OUT_CSV, ROOT)}\n[OK] {os.path.relpath(OUT_PNG, ROOT)}")


if __name__ == "__main__":
    main()
