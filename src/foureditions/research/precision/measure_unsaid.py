"""Phase 0a of docs/planes/PLAN-ediciones-sin-decir.md: what each published note says of each edition.

For every note of the published XML and every edition its unit collates, this says which
of these holds (the plan's point of departure, measured on what is already on disk):

  cited             the note cites the edition: it reads a variant;
  base              the note's `concord` says the edition reads as the base;
  base-unconfirmed  the collation reads the edition as the base at that lemma (`concuerda` in
                    its record) and the verification did not confirm it;
  set-aside         the collation composed a reading or a silence of the edition at that
                    lemma, and the filter set it aside (why: `REVISION-MANUAL.tsv`);
  no-reading        none of the above: nothing was composed of the edition there and it is not
                    read as the base (a silence never composed, a difference undone before
                    composing, text that does not reach the site: not told apart here; the
                    plan's phase 1 makes the collation say it);
  unknown           the unit's record is missing: only the XML and the sidecar were read.

Since the note itself says why it does not cite an edition (`unknown`, phase 4 of the plan),
a cell with a cause is **said**: `unknown` is then the state, with the cause the note gives.
A note is **complete** when every edition its unit collates is `cited`, `base` or `unknown`.
Of the cells set aside without it, **twin** (`twin`) names the editions the note cites that
read the same —an edition that reads what another edition already cited reads—; by its own
routes they are counted in `measure_routes.py`.

Reads the XML (`apparatus/xml_notes`), the data sidecar `informes/notas-del-xml.json`
(each retained note's place in its unit's record), the collation's cached records
(`.cache-cotejo/<key>/*.pkl`: the record only, its variants are not loaded),
`REVISION-MANUAL.tsv`, the unit table and the copies of the Mahāsaṅgīti and of the Cambodian
edition. Recollates nothing and decides nothing.

**Named `measure_`** to stay outside the collation fingerprint (`collated._OUTSIDE_FINGERPRINT`):
a measurement must not invalidate the collation cache.

    python -m foureditions.research.precision.measure_unsaid [--xml DIR] [--cache DIR] [--sin-actas]

Writes `research/precision/unsaid.tsv` (the cells without a saying: one row per note and
edition) and `unsaid_summary.json`, and prints the tables: by edition, by book, and the three
breakdowns the plan asks for before programming (Mahāsaṅgīti, Cambodian, omissions set aside
by score).
"""
from __future__ import annotations

import argparse
import collections
import csv
import datetime
import html
import json
import os
import pickle
import re
import sys

from foureditions.apparatus import xml_notes
from foureditions.config.runtime import project_path, workspace_root

OUT_DIR = os.path.join(workspace_root(), 'research', 'precision')
OUT = os.path.join(OUT_DIR, 'unsaid.tsv')
SUMMARY = os.path.join(OUT_DIR, 'unsaid_summary.json')
COLUMNS = ['unit', 'book', 'note', 'edition', 'state', 'kind', 'cause', 'why', 'score',
           'lemma', 'position', 'cited', 'concord', 'twin']
EDITIONS = ('Ce', 'Ee', 'Ke', 'Se', 'Ms')
SAID = ('cited', 'base', 'unknown')   # of these the note says all an apparatus can say
#: a claim set aside of which the review report keeps no row (it never became one)
NO_ROW = 'no report row'
#: how `REVISION-MANUAL.tsv` names each edition
_EDITION = {'PTS': 'Ee', 'cingalesa (BJT)': 'Ce', 'tailandesa': 'Se', 'Ke': 'Ke', 'Ms': 'Ms'}
#: a text shorter than this share of the base leaves part of its unit unreached
SHORT = 0.8
#: XML read before a note to find the base word that precedes its lemma
BACK = 1200

_APP = re.compile(r'<app ([^>]*)>')
_RDG = re.compile(r'<rdg ([^>]*)/>')
_WORD = re.compile(r'[^\W\d_]+')
_NOT_LETTER = re.compile(r'[\W\d_]+')      # what a reading keeps apart from its letters
_NOTE = re.compile(r'<note [^>]*>.*?</note>', re.S)
_ID = re.compile(r'^([a-z]+)(.*)$')


# ─────────────────────────────────────────────── the published XML
def _word(text: str) -> str:
    """The last word of a text, lowercased, in letters only."""
    ws = _WORD.findall(text or '')
    return ws[-1].lower() if ws else ''


def before(raw: str, end: int) -> str:
    """The base word before the note that starts at `end`: the one before its lemma, which the
    XML marks (`<seg type="collation">`) just in front of it. The review report's «Palabras de
    la VRI justo antes» ends with the same word; with it, a lemma repeated in the unit is
    told from its other occurrences."""
    head = raw[max(0, end - BACK):end]
    k = head.rfind('<seg ')
    return _word(re.sub(r'<[^>]+>', ' ', _NOTE.sub(' ', head[:k] if k >= 0 else head)))


