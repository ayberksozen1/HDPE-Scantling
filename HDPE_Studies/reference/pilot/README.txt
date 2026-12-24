HDPE Studies / fixed midship research design
Research use only. Results may contain errors. Do not use for production or construction.

planned_matrix.csv and planned_coverage.csv are input calculations.
They are not the output of a completed full parametric study.
mesh_selection.csv identifies the 34 planned sensitivity cases.

pilot_pressure_comparison.csv contains actual M4 solutions.
All four pressures act on the same BV plate, without thickness recalculation.
Case: 9 m, 20 kn, inshore, 600 x 400 x 10 mm, clamped bottom panel.
TL uses 2019 p1. LR uses July 2026 shell pressure. The original bottom pilot
remains applicable. lr_pilot.csv separately compares paired and local cases
on the same 10 mm plate. lr_audit.csv lists all 240 pressure scenarios.
Loads follow the deformed surface over a common 5 s ramp. No impact.

The other pilot CSVs contain actual refinement tests for 20-09D400-RR,
with a different plate (RINA 10.080059 mm) at 14 kPa. M2/M3/M4 keep
four layers. Through-thickness studies keep the same M3 in-plane grid.
The time check uses M4 only. These limited checks do not establish
mesh independence across the entire design or physical panel validation.

verification.json accompanies reference/verification_example.pdf.
The numerical checks use the matching CalculiX meshes. Coupon metrics
summarise PE100 pipe readings. They are excluded from the pass flag.
