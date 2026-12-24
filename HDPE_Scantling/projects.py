"""HDPE Scantling local projects.

Project identifiers are independent of display names and project dates.
Local run links point to completed files already owned by this application. A
portable project contains inputs and view settings, never executable solver data.
"""
from contextlib import contextmanager
from datetime import date, datetime, timezone
import errno
import json
import math
import os
from pathlib import Path
import re
import secrets
import tempfile
import threading
import time
import zipfile
import zlib

if __package__:
    from . import custom_run
else:
    import custom_run

ROOT = custom_run.ROOT
SCHEMA = 'hdpe-scantling.project.v1'
_LEGACY_SCHEMA = 'karina.project.v1'
# Early project files used fixed FEM constants. Keep them independent of the presets.
_V4_MATERIAL = dict(fem_E_mpa=950., fem_nu=.45, fem_qlv_scale=1., fem_yield_mpa=22.)
_V4_ADDITIONS = dict(_V4_MATERIAL, mesh_nx=36, mesh_ny=24, mesh_nz=4)
# Projects and archives without a panel temperature or an edge support were
# solved at the published condition: 23 C, clamped edges.
_CONDITION_DEFAULTS = dict(fem_temp_c=23., fem_support='clamped')
_V4_MATERIAL = dict(_V4_MATERIAL, **_CONDITION_DEFAULTS)
# Preserve the historical inputs when reading projects and completed runs.
_V61_ADDITIONS = dict(pressure_unit='kPa', tl_depth_m=None, tl_navigation='un',
                      tl_service='workboat', lr_service='workboat',
                      lr_navigation='g4', lr_hull='hsc', rina_navigation='moderate',
                      rina_service='workboat', rina_notation='nav30', rina_category='C',
                      bv_service='general')
_ID = re.compile(r'[0-9a-f]{24}')
_RUN = re.compile(r'(?:demo|[0-9]{8}_[0-9]{6}_[0-9a-f]{8})')
_SUFFIX = '.hdpe.json'
_LEGACY_SUFFIX = '.karina.json'
_LOCK = threading.Lock()
_LIMIT = 65536
_METADATA = ('id', 'revision', 'updated', 'project_date', 'name', 'notes', 'workspace', 'run')


def project_date(payload):
    """Return a strictly formatted calendar date, separate from the UTC save time."""
    if 'project_date' not in payload:
        return date.today().isoformat()
    value = payload['project_date']
    if isinstance(value, str) and re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', value):
        try:
            return date.fromisoformat(value).isoformat()
        except ValueError:
            pass
    raise ValueError('Enter a valid project date in YYYY-MM-DD format.')


def _text(x, field, limit, multiline=False):
    if not isinstance(x, str) or len(x) > limit:
        raise ValueError(f'Use at most {limit} characters for {field}.')
    whitespace = '\n\t\r' if multiline else ''
    if any((ord(c) < 32 and c not in whitespace) or 0xD800 <= ord(c) <= 0xDFFF for c in x):
        raise ValueError(f'Invalid characters in {field}.')
    return x


def _scalar(value, field, limit=256):
    if isinstance(value, str):
        return _text(value, field, limit)
    if value is None or type(value) is bool:
        return value
    try:
        if type(value) in (int, float) and math.isfinite(value):
            return value
    except OverflowError:
        pass
    raise ValueError(f'Use a finite number, short text or a switch for {field}.')


def _numeric_fields(raw, *, for_comparison=False):
    """Make saved numbers agree with the values restored by HTML numeric fields."""
    data = dict(raw)
    for key, value in raw.items():
        if key == 'mesh_study' or isinstance(custom_run.DEFAULTS.get(key), str):
            continue
        if value is None or value == '':
            if for_comparison:
                data[key] = None
            continue
        if isinstance(value, str):
            if key == 'vessel_m':
                custom_run.check_scope(raw)
            try:
                value = float(value)
                if not math.isfinite(value):
                    raise ValueError
            except ValueError:
                raise ValueError(f'Enter a finite number for {key}.') from None
        if key in ('level', 'mesh_nx', 'mesh_ny', 'mesh_nz'):
            if int(value) != value:
                raise ValueError(f'Enter a whole number for {key}.')
            value = int(value)
        data[key] = value
    return data


