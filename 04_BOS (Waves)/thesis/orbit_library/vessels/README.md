# Thesis vessel files (ORBIT)

ADDED 2026-12-14 (vessel update). Extra ORBIT vessel files for the thesis, same format as
`04_BOS (Waves)/ORBIT/library/vessels/*.yaml`. These are **additions**: the ORBIT library is
untouched and its example vessels (`example_wtiv`, `example_heavy_lift_vessel`, ...) stay
selectable in `thesis/orbit_parameters.yaml`.

| File | Vessel | Used for | Day rate (USD/day, 2024) |
|---|---|---|---|
| `brave_tern.yaml` | Fred. Olsen Windcarrier *Brave Tern* (jack-up) | WTIV of the 15 MW case: monopiles + TPs and turbines | 400,000 (= ORBIT `example_wtiv`) |
| `wind_ally.yaml` | Cadeler *Wind Ally* (jack-up) | WTIV of the 22 MW case: monopiles + TPs and turbines | 500,000 (= 400,000 × 1.25) |

Source of every value: the user's table "ORBIT vessel inputs - Brave Tern (15 MW case) vs Wind
Ally (22 MW case)" (page 2 gives the source or calculation per value), written next to each value
in the files. Main sources: Brave Tern specification sheet v6 (Fred. Olsen Windcarrier); Cadeler,
Wind Ally Technical Specifications (June 2026); Maritime Reporter, "Great Ships of 2025: Wind Ally"
(Dec 2025); GustoMSC NG-9000CHPE design description, UT3 (Q1 2010); Shields et al. (2021), Applied
Energy 298:117189 (25 % day-rate premium, Sec. 2.5.3; mobilization, Table 6).

## Decisions (2026-12-14)

- **Day rates:** base = ORBIT `example_wtiv` (400,000 USD/day) for Brave Tern; Wind Ally = base +
  25 % (Shields et al. 2021, premium on top of the base case). The Scylla analogue (255,000) of
  the table is not used.
- **Which vessel per size:** `orbit_parameters.yaml > thesis_vessels_by_size` (15 MW Brave Tern,
  22 MW Wind Ally); other sizes use the ORBIT keys of that file.
- **Same WTIV for monopiles and turbines** (both vessels have monopile equipment).
- **Wave limits kept as in the table:** Wind Ally 3.0 m is the ORBIT default (no published
  value), more lenient than Brave Tern's 1.8 m, so part of the lower 22 MW weather delays comes
  from this.
- **Wind limits (CHANGED 2026-12-25, R16):** ORBIT defaults for both vessels, 15 m/s for lifts and
  20 m/s for transit, at 10 m. The sources gave wind limits (Brave Tern 14 m/s transit, Wind Ally
  20 m/s crane, 1-minute mean) but not the height at which they apply, so they were not detailed
  enough for the model; as a precaution the ORBIT defaults are used. ORBIT checks them against the
  10 m wind; WOMBAT converts them to hub height with the site power law
  (`wombat_setup.match_hlv_to_wtiv`).
- **Wind Ally transit speed** 10 kn (18.52 km/h), the speed of the fuel figure it is scaled from
  (maximum design speed 11 kn).
- **Fuel** (not in these files): `01_inputs/other_inputs.yaml > INSTALLATION_VESSEL_FUEL` (fuel MGO; renamed 2026-12-31),
  per activity (transit / elevated standby / elevated crane work), mapped to ORBIT's vessel times
  by `INSTALLATION_FUEL_ACTIVITY_RATE` (transit + mobilization → transit, operating → crane work,
  delay → standby).
- **WOMBAT heavy lift vessel** (major replacements) gets the day rate and weather limits of the
  WTIV of each size (`wombat_parameters.yaml > hlv_matches_orbit_wtiv`, generated copy only).

## How the files reach ORBIT

`orbit_setup.load_vessel` looks here first, then in the ORBIT library, and `build_config` passes
the file **contents** to ORBIT. (Inside WAVES, ORBIT's own lookup only searches the WAVES library
`generated/waves/<P>MW/` and the ORBIT library, never this folder.)

## Vessel checks (warning only)

ORBIT stores `max_lift`, `max_hook_height`, `leg_length` and `max_deck_load` but never uses
them, and loads a set that does not fit the deck / cargo anyway. `orbit_setup.vessel_checks`
(ADDED 2026-12-14) checks every vessel of the run — crane capacity against the heaviest single
lift, hook height against hub height (no rigging allowance: ORBIT has no rule, so none is set),
one set on deck and in cargo, water depth and leg extension, cable and rock capacity — and writes
the result to `03_intermediate_results/export_from_orbit.yaml > VESSELS`; `run_waves.py` prints a
`[WARNING]` line for every vessel that could not do its jobs in theory (ORBIT runs anyway).

## Limitations to state in the thesis

- Blades stacked 3 high in racks (ADDED 2026-12-14, `orbit_parameters.yaml >
  thesis_blade_stack_height`; source: Botwright et al. (2019), US Patent 10,385,827 B2, MHI Vestas
  Offshore Wind): each blade counts footprint / 3 of deck space, so 4 turbine sets per trip for
  both vessels (2 with blades flat). The racks' own mass and footprint are not counted, and ORBIT
  compares areas only, not the deck shape (blades overhang the deck).
- Vessels other than the WTIVs use ORBIT's hidden mobilization default (3 days × 0.5 day rate).
