"""Build docs/HDPE_Scantling_Manual.pdf from the text below and the screenshots in docs/figures.

python docs/build_manual.py

Needs reportlab, which the application itself does not use. The typeface is the DejaVu Sans
that ships with Matplotlib, the same as in the A4 reports.
Research use only. Results may contain errors. Do not use for production or construction.
"""
from pathlib import Path
import os
import sys

import matplotlib
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Frame, Image, KeepTogether, PageBreak, PageTemplate, Paragraph,
                                Spacer, Table, TableStyle)

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
import version

FONTS = Path(matplotlib.__file__).parent / 'mpl-data' / 'fonts' / 'ttf'
pdfmetrics.registerFont(TTFont('Body', str(FONTS / 'DejaVuSans.ttf')))
pdfmetrics.registerFont(TTFont('Body-Bold', str(FONTS / 'DejaVuSans-Bold.ttf')))
pdfmetrics.registerFont(TTFont('Body-Italic', str(FONTS / 'DejaVuSans-Oblique.ttf')))
pdfmetrics.registerFontFamily('Body', normal='Body', bold='Body-Bold', italic='Body-Italic', boldItalic='Body-Bold')

INK, SOFT, LINE, RED, ACCENT = '#1a1a1a', '#575757', '#d5d5d5', '#b21220', '#2b5797'
NOTICE = 'Research use only. Results may contain errors. Do not use for production or construction.'
WIDTH = A4[0] - 36 * mm

body = ParagraphStyle('body', fontName='Body', fontSize=9.6, leading=14.2, textColor=INK, alignment=TA_LEFT, spaceAfter=6)
small = ParagraphStyle('small', parent=body, fontSize=8.4, leading=12, textColor=SOFT, spaceAfter=4)
h1 = ParagraphStyle('h1', parent=body, fontName='Body-Bold', fontSize=22, leading=27, spaceAfter=3)
h2 = ParagraphStyle('h2', parent=body, fontName='Body-Bold', fontSize=13, leading=17, spaceBefore=13, spaceAfter=5)
step = ParagraphStyle('step', parent=body, leftIndent=16, bulletIndent=0, spaceAfter=3.5)
bullet = ParagraphStyle('bullet', parent=body, leftIndent=13, bulletIndent=2, bulletFontSize=9.6, spaceAfter=3)
caption = ParagraphStyle('caption', parent=small, spaceBefore=4, spaceAfter=9)
cell = ParagraphStyle('cell', parent=body, fontSize=8.8, leading=12.4, spaceAfter=0)
head = ParagraphStyle('head', parent=cell, fontName='Body-Bold', textColor=SOFT, fontSize=8.2)


def steps(*items):
    return [Paragraph(text, step, bulletText=f'{number}.') for number, text in enumerate(items, 1)]


def steps_from(start, *items):
    return [Paragraph(text, step, bulletText=f'{number}.') for number, text in enumerate(items, start)]


def bullets(*items):
    return [Paragraph(text, bullet, bulletText='•') for text in items]


def figure(name, text, width=WIDTH):
    path = HERE / 'figures' / name
    picture = Image(str(path))
    scale = width / picture.imageWidth
    picture.drawWidth, picture.drawHeight = width, picture.imageHeight * scale
    frame = Table([[picture]], colWidths=[width])
    frame.setStyle(TableStyle([('BOX', (0, 0), (-1, -1), .6, colors.HexColor(LINE)),
                               ('LEFTPADDING', (0, 0), (-1, -1), 0), ('RIGHTPADDING', (0, 0), (-1, -1), 0),
                               ('TOPPADDING', (0, 0), (-1, -1), 0), ('BOTTOMPADDING', (0, 0), (-1, -1), 0)]))
    return KeepTogether([frame, Paragraph(text, caption)])


def grid(header, rows, widths):
    data = [[Paragraph(x, head) for x in header]] + [[Paragraph(x, cell) for x in row] for row in rows]
    table = Table(data, colWidths=[w * WIDTH for w in widths], repeatRows=1)
    table.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#f3f3f3')),
                               ('LINEBELOW', (0, 0), (-1, -1), .5, colors.HexColor(LINE)),
                               ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                               ('TOPPADDING', (0, 0), (-1, -1), 4), ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
                               ('LEFTPADDING', (0, 0), (-1, -1), 6), ('RIGHTPADDING', (0, 0), (-1, -1), 6)]))
    return [table, Spacer(1, 8)]


