# HDPE Studies v1.0   /   2026

<p style="color:#b21220"><strong>Research use only.</strong> Results may contain errors. <strong>Do not use for production or construction.</strong></p>

Local panel analysis for 6–24 m sheet-built HDPE monohulls. Rotationally moulded craft, multihulls and whole-hull analysis are excluded.

## Start on Windows

Extract this archive to its own writable folder. Keep every subfolder.
Use Python 3.12 x64 for Windows, with the Python launcher and Tcl/Tk.
Double-click HDPE_STUDIES.bat. The first run installs packages from the internet.
Keep the console open until you finish. Each app uses its own local environment.

Choose Run all, Parametric study, Mesh convergence or Validation.
Set **Parallel workers** in the Computer panel, or leave it on Auto.
The preview never starts a solve. Click Start when ready.
Parametric study uses the fine M4 mesh. The worker limit is 46.
Actual concurrency depends on available RAM, CPU topology and remaining jobs.
View log shows detailed events. Active solves shows the running cases.
Stop keeps the window open. Resume reuses finished jobs where possible.
Closing the window stops the worker tree. Keep the work folder for recovery.
Validation restarts all reference checks. A finished study writes a ZIP here.
Check its timestamp, the **Result archive check** panel and SUMMARY.txt. Review verification_report.pdf for validation.
Use the separate HDPE Scantling package for interactive projects.

## Fixed research studies

There is one launcher. A single tab determines which modules to run. The batch uses a common general-purpose utility workboat, both area scenarios and all applicable pairs. It has no class or area picker. The independent panel editor does not change the study.

| Tab | Work with supplied inputs | Archive |
|---|---|---|
| Run all | Seven solver checks, coupon comparison, matrix and mesh in one deduplicated queue of 1,786 jobs | RESULTS.zip |
| Parametric study | 2,160 pressure and thickness pairs × NL and QLV, 4,320 linked outputs from 1,614 unique M4 solves | MATRIX_RESULTS.zip |
| Mesh convergence | 34 selected pairs × 2 models × 3 in-plane grids, plus 24 layer and 12 time refinements, 240 jobs | MESH_RESULTS.zip |
| Validation | Seven numerical checks and 84 readings from the PE100 pipe coupon study | VALIDATION_RESULTS.zip |

**Run all** runs verification first. Shipped counts are before any cache reuse. There are 68 shared M4 solves, so 1,614 + 240 − 68 = 1,786. The 4,492 output links in the combined plan include the main 4,320 plus 172 extra sensitivity links. Cache keys include the solver and material files, width, thickness, pressure, mesh, model and step count. The panel length is fixed at 600 mm. The cache is for this batch model only.

**What varies.** The 5 hull lengths (6, 9, 12, 15, 18 m), 4 speeds (15, 20, 30, 40 kn), 2 shell zones and 3 widths (400, 500, 600 mm) give 120 midship configurations per area. Each inshore configuration pairs four pressure sources with three plate sources. Each offshore configuration pairs three pressures with two plates. RINA stops at its moderate HDPE service limit. The two operating scenarios are research assumptions, with different mappings in each rule. Only the selected BV sea component changes with area on this grid. The chosen TL and LR branches do not have an area multiplier. Do not infer equivalence between society service notations.

**Pressure references.** TL uses the July 2019 p1 term with a synthetic side depth. LR-RU-005 (July 2026) supplies the non-impact shell component for basic monohull plating in non-displacement mode. Here PSP equals the paired PBP and δf = 1 is assumed for plates. The local side pressure is retained separately. See [TL_PRESSURE.md](TL_PRESSURE.md), [LR_PRESSURE.md](LR_PRESSURE.md) and [RULES.md](RULES.md) for calculation boundaries.

### Monitoring and recovery

- **Start** launches the selected study. The unverified cache count in the preview is an estimate. The program checks the actual jobs and files before reuse. It separately reports active jobs, failed jobs, elapsed time and an estimated time to finish the solves when enough new jobs have finished. The final ZIP is checked before progress reaches 100%.
- The scheduler uses up to 46 processes and one numerical thread per process. The physical CPU topology, free memory budget and pending jobs can lower the count. An M4 job has a 2.55 GiB planning allowance. An active job count below 46 can be expected even on a 48-core workstation. Read parallel.json for actual use. Memory estimates are not hard limits.
- **Stop** halts the batch. **Resume** checks completed jobs and repeats unfinished work. **Stop and close**, the window close button and Alt+F4 terminate its process tree. Minimising keeps it running. A stopped run may leave an older ZIP in place. Start the same study again or use the terminal command below to collect partial results.
- Use a fresh directory. Keep old archives separate. Work folders store completed cases for reuse after an interruption.
- The M4 matrix and the convergence module can run independently of verification. For publication, examine all three modules. Successful scheduling is separate from passing convergence checks or demonstrating experimental agreement.

### Output tables

| File | Reading the results |
|---|---|
| SUMMARY.txt and run.json | Start here. Review completion, numerical checks, sensitivity screens and errors. |
| inputs_resolved.csv and research_hulls.csv | Full parameter plan and assumed dimensions. A planned row does not imply a completed FEM case. |
| pressure_coverage.csv and scantlings.csv | Each method's pressure coverage, native thicknesses and scope. Empty RINA values offshore are deliberate. |
| lr_audit.csv | LR edition, assumptions and paired vs local pressure for all 240 scenarios. |
| jobs.csv and case_map.csv | One record per distinct solve, then all scenario links. Match by job_id. |
| responses.csv and comparison.csv | Completed M4 responses, linked jobs, NL and QLV comparisons. |
| pressure_effect_vs_BV.csv | Compare all other pressures with BV at the exact same thickness and panel, by model. |
| offshore_vs_inshore.csv | Match area scenarios. Check same_plate and same_solve before interpreting differences. |
| contrasts.csv | Symmetric decomposition of the RINA minus BV deflection difference inshore. |
| mesh.csv, through_thickness.csv and time_step.csv | Sensitivity results for the selected cases only. |
| plots and plots/vtk | Completed pilot maps and field exports, area and pressure comparisons where available. |
| verification_report.pdf and verification.json | Numerical checks, reference displacements, coupon errors and limitations. |

