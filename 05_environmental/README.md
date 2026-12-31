# 05_environmental/ — Offshore Wind Turbine Life Cycle Assessment (thesis model v1)

Adapted copy of the LCA module from the DTU special course (the original, untouched, is in
`Special Course - LCA/winpact/LCA_module/`). Same files and same engine as the original; the
inputs come from the thesis model instead of WinPACT: the turbine from the upscaling
(`02_upscaling/`) and the balance of plant from ORBIT (`04_BOS (Waves)/ORBIT/`, through
`03_intermediate_results/export_from_orbit.yaml`).
It reports GWP100 (IMPACT World+ v2.1 footprint, climate change, carbon footprint, kg CO2-Eq) in
three scopes: **per turbine** (the turbine only: its materials, manufacturing, O&M replacements, turbine
installation and decommissioning fuel and end of life; no substructure, cables, substations or O&M vessel fuel),
**full farm**, and **per functional unit** (1 kWh of net electricity).

**Current scope** (15 MW and 22 MW):

| Life stage | Parts | Quantity from |
|---|---|---|
| **Materials** | Turbine | upscaling (`COMPONENT_MATERIALS_KG`) |
| | Substructure (monopile, transition piece) | ORBIT |
| | Array cables (185 and 630 mm², 66 kV), export cables | ORBIT length / mass × material fractions (`config.yaml`) |
| | Offshore and onshore substation | Kröhnert et al. (2025), 740 MW (thesis farm 750 MW since 2026-12-25; onshore mass not scaled), Table 18 material shares (`config.yaml > SUBSTATION_MATERIAL_SHARES`): offshore × ORBIT `ElectricalDesign` mass (topside + substructure), onshore × 703 t (literature; electrical equipment only, SF6-free). Not upscaled. Other: no code yet (CHANGED 2026-12-15) |
| **Installation** | One leaf per ORBIT installation phase | ORBIT vessel days (operating, transit port ↔ site, delay; mobilization = a cost, no fuel since 2026-12-14) × fuel rate of that time (`01_inputs/other_inputs.yaml > INSTALLATION_VESSEL_FUEL`: per vessel file; Brave Tern / Wind Ally per activity since 2026-12-14; the others Arvesen et al. 2013, since 2026-12-31) × energy content of the vessel's fuel (`config.yaml > FUELS`: MGO 42.7, HFO 40.2 MJ/kg, IMO 2022) |
| **Operation and Maintenance** | Vessel fuel per WOMBAT vessel type; material replacements | WOMBAT vessel hours × fuel rate; turbine parts replaced (WOMBAT replacements × `replacement_mapping`); array cable sections replaced (ADDED 2026-12-14, R13: one whole section per WOMBAT "array cable replacement", same kg/m and materials as installed; also counted in Manufacturing and End of life) |

Transport is reserved for ground transport (factory → port), not modelled yet: vessel sailing
between port and site is part of Installation.

**Limitation (R11, 2026-12-14):** Installation and Decommissioning count only the vessels ORBIT
models. Support vessels (tugs, anchor handlers, crew transfer, guard, survey / UXO, walk-to-work),
onshore works and port operations are not modelled, so their fuel is not in the LCA.

**Limitation (R18, 2026-12-14):** the export cable mass from ORBIT includes the onshore section
(landfall → onshore substation, 3 km per cable, ORBIT default), counted with the subsea cable
materials (armour, lead sheath). A land cable is lighter: ~1,380 t of the 52,000 t (~2.7 %) is overstated.

**Limitation (R15, 2026-12-14):** Operation and Maintenance counts vessel fuel and replaced parts
only. Direct operational emissions and consumables are not included: SF6 leakage from switchgear,
oil and grease changes (gearless turbine, transformers), coolants, sacrificial anodes (zinc /
aluminium released to sea), paint and coating repairs, and the electricity used by the farm when it
does not produce. Their share is expected to be small but is not quantified.

