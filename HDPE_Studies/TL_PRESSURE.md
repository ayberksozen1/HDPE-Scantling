# Türk Loydu pressure comparison

<p style="color:#b21220"><strong>Research use only.</strong> Results may contain errors. <strong>Do not use for production or construction.</strong></p>

This is a research comparison of the quasi-static **p1** branch at midships.
It can contain errors. Do not use the values for construction, operational
limits or certification of welded PE100 craft.

## Rule basis

- [Türk Loydu, Chapter 9, July 2019, §2 A.4.2](https://www.turkloydu.org/pdf-files/turk-loydu-kurallari/cilt-c/chapter-9-construction-and-classification-of-yachts-2019-JULY.pdf#page=35)
  defines the full-load waterline length, depth and draft.
- [Chapter 9, §2 E.1–2](https://www.turkloydu.org/pdf-files/turk-loydu-kurallari/cilt-c/chapter-9-construction-and-classification-of-yachts-2019-JULY.pdf#page=67)
  covers the speed screens and loading point.
- [Chapter 9, §2 E.5.1–5.4, pp. 2-39 to 2-41](https://www.turkloydu.org/pdf-files/turk-loydu-kurallari/cilt-c/chapter-9-construction-and-classification-of-yachts-2019-JULY.pdf#page=73)
  gives the local pressure branches.
- [Tentative Rules for Polyethylene Crafts, 2014, A.1–2](https://www.turkloydu.org/pdf-files/turk-loydu-kurallari/ek-kurallar/tentative-rules-for-polyethylene-crafts.pdf#page=5)
  refers to Chapter 9 for other requirements and gives the commercial craft
  scope. Applicability to a specific welded PE100 hull requires confirmation
  from TL. No TL thickness equation or PE graph factor enters this calculation.

## Interactive reference

The pressure dialog records UN, LN-B or LN-C and the chosen motor-yacht or workboat context. Chapter 9 §2 A.4.2.4 defines the navigation notations. LN-B and LN-C require L below 24 m. Selection does not assign a notation to a commercial vessel or reduce p1. All study loads are in kPa internally. The deck height can be entered directly. A blank field invokes the assumption below. Only the midship branch is available.

## Model

The common synthetic workboat has its study length equal to the static
full-load waterline length L. All heights are in metres above one baseline.
The single continuous weather deck has a beam at side at height H.
For the supplied series the assumed freeboard is 0.600 + 0.025 (L − 6) m,
so H = T + freeboard. This is an explicit geometric assumption for the
experiment. It is not prescribed by TL. The function consumes the supplied
H_m when present and otherwise uses the same assumption. A change in H can
alter the controlling pressure. Use the accepted deck geometry to reassess
the comparison before drawing vessel-specific conclusions.

The panel load point is its lower edge at height z. Its distance from the
waterline is h0 = |T − z|. The height of the beam above that edge is
h1 = H − z. The side panel starts at or above the waterline, with h0 = 0
at the waterline. At x/L = 0.50 the longitudinal coefficient a is 0.036.
Uniform p1 is evaluated in kPa, equivalent to kN/m².

| Panel | Formula before the minimum | Minimum |
|---|---|---|
| Bottom | 0.24 √L (1 − h0/(2 T)) + 10 (h0 + a L) | 10 H |
| Side | 66.25 (a + 0.024) (0.15 L − h0) | 10 h1 |

TL_p_kPa is the larger of TL_raw_kPa and TL_floor_kPa for this p1 branch.
The midship branch has no explicit speed, area or spacing multiplier.
Both operating contexts retain this same unrestricted reference. Repeated
loads are paired comparisons, not independent measurements or evidence of
equal inshore and offshore risk.

## Interpretation

- For a planing or semi-planing bottom the full rule requires a further
  comparison with p2. The model excludes p2 from this quasi-static study.
  The forward side-shell check does not apply at x/L = 0.50. No time-domain
  slamming response is inferred from these results.
- V > 4 √L triggers a bottom p2 review flag. This speed screen is indicative.
  Actual hull support determines the applicable rule. V > 10 √L is also
  flagged for possible additional model-test evidence under §2 E.1.
- Extending to the full planing bottom check requires confirmation of vessel
  type, displacement, supported chine contour, deadrise at the section and
  LCG, acceleration, applicable rule figures, and an appropriate impact
  analysis. No guessed impact loads are inserted into the FEM.
- The supplied hulls give a minimum-controlled p1 for all five bottom
  lengths and for side lengths 6, 9 and 12 m. At 9 m, T = 0.5 m and
  H = 1.175 m, the bottom calculation gives 7.672 kPa before the minimum
  and 11.75 kPa after it. The side gives 5.36625 and 6.75 kPa respectively.
  These values check arithmetic, not experimental validation.