def notes_of(name: str, raw: str) -> list:
    """The collation notes of one XML file, in order, with what each cites and who reads as
    the base in each."""
    unit, out = None, []
    for m in xml_notes._NOTE.finditer(raw):
        a = xml_notes._attributes(m.group(2))
        if m.group(1):
            # as `xml_notes.population_of`: the notes belong to the last COLLATED unit (a
            # quarantined one may have its unit note at the same point and carries no entries)
            if a.get('status') == 'collated':
                unit = html.unescape(a.get('unit', ''))
            continue
        whole = m.group(0)
        app = _APP.search(whole)
        ap = xml_notes._attributes(app.group(1)) if app else {}
        cited, read = set(), {}
        for r in _RDG.finditer(whole):
            x = xml_notes._attributes(r.group(1))
            for s in (x.get('wit') or '').split():
                cited.add(s)
                # what each cited edition is said to read (`''`: it omits), as the note has it
                read.setdefault(s, html.unescape(x['reading']) if 'reading' in x else None)
        out.append({'archivo': name[:-len('.mul.xml')], 'unit': unit, 'note': int(a.get('n', 0)),
                    'cited': cited, 'readings': read,
                    # why the note says nothing of an edition: `{siglum: cause}`, with the twin
                    'unknown': {x.split(':')[0]: x.split(':', 1)[1] for x in (a.get('unknown') or '').split()},
                    # the base heads `concord` since 2026-11-27: it is not an edition said of
                    'concord': set((a.get('concord') or '').split()) - {'Be'},
                    'lemma': html.unescape(ap.get('lemma') or ''),
                    'position': int(ap['base-position']) if (ap.get('base-position') or '').isdigit()
                    else None,
                    'before': before(raw, m.start())})
    return out


# ─────────────────────────────────────────────── the collation's records
class _Plain:
    """Stands for any class of the project inside a cached record: the variants of a record
    are not read, so their objects are not built."""

    def __init__(self, *args, **kwargs):
        pass

    def __setstate__(self, state):
        pass


class _Record(pickle.Unpickler):
    """Loads a cached collation's record without building the objects of its variants."""

    def find_class(self, module, name):
        if module.startswith('foureditions') or module == '__main__':
            return type(name, (_Plain,), {'__module__': module})
        return super().find_class(module, name)

    def persistent_load(self, pid):
        return None


def cache_folder(given: str = None) -> str:
    """`.cache-cotejo/<key>/`, the folder of the collation's records: the one given, or the
    newest that holds any (`colacionada` keeps only the current fingerprint's)."""
    if given:
        return given
    root = project_path('.cache-cotejo')
    if not os.path.isdir(root):
        return ''
    folders = [os.path.join(root, d) for d in os.listdir(root)
               if os.path.isdir(os.path.join(root, d))
               and any(n.endswith('.pkl') for n in os.listdir(os.path.join(root, d)))]
    return max(folders, key=os.path.getmtime) if folders else ''


def records(folder: str) -> dict:
    """`{unit id: record}` of the cached collations."""
    out = {}
    if not folder or not os.path.isdir(folder):
        return out
    for name in sorted(os.listdir(folder)):
        if not name.endswith('.pkl'):
            continue
        with open(os.path.join(folder, name), 'rb') as fh:
            _, record = _Record(fh).load()
        if isinstance(record, dict) and record.get('unidad'):
            out[record['unidad']] = record
    return out


def lemmas(record: dict) -> dict:
    """`{(lemma, position): [the record's notes with it]}`: the collation's notes of a unit
    by the base words they are about. A unit holds thousands: looking through them for each
    of its notes is what made the first run take four minutes."""
    out = collections.defaultdict(list)
    for x in record.get('notas') or []:
        out[(x.get('lema'), x.get('posicion'))].append(x)
    return out


def composed(record: dict, by_lemma: dict, k, note: dict) -> tuple:
    """What the collation composed of each edition at the note's lemma:
    `(testigos, concuerda, hits)`. The sidecar's `k` names the record's note; a note that
    `collated.HARMONIZE` composed from others with the same lemma and position carries
    theirs too."""
    notas = record.get('notas') or []
    chosen = list(by_lemma.get((note['lemma'], note['position']), []))
    if (k is not None and 0 <= k < len(notas) and notas[k].get('lema') == note['lemma']
            and notas[k] not in chosen):
        chosen.append(notas[k])
    testigos, concuerda = {}, set()
    for x in chosen:
        testigos.update(x.get('testigos') or {})
        concuerda.update(x.get('concuerda') or [])
    return testigos, concuerda, len(chosen)


# ─────────────────────────────────────────────── the review report
def cause(why: str) -> str:
    """The plan's closed list of causes (phase 4) from the reason the review report gives.
    What the collation composed (a reading, an omission) is told by `kind`; what a claim set
    aside by the routes has in common is only that."""
    w = why or ''
    if w.startswith('puntaje'):
        return 'score'
    if 'camino' in w:
        return 'routes'
    if w.startswith(('grafía', 'unión o división', 'sandhi de elisión', 'diferencia de forma')):
        return 'spelling'
    if 'atestigua' in w:
        return 'unattested'
    if w.startswith('abreviación'):
        return 'abbreviates'
    if 'desmiente' in w:
        return 'reviewer'
    if w.startswith('diferencia estructural'):
        return 'structural'
    if w.startswith('no hay página'):
        return 'no evidence'
    return 'other'


