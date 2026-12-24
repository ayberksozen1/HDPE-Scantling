"""Optional Chromium integration checks using a temporary copy.
Run from the package root with python tests/browser_regression.py.
This developer test uses Playwright, which the application itself does not require.
"""
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
import tempfile
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]


def pressure_scenarios(page,url):
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto(url)
    el=page.locator
    expect(el('#mode')).to_contain_text('Example solution')
    expect(el('.safety')).to_have_css('color','rgb(178, 18, 32)')
    for unit,scale in [('bar',100),('Pa',.001),('mbar',.1),('psi',6.894757293168361),
                       ('kgf/cm2',98.0665),('MPa',1000),('N/mm2',1000),('kPa',1)]:
        el('#pressure_unit').select_option(unit)
        expect(el('#mode')).to_contain_text('Example solution')
        expect(el('#mode')).to_contain_text(unit.replace('2','²'))
        assert abs(float(el('#pressure_kpa').input_value())*scale-14)<1e-10
        assert page.evaluate('values().pressure_kpa')==14
    el('#editVessel').click()
    el('#editUnit').select_option('bar')
    expect(el('#editPressure')).to_have_value('0.14')
    expect(el('#applyPressure')).to_be_enabled()
    el('#applyPressure').click()
    expect(el('#mode')).to_contain_text('0.14000 bar')
    expect(el('#metrics')).to_contain_text('4.269')
    el('#classTab').click()
    el('[data-kind=pressure_kpa]').click()
    expect(el('#caption')).to_contain_text('0.14000 bar')
    el('#editVessel').click()
    el('#editUnit').select_option('kPa')
    el('[data-source=tl]').click()
    expect(el('#liveLoads')).to_contain_text('11.75')
    el('#tl_navigation').select_option('ln_c')
    el('#tl_depth_m').fill('1.6')
    expect(el('#liveLoads')).to_contain_text('16.00')
    el('#station_ratio').fill('0.7')
    expect(el('#applyPressure')).to_be_disabled()
    el('#useMidship').click()
    expect(el('#liveLoads')).to_contain_text('16.00')
    el('#applyPressure').click()
    expect(el('#caption')).to_contain_text('16.00 kPa')
    el('#editVessel').click()
    el('[data-source=lr]').click()
    expect(el('#liveLoads')).to_contain_text('27.50')
    el('[data-zone=side]').click()
    expect(el('#z_bottom_m')).to_be_visible()
    expect(el('#z_side_m')).to_be_visible()
    expect(el('#draftWarnings')).to_contain_text('PSP')
    expect(el('#liveLoads')).to_contain_text('27.50')
    el('#lr_service').select_option('crew_boat')
    expect(el('#liveLoads')).to_contain_text('24.20')
    el('#z_bottom_m').fill('0.2')
    expect(el('#liveLoads')).to_contain_text('23.10')
    el('#z_bottom_m').fill('0.1')
    el('[data-zone=bottom]').click()
    el('#lr_service').select_option('patrol')
    el('#lr_hull').select_option('ldc')
    el('#lr_navigation').select_option('g3')
    el('#editUnit').select_option('mbar')
    expect(el('#liveLoads')).to_contain_text('250.80')
    el('#coeffDetails summary').click()
    expect(el('#coeffs')).to_contain_text('0.850')
    if os.getenv('HDPE_CAPTURE'):
        page.screenshot(path=os.getenv('HDPE_CAPTURE')+'/pressure.png')
    el('#applyPressure').click()
    expect(el('#caption')).to_contain_text('250.80 mbar')
    el('#editVessel').click()
    el('[data-source=iso]').click()
    el('#iso_duty').select_option('light')
    expect(el('#draftError')).to_contain_text('light-duty')
    el('#iso_category').select_option('C')
    expect(el('#applyPressure')).to_be_enabled()
    el('[data-source=rina]').click()
    el('#rina_navigation').select_option('open')
    expect(el('#draftError')).to_contain_text('acceleration')
    el('#rina_acg_g').fill('1.4')
    expect(el('#applyPressure')).to_be_enabled()
    el('[data-source=bv]').click()
    el('#bv_service').select_option('launch')
    expect(el('#coeffs')).to_contain_text('0.650')
    el('#cancelPressure').click()
    expect(el('#caption')).to_contain_text('250.80 mbar')
    el('#pressure_mode').select_option('manual')
    el('#pressure_kpa').fill('160')
    expect(el('#caption')).to_contain_text('160.00 mbar')
    el('#pressure_unit').select_option('kPa')
    expect(el('#caption')).to_contain_text('16.00 kPa')
    assert not errors,errors