def _settings(payload):
    """Filter input data and keep raw optional fields, including automatic values."""
    if not isinstance(payload, dict) or payload.get('schema', SCHEMA) not in (SCHEMA, _LEGACY_SCHEMA):
        raise ValueError('Unsupported HDPE Scantling project version.')
    name = _text(payload.get('name'), 'project name', 96).strip()
    if not name:
        raise ValueError('Enter a project name.')
    notes = _text(payload.get('notes', ''), 'notes', 1500, multiline=True)
    workspace = payload.get('workspace')
    if workspace not in ('fem', 'rules'):
        raise ValueError('Choose the FEM or Class Rules view.')
    raw = payload.get('a')
    if isinstance(raw, dict):
        # Older exports can omit the three automatic overrides entirely.
        optional = {k: None for k, v in custom_run.DEFAULTS.items() if v is None}
        optional.update(_V61_ADDITIONS)
        optional.update(_CONDITION_DEFAULTS)
        if payload.get('schema') == _LEGACY_SCHEMA:
            optional.update(_V4_ADDITIONS)
        raw = {**optional, **raw}
    if not isinstance(raw, dict) or raw.keys() != custom_run.DEFAULTS.keys():
        raise ValueError('HDPE Scantling requires complete panel, vessel and solver inputs.')
    a = {key: _scalar(raw[key], key, 48) for key in custom_run.DEFAULTS}
    if a['model'] not in ('LIN', 'NL', 'QLV', 'both'):
        raise ValueError('Unknown response model.')
    if type(a['mesh_study']) is not bool or any(
            type(v) is bool for k, v in a.items() if k != 'mesh_study'):
        raise ValueError('Check the input parameters and the mesh-study switch.')
    a = _numeric_fields(a)
    if type(a['level']) is not int or a['level'] not in (1, 2, 3, 4, 7):
        raise ValueError('Unknown mesh density.')
    view = payload.get('view', {})
    if not isinstance(view, dict) or len(view) > 25:
        raise ValueError('Use at most 25 view settings.')
    for key in view:
        if (not isinstance(key, str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,47}', key)
                or key in ('constructor', 'prototype')):
            raise ValueError('Invalid view setting name.')
    view = {key: _scalar(value, key) for key, value in view.items()}
    return dict(schema=SCHEMA, id='', revision=0, updated='', name=name, notes=notes,
                project_date=project_date(payload), workspace=workspace, a=a, view=view, run='')


def _preview(record):
    # Both views use the same 6–24 m hull scope and solver input checks.
    return custom_run.check(record['a'])


def validate(payload):
    """Check a portable project without creating files or following local links."""
    if not isinstance(payload, dict) or payload.get('schema') not in (SCHEMA, _LEGACY_SCHEMA):
        raise ValueError('Choose an HDPE Scantling project file with a supported schema.')
    record = _settings(payload)
    _preview(record)
    return record


def _plain(path):
    # Reject redirected paths including Windows directory junctions.
    if path.is_symlink() or getattr(path, 'is_junction', lambda: False)():
        raise ValueError('Use a regular local HDPE Scantling file or directory.')
    return path


def _read(path, limit=_LIMIT):
    if not _plain(path).is_file() or path.stat().st_size > limit:
        raise ValueError('File missing or too large.')
    try:
        value = json.loads(path.read_text(encoding='utf-8-sig'))
        # Reject NaN and Infinity, which the browser cannot parse.
        json.dumps(value, allow_nan=False)
    except (RecursionError, UnicodeError, ValueError) as exc:
        raise ValueError('Unreadable data file.') from exc
    if not isinstance(value, dict):
        raise ValueError('Expected a data object.')
    return value


