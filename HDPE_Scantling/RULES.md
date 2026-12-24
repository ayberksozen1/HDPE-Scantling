# Local plate checks for a PE100 workboat

<p style="color:#b21220"><strong>Research use only.</strong> Results may contain errors. <strong>Do not use for production or construction.</strong></p>

HDPE Scantling v1.0 estimates local scantlings for one flat panel on a 6–24 m sheet-built HDPE monohull. Rotationally moulded boats and whole-hull structural analysis fall outside the application.

## HDPE Scantling · interactive project

Open **Pressure & vessel** in **Class Rules** or **Panel FEM**. Choose **Manual**, **RINA**, **Bureau Veritas**, **Türk Loydu**, **Lloyd’s Register** or **ISO 12215-5** to compare both thickness formulas at one common pressure. **RINA + BV** uses each society’s own pressure. **RINA + BV + ISO** adds an ISO reference load and a separate comparison at that pressure. Choose **Apply settings**. FEM solves each selected pressure separately at the entered thickness. Press **F1** for field definitions. The **Material & mesh** controls change FEM inputs only. Class calculations keep the reference yield value of 22 MPa and the RINA modulus of 950 MPa. When varying FEM material properties, report that difference alongside the compared results.

[CLASS_PRESSURE.md](CLASS_PRESSURE.md) covers the interactive vessel, station and class assumptions. [ISO_PRESSURE.md](ISO_PRESSURE.md) describes the local motor-monohull pressure calculation. Under ISO 12215-5:2019, unreinforced PE100 at hull lengths ≥ 6 m falls outside the material scope. Use those pressures for research comparison only. The software performs no ISO scantling check or approval assessment. See [README.md](README.md) for exports.

## HDPE Studies · fixed batch study

The batch uses the fixed research design below. Interactive settings leave its midship assumptions, input files and pairings unchanged. The batch includes no ISO load.

This research example uses flat, unperforated bottom and side panels amidships on a hypothetical monohull. The batch applies only quasi-static external sea pressure. Comparing multiple thicknesses at constant pressure and multiple pressures at constant thickness separates the two influences on panel response.

**Speed sensitivity.** For the supplied hulls the RINA wave parameter reaches its cap at every speed. The selected BV quasi-static pressure has no speed term. At fixed length, zone and spacing, only the IRS thickness varies with speed in the default matrix. Impact, slamming and the operating envelope require separate checks before drawing conclusions about actual vessel performance.

## Matrix and identifiers

The matrix uses 120 configurations per exposure and 240 total. Each inshore configuration has 12 pairs. Each offshore configuration has 6 pairs. This gives 2,160 pairs before applying two material models. First letter = pressure, second letter = thickness. IRS is a single empirical plate reference. All plate values are unrounded and remain fixed during a pressure cross-comparison.

| Pressure | RINA plate | BV plate | IRS plate | Exposure |
|---|---|---|---|---|
| RINA | RR | RB | RI | Inshore only |
| BV | BR | BB | BI | Both |
| TL p1 (July 2019) | TR | TB | TI | Both |
| LR shell (July 2026) | LR | LB | LI | Both |

Omit the entire RINA plate column offshore. In the pair code LR, L is the July 2026 Lloyd’s Register shell input and R is the RINA plate. Neither TL nor LR supplies a thickness. A prefix O- marks offshore. The code 20-09D400-RB indicates 20 kn, 9 m, bottom panel, 400 mm spacing, RINA pressure on a BV plate. In the zone position, D denotes bottom and B denotes side.

**Service.** The common research mission is a general utility and maintenance workboat without rescue, passenger, towing or special cargo duties. No averaging of class coefficients is used. Inshore maps to RINA moderate (pilot coefficient as required for HDPE) and BV coastal. Offshore maps to BV unrestricted, excluding RINA per RES27 Pt B Ch 5 Sec 3 §1.1.1. These idealised areas do not certify any sea state. For the two pressure-only components use the stated geometric inputs and the loads in [TL_PRESSURE.md](TL_PRESSURE.md) and [LR_PRESSURE.md](LR_PRESSURE.md). The TL component omits the planing impact comparison. LR uses the paired bottom pressure for the side (PSP = PBP) with δf = 1 assumed for plating. Local side pressure is reported separately. Impact branches are excluded. No extra area coefficient is inserted into a formula that lacks one.

**Limit of speed comparisons.** With the shipped hulls, all four selected pressure terms are independent of speed or reach a bound at all four speeds. The IRS plate estimate varies with speed. The matrix cannot determine a transient slamming response or a safe speed. Always use job IDs when counting independent numerical inputs.

## Input data

