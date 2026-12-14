# Thesis cable files

Place for extra ORBIT cable files for the thesis (same format as
`04_BOS (Waves)/ORBIT/library/cables/*.yaml`), so the original ORBIT library stays untouched.

Currently EMPTY (only this README): every cable in `orbit_parameters.yaml` (XLPE_185mm_66kV,
XLPE_630mm_66kV, XLPE_1000mm_220kV) is a file of the ORBIT library. ORBIT looks here first
and falls back to its own library (`04_BOS (Waves)/ORBIT/library/`) for any file that is not here.

NOTE (found 2026-12-14): that is true for the ORBIT runs of `orbit_setup.py` (design, installation
dates), but NOT inside WAVES, where ORBIT only searches the WAVES library (`generated/waves/<P>MW/`)
and its own one. A cable file put here would need to be read by `orbit_setup.py` and passed as
contents, as done for the vessels (`../vessels/README.md`). No effect today: this folder is empty.