def _archived(path, archive, key):
    """Check the on-disk map against the completed export without extracting it."""
    info = archive.getinfo(key)
    if not _plain(path).is_file() or info.file_size == 0 or path.stat().st_size != info.file_size:
        return False
    checksum = 0
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            checksum = zlib.crc32(chunk, checksum)
    return checksum == info.CRC


def _same_values(saved, current):
    """Allow last-digit differences between platforms, never changed engineering values."""
    if type(current) in (float, int):
        return type(saved) in (float, int) and math.isclose(saved, current, rel_tol=1.e-12)
    return saved == current


def _same_rows(saved, current, keys):
    return (isinstance(saved, list) and len(saved) == len(current)
            and all(isinstance(old, dict) and all(k in old and _same_values(old[k], new[k]) for k in keys)
                    for old, new in zip(saved, current)))


def _current_names(rows):
    """Earlier 6.x archives label the same IRS estimate as IRS / BKI."""
    if not isinstance(rows, list):
        return rows
    return [dict(row, name='IRS') if isinstance(row, dict) and row.get('name') == 'IRS / BKI' else row
            for row in rows]


def _matches(run, a, preview, *, directory=None, selection=None, selected_map_only=False):
    base = directory if directory is not None else (
        ROOT / 'example' if run == 'demo' else _plain(ROOT / 'panel_runs') / run)
    _plain(base)
    if _read(base / 'status.json').get('status') != 'done':
        return False
    raw = _read(base / 'input.json')
    # Only truly old preset runs may omit material and custom-grid records.
    legacy = raw.keys().isdisjoint(_V4_ADDITIONS) and raw.get('level') in (1, 2, 3, 4)
    # The CLI accepts partial JSON inputs. Expand omitted values exactly as
    # the solver did, then check the recorded geometry and material as well.
    normalized = {**custom_run.DEFAULTS, **(_V4_ADDITIONS if legacy else {}), **raw}
    # A project can display a different pressure unit after solving. Compare
    # all physical inputs, including the canonical manual pressure in kPa.
    compare = dict(a, pressure_unit=normalized['pressure_unit'])
    if _numeric_fields(normalized, for_comparison=True) != _numeric_fields(compare, for_comparison=True):
        return False
    result = _read(base / 'result.json', 2 * 1024 * 1024)
    calc = result.get('calculation')
    if not isinstance(calc, dict) or not isinstance(result.get('sets'), list):
        return False
    legacy = legacy and 'material' not in calc
    # Historical FEM archives predate the new pressure controls. Restore only
    # their defaults, and only when neither file contains the new settings.
    archived = calc.get('inputs')
    if not isinstance(archived, dict):
        return False
    if raw.keys().isdisjoint(_V61_ADDITIONS) and archived.keys().isdisjoint(_V61_ADDITIONS):
        archived = {**_V61_ADDITIONS, **archived}
    material = calc.get('material', _V4_MATERIAL if legacy else None)
    if isinstance(material, dict):
        material = {**_CONDITION_DEFAULTS, **material}
    if (material != preview['material'] or
            _numeric_fields(archived, for_comparison=True) !=
            _numeric_fields(dict(preview['inputs'], pressure_unit=normalized['pressure_unit']),
                            for_comparison=True) or
            not _same_rows(calc['loads'], preview['loads'], ('id','label','pressure_kpa')) or
            calc['settings'] != {k: a[k] for k in ('level', 'mesh_study', 'model')}):
        return False
    # The screen recalculates class results. The FEM PDF and ZIP use the
    # archived values. Do not mix two different sizing methods after an upgrade.
    for key in ('rules', 'iso_cross'):
        if not _same_rows(_current_names(calc.get(key, [])), preview.get(key, []),
                          ('name', 'governing', 'pressure_kpa', 'thickness_mm', 'margin_mm',
                           'deflection_mm', 'limit_mm', 'allowable_mpa')):
            return False
    levels = (2, 3, 4) if a['mesh_study'] else (a['level'],)
    models = ('NL', 'QLV') if a['model'] == 'both' else (a['model'],)
    expected = {f"{load['id']}_{model}_M{level}" for load in preview['loads']
                for level in levels for model in models}
    if len(result['sets']) != len(expected) or {s['id'] for s in result['sets']} != expected:
        return False
    if selection is not None and selection not in expected:
        return False
    loads = {q['id']: q for q in preview['loads']}
    grids = {grid['level']: grid for grid in preview['meshes']}
    dims = preview['inputs']
    for row in result['sets']:
        load = loads[row['load_id']]
        if (row['id'] != f"{row['load_id']}_{row['model']}_M{row['mesh']}" or
                not _same_values(row['p_kPa'], load['pressure_kpa']) or row['load_label'] != load['label'] or
                row['length_mm'] != dims['length_mm'] or
                row['spacing_mm'] != dims['width_mm'] or row['t_mm'] != dims['thickness_mm']):
            return False
        # Older releases could accept zero response or a force imbalance larger
        # than a small applied load. Apply the same checks as engine.compute.
        force = dims['length_mm'] * dims['width_mm'] * load['pressure_kpa'] * .001
        if (not _same_values(row['force_N'], force) or not row['w_mid_mm'] > 0
                or not 0 <= row['max_imbalance_N'] <= min(.01, .01 * force)
                or not 0 <= row['max_residual_N'] <= min(1.01e-4, .01 * force)):
            return False
        if not legacy and any(row.get(key, _CONDITION_DEFAULTS.get(key)) != value
                             for key, value in preview['material'].items()):
            return False
        if not legacy and any(row[k] != grids[row['mesh']][k] for k in ('nx_full','ny_full','nz_full')):
            return False
    with zipfile.ZipFile(_plain(base / 'PANEL_RESULTS.zip')) as archive:
        for name in ('input.json', 'result.json'):
            if not _archived(base / name, archive, name):
                return False
        for label in ((selection,) if selected_map_only else expected):
            path = _plain(base / label) / 'field_maps.json'
            if not _archived(path, archive, label + '/field_maps.json'):
                return False
    return True