def manual(path: str) -> tuple:
    """The rows of `REVISION-MANUAL.tsv` by (unit, edition, lemma), and how many rows each
    edition name has (one that is not in `_EDITION` is counted and left out)."""
    csv.field_size_limit(10 ** 9)
    index, names = collections.defaultdict(list), collections.Counter()
    with open(path, encoding='utf-8', newline='') as fh:
        for row in csv.DictReader(fh, delimiter='\t'):
            names[row['Edición']] += 1
            edition = _EDITION.get(row['Edición'])
            if edition:
                row['_before'] = _word(row['Palabras de la VRI justo antes'])
                index[(row['Unidad'], edition, row['Lema (palabras de la VRI)'])].append(row)
    return index, names


def why_of(rows: dict, note: dict, edition: str) -> tuple:
    """`(why, score, ambiguous)` of the claim set aside at this lemma, or empty without a
    row. Of several with the same lemma, the one whose preceding word is the note's."""
    cand = rows.get((note['unit'], edition, note['lemma'])) or []
    if not cand:
        return '', '', False
    if len(cand) > 1 and note['before']:
        same = [r for r in cand if r['_before'] == note['before']]
        if same:
            cand = same
    whys = collections.Counter(r['Por qué'] for r in cand)
    best = next(r for r in cand if r['Por qué'] == whys.most_common(1)[0][0])
    return best['Por qué'], best['Puntaje de fiabilidad'], len(whys) > 1


# ─────────────────────────────────────────────── every note, every edition
def states(notes_: list, sidecar: dict, recs: dict, books: dict, told: collections.Counter) -> None:
    """Say of each note which editions its unit collates and what is known of each there
    (`state`, and what the collation composed: `what`)."""
    by_unit = {}
    for note in notes_:
        e = sidecar.get(f"{note['unit']}|{note['note']}") or {}
        record = recs.get(note['unit'])
        if record and note['unit'] not in by_unit:
            by_unit[note['unit']] = lemmas(record)
        if record:
            collated = set(record.get('cotejados') or [])
        else:
            # without the unit's record: the editions the note and the sidecar name
            collated = (note['cited'] | note['concord'] | set(e.get('lecturas') or {})
                        | set(e.get('concuerda') or {}))
        testigos, concuerda, hits = (composed(record, by_unit[note['unit']], e.get('k'), note)
                                     if record else ({}, set(), 0))
        concuerda |= set(e.get('concuerda') or [])      # the note's own, whatever its record
        said = note['cited'] | note['concord']
        state = {}
        for edition in collated:
            if edition in note['cited']:
                state[edition] = ('cited', {})
            elif edition in note['concord']:
                state[edition] = ('base', {})
            elif edition in note.get('unknown') or {}:
                state[edition] = ('unknown', {})
            elif edition in concuerda:
                state[edition] = ('base-unconfirmed', {})
            elif edition in testigos:
                state[edition] = ('set-aside', testigos[edition])
            else:
                state[edition] = ('no-reading' if record else 'unknown', {})
        note.update(book=books.get(note['unit']) or (note['unit'] or '').split(' ')[0],
                    collated=sorted(collated), state=state,
                    complete=bool(collated) and all(s in SAID for s, _ in state.values()))
        told['notes with record'] += bool(record)
        told['notes without record'] += not record
        told['notes whose record note is not found'] += bool(record) and not hits


def _letters(text: str) -> str:
    return _NOT_LETTER.sub('', (text or '').lower())


def twin_of(note: dict, what: dict, kind: str) -> str:
    """The editions the note cites that read what the collation composed of the edition set
    aside (`what`): in letters, without punctuation or case. Of a reading or an omission only:
    an abbreviation reads nothing that can be compared."""
    if kind not in ('reading', 'omission'):
        return ''
    mine = _letters(what.get('lectura'))
    return ' '.join(sorted(s for s in note['cited'] if note.get('readings', {}).get(s) is not None
                           and _letters(note['readings'][s]) == mine))


def unsaid(notes_: list, rows: dict, told: collections.Counter) -> list:
    """The cells without a saying, one row per note and edition, with why it was set aside."""
    out = []
    for note in notes_:
        for edition, (state, what) in note['state'].items():
            if state in SAID:
                continue
            kind = ('reading' if 'lectura' in what or 'completa' in what
                    else 'abbreviation' if what.get('silencio') == 'abbr.' else 'omission') if what else ''
            why, score, ambiguous = (why_of(rows, note, edition) if state == 'set-aside'
                                     else ('', '', False))
            told['set-aside cells whose report row is ambiguous'] += ambiguous
            told[NO_ROW] += state == 'set-aside' and not why
            out.append({'unit': note['unit'], 'book': note['book'], 'note': note['note'],
                        'edition': edition, 'state': state, 'kind': kind,
                        'cause': (cause(why) if why else NO_ROW) if state == 'set-aside' else '',
                        'why': why, 'score': score,
                        'lemma': note['lemma'], 'position': note['position'],
                        'cited': ' '.join(sorted(note['cited'])),
                        'concord': ' '.join(sorted(note['concord'])),
                        'twin': twin_of(note, what, kind)})
    return out


