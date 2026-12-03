#!/usr/bin/env python3
"""Builds bjt-roman/: the Pāḷi text of the Buddha Jayanti, transliterated to roman.

Source: the 285 JSON files of tipitaka.lk, whose text is in Sinhalese script. Since
2026-10-17 they are downloaded from GitHub, independent of any other project (Jorge:
"you have to download it from the internet, update it independently"):

    git clone --depth 1 --filter=blob:none --sparse \
        https://github.com/pathnirvana/tipitaka.lk.git bjt-fuente
    git -C bjt-fuente sparse-checkout set public/static/text
    # to update: git -C bjt-fuente pull

Here `bjt-fuente/` is a copy of those files, without their Git history; its
`COMMIT.txt` says the commit, and `bjt-roman/ORIGEN.txt` repeats it. Before they were read from ../SuttaCAT/corpus. Only the Pāḷi is kept here —the translations
into Sinhalese and English are discarded— already converted with `pali_script`.

The corpus licence does NOT allow modifying the source files, but it does allow
deriving databases and converting script, which is what is done: nothing there
is touched, it is read.

The source's markup is kept (`**emphasis**`, the apparatus's `{1}`, `↴`): they are
useful anchors and the bjt module cleans them when reading, not here.
"""
from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path
import json
import os
import sys

from foureditions.sources.pali_script import to_roman

DIR = workspace_root()
ORIGIN = project_path('bjt-fuente', 'public', 'static', 'text')
TARGET = project_path('bjt-roman')

KEYS = ('type', 'level', 'noAudio')


def entry(e):
    out = {k: e[k] for k in KEYS if k in e}
    out['text'] = to_roman(e.get('text', ''))
    return out


def text_digest():
    """One SHA-256 over the names and contents of the source files."""
    import hashlib
    h = hashlib.sha256()
    for f in sorted(f for f in os.listdir(ORIGIN) if f.endswith('.json')):
        with open(os.path.join(ORIGIN, f), 'rb') as fh:
            h.update(f'{f} {hashlib.sha256(fh.read()).hexdigest()}\n'.encode())
    return h.hexdigest()


def source_commit(source):
    """Commit of the source text: from its own clone, or from `COMMIT.txt` if the
    text is still the one that file describes; '' if unknown. The Git history of
    a project that merely contains `source` is not the history of the source."""
    import subprocess
    if os.path.exists(os.path.join(source, '.git')):
        r = subprocess.run(['git', '-C', source, 'log', '-1', '--format=%H %ci %s'],
                           capture_output=True, text=True)
        return r.stdout.strip()
    try:
        with open(os.path.join(source, 'COMMIT.txt'), encoding='utf-8') as fh:
            commit, digest = fh.read().splitlines()[:2]
    except (OSError, ValueError):
        return ''
    return commit if digest == f'sha256 {text_digest()}' else ''


def main():
    if not os.path.isdir(ORIGIN):
        sys.exit(f'no encuentro el corpus de origen en {ORIGIN}')
    os.makedirs(TARGET, exist_ok=True)
    ficheros = sorted(f for f in os.listdir(ORIGIN) if f.endswith('.json'))
    pages = entries = notes = 0

    for f in ficheros:
        d = json.load(open(os.path.join(ORIGIN, f)))
        book = {'filename': d.get('filename', f[:-5]), 'pages': []}
        for pg in d.get('pages', []):
            pali = pg.get('pali') or {}
            es = [entry(e) for e in pali.get('entries', [])]
            ns = [entry(e) for e in pali.get('footnotes', [])]
            if not es and not ns:
                continue
            book['pages'].append({'pageNum': pg.get('pageNum'),
                                   'entries': es, 'footnotes': ns})
            pages += 1
            entries += len(es)
            notes += len(ns)
        with open(os.path.join(TARGET, f), 'w') as fh:
            json.dump(book, fh, ensure_ascii=False, separators=(',', ':'))

    commit = source_commit(os.path.dirname(os.path.dirname(os.path.dirname(ORIGIN))))
    with open(os.path.join(TARGET, 'ORIGEN.txt'), 'w', encoding='utf-8') as fh:
        fh.write('github.com/pathnirvana/tipitaka.lk, public/static/text, commit '
                 f'{commit or "(desconocido)"}\n')
    tam = sum(os.path.getsize(os.path.join(TARGET, f)) for f in os.listdir(TARGET)
              if f.endswith('.json'))
    print(f'{len(ficheros)} libros, {pages} páginas, {entries} entradas, '
          f'{notes} notas → {TARGET} ({tam / 1e6:.0f} MB)')


if __name__ == '__main__':
    main()
