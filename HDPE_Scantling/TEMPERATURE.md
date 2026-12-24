# Panel temperature and edge support

<p style="color:#b21220"><strong>Research use only.</strong> Results may contain errors. <strong>Do not use for production or construction.</strong></p>

The main matrix keeps its published condition: 23 °C and all edges clamped. The solver also accepts a panel temperature from 0 to 80 °C and a simply supported edge. The **Sensitivity** study in HDPE Studies and the **Material & mesh** dialog in HDPE Scantling use these options.

## Temperature

The QLV coefficients (`fe/fit23.json`) and E = 950 MPa refer to 23 °C. At another temperature T the solver multiplies the short-term stiffness of both material models by

f(T) = exp[−C (T − 23 °C) / Tg], with C = 3.213 and Tg = 153 K,

taken from the instantaneous-modulus law of [Yan et al. (2025)](https://doi.org/10.1016/j.conbuildmat.2025.141736), Eq. (7) and Table 2 (PE100). The strain term of that law cancels in the ratio. The same paper also supplies the 23 °C relaxation data used to fit the QLV model.

The same paper gives a time–temperature shift, log α = −0.1006 (T − T0) (Eq. 17). The solver does **not** apply it to the five-second ramp. Yan's E0(T) is already the modulus at the start of relaxation at T. Adding the shift on top counts the temperature effect twice. In a one-dimensional check against the tensile moduli of [Shahin et al. (2020)](https://doi.org/10.1016/j.polymertesting.2020.106800), Table 1, the ratio E(60 °C)/E(23 °C) is 0.489 measured, 0.460 with f(T) alone and 0.297 with f(T) plus the shift. `benchmarks.py` reports the full comparison, including [Ryu et al. (2024)](https://doi.org/10.7837/kosomes.2024.30.6.699), Table 1.

| T (°C) | f(T) | Shahin E/E23 | Ryu E/E25 (model ratio) |
|---|---|---|---|
| 23 | 1.000 | 1.000 | – |
| 40 | 0.700 | 0.745 | 0.848 (0.730) |
| 55 | 0.531 | – | 0.689 (0.533) |
| 60 | 0.460 | 0.489 | – |
| 65 | 0.432 | – | 0.500 (0.432) |
| 75 | 0.350 | – | 0.402 (0.350) |
| 80 | 0.302 | 0.267 | – |

Up to 60 °C the law is 6% softer than the Shahin moduli and 13–23% softer than the Ryu moduli, so it errs towards larger deflection. At 80 °C it is 13% stiffer than Shahin. Use 80 °C results with that in mind.

The yield reference moves with the least-squares line through the tensile yield averages of Shahin et al. (2020), Table 1. It remains a comparison marker. Neither model includes plasticity.

Limits. A uniform panel temperature is assumed, with no through-thickness gradient and no thermal strain. Long holds, creep and the time shift are outside the five-second comparison. The Yan data come from circumferential coupons of PE100 pipe, not from extruded sheet. Bertagna et al. (2026), Applied Ocean Research 172, 105115, measured E = 943 MPa (n = 7) on 15 mm marine HDPE sheet at room temperature, close to the 950 MPa used here.

## Edge support

`clamped` fixes every node of the two outer faces of the quarter model. This is the published batch condition. `simple` fixes only the mid-thickness line of those faces in all three directions. The result is a hinged, in-plane immovable edge that can rotate. Stiffeners and adjacent panels give a restraint between the two, so the pair bounds the response of a real panel.

Verification (`benchmarks.py`, `tests/test_temperature_support.py`):

- Linear centre deflection against Timoshenko & Woinowsky-Krieger (1959), Table 35 (clamped) and Table 8 (simply supported), for b/a = 1.0, 1.2 and 1.5 at M4: clamped −0.39 to +0.10%, simply supported +1.33 to +1.56%. The solid model includes transverse shear and a finite hinge line, so the simply supported panel is slightly softer than thin-plate theory.
- Geometrically nonlinear clamped plate with b/a = 1.5 against Levy & Greenman (1942), NACA TN-853, Table 6, ten points from w/h = 0.11 to 1.97 at M4 (ν = 0.316): −1.12 to +1.49%.
