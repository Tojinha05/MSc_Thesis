# Thesis cable files

Place for extra ORBIT cable files for the thesis (same format as
`04_BOS (Waves)/ORBIT/library/cables/*.yaml`), so the original ORBIT library stays untouched.

Files (since 2026-12-21, E1):
- `XLPE_1000mm_220kV_Kroehnert.yaml`: export cable. Copy of ORBIT's `XLPE_1000mm_220kV` with
  linear_density 104 t/km (Kröhnert, Frehner & Stucki 2025) instead of 115. Used with
  `export_system_design > num_cables: 2` in `orbit_parameters.yaml`.

The array cables (XLPE_185mm_66kV, XLPE_630mm_66kV) are still files of the ORBIT library. ORBIT
looks here first and falls back to its own library (`04_BOS (Waves)/ORBIT/library/`).

NOTE (found 2026-12-14): inside WAVES, ORBIT only searches the WAVES library
(`generated/waves/<P>MW/`) and its own one, not this folder. So `orbit_setup.load_cable` reads the
export cable file here and passes it to ORBIT as its contents (as done for the vessels,
`../vessels/README.md`). Array cable files put here would need the same.