Edit the five rows in `inputs/hulls.csv` while keeping the lengths and their order. Use UTF-8 encoding, comma delimiters and decimal points. All elevations are positive upwards from the same baseline. Review panel elevations separately after changing draft.

| Field | Unit | Default and definition |
|---|---|---|
| L_m | m | 6, 9, 12, 15, 18. The example equates overall, hull, rule waterline and nominal lengths. |
| T_m | m | Full-load draft, 0.50 × L/9 |
| z_bottom_m | m | Lower edge of the RINA bottom panel, 0.10 × L/9 |
| z0_m | m | BV sectional bottom elevation, 0.10 × L/9. This is separate from the panel elevation. |
| BWL_m | m | Moulded waterline breadth at the section, 2.50 × L/9 |
| z_side_m | m | Lower edge of the side panel, initially T to compare loading at the design waterline |

Assumed depth at side H = T + 0.60 + 0.025 (L − 6) m. This synthetic freeboard drives the TL pressure floor. It is a study assumption and has no normative status. For the LR shell comparison, take the local keel at z0 and a block coefficient of 0.45. The study assumes a horizontal bottom. Enter its LR pressure point in z_bottom_m. The side waterline point is diagnostic only for LR. See LR_PRESSURE.md for the one-third-height convention.

The batch fixes x/L = 0.50, span = 600 mm, spacings = 400, 500 and 600 mm, and speeds = 15, 20, 30 and 40 kn. These are illustrative hulls. For a real vessel, check every length definition, geometric fit, navigation area and service category.

`inputs/matrix.csv` preserves the 720-row historical inshore seed and pilot regression values. The actual 6.2 matrix is generated in research.py. Scenario overrides apply only to the inshore seed. Use `inputs/overrides.csv` for scenario-specific inputs. For example, a row `20-09D400,15,,,,,study_A` gives the RINA pressure in kPa for its associated inshore pressure pairs. The RINA thickness is recalculated unless the row also specifies a thickness in mm. Each override requires a source ID. Scenario flags remain based on the hull assumptions. Inspect `inputs_resolved.csv` before interpreting overridden results.

## Pressure and thickness equations

Pressure is in kPa, thickness in mm and material stresses in MPa. Here s is the pitch in m, s_mm the pitch in mm and ℓ the span in m, equal to 0.60 for this matrix. The comparison assumes the same tensile yield stress of 22 MPa for both societies and E = 950 MPa for the RINA deflection calculation. The illustrative BV table gives 24 MPa. Confirm material properties for the actual PE100 sheet using manufacturer data or tests.

### RINA

RINA RES27, *Rules for the Classification of Workboats*, 1 January 2025, Part B, Ch 2 Sec 2 §§2.1, 2.4, 4.2 and 4.5, Tables 1 and 3, pp. 74–78. HDPE provisions are in Ch 5 Sec 2 Table 1 and Sec 3 §§1.1 and 2.1.4–2.1.6, pp. 134–137. Plating calculations follow Ch 3 Sec 2 §§2.2, 2.6.1, 2.6.3 and 2.6.5.

- The example assumes a slender HDPE workboat outside rescue service and uses a pilot boat coefficient of 0.30 in moderate conditions. Without a designer-specified acceleration, the reference aCG in g is 0.30 V/√L.
- At midship, S = min(2.5 T, max(T, 0.60 aCG √L)). The pressure floor is min(25, max(10, (L − 5)/2)).
- For z ≤ T use p = 10 [T + 0.75 S − (1 − 0.25 S/T) z]. For z > T use p = 10 (T + S − z). Apply the floor in either case.
- Allowable bending stress is 22/1.60 = 13.75 MPa. Strength requires t = 22.4 μ s √(p/13.75), with μ = min(1, √(1.1 − 0.5 s/ℓ)).
- For four fixed edges the deflection limit is approximately 0.025 s_mm. Using I = t³/12 per unit width gives t = s_mm [μ₂ (p/1000)/(0.8 E)]^(1/3). Use μ₂ = 0.475 for the square panel, and 1 − 2.1 (1 − ℓ/(2s))² for the other aspect ratios in this matrix.
- Select the greater of the strength and deflection thicknesses. The HDPE clause has no direct reference to Ch 3 Sec 2 §2.3, so this implementation excludes the aluminium minimum thickness table. Confirm this interpretation with the society for contractual use.

### Bureau Veritas

