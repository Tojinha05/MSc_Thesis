# 04_environmental/ — Offshore Wind Turbine Life Cycle Assessment (thesis model v1)

Adapted copy of the LCA module from the DTU special course (the original, untouched, is in
`Special Course - LCA/winpact/LCA_module/`). Same files and same engine as the original; the
inputs come from the thesis model instead of WinPACT: the turbine from the upscaling
(`02_upscaling/`) and the balance of plant from ORBIT (`08_Waves/ORBIT/`, through
`03_intermediate_results/export_from_orbit.yaml`).
It reports GWP100 (IMPACT World+ v2.1 footprint, climate change, carbon footprint, kg CO2-Eq) in
three scopes: **per turbine**, **full farm**, and **per functional unit** (1 kWh of net electricity).

**Current scope** (15 MW and 22 MW):

| Life stage | Parts | Quantity from |
|---|---|---|
| **Materials** | Turbine | upscaling (`COMPONENT_MATERIALS_KG`) |
| | Substructure (monopile, transition piece) | ORBIT |
| | Array cables (185 and 630 mm², 66 kV), export cables | ORBIT length / mass × material fractions (`config.yaml`) |
| | Offshore and onshore substation | special course tonnages (`config.yaml`), 748 MW farm, not upscaled |
| **Installation** | One leaf per ORBIT installation phase | ORBIT vessel days (operating + transit port ↔ site) × fuel rate (`01_inputs/other_inputs.yaml`, placeholders) × 42.7 MJ/kg |

Transport is reserved for ground transport (factory → port), not modelled yet: vessel sailing
between port and site is part of Installation.

Manufacturing, Transport (ground), O&M, Decommissioning and End of life are still commented out
("DISABLED for now") in `inputs/inventory_codes.yaml` and `inventory_masses.py`.

---

## How it works

```
03_intermediate_results/technical_output_<P>MW.py ► inventory_masses.py ──► INVENTORY_MASSES ─┐
 (turbine + ORBIT values)          ▲  ▲                                  ├─► lca_engine.py ─► results
inputs/config.yaml ────────────────┘  │                                  │        ▲
inputs/inventory_codes.yaml ──────────┴──────────────► INVENTORY_CODES ──┘        │
                                                               Cut-off Cumulative LCIA v3.12.xlsx
```

The engine joins codes and masses on `(life_stage, component_name)`. The turbine leaves of the
masses are **built from `inventory_codes.yaml`**, so both trees always have the same leaves.

| File | Role |
|---|---|
| `03_intermediate_results/technical_output_<P>MW.py` | One per target power, **generated** by `06_run_model/run_upscaled_parameters.py` from the upscaled turbines, the ORBIT results and `01_inputs/other_inputs.yaml` (also read by `05_economic/`). Turbine: `COMPONENT_MASSES_KG`, `COMPONENT_MATERIALS_KG`. From ORBIT: `SUBSTRUCTURE_*_STEEL_T`, `ARRAY_CABLE_<size>MM2_LENGTH_KM`, `CABLE_KGM_<size>MM2`, `EXPORT_CABLE_MASS_T`, `INSTALLATION_DAYS`; plus `INSTALLATION_VESSEL_FUEL_T_PER_DAY`. Do not edit by hand. |
| `inputs/inventory_codes.yaml` | Leaf → ecoinvent UID, for Materials (all parts), Transport and Installation. |
| `inputs/config.yaml` | Ecoinvent file settings, `IMPACT_COLUMNS`, cable material fractions, offshore and onshore substation tonnages, fuel energy content and the vessel time counted for installation fuel. |
| `inventory_masses.py` | Leaf → quantity, `build_inventory_masses(tech)` so `06_run_model/` can run several turbine sizes. |
| `lca_engine.py` | Calculation. **Unchanged** from the original module. |
| `lca_analysis.ipynb` | Single-size analysis (15 MW); every available life stage is ticked by default. |

---

## Turbine leaves

`Materials > 1. Wind Turbine` has the 13 components of `01_inputs/baseline_turbine_15MW.yaml >
COMPONENTS` (e.g. `"1.9 Bedplate (Nacelle)"`). Each has one leaf per material, named
`"<component code>.<material index> <short name> <material>"`:

```yaml
1.9 Bedplate (Nacelle):
  1.9.1 Bedplate Steel: "be165311-..."   # market for steel, low-alloyed, hot rolled
  1.9.5 Bedplate Glass: "616ccbc9-..."   # market for glass fibre
1.2 Hub (Rotor):
  1.2.10 Hub Unspecified: null           # no process chosen yet
1.10 Flange (Nacelle):
  1.10.1 Flange Steel: "be165311-..."
  1.10.x:                                # mass not read by a material leaf
```