def exercise(page, url, work):
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto(url)
    el = page.locator
    expect(el('#mode')).to_contain_text('Example solution')
    expect(el('#metrics')).to_contain_text('4.269')

    # Edit the main form and a dialog before the debounced preview runs.
    def open_during_preview(field, value, dialog, draft, other):
        page.evaluate("""args => {
            const [field, value, dialog, draft, other] = args;
            const update = (key, v) => {
              const x=document.getElementById(key);
              x.value=v;x.dispatchEvent(new Event('input',{bubbles:true}))
            };
            update(field,value);document.getElementById(dialog).click();update(draft, other)
        }""", [field,value,dialog,draft,other])
        expect(el('#run')).to_be_enabled()

    open_during_preview('pressure_mode','all','editVessel','vessel_m',18)
    el('#cancelPressure').click()
    expect(el('#vtext')).to_contain_text('9 m')
    expect(el('#empirical')).to_contain_text('8.41 kPa')
    open_during_preview('width_mm',401,'editFEM','fem_E_mpa',600)
    el('#cancelSettings').click()
    expect(el('#materialSummary')).to_contain_text('950 MPa')
    expect(el('#materialResult')).to_contain_text('950 MPa')
    el('#classTab').click()
    el('#method').select_option('1')
    el('[data-kind=pressure_kpa]').click()
    el('#method').select_option('2')
    expect(el('#caption')).to_contain_text('ISO')
    el('[data-kind=thickness_mm]').click()
    expect(el('#caption')).to_contain_text('Bureau Veritas')
    el('[data-kind=pressure_kpa]').click()
    expect(el('#caption')).to_contain_text('ISO')

    el('#width_mm').fill('701')
    expect(el('#error')).to_be_visible()
    expect(el('#pdf')).to_be_disabled()
    expect(el('#classResult')).not_to_be_visible()
    el('#width_mm').fill('400')
    expect(el('#classResult')).to_be_visible()
    el('#femTab').click()
    el('#recent').select_option('demo')
    el('#guardAccept').click()
    expect(el('#mode')).to_contain_text('Example solution')
    for family in ['grid','stress','strain','disp']:
        el('[data-v='+family+']').click()
        if family!='grid':
            for key in el('#field option').evaluate_all('(items) => items.map(o=>o.value)'):
                el('#field').select_option(key)
    el('#profile').click()
    for scale in ['1','0','auto']:
        el('[data-scale="'+scale+'"]').click()
        expect(el('[data-scale="'+scale+'"]')).to_have_attribute('aria-pressed','true')
    el('[data-camera=iso]').click()
    el('[data-pane=tab]').click()
    el('#showPane').click()
    el('[data-pane=closed]').click()
    el('#showPane').click()
    expect(el('#metrics')).to_contain_text('4.269')
    el('#saveProject').click()
    el('#projectName').fill('Temporary browser check')
    el('#projectDate').fill('2026-12-15')
    el('#commitProject').click()
    expect(el('#projectDialog')).not_to_be_visible()
    expect(el('#projectTitle')).to_contain_text('Saved')
    el('#newProject').click()
    expect(el('#run')).to_be_enabled()
    el('#openProject').click()
    el('#projectList button').first.click()
    expect(el('#mode')).to_contain_text('Example solution')
    expect(el('#projectTitle')).to_contain_text('2026-12-15')

    # When a saved case disappears, neither its old results nor a valid
    # export button may remain in an ostensibly unsolved workspace.
    pattern='**/api/demo/result'
    page.route(pattern,lambda r:r.fulfill(status=404,json={'error':'File unavailable.'}))
    el('#recent').dispatch_event('change')
    expect(el('#error')).to_contain_text('File unavailable.')
    expect(el('#metrics')).not_to_be_visible()
    expect(el('#metrics')).to_have_text('')
    expect(el('#pdf')).to_be_disabled()
    expect(el('#projectTitle')).not_to_contain_text('Temporary browser check')
    page.unroute(pattern)

    # A misplaced map must not be attributed to the selected pressure.
    data=json.loads((work/'example'/'manual_NL_M3'/'field_maps.json').read_text())
    data['fields']['vm']['unit']='kPa'
    pattern='**/api/demo/*/fields'
    page.route(pattern,lambda r:r.fulfill(json=data))
    el('#recent').select_option('demo')
    expect(el('#error')).to_contain_text('Saved field data')
    expect(el('#metrics')).not_to_be_visible()
    expect(el('#export')).to_be_disabled()
    page.unroute(pattern)
    el('#recent').select_option('demo')
    expect(el('#mode')).to_contain_text('Example solution')
    # A partially typed optional speed has a blank DOM value
    # and badInput = true. It must not be interpreted as an automatic value.
    el('#editVessel').click()
    el('[data-source="iso"]').click()
    el('#iso_speed_kn').press('3')
    el('#iso_speed_kn').press('e')
    assert el('#iso_speed_kn').evaluate('(e)=>e.validity.badInput')
    expect(el('#applyPressure')).to_be_disabled()
    expect(el('#draftError')).to_contain_text('Finish entering')
    el('#iso_speed_kn').fill('14.9996')
    expect(el('#applyPressure')).to_be_enabled()
    expect(el('#coeffs')).to_contain_text('14.9996')
    el('#cancelPressure').click()
    expect(el('#mode')).to_contain_text('Example solution')
    el('#classTab').click()
    el('#thickness_mm').fill('9.9999')
    expect(el('#class_metrics')).to_contain_text('9.9999')
    expect(el('#annotation')).to_contain_text('9.9999')
    expect(el('#rules tr').nth(1)).to_contain_text('-1.00e-4')
    el('#length_mm').fill('1000')
    el('#width_mm').fill('500')
    el('#zone').select_option('side')
    el('#editVessel').click()
    el('[data-source="iso"]').click()
    el('#vessel_m').fill('24')
    el('#speed_kn').fill('30')
    el('#applyPressure').click()
    expect(el('#isoComparison')).to_contain_text('Equal pressures')
    el('#femTab').click()
    el('#editFEM').click()
    el('[data-grid="7"]').click()
    el('#mesh_nx').fill('44')
    el('#studyToggle').check()
    el('#applySettings').click()
    expect(el('#mesh_study')).to_be_checked()
    el('#mesh_study').uncheck()
    expect(el('#meshquick')).to_contain_text('44 × 24 × 4')
    expect(el('#run')).to_be_enabled()
    el('#saveProject').click()
    el('#projectName').fill('Custom mesh')
    el('#commitProject').click()
    expect(el('#saveState')).to_contain_text('Saved')
    el('#classTab').click()
    expect(el('#saveState')).to_contain_text('View changed')
    el('#saveProject').click()
    el('#commitProject').click()
    expect(el('#saveState')).to_contain_text('Saved')
    el('#newProject').click()
    expect(el('#run')).to_be_enabled()
    el('#openProject').click()
    el('#projectList button').filter(has_text='Custom mesh').first.click()
    expect(el('#classResult')).to_be_visible()
    expect(el('#isoComparison')).to_contain_text('Equal pressures')
    el('#femTab').click()
    expect(el('#meshquick')).to_contain_text('44 × 24 × 4')
    assert not errors,errors


