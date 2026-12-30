# =============================================================================
# lca_runner.py — Run the LCA module (05_environmental/) for many turbine sizes
# =============================================================================
# Thin layer over the environmental module used by run_model.ipynb. It does the
# same steps as 05_environmental/lca_analysis.ipynb, for every rated power:
#   - load ecoinvent once, with an optional pickle cache in 05_environmental/.cache/
#   - codes: inputs/inventory_codes.yaml; masses: build_inventory_masses(tech)
#   - merge_inventories / calculate_impacts / aggregate_by_stage per scope
#   - tidy result tables (long results, summary, not-assessed list)
# Life stages run: those passed by the caller (notebook: the ticked life stages);
# default Materials.
# =============================================================================

import contextlib
import io
import os
import pickle

import pandas as pd
import yaml

import lca_engine
from lca_engine import (
    load_ecoinvent_database, resolve_emission_factors, merge_inventories,
    calculate_impacts, aggregate_by_stage, IMPACT_COLUMNS, PROCESS_NAME_COLUMN,
)
from inventory_masses import (build_inventory_masses, leaf_material, turbine_components, TURBINE_KEY,
                             MATERIAL_DENSITY_KG_PER_M3)


ENV_DIR = os.path.dirname(os.path.abspath(lca_engine.__file__))      # 05_environmental/
INVENTORY_CODES_FILE = os.path.join(ENV_DIR, "inputs", "inventory_codes.yaml")
CACHE_FILE = os.path.join(ENV_DIR, ".cache", "ecoinvent_db.pkl")

DEFAULT_STAGES = ["Materials"]
DEFAULT_SCOPES = ["per_turbine", "full_farm", "per_FU"]

KG_PER_T = 1000.0
G_PER_KG = 1000.0


def gwp_label():
    """Label of the GWP100 impact category (the first in IMPACT_COLUMNS), e.g. 'GWP100 (kg CO2-Eq)'."""
    return list(IMPACT_COLUMNS.keys())[0]


# ADDED 2026-12-30 (user, task E1): more impact indicators and normalization (config.yaml)
def impact_labels():
    """All impact labels of config.yaml > IMPACT_COLUMNS (GWP100 first)."""
    return list(IMPACT_COLUMNS.keys())


def impact_groups():
    """{method group: [labels]} from IMPACT_COLUMNS > group (e.g. 'IMPACT World+', 'ReCiPe 2016')."""
    groups = {}
    for label, d in IMPACT_COLUMNS.items():
        groups.setdefault(d.get("group", d["method"]), []).append(label)
    return groups


def impact_unit(label):
    """Unit of an impact label (IMPACT_COLUMNS > unit)."""
    return IMPACT_COLUMNS[label]["unit"]


def normalization_factors():
    """{label: {'factor': float, 'set': str}} from config.yaml > NORMALIZATION_FACTORS (PLACEHOLDER values)."""
    return lca_engine._cfg.get("NORMALIZATION_FACTORS") or {}


def load_inventory_codes():
    """INVENTORY_CODES from 05_environmental/inputs/inventory_codes.yaml (as in lca_analysis.ipynb)."""
    with open(INVENTORY_CODES_FILE, encoding="utf-8") as f:
        return yaml.safe_load(f)


# =============================================================================
# Ecoinvent database (load once, cached)
# =============================================================================

def ecoinvent_file():
    """Absolute path of the ecoinvent file configured in config.yaml."""
    return lca_engine.ECOINVENT_FILE


def ecoinvent_available():
    """True if the ecoinvent Excel file is present."""
    return os.path.exists(ecoinvent_file())


def _file_signature(path):
    """Size and modification time, used to detect a stale cache."""
    st = os.stat(path)
    # CHANGED 2026-12-30 (task E1): the impact columns are part of the signature, so the cache is
    # rebuilt when IMPACT_COLUMNS changes (it only holds the columns of the config it was made with)
    return {"file": os.path.basename(path), "size": st.st_size, "mtime": st.st_mtime,
            "impacts": {k: {f: v[f] for f in ("method", "category", "indicator", "unit")}
                        for k, v in IMPACT_COLUMNS.items()}}


