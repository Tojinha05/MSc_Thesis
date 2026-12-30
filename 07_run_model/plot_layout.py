# =============================================================================
# plot_layout.py — Farm layout image (turbines, offshore substation, array cable strings)
# =============================================================================
# ADDED 2026-12-27. Reads 03_intermediate_results/orbit_layout_<P>MW.csv of every size (positions in km,
# string, order and cable type per section, written by run_waves.py) and the LAYOUT block of
# export_from_orbit.yaml (dominant wind direction), and draws one panel per turbine size:
# array cable sections coloured (and widened) by conductor size, cable crossings marked
# (layout_setup.cable_crossings). Output: 08_outputs/farm_layouts.png
# Run: python 07_run_model/plot_layout.py (after run_waves.py)
# =============================================================================

import math
import os
import re
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
import pandas as pd
import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "04_BOS (Waves)", "thesis"))
import layout_setup as ls   # noqa: E402

LAYOUT_FILE = os.path.join(ROOT, "03_intermediate_results", "orbit_layout_{P:g}MW.csv")
ORBIT_EXPORT = os.path.join(ROOT, "03_intermediate_results", "export_from_orbit.yaml")
OUT_FILE = os.path.join(ROOT, "08_outputs", "farm_layouts.png")
PANEL_COLUMNS = 3      # CHANGED 2026-12-27: one panel per turbine size in export_from_orbit.yaml (was 15 + 22 MW)

# Colours (dataviz reference palette): cable size is ordered -> one blue ramp, light -> dark
# (ordinal; the ramp is sampled between steps 250 and 700, never lighter than 250 on white);
# text and markers in the text inks
RAMP_ENDS = ["#84b9f3", "#338ced", "#1b64be", "#0e3d7e"]   # steps 250, 400, 550, 700
TEXT_PRIMARY, TEXT_SECONDARY, GRID = "#191919", "#666666", "#e6e6e6"
CRITICAL = "#dc3c3d"                                      # status colour: cable crossing


def conductor_mm2(cable_type):
    return int(re.search(r"_(\d+)mm_", str(cable_type)).group(1))


def crossing_point(a1, b1, a2, b2):
    """Intersection of two crossing sections; midpoint of the overlap if they are collinear."""
    d = (b1[0] - a1[0]) * (b2[1] - a2[1]) - (b1[1] - a1[1]) * (b2[0] - a2[0])
    if abs(d) < 1e-12:
        pts = sorted([a1, b1, a2, b2])
        return ((pts[1][0] + pts[2][0]) / 2, (pts[1][1] + pts[2][1]) / 2)
    t = ((a2[0] - a1[0]) * (b2[1] - a2[1]) - (a2[1] - a1[1]) * (b2[0] - a2[0])) / d
    return (a1[0] + t * (b1[0] - a1[0]), a1[1] + t * (b1[1] - a1[1]))