def reference_limits(page,url):
    """The stored example: 4.269 mm against a 10 mm guide and 6.37 MPa against both allowables."""
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto(url)
    el=page.locator
    expect(el('#mode')).to_contain_text('Example solution')
    rows=el('#limitCheck .limitRow')
    expect(rows).to_have_count(3)
    expect(rows.nth(0)).to_contain_text('RINA guide')
    expect(rows.nth(0).locator('.limitValue b')).to_have_text('0.43')
    expect(rows.nth(0)).to_contain_text('4.269 / 10.00 mm')
    expect(rows.nth(1)).to_contain_text('6.37 / 13.75 MPa')
    expect(rows.nth(1).locator('.limitValue b')).to_have_text('0.46')
    expect(rows.nth(2)).to_contain_text('6.37 / 9.90 MPa')
    expect(rows.nth(2).locator('.limitValue b')).to_have_text('0.64')
    expect(el('#limitCheck .over')).to_have_count(0)
    expect(el('#limitCheck .limitBar').first).to_have_attribute('role','meter')
    # Editing the panel clears the solution, so the comparison must not stay on screen.
    el('#thickness_mm').fill('7')
    el('#thickness_mm').press('Tab')
    expect(el('#limitCheck')).to_be_hidden()
    assert not errors,errors


