# 04_economic/

Turbine cost = unit costs × upscaled masses.

| File | What |
|---|---|
| `unit_costs.yaml` | EUR/kg per component, EUR/kg per generator material, EUR/kW |
| `technical_output_<P>MW.py` | One per target power, **generated** by `05_run_model/run_upscaling.py` (component masses + material split) |
| `costs.py` | Cost lines, not-costed masses and totals. Run for every power: `python 05_run_model/run_costs.py` |

Components without a unit cost are not costed; `not_costed_table()` lists them.
