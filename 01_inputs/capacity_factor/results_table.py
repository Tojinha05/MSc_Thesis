"""
results_table.py — clean summary table of the capacity factor results.

One column per turbine, rows grouped by topic, units in the row labels,
capacity factors and losses in %.
"""
import os
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# (section, row label, column in run_case output, scale factor, decimals)
ROWS = [
    ("Turbine", "Rated power [MW]", "rated_power_MW", 1, 1),
    ("Turbine", "Rotor diameter [m]", "rotor_diameter_m", 1, 0),
    ("Turbine", "Hub height [m]", "hub_height_m", 1, 0),
    ("Turbine", "Specific power [W/m²]", "specific_power_W_m2", 1, 0),
    ("Wind", "Mean wind speed at hub [m/s]", "hub_mean_speed_m_s", 1, 2),
    ("Wind", "Rated wind speed [m/s]", "rated_wind_speed_m_s", 1, 2),
    ("Capacity factor", "Gross CF, single turbine [%]", "cf_turbine_gross", 100, 1),
    ("Capacity factor", "Wake loss [%]", "wake_loss", 100, 1),
    ("Capacity factor", "Electrical loss [%]", "electrical_loss", 100, 1),
    ("Capacity factor", "Availability loss [%]", "availability_loss", 100, 1),
    ("Capacity factor", "Net CF, farm [%]", "cf_farm_net", 100, 1),
    ("Farm", "Number of turbines [-]", "n_turbines", 1, 0),
    ("Farm", "Installed farm capacity [MW]", "farm_capacity_MW", 1, 1),
    ("Energy", "Net AEP per turbine [GWh/yr]", "aep_net_turbine_MWh", 1e-3, 1),
    ("Energy", "Net AEP farm [GWh/yr]", "aep_net_farm_GWh", 1, 0),
]

HIGHLIGHT = "Net CF, farm [%]"


def summary_table(df: pd.DataFrame) -> pd.DataFrame:
    """Rows = quantities (section, label), columns = turbines, values rounded."""
    data = {}
    for _, r in df.iterrows():
        data[r["turbine"]] = [round(r[col] * scale, dec) for _, _, col, scale, dec in ROWS]
    index = pd.MultiIndex.from_tuples([(s, label) for s, label, *_ in ROWS], names=["Section", "Quantity"])
    return pd.DataFrame(data, index=index)


def format_value(value: float, decimals: int) -> str:
    return f"{value:,.{decimals}f}"


def print_summary(table: pd.DataFrame) -> None:
    label_w = max(len(label) for _, label, *_ in ROWS) + 2
    col_w = max(12, max(len(c) for c in table.columns) + 2)
    line = "-" * (label_w + col_w * len(table.columns))

    print(line)
    print(f"{'':<{label_w}}" + "".join(f"{c:>{col_w}}" for c in table.columns))
    print(line)
    section = None
    for (sec, label), (_, _, _, _, dec) in zip(table.index, ROWS):
        if sec != section:
            if section is not None:
                print()
            print(sec.upper())
            section = sec
        values = "".join(f"{format_value(v, dec):>{col_w}}" for v in table.loc[(sec, label)])
        print(f"  {label:<{label_w - 2}}{values}")
    print(line)


def save_summary_png(table: pd.DataFrame, out_dir: str, filename: str = "capacity_factor_table.png") -> str:
    cell_text, row_labels, row_kinds = [], [], []
    section = None
    for (sec, label), (_, _, _, _, dec) in zip(table.index, ROWS):
        if sec != section:
            cell_text.append([""] * len(table.columns))
            row_labels.append(sec)
            row_kinds.append("section")
            section = sec
        cell_text.append([format_value(v, dec) for v in table.loc[(sec, label)]])
        row_labels.append("   " + label)
        row_kinds.append("highlight" if label == HIGHLIGHT else "data")

    fig, ax = plt.subplots(figsize=(3.2 + 1.9 * len(table.columns), 0.32 * len(cell_text) + 0.8))
    ax.axis("off")
    tab = ax.table(cellText=cell_text, rowLabels=row_labels, colLabels=list(table.columns),
                   cellLoc="center", rowLoc="left", loc="center")
    tab.auto_set_font_size(False)
    tab.set_fontsize(9)
    tab.scale(1, 1.35)

    for (i, j), cell in tab.get_celld().items():
        cell.set_edgecolor("#d0d0d0")
        if i == 0:  # header row
            cell.set_facecolor("#1f4e79")
            cell.get_text().set_color("white")
            cell.get_text().set_weight("bold")
            continue
        kind = row_kinds[i - 1]
        if kind == "section":
            cell.set_facecolor("#dde6f0")
            cell.get_text().set_weight("bold")
        elif kind == "highlight":
            cell.set_facecolor("#fff2cc")
            cell.get_text().set_weight("bold")
        if j == -1:
            cell.set_text_props(ha="left")

    fig.tight_layout()
    fig.suptitle("Capacity factor results", fontweight="bold", y=0.97)
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, filename)
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    return path