# ─────────────────────────────────────────────── the plan's three breakdowns
def _order(sc: str) -> tuple:
    """Order of SuttaCentral ids as they run: the letters, then each number written with the
    same width, so that `ds2.1.9` comes before `ds2.1.10` and any two ids compare."""
    m = _ID.match(sc or '')
    if not m:
        return (sc or '', '')
    return (m.group(1), tuple(f'{int(t):06d}' if t.isdigit() else t
                              for t in re.split(r'(\d+)', m.group(2)) if t))


def _stop(units: list, i: int, own) -> str:
    """The id the next unit cites that is another one: where the citation of unit `i` ends."""
    for u in units[i + 1:]:
        sc = (u.get('sc') or {}).get('id')
        if sc and sc != own:
            return sc
    return ''


def mahasangiti(units: list, recs: dict, notes_by_unit: dict, books: dict) -> tuple:
    """`(units, words)`: the units that link to the Mahāsaṅgīti, and the words of each of its
    ids that was counted. Of each unit: how much of the edition is read against the base,
    whether the collation collated it (`collated`: the door may set it aside), how many
    published notes lie beyond what is read (a note lies beyond when its `position` does: the
    Mahāsaṅgīti runs word for word with the VRI), and which ids follow the linked one in the
    copy up to covering the unit or to the id the next unit cites: text that is there and is
    not read."""
    import bisect
    from foureditions.sources import ms
    ordered = sorted((_order(k), k) for k in ms.archivos())
    keys = [k for k, _ in ordered]
    at = {u['id']: i for i, u in enumerate(units)}
    out, words = [], {}

    def count(k):
        if k not in words:
            words[k] = sum(len(x.split()) for _, x in ms.segments(k, con_rotulos=True))
        return words[k]

    for uid, record in recs.items():
        i = at.get(uid)
        if i is None:
            continue
        ids, how = ms.link(units[i], units)
        if not ids:
            continue
        # the base in the collation's words, those of `posicion`: the record's `base` is the
        # base edition's key, its text is `lema_base`
        base = len(record.get('lema_base') or [])
        read = sum(count(k) for k in ids)
        own = (units[i].get('sc') or {}).get('id')
        stop = _stop(units, i, own)
        last = max(_order(k) for k in ids)
        end = bisect.bisect_left(keys, _order(stop)) if stop else len(keys)
        following, got = [], read
        for n in range(bisect.bisect_right(keys, last), end):
            if got >= base:
                break                       # the unit is covered: the rest is the next one's
            following.append(ordered[n][1])
            got += count(ordered[n][1])
        notes_ = notes_by_unit.get(uid) or []
        out.append({'unit': uid, 'book': books.get(uid) or uid.split()[0], 'how': how, 'ids': len(ids),
                    'collated': 'Ms' in (record.get('cotejados') or []),
                    'base': base, 'read': read, 'stop': stop, 'following': following,
                    'available': sum(count(k) for k in following), 'notes': len(notes_),
                    'beyond': sum(1 for n in notes_ if n['position'] and n['position'] > read)})
    return out, words


#: Cambodian lines no locator names after a unit's locator, from which they are counted and
#: read as text (a few separate a unit from the next: page headings, the volume's front matter)
GAP = 30


