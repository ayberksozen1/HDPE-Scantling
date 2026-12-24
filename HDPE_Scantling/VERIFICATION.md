# Solver verification and PE100 coupon comparison

<p style="color:#b21220"><strong>Research use only.</strong> Results may contain errors. <strong>Do not use for production or construction.</strong></p>

HDPE Studies v1.0 covers individual panels of 6–24 m sheet-built HDPE monohulls. The verification cases exercise the solver under specified test conditions. Their results do not validate rotationally moulded boats, whole-hull behaviour or an individual design.

**Project overrides.** This launcher runs its own reference cases. Changing FEM material inputs or choosing a custom M7 mesh in the interactive project leaves those checks unchanged. Compare the selected response law with measurements from the relevant material and repeat a mesh study for the case of interest. Applying a QLV scale factor changes the fitted amplitudes and requires separate justification.

## In this application

Choose **Verification** in the top bar. The window lists the seven numerical checks below, the plate-theory and large-deflection comparisons, the stored comparison with CalculiX 2.24 and two descriptive material comparisons. It opens on `reference/verification/stored.json`, the record computed for this release. **Recompute on this computer** runs `verification.py` and writes `panel_runs/verification/verification.json`. From a terminal:

```sh
python verification.py           # full set, 23 solves
python verification.py --quick   # M3 plates and three load levels, 16 solves
```

The process returns zero when every criterion is met and two otherwise. The seven numerical checks are computed by `verify.py`, the same file as in the HDPE Studies package.

### Plate theory and large deflection

| Check | Case | Reference | Criterion |
|---|---|---|---|
| Linear plate, all edges clamped | 600 × 600, 500 and 400 × 10 mm, 10 kPa, LIN, M4 | w = α q b⁴ / D with α from Timoshenko and Woinowsky-Krieger (1959), Table 35 | Centre deflection within ± 2 % |
| Linear plate, all edges simply supported | Same panels | α from Table 8 of the same book | Centre deflection within ± 2 % |
| Large deflection, clamped, b/a = 1.5 | 600 × 400 × 4 mm, ν = 0.316, NL, M4, ten load levels up to w/h ≈ 2 | Levy and Greenman (1942), NACA TN-853, Table 6 | Centre deflection within ± 2 % |

The tabulated plate coefficients assume a thin plate without shear deformation. A solid model of a 10 mm plate deflects slightly more where shear matters, most visibly with simply supported edges.

### Study cases in other solvers

Twelve cases of the study matrix (six panels, clamped and simply supported, NL, M4, 23 °C) were exported with `deck_export.py` and solved by CalculiX 2.24 as written. The record `reference/verification/external.json` holds both centre deflections for every case. The criterion is the one used for the stored CalculiX 2.20 comparison: a difference of at most 0.0001 mm. The same record holds the twelve cases solved with Abaqus/Standard 2025 (C3D20R) and Simcenter Nastran 2612 (SOL 401, CHEXA 20) on the same nodes, with the criterion used for the published plate solutions, ± 2 %. Differences of this program from Abaqus are −0.6 to −0.02 % and from Nastran −0.2 to +1.2 %. These comparisons are stored only.

### Study cases

**Study cases** loads the same twelve cases (`reference/study_cases.json`). After a solve the application shows the centre deflection, both bending stresses and the peak von Mises stress beside the study values. `tests/test_verification.py` checks that the study values and the stored CalculiX comparison refer to the same deflections.

## In the HDPE Studies package

In the separate HDPE Studies package, choose **Validation** in `HDPE_STUDIES.bat` on Windows and click **Start** or use the following command after installing the dependencies.

```sh
python validation.py
```

Open `verification_report.pdf` in the selected archive. Choosing Validation or running `python validation.py` creates `VALIDATION_RESULTS.zip`. The standalone command includes the raw fields and input hashes listed below. Page 1 compares two Python solutions with stored CalculiX results and checks compression and relaxation calculations. Page 2 compares the material law with PE100 pipe coupon readings. Page 3 includes loading histories, bending stress recovery, a rotation test, prism creep and coupon errors by phase. The standalone command recomputes all seven numerical checks without running the case matrix or mesh study. No local CalculiX installation is required.

The ZIP is created in the application folder. A completed run replaces the previous ZIP at the same location. Choose another directory with `python validation.py --out my_checks`. The process returns zero when all numerical checks pass and two when a completed report flags a numerical discrepancy. For raw data only, use `python verify.py --out verification`.

