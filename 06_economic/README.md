# 06_economic/

Farm costs, all prices in **EUR 2025**.

- **Turbines:** unit costs × upscaled masses.
- **Balance of plant and installation:** ORBIT CAPEX (2024 USD) × `usd_2024_to_eur_2025` (placeholder).
- **OPEX:** WOMBAT OpEx per year (2024 USD × the same factor; WOMBAT default data = placeholders).

| File | What |
|---|---|
| `unit_costs.yaml` | EUR/kg per component, EUR/kg per generator material, EUR/kW, USD 2024 → EUR 2025 factor |
| `costs.py` | Turbine cost lines, not-costed masses, farm CAPEX (turbines + ORBIT) and totals. Run for every power: `python 07_run_model/run_costs.py` |

Input: `03_intermediate_results/technical_output_<P>MW.py`, one per target power, **generated** by
`07_run_model/run_upscaled_parameters.py` (component masses + material split, and the ORBIT values).

Components without a unit cost are not costed; `not_costed_table()` lists them.

**Onshore substation:** 0.165 M USD per MW x farm MW (ORBIT's commented-out BNEF formula,
`unit_costs.yaml > onshore_substation_usd_per_mw`). Limitation: one cost per MW, not a design.

**Not included yet:** ORBIT soft and project costs.