def page(canvas, doc):
    canvas.saveState()
    w, h = A4
    canvas.setFont('Body-Bold', 9.5)
    canvas.setFillColor(colors.HexColor(INK))
    canvas.drawString(18 * mm, h - 13 * mm, 'HDPE Scantling and HDPE Studies')
    canvas.setFont('Body', 8.2)
    canvas.setFillColor(colors.HexColor(SOFT))
    canvas.drawRightString(w - 18 * mm, h - 13 * mm, f'User guide   /   Version {version.VERSION}   /   {version.YEAR}')
    canvas.setStrokeColor(colors.HexColor(LINE))
    canvas.setLineWidth(.6)
    canvas.line(18 * mm, h - 15.5 * mm, w - 18 * mm, h - 15.5 * mm)
    canvas.setFillColor(colors.HexColor('#fff2f2'))
    canvas.rect(18 * mm, 12 * mm, w - 36 * mm, 6.4 * mm, stroke=0, fill=1)
    canvas.setFillColor(colors.HexColor(RED))
    canvas.setFont('Body-Bold', 8.2)
    canvas.drawCentredString(w / 2, 14.1 * mm, NOTICE)
    canvas.setFillColor(colors.HexColor(SOFT))
    canvas.setFont('Body', 8)
    canvas.drawRightString(w - 18 * mm, 8 * mm, f'{doc.page:02d}')
    canvas.drawString(18 * mm, 8 * mm, 'Local panel analysis for 6–24 m sheet-built HDPE monohulls. No classification approval or physical validation.')
    canvas.restoreState()


def code(text):
    return f'<font face="Body-Bold">{text}</font>'


def section(title, *flow):
    """A heading that never stays alone at the foot of a page."""
    flow = list(flow)
    return [KeepTogether([Paragraph(title, h2), flow[0]])] + flow[1:]


