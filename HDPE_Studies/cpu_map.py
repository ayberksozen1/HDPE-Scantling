"""Optional per-worker physical-core placement, called only at pool startup.

plan(n) returns n JSON-friendly targets. A None target leaves placement to the OS.
pin() runs inside a multiprocessing worker, never on a system-wide or parent mask.
Windows x64: SYSTEM_CPU_SET_INFORMATION (group-relative CoreIndex), process/
thread restrictions, optional job masks, then SetThreadGroupAffinity. Linux:
the allowed CPU list and sysfs core sibling lists. Recheck access after spawn.
"""
import ctypes as C
import multiprocessing as mp
import os
from pathlib import Path
import struct
import sys


class _Affinity(C.Structure):
    _fields_ = [('mask', C.c_size_t), ('group', C.c_uint16), ('reserved', C.c_uint16*3)]


def _records(data):
    """Handle Windows' variable-sized, potentially mixed CPU set records."""
    pos = 0
    while pos < len(data):
        size, kind = struct.unpack_from('<II', data, pos)
        if size < 8 or pos + size > len(data):
            raise ValueError('incomplete CPU info')
        if kind == 0:  # CPU_SET_INFORMATION_TYPE.CpuSetInformation
            if size < 20:
                raise ValueError('truncated CPU set')
            sid, group, logical, core, flags = struct.unpack_from('<IHBB3xB', data, pos+8)
            # Ignore parked or real-time processors and CPUs allocated elsewhere.
            if logical < 64 and not flags & 9 and (not flags & 2 or flags & 4):
                yield dict(id=sid, group=group, cpu=logical, core=core)
        pos += size


