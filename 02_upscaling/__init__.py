# =============================================================================
# upscaling — P → size variables → component masses → material masses →
# upscaled_turbines.yaml → (+ ORBIT) → technical_output_<P>MW.py
# =============================================================================
from .upscaling import (
    load_turbine_inputs, component_list, size_variables, size_table,
    component_masses, run_upscaling, group_totals, target_powers,
    describe_rule, rule_parameters,
    inputs_overview_table, scaling_settings_table, component_rules_table, component_mass_table,
    turbine_source, reference_turbine, reference_size_variables, reference_component_masses,
)
from .materials import (
    bom_shares, bom_shares_table, turbine_inventory,
    component_masses_dict, component_materials_dict,
    material_pivot, mass_balance, farm_material_totals,
    n_turbines, UNSPECIFIED,
)
from .upscaled_turbines import (
    write_upscaled_turbines, load_upscaled_turbines, component_masses_flat, turbine_fingerprint,
    UPSCALED_TURBINES_FILE,
)
from .upscaled_parameters import (
    export_dict, exports_by_power, write_exports,
    energy_net_kwh, farm_constants_table,
    export_general_table, export_component_table,
)