Life stages run: Materials, Manufacturing, Installation, Operation and Maintenance, Decommissioning
(mirror of the installation: same vessel fuel per ORBIT phase) and End of life. Transport (ground) is
still commented out ("DISABLED") in `inputs/inventory_codes.yaml` and `inventory_masses.py`.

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
| `03_intermediate_results/technical_output_<P>MW.py` | One per target power, **generated** by `07_run_model/run_upscaled_parameters.py` from the upscaled turbines, the ORBIT results and `01_inputs/other_inputs.yaml` (also read by `06_economic/`). Turbine: `COMPONENT_MASSES_KG`, `COMPONENT_MATERIALS_KG`. From ORBIT: `SUBSTRUCTURE_*_STEEL_T`, `ARRAY_CABLE_<size>MM2_LENGTH_KM`, `CABLE_KGM_<size>MM2`, `EXPORT_CABLE_MASS_T`, `INSTALLATION_DAYS`; plus `INSTALLATION_VESSEL_FUEL_T_PER_DAY`. Do not edit by hand. |
| `inputs/inventory_codes.yaml` | Leaf → ecoinvent UID, for Materials (all parts), Transport and Installation. |
| `inputs/config.yaml` | Ecoinvent file settings, `IMPACT_COLUMNS`, cable material fractions, offshore and onshore substation material shares and onshore mass (Kröhnert et al. 2025), fuel energy content and the vessel time counted for installation fuel. |
| `inventory_masses.py` | Leaf → quantity, `build_inventory_masses(tech)` so `07_run_model/` can run several turbine sizes. |
| `lca_engine.py` | Calculation. **Unchanged** from the original module. |
| `lca_analysis.ipynb` | Single-size analysis (15 MW); every available life stage is ticked by default. |

---

## Turbine leaves

`Materials > 1. Wind Turbine` has the 12 components of `01_inputs/baseline_turbine_15MW.yaml >
COMPONENTS`, under the same group lines `1.1 Rotor`, `1.2 Nacelle`, `1.3 Tower` (CHANGED 2026-12-17:
components were `"1.9 Bedplate (Nacelle)"`; CHANGED 2026-12-19, R24: codes are the full path under
`1. Wind Turbine`, e.g. `"1.2.7 Bedplate"` = Wind Turbine > Nacelle > Bedplate, so they never repeat the
codes of `2. Substructure` and the other farm parts). Group lines only hold components:
every calculation is per component. Each component has one leaf per material, named
`"<component code>.<n> <short name> <material>"` (n = order of the leaf in the component):

```yaml
1.2 Nacelle:
  1.2.7 Bedplate:
    1.2.7.1 Bedplate Cast iron: "5914dddc-..."          # market for cast iron
    1.2.7.2 Bedplate Low-alloyed steel: "be165311-..."  # market for steel, low-alloyed, hot rolled
    1.2.7.3 Bedplate Paint: null                        # no process chosen yet
  1.2.4 Turret:
    1.2.4.1 Turret Cast iron: "5914dddc-..."
    2.4.x:                                            # mass not read by a material leaf
```

Material mix and codes (CHANGED 2026-12-14): the user's "Material shares and ecoinvent UUIDs"
(Table A codes, ecoinvent 3.12 cut-off; Table B shares, thesis Section 6.3), in
`01_inputs/other_inputs.yaml > BILL_OF_MATERIALS`. Materials: Steel, Low-alloyed steel, Chromium steel,
Cast iron, Paint, GFRP, Transformer, Electronics, Electrical steel, Cu, NdFeB, Glass fibre, Polymers,
Epoxy resin, Balsa, Carbon fibre, Aluminium. The six nacelle parts of Table B (brake, converter,
transformer, HVAC, platforms, nacelle cover) are components with their own mix (CHANGED 2026-12-19;
were one misc equipment block with their mass-weighted mix); generator stator and rotor share one mix.

`inventory_masses.py` reads the material from the leaf name and takes its mass from
`COMPONENT_MATERIALS_KG`:

- **A leaf the upscaling does not provide gets 0 kg.**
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
`Cut-off Cumulative LCIA v3.12.xlsx` directly inside `05_environmental/`.

