# Changelog

## Unreleased

- Fixed the start of the binary block in `ensaisf/isf_parser.py` and `references/plot_tektronix_isf.py`: data bytes that look like ASCII digits are no longer taken as part of the block length.
- Added `tests/test_isf_parser.py` with synthetic 8-bit and 16-bit files.
- Files with fewer samples than the header declares are read with a warning; empty files and the ENV point format are refused.

### Numeric results that change

- Envelope, current channels: the crest floor follows the noise and the ADC resolution instead of 8 V, so currents of a few amperes now have crests and a time constant. Voltage records keep the floor of 8 V, except when no lobe reaches it.
- Envelope fit: crests at or below zero are left out, with a warning, instead of entering with their absolute value.
- V-I metrics (delay, impedance, phase) use every sample instead of a decimated copy.
- Comparison of two curves (correlation, NRMSE, differences, delay): records with more than 50,000 points are compared at every sample instead of one in N. Shorter records keep the same numbers.
- Pulse trend: folders left with a single pulse are only joined into one sequence when their pulse indices are all different. Experiments cut to one pulse by the standardization no longer give a false trend, and a warning tells how many files were left out.
- Comparison of two currents: the V²/R energy in joules gives way to the integral of i² (`ring_integral_i2_a2s`, in A²·s). The percent change and the shift score are the same.

### New options (defaults keep the former results)

- Power: remove the V and I offset, and integrate only a chosen interval. The energy with and without offset is always shown.
- Ringing window: start at the largest peak of each file. A warning appears when the window includes the rise. New column `ring_peak_time_us`.
- Logarithmic decrement from every pair of peaks, one per cycle, from the largest one down to 8 times the noise. The default only counts decreasing pairs and so sees decay even where there is none. The option also changes damping and Q; both values are always exported (`log_decrement_so_quedas`, `log_decrement_todos_os_pares`).
- Envelope: voltage crest floor, accepted crest period, rejection of noise-level crests in voltage, and logarithmic scale (the checkbox had no effect before).

### Options recorded with the results (no calculation changes)

- Power: the page says whether the offset was removed, and the V-I-P CSV has a new last column `opcao_offset` (`mantido` or `removido`).
- Ringing: Comparison and Export say where the measurement starts, and both CSV files have a new last column `opcao_inicio_ringing` (`inicio_da_janela` or `maior_pico`).

### Internal

- Calculation layers no longer import Streamlit; functions never called were removed; session caches have a size limit.
- Charts draw the minimum and maximum of each block of samples, so narrow peaks are never hidden.


## 0.5.4 - Peak-through visual envelope

- Changed the Envelope overlay line so the red visual envelope passes through the exact selected crest maxima.
- Kept the exponential regression for tau/R² numeric metrics, but no longer uses the regression curve as the only visual overlay when the measured peaks are not perfectly exponential.
- Added exact selected peak coordinates to the envelope metrics dictionary for rendering and auditability.
- Updated captions to distinguish the visual envelope through selected peaks from the exponential statistical fit.


## 0.5.3 - Raw lobe peak envelope refinement

- Refined envelope peak detection so each candidate crest is mapped back to the raw waveform maximum inside its damped-sinusoid lobe.
- Kept `N = 3` as the default number of final crests while preserving configurability in the Streamlit UI.
- Added governance audit for the raw lobe maximum envelope rule.

## v0.5.2-final-three-peak-envelope — 2026-06-29

- Fixed Envelope fitting so the red curve is fitted from the selected upper-crest coordinates, not from local peak-to-valley prominence amplitudes.
- Changed the default Envelope workflow to use 3 final peaks of the signal.
- Changed the default automatic criterion to `Últimos N picos`, with `N = 3`.
- Anchored the exponential fit at the first selected final crest so the overlay starts at the selected peak and stays in the same y-axis coordinate system as the waveform.
- Kept `envelope_amplitude` as a diagnostic column, but no longer uses it as the default visible fit amplitude for the final-peak envelope.



## v0.5.1-ddd-refactor-hotfix — 2026-06-29

