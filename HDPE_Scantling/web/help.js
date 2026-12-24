"use strict";
// The offline engineering notes use the assumptions implemented by this build.
// Each item has a question, plain text / numbered steps / blocks, and search aliases.
(() => {
  const guide=(...blocks)=>({blocks});
  const eq=(...lines)=>({lines});
  const table=(head,...rows)=>({head,rows});
  const source=ref=>({ref});
  const tip=note=>({note});
  const rinaSea=source('RINA RES27 · Workboats, 1 Jan 2025 · Part B, Ch 2 Sec 2 §§2.1, 2.4, 4.2, 4.5, Tables 1 and 3 · Ch 5 Sec 3 §1.1 · class_pressure.py');
  const rinaPlate=source('RES27 · Part B, Ch 3 Sec 2 §§2.2, 2.6.1, 2.6.3, 2.6.5 · Ch 5 Sec 2 Table 1 and Sec 3 §§2.1.4–2.1.6 · rina.py');
  const bvSea=source('BV NR600 R08 · Mar 2026 · Ch 1 Sec 1 Tables 2–3 · Ch 3 Sec 3 §§2.1–2.2 and Table 1 · class_pressure.py');
  const bvPlate=source('BV NR600 · Ch 2 Sec 3 Table 5 and Ch 4 Sec 3 §2.3.1 · NR546, Nov 2022 · Sec 10 §§1–3.1, particularly §§3.1.1 and 3.1.3 · bv.py');
  const isoPlate=source('ISO 12215-5:2019 · Corrected Mar 2024 · §9.1 and Table 12 · iso_pressure.py');
  const rina = ["rina", "RINA", "RINA · Workboat plating", "RES27, 2025 edition. The example assumes a slender HDPE workboat in moderate, non-rescue service.", [
    ["Choose service, navigation notation and exposure",guide(
      "Select the service, navigation notation, RINA category and exposure separately. The example uses a workboat with NAV 30, category C and moderate exposure. The service menu covers workboat, aquaculture, CTV, DSV, multicat, patrol, pilot, SGSV, small tug, taxi, WSV and rescue.",
      table(["Notation","Design categories"],["Unrestricted or NAV 150","A"],["NAV 60","A or B"],["NAV 30","A, B or C"],["NAV 3","A, B, C or D"]),
      "For a small tug, the combined restrictions permit category C with NAV 30 or NAV 3, and category D with NAV 3 only. The design category alone cannot establish the actual wave exposure.",
      table(["Exposure","Significant wave height Hs","Non-rescue input"],["Smooth","Hs ≤ 0.5 m","Enter aCG"],["Moderate","0.5 < Hs < 2.5 m","Coefficient 0.30"],["Restricted","2.5 ≤ Hs < 4 m","Coefficient 0.40"],["Open","Hs ≥ 4 m","Enter aCG"]),
      "Use the Hs exceeded for at most 10% of the year. The HDPE check applies pilot-service coefficients to non-rescue cases, including taxi. Rescue service requires a documented aCG for every exposure. Beyond moderate exposure, review applicability separately.",
      tip("A designer acceleration in a case without a tabulated coefficient permits a research comparison only. Record the input basis and operating conditions."),
      rinaSea
    ),"rina_category rina_navigation rina_service rina_notation NAV150 NAV60 NAV30 NAV3 wave height Hs category A B C D sea rescue taxi pilot"],
    ["1 · Establish the acceleration and sea parameters", guide(
      "Use the calm-water length L in metres, taken here as LWL. V is service speed in knots. T is draft in metres. For moderate or restricted non-rescue service, use the coefficient c above. Enter acceleration in multiples of g.",
      eq("a₀ = c V / √L", "a = max(a₀, entered aCG)   or   a = a₀ if blank", "C = min(CB, 0.50)"),
      "For the midship and forward sections, clip each sea parameter between its lower and upper limits. Here clip(x, lo, hi) means min(hi, max(lo, x)).",
      eq("Sₘ = clip(0.60 a √L, T, 2.5 T)", "Sf = clip(0.36 a √L / C, T, 3.5 T)"),
      tip("At 9 m and 20 kn in moderate non-rescue service, a₀ = 2 g. For T = 0.5 m the 3.6 m midship value reduces to 1.25 m. A higher speed may change the acceleration warning while pressure stays constant."),
      "Review the operating envelope at or above 2 g. Where a₀ applies, HDPE Scantling raises any lower designer input to a₀ and flags the adjustment.", rinaSea
    ), "aCG acceleration RINA_ACG_RAISED RINA_ACG_EQ_2G RINA_ACG_GT_2G sea parameter S cap service"],
    ["2 · Compute the endpoint pressures", guide(
      "Choose the lower-edge height z for the selected panel from the draft baseline. Evaluate p(S) at each endpoint. Inputs are in metres and the empirical pressure is in kPa.",
      eq("z ≤ T     p(S) = 10 [T + 0.75 S − (1 − 0.25 S/T) z]", "z > T     p(S) = 10 (T + S − z)"),
      "Apply the two separate minima before moving along the hull.",
      eq("pₘ = max[p(Sₘ), clip((L − 5)/2, 10, 25)]", "pf = max[p(Sf), clip((L + 15)/2, 20, 35)]"),
      tip("For the check case z = 0.10 m, T = 0.50 m and Sₘ = 1.25 m. The midship pressure is 14 kPa. The forward floor raises the forward pressure to 20 kPa."),rinaSea
    ),"pressure minimum lower edge z bottom side floor"],
    ["3 · Interpolate at the station", guide(
      "Let ξ be x/LWL from the aft reference. Up to 0.50 take the midship result. At and beyond 0.90 take the forward result. Blend the two final pressures between those positions.",
      eq("w = clip(2.5 ξ − 1.25, 0, 1)", "p = (1 − w) pₘ + w pf"),
      tip("At ξ = 0.70, w = 0.5 and p = (14 + 20)/2 = 17 kPa. Interpolating S first could change the result because the two pressure minima differ."),
      source("RES27 · Part B, Ch 2 Sec 2 §4.5.1 · CLASS_PRESSURE.md")
    ),"x/LWL ratio station interpolate forward weight"],
    ["4 · Calculate the strength thickness",guide(
      "Let ℓ be the long span in mm, b the short span in mm and s = b/1000 the pitch in m. The model uses p in kPa and a yield stress ReH of 22 MPa. Both spans enter the aspect factor in the same unit.",
      eq("μ = min(1, √(1.1 − 0.5 b/ℓ))","σallow = ReH / 1.60 = 13.75 MPa","tstrength = 22.4 μ s √(p/σallow)   [mm]"),
      tip("For 600 × 400 mm and 14 kPa, μ = 0.875595, s = 0.400 m and tstrength = 7.916 mm. The panel still needs a deflection check."),
      "This implementation uses the sea case and excludes the aluminium minimum table. Confirm that interpretation for the applicable service.",rinaPlate
    ),"mu thickness stress sigma yield bending"],
    ["5 · Calculate deflection and the controlling thickness", guide(
      "The fixed-edge estimate uses E = 950 MPa and a deflection limit of 0.025 b. Convert pressure from kPa to MPa with q = p/1000. Use mm for thickness t and span b.",
      table(["Aspect A = ℓ/b", "Coefficient μ₂"], ["A ≤ 1","0.475"],["1 < A < 2","1 − 2.1 (1 − A/2)²"],["A ≥ 2","1"]),
      eq("w(t) = μ₂ q b⁴ / (32 E t³)   [mm]","tdeflection = b [μ₂ q / (0.8 E)]^(1/3)","trequired = max(tstrength, tdeflection)"),
      tip("At A = 1.5, μ₂ = 0.86875. At t = 12 mm and 14 kPa, w = 5.927 mm against a 10 mm limit. Setting w to 10 mm gives a thickness of 10.080 mm, which controls."),
      "The deflection thickness specifies a plate dimension. The deflection shown in the interface predicts movement at the entered thickness. The FEM centre deflection comes from a separate 3D solution.",rinaPlate
    ),"mu2 mu 2 bending modulus serviceability tdeflection w deflection limit"],
  ]];
  const bv = ["bv","Bureau Veritas","Bureau Veritas · Local shell check","NR600 R08 and NR546 · Selected pressure and plating checks for a powered non-cargo monohull.",[
    ["1 · Choose navigation and calculate wave motion",guide(
      "Use the mean of hull length LH and waterline length LWL. Select navigation for the operating area. The software fixes the second monohull wave term h₂ at zero.",
      table(["Navigation","Factor n"],["Unrestricted","1.00"],["Summer","0.90"],["Tropical or coastal","0.80"],["Sheltered","0.65"]),
      "Choose a service separately. Launch uses n = 0.65. Seagoing launch uses n = min(0.80, 0.65 + 0.008 LW). These two service factors take precedence over the general navigation table. For other services the selected general n applies.",
      eq("LW = (LH + LWL)/2", "Cw = 0.625 (118 − 0.36 LW) LW × 0.001", "hm = min[T, (0.38 Cw + 0.30) n]", "hf = 1.7 hm (7.6 / CB^0.1 − 6.4)"),
      "The midship and forward motions hm and hf are in metres. CB is the entered block coefficient. Changes to V affect review flags independently of these sea loads.",
      tip("At LH = LWL = 9 m, T = 0.50 m, CB = 0.45 and n = 0.80, Cw = 0.645525, hm = 0.436240 m and hf = 1.358442 m."),bvSea
    ),"BV n h1 h2 Cw NR600 coastal movement motion"],
    ["Which BV service applies?",guide(
      "Select the service that describes the vessel. The general option covers other non-cargo service. The following selections record the application for this local calculation.",
      table(["Group","Selections"],["Transport","Launch, seagoing launch, passenger and ro-ro passenger"],["Work and patrol","Dredger, fishing, patrol, tug, anchor handling and supply"],["Response","Fire fighting, oil recovery and standby rescue"],["Offshore and support","Cable laying, diving support, lifting, accommodation and pipe laying"]),
      "The service list identifies the operating case. Additional structural checks for individual services remain outside this local shell calculation.",
      source("BV NR600 R08 · Ch 1 Sec 1 Tables 2–3 · Ch 6 Sec 1 Table 1")
    ),"bv_service launch seagoing_launch vessel type service powered monohull"],
    ["2 · Find the station band and bottom pressure",guide(
      "Use ξ = x/LWL measured forward from aft. HDPE Scantling chooses the following boundary conventions where adjacent bands meet.",
      table(["Station ξ","Motion h₁"],["0 to 0.25 inclusive","1.1 hm"],["0.25 < ξ < 0.70","hm"],["0.70 ≤ ξ < 0.85","(1.4 hm + 0.7 hf)/2"],["0.85 to 1 inclusive","hf"]),
      "Use the sectional bottom z₀ and draft T from one baseline. The specific weight γ is in kN/m³. This expression excludes the high-deadrise alternative.",
      eq("γ = 1.025 × 9.81 = 10.05525", "pbottom = γ (T + h₁ − z₀)   [kPa]"),
      tip("At ξ = 0.50 and z₀ = 0.10 m the example gives 8.4086 kPa. At ξ = 0.70 with the same section it gives 11.8735 kPa."), bvSea
    ), "BV deck boundary aft forward height bottom zone"],
    ["3 · Combine wave, roll and deck terms for the side",guide(
      "Use side lower-edge height z and local waterline breadth BWL in metres. Both deck correction factors are set to one. The floor is evaluated at the forward value from ξ = 0.70.",
      eq("pwave = γ (T + h₁ − z)", "proll = γ [T + 0.4 BWL sin(25°) − z]", "φ = max(LWL / 120, 0.42)", "ξ < 0.70     pdeck = max(5, 17.5 n φ)", "ξ ≥ 0.70     pdeck = max(7, 19.6 n φ)", "pside = min[pbottom, max(pwave, proll, pdeck)]"),
      tip("For the 9 m midship example with z = 0.50 m and BWL = 2.5 m, wave gives 4.3865 kPa, roll gives 4.2495 kPa and deck gives 5.8800 kPa. The deck value controls below the bottom cap."),bvSea
    ),"BV side roll wave deck minimum floor cap terms phi"],
    ["4 · Check strength and the 10 mm lower bound",guide(
      "Use b for short span and ℓ for long span in mm. Set pitch s = b/1000 in m and r = b/ℓ. The shared study yield stress is 22 MPa. This setting differs from the 24 MPa illustrative value in the standalone BV function.",
      eq("σallow = 0.45 ReH = 9.90 MPa", "μ = min[1, 1.21 √(1 + 0.33 r²) − 0.69 r]", "tstrength = 22.4 × 1.05 μ s √(p/σallow)", "trequired = max(10, tstrength)   [mm]"),
      "The multiplier 1.05 accounts for ageing. The allowable factor includes a heat-affected-zone reduction. HDPE Scantling applies no further weld factor and no RINA deflection criterion in this check.",
      tip("For 600 × 400 mm at 8.4086 kPa, μ = 0.835699. Strength gives 7.246 mm, so the 10 mm minimum controls. At 29.0257 kPa strength governs at 13.462 mm."),bvPlate
    ),"BV mu stress NR546 allowance ageing aging heat affected HAZ sigma plate thickness"],
    ["5 · Interpret the operating flags",guide(
      "At V ≥ 10 √LWL, with V in knots and LWL in metres, the code flags individual review for a planing craft. Above 15 m LWL it also flags a separate global hull-girder buckling check if planing.",
      "A constant quasi-static pressure across several speeds leaves impacts, service restrictions and overall strength unresolved. Check applicability for launches, seagoing launches and fast craft before drawing comparisons.",
      source("NR600 R08 · Ch 1 Sec 1 §§1.2.3, 2.1.5, 3.1, 4.2–4.6 and 5 · CLASS_PRESSURE.md")
    ),"BV_PLANING_REVIEW BV_GLOBAL_IF_PLANING high speed 15 m global buckling"]
  ]];
  const irs = ["irs","IRS","IRS · Plate factor","The IRS guidelines give a thickness estimate on the selected grid. The factor has no pressure units.",[
    ["1 · Locate the tabulated factor PF",guide(
      "Select bottom or side and use an exact pair of hull length and service speed. The study treats LH as the length L for this calculation. Verify the length definition against the source.",
      table(["Input","Available nodes"],["L in m","6, 9, 12, 15, 18, 21, 24"],["V in kn","10, 15, 20, 25, 30, 35, 40, 45"]),
      "The interface shows an unavailable result between nodes or outside this grid. It neither interpolates nor extrapolates. Changing pressure at fixed dimensions, zone, length and speed leaves PF unchanged.",
      source("IRS-G-DES-12 · 2024 · §3.3.2.1, Tables 3.3.2.1(a–b)")
    ),"plate factor missing table IRS unavailable interpolation exact speed"],
    ["2 · Calculate thickness from the short span",guide(
      "Use s = b/1000 in metres, where b is the short span in mm. Enter L in metres. The empirical coefficient gives thickness in mm.",
      eq("t = 0.72 s √[PF / (6.7 L)] (14 + 3.6 L)"),
      table(["9 m · 20 kn · s = 0.40 m","PF","t in mm"],["Bottom","66","13.981"],["Side","40","10.884"]),
      "Use t to copy the full-precision result to the panel. Choose a separate RINA, BV, ISO or documented manual load before running the FEM study.",
      tip("Using 66 kPa as the pressure for the example would confuse a dimensionless table value with a load. Use a documented external pressure where needed."),
      source("panel_rules.py · _factor and _preview · rules.py · RULES.md")
    ),"IRS t empirical thermoplastic plate PF thickness"]
  ]];
  const isoSteps = ["isoMath", "ISO calculation", "ISO · From inputs to pressure", "Read the factors in Pressure & vessel alongside the formulas below. D means displacement and P means planing.", [
    ["1 · Establish the design category and dynamic factor", guide(
      "Use L = LWL in metres, BC = chine beam in metres, β = deadrise in degrees, m = loaded mass in kg and V = loaded calm-water maximum speed in knots. Read BC and β at 0.4 LWL. Clip means limit to the indicated interval.",
      table(["Category","A","B","C","D"],["kDC","1.0","0.8","0.6","0.4"]),
      eq("β* = clip(β, 10°, 30°)","d₁ = 0.32 [L/(10 BC) + 0.084] (50 − β*) V² BC²/m","d₂ = clip(0.5 V / m^0.17, 3, 6)"),
      "Recreational, charter and light-duty cases use kDYN = d₁ for d₁ ≤ 3. Above 3 these cases use the lesser of d₁ and d₂. Heavy duty uses min(8, d₁), omits d₂ and excludes category D.",
      tip("The 9 m example gives kDYN = 2.792957. Keep that value for the planing base. A minimum of 3 enters the longitudinal calculation only."),
      source("ISO 12215-5:2019 · Tables 6–7 and J.3 · Corrected Mar 2024")
    ), "ISO calculation dynamic kDYN1 kDYN2 category kDC deadrise heavy duty workboat"],
    ["2 · Calculate station and area factors",guide(
      "For ξ = x/LWL, use d = 3 in displacement and d = max(3, kDYN) in planing. At d = 8 use kL = 1 throughout, following the endpoint specified in §8.4. For d below 8 use the expression here.",
      eq("kL = min[1, (1.667 − 0.222 d) ξ + 0.133 d]"),
      "Use the short unsupported span b and long span ℓ in mm. The panel area A is in m². These area factors apply to plating.",
      eq("A = b ℓ / 1,000,000","u = 0.1 m^0.15 / A^0.3","kAR,D = clip[(1.5 − 0.0003 b) u, 0, 1]", "kAR,P = min(1, u)"),
      tip("For 600 × 400 mm at ξ = 0.50 on the example hull, A = 0.24 m² and both kL values are 0.8995. kAR is 0.720155 for D and 0.521851 for P."),
      source("ISO 12215-5:2019 · §8.4, Tables 8–9 · Corrected Mar 2024")
    ),"ISO pressure station length factor area kAR kL kR width plating area reduction"],
    ["3 · Evaluate the two bottom candidates",guide(
      "Compute base pressures BD and BP in kPa. Evaluate a separate minimum FM for each mode M using its own kL. TC is maximum canoe-body depth in metres.",
      eq("BD = 2.4 m^0.33 + 20", "BP = [0.1 m/(L BC)] [1 + √(kDC) kDYN]", "FM = max[(0.45 m^0.33 + 0.9 L kDC) kL,M, 10 TC, 7]"),
      "Apply the reduction factors to each base before enforcing its minimum. The planing base includes the square root of the category factor.",
      eq("PBMD = max(BD kAR,D kDC kL,D, FD)", "PBMP = max(BP kAR,P kL,P, FP)"),
      tip("The example gives bases of 55.4612 and 61.8350 kPa, with a common floor of 11.8095 kPa. After reductions the candidates are 28.7413 and 29.0257 kPa."),isoPlate
    ),"ISO base floor displacement planing minimum PBMD PBMP bottom raw"],
    ["4 · Interpolate pressure at the side panel centre",guide(
      "Use the centre height ZQ and chine height ZC relative to the loaded waterline. The software accepts 0 ≤ ZQ ≤ ZSDT, −TC ≤ ZC ≤ ZQ and ZC < ZSDT. Verify the entire panel lies in the side zone.",
      eq("ZSDT = (0.0286 L + 0.115) ξ + 0.0571 L + 0.229","hD = ZQ / ZSDT", "hP = (ZQ − ZC)/(ZSDT − ZC)","Ddeck = 0.31 m^0.33 + 12"),
      "For each mode M, take h = hD and a = 0.80 in displacement or h = hP and a = 0.25 in planing. BM is that mode’s bottom base, FM its bottom minimum. The side calculation includes kDC in both modes.",
      eq("raw = [(1 − h) a BM + h Ddeck] kAR,M kDC kL,M", "floor = max[(1 − h) a FM + 5 h, 0.9 L kDC, 5]", "PSM = max(raw, floor)"),
      tip("For ZQ = 0.25 m and ZC = 0 on the example hull, ZSDT = 0.9291 m. PSMD is 19.1181 kPa. The 5.9185 kPa raw planing value rises to the 6.4800 kPa minimum."),isoPlate
    ),"ISO side fraction ZC ZQ ZSDT canoe PSMD PSMP deck interpolation"],
    ["5 · Select the governing mode",guide(
      "Planing craft begin at V ≥ 5 √L in this calculation. A craft classified as planing may still have a displacement pressure that governs.",
      table(["Panel and condition","Selection in HDPE Scantling"], ["Bottom, all categories","Higher of PBMD and PBMP"], ["Side, below speed threshold","PSMD"], ["Side, at or above threshold, A or B","Higher of PSMD and PSMP"], ["Side, at or above threshold, C or D","Use the mode with higher bottom pressure evaluated on this side area. On a tie use the higher side value."]),
      "Below the speed threshold HDPE Scantling keeps both bottom candidates for research and flags the planing comparison as extrapolation because Table 1 limits use of speed. Inspect the warning even when the extrapolated value is lower.",
      tip("On the 9 m, 20 kn category B example, planing governs the bottom at 29.0257 kPa and displacement governs the side at 19.1181 kPa. The two zones represent separate hypothetical panels."),
      source("ISO 12215-5:2019 · Tables 1, 4 and 12 · §9.1 · ISO_PRESSURE.md")
    ),"ISO threshold tie governing branch mode side comparison displacement planing"]
  ]];
  const materials = ["materials","Material defaults","PE100 material defaults","These are the initial study settings. Check Material & mesh for the values in your project and material.csv for a completed FEM run.",[
    ["Default values and where they apply",guide(
      table(["Parameter","Default","Use in this study"],
        ["Young’s modulus E","950 MPa","LIN and NL stiffness"],
        ["Poisson’s ratio ν","0.45","LIN, NL and QLV"],
        ["Yield reference","22 MPa","FEM stress comparison only"],
        ["QLV amplitude scale","1.00","Multiplier for all four fitted spring terms"],
        ["Initial QLV tangent","940.756 MPa","Derived at the start of loading"],
        ["Reference temperature","23 °C","Calibration temperature. The panel temperature (0–80 °C) scales it."],
        ["Edge support","Clamped","Simply supported is available as an upper bound"],
        ["Load ramp","5 s","QLV physical time and NL load increments. LIN uses one step."]),
      tip("Class Rules keeps E = 950 MPa for RINA deflection and ReH = 22 MPa for RINA and BV strength. Changing FEM material inputs leaves these class assumptions unchanged."),
      source("inputs/panel.json · fe/fit23.json · engine.py · rules.py · panel_rules.py")
    ), "PE100 material defaults properties fem_E_mpa fem_nu fem_yield_mpa fem_qlv_scale modulus elasticity tensile yield stress Poisson ratio HDPE reference temperature 950 22"],
    ["Change the FEM properties",guide(
      ["Choose Panel FEM and select the response model. Open Material & mesh to review the FEM settings.",
       "For LIN or NL, enter E in MPa. For QLV, adjust the amplitude scale. Set ν for the selected model and the yield reference for the stress comparison.",
       "Select Apply settings, review the mesh preview and run FEM analysis. Choose Save as to retain a separate material case for comparison."],
      "Use positive finite numbers for E, the QLV scale and the yield reference. Enter ν between 0 and 0.49 inclusive. The allowed input range is a numerical check. It cannot establish physical suitability for a given grade.",
      tip("Use measured values for the sheet, direction and loading duration under study. Record the source in the project notes. Changing a parameter does not recalibrate the model.")
    ), "override properties editable settings sensitivity E MPa Poisson ν 0.49 custom user input"],
    ["Panel temperature",guide(
      eq("E(T) = E(23 °C) × exp[−3.213 (T − 23) / 153]"),
      "The factor scales the short-term stiffness of LIN, NL and QLV together: E for the elastic models and every QLV amplitude. Relaxation times stay fixed. The law is Eq. 7 of Yan et al. (2025) for PE100 (C = 3.213, Tg = 153 K).",
      table(["T","Factor","Measured E/E23 (Shahin et al. 2020)"],["23 °C","1.000","1.000"],["40 °C","0.700","0.745"],["60 °C","0.460","0.489"],["80 °C","0.302","0.267"]),
      "The yield reference moves with the tensile-yield line through the averages of Shahin et al. (2020), Table 1. It remains a comparison marker.",
      tip("A uniform panel temperature only. No through-thickness gradient, thermal strain, long-term creep or time–temperature shift of the 5 s ramp. The data come from PE100 pipe and compression-moulded coupons, not from marine sheet."),
      source("engine.temperature_factor · engine.yield_factor · TEMPERATURE.md")
    ), "temperature heat sun hot 40 60 80 thermal stiffness factor Yan Shahin fem_temp_c"],
    ["Edge support",guide(
      "Clamped fixes every node of the outer edge faces. This is the condition of the main study and of the published comparison.",
      "Simply supported fixes only the mid-thickness line of the outer edges in all three directions. The edge can rotate but cannot pull in. Real hull panels between stiffeners lie between the two conditions.",
      table(["Check","Reference","FEM difference"],["Clamped, b/a = 1.0–1.5, linear","Timoshenko Table 35","−0.4 to +0.1%"],["Simply supported, b/a = 1.0–1.5, linear","Timoshenko Table 8","+1.3 to +1.6%"],["Clamped, b/a = 1.5, large deflection","Levy & Greenman 1942","−1.1 to +1.5%"]),
      tip("The simply supported solid model includes transverse shear and a finite hinge line, so it is slightly softer than thin-plate theory."),
      source("engine.mesh · tests/test_temperature_support.py · VERIFICATION.md")
    ), "edge support boundary condition clamped simply supported hinged pinned restraint fem_support"],
    ["What does the yield reference change?",guide(
      eq("Stress ratio = peak von Mises stress / FEM yield reference"),
      "In the stored NL example, 4.745 MPa divided by 22 MPa gives approximately 0.216. Halving the reference doubles this ratio while leaving stresses and displacements unchanged.",
      "A ratio above one flags a stress higher than the entered reference. The solver has no plastic flow, permanent deformation or fracture law. A lower ratio cannot establish safety or compliance.",
      source("fem.csv · peak_vm_over_yield · final stress at sampled integration points")
    ), "peak_vm_over_yield fem_yield_mpa ratio plasticity allowable bending comparison reference yield"],
    ["QLV spring constants at 23 °C",guide(
      table(["Branch","Fitted amplitude cᵢ","Relaxation time τᵢ"],
        ["Permanent c₀","9.419909 MPa","No decay"],["c₁","4.970426 MPa","100 s"],["c₂","2.722294 MPa","1,000 s"],["c₃","3.009183 MPa","10,000 s"]),
      eq("k = 46.753032", "cᵢ,used = scale × cᵢ", "E₀ = k × Σ cᵢ,used ≈ 940.756 × scale MPa"),
      "At a scale of 0.80, E₀ is about 752.605 MPa. The scale changes all amplitudes together, including the permanent term. The relative branch weights, relaxation times and k remain fixed. The elastic E input applies only to LIN and NL.",
      tip("The fit comes from circumferential PE100 pipe coupons at 23 °C with strain targets from 1 to 4%. Scaling tests stiffness sensitivity. It cannot reproduce a separate calibration for extruded sheet or validate a boat panel."),
      source("Rounded values shown · full precision in fe/fit23.json · equation details in Material models")
    ), "QLV k c0 c1 c2 c3 tau fem_qlv_scale relaxation spring initial tangent Prony coefficients pipe fit23 Yan"],
    ["What stays fixed in Class Rules?",guide(
      table(["Estimate","Fixed assumption"],["RINA strength","ReH = 22 MPa"],["RINA deflection","E = 950 MPa"],["Bureau Veritas strength","ReH = 22 MPa"],["IRS","Tabulated plate factor, hull length and spacing"],["ISO 12215-5","Reference pressure only"]),
      "Use the default FEM inputs as a baseline before changing stiffness. Keep the pressure, geometry, mesh and restraints fixed when comparing material sensitivity. Report any difference between the FEM and rule assumptions alongside the results.",
      "The ISO pressure is outside the unreinforced-plastic material scope for the entire 6–24 m study range. No ISO scantling check is provided."
    ), "fixed class rule E ReH RINA BV Bureau Veritas ISO differences"]
  ]];
  const models = ["models","Material models","Elastic and viscoelastic behaviour","The solver uses mm, N, MPa and seconds. Use identical pressure, supports, panel dimensions and mesh to isolate the effect of the model.", [
    ["LIN · Small-displacement elasticity",guide(
      "LIN solves one linear system using the selected E and ν. The defaults are 950 MPa and 0.45. The load acts on the original top face. The small-strain tensor ε is the symmetric displacement gradient.",
      eq("K u = f", "ε = (∇u + ∇uᵀ)/2", "σ = E D(ε)"),
      "Here D(H) = [H + ν tr(H) I / (1 − 2ν)] / (1 + ν) for a symmetric tensor H. I is the identity. D is the isotropic elastic operator normalised by E.",
      tip("At fixed geometry and mesh, doubling pressure doubles the LIN response. Compare the centre displacement with NL to examine geometric sensitivity."),
      source("engine.py · mesh, compute and field · fe/law.py")
    ), "LIN stiffness K linear elastic small displacement Poisson nu Young modulus E"],
    ["NL · Geometric nonlinearity",guide(
      "This model uses St. Venant–Kirchhoff elasticity with the same E and ν as LIN. Changes in geometry allow membrane action. Pressure follows the rotating and changing top face. The solver enforces static equilibrium in the deformed configuration.",
      eq("F = I + ∇u", "H = (FᵀF − I)/2", "S = E D(H)", "P = F S", "σ = P Fᵀ / det(F)"),
      "F is the deformation gradient. H is Green–Lagrange strain. S and P are the second and first Piola stresses. The maps show Cauchy stress σ. NL includes neither yielding nor time-dependent damage.",
      tip("NL and LIN differ in both geometry and pressure direction. The comparison includes both effects. The five-second NL ramp controls increments in a rate-independent calculation."),
      source("fe/law.py · StVK.response · engine.py · fe/panel.py")
    ),"NL nonlinear elastic non-linear large displacement rotation membrane green lagrange stvk strain follower pressure"],
    ["QLV · Nonlinear spring and time history",guide(
      "The 23 °C quasi-linear viscoelastic model uses Biot strain H = U − I. U is the positive square root of FᵀF. The strain measure r below is dimensionless. D is the normalised isotropic operator defined under LIN.",
      eq("r = √[H : D(H)]", "f(r) = 1 − exp(−k r)   for r ≤ 0.04", "Y = [f(r)/r] D(H)"),
      "The double contraction sums component products. At zero strain, f(r)/r tends to k. Above 4% the implementation continues f along its tangent at 4%. This continuation is extrapolation.",
      "A permanent spring and three decaying branches provide the stress M conjugate to U. With step duration Δt and branch relaxation time τᵢ, each update assumes Y varies linearly over that step.",
      eq("aᵢ = exp(−Δt / τᵢ)", "Qᵢ,new = aᵢ Qᵢ,old + [(1 − aᵢ) τᵢ / Δt] ΔY", "M = c₀ Y + Σ cᵢ Qᵢ,new"),
      "Each c in this expression equals its fitted value times the selected QLV scale. The solver transforms the work-conjugate stress to P for equilibrium and to Cauchy stress for output. State updates are committed only after convergence.",
      source("fe/law.py · Material.response, factors, prior and commit · fe/fit23.json")
    ), "QLV Biot k exponential relaxation spring Prony viscoelastic nonlinear update 4% strain tangent"],
    ["QLV · Coefficients and calibration range",guide(
      "The fit used circumferential PE100 pipe coupons at 23 °C. The strain coefficient k is 46.753032. The default ν is 0.45. This table uses a QLV scale of 1. Coefficients are rounded here. The exact values are in fe/fit23.json.",
      table(["Branch","c in MPa","τ in s"],["Permanent","9.419909","—"],["1","4.970426","100"],["2","2.722294","1,000"],["3","3.009183","10,000"]),
      "The initial tangent is k times the sum of all four scaled coefficients, about 940.756 MPa at the default scale. The 5 s panel ramp has physical meaning in QLV. The solution ends at full pressure without a sustained hold.",
      tip("The fitted targets span 1–4% uniaxial strain. Review peak_gp_r_band and the full history. A peak in range cannot validate every integration point or the transfer to extruded sheet under biaxial loading."),
      source("Yan et al. · Construction and Building Materials 482 (2025), 141736 · DOI 10.1016/j.conbuildmat.2025.141736 · VERIFICATION.md")
    ),"coupon calibration fit23 pipe PE100 HDPE relaxation time 23 temperature 1% 4% coefficients k creep"],
    ["Nonlinear solution steps and force checks",guide(
      "The interactive NL and QLV runs start with ten nominal increments over 5 s. A Newton iteration balances internal and pressure forces on free degrees of freedom. Failed steps are split into smaller steps up to a subdivision limit.",
      "Inspect history.csv for accepted times, load, iterations, residual_N and imbalance_N. The solver checks the projected resultant against pressure times original plan area. The reported reaction imbalance refers to the full panel.",
      eq("Final checks   max residual ≤ 1.01 × 10⁻⁴ N", "Full-panel imbalance ≤ 0.01 N"),
      "A second numerical check rejects a solution when the peak residual or reaction imbalance exceeds 1% of the final total applied force. This protects very small load cases from false convergence. It provides no structural acceptance criterion.",
      "Convergence at one load and mesh establishes numerical equilibrium for that discretisation. It leaves mesh error, time-step error, material transfer and boundary assumptions to be checked separately.",
      source("custom_run.py · solve · fe/solve.py · Sim.advance · engine.py · compute")
    ),"Newton nonlinear tolerance history bisection equilibrium residual force ramp failed convergence"]
  ]];
  const validation = ["validation","Verification","What the checks establish","Open Verification in the top bar to see every check with its reference value, and to recompute them on this computer. These checks cover named quantities under specified assumptions.", [
    ["Where do I see the checks, and can I repeat them?",guide(
      "Choose Verification in the top bar. The window opens on the record computed for this release: the numerical checks, the plate-theory and large-deflection comparisons, the stored comparison with CalculiX and two descriptive material comparisons. Each row gives the reference, the value of this solver, the difference and the criterion.",
      "Recompute on this computer solves the same cases again with the installed Python and writes a second record. Switch between Shipped with this release and This computer to compare them. The quick set uses mesh M3 for the plates and three of the ten load levels. The full set repeats everything except the CalculiX comparison, which needs that program.",
      table(["Group","Reference","Criterion"],["Numerical checks","Closed-form solutions, stored CalculiX 2.20 output, independent integration","Fixed absolute tolerances"],["Linear plate theory","Timoshenko and Woinowsky-Krieger (1959), Tables 35 and 8","Centre deflection within ± 2 %"],["Large deflection","Levy and Greenman (1942), NACA TN-853, Table 6","Centre deflection within ± 2 %"],["Independent solver","CalculiX 2.24 on the exported decks","Centre deflection within 0.0001 mm"]),
      tip("A solver that passes these checks solves its equations correctly for these cases. It does not show that a welded HDPE panel behaves as the model assumes. That needs a pressure test."),
      "Save table (CSV) writes the rows on screen. A panel solve and a recomputation cannot run at the same time.",
      source("verification.py · verify.py · reference/verification · VERIFICATION.md")
    ),"verification window recompute repeat checks benchmark Timoshenko Levy plate theory large deflection CalculiX stored record this computer quick full csv"],
    ["How do I repeat a case of the study?",guide(
      "Choose Study cases beside Save as. The list holds six panels of the HDPE Studies case matrix, each with clamped and with simply supported edges. Load sets the panel, the pressure, mesh M4, the nonlinear elastic model and the edge support. Nothing is solved yet.",
      "Run the FEM analysis. Under the reference limits a table then shows centre deflection, both bending stresses and peak von Mises stress of this run beside the study values, with the difference in percent.",
      tip("The comparison appears only while the solved panel matches a study case exactly. Changing the mesh, the temperature or the material removes it."),
      source("reference/study_cases.json · study_cases.py")
    ),"study cases paper reproduce repeat article matrix panel P1 P2 P3 P4 P5 P6 load case compare reference"],
    ["1 · Analytical compression test",guide(
      "An 8 × 6 × 3 mm prism uses eight quadratic bricks. It expands freely in the lateral directions with a normal displacement constraint at each coordinate plane. A 14 kPa load gives 0.672 N on the 8 × 6 mm face.",
      eq("q = 0.014 MPa", "u = (ν q x/E, ν q y/E, −q z/E)"),
      "The comparison requires maximum component error below 10⁻¹⁰ mm. Load error and the equilibrium residual each have a 10⁻¹⁰ N threshold. The test exercises uniform strain, pressure integration and basic constraints.",
      source("verify.py · validation.py · VERIFICATION.md · patch.csv")
    ), "patch test analytical compression reaction force prism validate"],
    ["2 · CalculiX 2.20 centre deflection",guide(
      "The stored references use a 600 × 400 × 10.080059098 mm clamped panel at 14 kPa. The M3 quarter mesh has 18 × 12 × 4 elements. E = 950 MPa and ν = 0.45.",
      table(["Reference","Downward centre w"],["Linear elasticity","7.706006 mm"],["Geometric NL with follower pressure","6.274051 mm"]),
      "The numerical criterion allows an absolute difference up to 0.0001 mm in centre midplane displacement. The check reads stored outputs. Running it requires no local CalculiX installation.",
      tip("The 12 mm saved example uses a thicker panel and gives a different result. Matching centre motion alone leaves the full stress field and discretisation error unverified."),
      source("reference/ccx · linear.dat · nonlinear_p2.dat · centre node 1913 · VERIFICATION.md")
    ),"Calculix CCX solver benchmark reference validation centre center deflection"],
    ["3 · QLV integration and coupon evidence",guide(
      "The numerical test compares nominal uniaxial stress against independent integration of the same relaxation law at 84 times. The maximum absolute difference must be at most 0.0001 MPa.",
      "A separate material check uses digitised readings from Yan et al. at 23 °C. These readings were taken along multiple strain histories within the same study.",
      table(["Group","History","Readings"],["Fit","5 s to 1, 2, 3 or 4%","52"],["Held out","5 s to 1.5%","13"],["Held out","120 s to 4%","19"]),
      "Inspect MAE in MPa and MAPE in percent for the three groups separately. These errors measure agreement with readings and are excluded from the numerical pass flag.",
      tip("Repeated readings from one history are dependent. Report the fit and holdout histories separately. Independent rectangular pressure-panel data remain necessary."),
      source("Yan et al. (2025) · Figs 4b, 11 and 17b · DOI 10.1016/j.conbuildmat.2025.141736 · reference/validation/yan23.csv")
    ),"QLV relaxation fit integration quadrature held out MAE MAPE coupon Yan PE100 experiment calibration validation"],
    ["4 · Additional solver checks",guide(
      "A manufactured bending field checks stress recovery. Rigid rotation and rotation after preload check the elastic and QLV stress transformations. A pressure hold on a prism compares QLV creep against an independent history calculation.",
      "Report loading and hold errors separately for slow ramps. Matching an integrated equation verifies numerical implementation. Transfer from pipe coupons to extruded sheet panels requires independent experimental evidence.",
      source("VERIFICATION.md · verification_report.pdf · Page 3")
    ),"rotation bending verification creep additional checks"],
    ["5 · Reproduce and qualify a result", [
      "Open Verification and choose Recompute on this computer, or run python verification.py from the application folder. The record is written to panel_runs/verification/verification.json.",
      "Read the numerical checks separately from the digitised coupon errors. The HDPE Studies package adds a three-page report (verification_report.pdf) with the same seven numerical checks.",
      "For the actual panel, run all three mesh densities. Check deflection, both bending components, equilibrium, load history and strain range.",
      "Document grade, sheet direction, temperature, edge restraint and loading time. An independent experiment needs a measured pressure history and comparable geometry, supports and response locations."
    ],"experimental validation benchmark limitations quality verification_report.pdf"]
  ]];
  const worked = ["worked","9 m example","Reproduce the 9 m example","Use these fixed check values to trace the calculation. They do not update your project. All dimensions below describe an illustrative case.",[
    ["1 · Enter the panel and hull",guide(
      "Open Pressure & vessel, select RINA + BV + ISO and choose Bottom. Review these inputs before applying settings.",
      table(["Field","Check value"],["Panel ℓ × b × t","600 × 400 × 12 mm"],["LH and LWL","9 m each"],["Station and CB","0.50 and 0.45"],["Draft T and BWL","0.50 m and 2.50 m"],["Section z₀ and bottom z","0.10 m each"],["Service and ISO maximum speeds","20 kn each"],["RINA service and area","Workboat, NAV 30, category C"],["RINA exposure and acceleration","Moderate, automatic"],["BV navigation and service","Coastal, general non-cargo"],["ISO category and duty","B, recreational"],["Loaded mass, BC and β","3,500 kg, 2.2 m and 18°"],["Canoe depth TC","0.50 m"]),
      "For a separate side example use side z = 0.50 m, ZQ = 0.25 m and ZC = 0 m. Check the two height references. The example uses a lower edge for class rules and the panel centre for ISO.",
      tip("The 9 m hull triggers the ISO material-scope warning. The RINA reference also reaches 2 g. Retain both warnings in any comparison.")
    ), "sample demonstration test inputs check 600 x 400 x 12 vessel"],
    ["2 · Read the bottom loads and required thicknesses",guide(
      table(["Calculation","p in kPa","t in mm"],["RINA at its own pressure","14.0000","10.080"],["BV at its own pressure","8.4086","10.000"],["IRS · PF = 66","—","13.981"],["RINA at ISO pressure","29.0257","12.853"],["BV at ISO pressure","29.0257","13.462"]),
      "At their own pressures the RINA deflection limit and BV minimum govern. For a common pressure of 29.0257 kPa both thickness estimates exceed the entered 12 mm.",
      "Three pressures produce three FE load cases per model and mesh. The two common-pressure thickness comparisons use the ISO load already listed. To solve a different thickness, apply it explicitly and run a new case.",
      tip("To compare the TL 2019 and LR 2026 references, keep the same dimensions and select each source separately. At midships, the default TL p₁ gives 11.75 kPa and the LR shell term gives 27.50 kPa for the bottom."),
      source("inputs/panel_all.json · panel_rules.py")
    ),"RINA + BV + ISO sample pressure RINA Bureau Veritas BV ISO IRS load thickness 9m 20kn"],
    ["3 · Read the saved nonlinear example",guide(
      "Open the saved Panel FEM example or select Manual, 14 kPa, NL and Medium M3 at 600 × 400 × 12 mm. Use the default material values. At this thickness, the RINA deflection formula gives 5.927 mm. The 3D calculation gives the values below.",
      table(["Result","Saved example"],["Nominal force","3.360 kN"],["Centre deflection","4.269 mm"],["Peak von Mises","4.745 MPa"],["Peak |bx| and |by|","4.803 and 6.368 MPa"],["Final peak effective strain","0.503%"]),
      tip("The bending components are equivalent stresses from through-depth moments. The local von Mises maximum uses the 3D stress tensor. Comparing these numbers requires their distinct definitions."),
      source("example/result.json · manual_NL_M3")
    ), "saved demo reproducible field map pressure 14 kPa NL M3 strain"],
    ["4 · Change the station while holding the section fixed", guide(
      "Slide the station to each ratio on this hypothetical hull. Keep draft, section elevations and breadth unchanged for this calculation check.",
      table(["x/LWL","RINA kPa","BV kPa"],["0.50","14.0000","8.4086"],["0.70","17.0000","11.8735"],["0.90","20.0000","17.6816"]),
      "RINA blends its endpoint pressures. BV switches wave-motion bands. A real section changes along the hull, so update the local dimensions and coordinate origins before drawing engineering conclusions.",
      source("CLASS_PRESSURE.md · Check case")
    ),"station worked example sensitivity comparison"]
  ]];
  const tl = ["tl","Türk Loydu","Türk Loydu · Midship p₁","July 2019 · Chapter 9 · Quasi-static pressure only. The result supplies one uniform FEM load and no TL thickness.",[
    ["1 · Set the station and heights",guide(
      "Select TL in Pressure & vessel. Use x/LWL = 0.50, full-load LWL of 6–24 m and speed above zero up to 45 kn. Use one baseline for draft T, deck beam height at side H and panel lower edge z. The model assumes one continuous weather deck.",
      table(["Panel","Required heights"],["Bottom","0 ≤ z < T < H"],["Side","0 < T ≤ z < H"]),
      "Select UN, LN-B or LN-C for navigation and choose workboat or motor yacht for service. The example uses UN and workboat. LN-B and LN-C require LWL below 24 m in this comparison. These choices record the comparison context. This p₁ calculation applies no area reduction.",
      "If H is blank, the example assumes freeboard = 0.60 + 0.025 (LWL − 6) m and H = T + freeboard. Enter the actual height when known. This assumed geometry can control the minimum.",
      tip("For side comparisons at the same point, TL allows z ≥ T and LR allows z ≤ T. Their common elevation is the waterline, z = T. ISO uses a separate panel centre height."),
      source("TL_PRESSURE.md · Ch 9, §2 A.4.2 and E.1–2")
    ),"TL p1 tl_depth_m H_m deck height beam depth z side bottom freeboard midship station tl_service tl_navigation motor yacht UN LN_B LN_C"],
    ["2 · Check the governing pressure in kPa",guide(
      "Use L = LWL and all lengths in metres. The coefficient a is 0.036 at midships. The greater of the calculated pressure and the minimum controls.",
      eq("h₀ = |T − z|     h₁ = H − z", "Bottom p₁ = max[0.24 √L (1 − h₀/(2T)) + 10 (h₀ + aL), 10H]", "Side p₁ = max[66.25 (a + 0.024) (0.15L − h₀), 10h₁]"),
      tip("For the 9 m example T = 0.50 m and H = 1.175 m. With z = 0.10 m, bottom pressure rises from 7.672 to 11.75 kPa. At z = T, side pressure rises from 5.36625 to 6.75 kPa."),
      source("TL Ch 9, §2 E.5.1–5.4 · tl_pressure.py")
    ),"TL_raw_kPa TL_floor_kPa TL_governing minimum p1 p₁"],
    ["3 · Check the limits of this load",guide(
      "The selected p₁ term has no speed or service-area multiplier. A bottom speed above 4 √L kn prompts a p₂ review. A speed above 10 √L kn prompts further review. Vessel support conditions determine which additional checks apply.",
      "For planing and semi-planing bottoms, the p₂ comparison remains outstanding. The solver excludes impact and any full design load envelope. Thickness results at this pressure use the separate RINA and BV formulas."
    ),"TL service navigation speed restrictions impact p2 slamming"]
  ]];
  const lr = ["lr","Lloyd’s Register","Lloyd’s Register · Shell pressure","July 2026 · LR-RU-005, Part 5 · Non-displacement shell component only. No impact, LR thickness or class approval.",[
    ["1 · Set the midship load point",guide(
      "Select LR in Pressure & vessel. Use x/LWL = 0.50, full-load LWL of 6–24 m and speed above zero up to 45 kn. The study assumes non-displacement operation and uses V/√LWL ≥ 3 with V in knots and LWL in metres. A value above 10.8 prompts a motion review.",
      "Measure section keel height z₀, panel height z and draft T from the same baseline. Require 0 ≤ z₀ ≤ z ≤ T and z₀ < T. Keep a bottom point below T. A side point can be at the waterline. The example uses CB = 0.45.",
      tip("Enter bottom z at the pressure point, normally one third of the vertical panel height from its lower edge. Both zones use this point. Side z provides a diagnostic value only. Above-water interpolation would also require deck data."),
      source("LR_PRESSURE.md · SSC Part 5 Ch 2 §§2.1–2.2, 3.1, 3.2.2 and 4.2–4.4")
    ),"LR station local keel CB gamma Taylor quotient submerged height midship"],
    ["2 · Choose navigation, hull and service",guide(
      table(["Hull or service","Factor"],["HSC, both or neither","Hf = 1.00"],["LDC only","Hf = 0.95"],["Cargo A, passenger or passenger A","ω = 1.00"],["Cargo B, crew boat, passenger B or yacht","ω = 1.10"],["Patrol","ω = 1.20"],["Pilot or workboat","ω = 1.25"]),
      table(["Navigation","Recorded Gf"],["G1 or Zone 3","0.60"],["G2 or Zone 2","0.75"],["G2A or Zone 1","0.80"],["G3","0.85"],["G4","1.00"],["G5","1.20"],["G6","1.25"]),
      "The example assumes G4, HSC and workboat. The hull factor Hf and service factor ω multiply the unfactored pressure Ps. The editor records the navigation factor Gf separately. This shell term has no Gf multiplier.",
      source("LR SSC Part 5 Ch 3 Tables 3.2.1–3.2.5 and 3.3.1")
    ),"lr_navigation lr_hull lr_service service group LR_Gf LR_Hf LR_omega area"],
    ["3 · Trace the load in kPa",guide(
      "The hydrostatic term Ph combines with the larger of the motion term Pm and pitching term Pp. The program then applies the selected hull and service factors.",
      eq("Tx = T − z₀     kz = exp(−2π Tx / LWL)", "fz = kz + (1 − kz) (z − z₀)/Tx", "Hrm = 0.0771 LWL (CB + 0.2)^0.3 exp(−0.0044 LWL)", "Ph = 10 (T − z)     Pm = 10 fz Hrm     Pp = 6 √LWL","Ps = Ph + max(Pm, Pp)","PBP = δf × Hf × ω × Ps     PSP = PBP"),
      tip("For the 9 m example, Hf = 1.00, ω = 1.25 and wave pressure is 18 kPa. Bottom pressure is 1.25 × (4 + 18) = 27.50 kPa. The paired side load is also 27.50 kPa. The local waterline value of 22.50 kPa is diagnostic only."),
      "This comparison excludes impact, forebody loading and the complete governing combination. Table 3.2.5 lists stiffeners only. The study assumes δf = 1 for plating and uses the paired bottom load for the side per Table 3.3.1. RINA and BV estimates at this pressure are cross-method comparisons.",
      source("lr_pressure.py · LR_Ph_kPa, LR_Pm_kPa, LR_Pp_kPa, LR_Ps_kPa and LR_p_kPa")
    ),"LR hydrostatic pitching motion pressure shell 2026 slamming"]
  ]];
  const fundamentals = [
    ["start", "Quick start", "Set up a local panel", "Use this tool for a single flat panel in a sheet-built HDPE motor monohull, 6–24 m in hull length. Multihulls, rotationally moulded boats and whole-hull analysis are outside its scope.", [
      ["How do I compare a rule estimate with FEM?", [
        "Open HDPE_SCANTLING.bat for Panel FEM and Class Rules. Both tabs share one project. Enter the clear panel spans and thickness in millimetres, then select Bottom or Side.",
        "Open Pressure & vessel. Choose a source, review the vessel data and pressure estimates, then select Apply settings. Cancel leaves the original settings in place.",
        "In Class Rules, check the comparison table and any warnings. Use t copies an unrounded thickness into the input. Keep the entered value if you want to test the original panel.",
        "Choose Panel FEM. Use Material & mesh to review the FEM settings, then Apply settings. Run FEM analysis and confirm the active load, model and mesh before reading a map."
      ], "transfer steps selection setup start button apply cancel"],
      ["What do the two tabs share?", "Both tabs use the same vessel, station, panel dimensions and pressure sources. Switching tabs preserves the case. Class Rules compares local thickness estimates. Panel FEM solves the entered panel and reports displacement, stress and strain. A4 PDF follows the active tab.", "switch tabs same project single application compare FEM rule"],
      ["What are the panel dimensions?", "Enter the longer unsupported span as length X and the shorter span as width Y. Enter the plate thickness through Z. All three dimensions are positive lengths in mm. Choose the panel location independently of its orientation.", "geometry t thickness_mm width_mm length_mm spacing"],
      ["How can I check the example?", "The saved example uses a 600 × 400 × 12 mm panel, manual pressure of 14 kPa, default nonlinear elastic response and M3. Its centre deflection is about 4.269 mm. The example vessel dimensions are illustrative. Verify every input for your case.", "sample demo test 9 m NL"],
      ["How do I leave Help?", "Press Esc or select Close to return to the window underneath. This preserves edits in the pressure window. Press F1 to reopen Help or use the Help button.", "keyboard shortcut"]
    ]],
    ["pressure", "Pressure sources", "Select the applied pressure", "Choose one pressure for a controlled comparison or multiple pressures for separate load cases.", [
      ["What happens when I select one source?", "Manual applies your positive uniform pressure in the selected unit. RINA, Bureau Veritas (BV), ISO 12215-5, Türk Loydu (TL) and Lloyd’s Register (LR) each calculate one pressure. The selected pressure goes to the FEM model and both the RINA and BV thickness calculations. Applying another method’s pressure to a sizing formula is a research comparison.", "common source mode imposed pressure_kpa single compare"],
      ["How do the two comparison modes work?", "RINA + BV evaluates each society’s thickness at its own pressure. RINA + BV + ISO adds the ISO reference load and both sizing estimates at that load. Select TL and LR individually for separate comparisons. FEM solves the selected pressures separately at the same entered thickness for each chosen model and mesh. It does not sum the loads.", "all three both multiple compare methods"],
      ["How do I change the pressure unit?",guide(
        "In Pressure & vessel choose the unit before entering a manual pressure. Changing the unit converts the same load. Review the displayed value, then apply the settings. The display and A4 reports use the selected pressure unit. A completed FEM ZIP retains the unit used at solve time. The default is kPa.",
        table(["Unit","Equivalent to 1 kPa"],["kPa","1"],["Pa","1,000"],["MPa","0.001"],["bar","0.01"],["mbar","10"],["psi","≈ 0.145038"],["kgf/cm²","≈ 0.0101972"],["N/mm²","0.001"]),
        tip("14 kPa equals 0.14 bar or 0.014 MPa. Raw pressure fields labelled kPa in CSV and JSON retain kPa. Material stiffness and stress stay in MPa.")
      ),"unit conversion pressure_unit Pa MPa kPa bar mbar psi kgf/cm2 N/mm2"],
      ["How do I read a pressure in kPa?", "1 kPa equals 1 kN/m² and 0.001 MPa. The nominal resultant in kN is the pressure in kPa times the undeformed area in m². For the 600 × 400 mm example, 14 kPa gives 3.36 kN.", "units uniform force area conversion"],
      ["Why can pressure stay constant as speed changes?", "The RINA sea parameter may reach its draft cap. The BV quasi-static estimate has no direct speed term. ISO factors and pressure minima can also limit variation. Check the calculation details and the operating warnings before comparing speeds.", "flat high speed limit capped planing warning"],
      ["Can I use an externally calculated pressure?", "Select Manual, choose the unit and enter the documented uniform pressure. Keep a record of the source, loading condition, panel area, position and any factors already applied. A pressure input alone cannot represent a transient impact history.", "other society rule Lloyd LR Türk Loydu external"]
    ]],
    ["vessel", "Vessel inputs", "Define the vessel and section", "Use metres for hull geometry, millimetres for plating and knots for speed. Check the origin of each coordinate.", [
      ["Hull length, waterline length and speed", "Hull length LH is the hull reference length in m. LWL is the length of the loaded waterline in m. A blank LWL follows LH in this study. Speed V is in knots. RINA and BV accept service speeds above zero through 45 kn here. The ISO reference can use a separate full-load maximum. Hull length must satisfy 6 m ≤ LH ≤ 24 m. Use 4 m ≤ LWL ≤ LH for RINA, BV and ISO. Both TL and LR require 6 m ≤ LWL ≤ LH.", "vessel_m lwl_m speed_kn V kn length overall boat"],
      ["Panel station x/LWL and block coefficient CB", "Measure the longitudinal position forward from the aft reference. Divide by the waterline length. Enter a fraction from 0 to 1, with 0.50 at midships. Confirm that the aft references coincide across methods. CB is the dimensionless ratio of immersed volume to the product of reference length, breadth and draft. Use a value greater than zero and at most one. If the aft references or breadth definitions differ, evaluate each method separately with its own inputs.", "station_ratio x position longitudinal location block_coefficient x/l displacement volume aft perpendicular FP AP"],
      ["Draft T and waterline breadth BWL", "T locates the loaded waterline above the common section baseline. BV uses the local moulded waterline breadth BWL in its side roll term. Check the breadth again after a station change. Enter both in metres. Verify that draft and section heights share one datum. The ISO canoe-body depth and chine beam have separate definitions.", "draught draft_m bwl_m waterline beam beam width"],
      ["Section bottom z₀ and panel elevations", "Enter z₀ at the section bottom, bottom z at the lower edge of the bottom panel and side z at the lower edge of the side panel, in metres from the same baseline, positive upwards. A section bottom below the baseline has a negative value. The bottom panel starts at or above z₀ and below T. Keep side z at or above bottom z. The ISO side input uses the panel centre relative to the waterline.", "z_bottom_m z_side_m z0_m z0 elevation heights baseline RINA BV"],
      ["RINA design acceleration aCG", "Enter acceleration in multiples of g. A blank field uses the speed-based minimum in moderate or restricted non-rescue service. For smooth or open exposure and for rescue service, enter a documented value. Check any adjustment to the minimum. Review operating conditions at 2 g or above. See the RINA topic for navigation and service choices.", "rina_acg_g aCG 2g designer pilot sea"],
      ["BV navigation area", "Choose the BV navigation condition and vessel service. Launch and seagoing launch have specific coefficients that override the general navigation coefficient n. Check the station band and the wave, roll and minimum terms where applicable. A BV navigation condition and an ISO design category have separate meanings.", "bv_navigation coastal sheltered summer tropical unrestricted n"],
      ["How should I use the station sketch and presets?", "The sketch illustrates input positions. Scale 9 m example generates illustrative dimensions and ISO mass. Use the vessel’s hydrostatics and section drawing to obtain dimensions. Check all example or scaled values, including displacement, chine width, deck and panel positions, before applying a load.", "9m 9 m scale example preview section diagram"]
    ]],
    ["iso", "ISO 12215-5", "ISO · Inputs and scope", "Motor monohull bottom or side plating • ISO 12215-5:2019, corrected 2024-03", [
      ["What does the ISO result cover?", "For unreinforced plastic, ISO 12215-5:2019 limits its material scope to hull lengths below 6 m. At 6 m or more the PE100 pressure comparison is outside that material scope. Panel area, vessel data and the operating case affect the result. It supplies no ISO thickness, PE100 material acceptance, certification or class approval. Use ISO_PRESSURE.md to check the implemented scope, limitations and assumptions.", "plating scantlings standard reference pressure material HDPE limits"],
      ["Design category and duty",guide(
        "Select the ISO design category and intended duty for this operating case. The RINA category is a separate input. The CE design category supplies kDC. The program applies the pressure provisions shown below.",
        table(["Duty","Categories","Pressure treatment"],["Recreational","A, B, C, D","Standard"],["Bareboat rental and charter","A, B, C, D","Standard"],["Light-duty workboat","C, D","Standard"],["Heavy-duty workboat","A, B, upper C","Table J.3 dynamic factor"]),
        "For light-duty category C, both limits apply. Wind must stay at or below Beaufort force 5 and significant wave height at or below 1 m. Heavy duty has maxima of force 9 and Hs = 5 m. Verify actual service conditions separately. Category C alone does not distinguish the two duties.",
        tip("The pressure calculation excludes full commercial assessment and CE conformity. In particular, the remaining applicable Annex J provisions need separate review."),
        source("ISO 12215-5:2019 · Corrected Mar 2024 · Annex J Tables J.1–J.3")
      ),"iso_category iso_duty commercial workboat heavy standard light charter recreational CE design category"],
      ["Loaded mass mLDC and speed V", "Enter the vessel mass in the fully loaded design condition in kilograms. For example, 3.5 tonnes is 3,500 kg. Enter the declared maximum speed at full load in calm water in knots. A blank ISO speed inherits the general speed. Confirm that the two speeds can be equated. Recreational, charter and light-duty cases have a 50 kn limit here.", "iso_speed_kn max speed iso_mass_kg mldc weight displacement maximum craft speed"],
      ["Chine beam BC and deadrise β at 0.4 LWL", "Use the breadth between chines in metres and the local deadrise angle in degrees at the section 40% of the loaded waterline length forward from its aft end. This reference section remains fixed when the panel station moves. BC is a breadth. CB is a dimensionless block coefficient. The ISO calculation limits the deadrise used to 10° through 30°.", "iso_chine_m iso_beta_deg beta deadrise angle hard chine beam b_c"],
      ["Canoe-body depth TC", "Enter the maximum immersed depth of the canoe body measured from the loaded waterline in metres. Check it independently of the section draft. Keep appendages outside this measurement.", "iso_tc_m T_C tc canoe body draught depth keel"],
      ["Side panel centre ZQ and chine height ZC", "Enter the height of the side panel centre and the local chine height in metres relative to the loaded waterline. The waterline is zero. Positive values are above it. A submerged chine has a negative height. Subtract the loaded waterline elevation from a baseline height to convert it. The side centre must lie from the waterline up to the theoretical deck ZSDT. Verify that the entire panel is in the applicable side zone.", "iso_zq_m iso_zc_m side vertical local height deck ZSDT"],
      ["How should I interpret the pressure factors?", "kDC reflects the design category. kDYN represents dynamic loading. kL varies with longitudinal position. kAR accounts for panel area. Check the reported mode and minimum pressures together. A uniform pressure applied in FEM does not model a time-resolved slamming event.", "kAR kDC kL kDYN design factor displacement planing minimum governing"]
    ]],
    ["rules", "Rule comparison", "Read the sizing estimates", "Check which pressure each thickness uses before comparing methods.", [
      ["Required thickness and margin Δt", "The required thickness is the governing estimate for the implemented local checks. The margin in mm equals the entered thickness minus that estimate. A negative margin indicates a shortfall for this calculation. A positive margin cannot establish vessel compliance.", "criteria thickness margin governing minimum strength"],
      ["Which checks govern?", "The RINA estimate compares strength and deflection thicknesses. The BV estimate compares strength and the minimum thickness. RINA also gives an estimated deflection at the entered thickness. Interpret that value alongside the separate FEM prediction.", "stress bending allowable RINA BV deflection design"],
      ["Why is IRS missing a value?", "IRS uses a tabulated plate factor PF to estimate thickness. The reference covers exact lengths from 6 to 24 m in 3 m steps and speeds from 10 to 45 kn in 5 kn steps. Outside these nodes the estimate is unavailable. PF is dimensionless and supplies no pressure for FEM.", "plate factor PF lookup unavailable empty no interpolation IRS"],
      ["Why is the rule plate a single colour?", "A rule calculation supplies one scalar for the panel. The chart and plate share the selected measure. Panel FEM displays a spatial field after a solve. Check the units when switching among thickness, margin and pressure.", "uniform scalar colour map color plate bar"]
    ]],
    ["mesh", "FEM & mesh", "Finite elements and convergence", "The research model uses a rectangular PE100 plate with four clamped edges and a uniform load.", [
      ["Linear, nonlinear or viscoelastic?", "LIN uses small-displacement elasticity. NL includes geometric nonlinearity with elastic material response. QLV uses a quasi-linear viscoelastic material model at 23 °C fitted to pipe coupon data. The five-second ramp represents physical time in QLV. There is no sustained-load hold.", "LIN NL QLV nonlinear material load ramp long term polymer time"],
      ["Coarse, Medium and Fine", "Start with M3 for the saved nonlinear example. Choose the three-density study to compare M2, M3 and M4. This study excludes Custom M7. When the run finishes, switch among the densities and compare the same load case and material model. One grid alone cannot demonstrate convergence.", "mesh resolution M2 M3 M4 3 three level density"],
      ["Elements, nodes and degrees of freedom", "The solver uses a symmetric quarter model of quadratic 20-node C3D20R solid elements. Mesh properties also lists the full mirrored grid and unique nodes, counting shared nodes once. Free DOF refers to the solved quarter. The size columns describe the original X, Y and thickness dimensions in mm.", "quarter grid mesh node layers 20 C3D20R hexahedron brick degrees freedom constraints"],
      ["How do I read the convergence table?", "The in-plane study compares M3 with M4 using the absolute relative change. Its screening targets are 2% for centre deflection and 5% for both bending components. The two extra columns report relative changes in peak von Mises stress and effective strain. Neither has a preset target. Review flagged cases, including extreme element proportions. These thresholds describe numerical sensitivity only.", "screen delta refinement check error target ratio"]
    ]],
    ["results", "Maps & scale", "Inspect the solution", "Choose the load, material model and mesh before comparing fields or saving an image.", [
      ["Why are the edge faces coloured for some fields only?", "In the 3D view the four edge faces take the colour of the map at the plate edge when the field has one value for each plan position: the midplane displacements, the through-thickness maxima (von Mises stress, principal stresses and strains, effective strain) and the bending stresses. Stress samples do not reach the plate edge, so those faces repeat the nearest sampled value. Fields taken at one face only (Stress XX, Stress YY and Shear XY on the loaded or opposite face) keep neutral grey edges, because their value changes through the thickness and a single colour on the edge face would be wrong. Use Section for the deflected shape through the thickness.", "edge side face grey gray colour color thickness 3D solid neutral"],
      ["How do I save a figure for a paper?", "Use the Figure menu beside the camera. It saves the current view (3D, Plan or Section, with the chosen field and scale) as a PNG at 600 dpi, sized to a journal column: 89 mm, 140 mm or 183 mm wide. The labels print at about 7 pt, the background is white and blank margins are trimmed. The file records its resolution, so an image editor reports the physical size. The image holds the map, its colour scale and labels only. Title, caption and the research notice are left out because they belong in the article text, so state there that the result is a research model. The camera button still saves the screen view with its title and notice.", "figure publication paper journal print 600 dpi column 89 140 183 mm PNG export image resolution save"],
      ["What do the reference limits compare?", "Under the key results, three bars compare the solution with rule limits. Deflection is the centre deflection against the RINA guide of 2.5% of the short span. Bending stress is the larger of the two through-thickness bending components against the RINA allowable (ReH / 1.60 = 13.75 MPa) and the Bureau Veritas allowable (0.45 ReH = 9.90 MPa). The mark on each bar is the limit and the number is the ratio to it. The limits use the class reference properties at 23 °C and are not adjusted for panel temperature. Peak von Mises stress is not used here because it is less well converged between meshes than the bending components. This is a comparison with rule values, not an acceptance decision.", "limit bar deflection guide allowable bending stress utilisation ratio RINA BV above within 2.5% 13.75 9.90 check"],
      ["Auto scale, True ×1 and Off", "Auto scale magnifies or reduces vertical displacement to improve visibility. True ×1 shows the calculated vertical displacement at the geometry scale. Off keeps the original shape. These options preserve numeric values and colours. Check the multiplier beside the plot.", "autoscale true scale real normal deformed amplification deflection multiplier"],
      ["3D, Plan and Section", "Drag in 3D to rotate and use the wheel to zoom. Plan shows the original in-plane coordinates. Section cuts through Y = 0. Its dashed line marks the original midplane. The coloured strip follows vertical displacement with the original thickness retained for display.", "cross section plan section view mesh overlay displacement scale"],
      ["Sign convention and units", "X follows the long span and Y the short span. The origin in plan is the centre. Z runs from the underside to the loaded face at Z = t. Positive downward deflection w equals −Uz. Displacements are in mm, stresses in MPa and strains in percent.", "axis axes deflection principal strain stress % units"],
      ["What do the map colours and probes mean?", "Displacement maps sample midplane corner nodes. Stress and strain maps use Gauss points. Von Mises stress shows the highest sampled value through the thickness at each plan position. The grey rim lies outside the sampled grid. Colours interpolate between points. Hover for the nearest sample.", "von mises node contour grey gray border stress interpolation"],
      ["Why did the map disappear?", "Changing the panel, load, FEM material or mesh clears the plotted solution to prevent a mismatch with the new case. Review the updated preview and run FEM again. Use the saved analysis selector to reopen a previous completed case.", "blank map missing refresh solve rerun reset recent"]
    ]],
    ["exports", "Files & support", "Save and reopen a case", "The application runs locally. Save the settings and retain the research notice with your results.", [
      ["Where do the files go?", "Class Rules exports a ZIP with a PDF report, input tables, results and JSON. Panel FEM keeps its archive in panel_runs/<run ID>/PANEL_RESULTS.zip. Browser downloads go to your chosen download folder. Use the camera control for a PNG of the current view.", "export zip png PDF results report csv json download image location"],
      ["How do I inspect the data?", "In the FEM ZIP, use fem.csv and rules.csv for the summaries, material.csv for FEM material settings, mesh_parameters.csv for grid counts and the field tables for individual samples. Open panel_fields.vtk in ParaView for the mirrored solid and displacement vectors. The field.npz arrays preserve the solved quarter.", "ParaView VTK NPZ file nodes Gauss data raw values"],
      ["Can I repeat a case in Abaqus or Nastran?", "Yes, for LIN and NL. Each case folder in the FEM ZIP holds panel_abaqus.inp for Abaqus/Standard and panel_nastran.dat for Simcenter Nastran. Both describe the same quarter mesh, supports, material and pressure, and state this program's centre deflection in their first lines for comparison. NL uses large displacement with a follower pressure (NLGEOM, SOL 401). Expect small differences in NL: Abaqus applies the elastic law to logarithmic strain, while this program uses a St Venant–Kirchhoff solid. CalculiX reads the Abaqus file and uses the same law as this program. QLV has no equivalent standard material, so it has no such files.", "Abaqus Nastran Simcenter CalculiX inp dat export input deck commercial compare verify SOL 401 NLGEOM"],
      ["Will this edit the batch study?", "HDPE_SCANTLING.bat opens the interactive editor for Panel FEM and Class Rules. The separate HDPE Studies package uses HDPE_STUDIES.bat for the fixed matrix, mesh convergence and validation. It has its own inputs and a limit of 46 workers. Select a study and press Start. Changes to an interactive project leave the study matrix unchanged.", "matrix batch interactive ISO full mesh launchers workers"],
      ["A run stopped or the page will not open", "Keep the console open and use the full local address shown there. For a failed panel run, read worker.log in its run folder. For a failed study, use the separate HDPE Studies package and its recovery instructions.", "startup browser offline failure failed error resume recover collect stopped"],
      ["Setup and shutdown", "Extract all folders together and install 64-bit Python. The first setup needs internet access to install the dependencies. Subsequent use is local. Finish or cancel the current solve, save the project, then choose Window → Quit HDPE Scantling.", "Windows setup Python dependencies localhost offline quit close"]
    ]],
    ["limits", "Scope & sources", "Know the limits", "HDPE Scantling v1.0 · 2026 · Single-panel research model for motor monohulls.", [
      ["What can this application assess?",guide(
        "Use HDPE Scantling only for local flat panels in motor monohulls built from HDPE sheet, with hull length from 6 to 24 m inclusive. The reference material is PE100. The model assumes a uniformly loaded rectangular panel and prescribed edge restraints.",
        "Multihulls, rotationally moulded boats, entire hulls and complete structural systems are outside its scope. The model cannot establish the strength of the whole boat from a panel result.",
        tip("No classification society approval is implied. Keep the research warning with every result."),
        source("HDPE Scantling v1.0 · 2026")
      ),"scope limitations intended use rotationally moulded rotational molding rotomolded extruded sheets plates welded whole hull local panel motor monohull multihull catamaran about 2026"],
      ["What has been verified?", "Validation in HDPE Studies runs numerical checks and a material comparison using PE100 pipe coupon data. Agreement with a stored solver result supports numerical verification. Independent experimental validation of a uniformly loaded rectangular PE100 panel remains open.", "verification CalculiX validated coupon test experimental physical validation"],
      ["What is outside the model?", "The panel model omits detailed welds, stiffener flexibility, global hull response, impact transients and long-term creep. A pressure estimate does not establish a safe operating envelope. The results cannot support fabrication, class approval or certification.", "safety limits warning hull weld qualification slamming disclaimer"],
      ["Where are the method notes?", "Read README.md for operation and CLASS_PRESSURE.md for RINA and BV. ISO_PRESSURE.md, TL_PRESSURE.md and LR_PRESSURE.md describe their respective pressure methods. Use the HDPE Studies documentation for the fixed matrix and its numerical and coupon checks.", "documentation source reference ISO 12215-5 RINA Bureau Veritas class QR"],
      ["Which standards are included?", "HDPE Scantling compares selected RINA and Bureau Veritas local checks, an IRS thickness reference and an ISO 12215-5 pressure estimate. The editor also supplies pressure terms from Türk Loydu (July 2019) and Lloyd’s Register (July 2026). No TL, LR or ISO thickness is calculated. Check the original rules and editions independently.", "available methods TL LR ISO HDPE PE100 supported"]
    ]]
  ];
  const parts=Object.fromEntries(fundamentals.map(c=>[c[0],c]));
  parts.pressure[4].unshift(["Which combination should I run?",guide(
    table(["Source","FEM loads","RINA and BV sizing"],["Manual, RINA, BV, ISO, TL or LR","One","Both formulas at the chosen pressure"],["RINA + BV","Two","Each at its own pressure"],["RINA + BV + ISO","Three","Own pressures plus both formulas at ISO pressure"]),
    "Keep pressure and geometry fixed to compare sizing formulas. Keep thickness and geometry fixed to compare FEM response across pressures. IRS supplies a thickness estimate independently.",
    tip("Check Pressure factors and the assumptions before selecting Apply settings. Local sea pressures act uniformly on the panel. HDPE Scantling excludes transient impact and internal-fluid loads.")
  ),"RINA + BV + ISO choose selection workflow comparison native cross loads"]);
  parts.rules[4].push(["How do the batch identifiers work?",guide(
    "For the fixed matrix in the separate HDPE Studies package, the first letter denotes RINA (R), BV (B), TL (T) or LR (L) pressure. The second denotes the RINA, BV or IRS thickness. RINA and BV thicknesses are calculated at their native loads before pairing.",
    table(["Applied load","RINA t","BV t","IRS t"],["RINA","RR","RB","RI"],["BV","BR","BB","BI"],["TL p1","TR","TB","TI"],["LR shell","LR","LB","LI"]),
    "Example 20-09D400-RB means 20 kn, 9 m, bottom, 400 mm pitch, RINA pressure and BV thickness. In the zone position only, D means bottom and B means side. Matching physical cases reuse the same solve.",
    "The offshore prefix O- excludes RINA loads and RINA thicknesses. LR as a pair code means LR pressure on the RINA plate. ISO loads are available in the interactive workspace only.",
    tip("The matrix covers both areas automatically. TL p1 uses July 2019 and the LR shell term uses July 2026. Slamming and full governing design combinations are excluded. The assumed freeboard controls the TL bottom pressure floor."),
    source("RULES.md · TL_PRESSURE.md · LR_PRESSURE.md · inputs_resolved.csv")
  ),"matrix batch weights pairing RR BR BI RI BB RB ID 2160"]);
  parts.vessel[4].push(["When should the same hull be entered twice?", guide(
    "The methods may use different longitudinal origins and breadth conventions. The RINA study takes the greatest waterline breadth in CB. BV refers to breadth at half waterline length for CB. Local BWL for BV side roll is a separate input.",
    "If the origins or coefficients differ, run each source separately using its correct values. Align the actual panel location before interpreting the pressures.",
    source("CLASS_PRESSURE.md · Geometry conventions")
  ), "block coefficient breadth datum aft origin station different methods"]);
  parts.mesh[4].unshift(["Boundary conditions and element formulation",guide(
    "The full plate has four clamped edges and a uniform top pressure. Two reflection planes reduce the calculation to a quarter. Each solid node has three translations.",
    table(["Location","Constraint or load"],["X = 0","Ux = 0 by symmetry"],["Y = 0","Uy = 0 by symmetry"],["X = ℓ/2 or Y = b/2","All translations fixed through the thickness"],["Z = t","Pressure toward the plate interior"]),
    "A 20-node quadratic hexahedron uses eight integration points on a 2 × 2 × 2 grid. Displacements are interpolated from the eight corners and twelve midside nodes. The maps mirror the solved quarter with sign changes for the relevant components.",
    tip("Use this idealisation only for a symmetric flat panel and symmetric load. The model omits actual weld and stiffener flexibility, asymmetric restraints and pressure gradients."),
    source("engine.py · mesh and field · fe/fem.py · fe/panel.py")
  ),"C3D20R fixed edges clamped degrees symmetry boundary displacement support element nodes Gauss points"]);
  parts.mesh[4].push(["Custom M7 · Choose your own mesh resolution",guide(
    "Open Material & mesh in Panel FEM. Use Custom M7 for one selected grid. Turn off the three-density study. Specify full-panel element counts, including both halves along X and Y.",
    table(["Direction","Even counts","Initial count"],["X · long span","8–96","36"],["Y · short span","8–48","24"],["Z · thickness","2–8","4"]),
    eq("Full elements = NX × NY × NZ ≤ 9,216", "Quarter grid = (NX/2) × (NY/2) × NZ", "Nominal sizes = ℓ/NX, b/NY, t/NZ   [mm]"),
    "For a 600 × 400 × 12 mm panel, 36 × 24 × 4 gives 3,456 full elements with dimensions 16.67 × 16.67 × 3.00 mm. The solved quarter uses 18 × 12 × 4 elements. These counts match M3 for this geometry only.",
    tip("Check element proportions and compare multiple grids. Save each M7 case separately to compare resolutions. The built-in convergence table uses M2, M3 and M4 only."),
    source("engine.py · mesh_info.py · custom_run.py")
  ), "mesh_nx mesh_ny mesh_nz custom 7 M7 resolution element counts 9216 even density refinement size thickness layers"]);
  parts.mesh[4].push(["Mesh counts and refinement targets",guide(
    "For a 600 × 400 mm panel, the three preset meshes refine the in-plane directions and keep four layers through the thickness.",
    table(["Mesh","Quarter X × Y × Z","Full elements"],["M2 · Coarse","12 × 8 × 4","1,536"],["M3 · Medium","18 × 12 × 4","3,456"],["M4 · Fine","24 × 16 × 4","6,144"]),
    eq("Change (%) = 100 |(value M3 − value M4) / value M4|"),
    "Use this change for centre deflection w and the maxima of |bx| and |by|. A result within 2% for w and 5% for both bending stresses passes this screen. Check the M2 trend too. The screen does not assess peak von Mises stress or strain r. The change in r is relative, even though its raw values are already percentages. Missing or near-zero reference data require separate review.",
    "The standalone mesh study includes selected through-thickness and time-step comparisons. Check elongated cells where panel aspect ratio exceeds 4 or the element dimension ratio exceeds 20.",
    source("engine.py · mesh_counts · custom_run.py · mesh_summary · README.md")
  ),"nodes count elements size mesh convergence M2 M3 M4 fine check tolerance target refinement delta"]);
  parts.results[4].push(["Bending stress, principal stress and von Mises stress",guide(
    "The bending components bx and by use the first moments of σxx and σyy about the reference midplane. A positive bending value corresponds to tension on the loaded face.",
    eq("bx = (6/t²) ∫ σxx (Z − t/2) dZ", "by = (6/t²) ∫ σyy (Z − t/2) dZ"),
    "Each integral runs through the thickness from 0 to t and uses the sampled Gauss values. The equivalent bending component excludes a uniform membrane contribution. Face stresses use the nearest Gauss layer without surface extrapolation.",
    "With principal Cauchy stresses σ₁ ≥ σ₂ ≥ σ₃, the 3D equivalent stress is",
    eq("σvm = √{[(σ₁ − σ₂)² + (σ₂ − σ₃)² + (σ₃ − σ₁)²] / 2}"),
    tip("The plate formulas use allowable bending stresses. A peak von Mises value and a bending component correspond to different measures. Select the measure that matches the comparison."),
    source("engine.py · field · fieldexport.py · _maps")
  ),"von Mises principal stress bending bx by sigma vm Gauss through thickness loaded face membrane"]);
  parts.results[4].push(["Effective strain and principal strain",guide(
    "Effective strain r uses an energy norm. The strain tensor is infinitesimal for LIN, Green–Lagrange for NL and Biot for QLV. A map gives the largest sampled r through depth at the final load, multiplied by 100 for percent.",
    "Principal strain maps use small-strain eigenvalues for LIN and principal stretch minus one for NL and QLV. Maximum and minimum values may lie at different depths.",
    tip("A history peak may occur before the final increment. Use history.csv and the QLV strain-band flag when discussing calibration limits."),
    source("engine.py · field · fieldexport.py · _maps")
  ),"principal effective percent r stretch Strain Biot"]);
  const projects = ["projects","Projects & windows","Save, reopen and print","The project keeps the inputs and links to completed results in this installation. The export buttons let you take a report or the numerical data with you.", [
    ["Create a local project or a copy", [
      "Choose New to start a case, then set the panel, vessel and pressure. Choose Apply settings to commit changes in Pressure & vessel.",
      "Choose Save or press Ctrl+S. Enter the project name, project date and any notes, then confirm with Save project or Save changes. The shortcut opens the dialog.",
      "After a solve, select the desired result and save again to link the completed analysis and selected view. Click the project title to edit the name, date or notes. The project date records your chosen design or study date. The automatic save time identifies the latest edit.",
      "Before changing scope or thickness, choose Save as or Ctrl+Shift+S to keep a separate copy."
    ],"new save project date project_date year Ctrl S save as ctrl shift s notes rename copy duplicate name"],
    ["Open a project or restore missing results",guide(
      "Choose Open or Ctrl+O and select the local project. HDPE Scantling checks its result link against the saved inputs. If the run is missing or no longer matches, review the inputs and run the analysis again.",
      table(["Folder","Keep for"],["projects","Project records in .hdpe.json files"],["panel_runs","Completed FEM runs and export archives"],["example","Bundled example and linked results"],["work","Resuming batch runs"] ),
      tip("Back up these folders together. A local project file alone cannot restore the numerical fields on another computer.")
    ), "open Ctrl O restore recent saved run local project folder backup link missing"],
    ["Move a case to another computer",[
      "Click the project name or select Save. Enter a name, choose Download inputs and keep the .hdpe.json copy.",
      "On the other installation select Open, then Import file. Select that copy and save it as a new local project. Review the project date, vessel length, material and mesh before solving.",
      "Run FEM again to generate results there. To retain the original fields and values, also transfer the results ZIP separately."
    ],"portable download inputs .hdpe.json import file transfer data zip"],
    ["Print an A4 report",guide(
      "A4 PDF uses the active tab. Save the project name and date first. In Class Rules, check the selected pressures, thickness estimates and scope warnings, then click A4 PDF. In Panel FEM, finish a solve and select its pressure, model and mesh before requesting the PDF.",
      "The FEM report summarises completed cases and shows maps for the selected dataset. Display magnification preserves the computed values. For a picture of the current view, use the camera. Keep the ZIP for numerical data.",
      tip("If A4 PDF is unavailable in Panel FEM, check whether you are viewing a mesh preview or edited inputs. Select a completed matching result or run the updated analysis.")
    ),"A4 PDF printing report download results plot scale output disabled export"],
    ["Move or close the results pane",guide(
      table(["Results toolbar","Action"],["Standard view","Return to the normal working layout."],["Half-width results","Share the workspace between inputs and results."],["Minimize to a tab","Fold the results pane and keep a tab for returning."],["Full-screen results","Expand the result. Press Esc to return."],["Close results","Hide the view. Choose Reopen results to display it again."]),
      "The same actions are in Window under Results view. They preserve the result files on disk."
    ),"full screen half width split minimise minimize tab restore reopen close pane layout escape"],
    ["Arrange the app window or return to a browser",guide(
      "Choose Window for the whole application. On supported Windows systems, use Left half or Right half to position the app, Minimize to hide it, Maximize to fill the desktop, or Restore to return to the previous size. Move to browser tab transfers the workspace to the browser.",
      "In a regular browser tab, use Open new tab and the results pane controls. Use the operating system or browser to arrange the outer window.",
      "Launch the editor with HDPE_SCANTLING.bat. For browser mode, run python studio.py --browser from the installation folder with the Python environment active. Keep the console open while HDPE Scantling is running."
    ),"Window layout move to browser tab full screen half left right minimize maximize restore Edge Chrome Windows"],
    ["Save and quit safely",guide(
      "Finish or cancel the current solve. Save any edits and choose Window → Quit HDPE Scantling. This stops the local server for the session, including other tabs that use that server. Saved files remain on disk.",
      "If you already closed the browser tab and the server is still running, press Ctrl+C in the console. Use the current console address to reconnect to a running session."
    ),"quit exit close app shutdown console server stop"]
  ]];
  const library = [parts.start, materials, projects, worked, parts.exports, parts.pressure, parts.vessel,parts.rules,rina,bv,irs,parts.iso,isoSteps,tl,lr,parts.mesh,models,parts.results,validation,parts.limits];
  const groups = {start:'Getting started',pressure:'Loads & sizing',mesh:'Finite elements',validation:'Evidence & scope'};
  const related = {
    start:['materials','projects','worked','pressure'],materials:['models','mesh','rules','validation'],projects:['start','exports','results'], worked:['rules','models','validation'], exports:['projects','start','results'],
    pressure:['rina','bv','iso','tl','lr','irs'], vessel:['pressure','rina','bv','iso','tl','lr'], rules:['rina','bv','irs','isoMath','tl','lr'],
    tl:['vessel','lr','pressure','worked'], lr:['vessel','tl','pressure','worked'],
    rina:['worked','bv','rules'], bv:['worked','rina','rules'], irs:['worked','rules'],
    iso:['isoMath','worked'], isoMath:['iso','worked'],mesh:['materials','models','results','validation'],
    models:['materials','mesh','results','validation'], results:['models','mesh','exports'],validation:['models','limits'],limits:['validation','exports']
  };
  const lookup = new Map(library.map(c=>[c[0],c]));
  const normalized = value => String(value).normalize('NFKD').toLowerCase()
    .replace(/[\u0300-\u036f]/g,'').replace(/β/g,' beta ').replace(/δ/g,' delta ')
    .replace(/ν/g,' nu ').replace(/ξ/g,' xi ').replace(/μ/g,' mu ').replace(/σ/g,' sigma ')
    .replace(/[^a-z0-9]+/g,' ').trim();
  const modal=document.createElement('dialog');
  modal.id='peHelp';
  modal.setAttribute('aria-labelledby','peHelpTitle');
  modal.innerHTML=`
    <div class="ph-head">
      <div class="ph-identity"><h2 id="peHelpTitle">HDPE Scantling <span>Handbook</span></h2><p>2026</p></div>
      <button type="button" id="helpClose">Close <kbd>Esc</kbd></button>
    </div>
    <div class="ph-find">
      <input id="helpSearch" type="search" autocomplete="off" aria-label="Search all help topics"
             placeholder="Search a method, input or result" maxlength="120">
      <button id="phClear" type="button" hidden>Clear</button>
    </div>
    <div class="ph-body">
      <div id="phTopics" role="group" aria-label="Help topics"></div>
      <select id="phTopicMenu" aria-label="Select a help topic"></select>
      <div class="ph-scroll" tabindex="0" role="region" aria-labelledby="phHeading">
        <div class="ph-tools">
          <h3 id="phHeading" aria-live="polite"></h3>
          <button type="button" id="phExpand"></button>
        </div>
        <p id="phIntro"></p>
        <div id="phRelated"></div>
        <div id="phContent"></div>
      </div>
    </div>
    <div class="ph-notice"><span>6–24 m sheet-built HDPE motor monohulls · Local panels only · Excludes rotational moulding and whole-hull assessment.</span><strong>Research use only.</strong> Results may contain errors. <strong>Do not use for production or construction.</strong></div>`;
  document.body.append(modal);
  const local=id=>modal.querySelector('#'+id);
  const topics=local('phTopics'), search=local('helpSearch'), content=local('phContent');
  const menu=local('phTopicMenu'), expand=local('phExpand'), buttons=new Map();
  let active=parts.start;

  function text(parent,tag,value,cls) {
    const node=document.createElement(tag);
    if(value!=null)node.textContent=value;
    if(cls)node.className=cls;
    parent.append(node);
    return node;
  }
  function button(parent,label,click,cls) {
    const b=text(parent,'button',label,cls);
    b.type='button';
    b.addEventListener('click',click);
    return b;
  }
  function block(parent,el) {
    if(typeof el==='string')text(parent,'p',el);
    else if(Array.isArray(el)) {
      const steps=text(parent,'ol');
      for(const row of el)text(steps,'li',row);
    }else if(el.lines) {
      const area=text(parent,'div',null,'ph-equation');
      for(const row of el.lines)text(area,'div',row);
    }else if(el.head) {
      const grid=text(parent,'table',null,'ph-grid');
      const heading=text(text(grid,'thead'),'tr');
      for(const label of el.head)text(heading,'th',label).scope='col';
      const tbody=text(grid,'tbody');
      for(const row of el.rows) {
        const tr=text(tbody,'tr');
        for(const [i,v] of row.entries()) {
          if(i)text(tr,'td',v);
          else text(tr,'th',v).scope='row';
        }
      }
    }else if(el.ref)text(parent,'p',el.ref,'ph-ref');
    else if(el.note)text(parent,'p',el.note,'ph-note');
  }
  function answer(item,opened,topic) {
    const [question,body]=item;
    const card=text(content,'details');
    const summary=text(card,'summary',question);
    if(topic)text(summary,'span',topic,'ph-result-topic');
    const area=text(card,'div',null,'ph-answer');
    for(const entry of body?.blocks||[body])block(area,entry);
    card.open=opened;
    card.addEventListener('toggle',expansionState);
  }
  function expansionState() {
    expand.hidden=!content.childElementCount;
    expand.textContent=content.querySelector('details:not([open])')?'Expand all':'Collapse all';
  }
  expand.onclick=()=>{
    const open=!!content.querySelector('details:not([open])');
    for(const card of content.children)card.open=open;
    expansionState();
  };
  function navigate(id) {
    active=lookup.get(id)||parts.start;
    search.value='';
    paint();
    buttons.get(active[0]).scrollIntoView({block:'nearest',inline:'nearest'});
  }
  function paint() {
    const query=normalized(search.value);
    const tokens=query.split(' ').filter(Boolean);
    const hits=[];
    menu.value=query?'':active[0];
    local('phClear').hidden=!search.value;
    for(const chapter of library) {
      const b=buttons.get(chapter[0]);
      b.setAttribute('aria-pressed',String(!query && chapter===active));
      if(!query)continue;
      const title=normalized(chapter[1]+' '+chapter[2]);
      for(const item of chapter[4]) {
        const heading=normalized(item[0]), aliases=normalized(item[2]||'');
        const whole=title+' '+heading+' '+aliases+' '+normalized(JSON.stringify(item[1]));
        if(!tokens.every(token=>whole.includes(token)))continue;
        // Exact parameter names and question titles appear before body-only matches.
        const score=(heading.includes(query)?10:0)+(aliases.includes(query)?8:0)+
          (title.includes(query)?6:0)+tokens.filter(w=>heading.includes(w)).length;
        hits.push({item,chapter,score});
      }
    }
    const links=local('phRelated');
    links.replaceChildren();
    content.replaceChildren();
    if(query) {
      local('phHeading').textContent=hits.length===1?'1 match':hits.length+' matches';
      local('phIntro').textContent=hits.length?'Search results from the handbook.':'Try a shorter search or select a topic.';
      hits.sort((a,b)=>b.score-a.score).forEach(({item,chapter},i)=>answer(item,i===0,chapter[1]));
      if(!hits.length)button(links,'Clear search',reset);
    }else {
      local('phHeading').textContent=active[2];
      local('phIntro').textContent=active[3];
      for(const key of related[active[0]]||[])button(links,lookup.get(key)[1],()=>navigate(key));
      active[4].forEach((item,i)=>answer(item,i===0));
    }
    expansionState();
    content.parentElement.scrollTop=0;
  }
  function reset(){
    search.value='';paint();search.focus();
  }
  text(menu,'option','Browse topics').value='';
  let group;
  for(const [id,title] of library) {
    if(groups[id]) {
      text(topics,'h4',groups[id]);
      group=text(menu,'optgroup');
      group.label=groups[id];
    }
    text(group,'option',title).value=id;
    const b=button(topics,title,()=>navigate(id));
    b.dataset.helpTopic=id;
    buttons.set(id,b);
  }
  menu.onchange=()=>navigate(menu.value||active[0]);
  window.openHelp = function(section='') {
    if(!modal.open)modal.showModal();
    navigate(section);
    if(window.matchMedia('(pointer: fine)').matches) search.focus({preventScroll:true});
    else local('helpClose').focus({preventScroll:true});
  };
  document.getElementById('helpOpen')?.addEventListener('click',()=>window.openHelp());
  local('helpClose').addEventListener('click',()=>modal.close());
  local('phClear').onclick=reset;
  search.addEventListener('input',paint);
  modal.addEventListener('click',e=>{
    if(e.target!==modal)return;
    const r=modal.getBoundingClientRect();
    if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)modal.close();
  });
  document.addEventListener('keydown',e=>{
    if(e.key==='F1'&&!e.altKey&&!e.ctrlKey&&!e.metaKey){
      e.preventDefault();e.stopPropagation();
      if(!modal.open)window.openHelp();
    }else if(e.key==='Escape'&&modal.open){
      e.preventDefault();e.stopPropagation();modal.close();
    }
  },true);
})();