def cambodian(units: list, recs: dict, books: dict, told: collections.Counter) -> tuple:
    """`(units, copy)`: the units where Kᵉ is collated, and what the Cambodian copy holds that
    no locator names (a bound on what reading on past a locator can find). Of each unit: Khmer
    words read against base words; what follows its locator that no locator names (lines, and
    their words from `GAP` on); and, for a multi-volume unit, the next volume's file."""
    from foureditions.sources import ke
    at = {u['id']: i for i, u in enumerate(units)}
    spans = collections.defaultdict(list)        # file: (first line, last line, unit), in order
    for u in units:
        k = u.get('ke') or {}
        for piece in (k.get('lines') or '').split(';'):
            low, _, high = piece.partition('-')
            if low.isdigit():
                spans[k['file']].append((int(low), int(high or low), u['id']))
    for file_ in spans:
        spans[file_].sort()
    corpus = sorted(os.listdir(ke.CORPUS))
    words_of = {}                   # (file, first, last): words of a stretch of the copy

    def words(file_, first, last):
        if (file_, first, last) not in words_of:
            words_of[(file_, first, last)] = len(ke.at(f'{file_}:{first}-{last}').split())
        return words_of[(file_, first, last)]

    def nobody_reads(file_):
        """`[(first, last)]`: the lines of a file that no unit's locator names, in order. A
        unit's locator may lie inside another's (the Vinaya's Parivāra is one unit and many):
        what follows it is then read, with the other's."""
        rests, n = [], 1
        for first, last, _ in spans[file_]:
            if first > n:
                rests.append((n, first - 1))
            n = max(n, last + 1)
        if n <= len(ke._raw(file_)):
            rests.append((n, len(ke._raw(file_))))
        return rests

    out = []
    for uid, record in recs.items():
        if 'Ke' not in (record.get('cotejados') or []) or uid not in at:
            continue
        u = units[at[uid]]
        k = u.get('ke') or {}
        row = {'unit': uid, 'book': books.get(uid) or uid.split()[0], 'file': k.get('file', ''),
               'base': len(record.get('lema_base') or []), 'read': None, 'lines': '', 'last': '',
               'gap': 0, 'gap words': 0,
               'flags': [f for f in (u.get('flags') or []) if f.startswith('ke:')], 'after': []}
        try:
            row.update(read=len(ke.at(f"{k['file']}:{k['lines']}").split()),
                       lines=len(ke._raw(k['file'])),
                       last=max(int(p.partition('-')[2] or p.partition('-')[0])
                                for p in k['lines'].split(';')))
        except Exception as x:                       # a locator the module cannot read
            told[f'Cambodian locator not read: {type(x).__name__}'] += 1
            out.append(row)
            continue
        # the unnamed stretch that begins right after the locator (the file's unnamed lines
        # further on are not this unit's: the end of a book, a unit without a locator)
        rests = [(a, b) for a, b in nobody_reads(row['file']) if a <= row['last'] + 1 <= b]
        row['gap'] = rests[0][1] - row['last'] if rests else 0
        if row['gap'] >= GAP:
            try:
                row['gap words'] = sum(words(row['file'], a, b) for a, b in rests)
            except Exception as x:                   # lines the module cannot read as a locator
                told[f'Cambodian lines after a locator not read: {type(x).__name__}'] += 1
        if 'ke:multi-volumen' in row['flags']:
            number = int(row['file'].split('-', 1)[0]) + 1
            for name in corpus:
                if name.split('-', 1)[0].isdigit() and int(name.split('-', 1)[0]) == number:
                    n = len(ke._raw(name))
                    row['after'].append({'file': name, 'lines': n,
                                         'words': len(ke.at(f'{name}:1-{n}').split())})
        out.append(row)
    # the whole copy: what no locator names
    copy = {'files': 0, 'lines': 0, 'unnamed lines': 0, 'unnamed words': 0, 'widest': []}
    for file_ in corpus:
        if not file_.endswith('.txt'):
            continue
        try:
            copy['lines'] += len(ke._raw(file_))
        except Exception:                              # not a text of the edition
            continue
        copy['files'] += 1
        rests = nobody_reads(file_)
        w = sum(words(file_, a, b) for a, b in rests)
        copy['unnamed lines'] += sum(b - a + 1 for a, b in rests)
        copy['unnamed words'] += w
        copy['widest'].append((w, file_))
    copy['widest'] = sorted(copy['widest'], reverse=True)[:8]
    return out, copy


# ─────────────────────────────────────────────── the tables
def _table(title: str, head: list, rows: list) -> None:
    print(f'\n{title}')
    print('  ' + '  '.join(f'{h:<{max(10, len(h)) if i else len(h)}}' for i, h in enumerate(head)))
    for r in rows:
        cells = []
        for i, c in enumerate(r):
            c = str(c)
            cells.append(c if not i else f'{c:>{max(10, len(str(head[i])))}}')
        print('  ' + '  '.join(cells))


def ucauses(said: collections.Counter) -> list:
    """The causes the notes give, in the order of the closed list, and any other after them."""
    from foureditions.apparatus.unknown import CAUSES
    given = {k[1] for k in said}
    return [c for c in CAUSES if c in given] + sorted(given - set(CAUSES))