- Fixed runtime `NameError` caused by missing `SERIES_COLORS_HEX` imports after the DDD refactor.
- Fixed latent comparison page issue by passing `max_plot_points` explicitly.
- Added DDD hotfix audit note in `governance/AUDIT_2026-06-29_DDD_HOTFIX.md`.

## v0.5.0 - DDD-inspired modular refactor

- Reduced `app.py` to a minimal Streamlit entry point.
- Moved Streamlit UI orchestration into `ensaisf/presentation/streamlit_app.py`.
- Added `ensaisf/domain/` for channel-aware sequence metrics and envelope analysis helpers.
- Added `ensaisf/application/` for power analysis and exported metric-table use cases.
- Added `ensaisf/infrastructure/` for generic upload/ZIP loading and CSV export adapters.
- Added `ensaisf/presentation/theme.py`, `formatting.py`, `plots.py`, and `state.py` to isolate UI constants, formatting, plotting, and Streamlit state.
- Kept the validated numerical behavior from v0.4.3 while improving maintainability and future testability.

## v0.4.3 - Generic ZIP dataset loading

- Generalized ZIP loading so the app works with any uploaded ZIP, not only the validation dataset used during development.
- Prefixes ZIP members with the uploaded ZIP stem, preserving dataset identity when multiple ZIPs contain the same internal folder and Tektronix filenames.
- Updated sidebar guidance to make clear that per-folder standardization is dynamic: the app computes the smallest common `TXXXX` count for the currently loaded groups.
- Removed wording that could imply a fixed 14-acquisition rule; the previous 14-count case remains only a validation example.

## v0.4.2 - ZIP folders, sequence standardization and envelope overlay

- Added `.ZIP` upload support while preserving internal folder paths, allowing files with the same Tektronix basename to coexist safely.
- Added optional per-folder standardization that keeps the first common `TXXXX` acquisitions in each folder. This supports datasets such as 14 acquisitions in the first-pulse folder and 20 in the final-pulse folder, using 14 from each.
- Kept direct duplicate `.ISF` filenames usable by adding an internal duplicate suffix when needed.
- Updated the Envelope workflow so the fitted envelope is drawn over the item-2 waveform/peak-selection graph while item 3 remains a separated summary/comparison section.
- Updated governance notes for non-renaming, ZIP-based grouping, and non-redundant Envelope presentation.

## v0.4.1 - Channel statistics package cleanup

- Confirmed that the v0.4.0 package contains code-level changes for automatic CH1/CH2 classification and channel-aware statistics.
- Removed `PEAK_DETECTION_VALIDATION.csv` from the distributed ZIP package.
- Updated README and validation notes so temporary validation CSV data is no longer referenced as a shipped project file.
- Updated the application version string to make this corrected package visibly distinguishable in the Streamlit header.

## v0.4.0 — Channel-aware statistics

- Added automatic filename-based signal classification: `TXXXXCH1` as voltage and `TXXXXCH2` as current.
- Added channel-aware selectors to Sinais, Envelope, Comparação and Potência.
- Added comparison modes for Tensão×Corrente, Corrente×Corrente, Tensão×Tensão and Personalizada.
- Prevented redundant/physically ambiguous metrics by keeping V×I energy/impedance/fase in Potência and same-channel ringdown deltas in Comparação.
- Added pulse-sequence trend statistics for voltage amplitude decay and current amplitude increase.
- Moved governance/audit documentation into `governance/`.

## v0.3.24 — Validated Ringdown Tracker

- Added a per-signal period-tracked ringdown detector validated with real uploaded ISF files.
- The detector now finds the largest forced-resonance crest per waveform and tracks the next natural crests using the estimated crest-to-crest period.
- Detection is performed before overlay plotting, avoiding cross-curve confusion in multi-file Envelope mode.
- Added boundary rejection to avoid false peaks at the right edge of the ringing window.
- Added `envelope_amplitude` and `fit_amplitude` handling so late crests below the zero axis can still be used more physically in the exponential fit.
- Expanded the diagnostics table with estimated period information.
- Added `PEAK_DETECTION_VALIDATION.csv` and `VALIDATION_RINGDOWN.md`.

## v0.3.23 — Per-signal Diagnostics

- Added explicit per-signal envelope detection diagnostics.
- Reinforced independent per-file detection before overlay plotting.
