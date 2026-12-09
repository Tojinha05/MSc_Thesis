# Power curve and site wind (01_inputs/capacity_factor)

The energy production is computed by WAVES (04_BOS (Waves)/thesis), not here. The INNWIND
capacity factor (Weibull energy, fixed wake / electrical / availability losses) was
removed on 2026-12-09. Kept: the generic INNWIND / DTU-EIC power curve (Abrahamsen, 2020)
and the site wind and weather.

| File | What it does |
|---|---|
| `capacity_factor_inputs.yaml` | **Edit this.** Generic power curve (Cp_max, drivetrain efficiency, cut-in / cut-out) |
| `inputs.py` | Reads the YAML; turbine from the SIZE block of `upscaled_turbines.yaml`; raw ERA5 weather (`01_inputs/other_inputs.yaml > SITE`), project timeline (`FARM`), wind resource over the operation years |
| `wind_resource.py` | Mean wind and Weibull scale at hub height (power-law shear) |
| `power_curve.py` | Cp_max up to rated, INNWIND drivetrain efficiency, rated wind speed |

Used by: `02_upscaling` (rated wind speed), `04_BOS (Waves)/thesis` (power curve for WOMBAT and
FLORIS, hub-height wind for ORBIT, weather and timeline for ORBIT, WOMBAT and FLORIS).