Material index: 1 Steel, 2 Cu, 3 NdFeB, 4 Resin, 5 Glass, 6 Carbon, 7 Foam/balsa,
8 Electrical steel, 10 Unspecified.

`inventory_masses.py` reads the material from the leaf name and takes its mass from
`COMPONENT_MATERIALS_KG`:

- **A leaf the upscaling does not provide gets 0 kg** (e.g. Electrical steel until the generator
  has its own material mix).
- **A `<code>.x` leaf** takes the component mass not read by its material leaves (0 kg when every
  material has a leaf).
- **A `null` UID never crashes anything:** the leaf keeps its mass in the inventory, the engine
  skips it, and it is listed as **not assessed**.
- **Check:** every upscaled mass > 0 must be read by a leaf, otherwise `build_inventory_masses()`
  raises a `ValueError` naming the component and material.

**To add a material:** add the leaf in `inventory_codes.yaml` only (UID or `null`).
**To fill a missing UID:** replace `null` in `inventory_codes.yaml`. The same material appears in
several components, so replace it in each one.

---

## Prerequisites

### 1. Python dependencies

```
pip install -r ../00_documentation/requirements.txt
```

### 2. Ecoinvent database (REQUIRED — not included in the repository)

The ecoinvent database is **proprietary** and must never be committed. Place
`Cut-off Cumulative LCIA v3.12.xlsx` directly inside `04_environmental/`.

`06_run_model/lca_runner.py` caches the loaded database in `04_environmental/.cache/ecoinvent_db.pkl`
(derived from the proprietary file, so it is gitignored too) and rebuilds it when the Excel file
changes. `lca_analysis.ipynb` always reads the Excel file (several minutes).

`.gitignore` (project root) excludes the ecoinvent file under any common spelling (spaces or underscores,
`.xlsx` or `.7z`) and the cache. Before pushing, confirm with `git status` that neither appears.

---

## Running

- **Whole model:** `python 06_run_model/run_all.py` (upscaling → ORBIT → upscaled parameters → emissions → costs).
- **Every turbine size:** `python 06_run_model/run_emissions.py` (after `run_upscaled_parameters.py`), through
  `06_run_model/lca_runner.py` (same steps as `lca_analysis.ipynb`). It prints, for the whole farm,
  GWP per life stage and per life stage × part × component for each size, and a comparison
  between the sizes.
- **This module alone:** open `lca_analysis.ipynb` from `04_environmental/`. It uses the exported
  file of the smallest target power. Its "not assessed" table needs `jinja2` in the notebook kernel.

All environmental code loads its files with paths relative to `__file__`, so it runs both from the
repo root and from `04_environmental/`.

---

## Engine functions (`lca_engine.py`, unchanged)

| Function | Purpose |
|---|---|
| `load_ecoinvent_database()` | Reads the ecoinvent Excel file and builds a UID → impact factor lookup |
| `merge_inventories()` | Joins codes and masses by `(life_stage, component_name)` |
| `resolve_emission_factors()` | Looks up each UID in the database; warns on missing entries |
| `calculate_impacts()` | Multiplies quantity × emission factor for each component |
| `aggregate_by_stage()` | Sums component impacts up to life stage totals and a grand total |
| `validate_inventory_coverage()` | Checks all UIDs exist in the loaded database |

Leaf format in the masses tree:

```python
"Component Name": {
    "per_turbine": (quantity, "unit"),
    "full_farm":   (quantity, "unit"),
    "per_FU":      (quantity, "unit"),   # per kWh of net energy
}
```

`per_FU` uses `FU_FACTOR = 1 / ENERGY_NET_KWH`, with
`ENERGY_NET_KWH = farm_kW × CF × 8760 × lifetime` (CF and lifetime from
`01_inputs/other_inputs.yaml > FARM`), fixed across turbine sizes.

---

## Impact method

| Label | Method | Category | Indicator | Unit |
|---|---|---|---|---|
| `GWP100 (kg CO2-Eq)` | IMPACT World+ v2.1, footprint | climate change | carbon footprint | kg CO2-Eq |

To add another impact category, add an entry under `IMPACT_COLUMNS` in `inputs/config.yaml`
matching the exact method / category / indicator / unit strings in the ecoinvent sheet headers.

---

## TODO

- Reintegrate Manufacturing, O&M, Decommissioning and End of life (commented out; their code
  still uses old turbine component and cable names).
- Literature fuel rates for the installation vessels (placeholders in
  `01_inputs/other_inputs.yaml > INSTALLATION_VESSEL_FUEL_T_PER_DAY`).
- UID for `1.2.10 Hub Unspecified` (the only `null` turbine leaf).
- Scour protection rock (designed by ORBIT) has no Materials or Transport leaf yet.