def load_ecoinvent(use_cache=True, verbose=True):
    """
    Load the ecoinvent database once. The first load reads the ~190 MB Excel
    (several minutes) and writes a pickle cache to 05_environmental/.cache/
    (gitignored, derived from the proprietary file). Later loads use the cache
    as long as the Excel file is unchanged.

    Returns:
        tuple: (db dict, number of processes)
    Raises:
        FileNotFoundError: if the ecoinvent file is missing
    """
    path = ecoinvent_file()
    if not os.path.exists(path):
        raise FileNotFoundError(f"Ecoinvent database not found: '{path}'")
    signature = _file_signature(path)

    if use_cache and os.path.exists(CACHE_FILE):
        with open(CACHE_FILE, "rb") as f:
            cached = pickle.load(f)
        if cached.get("meta") == signature:
            if verbose:
                print(f"[OK] Ecoinvent loaded from cache ({cached['n']} processes).")
            return cached["db"], cached["n"]
        if verbose:
            print("[WARNING] Ecoinvent cache is stale — reloading the Excel file.")

    if verbose:
        print("Loading ecoinvent database from Excel (this takes several minutes)...")
    # The engine prints [DEBUG] lines while locating impact columns; keep them out of the console
    with contextlib.redirect_stdout(io.StringIO()):
        db, n = load_ecoinvent_database()
    if use_cache:
        os.makedirs(os.path.dirname(CACHE_FILE), exist_ok=True)
        with open(CACHE_FILE, "wb") as f:
            pickle.dump({"meta": signature, "db": db, "n": n}, f, protocol=pickle.HIGHEST_PROTOCOL)
    if verbose:
        print(f"[OK] Ecoinvent loaded from Excel ({n} processes).")
    return db, n


# =============================================================================
# Run the engine for one technical output
# =============================================================================

def run_lca(tech, ecoinvent_db, stages=None, scopes=None, codes=None, quiet=True):
    """
    Build the masses for one technical output and run the engine for each scope.

    Args:
        tech (dict): technical_output values for one rated power
        ecoinvent_db (dict): output of load_ecoinvent()
        stages (list): life stages (default Materials)
        scopes (list): scopes (default per_turbine, full_farm, per_FU)
        codes (dict): INVENTORY_CODES (default: load inventory_codes.yaml)
        quiet (bool): capture the engine's per-item [SKIPPED]/[WARNING] prints

    Returns:
        dict: tech, codes, masses, resolved_efs, results {scope: aggregated},
              engine_log (captured text), stages, scopes
    """
    stages = stages or DEFAULT_STAGES
    scopes = scopes or DEFAULT_SCOPES
    codes  = codes or load_inventory_codes()
    masses = build_inventory_masses(tech)

    log = io.StringIO()
    # Zeroed non-turbine entries make the engine print one line each; capture them
    with contextlib.redirect_stdout(log) if quiet else contextlib.nullcontext():
        resolved_efs = resolve_emission_factors(codes, stages, ecoinvent_db)
        results = {}
        for scope in scopes:
            merged = merge_inventories(codes, masses, stages, scope)
            impact_results = calculate_impacts(merged, resolved_efs)
            results[scope] = aggregate_by_stage(impact_results)

    return {
        "tech": tech, "codes": codes, "masses": masses, "resolved_efs": resolved_efs,
        "results": results, "engine_log": log.getvalue(), "stages": stages, "scopes": scopes,
    }


def engine_log_summary(run):
    """One-line count of the engine messages captured during run_lca()."""
    lines = [l for l in run["engine_log"].splitlines() if l.strip()]
    skipped_zero = sum("quantity is zero" in l for l in lines)
    qty_none     = sum("Quantity is None" in l for l in lines)
    missing_uid  = sum("not in database" in l or "not found in ecoinvent" in l for l in lines)
    other        = len(lines) - skipped_zero - qty_none - missing_uid
    return (f"engine messages: {skipped_zero} zero-quantity items skipped, "
            f"{qty_none} items without a value for this scope, "
            f"{missing_uid} missing UIDs, {other} other")


# =============================================================================
# Turbine leaves (codes + masses)
# =============================================================================