def story():
    s = []
    add = s.append
    add(Paragraph('User guide', h1))
    add(Paragraph(f'HDPE Scantling and HDPE Studies, version {version.VERSION}. {version.AUTHOR}, '
                  f'{version.AFFILIATION}. {version.LICENSE} licence.', small))
    add(Spacer(1, 4))
    add(Paragraph('This guide covers the two programs that accompany the article “Structural design of HDPE small '
                  'craft: evidence, class rules and hull-panel analysis”.', body))
    s.extend(grid(['Program', 'Use it to', 'Sections'], [
        ['<b>HDPE Scantling</b>', 'Work on one rectangular hull panel: rule pressures, rule thicknesses and the '
                                  'finite element response at the thickness you enter', '1 to 6'],
        ['<b>HDPE Studies</b>', 'Run the whole panel study of the article in one batch', '7']], [.24, .62, .14]))
    add(Paragraph('Both are research software for flat panels of sheet-built HDPE monohulls of 6–24 m. They give no '
                  'approval and no acceptance decision. Rotationally moulded boats, multihulls, welds, stiffeners and '
                  'whole-hull behaviour are outside their scope. Section 8 lists what the model leaves out.', body))
    add(Paragraph('The screens were captured on Linux. On Windows the fonts and window frames look slightly '
                  'different.', body))

    s.extend(section('1 &nbsp; Install and start', *steps(
        'Extract the ZIP into a writable local folder, for example ' + code('C:\\HDPE') + '. Keep all subfolders together.',
        'Install 64-bit Python 3.12 from python.org if it is missing. Keep the options for the Python launcher and '
        'Tcl/Tk ticked.',
        'Double-click ' + code('HDPE_SCANTLING.bat') + ' in the folder HDPE_Scantling. The first start downloads '
        'NumPy, SciPy and Matplotlib into a local folder. Later starts work offline.',
        'Keep the console window open while you work. The program opens in its own window or in a browser tab at an '
        'address on 127.0.0.1. Nothing is uploaded.')))
    add(Paragraph('HDPE Studies starts in the same way with ' + code('HDPE_STUDIES.bat') + ' in its own folder. On other '
                  'systems run ' + code('pip install -r requirements.txt') + ' and then ' + code('python studio.py')
                  + ' or ' + code('python batch_window.py') + '.', body))
    s.extend(grid(['In the archive', 'Contents'], [
        ['User_Guide.pdf', 'This guide'],
        ['HDPE_Scantling', 'The program for one panel, with its source code, tests and an example'],
        ['HDPE_Studies', 'The batch program, with its source code, tests and reference results'],
        ['README.md, LICENSE', 'Short description and the licence']], [.34, .66]))
    add(Paragraph('Windows may warn about a file from the internet when a .bat file starts for the first time. The '
                  'files are plain text, so you can open them in an editor and read them before you allow them.', body))
    add(figure('overview.jpg', 'Figure 1. HDPE Scantling after the start, with the stored example panel.'))
    s.extend(grid(['', 'Area', 'Purpose'], [
        ['<b>1</b>', 'Geometry', 'Length, width and thickness of the panel in mm'],
        ['<b>2</b>', 'Pressure &amp; vessel', 'Rule or manual pressure, hull, speed, station'],
        ['<b>3</b>', 'Material &amp; mesh', 'Modulus, temperature, edge support, custom mesh'],
        ['<b>4</b>', 'Mesh density', 'Coarse, Medium, Fine or Custom, and the mesh study'],
        ['<b>5</b>', 'Run FEM analysis', 'Starts the solution'],
        ['<b>6</b>', 'Result field', 'Mesh, displacement, stress or strain, as 3D view, plan or section'],
        ['<b>7</b>', 'Key results', 'Centre deflection, peak von Mises stress, peak effective strain, total load'],
        ['<b>8</b>', 'Reference limits', 'Result beside the limits of RINA and Bureau Veritas'],
        ['<b>9</b>', 'Class Rules', 'Plate thickness that each rule asks for'],
        ['<b>10</b>', 'A4 PDF, Export ZIP', 'Report and full data of the selected result']], [.07, .28, .65]))

    s.extend(section('2 &nbsp; Solve a panel, step by step',
        Paragraph('The example is a bottom panel of 600 × 400 mm, 12 mm thick, on a 9 m boat at 20 kn. Repeat it to '
                  'check your installation: the last step must give 4.269 mm.', body)))
    s.extend(steps(
        '<b>Geometry.</b> Enter length 600, width 400 and thickness 12. The long edge runs along X.',
        '<b>Pressure.</b> Open <b>Pressure &amp; vessel</b> and choose <b>RINA</b>. Set hull length 9 m, speed 20 kn and '
        'station 0.5. The right side shows the applied load, here 14.00 kPa, and warnings about the assumptions. Press '
        '<b>Apply settings</b>.'))
    add(figure('pressure.jpg', 'Figure 2. Pressure &amp; vessel with the RINA load case. The other buttons switch to '
                               'Bureau Veritas, ISO 12215-5, Türk Loydu, Lloyd’s Register or a manual pressure.',
               width=.86 * WIDTH))
    s.extend(steps_from(3,
        '<b>Material.</b> Open <b>Material &amp; mesh</b>. The defaults are PE100 at 23 °C with E = 950 MPa, ν = 0.45 '
        'and clamped edges. Change the panel temperature (0–80 °C) or the edge support here if you need to.',
        '<b>Response model.</b> Keep <i>Nonlinear elastic (NL)</i>. <i>LIN</i> is small-displacement elasticity. '
        '<i>QLV</i> adds viscoelastic relaxation fitted to PE100 coupons.'))
    add(figure('material.jpg', 'Figure 3. Material and mesh settings. The rule formulas keep their own reference '
                               'properties when these values change.', width=.62 * WIDTH))
    s.extend(steps_from(5,
        '<b>Mesh.</b> Keep <b>Medium (M3)</b> for a first look. Use <b>Fine (M4)</b> for values you want to report.',
        '<b>Run.</b> Press <b>Run FEM analysis</b>. A medium mesh takes seconds, a fine mesh up to a minute or two. The '
        'centre deflection must read 4.269 mm, the peak von Mises stress 4.745 MPa.'))

    s.extend(section('3 &nbsp; Read the result',
        Paragraph('Choose <b>Displacement</b>, <b>Stress</b> or <b>Strain</b> and then a field. Drag to rotate, scroll to '
                  'zoom and hover to read a value. The scale buttons change the drawn deflection only, never the '
                  'numbers.', body)))
    add(figure('stress.jpg', 'Figure 4. Von Mises stress. With clamped edges the peak lies at the middle of the long '
                             'edges, not at the centre.', width=.74 * WIDTH))
    add(figure('section.jpg', 'Figure 5. Section along the centreline, drawn 13.3 times larger than real.',
               width=.62 * WIDTH))
    s.extend(bullets(
        '<b>Reference limits</b> (8 in Figure 1). The mark on each bar is the limit. Deflection is compared with the RINA '
        'guide of 2.5 % of the short span. Bending stress is compared with the RINA allowable (yield / 1.60 = '
        '13.75 MPa) and the Bureau Veritas allowable (0.45 × yield = 9.90 MPa). A ratio above 1 exceeds the limit. This '
        'is a comparison, not an acceptance check.',
        '<b>Mesh study.</b> Tick <i>Mesh study</i> under the mesh buttons to solve M2, M3 and M4 together. The table '
        'gives the change from M3 to M4. The targets are 2 % in centre deflection and 5 % in the two bending stresses. '
        'Peak von Mises stress and strain converge more slowly and have no target.'))
    add(figure('mesh_study.png', 'Figure 6. Mesh study of the example panel. Deflection changes by 0.22 % from M3 to M4, '
                                 'peak von Mises stress by 6.19 %.', width=.8 * WIDTH))

    s.extend(section('4 &nbsp; Read the rule thicknesses',
        Paragraph('Open the <b>Class Rules</b> tab. It uses the same panel and pressure. For the example the program '
                  'gives 10.08 mm for RINA, 10.00 mm for Bureau Veritas and 13.98 mm for IRS, against 12 mm '
                  'entered.', body)))
    add(figure('class_rules.jpg', 'Figure 7. Required thickness by rule. The vertical mark is the entered thickness, so '
                                  'the red IRS bar shows a shortfall.', width=.66 * WIDTH))
    s.extend(bullets(
        'The table below the figure names the governing criterion: deflection for RINA, the 10 mm minimum for Bureau '
        'Veritas and the empirical table for IRS.',
        '<b>Use t</b> copies a rule thickness into the panel. Run the analysis again to see the response at that '
        'thickness.',
        'ISO 12215-5, Türk Loydu and Lloyd’s Register supply a pressure only. The IRS thickness does not depend on the '
        'pressure.',
        'The clauses behind every formula are listed in RULES.md and in the Help window (F1).'))

    s.extend(section('5 &nbsp; Repeat a case of the article', *steps(
        'Choose <b>Study cases</b> beside Save as. The list holds six panels of the study, each with clamped and with '
        'simply supported edges.',
        'Press <b>Load</b>. The panel, pressure, fine mesh, nonlinear model and edge support are set. If your current '
        'inputs are not saved, the program asks before replacing them.',
        'Press <b>Run FEM analysis</b>. A table under the reference limits puts your run beside the study values.')))
    add(figure('cases.jpg', 'Figure 8. The twelve study cases with their deflection in the article’s data.',
               width=.74 * WIDTH))
    add(figure('case.png', 'Figure 9. Case P2, clamped, solved again. All four results agree with the study to the '
                           'digits shown.', width=.86 * WIDTH))

    s.extend(section('6 &nbsp; Check the solver and take results out',
        Paragraph('<b>Verification</b> in the top bar lists every check of the solver with its reference value, computed '
                  'value, difference and criterion. The window opens on the record computed for this release. '
                  '<b>Recompute on this computer</b> solves the cases again with your installation.', body)))
    add(figure('verification.jpg', 'Figure 10. Verification window. All 59 criteria are met in this release.',
               width=.74 * WIDTH))
    s.extend(grid(['Group', 'Compared with', 'Criterion'], [
        ['Numerical checks (7)', 'Closed-form solutions, stored CalculiX 2.20 output, independent integration',
         'Fixed absolute tolerances'],
        ['Linear plate theory (6)', 'Timoshenko and Woinowsky-Krieger (1959), Tables 35 and 8',
         'Centre deflection within ±&nbsp;2&nbsp;%'],
        ['Large deflection (10)', 'Levy and Greenman (1942), NACA TN-853, Table 6', 'Centre deflection within ±&nbsp;2&nbsp;%'],
        ['Independent solver (12, stored)', 'CalculiX 2.24 on the input decks this program exports',
         'Centre deflection within 0.0001&nbsp;mm'],
        ['Commercial solvers (24, stored)', 'Abaqus/Standard 2025 and Simcenter Nastran 2612 on the same nodes',
         'Centre deflection within ±&nbsp;2&nbsp;%'],
        ['Material law, temperature factor', 'PE100 coupon readings and tensile moduli from the literature',
         'Descriptive, none']], [.27, .46, .27]))
    add(figure('levy.png', 'Figure 11. Large deflection of a clamped plate. The dashed line is linear theory, which '
                           'stops holding once the deflection approaches the thickness.', width=.72 * WIDTH))
    add(Paragraph('These checks show that the solver handles its equations correctly for the listed cases. They are not '
                  'an experimental validation. An independent pressure test of a welded PE100 sheet panel is still '
                  'needed.', body))
    s.extend(grid(['Button', 'What you get'], [
        ['<b>A4 PDF</b>', 'A report of the selected result: key numbers, maps, solved cases, mesh sensitivity, '
                          'reference limits, loading assumptions and scope notes (Figure 12)'],
        ['<b>Export ZIP</b>', 'Inputs and results as CSV and JSON, field data, a VTK file for ParaView, and for every '
                              'LIN and NL case ' + code('panel_abaqus.inp') + ' and ' + code('panel_nastran.dat')
                              + ' to repeat the case in Abaqus/Standard or Simcenter Nastran. QLV has no such files.'],
        ['<b>Figure…</b>', 'The current view as a 600 dpi PNG, 89, 140 or 183 mm wide'],
        ['<b>Save</b>', 'A project file that keeps the inputs and the link to the solved result on this computer']],
        [.2, .8]))
    add(figure('report.jpg', 'Figure 12. The first two pages of the A4 report for the example panel.', width=.72 * WIDTH))

    add(PageBreak())
    s.extend(section('7 &nbsp; Run the whole study with HDPE Studies', *steps(
        'Start ' + code('HDPE_STUDIES.bat') + '. Choosing a study shows its plan. Nothing is solved yet.',
        'Run <b>Validation</b> first. It checks the solver and shows that the installation works. It took 22 seconds '
        'on the computer used here.',
        'Choose <b>Run all</b> for clamped edges and press <b>Start</b>. When it has finished, choose <b>Run all, simply '
        'supported</b> in the same folder. The second archive then pairs every panel with its clamped result.',
        'Choose <b>Sensitivity</b> for the temperature study at 23, 40 and 60 °C.')))
    s.extend(grid(['Study', 'Solves', 'Result file'], [
        ['Run all: validation, mesh convergence and parametric study', '1,786', 'RESULTS.zip'],
        ['Run all, simply supported: the same with hinged edges', '1,786', 'RESULTS_SIMPLE.zip'],
        ['Parametric study: 240 panel positions, fine mesh, NL and QLV', '1,614', 'MATRIX_RESULTS.zip'],
        ['Mesh convergence', '240', 'MESH_RESULTS.zip'],
        ['Sensitivity: 34 panels, three temperatures, both supports, both models', '408', 'SENSITIVITY_RESULTS.zip'],
        ['Validation: seven numerical checks and the coupon comparison', 'checks only', 'VALIDATION_RESULTS.zip']],
        [.58, .14, .28]))
    add(figure('studies_ready.png', 'Figure 13. HDPE Studies with the plan of Run all: 4,492 results from 1,786 unique '
                                    'solves.', width=.62 * WIDTH))
    add(Paragraph('<b>Time.</b> On the two-core computer used for these screens, one fine-mesh solve took about half a '
                  'minute. At that speed Run all needs roughly 15 hours of computing divided by the number of parallel '
                  'workers. The program sets the workers from the cores and the free memory, about 2.6 GB per '
                  'fine-mesh solve and 46 at most.', body))
    add(figure('studies_running.png', 'Figure 14. The parametric study shortly after the start.', width=.62 * WIDTH))
    s.extend(bullets(
        '<b>Stop</b> halts the run and keeps the finished solves. <b>Resume</b> continues from there. Keep the folder '
        + code('work') + ' until the ZIP is written.',
        'Closing the window stops all workers. Minimising it does not.',
        'When the study is complete, read <b>Result archive check</b> at the foot of the window, then '
        + code('SUMMARY.txt') + ' inside the ZIP.'))
    add(figure('studies_done.png', 'Figure 15. A finished validation run. The archive check reports PASS and no errors.',
               width=.62 * WIDTH))
    s.extend(grid(['File in the ZIP', 'Contents'], [
        ['SUMMARY.txt, run.json', 'Completion, checks and errors. Start here.'],
        ['responses.csv', 'One row for each panel, pressure, thickness and model'],
        ['scantlings.csv, pressure_coverage.csv', 'Rule thicknesses and pressures before any solution'],
        ['pressure_effect_vs_BV.csv', 'Every other pressure against Bureau Veritas on the same plate'],
        ['mesh.csv, through_thickness.csv, time_step.csv', 'Mesh, layer and time-step sensitivity'],
        ['support_comparison.csv', 'Simply supported against clamped (RESULTS_SIMPLE.zip)']], [.44, .56]))
    add(Paragraph('The same studies run without a window, for example ' + code('python run.py all --workers 8')
                  + ' or ' + code('python run.py sensitivity') + '.', body))

    s.extend(section('8 &nbsp; What the model does not cover', *bullets(
        'One flat rectangular plate under uniform static pressure. No slamming or other transient load.',
        'Edges are ideally clamped or ideally hinged. A real panel between stiffeners lies between the two. '
        'Welds and stiffener flexibility are not modelled.',
        'The material is elastic or viscoelastic. There is no yielding, no failure criterion and no long-term creep '
        'beyond the five-second load ramp.',
        'The QLV coefficients come from pipe coupons at 23 °C. Their transfer to extruded sheet is not validated.',
        'Temperature scales the short-term stiffness only. Thermal strain is not included.',
        'Class formulas are selected local checks. No scantling approval and no certification is given.')))

    s.extend(section('9 &nbsp; If something goes wrong', *grid(['What you see', 'What to do'], [
        ['The console closes at once or reports that Python is missing', 'Install 64-bit Python 3.12 with the launcher '
                                                                         'and start the .bat file again.'],
        ['The first start stops while installing', 'The packages come from the internet. Check the connection or the '
                                                   'proxy of your institution.'],
        ['No window opens', 'Copy the full address from the console into a browser on the same computer.'],
        ['The program was moved and no longer starts', 'Rename the folder ' + code('.venv') + ' and start again. It is '
                                                       'rebuilt.'],
        ['HDPE Studies uses fewer workers than you chose', 'Free memory sets the limit. Close other programs.']],
        [.42, .58])))

    s.extend(section('10 &nbsp; Cite, licence, further reading',
        Paragraph(f'Cite the software as: {version.CITATION} Cite the accompanying article as well once it is '
                  f'published. The source code is released under the {version.LICENSE} licence (file LICENSE). It was '
                  'written with Claude (Anthropic) under the direction of the author.', body)))
    s.extend(grid(['File', 'Contents'], [
        ['README.md', 'Full workflow, projects, units, command line'],
        ['Help (F1)', 'Searchable handbook with the equations of every rule and model'],
        ['VERIFICATION.md', 'Definition and criterion of every solver check'],
        ['RULES.md, CLASS_PRESSURE.md, ISO_PRESSURE.md, LR_PRESSURE.md, TL_PRESSURE.md',
         'Rule formulas as implemented, with clause references'],
        ['TEMPERATURE.md', 'Temperature law and its limits'],
        ['CHANGELOG.md', 'Changes between versions']], [.42, .58]))
    return s


def build(target=HERE / 'HDPE_Scantling_Manual.pdf'):
    doc = BaseDocTemplate(str(target), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=21 * mm,
                          bottomMargin=23 * mm, title=f'HDPE Scantling {version.VERSION} · User guide',
                          author=version.AUTHOR, subject=NOTICE)
    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id='page', leftPadding=0, rightPadding=0,
                  topPadding=0, bottomPadding=0)
    doc.addPageTemplates([PageTemplate(id='page', frames=[frame], onPage=page)])
    doc.build(story())
    return target


if __name__ == '__main__':
    print(build())
