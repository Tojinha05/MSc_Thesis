# 05_economic/

Turbine cost = unit costs × upscaled masses. All prices in **EUR 2025**.

| File | What |
|---|---|
| `unit_costs.yaml` | EUR/kg per component, EUR/kg per generator material, EUR/kW |
| `costs.py` | Cost lines, not-costed masses and totals. Run for every power: `python 06_run_model/run_costs.py` |

Input: `03_intermediate_results/technical_output_<P>MW.py`, one per target power, **generated** by
`06_run_model/run_upscaled_parameters.py` (component masses + material split, and the ORBIT values). It is
written once to `02_upscaling/` and read from there.

Components without a unit cost are not costed; `not_costed_table()` lists them.

**Current scope:** turbine CAPEX only. ORBIT also computes balance-of-plant and installation costs
(`03_intermediate_results/export_from_orbit.yaml > COSTS_USD`, in USD, defaults documented as 2024 USD); they are
not used yet. Before use they must be inflated to 2025 and converted to EUR.
