#!/usr/bin/env python3
"""respaldo — so that an answer of Jorge's cannot be lost.

    python3 respaldo.py --estado                       # what there is: journal and copies
    python3 respaldo.py --reconstruye revision-pts/decisiones.json --hasta 2026-10-22T13:00 -o d.json

Why it exists (Jorge, 2026-10-22: "make sure this never happens
again"). On 2026-10-21 Jorge reviewed from 08:06 to 18:19 in a second instance of the
tool (port 8202); at 18:20 the server on 8200 rewrote
`decisiones.json` and `hojas.json` from its memory and the day's work was lost
entirely, with no copy anywhere. The lock and the signature of `revisa_pts.py`
(phase 1 of `PLAN-revision-web.md`) already prevent that clash between instances; this
covers the rest: any other program that overwrites the files.

Two defences, and both are written BEFORE the file changes place:

- **The journal** (`revision-pts/diario/YYYY-MM.jsonl`, versioned): one line for
  each answer, sheet or layer correction that changes —which file, which key,
  what there was and what is left, when and which process—, flushed to disk. It only grows.
  With it the state at any moment is rebuilt (`reconstruye`), and it is known what was
  replaced by what: what on the 21st was left nowhere.
- **The copies** (`respaldo/YYYY-MM-DD/HH-MM-SS-path`, ignored by git): the
  whole file as it was, once per hour in which it changes. All those of the last 48 hours are kept and, before that, the
  first of each day.

None of this touches Jorge's files: it reads them to copy them and to know what
changed. Rebuilding writes to the file it is told, never in `revision-pts/`.
"""
from __future__ import annotations
from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import argparse
import datetime
import json
import os
import shutil
import sys
import threading

ROOT = workspace_root()
JOURNAL = project_path('revision-pts', 'diario')
COPIES = project_path('respaldo')
ALL_HOURS = 48            # the copies of the last 48 hours, all of them

_LOCK = threading.Lock()


def _now() -> datetime.datetime:
    return datetime.datetime.now()


def keys(path: str, datum) -> dict:
    """The content of a review file as `{key: value}`: the answers
    (`decisions`), the sheets (`sheets`) or the layer corrections (a list: its
    key is `volume|page|de`, or `file|page|seq` in the BJT ones). `None` or a file without that shape gives `{}`."""
    if not isinstance(datum, dict):
        return {}
    for field in ('decisiones', 'hojas'):
        if isinstance(datum.get(field), dict):
            return datum[field]
    if isinstance(datum.get('correcciones'), list):
        # the PTS ones (`volume|page|de`) and the BJT ones (`file|page|seq`)
        return {(f"{c['volumen']}|{c['pagina']}|{c['de']}" if 'volumen' in c
                 else f"{c['archivo']}|{c['pagina']}|{c['seq']}"): c for c in datum['correcciones']}
    return {}


def lee(path: str):
    """The file as it is on disk, or `None` if it does not exist or cannot be read."""
    try:
        with open(path, encoding='utf-8') as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def nombre(path: str) -> str:
    """What a file is called in the journal and in the copies: its path inside the
    project (`revision-pts/decisiones.json`), because there are several `decisiones.json`."""
    r = os.path.relpath(os.path.abspath(path), ROOT)
    if not r.startswith('..') and ROOT == workspace_root():
        from foureditions.config.runtime import logical_name
        return logical_name(path)
    return r if not r.startswith('..') else os.path.abspath(path)


def _plain(name_: str) -> str:
    return name_.replace(os.sep, '__')


def _dump(fh) -> None:
    fh.flush()
    os.fsync(fh.fileno())


def point(path: str, before, after, origin: str = '') -> int:
    """Writes to the journal each key that changes from `before` to `after` (the whole
    content of the file, before and after saving). Returns how many lines it wrote.
    It is called before putting the new file in its place: if saving fails
    afterwards, the journal says what was meant to be saved."""
    a, d = keys(path, before), keys(path, after)
    changes = [(k, a.get(k), d.get(k)) for k in sorted(set(a) | set(d)) if a.get(k) != d.get(k)]
    if not changes:
        return 0
    hora = _now()
    file = nombre(path)
    os.makedirs(JOURNAL, exist_ok=True)
    lines = ''.join(json.dumps({'hora': hora.isoformat(timespec='seconds'), 'archivo': file,
                                 'clave': k, 'antes': x, 'despues': y,
                                 'pid': os.getpid(), 'origen': origin},
                                ensure_ascii=False) + '\n'
                     for k, x, y in changes)
    with _LOCK, open(os.path.join(JOURNAL, hora.strftime('%Y-%m') + '.jsonl'),
                        'a', encoding='utf-8') as fh:
        fh.write(lines)
        _dump(fh)
    return len(changes)