def verified_result(directory, selection=None, *, selected_map_only=False):
    """Check all saved parameters, result labels and field files before reuse."""
    try:
        raw = _read(directory / 'input.json')
        preview = custom_run.check(raw)
        current = {**custom_run.DEFAULTS, **raw}
        if _matches(directory.name, current, preview, directory=directory, selection=selection,
                    selected_map_only=selected_map_only):
            return
    except (OSError, ArithmeticError, ValueError, TypeError, KeyError, zipfile.BadZipFile):
        pass
    raise ValueError('Saved FEM results are missing, incomplete or inconsistent. Run the analysis again.')


def _link(record, run):
    preview = _preview(record)
    if run in (None, ''):
        return
    if not isinstance(run, str) or not _RUN.fullmatch(run):
        raise ValueError('Invalid local analysis identifier.')
    try:
        if _matches(run, record['a'], preview):
            record['run'] = run
            return
    except (OSError, ArithmeticError, ValueError, TypeError, KeyError, zipfile.BadZipFile):
        pass
    record['run'] = ''
    record['warning'] = ('Saved results are missing, incomplete or no longer match the project. '
                         'The inputs are intact. Run FEM again to regenerate the results.')


def _path(identifier, suffix=_SUFFIX):
    if not isinstance(identifier, str) or not _ID.fullmatch(identifier):
        raise ValueError('Invalid project identifier.')
    return _plain(ROOT / 'projects') / (identifier + suffix)


