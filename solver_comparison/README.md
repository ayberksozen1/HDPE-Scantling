# Solver comparison

Input files, scripts and results for the comparison of HDPE Scantling with Abaqus/Standard and Simcenter Nastran in the article (verification table and the figure with the stress maps of the three programs).

Six panels of the study matrix were solved with clamped and with hinged edges, which gives 12 jobs for each program. All programs use the same nodes, elements, elastic constants, supports and pressure.

| Item | Value |
|---|---|
| Model | Quarter panel with two symmetry planes, panel length 600 mm |
| Elements | 20-node hexahedra, mesh M4, four elements through the thickness |
| Material | Linear elastic, E = 950 MPa, Poisson's ratio 0.45 |
| Load | Pressure that follows the deformed surface, applied in 10 equal steps |
| Analysis | Large displacement, static |
| Abaqus | Abaqus/Standard 2025, element C3D20R, `*STEP, NLGEOM` |
| Nastran | Simcenter Nastran 2612, SOL 401, element CHEXA, `PARAM,LGDISP,1` |
| Units | N, mm, MPa |

In the file names `simple` means hinged edges: the edge nodes at mid-thickness are fixed in the three directions and the edge is free to rotate. `clamped` fixes all edge nodes.

## Content

| Path | Content |
|---|---|
| `panels.csv` | The six panels: spacing, thickness, pressure and the rules they come from |
| `make_decks.py` | Writes all 24 input files from `panels.csv` (Python 3, no extra packages) |
| `abaqus/models` | 12 Abaqus input files (`.inp`) |
| `abaqus/RUN_ABAQUS.bat` | Runs the 12 jobs and reads the results |
| `nastran/models` | 12 Nastran input files (`.dat`) |
| `nastran/RUN_NASTRAN.bat` | Runs the 12 jobs and reads the results |
| `abaqus/reference.csv`, `nastran/reference.csv` | Values of HDPE Scantling for the same 12 cases |
| `results/solver_comparison.csv` | Centre deflection and bending stress of the three programs, with differences |

The input files in `abaqus/models` and `nastran/models` are the output of `make_decks.py`. They are included so that the jobs can be run without Python.

## Running the jobs

A licence of the program is needed. The scripts were written for Windows.

Abaqus: double-click `abaqus/RUN_ABAQUS.bat`. If the `abaqus` command is not found, start the file from the Abaqus Command window. The script writes `ABAQUS_OUTPUT.zip` with `ABAQUS_RESULTS.csv` (centre deflection and stress), `ABAQUS_FIELDS.csv` (deflection and surface stresses of the quarter panel) and `ABAQUS_IMAGES` (contour images).

Nastran: double-click `nastran/RUN_NASTRAN.bat`. SOL 401 needs the Multistep Nonlinear module. The script writes `NASTRAN_RESULTS.csv` (centre deflection) and `NASTRAN_FIELDS.zip` (`.op2` files with displacements and stresses).

Both scripts skip finished jobs when they are started again. They keep no log files: these are deleted when each job ends, and the `work` folder is deleted when all 12 jobs are done.

## Results

`results/solver_comparison.csv` holds the values returned by these runs. Deflection is the vertical displacement of the mid-thickness node at the panel centre. Bending stress is the bending part of the transverse stress, taken through the thickness at the integration points nearest the centre. Differences are relative to HDPE Scantling.

| Program | Edges | Cases | Quantity | Difference |
|---|---|---|---|---|
| Abaqus/Standard 2025 | Clamped | 6 | Centre deflection | +0.02 to +0.62% |
| Abaqus/Standard 2025 | Hinged | 6 | Centre deflection | +0.13 to +0.45% |
| Abaqus/Standard 2025 | Both | 12 | Bending stress | −1.4 to +0.04% |
| Simcenter Nastran 2612 | Clamped | 6 | Centre deflection | −1.2 to −0.03% |
| Simcenter Nastran 2612 | Hinged | 6 | Centre deflection | −0.07 to +0.19% |

The centre deflections of the 12 cases range from 0.06 to 2.3 times the plate thickness.

Solver output files (`.odb`, `.op2`, `.f06` and similar) are not part of this repository.

Research use only. Abaqus is a product of Dassault Systèmes and Simcenter Nastran is a product of Siemens. This work is not affiliated with or endorsed by either company.