def _quantiles(values: list) -> dict:
    v = sorted(values)
    return {f'p{q}': round(v[min(len(v) - 1, q * len(v) // 100)], 3) for q in (10, 50, 90)} if v else {}


def report(res: dict) -> dict:
    """Print the tables (by edition, by book, and the plan's three breakdowns) and give
    them as the summary."""
    unsaid_, notes_ = res['cells'], res['notes']
    S = {'xml': res['xml'], 'cache': res['cache'], 'date': res['date'].isoformat(timespec='seconds')}
    S['notes'] = {'total': len(notes_), 'complete': sum(n['complete'] for n in notes_)}
    S['told'] = dict(res['told'])
    S['cells'] = {'total': res['has'].total(), 'cited': sum(len(n['cited']) for n in notes_),
                  'base': sum(len(n['concord']) for n in notes_), 'without a saying': len(unsaid_)}
    print(f"Notes: {S['notes']['total']}, complete {S['notes']['complete']} "
          f"({100 * S['notes']['complete'] / max(1, S['notes']['total']):.1f} %). Cells: "
          f"{S['cells']['total']}, cited {S['cells']['cited']}, base {S['cells']['base']}, "
          f"without a saying {S['cells']['without a saying']}.")
    print('How they were read: ' + '; '.join(f'{k} {v}' for k, v in sorted(res['told'].items())
                                             if not k.startswith('Cambodian locator')))
    by = collections.defaultdict(collections.Counter)
    for c in unsaid_:
        by[c['edition']][c['state']] += 1
    S['by_edition'] = {e: dict(by[e]) for e in EDITIONS}
    _table('Cells without a saying, by edition (of the cells each edition has)',
           ['edition', 'has', 'set-aside', 'base-unconf.', 'no-reading', 'unknown', 'unsaid', '%'],
           [[e, res['has'][e], by[e]['set-aside'], by[e]['base-unconfirmed'], by[e]['no-reading'],
             by[e]['unknown'], sum(by[e].values()),
             f"{100 * sum(by[e].values()) / res['has'][e]:.1f}" if res['has'][e] else ''] for e in EDITIONS])
    why = collections.Counter(c['cause'] for c in unsaid_ if c['state'] == 'set-aside')
    S['set-aside by cause'] = dict(why.most_common())
    _table('Set aside, by cause of the review report', ['cause', 'cells'],
           [[k, v] for k, v in why.most_common()])
    kinds = collections.Counter((c['kind'], c['cause']) for c in unsaid_ if c['state'] == 'set-aside')
    S['set-aside by kind and cause'] = {f'{k} {c}': v for (k, c), v in kinds.most_common()}
    _table('Set aside, by what the collation composed and the cause',
           ['kind', 'cause', 'cells'], [[k, c, v] for (k, c), v in kinds.most_common()])
    # what the notes say themselves of the editions they do not cite (`unknown`)
    said = collections.Counter()
    unavailable = collections.Counter()
    for n in notes_:
        for e, cause in (n.get('unknown') or {}).items():
            # `unavailable` (2026-11-27) is said of editions the unit does not collate: outside the
            # cells this measure counts (the editions each unit collates); counted apart
            if cause == 'unavailable':
                unavailable[e] += 1
                continue
            said[(e, cause.split('-like-')[0], '-like-' in cause)] += 1
    S['unavailable (editions the unit does not collate)'] = dict(sorted(unavailable.items()))
    S['unknown (what the note says)'] = {
        'cells': sum(said.values()),
        'by cause': dict(collections.Counter(k[1] for k in said for _ in range(said[k])).most_common()),
        'by edition and cause': {f'{e} {c}': v for (e, c, _), v in sorted(said.items())},
        'with a twin': sum(v for (e, c, t), v in said.items() if t)}
    _table('Cells the note itself accounts for (`unknown`), by cause', ['cause', 'cells', 'with a twin'],
           [[c, sum(v for (e, cc, t), v in said.items() if cc == c),
             sum(v for (e, cc, t), v in said.items() if cc == c and t)]
            for c in ucauses(said)])
    twins = collections.Counter((c['edition'], c['kind'], c['cause']) for c in unsaid_ if c['twin'])
    S['twins'] = {'cells': sum(twins.values()),
                  'by edition': dict(collections.Counter(c['edition'] for c in unsaid_ if c['twin'])),
                  'by edition, kind and cause': {f'{e} {k} {c}': v for (e, k, c), v in twins.most_common()}}
    _table('Twin cells: set aside, and reading what an edition the note cites reads',
           ['edition', 'kind', 'cause', 'cells'], [[e, k, c, v] for (e, k, c), v in twins.most_common(16)])
    book = collections.defaultdict(lambda: [0, 0])
    for n in notes_:
        b = book[n['book']]
        b[0] += 1
        b[1] += n['complete']
    lowest = sorted(book.items(), key=lambda x: x[1][1] / x[1][0])[:12]
    _table('Notes complete, by book (the twelve lowest)', ['book', 'notes', 'complete', '%'],
           [[b, v[0], v[1], f'{100 * v[1] / v[0]:.1f}'] for b, v in lowest])
    S['by_book'] = {b: {'notes': v[0], 'complete': v[1]} for b, v in book.items()}

    # 1. the Mahāsaṅgīti
    ms_all = res['mahasangiti']
    ms = [u for u in ms_all if u['collated']]
    ms_cells = collections.Counter(c['book'] for c in unsaid_ if c['edition'] == 'Ms')
    per_book = collections.defaultdict(collections.Counter)
    for u in ms:
        c = per_book[u['book']]
        c['units'] += 1
        c['short'] += u['read'] < SHORT * u['base']
        c['notes'] += u['notes']
        c['beyond'] += u['beyond']
    _table('Mahāsaṅgīti: units where it is collated (short: less read than 0.8 of the base; '
           'beyond: published notes past what is read; unsaid: its cells without a saying)',
           ['book', 'units', 'short', 'notes', 'beyond', 'unsaid'],
           [[b, c['units'], c['short'], c['notes'], c['beyond'], ms_cells[b]]
            for b, c in sorted(per_book.items(), key=lambda x: -x[1]['beyond'])])
    # the ids a short unit needs and that are never read, counted once
    needed = {k for u in ms if u['read'] < SHORT * u['base'] for k in u['following']}
    apart = [u for u in ms_all if not u['collated']]
    ms_S = {'units': len(ms), 'short': sum(u['read'] < SHORT * u['base'] for u in ms),
            'notes in short units': sum(u['notes'] for u in ms if u['read'] < SHORT * u['base']),
            'beyond': sum(u['beyond'] for u in ms),
            'ids a short unit needs and are never read': len(needed),
            'their words': sum(res['ms words'].get(k, 0) for k in needed),
            'linked units where it is not collated': len(apart),
            'notes in them': sum(u['notes'] for u in apart),
            'of them, less read than 0.3 of the base': sum(u['read'] < 0.3 * u['base'] for u in apart),
            'by_book': {b: dict(c) for b, c in per_book.items()},
            'shortest': sorted(ms, key=lambda u: u['read'] / max(1, u['base']))[:15],
            'not collated, shortest': sorted(apart, key=lambda u: u['read'] / max(1, u['base']))[:15]}
    S['mahasangiti'] = ms_S
    print(f"\nMahāsaṅgīti: {ms_S['units']} units where it is collated, {ms_S['short']} short, with "
          f"{ms_S['notes in short units']} notes; {ms_S['beyond']} notes lie past what is read. "
          f"To cover the short units {ms_S['ids a short unit needs and are never read']} further ids "
          f"are needed, {ms_S['their words']} words, all in the copy and never read. Units linked to "
          f"it that it was not collated in: {ms_S['linked units where it is not collated']} "
          f"({ms_S['notes in them']} notes; in {ms_S['of them, less read than 0.3 of the base']} "
          f"less than 0.3 of the base is linked).")
    _table('Mahāsaṅgīti: the twelve units with the least read of the base',
           ['unit', 'base', 'read', 'of it', 'unread ids', 'unread words', 'notes', 'beyond'],
           [[u['unit'], u['base'], u['read'], f"{100 * u['read'] / max(1, u['base']):.0f} %",
             len(u['following']), u['available'], u['notes'], u['beyond']]
            for u in ms_S['shortest'][:12]])

    # 2. the Cambodian edition
    ke = res['cambodian']
    ratios = [u['read'] / u['base'] for u in ke if u['base'] and u['read'] is not None]
    q = _quantiles(ratios)
    gaps = sorted((u for u in ke if u['gap'] >= GAP), key=lambda u: -u['gap words'])
    ke_S = {'units': len(ke), 'ratio': q, 'below 0.5': sum(r < 0.5 for r in ratios),
            'below 0.8': sum(r < 0.8 for r in ratios),
            'units with text after their locator': len(gaps),
            'their words': sum(u['gap words'] for u in gaps), 'widest gaps': gaps[:15],
            'lowest ratios': sorted((u for u in ke if u['read'] is not None and u['base']),
                                    key=lambda u: u['read'] / u['base'])[:15],
            'multi-volume': [u for u in ke if 'ke:multi-volumen' in u['flags']],
            'copy': res['cambodian copy']}
    S['cambodian'] = ke_S
    print(f"\nCambodian: Kᵉ collated in {len(ke)} units; Khmer words read against base words: "
          f"p10 {q.get('p10')}, median {q.get('p50')}, p90 {q.get('p90')}; under 0.8 in "
          f"{ke_S['below 0.8']}, under 0.5 in {ke_S['below 0.5']}. Units after whose locator "
          f"the copy holds {GAP} lines or more that no locator names: "
          f"{ke_S['units with text after their locator']}, {ke_S['their words']} words.")
    copy = res['cambodian copy']
    print(f"Cambodian copy: {copy['lines']} lines in {copy['files']} files; no locator names "
          f"{copy['unnamed lines']} of them ({100 * copy['unnamed lines'] / max(1, copy['lines']):.1f} %), "
          f"{copy['unnamed words']} words; the files with most: "
          + ', '.join(f'{f} ({w})' for w, f in copy['widest'][:5]) + '.')
    _table('Cambodian: Khmer words read against base words',
           ['units', 'p10', 'median', 'p90', '< 0.5', '< 0.8'],
           [[len(ke), q.get('p10'), q.get('p50'), q.get('p90'),
             sum(r < 0.5 for r in ratios), sum(r < 0.8 for r in ratios)]])
    _table('Cambodian: the twelve units with the least read of the base',
           ['unit', 'base', 'read', 'of it', 'lines after', 'their words'],
           [[u['unit'], u['base'], u['read'], f"{100 * u['read'] / max(1, u['base']):.0f} %",
             u['gap'], u['gap words']] for u in ke_S['lowest ratios']])
    _table('Cambodian: multi-volume units, and the next volume\'s file in the copy',
           ['unit', 'locator file', 'last line', 'file lines', 'base', 'read',
            'next volume', 'lines', 'words', 'both of base'],
           [[u['unit'], u['file'], u['last'], u['lines'], u['base'], u['read'],
             ', '.join(a['file'] for a in u['after']) or 'none',
             ', '.join(str(a['lines']) for a in u['after']),
             ', '.join(str(a['words']) for a in u['after']),
             ', '.join(f"{100 * (u['read'] + a['words']) / max(1, u['base']):.0f} %" for a in u['after'])]
            for u in ke_S['multi-volume']])

    # 3. omissions set aside by score
    om = collections.Counter()
    for rs in res['rows'].values():
        for r in rs:
            if r['Clase de afirmación'] == 'omisión' and r['Por qué'].startswith('puntaje'):
                om[(r['Edición'], r['Puntaje de fiabilidad'])] += 1
    cells_om = collections.Counter((c['edition'], c['score']) for c in unsaid_
                                   if c['state'] == 'set-aside' and c['cause'] == 'score'
                                   and c['kind'] in ('omission', 'abbreviation'))
    _table('Omissions set aside by score, in the whole review report', ['edition', 'score', 'rows'],
           [[e, s, v] for (e, s), v in sorted(om.items(), key=lambda x: (x[0][0], -float(x[0][1])))])
    _table('The same, in the cells without a saying', ['edition', 'score', 'cells'],
           [[e, s, v] for (e, s), v in sorted(cells_om.items(), key=lambda x: (x[0][0], -float(x[0][1])))])
    S['omissions by score'] = {'report': {f'{e} {s}': v for (e, s), v in om.items()},
                               'cells': {f'{e} {s}': v for (e, s), v in cells_om.items()}}
    return S


def run(xml_dir: str = None, cache: str = None, with_records: bool = True) -> dict:
    """Measure, write `unsaid.tsv` and `unsaid_summary.json`, print the tables."""
    from foureditions.alignment import collate as co
    xml_dir = xml_dir or xml_notes.XML
    saved, xml_notes.XML = xml_notes.XML, xml_dir
    try:
        names = xml_notes.archivos()
    finally:
        xml_notes.XML = saved
    sidecar_path = os.path.join(os.path.dirname(os.path.normpath(xml_dir)), 'informes',
                                'notas-del-xml.json')
    if not os.path.exists(sidecar_path):
        sidecar_path = project_path('informes', 'notas-del-xml.json')
    with open(sidecar_path, encoding='utf-8') as fh:
        sidecar = json.load(fh)
    folder = cache_folder(cache) if with_records else ''
    recs = records(folder)
    rows, _ = manual(os.path.join(xml_dir, 'REVISION-MANUAL.tsv'))
    units = co._units()
    books = {u['id']: u.get('book') or u['id'].split()[0] for u in units}

    notes_, told = [], collections.Counter()
    for name in names:
        with open(os.path.join(xml_dir, name), encoding='utf-16') as fh:
            raw = fh.read()
        notes_.extend(notes_of(name, raw))
    states(notes_, sidecar, recs, books, told)
    has = collections.Counter(e for n in notes_ for e in n['collated'])
    notes_by_unit = collections.defaultdict(list)
    for n in notes_:
        notes_by_unit[n['unit']].append(n)
    res = {'xml': xml_dir, 'cache': folder, 'date': datetime.datetime.now(), 'notes': notes_,
           'told': told, 'has': has, 'rows': rows, 'cells': unsaid(notes_, rows, told),
           'mahasangiti': [], 'ms words': {}, 'cambodian': [], 'cambodian copy': {}}
    if with_records:
        res['mahasangiti'], res['ms words'] = mahasangiti(units, recs, notes_by_unit, books)
        res['cambodian'], res['cambodian copy'] = cambodian(units, recs, books, told)
    S = report(res)
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(OUT, 'w', encoding='utf-8', newline='') as fh:
        w = csv.DictWriter(fh, COLUMNS, delimiter='\t', lineterminator='\n', extrasaction='ignore')
        w.writeheader()
        w.writerows(res['cells'])
    with open(SUMMARY, 'w', encoding='utf-8') as fh:
        json.dump(S, fh, ensure_ascii=False, indent=1, default=str)
    print(f'\n{OUT} ({len(res["cells"])} rows) · {SUMMARY}')
    return S


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--xml', help='the folder of the collated XML (default: the published one)')
    parser.add_argument('--cache', help="the folder of the collation's records (default: the newest)")
    parser.add_argument('--sin-actas', action='store_true',
                        help="without the collation's records: only what the XML and the sidecar say")
    a = parser.parse_args(argv)
    return 0 if run(a.xml, a.cache, not a.sin_actas) else 1


if __name__ == '__main__':
    sys.exit(main())
