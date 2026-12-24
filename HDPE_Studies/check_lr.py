"""Small LR 2026 pilot at M4. This does not replace Run all or its verification."""
from pathlib import Path
import math
import execution as ex
import study
import reporting


def main():
    root = Path(__file__).resolve().parent
    work = root / 'work' / 'lr_pilot'
    work.mkdir(parents=True, exist_ok=True)
    plan = study.Plan(study.cases(), 'matrix')
    ids = ('20-09D400-LB', '20-09B400-LB')
    cases = {r['case_id']:r for r in plan.main if r['case_id'] in ids}
    jobs, rows = {}, []
    for case in ids:
        r = cases[case]
        if r['LR_edition'] != '2026-07' or r['p_kPa'] != r['LR_PBP_kPa']:
            raise ValueError('Check the LR edition and pressure mapping.')
        for model in study.MODELS:
            for load, pressure in [('paired_plating', r['p_kPa']),
                                   ('local_diagnostic', r['LR_local_factored_kPa'])]:
                if load == 'local_diagnostic' and r['zone'] == 'bottom':
                    continue
                job = study.spec(dict(r,p_kPa=pressure),model,4)
                uid = study.key(job)
                jobs[uid] = job
                rows.append(dict(case_id=case,zone=r['zone'],model=model,mesh='M4',load=load,
                                 t_mm=r['t_mm'],p_kPa=pressure,job_id=uid))
    cache = work / 'cache'
    if not ex.run_jobs(cache, jobs, 2, work / 'parallel.json', pin=False):
        raise RuntimeError('LR pilot did not complete.')
    for row in rows:
        result = ex.load(cache, jobs[row['job_id']])
        if not result or not math.isfinite(result['w_mid_mm']) or result['w_mid_mm'] <= 0:
            raise RuntimeError('Check pilot cache for '+row['job_id'])
        for key in ('w_mid_mm','max_abs_bx_MPa','max_abs_by_MPa','max_von_mises_MPa'):
            row[key] = result[key]
        print(row['case_id'],row['load'],row['model'],row['p_kPa'],row['w_mid_mm'])
    reporting.csvwrite(work / 'lr_pilot.csv', rows)
    print('Local diagnostic loads are excluded from the matrix. Output:',work / 'lr_pilot.csv')


if __name__ == '__main__':
    main()
