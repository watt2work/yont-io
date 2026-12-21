# Hydro case model evidence

`reference-runs.json` contains the published cases' JSON model parameters, example windows, provenance, split, evaluation and acceptance status. The version includes a SHA-256 digest of this evidence. Reference evaluation uses packaged inputs and runs without network access or model deserialization code.

## Reproduce the public hydraulic bench inputs

The packaged `uci447-cycle-features.csv` adapts *Condition monitoring of hydraulic systems* by Nikolai Helwig, Eliseo Pignanelli and Andreas Schütze (2015), published by the UCI Machine Learning Repository under CC BY 4.0. The source records 2,205 60-second instrumented test cycles with four controlled component conditions. The adaptation retains nine measured-channel aggregates per cycle and the experimental labels in separate columns, and excludes virtual sensor channels. [UCI archive](https://archive.ics.uci.edu/dataset/447/condition+monitoring+of+hydraulic+systems) · [Dataset DOI](https://doi.org/10.24432/C5CW21) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

Download the official ZIP at the `archive_url` in `bench-provenance.json`, then run:

```sh
uv run python scripts/train_hydro_models.py --prepare-bench /path/to/archive.zip
uv run python scripts/train_hydro_models.py --case C06
uv run python scripts/train_hydro_models.py --freeze-reference
```

The preparer verifies the pinned archive SHA-256 before reading entries. `bench-provenance.json` records the derived CSV SHA-256 and the runtime verifies it before fitting. A hash of the four controlled component labels assigns each physical configuration to exactly one split. The split evaluates configurations within one experimental campaign. It supplies controlled proxy evidence for the C06 leakage, C07 cooling and C08 switching cases. Bench channel names and timings have their published bench meaning. Mapping to a HES governor, sump or inlet valve requires site channels with their own baseline and review.

| Case | Bench features | Bench positive label |
| --- | --- | --- |
| C06 | Mean FS1 and EPS1 over seconds 20–25 and full-cycle PS1 range | Internal pump leakage severity greater than zero |
| C07 | Full-cycle means of TS3, TS4 and secondary cooling circuit flow FS2 | Cooler efficiency setting below 100% |
| C08 | PS1 standard deviation and PS2 and PS3 means over seconds 10–15 | Valve switching setting below 100% |

## Reproduce the public SCADA quality replay

C17 uses the *Hydropower Turbine Friction Monitoring Dataset*, version 1, by Lars-Johan Sandström, Kim Berglund, Pär Marklund and Gregory F. Simmons (2025), Luleå University of Technology. Its two public Kaplan turbine records provide minute-level measurements. The adaptation selects 649 disjoint windows of closing-side pressure. The preceding hour supplies a baseline for each window. The benchmark records untouched controls and deliberately introduced unit, mapping, scale, freeze and dropout defects. Physical units were withheld in the original publication. Unit and channel metadata are fabricated for the corresponding test cases. [Original dataset](https://doi.org/10.5878/4q73-hp36) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

Run `uv run python scripts/prepare_hydro_quality.py` to fetch the two source files, verify their pinned SHA-256 digests and rebuild `kaplan_quality.csv`. The packaged loader verifies the derived file's SHA-256 before evaluation. Run `uv run python scripts/train_hydro_models.py --case C17` to inspect the confusion matrix and settings.

## Fitting and evaluation

C01–C05 and C09–C15 use independently generated synthetic windows in 16 chronological sessions per case. Each session has its own offsets, and windows include measurement noise, variable fault severity and plausible benign look-alikes. The scenario label is sampled before generating measurements. The first eight sessions fit model scaling and weights, the next four calibrate the threshold, and the final four are held out. C06–C08 fit and calibrate with the public bench split. Fitted models use L2-regularized logistic regression and select the threshold by F1 on the calibration split alone. The normal and anomaly examples are selected from the held-out split for demonstration after evaluation.

C16 replays synthetic trips with timing ambiguity and incomplete evidence. Its fixed evaluator releases a first-out candidate when observed precedence, timestamp uncertainty and evidence coverage support it. An unresolved assessment counts as a missed positive if the replay has an authored pre-trip candidate. C17 applies fixed data-quality rules to windows drawn from public plant data, with separate ground truth for engineered signal faults. See the packaged provenance for the source and adaptations. Both fixed evaluators have zero training and calibration windows.

Precision is `TP / (TP + FP)`. Recall is `TP / (TP + FN)`. F1 is `2 × TP / (2 × TP + FP + FN)`. The false-positive rate is `FP / (FP + TN)`. An unavailable denominator yields a JSON `null`. The offline replay and shadow-review gate requires precision of at least 0.70, recall of at least 0.65 and at least 12 held-out windows of each class. A gate failure remains visible in reference evidence.

## Labeled replay upload

C01–C15 accept UTF-8 CSV replay windows through Artifacts or `train_uploaded_case(case_id, csv_text, source_kind)`. Set the declared source to `synthetic`, `bench` or `site-history`. Use the current site's feature schema in the exact order returned by `site_feature_schema(case_id)`. For example, C01 uses:

```csv
episode,start,end,label,hottest_pad_residual,pad_group_mean_residual,cooling_flow_residual
1,0,60,0,1.2,0.1,0.05
1,60,120,1,4.8,1.7,-0.2
2,120,180,0,1.4,0.2,0.1
```

The example illustrates the format. A training file needs at least 10 independent episodes with adequate support in each split. Use nonnegative integer episode IDs and relative times in one consistent unit. Each episode must appear in one contiguous group. Every window must end after it starts, and windows must appear chronologically without overlap. A window can start when the previous one ends. Use label `1` for the target case and `0` for a control. Supply numeric, finite feature values in the units defined by the schema. The upload limits are 1 MiB and 4,096 data rows.

The first 60% of episodes by group count fit the model, the next 20% calibrate the threshold, and the remaining later episodes measure performance. Training and calibration each require at least two labeled windows per class, and test requires at least one window per class. The separate replay/shadow-review gate requires at least 12 test windows per class and the same precision and recall thresholds. The run records the input SHA-256, partition counts, label counts and example medians by held-out label. Episode IDs stay private to the uploaded CSV. A source declaration records the uploader's choice.

| Case | Site feature definition |
| --- | --- |
| C03 | Use positive residuals when the measured hot-minus-cold air difference or water outlet temperature exceeds the comparable load/flow baseline. |
| C06 | Use pump cycle rate and pressure-loss-rate residuals versus comparable duty windows, plus the observed duty ratio. Evaluate pressure decay during comparable hold conditions. |
| C07 | Use sump oil temperature residual at comparable load, oil temperature trend and coolant flow residual. |
| C08 | Use observed-to-baseline opening and closing travel times and the slowest such ratio in a window with comparable stroke opportunities. |
| C12 | Use rough-zone dwell, signed distance to the rough-region boundary in normalized operating coordinates, and tailwater margin relative to the expected condition. Negative distance is inside the region. This scores operating exposure. |
| C13 | Use calibrated X and Y displacement RMS residuals in micrometres and the signed X-minus-Y displacement amplitude difference at comparable operation. |
| C15 | Use seal water supply flow residual, its 10th percentile divided by expected flow in the matching mode, and the within-window flow slope. Apply the ratio in modes with positive expected flow. |

C16 and C17 remain fixed evaluators. Their current JSON snapshots pin rule settings under schema version 2. Previously serialized schema version 1 snapshots retain the original constants and decisions.