## Reading the standalone results

| File in the ZIP | Contents |
|---|---|
| `verification_report.pdf` | Three-page report |
| `solver_checks.png`, `coupon_comparison.png`, `extended_checks.png` | Individual report pages |
| `verification.json` | Numerical errors, pass flags and coupon statistics |
| `patch.csv` | Coordinates and computed and analytical displacement components at every node |
| `relaxation.csv` | Digitized readings, model stresses, numerical integral and errors |
| `LIN/`, `NL/` | Python field arrays and panel summaries |
| `input_sha256.json` | SHA-256 digests of the four reference and coefficient files |

## Numerical criteria

The tolerances are project-specific. Passing checks establish agreement for the quantities and examples listed below. Class compliance and experimental panel validation require separate evidence.

| Check | Reference | Criterion |
|---|---|---|
| `patch` | Analytical uniform compression with free lateral expansion | Maximum absolute displacement error < 10⁻¹⁰ mm. Both load error and equilibrium residual < 10⁻¹⁰ N. |
| `LIN` | Small-displacement linear elastic solution from CalculiX 2.20 | Maximum displacement difference across three centre nodes ≤ 0.0001 mm. |
| `NL` | Geometrically nonlinear elastic solution from CalculiX 2.20 | Maximum difference across six centre displacement comparisons ≤ 0.0001 mm. |
| `qlv_integration` | Independent numerical quadrature of the uniaxial relaxation integral | Maximum absolute stress difference at 84 reading times ≤ 0.0001 MPa. |
| `bending` | Exact stress tensor, von Mises stress and two through-thickness bending components for prescribed quadratic displacement | Maximum error < 10⁻⁹ MPa. |
| `rotation` | Stress under rigid rotation and rotation of first Piola stress after preloading in NL and QLV | Maximum component error < 10⁻⁹ MPa. |
| `qlv_creep` | Unconfined pressure-driven prism compared with a scalar history sum | Maximum nodal component error over 16 times < 10⁻⁷ mm. |

### Numerical rejection checks

The peak free-DOF residual must be at most 1.01 × 10⁻⁴ N and the peak reaction imbalance at most 0.01 N. Both must also be at most 1% of the final applied force. The relative test catches small loads where an absolute tolerance could exceed the entire load. These are numerical screens. They provide no structural acceptance criterion. A linear centre deflection reaching the plate thickness triggers a warning to examine geometric nonlinearity.

### Compression test

An 8 × 6 × 3 mm prism has two cells along each axis, split at 41% of the axis length. The eight 20-node elements use two Gauss points along each axis. Each face on a coordinate plane is restrained only in its normal direction. The upper face carries 14 kPa, giving a resultant load of 0.672 N. With E = 950 MPa, ν = 0.45 and pressure p in MPa, the analytical displacement vector is (νpx/E, νpy/E, −pz/E).

### Panel comparison

The clamped panel measures 600 × 400 × 10.080059098 mm and carries 14 kPa. Two planes of symmetry reduce it to one quarter. The two outer edges are fixed through the full thickness. The quarter model uses 18 × 12 × 4 elements, 4,533 nodes, E = 950 MPa and ν = 0.45. In the nonlinear model pressure follows the changing face normal. The separate `nonlinear_dead.dat` case uses forces of fixed direction and is excluded from this check.

Python reads −Uz for node 1913 at the final load factor from `reference/ccx/linear.dat` and `reference/ccx/nonlinear_p2.dat`. The reference deflections are 7.706006 mm and 6.274051 mm. Differences below the last printed decimal are subject to rounding. Both maps show the Python midsurface values reflected across the symmetry planes. The two CalculiX references use mesh M3, so the verification models retain that grid even when the parametric study uses M4. Both full-load comparisons use the centre nodes at the bottom, middle and top of the thickness (1, 1913 and 3825). The NL verification uses twelve increments to match the stored 25%, 50% and 75% load levels directly at the middle node. This gives nine displacement comparisons in total. The `comparisons` lists in `verification.json` record each one. CalculiX comparisons cover centre displacements only. Mesh convergence and experimental agreement require separate evidence.

To rerun the references locally, work inside a **copy** of `reference/ccx` and run `python plate_ccx.py`. The script uses the `ccx` executable or the path in the `CCX` environment variable. Downward displacement is negative in the `mid_Uz_mm` column of the regenerated `summary.csv`.

### Additional mechanical checks

