# Lloyd’s Register • July 2026 • Midship shell pressure

Research only. The output supplies one non-impact pressure component to a local plate model. It does not determine LR thickness, a full design pressure envelope, an allowable speed, the eligibility of HDPE for class or vessel safety.

## Basis

[Lloyd’s Register LR-RU-005 • Rules and Regulations for the Classification of Special Service Craft, 1 July 2026](https://www.lr.org/en/knowledge/lloyds-register-rules/rules-and-regulations-for-the-classification-of-special-service-craft/). This implementation uses the supplied July 2026 Regs4ships sections, retrieved 21 December 2026, with their embedded changes. LR_sources.sha256 identifies the extracts by abbreviated names. Additional notices have not been independently reconciled against the complete book.

| Part 5 | Use |
|---|---|
| Ch 2 §§2.1–2.3 | Waterline coordinates, draught, speed ratio and significant wave height limits |
| Ch 2 §3.1, Table 2.3.1, §3.2.2 | Relative motion amidships and special motion review |
| Ch 2 §§4.1–4.4, Table 2.4.1 | Combined non-displacement pressure at or below the operating waterline |
| Ch 2 §5 | Impact is a separate load case. It is excluded from the five-second panel comparison. |
| Ch 3 §2, Tables 3.2.1–3.2.5 | Hull, service and area notation, craft type and stiffening factors |
| Ch 3 §3, Table 3.3.1 | Basic monohull, hydrodynamic column for bottom and side plating |

Part 7, Ch 6 §1 concerns aluminium hull girder strength. It provides no local pressure rule for a PE100 panel. The separate displacement-mode distribution in Ch 2 §4.5 is outside this non-displacement comparison.

## Coordinates and applicability

The comparison assumes a basic single hull operating in non-displacement mode (Ch 2 §2.1.10). Study limits are LWL from 6 to 24 m, speed V up to 45 kn, V/√LWL ≥ 3 and xwl/LWL = 0.50. The lower speed ratio is a study filter. Operating mode and hull notation require independent confirmation. A Taylor quotient Γ = V/√LWL greater than 10.8 triggers LR_MOTION_SPECIAL_REVIEW. The flag remains on 48 of the 240 supplied LR scenarios. A computed value does not resolve that review.

Use a common baseline. T is the assumed operating waterline, zk is the underside of the keel at the section and Tx = T − zk. Supply the actual evaluation elevation for a pressure point. Normally this is one third of the vertical panel or strake height above the lower edge (Ch 2 §2.2.1). For a horizontal bottom panel the vertical rise is zero. The research matrix sets the bottom point at zk and the side diagnostic at the waterline. Panel width alone cannot establish the vertical rise. Recheck the point before comparing an inclined or actual panel.

## Calculation

1. At xwl/LWL = 0.50 the spatial factor in §3.1.1 equals km and cancels the division by km. Thus Hrm = 0.0771 LWL (Cb + 0.2)^0.3 exp(−0.0044 LWL). The assumed study Cb is 0.45.
2. With zk ≤ z ≤ T, kz = exp(−2π Tx/LWL), fz = kz + (1 − kz)(z − zk)/Tx and Ph = 10(T − z). Pm = 10 fz Hrm. At midship the first pitch term vanishes. For LWL below 60 m the floor gives Pp = 6√LWL.
3. Pw = max(Pm, Pp). Ps = Ph + Pw. All pressures are kN/m², numerically equal to kPa. The implementation rejects above-water points because deck pressure and interpolation would be required.
4. The hydrodynamic column of Table 3.3.1 gives PBP = δf Hf ω Ps. For plates, **δf = 1 is an unreduced research assumption**. Table 3.2.5 lists stiffeners and frames only. Its values of 0.5 and 0.8 are not assigned to plates. For the batch Hf = 1 and ω = 1.25 (HSC and workboat assumptions). Gf and Cf do not appear in this column.
5. The side row states PSP = PBP. **This study interprets it as the same numerical pressure as the paired bottom case at the same station.** This pairing is a modelling choice. The unfactored distribution still depends on z. For transparency, the program also reports the separate local value at the specified side elevation. The matrix applies only the paired value. A pointwise comparison may be reproduced in Manual mode using the local diagnostic. The change to paired evaluation is a change to the study protocol and cannot be attributed solely to the date of the edition.

## Audit fields and example

The active values are LR_p_kPa, LR_PBP_kPa and LR_PSP_kPa. LR_z_m, LR_Ph_kPa, LR_Pm_kPa, LR_Pp_kPa, LR_Pw_kPa and LR_Ps_kPa describe the bottom calculation. LR_local_z_m and LR_local_factored_kPa refer to the selected panel. LR_omega replaces the older LR_Sf export column. The interface supports Crew boat with ω = 1.10. G1–G6 including G2A report Hs bounds for information only. The batch areas and Zone 1–3 are not automatically assigned an Hs group.

For the 9 m, 20 kn case with T = 0.50 m and zk = z_bottom = 0.10 m, Ph = 4 kPa and Pp = 18 kPa. The applied pressure in both zones is 1.25 × (4 + 18) = 27.50 kPa. The factored local waterline value at z = 0.50 m is 22.50 kPa. Neither value includes slamming.

Run `python -m unittest discover -s tests -p "test_lr*.py" -v`. In Studies, `python run.py plan` writes work/lr_audit.csv without solving. `python check_lr.py` reproduces the optional M4 pilot under work/lr_pilot. Its output distinguishes paired loads from the local diagnostic. Full study results require Run all.

The [NCDOT ferry calculation](https://xfer.services.ncdot.gov/dsplan/2017%20Highway%20Letting/05-16-17/Plans%20and%20Proposals/Hyde_Dare_F-5702C_C204020/Items%20for%20Posting/16109-003-061-0-%20Scantling%20Calculations.pdf) checks unfactored point-pressure arithmetic with rounded inputs. It does not verify the current plating assumptions. Independent pressure tests on welded PE100 panels remain future work.
