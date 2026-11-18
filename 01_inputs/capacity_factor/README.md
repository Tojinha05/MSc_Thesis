# Capacity factor (INNWIND method)

Net farm capacity factor per turbine size: generic power curve + Weibull at hub height,
minus wake, electrical and availability losses. Based on the INNWIND / DTU-EIC Excel model
(Abrahamsen, 2020).

| File | What it does |
|---|---|
| `capacity_factor_inputs.yaml` | **Edit this.** Power curve, losses, numerics (wind resource: `01_inputs/other_inputs.yaml > SITE`) |
| `inputs.py` | Reads the YAML; turbine from the SIZE block of `upscaled_turbines.yaml` |
| `wind_resource.py` | Shear to hub height (power law), Weibull C from mean speed and k |
| `power_curve.py` | Cp_max up to rated, INNWIND drivetrain efficiency, rated wind speed |
| `energy.py` | Gross CF, losses, net CF, AEP per turbine |
| `plots.py`, `results_table.py` | Figures and summary table |

Used by `03_intermediate_results/upscaled_parameters.py` (CAPACITY_FACTOR, ENERGY_NET_KWH).
Show the results: `python 06_run_model/run_capacity_factor.py`.

Check: 8.4 MW, D = 164 m, hub 106 m, rated wind 11.5 m/s gives gross CF 0.4938 and net
CF 0.4136, identical to the Excel.