def _windows():
    if C.sizeof(C.c_void_p) != 8:
        return []
    dll = C.WinDLL('kernel32', use_last_error=True)
    ptr, u32, u16 = C.c_void_p, C.c_uint32, C.c_uint16
    def function(name, result, *args):
        f = getattr(dll, name)
        f.restype, f.argtypes = result, args
        return f
    def check(ok):
        if not ok:
            raise C.WinError(C.get_last_error())
    def ids(name, handle):
        query = function(name, C.c_int, ptr, ptr, u32, ptr)
        n = u32()
        ok = query(handle, None, 0, C.byref(n))
        if not n.value:
            check(ok)
            return set()
        buf = (u32*n.value)()
        check(query(handle, buf, len(buf), C.byref(n)))
        return set(buf[:n.value])
    process = function('GetCurrentProcess', ptr)()
    thread = function('GetCurrentThread', ptr)()
    query = function('GetSystemCpuSetInformation', C.c_int, ptr, u32, ptr, ptr, u32)
    count = u32()
    query(None, 0, C.byref(count), process, 0)
    if not count.value:
        return []
    buffer = C.create_string_buffer(count.value)
    check(query(buffer, len(buffer), C.byref(count), process, 0))
    records = list(_records(buffer.raw[:count.value]))
    if not records:
        return []
    process_ids = ids('GetProcessDefaultCpuSets', process)
    thread_ids = ids('GetThreadSelectedCpuSets', thread)
    n = u16(64)
    groups = (u16*n.value)()
    check(function('GetProcessGroupAffinity', C.c_int, ptr, ptr, ptr)(
        process, C.byref(n), groups))
    allowed = set(groups[:n.value])
    current = _Affinity()
    check(function('GetThreadGroupAffinity', C.c_int, ptr, ptr)(thread, C.byref(current)))
    pmask, smask = C.c_size_t(), C.c_size_t()
    check(function('GetProcessAffinityMask', C.c_int, ptr, ptr, ptr)(
        process, C.byref(pmask), C.byref(smask)))
    # On modern multi-group Windows these masks describe the primary group.
    mask = current.mask & pmask.value
    if not mask or not smask.value:
        return []
    if mask != smask.value:
        allowed.intersection_update([current.group])
    in_job = C.c_int()
    check(function('IsProcessInJob', C.c_int, ptr, ptr, ptr)(
        process, None, C.byref(in_job)))
    job = {}
    if in_job.value:
        affinity = (_Affinity*64)()
        size = u32()
        check(function('QueryInformationJobObject', C.c_int, ptr, C.c_int, ptr, u32, ptr)(
            None, 14, affinity, C.sizeof(affinity), C.byref(size)))  # JobObjectGroupInformationEx
        if size.value % C.sizeof(_Affinity):
            return []
        job = {a.group: a.mask for a in affinity[:size.value//C.sizeof(_Affinity)]}
    return _eligible(records, allowed, current.group, mask, job, process_ids, thread_ids)


def _eligible(records, allowed, primary, mask, job, process_ids, thread_ids):
    result = []
    for r in records:
        g, bit = r['group'], 1 << r['cpu']
        if g not in allowed or (g == primary and not mask & bit):
            continue
        if job and not job.get(g, 0) & bit:
            continue
        if any(s and r['id'] not in s for s in (process_ids, thread_ids)):
            continue
        result.append(r)
    return result


def _linux():
    result = []
    for cpu in sorted(os.sched_getaffinity(0)):
        folder = Path(f'/sys/devices/system/cpu/cpu{cpu}/topology')
        try:
            # Sibling lists identify an SMT core even across multiple sockets.
            core = (folder/'thread_siblings_list').read_text().strip()
            group = int((folder/'physical_package_id').read_text())
        except (OSError, ValueError):
            continue
        if core:
            result.append(dict(group=group, cpu=cpu, core=core))
    return result


def _choose(records, n):
    # Round-robin across processor groups before taking a second logical CPU.
    cores = {}
    for r in sorted(records, key=lambda a: (a['group'], a['cpu'])):
        cores.setdefault(r['group'], {}).setdefault(r['core'], r)
    groups = [list(c.values()) for c in cores.values()]
    ordered = [g[i] for i in range(max(map(len, groups), default=0))
               for g in groups if i < len(g)]
    # Let the OS handle additional workers when distinct cores run out.
    return ordered[:n] + [None] * max(0, n-len(ordered))


def _available():
    try:
        if sys.platform == 'win32':
            return _windows()
        if sys.platform.startswith('linux'):
            return _linux()
    except Exception:
        pass
    return []


def capacity() -> int:
    """Distinct visible physical cores. Zero means unavailable topology."""
    return len({(r['group'], r['core']) for r in _available()})


def plan(n: int):
    """No mutation. A missing API, permission or topology never stops a run."""
    return _choose(_available(), n)


def pin(target) -> str:
    """Set only the calling pool worker's computational thread, when permitted."""
    try:
        if not target or mp.parent_process() is None:
            return 'OS_SCHEDULED'
        cpu = target['cpu']
        if sys.platform == 'win32':
            if target not in _windows():
                return 'OS_FALLBACK_RESTRICTED'
            dll = C.WinDLL('kernel32', use_last_error=True)
            dll.GetCurrentThread.restype = C.c_void_p
            assign = dll.SetThreadGroupAffinity
            assign.argtypes = (C.c_void_p, C.POINTER(_Affinity), C.c_void_p)
            assign.restype = C.c_int
            where = _Affinity(1 << cpu, target['group'])
            if not assign(dll.GetCurrentThread(), C.byref(where), None):
                return f'OS_FALLBACK_WIN_{C.get_last_error()}'
        elif sys.platform.startswith('linux'):
            if target not in _linux() or cpu not in os.sched_getaffinity(0):
                return 'OS_FALLBACK_RESTRICTED'
            os.sched_setaffinity(0, {cpu})
        else:
            return 'OS_SCHEDULED'
        return f"PIN_GROUP_{target['group']}_CORE_{target['core']}_CPU_{cpu}"
    except Exception as exc:
        return 'OS_FALLBACK_'+type(exc).__name__
