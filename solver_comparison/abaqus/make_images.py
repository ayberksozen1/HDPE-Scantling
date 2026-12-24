"""Contour images of every finished job, drawn by Abaqus/Viewer.

Started by RUN_ABAQUS.bat in the work folder:  abaqus viewer noGUI=../make_images.py
Writes ABAQUS_IMAGES/<case>_<quantity>.png. A failure here does not affect the result tables.
"""
from __future__ import print_function
import glob, os, sys
from abaqus import session
from abaqusConstants import *

WORK = os.getcwd()
OUT = os.path.join(os.path.dirname(WORK), 'ABAQUS_IMAGES')
if not os.path.isdir(OUT):
    os.makedirs(OUT)

# file name, variable, position, refinement, view. Back shows the lower face (z = -t/2).
PLOTS = (('deflection_U3', 'U', NODAL, (COMPONENT, 'U3'), 'Iso'),
         ('lower_face_S22', 'S', INTEGRATION_POINT, (COMPONENT, 'S22'), 'Back'),
         ('lower_face_Mises', 'S', INTEGRATION_POINT, (INVARIANT, 'Mises'), 'Back'))


def note(text):
    print(text, file=sys.__stdout__)


def optional(label, call):
    """Cosmetic settings may differ between Abaqus versions, so they never stop the run."""
    try:
        call()
    except Exception as e:
        note('  setting skipped (%s): %s' % (label, e))


vp = session.viewports[session.currentViewportName]
optional('window', lambda: vp.setValues(origin=(0., 0.), width=200., height=150.))
optional('background', lambda: session.graphicsOptions.setValues(backgroundStyle=SOLID, backgroundColor='#FFFFFF'))
optional('print', lambda: session.printOptions.setValues(vpDecorations=OFF))
optional('image size', lambda: session.pngOptions.setValues(imageSize=(2000, 1500)))
optional('annotations', lambda: vp.viewportAnnotationOptions.setValues(title=OFF, state=OFF, compass=OFF))

count = 0
for path in sorted(glob.glob(os.path.join(WORK, 'P*.odb'))):
    case = os.path.splitext(os.path.basename(path))[0]
    try:
        odb = session.openOdb(name=path, readOnly=True)
        vp.setValues(displayedObject=odb)
        show = vp.odbDisplay
        step = len(odb.steps)-1
        frames = odb.steps[list(odb.steps.keys())[step]].frames
        show.setFrame(step=step, frame=len(frames)-1)
        show.display.setValues(plotState=(CONTOURS_ON_DEF,))
        optional('true scale', lambda: show.commonOptions.setValues(
            deformationScaling=UNIFORM, uniformScaleFactor=1., visibleEdges=FEATURE))
        optional('full panel', lambda: show.basicOptions.setValues(
            mirrorAboutXzPlane=True, mirrorAboutYzPlane=True))
        for name, variable, position, refinement, view in PLOTS:
            show.setPrimaryVariable(variableLabel=variable, outputPosition=position, refinement=refinement)
            vp.view.setValues(session.views[view])
            vp.view.fitView()
            session.printToFile(fileName=os.path.join(OUT, case+'_'+name), format=PNG, canvasObjects=(vp,))
            count += 1
        note('%-12s images written' % case)
        odb.close()
    except Exception as e:
        note('%-12s no image: %s' % (case, e))
note('%d images in ABAQUS_IMAGES' % count)
