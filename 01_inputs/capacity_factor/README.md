# Power curve and site wind (01_inputs/capacity_factor)

The energy production is computed by WAVES (04_BOS (Waves)/thesis), not here. The INNWIND
capacity factor (Weibull energy, fixed wake / electrical / availability losses) was
removed on 2026-12-09. Kept: the power and thrust curve of every size and the site wind and weather.

Power and thrust curve (since 2026-12-09): the real IEA 15 MW curve (IEA-15-240-RWT tabular data,
as copied in FLORIS: `04_BOS (Waves)/FLORIS/floris/turbine_library/iea_15MW.yaml`), scaled to every
size: power x P / 15 MW, thrust coefficient unchanged (valid at constant specific power and maximum
tip speed, the upscaling rules). The generic INNWIND / DTU-EIC power curve (Abrahamsen, 2020) is
NOT USED: kept commented in `power_curve.py` and `capacity_factor_inputs.yaml`.

| File | What it does |
|---|---|
| `capacity_factor_inputs.yaml` | **Edit this.** Reference curve file and its rated power (REFERENCE_CURVE) |
| `inputs.py` | Reads the YAML; turbine from the SIZE block of `upscaled_turbines.yaml`; raw ERA5 weather (`01_inputs/other_inputs.yaml > SITE`), project timeline (`FARM`), wind resource over the operation years |
| `wind_resource.py` | Mean wind and Weibull scale at hub height (power-law shear) |
| `power_curve.py` | Scaled IEA 15 MW power and thrust curve, rated wind speed, cut-out |

Used by: `02_upscaling` (rated wind speed), `04_BOS (Waves)/thesis` (power curve for WOMBAT, power and
thrust curve for FLORIS, hub-height wind for ORBIT, weather and timeline for ORBIT, WOMBAT and FLORIS).