def main():
    exports = yaml.safe_load(open(ORBIT_EXPORT, encoding="utf-8"))
    sizes = sorted(float(k.split()[0]) for k in exports if k.endswith(" MW") and os.path.exists(
        LAYOUT_FILE.format(P=float(k.split()[0]))))
    layouts = {P: pd.read_csv(LAYOUT_FILE.format(P=P)) for P in sizes}
    used = sorted({conductor_mm2(c) for df in layouts.values() for c in df["cable_type"].dropna()})
    ramp = LinearSegmentedColormap.from_list("cable", RAMP_ENDS)
    colour = {s: ramp(i / max(len(used) - 1, 1)) for i, s in enumerate(used)}
    width = {s: 1.4 + 0.5 * i for i, s in enumerate(used)}

    # Same scale in every panel (km), so the spacing can be compared
    span = max(max(df["longitude"].max(), df["latitude"].max()) for df in layouts.values()) + 1.0

    n_cross = 0
    cols = min(PANEL_COLUMNS, len(sizes))
    rows = math.ceil(len(sizes) / cols)
    fig, axes = plt.subplots(rows, cols, figsize=(5.6 * cols, 5.9 * rows + 0.6), dpi=170, squeeze=False)
    axes = axes.ravel()
    for ax in axes[len(sizes):]:
        ax.set_visible(False)
    for ax, P in zip(axes, sizes):
        df = layouts[P]
        block = exports[f"{P:g} MW"]
        info = block.get("LAYOUT", {})
        oss = df[df["id"] == df["substation_id"]].iloc[0]
        t = df[df["id"] != df["substation_id"]]

        # Cable sections: substation -> order 0 -> order 1 ... (cable of the section ending at each turbine)
        for _, g in t.groupby("string"):
            prev = (oss["longitude"], oss["latitude"])
            for _, r in g.sort_values("order").iterrows():
                here = (r["longitude"], r["latitude"])
                s = conductor_mm2(r["cable_type"])
                ax.plot([prev[0], here[0]], [prev[1], here[1]], color=colour[s], lw=width[s],
                        solid_capstyle="round", zorder=2)
                prev = here
            # string number, selectively: next to the last turbine of the string
            last = g.sort_values("order").iloc[-1]
            ax.annotate(f"S{int(last['string'])}", (last["longitude"], last["latitude"]),
                        xytext=(6, 6), textcoords="offset points", fontsize=7.5, color=TEXT_SECONDARY, zorder=6,
                        bbox=dict(boxstyle="round,pad=0.1", fc="white", ec="none", alpha=0.85))

        # Turbines (dots with a white ring) and substation (square)
        ax.scatter(t["longitude"], t["latitude"], s=46, color=TEXT_PRIMARY, edgecolor="white",
                   linewidth=1.5, zorder=3)
        ax.scatter([oss["longitude"]], [oss["latitude"]], s=120, marker="s", color="white",
                   edgecolor=TEXT_PRIMARY, linewidth=2, zorder=4)
        ax.annotate("OSS", (oss["longitude"], oss["latitude"]), xytext=(-12, 10), ha="right",
                    textcoords="offset points", fontsize=8, color=TEXT_PRIMARY, zorder=6,
                    bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.9))

        # Cable crossings (layout_setup check), marked with ring + label
        sec = {(s_, o_): (a, b) for s_, o_, a, b in ls.cable_sections(df)}
        crossings = ls.cable_crossings(df)
        n_cross += len(crossings)
        for (k1, k2) in crossings:
            x, y = crossing_point(*sec[k1], *sec[k2])
            ax.scatter([x], [y], s=260, facecolor="none", edgecolor=CRITICAL, linewidth=2, zorder=5)
            ax.annotate(f"crossing (S{k1[0]})", (x, y), xytext=(10, 8), textcoords="offset points",
                        fontsize=8, color=TEXT_PRIMARY, zorder=6,
                        bbox=dict(boxstyle="round,pad=0.2", fc="white", ec=CRITICAL, lw=1))
        # Cables over a turbine (counted as crossings, ADDED 2026-12-30, user), same marking
        over = ls.cables_over_turbines(df)
        n_cross += len(over)
        for (k1, turbine, (x, y)) in over:
            ax.scatter([x], [y], s=260, facecolor="none", edgecolor=CRITICAL, linewidth=2, zorder=5)
            ax.annotate(f"over {turbine} (S{k1[0]})", (x, y), xytext=(10, 8), textcoords="offset points",
                        fontsize=8, color=TEXT_PRIMARY, zorder=6,
                        bbox=dict(boxstyle="round,pad=0.2", fc="white", ec=CRITICAL, lw=1))

        # Dominant wind direction (arrow pointing downwind, in the upper-left corner)
        wd = info.get("wind_from_deg")
        if wd is not None:
            th = math.radians(wd)
            cx, cy, L = 1.3, span - 1.3, 0.9
            ax.annotate("", xy=(cx - L * math.sin(th) / 2, cy - L * math.cos(th) / 2),
                        xytext=(cx + L * math.sin(th) / 2, cy + L * math.cos(th) / 2),
                        arrowprops=dict(arrowstyle="-|>", color=TEXT_PRIMARY, lw=1.6))
            ax.text(cx + 0.75, cy, f"Dominant wind\nfrom {wd:.0f}°", fontsize=8, color=TEXT_SECONDARY, va="center")

        a = block["ARRAY_CABLES"]
        ax.set_title(f"{P:g} MW: {len(t)} turbines, {a['num_strings']} strings\n"
                     f"{a['total_length_km']:.1f} km array cable, "
                     f"spacing {info.get('spacing_km', float('nan')):.2f} km "
                     f"({info.get('spacing_D', float('nan')):.1f} D)",
                     fontsize=10, color=TEXT_PRIMARY, loc="left")
        ax.set_xlim(0, span)
        ax.set_ylim(0, span)
        ax.set_aspect("equal")
        ax.set_xlabel("East (km)", fontsize=9, color=TEXT_SECONDARY)
        ax.set_ylabel("North (km)", fontsize=9, color=TEXT_SECONDARY)
        ax.tick_params(colors=TEXT_SECONDARY, labelsize=8)
        ax.grid(color=GRID, lw=0.6, zorder=0)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color(GRID)

    # One legend for all panels: cable size (and the marks)
    handles = [plt.Line2D([], [], color=colour[s], lw=width[s], label=f"{s} mm² (132 kV)") for s in used]
    handles += [plt.Line2D([], [], ls="", marker="o", ms=7, color=TEXT_PRIMARY, mec="white", label="Turbine"),
                plt.Line2D([], [], ls="", marker="s", ms=8, mfc="white", mec=TEXT_PRIMARY, mew=2,
                           label="Offshore substation (OSS)")]
    if n_cross:
        handles.append(plt.Line2D([], [], ls="", marker="o", ms=11, mfc="none", mec=CRITICAL, mew=2,
                                  label="Cable crossing"))
    fig.legend(handles=handles, loc="lower center", ncol=min(len(handles), 6), frameon=False, fontsize=8.5,
               labelcolor=TEXT_PRIMARY, bbox_to_anchor=(0.5, 0.0))
    fig.suptitle("Thesis farm layout and array cable strings (Cazzaro et al. 2020 sweep, 5 turbines per string)",
                 fontsize=12, color=TEXT_PRIMARY, x=0.06, ha="left")
    fig.tight_layout(rect=(0, 0.07 if len(handles) > 6 else 0.04, 1, 0.97), h_pad=3.0)
    os.makedirs(os.path.dirname(OUT_FILE), exist_ok=True)
    fig.savefig(OUT_FILE, facecolor="white")
    print(f"[OK] {os.path.relpath(OUT_FILE, ROOT)}")


if __name__ == "__main__":
    main()
