# HDPE Scantling v1.0   /   2026

<p style="color:#b21220"><strong>Research use only.</strong> Results may contain errors. <strong>Do not use for production or construction.</strong></p>

Local panel analysis for 6–24 m sheet-built HDPE monohulls. Rotationally moulded craft, multihulls and whole-hull analysis are excluded.

**Panel FEM** and **Class Rules** are two tabs in one project. They share the vessel, geometry, panel thickness and selected pressures. You can compare the thickness suggested by a rule with the response at your chosen thickness. The independent batch study instead solves for thicknesses calculated from the selected rules.

See [the LR 2026 implementation](LR_PRESSURE.md) and [the side report](reference/LR_2026_side_9m.pdf).

## At a glance

| You want to | Do this |
|---|---|
| Start the program | Double-click `HDPE_SCANTLING.bat` (Windows) or run `python studio.py` |
| Read the user guide with screenshots | Open [docs/HDPE_Scantling_Manual.pdf](docs/HDPE_Scantling_Manual.pdf) |
| See how the solver was checked | **Verification** in the top bar, or [VERIFICATION.md](VERIFICATION.md) |
| Repeat the checks on your computer | **Verification → Recompute on this computer**, or `python verification.py` |
| Repeat a case of the accompanying study | **Study cases** beside Save as, then **Run FEM analysis** |
| Repeat a case in Abaqus or Simcenter Nastran | **Export ZIP**: every LIN and NL case holds `panel_abaqus.inp` and `panel_nastran.dat` |
| Make a figure for an article | The **Figure** menu beside the camera: 89, 140 or 183 mm at 600 dpi |
| Cite the software | **About**, or `CITATION.cff` |
| Run the automated tests | `python -m unittest discover -s tests` |

