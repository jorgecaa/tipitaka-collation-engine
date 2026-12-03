#!/usr/bin/env python3
"""bateria — the test suite in parallel batches, without new dependencies.

**Why it exists** (step 4 of `PLAN-bateria.md`). The whole suite takes a good eight minutes
and the durations report says why: a few tests collate large
units and cannot be shortened —they are the ones watching the apparatus—. What can be done is
**spread them over processes**: the machine has 4 cores and the suite is independent
test by test.

`pytest-xdist` would do this with a flag, and **it is not used**: the project does not add
dependencies —it vendors the only one it has— and this is solved here with what there is.

Two lanes:

- `python3 bateria.py --rapida` — everything not carrying the `lento` mark, for the work
  loop. A minute and a half.
- `python3 bateria.py` — the whole suite, in four batches. What comes before committing.

The weights below come from the durations report (`--durations=30`) of 2026-10-06 and
serve to distribute: if a file changes a lot, they are refreshed from there. Distributing by
number of tests would give terrible batches —`test_verdad` has 25 tests and 150 seconds;
`test_siglas` has 12 and none—.
"""
from __future__ import annotations
from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import argparse
import os
import re
import subprocess
import sys
import threading
import time

ROOT = workspace_root()

#: Seconds measured per file (durations report). Only for distributing.
PESOS = {
    'test_collate.py': 165, 'test_verdad.py': 150, 'test_tex.py': 50,
    'test_se.py': 45, 'test_revision.py': 34, 'test_colmena.py': 27,
    'test_alignment.py': 26, 'test_bjt.py': 26, 'test_vri.py': 20,
    'test_pts.py': 5, 'test_idf.py': 12, 'test_indice.py': 8,
    'test_pali_norm.py': 4, 'test_peyyala.py': 3, 'test_senala.py': 3,
    'test_expansion.py': 12, 'test_gaia.py': 8, 'test_testimonio.py': 6,
    'test_siglas.py': 2, 'test_ref.py': 2, 'test_corrupcion.py': 3,
    'test_cython.py': 25,
}
_DEFAULT_WEIGHT = 5


def files() -> list:
    from pathlib import Path
    root = Path(ROOT)
    return sorted(str(p.relative_to(root))
                  for folder in ('tests', project_path('errata'))
                  for p in (root / folder).rglob('test_*.py'))


def distribute(cuantas: int) -> list:
    """Balanced batches: the heaviest file first, to the emptiest batch."""
    pesos = sorted(((PESOS.get(os.path.basename(f), _DEFAULT_WEIGHT), f) for f in files()),
                   reverse=True)
    batches = [[] for _ in range(cuantas)]
    load = [0] * cuantas
    for weight, fichero in pesos:
        i = load.index(min(load))
        batches[i].append(fichero)
        load[i] += weight
    return [t for t in batches if t]


def run(tanda: list, numero: int, target: str, rapida: bool) -> tuple:
    order = [sys.executable, '-m', 'pytest', '-q'] + (['-m', 'not lento'] if rapida
                                                      else []) + tanda
    log = os.path.join(target, f'tanda-{numero}.log')
    t0 = time.monotonic()
    with open(log, 'w') as fh:
        r = subprocess.run(order, cwd=ROOT, stdout=fh, stderr=subprocess.STDOUT,
                           env={**os.environ,
                                'TMPDIR': project_path('.tmp-sub', 'tmp')})
    seconds = time.monotonic() - t0
    summary = ''
    with open(log) as fh:
        for line in fh:
            if re.search(r'\d+ (passed|failed|error)', line):
                summary = line.strip()
    return r.returncode == 0, seconds, summary, log, len(tanda)


def main(argv: list) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--rapida', action='store_true',
                    help='solo lo que no lleva la marca «lento»')
    ap.add_argument('--procesos', type=int, default=min(4, os.cpu_count() or 1),
                    help='cuántas tandas a la vez (por omisión, los núcleos, tope 4)')
    args = ap.parse_args(argv)

    target = project_path('.tmp-sub', 'bateria')
    os.makedirs(project_path('.tmp-sub', 'tmp'), exist_ok=True)
    os.makedirs(target, exist_ok=True)

    batches = [files()] if args.rapida else distribute(args.procesos)
    print(f'{len(files())} ficheros en {len(batches)} tanda(s)'
          + (' — lane rápida' if args.rapida else ''), flush=True)

    # One thread per batch; each only waits for its subprocess, so the GIL does not matter
    # and the distribution can be read at a glance.
    results: list = [None] * len(batches)

    def launch(i: int, tanda: list) -> None:
        results[i] = run(tanda, i, target, args.rapida)

    threads = [threading.Thread(target=launch, args=(i, t))
             for i, t in enumerate(batches)]
    for h in threads:
        h.start()
    for h in threads:
        h.join()
    for i, (ok, seconds, summary, log, n) in enumerate(results):
        print(f'{"OK   " if ok else "FALLA"} tanda {i}: {seconds:6.1f}s · '
              f'{n} ficheros · {summary or "(sin resumen)"}')
        print(f'        {log}')
    return 1 if any(not r[0] for r in results) else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