def turbine_leaves(codes, masses):
    """
    Materials > '1. Wind Turbine' leaves with their UID and mass.

    The material is read from the leaf name (e.g. '1.2.7.1 Bedplate Steel' →
    Steel); '<code>.x' leaves (mass not read by a material leaf) get ''.

    Returns:
        list of dict: lca_component, leaf, material, uid, kg_per_turbine, kg_farm
    """
    rows = []
    # CHANGED 2026-12-17: the turbine block is grouped (1.1 Rotor / 1.2 Nacelle / 1.3 Tower)
    turbine_codes = turbine_components(codes["Materials"][TURBINE_KEY])
    for lca_component, leaves in turbine_components(masses["Materials"][TURBINE_KEY]).items():
        for leaf, entry in leaves.items():
            material = leaf_material(lca_component, leaf) or ""
            # ADDED 2026-12-15: leaves in m3 (balsa: process per m3) back to kg with their density
            kg = MATERIAL_DENSITY_KG_PER_M3.get(material, 1.0) if entry["per_turbine"][1] == "m3" else 1.0
            rows.append({
                "lca_component":  lca_component,
                "leaf":           leaf,
                "material":       material,
                "uid":            turbine_codes[lca_component][leaf],
                "kg_per_turbine": entry["per_turbine"][0] * kg,
                "kg_farm":        entry["full_farm"][0] * kg,
            })
    return rows


# =============================================================================
# Result tables
# =============================================================================

def results_long(run, P_MW):
    """
    One row per scope × component with a valid impact.

    Returns:
        DataFrame: P_MW, scope, life_stage, lca_component, material,
                   component_name, path, quantity, unit, ef_kgCO2e_per_unit, gwp_kgCO2e,
                   + one column per impact label (impact_labels(), own unit)
    """
    leaves = {l["leaf"]: l for l in turbine_leaves(run["codes"], run["masses"])}
    gwp = gwp_label()

    rows = []
    for scope, agg in run["results"].items():
        for comp in agg["by_component"]:
            name = comp["component_name"]
            if comp["life_stage"] == "Materials" and name in leaves:
                lca_component, material = leaves[name]["lca_component"], leaves[name]["material"]
            else:
                lca_component, material = comp["path"].split(" > ")[0], ""
            rows.append({
                "P_MW":               P_MW,
                "scope":              scope,
                "life_stage":         comp["life_stage"],
                "lca_component":      lca_component,
                "material":           material,
                "component_name":     name,
                "path":               comp["path"],
                "quantity":           comp["quantity"],
                "unit":               comp["unit"],
                "ef_kgCO2e_per_unit": run["resolved_efs"][comp["process_code"]][gwp],
                "gwp_kgCO2e":         comp[gwp],
                # ADDED 2026-12-30 (task E1): every impact of IMPACT_COLUMNS, in its own unit
                **{label: comp.get(label, 0.0) for label in impact_labels()},
            })
    return pd.DataFrame(rows)


def not_assessed_df(tech, P_MW, codes=None, masses=None):
    """
    Turbine leaves with mass > 0 and a null UID in inventory_codes.yaml: they
    are in the inventory but the engine skips them.

    Returns:
        DataFrame: P_MW, lca_component, leaf, material, kg_per_turbine,
                   kg_farm, pct_of_turbine_mass
    """
    codes  = codes or load_inventory_codes()
    masses = masses or build_inventory_masses(tech)
    leaves = turbine_leaves(codes, masses)
    total  = sum(l["kg_per_turbine"] for l in leaves)
    rows = [{
        "P_MW":                P_MW,
        "lca_component":       l["lca_component"],
        "leaf":                l["leaf"],
        "material":            l["material"],
        "kg_per_turbine":      l["kg_per_turbine"],
        "kg_farm":             l["kg_farm"],
        "pct_of_turbine_mass": l["kg_per_turbine"] / total * 100 if total else 0.0,
    } for l in leaves if l["uid"] is None and l["kg_per_turbine"] > 0]
    return pd.DataFrame(rows, columns=["P_MW", "lca_component", "leaf", "material",
                                       "kg_per_turbine", "kg_farm", "pct_of_turbine_mass"])