Contents: [Start on Windows](#start-on-windows) · [Projects](#save-a-project-and-return-to-it) · [Results and reports](#manage-results-and-reports) · [Loads](#set-the-shared-load) · [Class Rules](#class-rules) · [Panel FEM](#explore-one-panel) · [Models and evidence](#models-and-evidence) · [Verification and study cases](#verification-and-study-cases) · [Command line](#command-line) · [Examples](#included-examples) · [Licence and citation](#licence-and-citation)

## Start on Windows

1. Extract the entire ZIP into a writable local folder, for example `C:\HDPE_Scantling`. Keep the files and subfolders together.
2. Install [64-bit Python for Windows](https://www.python.org/downloads/windows/) if needed. Python 3.12 is recommended. Enable the Python launcher or add Python to PATH.
3. Double-click **HDPE_SCANTLING.bat**. It calls `PE100_SETUP.cmd` to create or reuse the local `.venv`. The first installation of NumPy, SciPy and Matplotlib requires internet access. You can then work offline.
4. Keep the console open. On supported Windows systems, the program opens a dedicated application window using Edge or Chrome. If unavailable, it opens the default browser. To choose a regular browser tab directly, run `python studio.py --browser` in the configured environment. If no window opens, paste the complete local URL from the console into a browser on this computer. Each session gets a new URL.

The server listens on `127.0.0.1` only. Analysis files stay on your machine. The software does not upload results. If a moved installation fails to start, close all modules, rename `.venv` and relaunch to rebuild it.

## Save a project and return to it

1. Choose **New** for a fresh case. Click **Save** (Ctrl+S) or the project title. Enter the project name, project date and optional research notes. The project date belongs to the case. The year 2026 in the author credit identifies the software.
2. Save again after a solve to link the completed analysis and selected view. Use **Save as** (Ctrl+Shift+S) before exploring alternatives to keep a separate copy.
3. Choose **Open** (Ctrl+O) to reopen a local project. The program checks linked results before displaying them. If a run is missing or its inputs no longer match, review the project and solve again.

Project records in `projects/<id>.hdpe.json` link to results in `panel_runs` or the supplied `example`. Keep these folders together when backing up the installation. Keep `work` to resume batch runs.

To transfer a case, click the project title and choose **Download inputs**. On the other computer choose **Open → Import file**, select the `.hdpe.json` file and save it locally. Review the date and material settings after importing. Portable files contain inputs and view settings. Rerun FEM to create the results there or send the separate result ZIP to share the original solved data.

## Manage results and reports

- Use the **result controls** to split the view in half, switch to full screen, restore the normal layout, minimise the results to a tab or close and reopen them. Closing a result view leaves its files on disk.
- **Window** acts on the whole application. In a supported Windows app window, you can minimise, fit the left or right half of the screen, maximise, restore or move to a browser tab. In a regular tab, use the browser and operating system for window placement. The native Windows controls still require testing on Windows.
- **A4 PDF** and **Export ZIP** use the active tab. The A4 report records the project name and date. In **Class Rules**, review the pressure and thickness comparison. In **Panel FEM**, choose a completed load, model and mesh first. The report summarises the solved cases and includes maps for the selected result. Use the separate ZIP export for the underlying data.
- **Help** or **F1** opens the searchable handbook. Look up a rule, equation, input or worked example. Press **Esc** to return without losing edits in the pressure window.
- To exit, finish or cancel any running solve, save the project and use the quit action under **Window**. If the browser tab has already closed, press **Ctrl+C** in the console to stop the server.

## Pressure units

Select kPa, Pa, MPa, bar, mbar, psi, kgf/cm² or N/mm². Changing only the unit preserves the solved panel. The displayed value and any new A4 report follow the selection. The original FEM ZIP keeps the settings at the time of solution. Exported numeric fields named kPa always use kPa. Stress remains in MPa.

## Set the shared load

Enter the long span, short span and thickness in mm. Open **Pressure & vessel**, choose **Bottom** or **Side** and select a source. Check the station sketch, live pressures and warnings. **Apply settings** keeps the edits. **Cancel** discards them.

| Source in the dialog | FEM loads per model and mesh at the entered thickness | RINA and BV thickness calculations |
|---|---|---|
| Manual | One pressure in the selected unit | Both use the entered pressure. |
| RINA | One RINA pressure | Both use RINA pressure. |
| Bureau Veritas | One BV pressure | Both use BV pressure. |
| ISO 12215-5 | One ISO reference pressure | Both use ISO pressure. |
| TL | Midship p1, 2019 | Both use the TL component. No TL thickness. |
| LR | Midship shell, July 2026 | Both use the LR component. No LR thickness. |
| RINA + BV | Two separate loads | Each uses its own pressure. |
| RINA + BV + ISO | Three separate loads | Each uses its own pressure. A separate table compares both at ISO pressure. |

- **Vessel.** Enter hull length LH from 6 to 24 m. The waterline length LWL may be shorter, from 4 m up to LH. Enter speeds in knots. A blank LWL follows hull length. Measure station x/LWL forward from the aft end of the waterline. Editing LH alone keeps the existing section dimensions and mass. **Scale 9 m example** supplies illustrative dimensions and mass. For exact batch reproduction, use the unrounded section dimensions from `inputs/hulls.csv`, the same zone and station, and the actual rule thickness from the paired case. Replace them with data for your vessel.
- **Navigation and vessel type.** Select a profile separately for each method. [NAVIGATION.md](NAVIGATION.md) documents supported profiles and exceptions. For TL or LR set the station to 0.5 and read [TL_PRESSURE.md](TL_PRESSURE.md) or [LR_PRESSURE.md](LR_PRESSURE.md). Neither method evaluates slamming.
- **ISO.** For a motor monohull, check design category, duty, loaded mass in kg, chine beam and deadrise at 0.4 LWL, canoe depth and maximum speed at full load in calm water. Blank maximum speed follows the general speed. For sides, measure panel centre ZQ and chine ZC relative to the loaded waterline. See [ISO_PRESSURE.md](ISO_PRESSURE.md).

**ISO 12215-5:2019 covers unreinforced plastic only below 6 m hull length.** For unreinforced PE100 at 6 m or longer, the load is outside that material scope and is for research comparison only. The software supplies an ISO reference pressure only. It performs no ISO scantling or compliance check at any length.

## Class Rules

Switch to **Class Rules** to inspect the shared case. For a common-pressure comparison, select a single pressure source. To compare the two rule pressures, select **RINA + BV** or **RINA + BV + ISO**.

1. Select **Required thickness**, **Pressure** or **Thickness margin**. Choose a method by its bar or menu. The plate shows one scalar value on the chart scale. The vertical line marks the entered thickness. A negative margin indicates a shortfall against that estimate.
2. **Use t** copies the unrounded estimate into the shared thickness field. Switch to **Panel FEM** and solve again for the revised thickness. Check the applied pressure and material assumptions before comparing estimates.
3. The ZIP export includes a multipage `rule_report.pdf`, `calculation.json`, `inputs.csv`, `rules.csv`, `loads.csv`, `details.csv` and `warnings.csv`. ISO cases add `iso.csv` and **RINA + BV + ISO** adds `iso_cross.csv`. **Save PNG** stores the colour scale and selected value.

Only RINA supplies a deflection estimate, using the entered thickness. IRS provides a pressure-independent thickness reference at 6–24 m in 3 m increments and 10–45 kn in 5 kn increments. Other inputs leave this estimate unavailable. LR and TL supply pressures only. For LR the side uses the paired bottom pressure with δf = 1 assumed for plating. These comparisons confer no approval.

## Explore one panel

The supplied **Panel FEM** example uses 600 × 400 × 12 mm, 14 kPa, NL and M3. Its centre deflection is about 4.269 mm. The independent solver check uses a thinner plate, so its reference deflection differs.

1. Set the dimensions and load as above. Review rule estimates and warnings. Δt equals entered thickness minus calculated thickness.
2. Select the response model and review **Material & mesh**. Choose **Apply settings**, then click **Run FEM analysis**. Select **Solve all three densities** to check refinement for each load and model. Edits update the rule preview. Run again to update the fields.
3. Select a result, field and component. Switch between **Plan** and **3D**, drag to rotate, scroll to zoom and hover to probe. Toggle **Mesh overlay** or adjust **Deflection**. Check the field legend and use the camera icon to save a PNG.
4. Reopen a recent completed run or click **Export ZIP**. The original remains in `panel_runs/<run ID>/PANEL_RESULTS.zip`. If a solve stops, inspect `worker.log` in the same folder.

### Material settings

Open **Panel FEM → Material & mesh** to edit the numerical model. Select **Help → Material defaults** for the complete default table and the scope of each property. The following values apply to the supplied PE100 research case at 23 °C.

| FEM setting | Default | Effect |
|---|---:|---|
| Young’s modulus, `fem_E_mpa` | 950 MPa | Elastic stiffness for LIN and NL. QLV uses the fitted relaxation law. |
| Poisson’s ratio, `fem_nu` | 0.45 | Applies to all three response models. The accepted range is 0–0.49 inclusive. |
| QLV amplitude scale, `fem_qlv_scale` | 1.0 | Multiplies the fitted stress amplitudes. Shape parameter and relaxation times stay fixed. |
| Yield reference, `fem_yield_mpa` | 22 MPa | Used only to compare peak von Mises stress with a reference value. It has no effect on the solution. |

Enter positive finite values for modulus, amplitude scale and yield reference. A scale of 1.0 retains the original QLV amplitudes. A changed scale does not establish a new material calibration. The fitted data came from pipe coupons. At the default scale, the QLV instantaneous initial tangent is about 940.756 MPa. This tangent is distinct from the 950 MPa LIN and NL modulus. Verify the response of the actual sheet before interpreting design margins. No plastic flow, damage or failure model is included.

**The class checks retain their own reference values** of 22 MPa yield stress and 950 MPa for the RINA deflection modulus. FEM changes leave the class inputs, fixed batch study and independent verification cases unchanged. When comparing results, document any difference in material assumptions.

### Mesh and deflection controls

Choose **Coarse (M2)**, **Medium (M3)** or **Fine (M4)**. With **Solve all three densities** enabled, the active density buttons select the solved fields after completion. For each load and model, check the convergence table. A single level cannot demonstrate convergence. If multiple models or pressures were solved, use the result selector to change case.

**Custom M7.** In **Material & mesh**, enter the number of elements across the **full panel** along X (long edge), Y (short edge) and Z (thickness). Use even integers, X = 8–96, Y = 8–48, Z = 2–8, and keep X × Y × Z at or below 9,216. The solved quarter uses X/2 × Y/2 × Z elements. For example, 36 × 24 × 4 gives 3,456 full-panel elements and 864 solved elements. Nominal element dimensions equal length/X, width/Y and thickness/Z in mm. At 600 × 400 × 12 mm, this gives 16.67 × 16.67 × 3.00 mm elements. Inspect element proportions and refine with care. The automatic three-grid study uses M2, M3 and M4 only. To compare custom grids, save separate cases and keep the pressure, geometry and material fixed.

**Mesh properties** shows the mirrored full-panel grid, unique node count, element count, nominal undeformed dimensions and the free degrees of freedom of the actual quarter model. Expand **Compare all densities and solver counts** to compare grid dimensions, element edge ratios, full and quarter counts, and constraint counts. The mesh preview comes from the same grid generator as the solver. Each interactive archive includes `mesh_parameters.csv`, with a flag indicating which densities were solved.

**Auto scale** changes vertical displacement for clarity. It targets 14.2% of the short span for a nonzero peak and limits the multiplier to 0.01–500. **True ×1** uses the actual vertical displacement. **Off** displays the undeformed geometry with the selected colours. More multipliers are in the adjacent menu. View scale has no effect on values, contours, probes or the solved model.

Use **Section** for a centreline cut at Y = 0. The dashed line marks the original midplane. The coloured strip follows midplane deflection and keeps the original thickness for display. It does not show computed thickness change. **Plan** uses the undeformed in-plane coordinates. Select **Mesh** for the undeformed grid.

### Read the fields and exports

Panel coordinates originate at the centre in plan. X follows the long span and Y follows the short span. The loaded face is at Z = t. Positive downward deflection is w = −Uz.

- Midplane corner nodes supply displacement components and magnitude. The summary maximum over all nodes can differ from a midplane maximum.
- Stress and strain maps use Gauss points. Von Mises and principal extrema are taken through the thickness. Face stresses use the nearest sampled depth without extrapolation. Bending components use the stress moment, for example bᵧ = (6/t²) ∫ σᵧᵧ(Z) (Z − t/2) dZ. Check the signed direction and field definition before comparing stresses.
- `fem.csv`, `rules.csv`, `input.json` and `result.json` describe the run. Each load/model/mesh folder includes `panel_maps.png`, `panel_maps.pdf`, field CSVs, `field.npz`, load history and `panel_fields.vtk` for ParaView. The interactive VTK contains reflected 3D cells, nodal displacements, cell stress averages and selected cell peaks. The raw arrays retain the solved quarter.
- Each LIN and NL case folder also holds `panel_abaqus.inp` (Abaqus/Standard, also read by CalculiX) and `panel_nastran.dat` (Simcenter Nastran, SOL 101 or SOL 401) with the same quarter mesh, supports, material and pressure, so the case can be repeated in another code. See `deck_export.py` for the differences to expect. QLV has no such files.
- `material.csv` records the FEM inputs and active modulus for each solution. For QLV, `fem_effective_E_mpa` is the scaled instantaneous initial tangent. The final peak von Mises stress divided by the yield reference appears as `peak_vm_over_yield`. This dimensionless ratio alone cannot establish a permissible design or safety factor.
- New panel runs include `loads.csv`, `vessel_and_panel.csv` and `class_factors.csv`. ISO cases add `iso_factors.csv` and **RINA + BV + ISO** adds `sizing_at_iso_pressure.csv`.
- An interactive three-density study adds `mesh.csv` and convergence plots. The separate HDPE Studies refinement study uses separate inputs.

## Models and evidence

The solver uses quarter symmetry, 20-node hexahedra and 2 × 2 × 2 Gauss integration. **LIN** is small-displacement elasticity. **NL** is geometrically nonlinear St. Venant–Kirchhoff elasticity. Both default to E = 950 MPa and ν = 0.45. **QLV** is quasi-linear viscoelasticity calibrated to PE100 pipe coupons at 23 °C. For NL and QLV, pressure follows the deforming surface over ten nominal increments with adaptive subdivision. The five-second ramp represents physical time for QLV. There is no sustained-load hold.


The [verification notes](VERIFICATION.md) define every check and its criterion. The [sample verification report](reference/verification_example.pdf) comes from the separate HDPE Studies package and shows the same seven numerical checks as a three-page PDF.

**Temperature and edge support (6.3).** Material & mesh sets the panel temperature (0–80 °C, default 23 °C) and the edge support. The temperature scales the short-term stiffness of all three models by the PE100 law of Yan et al. (2025); see [TEMPERATURE.md](TEMPERATURE.md). Simply supported edges hinge on the mid-thickness line and cannot pull in. Clamped and simply supported edges bound a panel between stiffeners.

## Verification and study cases

**Verification** in the top bar lists every solver check with its reference value, the value of this solver, the difference and the criterion:

| Group | Reference | Criterion |
|---|---|---|
| Numerical checks (7) | Closed-form solutions, stored CalculiX 2.20 output, independent integration | Fixed absolute tolerances, see VERIFICATION.md |
| Linear plate theory (6) | Timoshenko and Woinowsky-Krieger (1959), Tables 35 and 8 | Centre deflection within ± 2 % |
| Large deflection of a clamped plate (10) | Levy and Greenman (1942), NACA TN-853, Table 6 | Centre deflection within ± 2 % |
| Independent solver (12, stored) | CalculiX 2.24 on the Abaqus-format decks this program exports | Centre deflection within 0.0001 mm |
| Commercial solvers (12 + 12, stored) | Abaqus/Standard 2025 and Simcenter Nastran 2612 on the same nodes | Centre deflection within ± 2 % |
| Material law and temperature factor | PE100 coupon readings and tensile moduli from the literature | Descriptive, no criterion |

The window opens on the record computed for this release (`reference/verification/stored.json`). **Recompute on this computer** solves the cases again with your Python installation and shows the new record beside the stored one. The quick set uses mesh M3 for the plates and three of the ten load levels. The comparisons with CalculiX, Abaqus and Nastran are stored only, because recomputing them needs those programs. A panel solve and a recomputation cannot run at the same time.

These checks show that the solver handles its equations correctly for the listed cases. They are not an experimental validation. An independent pressure test of a welded PE100 sheet panel is still needed.

**Study cases** beside Save as loads one of twelve cases of the accompanying study: six panels of the HDPE Studies v1.0 case matrix, each with clamped and with simply supported edges (`reference/study_cases.json`). Loading sets the panel, the pressure, mesh M4, the nonlinear elastic model and the edge support. After **Run FEM analysis**, a table under the reference limits shows centre deflection, both bending stresses and peak von Mises stress of your run beside the study values.

## Command line

From the package folder, use an active virtual environment. On Windows the launcher installs dependencies in `.venv`. The commands below are independent options.

```sh
python -m pip install -r requirements.txt
python studio.py
python studio.py --browser
python studio.py --no-browser
python custom_run.py inputs/panel.json
python verification.py --quick
```

`--no-browser` starts only the local server. Paste its printed address into a browser on the same machine. `verification.py` recomputes the solver checks and writes `panel_runs/verification/verification.json`; leave out `--quick` for the full set.

## Included examples

- **[9 m workboat](reference/Workboat_9m.hdpe.json)**. Use **Open → Import file** with this portable file. Select **Run FEM analysis** for three separate linear M2 solutions. The demonstration uses a 600 × 400 × 12 mm bottom panel at 20 kn. It illustrates the workflow only. Run a mesh study and select an appropriate material model for any research comparison.
- **[FEM A4 report](reference/HDPE_Scantling_FEM_A4.pdf)** and **[Class Rules A4 report](reference/HDPE_Scantling_Class_A4.pdf)** were generated from the same three-load case. The FEM maps show the ISO reference load.
- Select the **?** beside RINA, Bureau Veritas or IRS in the rule comparison for the corresponding equations. The **?** beside the ISO pressure opens its calculation chapter.
- The panel interface loads the calculated example from `example`. Its complete numeric and image exports are in `example/PANEL_RESULTS.zip`.
- [Pressure editor](reference/pressure_dialog.png) shows an LR shell load in mbar.

## Figures and reports for publication

The A4 PDF of a solved case lists the reference limits of the selected result on its Solved cases page, with the same ratios as on screen.

In Panel FEM, the Figure menu beside the camera saves the current view as a 600 dpi PNG sized to a journal column (89, 140 or 183 mm). The image holds the map, colour scale and labels only; put the title, caption and the research notice in the article text.

## Licence and citation

The source code is released under the MIT licence (see `LICENSE`). The research notice above is a warning about fitness for use; it does not change the licence terms.

Cite the software as: Sözen, A. (2026). HDPE Scantling (Version 1.0) [Computer software]. `CITATION.cff` holds the same record, and Help → About shows it with a copy button. Cite the accompanying article as well once it is published.