def _stored(identifier):
    try:
        path = _plain(_path(identifier))
        modern = path.exists()
        obj = _read(path if modern else _path(identifier, _LEGACY_SUFFIX))
        schema = SCHEMA if modern else _LEGACY_SCHEMA
        if (obj.get('schema') != schema or obj.get('id') != identifier or
                type(obj.get('revision')) is not int or obj['revision'] < 1 or
                not isinstance(obj.get('updated'), str) or not isinstance(obj.get('run'), str)
                or (obj['run'] and not _RUN.fullmatch(obj['run']))):
            raise ValueError('Invalid project metadata.')
        updated = datetime.fromisoformat(obj['updated'].replace('Z', '+00:00'))
        # Never move an undated local v4 project to today's date on each open.
        obj.setdefault('project_date', updated.date().isoformat())
        record = _settings(obj)
        record.update(id=identifier, revision=obj['revision'], updated=obj['updated'], run=obj['run'])
        return record
    except (OSError, ValueError) as exc:
        raise ValueError('This project is missing or unreadable. Check the projects folder.') from exc


def open_project(identifier):
    """Open the current revision, checking any previous FEM solution on demand."""
    record = _stored(identifier)
    _link(record, record['run'])
    return record


def list_projects():
    """List local metadata only. Corrupt records cannot hide other projects."""
    directory = _plain(ROOT / 'projects')
    items = []
    try:
        # A saved upgrade takes precedence, leaving the original v4 file intact.
        ids = {p.name[:-len(suffix)] for suffix in (_SUFFIX, _LEGACY_SUFFIX)
               for p in directory.glob('*' + suffix)}
        for identifier in ids:
            try:
                record = _stored(identifier)
            except ValueError:
                continue
            items.append({key: record[key] for key in _METADATA})
    except OSError as exc:
        raise ValueError('Cannot read the local projects folder.') from exc
    return sorted(items, key=lambda x: (x['updated'], x['id']), reverse=True)


@contextmanager
def file_lock(path, *, wait=True):
    """Lock a local file until close. A crashed process releases the lock too."""
    with _plain(path).open('a+b') as handle:
        try:
            if os.name == 'nt':
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK if wait else msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        except OSError as exc:
            if wait or exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                raise
            yield None
            return
        yield handle


def _write(path, record):
    data = json.dumps(record, ensure_ascii=False, allow_nan=False, indent=2).encode('utf-8')
    if len(data) > _LIMIT:
        raise ValueError('Reduce the length of project notes or display settings.')
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, suffix='.tmp') as out:
            temp = Path(out.name)
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        for attempt in range(10):
            try:
                os.replace(temp, path)
                return
            except OSError as exc:
                # Windows can surface a sharing/lock violation as OSError
                # instead of PermissionError while another tab opens the file.
                transient = isinstance(exc, PermissionError) or getattr(exc, 'winerror', None) in (32, 33)
                if attempt == 9 or not transient:
                    raise
                time.sleep(.025 * (attempt + 1))
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def save(payload):
    """Create a new project or explicitly update the revision the user opened."""
    record = _settings(payload)
    _link(record, payload.get('run', ''))
    identifier = payload.get('id', '')
    revision = payload.get('revision', 0)
    if type(revision) is not int or revision < 0:
        raise ValueError('Invalid project revision.')
    if identifier is not None and (not isinstance(identifier, str) or
                                   (identifier and not _ID.fullmatch(identifier))):
        raise ValueError('Invalid project identifier.')
    if bool(identifier) != bool(revision):
        raise ValueError('Supply the project ID and its saved revision together.')
    try:
        directory = _plain(ROOT / 'projects')
        directory.mkdir(exist_ok=True)
        with _LOCK, file_lock(directory / '.hdpe.lock'):
            if identifier:
                if _stored(identifier)['revision'] != revision:
                    raise ValueError('A newer revision exists. Reopen this project or save a copy.')
            else:
                identifier = secrets.token_hex(12)
                if any(_plain(_path(identifier, s)).exists() for s in (_SUFFIX, _LEGACY_SUFFIX)):
                    raise ValueError('Project identifier collision. Save a new copy.')
            record.update(id=identifier, revision=revision + 1,
                          updated=datetime.now(timezone.utc).isoformat(timespec='microseconds'))
            _write(_path(identifier), {k: v for k, v in record.items() if k != 'warning'})
    except OSError as exc:
        raise ValueError('Could not write the project. Check disk space and folder permissions.') from exc
    return record
