# ISO reference pressure for a motor monohull

<p style="color:#b21220"><strong>Research use only.</strong> Results may contain errors. <strong>Do not use for production or construction.</strong></p>

HDPE Scantling v1.0 estimates a local reference pressure in kPa for one rectangular bottom or side shell panel of a 6–24 m sheet-built HDPE monohull. It excludes rotationally moulded boats and whole-hull structural analysis. It uses [ISO 12215-5:2019, edition 2, corrected March 2024](https://www.iso.org/standard/69552.html). See clauses 1, 3, 6–9, Tables 3, 4, 6–9 and 12, and Annex J. Consult the complete standard for any formal assessment.

**PE100 scope matters.** Clause 1 covers unreinforced plastic only below 6 m hull length. Every unreinforced PE100 hull in this application lies outside that material scope, including a 6 m hull. The ISO calculation supplies only a reference load for a research comparison. The application performs no ISO scantling or compliance check and does not implement Annex D.

## Set up the panel and hull

Choose the ISO pressure source alone or alongside the two class methods. Supply the actual dimensions and loading condition. The example defaults describe a calculation check and should be replaced for each vessel.

| Input | Meaning |
|---|---|
| Panel length and width, mm | Long and short unsupported spans. Their product sets the design area. Thickness affects the FE response independently. |
| Hull and waterline lengths, m | Use 6 ≤ LH ≤ 24 and 4 ≤ LWL ≤ LH. A blank LWL inherits LH. Check this approximation. |
| Station | Use the panel centre distance from the aft end of the loaded waterline divided by LWL. Zero is aft and one is forward. |
| Maximum speed, kn | Use the manufacturer's maximum in calm water at maximum loaded mass. A blank ISO speed inherits the general speed. Verify whether service speed represents this condition. |
| Category and duty | Choose the actual design category A–D. Recreational and bareboat rental / charter allow A–D. Light workboats allow C (Force 5 and Hs 1 m maximum) or D. These use the standard pressure path through 50 kn. Heavy applies only the heavy-duty workboat acceleration provision of Table J.3. |
| Mass, kg | Maximum loaded mass mLDC, including the applicable loads. |
| Chine beam BC, m and deadrise, degrees | Measure both 40% of LWL forward from the aft end. The panel station can differ. The evaluation limits deadrise to 10–30°. |
| Canoe-body depth TC, m | Maximum submerged canoe-body depth below the loaded waterline. Exclude appendages. Check this independently of the local draft. |
| Side-panel centre ZQ and local chine ZC, m | Heights at the panel station, relative to the loaded waterline. Subtract the waterline elevation from baseline elevations. A submerged chine has negative ZC. |
| Theoretical side/deck limit ZSDT, m | Computed from LWL and station. The software accepts 0 ≤ ZQ ≤ ZSDT, −TC ≤ ZC ≤ ZQ and ZC < ZSDT. |

Check the whole panel against the zone definitions in Table 4 and Figure 6. The bottom boundary may change between displacement and planing. The program does not infer a local zone from deadrise at the 40% station. For side plating it uses the signed chine height in the planing interpolation. Check that the input point and whole panel fall in the relevant zone for every mode evaluated. The software cannot detect panels spanning different zones. Ensure equivalent physical locations when comparing ISO waterline heights with class elevations measured from a baseline.

The module excludes mixed-zone panels, transoms, decks, stiffeners, multihulls, sailing craft, racing-only craft and special workboat loads. It assumes an intact motor monohull. The FE model applies the chosen load as uniform static pressure. The result cannot predict an impact time history.

## Read the calculation

- **Craft and mode.** The declared maximum determines the craft type. The threshold for a planing craft is 5 times the square root of LWL in metres, with speed in knots. A planing craft can still be governed by displacement pressure.
- **Bottom.** The evaluator selects the larger bottom candidate under clause 9.1. Below the planing threshold it retains the two-candidate comparison for research and explicitly flags the planing value as an extrapolation because Table 1 limits use of speed. Check that warning before using a low-speed result.
- **Side.** Below the threshold the displacement candidate governs. At or above it, categories A and B take the higher side candidate. Categories C and D take the side pressure for the mode with the higher bottom pressure evaluated on the same panel area. On an exact bottom tie, the implementation takes the higher side pressure.
- **Factors.** The audit uses D for displacement and P for planing. PBMD and PBMP are bottom candidates. PSMD and PSMP are side candidates. Each includes its own minimum. The same bottom minimum expression is evaluated with each mode's longitudinal factor. Side interpolation applies separately to the base and the minimum. The planing bottom base includes the square root of the category factor. The side calculation includes the category multiplier for both modes.
- **Dynamic factor.** The standard path accepts up to 50 kn. If the first factor exceeds 3, the adjusted factor is bounded at 3 and 6 before taking the lesser value. The longitudinal factor uses a minimum dynamic input of 3. This lower bound does not raise the planing base pressure. Heavy uses only the first factor, capped at 8. The implementation uses the explicit clause 8.4 value of 1 for the longitudinal factor everywhere at 8.
- **Workboats.** Verify service conditions against Annex J. Heavy duty is restricted to the applicable upper C, B or A cases and excludes D. The module does not verify operating conditions, maintenance, speed-reduction guidance or additional structural provisions.

## Reproduce the numerical check

Use a 600 × 400 mm panel, LH and LWL both 9 m, station 0.5, maximum speed 20 kn, category B, standard duty, 3,500 kg, BC 2.2 m, deadrise 18°, TC 0.5 m, ZQ 0.25 m and ZC 0 m. Evaluate bottom and side separately. Use these as two hypothetical panel zones.

The design area is 0.24 m² and the theoretical deck elevation is 0.9291 m. The dynamic factor is 2.792957. Both longitudinal factors are 0.8995. The area factors are 0.720155 and 0.521851 for displacement and planing. The following numbers come from a separate decimal evaluation of this example.

| Pressure, kPa | Displacement | Planing | Selected |
|---|---:|---:|---:|
| Bottom | 28.741307 | 29.025698 | **29.025698** |
| Side | 19.118143 | 6.480000 | **19.118143** |

The planing side candidate increases from 5.918477 to the applicable minimum of 6.48 kPa. Category B keeps the higher side pressure. The governing mode therefore differs between the two panel zones.

Run `python -m unittest discover -s tests -p test_iso_pressure.py -v` from the application directory. These tests check arithmetic, selection, limits and rejected inputs. They provide no experimental validation of pressure, material behaviour or FEM results.