`07_run_model/lca_runner.py` caches the loaded database in `05_environmental/.cache/ecoinvent_db.pkl`
(derived from the proprietary file, so it is gitignored too) and rebuilds it when the Excel file
changes. `lca_analysis.ipynb` always reads the Excel file (several minutes).

`.gitignore` (project root) excludes the ecoinvent file under any common spelling (spaces or underscores,
`.xlsx` or `.7z`) and the cache. Before pushing, confirm with `git status` that neither appears.

---

## Running

- **Whole model:** `07_run_model/run_model.ipynb` (upscaling → WAVES → upscaled parameters →
  emissions → costs, step by step), through `07_run_model/lca_runner.py` (same steps as
  `lca_analysis.ipynb`) for every turbine size.
- **This module alone:** open `lca_analysis.ipynb` from `05_environmental/`. It uses the exported
  file of the smallest target power. Its "not assessed" table needs `jinja2` in the notebook kernel.

All environmental code loads its files with paths relative to `__file__`, so it runs both from the
repo root and from `05_environmental/`.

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
| `IW+ human health (DALYs)` | IMPACT World+ v2.1, footprint version | human health | remaining human health damage | DALYs |
| `IW+ ecosystem quality (PDF.m2.yr)` | IMPACT World+ v2.1, footprint version | ecosystem quality | remaining ecosystem quality damage | PDF.m2.yr |
| `IW+ water scarcity (m3 world Eq deprived)` | IMPACT World+ v2.1, footprint version | water use | water scarcity footprint | m3 world Eq deprived |
| `IW+ fossil and nuclear energy (MJ deprived)` | IMPACT World+ v2.1, footprint version | energy resources: non-renewable | fossil and nuclear energy use | MJ deprived |
| `ReCiPe human health (DALYs)` | ReCiPe 2016 v1.03, endpoint (H) | total: human health | human health | DALYs |
| `ReCiPe ecosystem quality (species.yr)` | ReCiPe 2016 v1.03, endpoint (H) | total: ecosystem quality | ecosystem quality | species.yr |
| `ReCiPe natural resources (USD 2013)` | ReCiPe 2016 v1.03, endpoint (H) | total: natural resources | natural resources | USD 2013 |

ADDED 2026-12-30 (task E1): the indicators below GWP100, chosen in `07_run_model/run_model.ipynb`
(part 3, *Impact methods*). Normalization factors (PLACEHOLDER, to verify) are in
`inputs/config.yaml > NORMALIZATION_FACTORS` (normalized = result x factor, no weighting).
The engine prefers the column that matches all four strings exactly (`endpoint (H)` is also
contained in `endpoint (H) no LT`).

To add another impact category, add an entry under `IMPACT_COLUMNS` in `inputs/config.yaml`
matching the exact method / category / indicator / unit strings in the ecoinvent sheet headers.

---

## TODO

- (DONE 2026-12-31, R23) Literature fuel rates for the vessels other than the WTIVs: Arvesen et al.
  (2013), `01_inputs/other_inputs.yaml > INSTALLATION_VESSEL_FUEL` and `OM_VESSEL_FUEL_L_PER_H`;
  fuel type per vessel (MGO / HFO, `config.yaml > FUELS`). Open: V1 (crew transfer vessel rate),
  F1 (fuel per activity), F2 (ecoinvent process for HFO).
- Turbine and cable UIDs still blank (2026-12-15): Electrical steel ("UUID pending"),
  cable Liquids/other. (Balsa filled 2026-12-15: sawnwood per m3, 96.4 kg/m3.)
- Substation UIDs blank (2026-12-15, Kröhnert et al. 2025 materials): Other (Materials 4.6 / 5.6) and
  Other Landfill (End of life 4.6 / 5.6). Oil (lubricating oil) and Ceramics (ceramic tile) filled 2026-12-15.
- Scour protection rock: End of life leaves added 2026-12-14 (R10) with blank codes and a blank
  recipe (`config.yaml > EOL_RECIPES > scour_rock`): fill both for the rock to have an end of life impact.
