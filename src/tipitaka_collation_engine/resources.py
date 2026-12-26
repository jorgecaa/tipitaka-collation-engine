"""Keep the computer usable while the collation runs.

The collation works on three cores, always and only three (Jorge, 2026-12-26), at low priority.
When the memory available is less than they need it is said, and the number stays. None of this
changes the XML.
"""
from __future__ import annotations

import os
from pathlib import Path
import shutil

from foureditions.config.runtime import CORES, keep_to_cores

RESERVE_GB = 4.0        # memory left for the rest of the computer
MAIN_GB = 3.0           # main process, estimate
WORKER_GB = 1.8         # a worker is replaced when it passes this
MIN_DISK_GB = 2.0


def _available_gb() -> float | None:
    try:
        for line in Path('/proc/meminfo').read_text().splitlines():
            if line.startswith('MemAvailable:'):
                return int(line.split()[1]) / 1048576
    except OSError:
        pass
    return None


def memory_short(available_gb: float | None) -> bool:
    """Is the available memory less than three workers, the main process and the rest need?"""
    return available_gb is not None and available_gb < RESERVE_GB + MAIN_GB + CORES * WORKER_GB


def _limit(name: str, count: int) -> int:
    """Keep a lower number set by the user; never allow a higher one."""
    asked = os.environ.get(name, '')
    value = min(int(asked), count) if asked.isdigit() and int(asked) > 0 else count
    os.environ[name] = str(value)
    return value


def apply() -> dict:
    """Apply the limits to this process; the processes it starts inherit them."""
    try:
        before = len(os.sched_getaffinity(0))
    except AttributeError:
        before = os.cpu_count() or 1
    kept = keep_to_cores()
    try:
        if os.nice(0) < 10:
            os.nice(10 - os.nice(0))
    except (AttributeError, OSError):
        pass
    count = CORES
    workers = _limit('COLACIONADA_PROCESOS', count)
    _limit('FOUREDITIONS_VERIFY_CORES', count)
    os.environ.setdefault('COLACIONADA_RSS_MAX_MB', str(int(WORKER_GB * 1000)))
    # some engine steps take the number of processors as their number of processes
    os.environ['PYTHON_CPU_COUNT'] = str(count)
    os.cpu_count = lambda: count
    return {'cores': len(kept), 'free_cores': before - len(kept), 'workers': workers,
            'memory_short': memory_short(_available_gb())}


def disk_message(folder: Path) -> str | None:
    folder.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(folder).free / 1e9
    if free < MIN_DISK_GB:
        return (f'only {free:.1f} GB free in {folder}; the collation needs '
                f'at least {MIN_DISK_GB:.0f} GB')
    return None
