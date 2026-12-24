# Class sea pressures for a PE100 panel

<p style="color:#b21220"><strong>Research use only.</strong> Results may contain errors. <strong>Do not use for production or construction.</strong></p>

HDPE Scantling v1.0 applies to individual bottom or side panels of 6–24 m sheet-built HDPE monohulls. It excludes rotationally moulded boats and whole-hull assessments. The **Panel FEM** and **Class Rules** tabs share the same vessel, loading and panel geometry in one project. The batch experiment retains the original midship settings documented in RULES.md. Altering the interactive case leaves the batch inputs unchanged.

## Applicability

The default comparison assumes a single hull, a non-rescue PE100 workboat and the general BV coastal notation. See [NAVIGATION.md](NAVIGATION.md) for vessel types, exceptions, permitted category combinations, service restrictions and the special coefficients for launches. Loads are local, quasi-static sea pressures in kPa. The pressure is applied uniformly to the flat panel. A pressure change with position describes the selected calculation point. It does not resolve a pressure gradient across a panel.

The implementation excludes slamming, side impacts, multihulls, internal fluid pressure, special service notations and verification of the full operating envelope. Confirm the type of service, load location, section geometry and elevations before comparing cases. No rule society has approved this software.

## Section and vessel inputs

| Input | Unit or range | Meaning in this study |
|---|---|---|
| Hull length | 6–24 m | Extreme hull endpoints for the BV calculation. The IRS reference also uses this length as an explicit study assumption. |
| Waterline length | 4 m to hull length | Use the full-load waterline length. A blank entry links it to hull length. RINA uses the calm-water length, assumed equal here. |
| Speed | Above 0 to 45 kn | Maximum ahead service speed. It enters the RINA reference acceleration and the BV planing review flag. |
| Station | 0–1 | Longitudinal distance forward from the relevant aft perpendicular, divided by waterline length. Use 0.50 for the midship example. |
| Block coefficient | Above 0 to 1 | Dimensionless hull fullness. Default 0.45 is illustrative. RINA limits its fore pressure calculation to 0.50. BV uses the entered value at and forward of station 0.70. |
| Draft | m | Full-load draft T measured from the selected baseline. |
| Breadth | m | For the BV side-shell roll check, use the local moulded waterline breadth at the centre of the area considered. Update this value if the station changes. |
| Section bottom z₀ | m | BV bottom elevation at the section. Values below the chosen baseline are negative. |
| Bottom panel z | m | RINA lower edge of the bottom panel. Keep z₀ ≤ z < T. |
| Side panel z | m | Lower edge of the side panel for the sea-pressure calculation. Keep this at or above the bottom panel elevation. |
| RINA acceleration | g | Optional positive design vertical acceleration at the longitudinal centre of gravity. Leave blank for the standard reference. |
| BV navigation | Named setting | Unrestricted 1.00, summer 0.90, tropical 0.80, coastal 0.80 or sheltered 0.65. The pilot uses coastal. |

All elevations increase upwards. The numeric limits above define the software study. They do not define every rule's contractual scope.

**Geometry conventions.** The rules define the aft perpendicular from their respective rule lengths. RINA's reference length equals its calm-water waterline length. BV also defines a distinct rule length based on the stem and rudder position. A common station therefore assumes equivalent reference points. If the physical points differ, run each method separately with its own station. The moulded baseline and section bottom datum also require review. The common block coefficient assumes compatible waterline length, breadth and displacement inputs. RINA refers to the greatest waterline breadth, while BV uses the breadth at half waterline length in its block coefficient. Supply separate cases where this distinction matters.

## How to read the results

### RINA

Select the service, navigation notation, category and exposure separately. Restricted open sea uses 0.40 as an exploratory sensitivity value. Smooth sea, open sea or rescue require an independently justified design acceleration. They have no automatic lower bound in this comparator.

For the default moderate HDPE service, the reference acceleration in g is 0.30 times speed in knots divided by the square root of the waterline length in metres. The code uses the greater of this reference and the designer input. A lower entry triggers RINA_ACG_RAISED. Reductions that need society acceptance are outside this model. An acceleration at or above 2 g flags the operating-limit review. The calculated acceleration is retained for the pressure screen.

The pressure calculation has separate midship and forward end conditions. The midship sea parameter is limited to 1–2.5 drafts. The forward parameter is limited to 1–3.5 drafts. For each end condition the pressure depends on the lower-edge elevation relative to the draft and is subject to its own minimum. The code uses the midship result up to station 0.50 and the forward result from 0.90. Intermediate stations use a linear interpolation of the two pressures after applying the separate minima. The interpolated sea-parameter fields are descriptive. The governing calculation uses the two endpoint pressures.

A larger speed can yield the same pressure once a minimum or cap controls. The reported reference acceleration and review flags may still change.

### Bureau Veritas

The wave coefficient uses the average of hull and waterline lengths. The general navigation coefficient scales the midship motion, capped at draft. The local motion follows the non-cargo monohull row for the corresponding region. Stations through 0.25 use the aft region, stations above 0.25 and below 0.70 use the middle, stations from 0.70 to below 0.85 use the transition, and stations from 0.85 use the forward region. At the shared limits the software selects the higher adjacent motion and, at 0.70, the higher deck minimum. These tie conventions are implementation choices.

The bottom check uses the section bottom elevation. The side check evaluates the wave head, roll head at 25 degrees and the exposed-deck minimum, selects the largest and limits it to bottom pressure. This study treats the numeric 5 and 7 kPa lower bounds as inclusive and leaves both deck correction factors at unity as directed for the side shell. No deadrise-specific option is selected. The BV sea-pressure term here is independent of speed. A separate flag identifies the need for individual review of fast planing hulls.

### Check case

Use a 9 m hull with 9 m waterline, 20 kn speed, 0.5 m draft, 2.5 m breadth, z₀ and bottom z of 0.1 m and side z of 0.5 m. Select coefficient 0.45, default acceleration and coastal navigation. The following values are software checks for a bottom panel, with the same illustrative section elevations retained at all stations.

| Station | RINA (kPa) | BV (kPa) |
|---|---:|---:|
| 0.50 | 14.0000 | 8.4086 |
| 0.70 | 17.0000 | 11.8735 |
| 0.90 | 20.0000 | 17.6816 |

The values check implementation consistency. Independent experimental validation is still required.

## Source editions and scope

- [RINA rules catalogue](https://www.rina.org/en/rules). *Rules for the Classification of Workboats*, effective 1 January 2025, Part B, Ch 1 Sec 1 §1.1.4, pp. 37–38, Ch 2 Sec 2 §§2.1, 2.4, 4.2 and 4.5, Tables 1 and 3, pp. 74–78, and Ch 5 Sec 3 §1.1, p. 136. Consult the indicated edition for the full applicability provisions.
- [Bureau Veritas NR600 R08, March 2026](https://rulesexplorer-docs.bureauveritas.com/documents/nr600/mar2026/600-NR_2026-03.pdf), Ch 1 Sec 1 §§2.1.5, 3.1, 4.2–4.6 and 5, Table 2, Ch 3 Sec 3, Symbols, §§2.1–2.2, Table 1, pp. 71–74.
- For plate sizing and the separate IRS length-speed reference see RULES.md. The IRS factor has no pressure units.