def print_figure(page,url,work):
    """A print-size figure is exactly 89 mm wide at 600 dpi and records that resolution."""
    import struct, zlib
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto(url)
    el=page.locator
    expect(el('#mode')).to_contain_text('Example solution')
    expect(el('#figureSize')).to_be_enabled()
    with page.expect_download() as download:
        el('#figureSize').select_option('89')
    assert download.value.suggested_filename=='HDPE_Scantling_manual_NL_M3_w_89mm_600dpi.png'
    target=work/'figure.png'
    download.value.save_as(target)
    data=target.read_bytes()
    assert data[:8]==b'\x89PNG\r\n\x1a\n' and data[12:16]==b'IHDR'
    width,height=struct.unpack('>II',data[16:24])
    assert width==round(89/25.4*600)==2102 and 600<height<width,(width,height)
    assert data[37:41]==b'pHYs'
    x,y,unit=struct.unpack('>IIB',data[41:50])
    assert (x,y,unit)==(23622,23622,1)
    assert zlib.crc32(data[37:50])&0xffffffff==struct.unpack('>I',data[50:54])[0]
    expect(el('#figureSize')).to_have_value('')            # the menu returns to its label
    assert not errors,errors


def edge_faces(page,url):
    """Edge faces follow the map for fields with one value per plan position and stay neutral otherwise."""
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto(url)
    el=page.locator
    expect(el('#mode')).to_contain_text('Example solution')
    neutral="""(()=>{const c=document.getElementById('canvas'),d=c.getContext('2d').getImageData(0,0,c.width,c.height).data;
      let n=0;for(let i=0;i<d.length;i+=4)if(d[i]===148&&d[i+1]===154&&d[i+2]===160)n++;return n})()"""
    el('#overlay').uncheck()                                 # mesh lines would blend with the face colour
    page.wait_for_timeout(300)
    assert page.evaluate(neutral)==0                         # deflection: coloured edges
    el('#families [data-v=stress]').click()
    el('#field').select_option('vm')
    page.wait_for_timeout(300)
    assert page.evaluate(neutral)==0                         # through-thickness maximum: coloured edges
    el('#field').select_option('syy')
    page.wait_for_timeout(300)
    assert page.evaluate(neutral)>50                         # one face only: neutral edges
    assert not errors,errors


