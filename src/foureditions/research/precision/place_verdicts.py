"""Give each verdict read on a page the place it speaks of (docs/PLAN-omisiones.md, phase 3).

    PYTHONPATH=src python3 -m foureditions.research.precision.place_verdicts [--write] [--xml DIR]

The files of verdicts named the note by its number in the XML of 8 to 10 December 2026 (the readings
confirmed on the page, by its order in the unit), and every later regeneration renumbered the notes. This finds each note in the XML kept from 9 December
(`--xml`), takes the base position of its lemma, corrects it by the words the unit's base has gained
or lost since, and writes `posicion`: the place, in today's collated base, of the lemma's last word.

A row gets a place only when the note is there under the lemma of the row and that lemma stands at
that place today, or when the lemma occurs once in the unit's base. The others are left without `posicion`: kept, not applied. No verdict is read
again and none is changed. A row that has its place keeps it. Without `--write`, it only counts."""
import argparse
import collections
import glob
import json

OLD_XML = 'build/respaldo-2026-12-09/tipitaka-collated'
CHECKED = 'editorial/cotejo/omisiones-comprobadas.json'
VERDICTS = 'editorial/cotejo/silencio-veredictos.json'
BY_HAND = 'data/support/silencio-revisado.json'
CONFIRMED = 'editorial/cotejo/pagina-confirmada.json'
FILES = ((CHECKED, 'omisiones'), (VERDICTS, 'veredictos'), (BY_HAND, 'casos'), (CONFIRMED, 'lecturas'))
REACH = 80          # words the base of a unit may have moved
ENOUGH = 0.9        # of the unit's notes must be found again with one displacement


def old_notes(folder: str) -> dict:
    from foureditions.apparatus import unknown as U
    out = collections.defaultdict(dict)
    files = sorted(glob.glob(folder + '/*.mul.xml'))
    if not files:
        raise SystemExit(f'no XML in {folder} (run it from the root of the repository)')
    for path in files:
        with open(path, encoding='utf-16') as fh:
            raw = fh.read()
        for m, a, unit in U.notes_of(raw):
            lemma, position = U.site_of(m.group(0))
            if lemma and position:
                out[unit][a.get('n')] = (lemma, int(position))
    return out


def place(files: dict, folder: str) -> dict:
    """Adds `posicion` to the rows of `files` (path → rows); returns the counts of each file."""
    from foureditions.alignment import collate as co
    from foureditions.apparatus.unknown import letters
    units, notes, bases, moved = co._units(), old_notes(folder), {}, {}

    def base(unit):
        if unit not in bases:
            text = co.texts(units, co.locate(units, unit), {}).get('vri', '')
            bases[unit] = [letters(w) for w in co._for_collation(text).split()]
        return bases[unit]

    def stands(unit, lemma, position):
        ws = [letters(w) for w in lemma.split()]
        return 0 <= position - len(ws) and base(unit)[position - len(ws):position] == ws

    def displacement(unit):
        if unit not in moved:
            mine = list(notes[unit].values())
            found = {d: sum(stands(unit, lm, p + d) for lm, p in mine) for d in range(-REACH, REACH + 1)}
            best = max(found.values())
            ds = [d for d, n in found.items() if n == best]
            moved[unit] = ds[0] if len(ds) == 1 and best >= ENOUGH * len(mine) else None
        return moved[unit]

    # the hand list names no lemma: that of the same note in the verdicts made from it
    lemma_of = {(x['nota'], x['testigo']): x['lema'] for x in files[VERDICTS] if x.get('lema')}
    counts = {}
    for path, rows in files.items():
        n = counts[path] = collections.Counter()
        for x in rows:
            if x.get('posicion') is not None:
                n['already placed'] += 1
                continue
            unit, _, number = x['nota'].rpartition('|')
            lemma = x.get('lema') or lemma_of.get((x['nota'], x['testigo'])) or ''
            old = notes[unit].get(number)
            where = None
            if not lemma:
                why = 'no lemma to check the note by'
            elif not old:
                why = 'no such note in the old XML'
            elif not (letters(old[0]).endswith(letters(lemma)) or letters(lemma).endswith(letters(old[0]))):
                why = 'the old note is on another lemma'
            elif displacement(unit) is None:
                why = 'the base of the unit has changed'
            elif not stands(unit, old[0], old[1] + moved[unit]):
                why = 'the lemma is no longer there'
            else:
                why, where = 'placed by its note', old[1] + moved[unit]
            if where is None and lemma:
                ends = [p for p in range(1, len(base(unit)) + 1) if stands(unit, lemma, p)]
                if len(ends) == 1:
                    why, where = 'placed by its only occurrence', ends[0]
            n[why] += 1
            if where is not None:
                x['posicion'] = where
                if path == BY_HAND:
                    x['lema'] = lemma
    return counts


def main(argv: list = None) -> None:
    from foureditions.config.runtime import project_path
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--write', action='store_true')
    ap.add_argument('--xml', default=OLD_XML)
    a = ap.parse_args(argv)
    whole = {}
    for path, key in FILES:
        with open(project_path(*path.split('/')), encoding='utf-8') as fh:
            whole[path] = json.load(fh)
    counts = place({p: whole[p][k] for p, k in FILES}, a.xml)
    for path, key in FILES:
        rows = whole[path][key]
        same = collections.Counter((x['nota'].rpartition('|')[0], x['posicion'], x['testigo'])
                                   for x in rows if 'posicion' in x)
        print(path, len(rows), dict(counts[path]), 'two rows on one place:', sum(v > 1 for v in same.values()))
        if a.write:
            with open(project_path(*path.split('/')), 'w', encoding='utf-8') as fh:
                fh.write(json.dumps(whole[path], ensure_ascii=False, indent=1) + '\n')


if __name__ == '__main__':
    main()