def copia(path: str) -> str:
    """Copies the file to `respaldo/YYYY-MM-DD/HH-MM-SS-name` if in this hour there is no
    copy of it yet, and prunes the old ones. Returns the copy made, or ''."""
    if not os.path.exists(path):
        return ''
    hora = _now()
    plain = _plain(nombre(path))
    day = os.path.join(COPIES, hora.strftime('%Y-%m-%d'))
    prefix = hora.strftime('%H-')
    if os.path.isdir(day) and any(f.startswith(prefix) and f[9:] == plain
                                  for f in os.listdir(day)):
        return ''
    os.makedirs(day, exist_ok=True)
    target = os.path.join(day, hora.strftime('%H-%M-%S-') + plain)
    with _LOCK:
        shutil.copy2(path, target + '.tmp')
        with open(target + '.tmp', 'rb') as fh:
            os.fsync(fh.fileno())
        os.replace(target + '.tmp', target)
    prune(nombre(path))
    return target


def copies(name_: str) -> list:
    """`[(date, path)]` of the copies of a file (`revision-pts/hojas.json`), from the
    oldest to the newest."""
    plain = _plain(name_)
    out = []
    if not os.path.isdir(COPIES):
        return out
    for day in sorted(os.listdir(COPIES)):
        folder = os.path.join(COPIES, day)
        if not os.path.isdir(folder):
            continue
        for f in sorted(os.listdir(folder)):
            if f[9:] == plain:
                try:
                    t = datetime.datetime.strptime(day + ' ' + f[:8], '%Y-%m-%d %H-%M-%S')
                except ValueError:
                    continue
                out.append((t, os.path.join(folder, f)))
    return out


def prune(name_: str) -> list:
    """Removes the copies older than 48 hours that are not the first of their day. Returns
    those removed. Those of the last 48 hours all stay."""
    limite = _now() - datetime.timedelta(hours=ALL_HOURS)
    seen, removed = set(), []
    for t, r in copies(name_):
        if t >= limite:
            continue
        if t.date() in seen:
            os.remove(r)
            removed.append(r)
        else:
            seen.add(t.date())
    return removed


def protege(path: str, before, after, origin: str = '') -> None:
    """What has to be done before saving a review file: the copy of the
    one there is (if in this hour there is none yet) and the journal of what is going to change."""
    copia(path)
    point(path, before, after, origin)


def journal(file: str = None) -> list:
    """All the lines of the journal, in order; of one file (`revision-pts/hojas.json`)
    if stated."""
    out = []
    if not os.path.isdir(JOURNAL):
        return out
    for f in sorted(os.listdir(JOURNAL)):
        if not f.endswith('.jsonl'):
            continue
        with open(os.path.join(JOURNAL, f), encoding='utf-8') as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    e = json.loads(line)
                except ValueError:
                    continue            # a half-written line (a power cut)
                if file is None or e['archivo'] == file:
                    out.append(e)
    return out


def reconstruye(file: str, base: dict = None, hasta: str = None) -> dict:
    """`{key: value}` of a file at a moment: the `base` (what there was before
    the first journal line applied; empty if not given) with the journal
    applied on top, line by line, up to `hasta` inclusive (`YYYY-MM-DDTHH:MM`)."""
    state = dict(base or {})
    for e in journal(file):
        if hasta and e['hora'][:len(hasta)] > hasta:
            break
        if e['despues'] is None:
            state.pop(e['clave'], None)
        else:
            state[e['clave']] = e['despues']
    return state


def main(argv: list) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--estado', action='store_true', help='qué hay en el diario y las copias')
    ap.add_argument('--reconstruye', metavar='ARCHIVO',
                    help='la ruta del archivo: revision-pts/decisiones.json, …')
    ap.add_argument('--hasta', help='AAAA-MM-DDTHH:MM (incluido)')
    ap.add_argument('--desde-copia', help='la copia de la que partir (por omisión, ninguna)')
    ap.add_argument('-o', '--salida', help='dónde escribir lo reconstruido (nunca revision-pts/)')
    a = ap.parse_args(argv)
    if a.reconstruye:
        n = nombre(a.reconstruye)
        base = keys(n, lee(a.desde_copia)) if a.desde_copia else {}
        r = reconstruye(n, base, a.hasta)
        if not a.salida:
            print(f'{len(r)} claves; diga dónde escribirlas con -o', file=sys.stderr)
            return 1
        if os.path.abspath(a.salida).startswith(project_path('revision-pts')):
            print('no se escribe en revision-pts/: elija otro sitio', file=sys.stderr)
            return 1
        with open(a.salida, 'w', encoding='utf-8') as fh:
            json.dump(r, fh, ensure_ascii=False, indent=1)
        print(f'{len(r)} claves → {a.salida}')
        return 0
    seen = sorted({e['archivo'] for e in journal()}
                    | {f[9:].replace('__', os.sep) for d in (os.listdir(COPIES) if os.path.isdir(COPIES) else [])
                       if os.path.isdir(os.path.join(COPIES, d))
                       for f in os.listdir(os.path.join(COPIES, d))})
    if not seen:
        print('ni diario ni copias todavía')
    for n in seen:
        cs, ds = copies(n), journal(n)
        print(f'{n}: {len(ds)} líneas en el diario'
              + (f" (la última, {ds[-1]['hora']})" if ds else '')
              + f'; {len(cs)} copias' + (f' (la última, {cs[-1][0]:%Y-%m-%d %H:%M})' if cs else ''))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
