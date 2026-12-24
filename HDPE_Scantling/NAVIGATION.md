# Navigation and vessel service for the interactive panel study

<p style="color:#b21220"><strong>Research use only.</strong> Results may contain errors. <strong>Do not use for production or construction.</strong></p>

This comparison covers local bottom and side shell panels of powered, sheet-built HDPE monohulls. It assumes a non-cargo vessel for BV. The selected service identifies the load case. It does not establish that the vessel qualifies for the notation or meets every additional structural requirement. The local quasi-static pressure excludes slamming, impact, equipment forces, cargo loads and global hull response. No choice changes the fixed midship research matrix.

## RINA workboat

The default assumes NAV 30, category C, moderate exposure and the basic workboat service. Navigation limits the distance to a safe haven. Design category limits wind and wave conditions. Sea exposure selects the acceleration coefficient. Enter these independently. The software checks the following notation and category combinations.

| Navigation notation | Maximum distance to a safe haven | Allowed design categories |
|---|---:|---|
| Unrestricted | No distance limit in this notation | A |
| NAV 150 | 150 nautical miles | A |
| NAV 60 | 60 nautical miles | A, B |
| NAV 30 | 30 nautical miles | A, B, C |
| NAV 3 | 3 nautical miles | A, B, C, D |

The selector covers a general workboat and the aquaculture, crew transfer, diving support, MULTICAT, patrol and guard, pilot, seismic and geotechnical survey, small tug, taxi and windfarm service features. Rescue is a special operating case. For a small tug the category and navigation restrictions together permit NAV 30 with C or NAV 3 with C or D. Confirm towing pull no greater than 49.05 kN separately. Verify the actual duty, slender hull, maximum passenger count of 12 and navigation restrictions before interpreting any load.

### Exposure and acceleration

Use the significant wave height Hs exceeded on average for at most 10% of the year. This exposure statistic does not determine the permitted wind, waves or speed on a particular voyage. Check the design category and operating limits separately.

| Exposure | Hs in metres | HDPE pilot coefficient S | Calculation |
|---|---|---|---|
| Smooth sea | Hs ≤ 0.5 | No applicable pilot row | Explicit design acceleration only |
| Moderate environment | 0.5 < Hs < 2.5 | 0.30 | Default HDPE basis |
| Restricted open sea | 2.5 ≤ Hs < 4 | 0.40 | Sensitivity case outside routine HDPE scope |
| Open sea | Hs ≥ 4 | Requires individual determination | Explicit design acceleration only, outside routine HDPE scope |

For sheet HDPE the pilot coefficient applies to all listed services except rescue. This includes a taxi. Where S applies the lower bound in g is S × V / √L, using knots and metres. The program takes the larger of this bound and the designer's acceleration. The rescue exception has no separate numeric row in this edition. For rescue at any exposure, smooth sea or open sea, the program blocks an automatic pressure. An independently justified positive acceleration enables an exploratory pressure calculation with no inferred S or minimum. The exported nulls for these two quantities mean unavailable. No reduction or service approval is inferred.

The acceleration coefficient is separate from the length-valued sea parameter used in the final pressure equation. The pressure can stay constant when a draft cap or pressure floor governs even as acceleration changes. At or above 2 g, review the operating limits separately.

Source basis — [RINA rules catalogue](https://www.rina.org/en/rules), RES27, *Rules for the Classification of Workboats*, effective 1 January 2025. See Part A, Ch 1, Sec 1, §§1–3 and Table 1, pp. 9–10. Part B, Ch 2, Sec 2, §§2.1, 2.4, 4.5 and Tables 1–3 define the acceleration, operating limits and pressure. Part B, Ch 5, Sec 3, §1.1.1, p. 136 gives the HDPE override.

## Bureau Veritas

| General notation | Navigation coefficient n |
|---|---:|
| Unrestricted | 1.00 |
| Summer zone | 0.90 |
| Tropical zone | 0.80 |
| Coastal area | 0.80 |
| Sheltered area | 0.65 |

For a launch, n is 0.65. For a seagoing launch, n is the lesser of 0.80 and 0.65 + 0.008 × Lw. Here Lw is half the sum of the extreme hull length and waterline length in metres. For both services the navigation field records the stored general preference only. The service coefficient replaces it in both relative motion and the side pressure floor.

The other vessel services use the general table for this local comparison. Passenger, ro-ro passenger, dredging, fishing, patrol, tug, anchor handling, supply, firefighting, oil recovery, cable laying, diving support, lifting, standby rescue, accommodation and pipe laying are evaluated only when the actual vessel fits the powered non-cargo monohull assumption. Additional service and material requirements remain for separate review. For example, a supply vessel carrying cargo must be checked against the cargo definition before using these equations. Cargo ships, non-propelled units, multihulls and high-speed services using separate sea-state notations fall outside the implemented comparison.

Two examples require care with the entered draft. For tugs including salvage and escort tugs, check externally that the draft used for this load is at least 85% of moulded depth. The program does not know that depth. The dredging vessel option covers navigation only. A separate dredging condition needs its own draft and coefficient.

Source basis — [Bureau Veritas NR600, March 2026](https://rulesexplorer-docs.bureauveritas.com/documents/nr600/mar2026/600-NR_2026-03.pdf), Ch 1, Sec 1, §§1.1.3, 1.2, 2.1.3, 3 and 4.2.6, Tables 2–3. See Ch 3, Sec 3, §§2.1–2.2 for local sea pressures and Ch 6, Sec 1, Table 1 and §§13.4.3, 19.3.1 for additional service requirements.

## Reproducible checks

Run `python -m unittest discover -s tests -p test_nav61.py` from the application folder to check the combinations, overrides and missing-factor handling. The existing `test_class_pressure.py` compares the default pressures with the historical midship cases. These checks verify arithmetic and selection logic. Independent experimental validation remains necessary.
