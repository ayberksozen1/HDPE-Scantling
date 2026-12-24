"""Reads work/P*.odb and writes two tables. Started by RUN_ABAQUS.bat.

ABAQUS_RESULTS.csv: centre deflection and stress of each job beside the values of HDPE Scantling.
ABAQUS_FIELDS.csv:  deflection and surface stresses of the quarter panel, for contour plots.
ABAQUS_OUTPUT.zip:  both tables and the images of make_images.py.
The work folder is deleted when all jobs are complete.
"""
from __future__ import print_function
import csv, math, os, shutil, sys, zipfile
from odbAccess import openOdb
from abaqusConstants import INTEGRATION_POINT, ELEMENT_NODAL

HERE = os.path.dirname(os.path.abspath(sys.argv[0]))
if not os.path.isfile(os.path.join(HERE, 'reference.csv')):
    HERE = os.getcwd()
WORK = os.path.join(HERE, 'work')


def vec(v):
    return v.data if str(v.precision) == 'SINGLE_PRECISION' else v.dataDouble


def named(inst, odb, kind, name):
    sets = getattr(inst, kind)
    return sets[name] if name in sets.keys() else getattr(odb.rootAssembly, kind)[name]


def read(path):
    odb = openOdb(path, readOnly=True)
    try:
        step = odb.steps[list(odb.steps.keys())[-1]]
        frame = step.frames[-1]
        if abs(frame.frameValue-1.) > 1e-6:
            return None, 'STOPPED AT LOAD %.3f' % frame.frameValue, []
        inst = odb.rootAssembly.instances[list(odb.rootAssembly.instances.keys())[0]]
        xyz = dict((n.label, [float(c) for c in n.coordinates]) for n in inst.nodes)
        ufield, stress = frame.fieldOutputs['U'], frame.fieldOutputs['S']
        u = dict((v.nodeLabel, [float(c) for c in vec(v)]) for v in ufield.values)
        ctr = named(inst, odb, 'nodeSets', 'CTR')
        centre = sorted(v.nodeLabel for v in ufield.getSubset(region=ctr).values)
        gauss = stress.getSubset(position=INTEGRATION_POINT)
        mises = max(float(v.mises) for v in gauss.values)
        # Bending stress at the Gauss column nearest the centre: 6*mean((z/t-1/2)*S22).
        col = {}
        for v in gauss.getSubset(region=named(inst, odb, 'elementSets', 'COLUMN')).values:
            if v.integrationPoint in (1, 5):
                col[v.elementLabel, v.integrationPoint] = float(vec(v)[1])
        els, g, by = sorted(set(k[0] for k in col)), 1./math.sqrt(3.), 0.
        for k, e in enumerate(els):
            for ip, xi in ((1, -g), (5, g)):
                by += 6.*((k+.5+.5*xi)/len(els)-.5)*col[e, ip]/(2*len(els))
        half = max(c[2] for c in xyz.values())
        # Stresses extrapolated to the nodes and averaged over elements, both faces.
        total = {}
        for v in stress.getSubset(position=ELEMENT_NODAL).values:
            n = v.nodeLabel
            if abs(abs(xyz[n][2])-half) < 1e-6*half:
                s = vec(v); q = total.setdefault(n, [0., 0., 0., 0.])
                q[0] += float(s[0]); q[1] += float(s[1]); q[2] += float(v.mises); q[3] += 1.
        fields = []
        for n in sorted(xyz):
            x, y, z = xyz[n]
            if abs(z) < 1e-6*half:
                fields.append(('mid-plane', x, y, -u[n][2], '', '', ''))
            elif n in total:
                q = total[n]
                fields.append(('upper' if z > 0 else 'lower', x, y, -u[n][2], q[0]/q[3], q[1]/q[3], q[2]/q[3]))
        w = [-u[n][2] for n in centre]
        return w+[abs(by), mises], 'OK', fields
    finally:
        odb.close()


def fmt(x):
    return x if isinstance(x, str) else '%.6g' % x


with open(os.path.join(HERE, 'reference.csv')) as f:
    ref = list(csv.DictReader(f))
table = ['panel,edge_support,spacing_mm,thickness_mm,pressure_kPa,'
         'abaqus_deflection_lower_face_mm,abaqus_deflection_mid_plane_mm,abaqus_deflection_upper_face_mm,'
         'abaqus_bending_stress_centre_MPa,abaqus_max_von_mises_MPa,'
         'scantling_deflection_mid_plane_mm,deflection_difference_pct,'
         'scantling_bending_stress_centre_MPa,bending_stress_difference_pct,status']
points = ['case,face,x_mm,y_mm,deflection_mm,S11_MPa,S22_MPa,von_mises_MPa']
ok = 0
for r in ref:
    path, values, state, fields = os.path.join(WORK, r['case']+'.odb'), None, 'NOT RUN', []
    if os.path.isfile(path):
        try:
            values, state, fields = read(path)
        except Exception as e:
            state = 'NOT READABLE: '+str(e).replace(',', ' ').replace('\n', ' ')
    panel, support = r['case'].split('_')
    row = [panel, 'clamped' if support == 'clamped' else 'hinged', r['s_mm'], '%.4f' % float(r['t_mm']), '%.4f' % float(r['p_kPa'])]
    if values:
        ok += 1
        w0, b0 = float(r['w_mid_mm']), float(r['by_center_MPa'])
        row += ['%.6f' % x for x in values]
        row += [r['w_mid_mm'], '%.3f' % (100*(values[1]/w0-1)), r['by_center_MPa'], '%.3f' % (100*(values[3]/b0-1))]
        points += [','.join([r['case']]+[fmt(x) for x in q]) for q in fields]
    else:
        row += ['']*5+[r['w_mid_mm'], '', r['by_center_MPa'], '']
    table.append(','.join(row+[state]))
    print('%-12s %s' % (r['case'], state))
for name, rows in (('ABAQUS_RESULTS.csv', table), ('ABAQUS_FIELDS.csv', points)):
    with open(os.path.join(HERE, name), 'w') as f:
        f.write('\n'.join(rows)+'\n')
# One file to send: both tables and the images, if Abaqus/Viewer drew them.
target, images = os.path.join(HERE, 'ABAQUS_OUTPUT.zip'), os.path.join(HERE, 'ABAQUS_IMAGES')
pngs = sorted(x for x in os.listdir(images) if x.lower().endswith('.png')) if os.path.isdir(images) else []
z = zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED)
for name in ('ABAQUS_RESULTS.csv', 'ABAQUS_FIELDS.csv'):
    z.write(os.path.join(HERE, name), name)
for name in pngs:
    z.write(os.path.join(images, name), 'ABAQUS_IMAGES/'+name)
z.close()
if ok == len(ref):
    shutil.rmtree(WORK, ignore_errors=True)
print('%d of %d jobs OK, %d images. Send this file: %s' % (ok, len(ref), len(pngs), target))