Some modules and partial runs omit tables that have no available data. Percentage differences in the paired pressure and exposure tables use 100 × (value/reference − 1). Identical cached solves must never be treated as independent observations.

## Models and evidence

The solver uses quarter symmetry, 20-node hexahedra and 2 × 2 × 2 Gauss integration. **LIN** is small-displacement elasticity. **NL** is geometrically nonlinear St. Venant–Kirchhoff elasticity. Both default to E = 950 MPa and ν = 0.45. **QLV** is quasi-linear viscoelasticity calibrated to PE100 pipe coupons at 23 °C. For NL and QLV, pressure follows the deforming surface over ten nominal increments with adaptive subdivision. The five-second ramp represents physical time for QLV. There is no sustained-load hold.

The quick startup test uses a separate M1 grid. For 600 × 400 mm, M2, M3 and M4 use 12 × 8 × 4, 18 × 12 × 4 and 24 × 16 × 4 elements respectively in the solved quarter. The standalone study selects six inshore pilots, then distinct flexible and thick examples across the twelve area, zone and width strata. Four additional TL and LR cases cover both zones. Six selected cases include two, four and six layers at fixed M3 in-plane resolution. The same cases also compare 10, 20 and 40 QLV ramp steps with M4. The main matrix always uses M4 at 10 nominal steps.

The mesh change is 100 × |M3/M4 − 1|. The study targets at most 2% for centre deflection and 5% for both bending components. Through-thickness screening compares four and six layers with the same targets. Time-step targets are 1% and 2% respectively. Both 10 relative to 40 and 20 relative to 40 must meet these thresholds. These are research screening criteria. Inspect `vm_delta_pct` (peak von Mises stress) and `r_delta_pct` (peak effective strain) separately. Neither is included in `WITHIN_TARGET`. Both changes are relative percentages at the final increment. A blank indicates a missing value or a near-zero reference. Assess flagged cases and mesh warnings before drawing conclusions.

Batch scenarios can reuse an identical solve. Use `series_id` to identify a distinct refinement series. The convergence plot and `run.json` → `unique_series` count each series once. Linked rows remain available for scenario comparisons. The default matrix maps 2,160 pairs to 4,320 M4 model rows.

Open `verification_report.pdf` in the validation ZIP. [VERIFICATION.md](VERIFICATION.md) describes the analytical test, two stored CalculiX comparisons, time integration and coupon errors. No CalculiX installation is required. The pass flag covers numerical checks. Independent testing of a pressure-loaded rectangular PE100 sheet panel remains necessary. Inspect `peak_gp_r_band` when assessing transfer from the 1–4% coupon calibration range.

**Temperature and edge support (6.3).** The panel temperature (0–80 °C, default 23 °C) scales the short-term stiffness of all three models by the PE100 law of Yan et al. (2025); see [TEMPERATURE.md](TEMPERATURE.md). Edge support is clamped by default or simply supported (hinged mid-thickness line, in-plane fixed). The two supports bound a panel between stiffeners. Run all uses clamped edges; Run all, simply supported (`--support simple`) repeats the whole study with hinged edges in RESULTS_SIMPLE.zip and pairs every panel with its clamped result in support_comparison.csv.

**Limits.** In the default batch, the RINA wave parameter reaches its cap and BV pressure is speed-independent. Similar responses across speeds do not establish safe high-speed operation. The scope excludes slamming, impact, realistic weld and stiffener flexibility, long-term creep, global hull checks and class approval.

## Command line

From the package folder, use an active virtual environment. On Windows the launcher installs dependencies in `.venv`. The commands below are independent options.

```sh
python -m pip install -r requirements.txt
python batch_window.py
python run.py validation
python run.py plan
python run.py smoke --workers 2
python run.py mesh --workers 4
python run.py matrix --workers 46
python run.py all --support simple --workers 46
python run.py sensitivity --workers 8
python benchmarks.py
python run.py all --workers 46
python run.py collect
python -m unittest discover -s tests -v
```

`plan` writes `work/plan.json` and `work/inputs_resolved.csv` without FEM. Add `--no-pin` to a batch command to leave CPU placement to the operating system.

Run python check_lr.py for the optional 9 m M4 comparison. It is independent of Run all. See [the pilot](reference/pilot/lr_pilot.csv).

## Included examples

- [The planned matrix](reference/pilot/planned_matrix.csv) lists all 2,160 inputs before the two model runs. [The four-pressure pilot](reference/pilot/pilot_pressure_comparison.csv) holds the 600 × 400 mm panel at 10 mm. The three neighbouring pilot sensitivity tables use the RINA plate of 10.080059 mm. Full results are generated only when you run a study.


See [the numerical check report](reference/verification_example.pdf) for a checked run of the supplied example.

[Run all preview](reference/hdpe_matrix.png) and [completed validation](reference/hdpe_validation_done.png) are captures from the Tk interface on Linux. Windows fonts and spacing may vary. The panel sweep was not completed for these examples.
