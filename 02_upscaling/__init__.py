# =============================================================================
# upscaling — P → size variables → component masses → material masses →
# upscaled_turbines.yaml → (+ ORBIT) → technical_output_<P>MW.py
# =============================================================================
from .upscaling import (
    load_turbine_inputs, component_list, size_variables, size_table,
    component_masses, run_upscaling, group_totals, target_powers,
    describe_rule, rule_parameters,
    inputs_overview_table, scaling_settings_table, component_rules_table, component_mass_table,
    n_turbines, farm_capacity_MW, farm_capacity_check,
    turbine_source, reference_turbine, reference_size_variables, reference_component_masses,
)
from .materials import (
    bom_shares, bom_shares_table, turbine_inventory,
    component_masses_dict, component_materials_dict,
    material_pivot, mass_balance, farm_material_totals,
    UNSPECIFIED,
)
from .upscaled_turbines import (
    write_upscaled_turbines, load_upscaled_turbines, component_masses_flat, turbine_fingerprint,
    UPSCALED_TURBINES_FILE,
)
