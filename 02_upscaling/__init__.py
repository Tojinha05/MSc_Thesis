# =============================================================================
# upscaling — P → size variables → component masses → material masses → exports
# =============================================================================
from .upscaling import (
    load_turbine_inputs, component_list, size_variables, size_table,
    component_masses, run_upscaling, group_totals, target_powers,
    describe_rule, rule_parameters,
    inputs_overview_table, scaling_settings_table, component_rules_table, component_mass_table,
)
from .materials import (
    bom_shares, bom_shares_table, turbine_inventory,
    component_masses_dict, component_materials_dict,
    material_pivot, mass_balance, farm_material_totals,
    n_turbines, UNSPECIFIED,
)
from .export_masses import (
    export_dict, exports_by_power, write_exports,
    energy_net_kwh, farm_constants_table,
    export_general_table, export_component_table,
)