def verification_and_cases(page,url):
    """The verification window shows the stored record. A study case fills the inputs without solving."""
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto(url)
    el=page.locator
    expect(el('#mode')).to_contain_text('Example solution')
    el('#verifyOpen').click()
    expect(el('#verifySummary strong')).to_have_text('35 of 35 criteria met')
    expect(el('#verifyBody .vgroup')).to_have_count(6)
    expect(el('#verifyBody td.within')).to_have_count(35)
    expect(el('#verifyBody td.outside')).to_have_count(0)
    expect(el('.levyFigure circle')).to_have_count(11)          # ten load levels and one legend mark
    expect(el('#verifySource button[data-record=local]')).to_be_disabled()
    expect(el('#verifyRun')).to_be_enabled()
    with page.expect_download() as saved:
        el('#verifyCsv').click()
    text=Path(saved.value.path()).read_text(encoding='utf-8-sig')
    assert len(text.strip().splitlines())==1+23+10+12, len(text.splitlines())
    assert 'Levy and Greenman (1942), NACA TN-853, Table 6' in text
    el('#closeVerify').click()
    el('#openCases').click()
    expect(el('#caseRows tr')).to_have_count(12)
    page.get_by_label('Load P3 · RINA pressure on RINA plate · simply supported').click()
    expect(el('#toast')).to_contain_text('Study case loaded')
    expect(el('#width_mm')).to_have_value('600')
    expect(el('#pressure_kpa')).to_have_value('14')
    expect(el('#level')).to_have_value('4')
    expect(el('#model')).to_have_value('NL')
    assert abs(float(el('#thickness_mm').input_value())-12.363855899425673)<1e-12
    expect(el('#mode')).to_contain_text('Mesh preview')
    expect(el('#caseCheck')).to_be_hidden()                     # nothing is compared before a solve
    expect(el('#materialSummary')).to_contain_text('simply supported')
    assert not errors,errors


def main():
    with tempfile.TemporaryDirectory() as dst:
        work=Path(dst)
        for folder in ('web','fe','inputs','example','reference'):
            shutil.copytree(ROOT/folder,work/folder,ignore=shutil.ignore_patterns('__pycache__'))
        for path in ROOT.glob('*.py'):
            shutil.copy2(path,work/path.name)
        server=subprocess.Popen([sys.executable,'-B','-u','studio.py','--no-browser'],
            cwd=work,stdout=subprocess.PIPE,text=True,encoding='utf-8',
            env={**os.environ,'PYTHONUTF8':'1'})
        try:
            url=next(s.strip() for s in server.stdout if s.startswith('http://127.0.0.1:'))
            with sync_playwright() as pw:
                browser=pw.chromium.launch(executable_path=os.getenv('HDPE_CHROMIUM') or None)
                try:
                    page=browser.new_page(viewport={'width':1366,'height':850})
                    page.set_default_timeout(10000)
                    pressure_scenarios(page,url)
                    page.close()
                    page=browser.new_page(viewport={'width':1366,'height':850})
                    page.set_default_timeout(10000)
                    exercise(page,url,work)
                    page.close()
                    page=browser.new_page(viewport={'width':1366,'height':850})
                    page.set_default_timeout(10000)
                    reference_limits(page,url)
                    page.close()
                    page=browser.new_page(viewport={'width':1366,'height':850})
                    page.set_default_timeout(15000)
                    print_figure(page,url,work)
                    page.close()
                    page=browser.new_page(viewport={'width':1366,'height':850})
                    page.set_default_timeout(10000)
                    edge_faces(page,url)
                    page.close()
                    page=browser.new_page(viewport={'width':1366,'height':850})
                    page.set_default_timeout(10000)
                    verification_and_cases(page,url)
                finally:
                    browser.close()
        finally:
            server.terminate()
            server.wait(timeout=10)
    print('Browser regression checks passed.')


if __name__=='__main__':
    main()