[BV NR600, March 2026](https://rulesexplorer-docs.bureauveritas.com/documents/nr600/mar2026/600-NR_2026-03.pdf), Ch 1 Sec 1 §§1.2.3 and 2.1.5 and Table 2, Ch 3 Sec 3 §§2.1–2.2 and Table 1, pp. 71–74, Ch 2 Sec 3 Table 5, p. 57 and Ch 4 Sec 3 §2.3.1. [BV NR546, November 2022](https://rulesexplorer-docs.bureauveritas.com/documents/nr546/nov2022/546-NR_2022-11.pdf), Sec 10 §§1–3.1, pp. 105–107 covers hulls made from HDPE sheets.

- The example assumes a general non-cargo service, n = 0.80 inshore or 1.00 offshore and h₂ = 0 for a monohull. Reassess the scope for launch, seagoing launch and high-speed craft service.
- Here LW = (LWL + LHULL)/2 = L, Cw = 0.625 (118 − 0.36 LW) LW × 0.001, h₁ = min(T, (0.38 Cw + 0.30) n) and γ = 1.025 × 9.81 kN/m³.
- Bottom pressure is γ (T + h₁ − z₀). The high-deadrise alternative is excluded.
- Side pressure takes the maximum of the wave, roll and deck-floor terms, capped at bottom pressure. The terms are γ (T + h₁ − z), γ (T + 0.4 BWL sin 25° − z) and max(5, 17.5 n max(LWL/120, 0.42)). With φ₁ = φ₃ = 1 the final term is 5.88 kPa inshore and 7.35 kPa offshore.
- Allowable local bending stress is 0.45 × 22 = 9.90 MPa. This incorporates the heat-affected zone strength reduction. The example applies no additional weld reduction.
- μ = min(1, 1.21 √(1 + 0.33 (s/ℓ)²) − 0.69 s/ℓ). Use t = max(10, 22.4 × 1.05 μ s √(p/9.90)). The RINA deflection criterion applies only to the RINA calculation.

### IRS

[IRS-G-DES-12, 2024](https://www.irclass.org/media/7469/guidelines-on-hull-structure-of-thermoplastic-vessels-provisional-_rev1_sept-2024.pdf), §3.3.2.1 and Table 3.3.2.1(a–b). All 112 PF values used here were compared with the published tables on 22 December 2026 and agree. Earlier releases labelled this estimate IRS/BKI. Biro Klasifikasi Indonesia also publishes guidelines for thermoplastic vessels (2023), but their full text was not available for checking, so BKI is no longer named as a source. Field names that begin with IRS_BKI_ and the flag IRS_BKI_EMPIRICAL are kept so that earlier files still open.

Use t = 0.72 s √(PF / (6.7 L)) (14 + 3.6 L). PF is a tabulated factor. Do not enter PF as FEM pressure. Thicknesses are unrounded. Review direct scantling, minimum stiffness and service limits separately.

## Flags and scope

Base flags identify scenario-level operating screens. A RINA warning in an inshore scenario is relevant to the RINA method. A BV warning applies to BV. Additional TL and LR flags identify pressure-component assumptions. IRS_BKI_EMPIRICAL denotes the secondary plate reference.

| Flag | Interpretation |
|---|---|
| RINA_ACG_EQ_2G / RINA_ACG_GT_2G | At or above the 2 g operating threshold. Review operating limits. |
| BV_PLANING_REVIEW | Planing craft at V ≥ 10 √LWL call for individual review. |
| BV_GLOBAL_IF_PLANING | Consider global hull girder checks if planing above 15 m. |
| TL_PLANING_P2_NOT_CHECKED | TL p1 alone does not establish governing planing bottom pressure. |
| LR_PSP_EQUALS_PBP | Side plating uses the corresponding bottom pressure. |
| LR_PLATING_DELTA_1_ASSUMED | No stiffener reduction on plating. |
| LR_MOTION_SPECIAL_REVIEW | The assumed V/√L quotient exceeds 10.8. |
| OK | No applicable programmed screen fired. This label has no certification meaning. |

The comparisons exclude the full operating envelope, sea state, slamming, flat forward bottom impact, side impact, internal loads, actual stiffener and weld stiffness, global strength and production checks. Use flagged cases only to investigate sensitivity. These results confer no class approval and do not establish physical validation of a panel.

## Regression check

Run `python rules.py` from the package directory to check the identity and order of all 720 rows, 240 IRS entries, 18 pilot pressure and thickness combinations and selected boundary cases without running FEM. The function `rules.generate(root)` returns a list of dictionaries in matrix order. Pilot checks use the original 9 m hull. The code recomputes results from the current input files.

For a 9 m vessel at 20 kn with a 600 × 400 mm bottom panel, RINA gives 14 kPa and 10.080059 mm, BV gives 8.408598 kPa and 10 mm, and IRS gives 13.980535 mm. The reference RINA acceleration is exactly 2 g.
