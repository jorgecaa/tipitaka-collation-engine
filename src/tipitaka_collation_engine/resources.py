"""Keep the computer usable while the collation runs.

One processor core is always left free, the work runs at low priority, and the number
of worker processes is limited by the memory available. None of this changes the XML.
"""
from __future__ import annotations

import os
from pathlib import Path
import shutil

RESERVE_GB = 4.0        # memory left for the rest of the computer
MAIN_GB = 3.0           # main process, estimate
WORKER_GB = 1.8         # a worker is replaced when it passes this
MIN_DISK_GB = 2.0


def _siblings(cpu: int) -> set[int]:
    """Logical processors that share a core with `cpu`."""
    try:
        text = Path(f'/sys/devices/system/cpu/cpu{cpu}/topology/thread_siblings_list').read_text()
    except OSError:
        return {cpu}
    out = {cpu}
    for part in text.strip().split(','):
        first, _, last = part.partition('-')
        if first.isdigit():
            out.update(range(int(first), int(last or first) + 1))
    return out


def _available_gb() -> float | None:
    try:
        for line in Path('/proc/meminfo').read_text().splitlines():
            if line.startswith('MemAvailable:'):
                return int(line.split()[1]) / 1048576
    except OSError:
        pass
    return None


def worker_count(cores: int, available_gb: float | None) -> int:
    if available_gb is None:
        return max(1, cores)
    fit = int((available_gb - RESERVE_GB - MAIN_GB) / WORKER_GB)
    return max(1, min(cores, fit))


def _limit(name: str, count: int) -> int:
    """Keep a lower number set by the user; never allow a higher one."""
    asked = os.environ.get(name, '')
    value = min(int(asked), count) if asked.isdigit() and int(asked) > 0 else count
    os.environ[name] = str(value)
    return value


def apply() -> dict:
    """Apply the limits to this process; the processes it starts inherit them."""
    try:
        allowed = os.sched_getaffinity(0)
    except AttributeError:
        allowed = set(range(os.cpu_count() or 1))
    rest = allowed
    total = os.cpu_count() or 1
    if len(allowed) >= total:           # otherwise the caller already left cores free
        kept = allowed - _siblings(max(allowed))
        if kept:
            rest = kept
    if rest != allowed and hasattr(os, 'sched_setaffinity'):
        os.sched_setaffinity(0, rest)
    try:
        if os.nice(0) < 10:
            os.nice(10 - os.nice(0))
    except (AttributeError, OSError):
        pass
    count = worker_count(len(rest), _available_gb())
    workers = _limit('COLACIONADA_PROCESOS', count)
    _limit('FOUREDITIONS_VERIFY_CORES', count)
    os.environ.setdefault('COLACIONADA_RSS_MAX_MB', str(int(WORKER_GB * 1000)))
    # some engine steps take the number of processors as their number of processes
    os.environ['PYTHON_CPU_COUNT'] = str(count)
    os.cpu_count = lambda: count
    return {'cores': len(rest), 'free_cores': len(allowed) - len(rest), 'workers': workers}


def disk_message(folder: Path) -> str | None:
    folder.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(folder).free / 1e9
    if free < MIN_DISK_GB:
        return (f'only {free:.1f} GB free in {folder}; the collation needs '
                f'at least {MIN_DISK_GB:.0f} GB')
    return None