The bending check prescribes a displacement field on a 600 × 400 × 10 mm panel, using 12 × 8 × 4 full-panel elements. It evaluates the field routine directly, without solving for boundary reactions. For curvature κ = 0.0005 mm⁻¹, the imposed components are uₓ = κx(z − h/2), uᵧ = 0 and u_z = −κx²/2. In small strain, only εₓₓ = κ(z − h/2) is nonzero. The normal stresses are (λ + 2μ)εₓₓ, λεₓₓ and λεₓₓ, where λ and μ are the Lamé constants. The bending components are (λ + 2μ)κh/2 and λκh/2. This tests stress recovery under a prescribed field. It does not establish peak edge stress accuracy on an arbitrary grid.

The rigid rotation check uses a 0.61 radian rotation R about the y axis. It checks zero stress for a pure rotation from an unloaded state. After a mixed extension and shear preload it checks P(RF) = RP(F), holding the material history fixed.

The creep calculation uses the same 8 × 6 × 3 mm prism and free lateral expansion as the linear compression check. Its synthetic pressure reaches 4 MPa at 5 s, then remains constant until 1,000 s. This is a constitutive test load. It has no role in the vessel pressure matrix. At each accepted interval an independent scalar root solve balances P₃₃ + p(1 − νε)² = 0 with compressive strain ε < 0. The scalar calculation sums the full history of exponential-kernel integrals over piecewise-linear changes in spring response exp(kε) − 1. Its time grid matches the FE solver. Agreement tests the implementation and material-state updates under a held load. This shared time discretization does not establish time-step convergence or physical accuracy in compression.

### PE100 coupon readings

[Yan et al. (2025), Construction and Building Materials, 482, 141736](https://doi.org/10.1016/j.conbuildmat.2025.141736) tested coupons taken in the circumferential direction from PE100 pipe at 23 °C. The bundled `reference/validation/yan23.csv` contains readings previously digitized from Figures 4b, 11 and 17b. Figure 11 moduli were multiplied by the target strains. Five seconds were added to Figure 4b times to account for loading. The `time_band_s` and `stress_band_MPa` columns estimate graph-reading uncertainty.

Each strain history starts from a fresh material state. The three-dimensional quasi-linear viscoelastic (QLV) law is updated at 256 equally spaced ramp intervals and all additional reading times. Axial stretch is 1 + ε, with both transverse stretches set to 1 − νε. Nominal axial stress P₁₁ is checked against independent quadrature of the relaxation integral with the same coefficients. This checks time integration. The coefficients in `fe/fit23.json` stay fixed throughout the run.

| Group | History | Readings |
|---|---|---:|
| `fit_5s` | 5 s ramp to 1%, 2%, 3% or 4% strain, used for fitting | 52 |
| `holdout_5s` | 5 s ramp to 1.5% strain, excluded from fitting | 13 |
| `holdout_120s` | 120 s ramp to 4% strain, excluded from fitting | 19 |

The model curves on page 2 use the continuous relaxation integral. The `yan23_data` section reports mean absolute error (MAE, MPa) and mean absolute percentage error (MAPE) against digitized readings from each group. It also reports root mean square error (RMSE), signed mean error (bias, predicted minus measured), maximum absolute error, and separate summaries by phase and target strain. Loading points precede the ramp endpoint, values exactly at that endpoint form a separate group, and later points describe the hold. The 120 s history includes seven loading and twelve hold readings. Each observation has equal weight. These descriptive errors do not affect the numerical pass flag. Repeated readings along a history come from the same study and cannot be counted as independent experimental replicates. An independent pressure test of a rectangular panel made from welded extruded PE100 sheet is still needed for structural validation.


## Interpreting mesh sensitivity

In a separate check of the supplied 600 × 400 × 12 mm panel at 14 kPa (NL, default material), the M3–M4 changes relative to M4 were 0.218% in centre deflection, 1.700% in Bx and 1.443% in By. Peak von Mises stress changed from 4.745 to 5.058 MPa (6.194%) and peak effective strain changed by 6.082%. See the two diagnostic columns in the convergence table.

A further custom M7 grid of 60 × 38 × 4 full-panel elements gave 4.283 mm and 5.205 MPa. Compared with M7, M4 differed by 0.105% in deflection and 2.825% in peak stress. These checks varied the in-plane grid, with four layers maintained. Integration points move as the grid changes. Peak values may occur at different coordinates. This comparison alone establishes neither convergence of local fields nor physical validation.
