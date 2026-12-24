"""Cases of the accompanying study that the application can load and solve again."""
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'reference' / 'study_cases.json'
EXPECTED = ('w_mid_mm', 'max_abs_bx_MPa', 'max_abs_by_MPa', 'max_von_mises_MPa')


def listing():
    """Validated cases with complete application inputs."""
    from custom_run import DEFAULTS, check
    doc = json.loads(SOURCE.read_text(encoding='utf-8'))
    cases = []
    for case in doc['cases']:
        inputs = {**DEFAULTS, **case['inputs']}
        preview = check(dict(inputs))
        load, = preview['loads']
        if load['id'] != 'manual' or not math.isclose(load['pressure_kpa'], case['inputs']['pressure_kpa'], rel_tol=1e-12):
            raise ValueError('A study case does not use its manual pressure.')
        expected = {key: float(case['expected'][key]) for key in EXPECTED}
        if not all(math.isfinite(v) and v > 0 for v in expected.values()):
            raise ValueError('A study case has no usable reference result.')
        cases.append(dict(id=str(case['id']), label=str(case['label']), matrix_id=str(case['matrix_id']),
                          inputs=inputs, expected=expected))
    if len({c['id'] for c in cases}) != len(cases):
        raise ValueError('Study case names repeat.')
    return dict(title=str(doc['title']), note=str(doc['note']), source=str(doc['source']),
                tolerance_pct=float(doc['tolerance_pct']), cases=cases)
