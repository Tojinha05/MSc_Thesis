# Thesis cable files

Place for extra ORBIT cable files for the thesis (same format as
`04_BOS (Waves)/ORBIT/library/cables/*.yaml`), so the original ORBIT library stays untouched.

Files (since 2026-12-21, E1):
- `XLPE_1000mm_220kV_Kroehnert.yaml`: export cable. Copy of ORBIT's `XLPE_1000mm_220kV` with
  linear_density 104 t/km (Kröhnert, Frehner & Stucki 2025) instead of 115. Used with
  `export_system_design > num_cables: 2` in `orbit_parameters.yaml`.

- `XLPE_<size>mm_132kV_ABB.yaml` (ADDED 2026-12-25, L1 part 2): 132 kV three-core copper array
  cables, 185-1000 mm2, ampacity and mass from ABB (2010); resistance, inductance and capacitance
  copied from ORBIT's `XLPE_500mm_132kV` (decision C1) and NOT USED since 2026-12-29 (L1 items 8
  and 9: fixed power factor 1, `orbit_parameters.yaml > thesis_layout > array_cables >
  power_factor`; kept only because ORBIT requires the keys); cost per km set by
  `orbit_setup.py` from Lundberg (2003). Used when `orbit_parameters.yaml > thesis_layout >
  array_cables > method: thesis`.

With `array_cables > method: orbit` the array cables are the 66 kV ORBIT library files
(XLPE_185mm_66kV, XLPE_630mm_66kV) of `array_system_design`, as before 2026-12-25. ORBIT
looks here first and falls back to its own library (`04_BOS (Waves)/ORBIT/library/`).

NOTE (found 2026-12-14): inside WAVES, ORBIT only searches the WAVES library
(`generated/waves/<P>MW/`) and its own one, not this folder. So `orbit_setup.load_cable` reads the
export cable file here and passes it to ORBIT as its contents (as done for the vessels,
`../vessels/README.md`). Array cable files put here would need the same.