def summary_row(run, P_MW, D_m):
    """
    One summary row for one rated power.

    Whole-farm results (every life stage run), plus the turbine and
    substructure masses per turbine for reference.

    Returns:
        dict: P_MW, D_m, n_turbines, turbine_mass_t, turbine_mass_t_per_MW,
              substructure_mass_t, gwp_farm, gwp_farm_<stage> (one per stage run),
              gwp_per_MW_installed, gwp_g_per_kWh, not_assessed_kg_per_turbine,
              not_assessed_pct_of_mass (of the turbine mass)
    """
    tech = run["tech"]
    gwp = gwp_label()
    res = run["results"]
    ff = res.get("full_farm")
    gwp_farm = ff["grand_total"][gwp] if ff else None
    total_kg = sum(l["kg_per_turbine"] for l in turbine_leaves(run["codes"], run["masses"]))
    na_kg = not_assessed_df(tech, P_MW, run["codes"], run["masses"])["kg_per_turbine"].sum()
    row = {
        "P_MW":                        P_MW,
        "D_m":                         D_m,
        "n_turbines":                  tech["N_TURBINES"],
        "turbine_mass_t":              total_kg / KG_PER_T,
        "turbine_mass_t_per_MW":       total_kg / KG_PER_T / P_MW,
        "substructure_mass_t":         (tech.get("SUBSTRUCTURE_MONOPILE_STEEL_T", 0.0)
                                        + tech.get("SUBSTRUCTURE_TRANSITION_STEEL_T", 0.0)),
        "gwp_farm":                    gwp_farm,
    }
    for stage in run["stages"]:
        row[f"gwp_farm_{stage}"] = ff["by_stage"].get(stage, {}).get(gwp, 0.0) if ff else None
    row.update({
        "gwp_per_MW_installed":        gwp_farm / tech["TOTAL_FARM_SIZE_MW"] if ff else None,
        "gwp_g_per_kWh":               res["per_FU"]["grand_total"][gwp] * G_PER_KG if "per_FU" in res else None,
        "not_assessed_kg_per_turbine": na_kg,
        "not_assessed_pct_of_mass":    na_kg / total_kg * 100 if total_kg else 0.0,
    })
    return row


def run_lca_for_powers(techs, diameters, ecoinvent_db, stages=None, scopes=None, verbose=True):
    """
    Run the LCA for every rated power.

    Args:
        techs (dict): {P_MW: technical_output dict}
        diameters (dict): {P_MW: rotor diameter (m)}
        ecoinvent_db (dict): output of load_ecoinvent()

    Returns:
        dict: runs {P: run}, long (DataFrame), summary (DataFrame), not_assessed (DataFrame)
    """
    codes = load_inventory_codes()
    runs, longs, rows, nas = {}, [], [], []
    for P, tech in techs.items():
        run = run_lca(tech, ecoinvent_db, stages, scopes, codes, quiet=True)
        runs[P] = run
        longs.append(results_long(run, P))
        rows.append(summary_row(run, P, diameters[P]))
        nas.append(not_assessed_df(tech, P, codes, run["masses"]))
        if verbose:
            print(f"[OK] LCA run for {P:g} MW — {engine_log_summary(run)}")
    return {
        "runs":         runs,
        "long":         pd.concat(longs, ignore_index=True),
        "summary":      pd.DataFrame(rows),
        "not_assessed": pd.concat(nas, ignore_index=True),
    }


def resolved_codes_table(codes, ecoinvent_db, tech):
    """
    Turbine leaves with their material, UID, ecoinvent process name and
    emission factor (kg CO2-eq per unit). Null UIDs show as 'not assessed'.

    Returns:
        DataFrame: lca_component, leaf, material, kg_per_turbine, uid, ecoinvent_process,
                   ref_unit, ef_kgCO2e_per_unit
    """
    gwp = gwp_label()
    rows = []
    for leaf in turbine_leaves(codes, build_inventory_masses(tech)):
        proc = ecoinvent_db.get(leaf["uid"], {}) if leaf["uid"] else {}
        rows.append({
            "lca_component":      leaf["lca_component"],
            "leaf":               leaf["leaf"],
            "material":           leaf["material"],
            "kg_per_turbine":     leaf["kg_per_turbine"],
            "uid":                leaf["uid"] or "— (null: not assessed)",
            "ecoinvent_process":  proc.get(PROCESS_NAME_COLUMN, "" if leaf["uid"] else "not assessed"),
            "ref_unit":           proc.get(lca_engine.REF_UNIT_COLUMN, ""),
            "ef_kgCO2e_per_unit": proc.get(gwp) if proc else None,
        })
    return pd.DataFrame(rows)
