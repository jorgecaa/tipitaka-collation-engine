"""The Paṭṭhāna's own collation (`patthana_align`), on the open bench and against the notes published
today (docs/PLAN-patthana.md, phase 3).

    python -m foureditions.research.precision.measure_patthana_align --banco       (half a minute)
    python -m foureditions.research.precision.measure_patthana_align --ediciones   (a minute)

`--banco` judges the editions collated here as `measure_patthana_bench` does the engine, but on
the notes as they leave the collation, before they are joined. Writes `patthana_banco_nuevo.json` and
`_nuevo.tsv.gz` (one case per line). `--reservado` does the same with the part that no rule was made
with, in `patthana_banco_nuevo_reservado.*`: it was opened in phase 5, once the rules were fixed.

`--ediciones` collates every unit and sets the notes beside those of the published XML, by the words
of the base each stands on:

    igual            the same words of the base, the same text
    mismo texto      told in other pieces: the text the edition is said to have there is the same
    abreviatura      today a reading or an omission, now an abbreviation
    en parte         an omission of which only some words are still one
    igual a la base  no longer a variant
    cambiada         the rest

Of a note after an abbreviation mark the XML gives the word before (`after`) and not the lemma: it is
compared by the first word of its own; `absent` is there an abbreviation, as now. Every note reliable today that is not kept is written with its cause to
`patthana_perdidas.tsv.gz`: `cause` says where the edition's own words, which the XML gives with their
address, stand in the new alignment. The conditions of two neighbouring formulas exchanged (decision
D7) go to `patthana_intercambios.tsv`, and the counts to `patthana_alineador.json`; the time and the
memory are printed only. The XML is that of `build/collated`, whose sums are kept with the counts.

Of Eᵉ, which has no notes today, `cuentas por iniciales` says whether the number of a count by initials
(`Ā 9`) is that of the base (decision D2: counted, not published), and `patthana_cuentas_pts.tsv` has
those that differ. **Named `measure_`** to stay outside the collation fingerprint.
"""
from __future__ import annotations

import argparse
import collections
import gzip
import hashlib
import html
import json
import multiprocessing
import os
import re
import resource
import time

from foureditions.alignment import patthana_align as pa
from foureditions.alignment import patthana_milestones as pm
from foureditions.alignment import patthana_pts as pp
from foureditions.alignment import patthana_windows as pw
from foureditions.research.precision import measure_patthana_bench as bench
from foureditions.research.precision.measure_patthana import FILES, XML
from foureditions.research.precision.measure_pts_start import OUT_DIR

SIGLA = {'se': 'Se', 'ke': 'Ke', 'pts': 'Ee', 'bjt': 'Ce', 'ms': 'Ms'}
ON_BENCH = {**bench.EDITIONS, 'Ee': 'pts'}
KEPT = ('igual', 'mismo texto')
NEAR = 60                       # words at most between two formulas whose conditions are exchanged


def _write_rows(name: str, header: tuple, rows: list) -> str:
    data = ('\t'.join(header) + '\n' + ''.join('\t'.join(map(str, r)) + '\n' for r in rows)).encode()
    path = os.path.join(OUT_DIR, name)
    with open(path, 'wb') as fh:
        if name.endswith('.gz'):
            with gzip.GzipFile(filename='', mode='wb', fileobj=fh, mtime=0) as gz:
                gz.write(data)
        else:
            fh.write(data)
    return hashlib.sha256(data).hexdigest()


def _write_json(name: str, data: dict) -> None:
    with open(os.path.join(OUT_DIR, name), 'w', encoding='utf-8') as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
        fh.write('\n')


# ─────────────────────────────────────────────── the bench
def on_bench(job: tuple) -> tuple:
    book, s = job
    words, changes = book['base'].split(), book['changes'][s]
    text = bench.printed(words, changes).split()
    if s == 'Ee':
        text = pp.ready([w.lower() for w in text])
    got = pa.collate(words, text, ON_BENCH[s], s)
    notes = [(n.first, n.end, n.reading, n.silence) for n in got.notes]
    done, judged = bench.judge(words, changes, notes, {p for p, x in enumerate(got.says) if x == 'igual'})
    count, rows = collections.Counter({f'{s}|palabras': len(words)}), []
    for c, o in done:
        count[f'{s}|cambio|{c["t"]}|{o}'] += 1
        rows.append((book['unit'], s, 'cambio', c['t'], c['a'], c['b'], c['print'], o))
    for a, b, said, verdict in judged:
        count[f'{s}|nota|{verdict}'] += 1
        if verdict not in ('cierta', 'equivalente'):
            rows.append((book['unit'], s, 'nota', '', a, b, said, verdict))
    return count, rows


def run_bench(processes: int, part: str = 'abierto') -> dict:
    jobs = sorted(((b, s) for b in bench.books(part) for s in ON_BENCH),
                  key=lambda j: -len(j[0]['base']))
    total, rows = collections.Counter(), []
    with multiprocessing.get_context('fork').Pool(processes) as pool:
        for count, own in pool.imap_unordered(on_bench, jobs, chunksize=1):
            total.update(count)
            rows += own
    order = {s: k for k, s in enumerate(ON_BENCH)}
    rows.sort(key=lambda r: (r[0], order[r[1]], r[2], r[4], r[5], r[3], r[6]))
    name = 'patthana_banco_nuevo' + ('' if part == 'abierto' else f'_{part}')
    out = {'part': part, 'editions': bench.summarise(total, tuple(ON_BENCH)), 'rows sha256': _write_rows(
        f'{name}.tsv.gz', ('unit', 'edition', 'kind', 'type', 'from', 'to', 'text', 'outcome'), rows)}
    _write_json(f'{name}.json', out)
    return {s: {k: x[k] for k in ('told, %', 'told elsewhere', 'notes', 'false notes, %')}
            for s, x in out['editions'].items()}


# ─────────────────────────────────────────────── the notes published today
class Published(tuple):
    """`(last word of the lemma, lemma, reading, silence, reliable, in full, address)`; where the
    lemma is None, the word before it."""


def published() -> tuple:
    """`{(unit, siglum): [note]}`, and the sums of the files read."""
    notes, sums = collections.defaultdict(list), {}
    for f in FILES:
        with open(os.path.join(XML, f + '.mul.xml'), 'rb') as fh:
            data = fh.read()
        sums[f], raw, unit = hashlib.sha256(data).hexdigest(), data.decode('utf-16'), None
        for m in re.finditer(r'<note type="collation-unit"[^>]*unit="([^"]*)"|<app\b([^>]*)>(.*?)</app>', raw, re.S):
            if m[1]:
                unit = html.unescape(m[1])
                continue
            app = dict(re.findall(r'([\w-]+)="([^"]*)"', m[2]))
            for r in re.finditer(r'<rdg\b([^>]*)>', m[3]):
                a = {k: html.unescape(v) for k, v in re.findall(r'([\w-]+)="([^"]*)"', r[1])}
                lemma = html.unescape(app['lemma']) if 'lemma' in app else None
                notes[unit, a['wit']].append(Published((
                    int(app['base-position']), lemma, a.get('reading', ''), a.get('silence', ''),
                    'unreliable' not in a, 'full' in a, a.get('at', ''))))
    return dict(notes), sums


def _plain(text: str) -> list:
    return re.sub(r'[^\w\s]', ' ', text.lower()).split()


@pa.functools.lru_cache(maxsize=None)
def _by_address(edition: str) -> dict:
    where = pa._where(edition)
    return {x: k for k, x in enumerate(zip(where.sheet, where.number))}


def _printed_at(edition: str, at: str) -> tuple:
    """The edition's words of an address of the XML: `40:19#88`, `ap-pat:60#114-115`,
    `41:1#87..41:2#1`."""
    if not at:
        return None
    ends = []
    for part in at.split('..'):
        sheet, numbers = part.rsplit('#', 1)
        ends += [(sheet, int(n)) for n in numbers.split('-')]
    index = _by_address(edition)
    if ends[0] not in index or ends[-1] not in index:
        return None
    return index[ends[0]], index[ends[-1]] + 1


def cause(got: pa.OfEdition, siglum: str, edition: str, a: int, b: int, reading: str, at: str,
          spots: dict, near: list) -> str:
    """Why a note of today on the words `a`–`b` of the base (from 0) is not among the new ones."""
    says = {'igual' if p in got.agree else (got.quiet.get(p) or {}).get(siglum) for p in range(a + 1, b + 1)}
    if says == {'igual'}:
        return 'la edición lee ahí lo mismo que la base'
    if 'fuera' in says:
        return 'fuera del texto de la edición'
    if not reading and any(r and x <= a and b <= y and y - x > b - a for x, y, r in near):
        return 'dentro de una lectura más larga'
    if not reading:
        return {frozenset({'abbr.'}): 'silencio por abreviatura, hoy omisión'}.get(
            frozenset(says), 'la edición tiene texto ahí' if 'om.' not in says else 'omisión de otra extensión')
    there = _printed_at(edition, at)
    words = pw.stream(edition).words
    if 'abbr.' in says:
        cut = there and any(pa.prepare([words[k]], edition).cut for k in range(*there)) \
            or _plain(reading)[-1:] and pm.fold(_plain(reading)[-1]).endswith('paca')
        if cut:
            return 'palabra cortada, hoy dada como lectura'
    mine = {p for k in range(*there) for p in spots.get(k, ())} if there else set()
    if mine & set(range(a + 1, b + 1)):
        return 'mismo lugar, otra extensión'
    if mine:
        return 'sus palabras responden a otras de la base'
    if 'abbr.' in says:
        return 'abreviatura de la edición'
    if not there:                        # the XML does not say which words they are
        return 'mismo lugar, otra extensión' if any(r for _, _, r in near) else 'ahora omisión'
    return 'sus palabras son un añadido en otra nota' if any(
        first <= there[0] < end for first, end in spots['notes']) else 'sus palabras no están en ninguna nota'


def compare(got: pa.OfEdition, base: list, old: list, siglum: str, edition: str) -> tuple:
    """`(counts, what is lost)` of the notes of one edition over one unit."""
    count, lost = collections.Counter(), []
    cover, omitted, short, same, begun = collections.defaultdict(list), set(), set(), set(), set()
    spots = collections.defaultdict(list)
    for p, k in got.place.items():
        spots[k].append(p)
    index, spots['notes'] = _by_address(edition), []
    for v in got.variants:
        a, b, r = v.position - len(v.base.split()), v.position, v.readings[siglum]
        for p in range(a, b):
            cover[p].append((a, b, r))
        if r:
            same.add((a, b, *_plain(r)))
            begun.add((a, *_plain(r)))
            address = v.address[siglum]
            spots['notes'].append((index[address['start']], index[address['end']] + 1))
        else:
            (short if v.silent(siglum) == 'abbr.' else omitted).update(range(a, b))
    limit, told = len(base), set()
    for end, lemma, reading, silence, reliable, full, at in old:
        a, end = (end - len(lemma.split()), end) if lemma else (end, end + 1)
        kind = 'silencio' if not reading else 'en full' if full else 'lectura'
        span = range(a, end)
        told.update(span)
        assert lemma is None or base[a:end] == lemma.split(), (siglum, end, lemma)
        outcome = None
        if not reading:
            n = sum(p in omitted for p in span)
            outcome = 'igual' if n == len(span) else 'en parte' if n else \
                None if not all(p in short for p in span) else 'abreviatura' if lemma else 'igual'
        elif (a, end, *_plain(reading)) in same or not lemma and (a, *_plain(reading)) in begun:
            outcome = 'igual'
        elif all(p in short for p in span):
            outcome = 'abreviatura'
        near = sorted({x for p in span for x in cover.get(p, ())})
        if outcome is None and reading:
            low, high = min([a] + [x[0] for x in near]), max([end] + [x[1] for x in near])
            text, q = [], low
            for x in near:
                text += base[q:x[0]] + _plain(x[2])
                q = x[1]
            text += base[q:high]
            if ''.join(_plain(' '.join(text))) == ''.join(
                    _plain(' '.join(base[low:a])) + _plain(reading) + _plain(' '.join(base[end:high]))):
                outcome = 'mismo texto'
        if outcome is None:
            outcome = 'cambiada' if near else 'igual a la base'
        trust = 'fiable' if reliable else 'no fiable'
        count[f'hoy|{siglum}|{kind}|{trust}|{outcome}'] += 1
        if reliable and outcome not in KEPT:
            why = cause(got, siglum, edition, a, end, reading, at, spots, near)
            count[f'causa|{siglum}|{kind}|{why}'] += 1
            now = ' ; '.join(f'{" ".join(base[x:y])} → {r or "·"}' for x, y, r in near)
            lost.append((siglum, kind, why, a + 1, end, at, ' '.join(base[max(0, a - 5):a]), ' '.join(base[a:end]),
                         reading or silence, ' '.join(base[end:end + 5]), now if len(now) < 400 else now[:400] + '…'))
    for v in got.variants:
        a, b, r = v.position - len(v.base.split()), v.position, v.readings[siglum]
        kind = ('silencio ' + v.silent(siglum)) if not r else 'en full' if siglum in v.complete else 'lectura'
        where = 'nota hoy en sus palabras' if any(p in told for p in range(a, b)) else 'sin nota hoy'
        count[f'nuevas|{siglum}|{kind}|{where}'] += 1
        count[f'palabras|{siglum}|{kind}'] += len(r.split()) if r else b - a
    count[f'acuerdo|{siglum}|palabras de la base'] = limit
    count[f'acuerdo|{siglum}|iguales'] = len(got.agree)
    return count, lost


# ─────────────────────────────────────────────── exchanges of conditions
_CONDITION = re.compile(rf'(na|no)?({pm._ALT})(?:pac|pure|$)')

_FORMULA = re.compile(rf'(?:na|no)?(?:{pm._ALT})pacay(?:a|ena|o)$')


def _condition(word: str) -> str:
    m = _CONDITION.match(pm.fold(word))
    return (m[1] or '') + m[2] if m else ''


def exchanges(got: pa.OfEdition, base: list, siglum: str) -> list:
    """`[(place of the first, of the second, condition of each in the base)]`: two neighbouring
    formulas of the base where the edition has the condition of the other.
    On the open bench it finds what is planted (`tests/test_patthana_align.py`)."""
    reads = {}                           # base word → the condition the edition has for it
    for v in got.variants:
        r = v.readings[siglum]
        if not r:
            continue
        a = v.position - len(v.base.split())
        mine = [(p, _condition(base[p])) for p in range(a, v.position) if _condition(base[p])]
        its = [c for c in map(_condition, re.sub(r'\b(na|no) ', r'\1', r).split()) if c]
        if len(mine) == len(its):
            reads.update({p: c for (p, _), c in zip(mine, its)})
    formulas = [p for p, w in enumerate(base) if _FORMULA.match(pm.fold(w))]
    out, used = [], set()
    for p, q in zip(formulas, formulas[1:]):
        x, y = _condition(base[p]), _condition(base[q])
        if x != y and q - p <= NEAR and p not in used and reads.get(p) == y and reads.get(q) == x:
            used.update((p, q))
            out.append((p, q, x, y))
    return out


# ─────────────────────────────────────────────── the counts of Eᵉ by initials
_VALUE = {pm.fold(w): str(n) for w, n in {
    'ekaṃ': 1, 'dve': 2, 'tīṇi': 3, 'cattāri': 4, 'pañca': 5, 'cha': 6, 'satta': 7, 'aṭṭha': 8, 'nava': 9,
    'dasa': 10, 'ekādasa': 11, 'dvādasa': 12, 'bārasa': 12, 'terasa': 13, 'cuddasa': 14, 'pannarasa': 15,
    'soḷasa': 16, 'sattarasa': 17, 'aṭṭhārasa': 18, 'ekūnavīsa': 19, 'vīsa': 20, 'ekavīsa': 21,
    'dvāvīsa': 22, 'bāvīsa': 22, 'tevīsa': 23, 'catuvīsa': 24, 'pañcavīsa': 25}.items()}


def initials(unit: str) -> tuple:
    """`(counts, those that differ)` of the counts by initials of Eᵉ against the base's words they are
    set against."""
    count, rows = collections.Counter(), []
    for s in pw.sections(unit):
        if 'ausente' in s['pts']:
            continue
        said, first, _ = pa.given(s, 'pts')
        b, t, path = pa.align(pw.text_of(s, 'vri').split(), said, 'pts')
        against = {k: b.text[p:q] for _, p, q, u, v in path for k in range(u, v)}
        for k, raw in enumerate(t.raw):
            got = pm._initials(said, raw)
            if not got or got[0] != 'count':
                continue
            mine = against.get(k, ())
            number = _VALUE.get(pm.fold(mine[-1])) if len(mine) == 2 else None
            its = re.sub(r'\D', '', said[raw + 1])
            outcome = 'sin cuenta de la base enfrente' if number is None else 'el mismo' if number == its else \
                'el mismo, con el número de una nota pegado' if len(its) > 1 and its[:-1] == number else 'otro'
            count[f'cuentas por iniciales|{outcome}'] += 1
            if outcome == 'otro':
                rows.append((unit, s['id'], pw.stream('pts').place(first[raw]), said[raw], its, ' '.join(mine), number))
    return count, rows


# ─────────────────────────────────────────────── the editions
_OLD: dict = {}


def in_edition(job: tuple) -> dict:
    unit, edition = job
    t0, siglum = time.process_time(), SIGLA[edition]
    base = [x for s in pw.sections(unit) for x in pa.prepare(pw.text_of(s, 'vri').split(), 'vri').text]
    got = pa.of_edition(unit, edition)
    count, lost = compare(got, base, _OLD.get((unit, siglum), []), siglum, edition)
    for what, n in got.counts.items():
        count[f'apartado|{siglum}|{what}'] += n
    swapped = exchanges(got, base, siglum)
    count[f'intercambios|{siglum}'] = len(swapped)
    where, rows = pa._where(edition), []
    for p, q, x, y in swapped:
        at = got.place.get(p + 1)
        rows.append((unit, siglum, p + 1, q + 1, x, y, where.sheet[at] if at is not None else '',
                     ' '.join(base[max(0, p - 6):q + 2])))
    own = []
    if edition == 'pts':
        more, own = initials(unit)
        count.update(more)
    return {'job': job, 'count': count, 'initials': own, 'lost': [(unit, *r) for r in lost], 'exchanges': rows,
            'seconds': time.process_time() - t0,
            'MB': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024}


def _nested(count: dict) -> dict:
    out: dict = {}
    for k in sorted(count):
        *path, leaf = k.split('|')
        at = out
        for x in path:
            at = at.setdefault(x, {})
        at[leaf] = count[k]
    return out


def run_editions(processes: int) -> dict:
    global _OLD
    _OLD, sums = published()
    sections = pw.load()['secciones']
    size = collections.Counter()
    for s in sections:
        for e in pa.EDITIONS:
            size[s['unidad'], e] += s[e].get('palabras', 0)
    for e in ('vri', *pa.EDITIONS):      # read once, before the processes part
        pw.stream(e)
    for e in pa.EDITIONS:
        _by_address(e)
    pp.text(0, 0)
    got = {}
    with multiprocessing.get_context('fork').Pool(processes) as pool:
        for r in pool.imap_unordered(in_edition, sorted((j for j in size if size[j]), key=lambda j: -size[j])):
            got[r['job']] = r
    total = collections.Counter()
    for r in got.values():
        total.update(r['count'])
    order = {u: k for k, u in enumerate(dict.fromkeys(s['unidad'] for s in sections))}
    jobs = sorted(got, key=lambda j: (order[j[0]], pa.EDITIONS.index(j[1])))
    missing = sorted(k for k in _OLD if k not in {(u, SIGLA[e]) for u, e in got})
    out = {'xml sha256': sums, 'published notes in no unit collated here': {
        ' '.join(k): len(_OLD[k]) for k in missing}, **_nested(total)}
    out['perdidas sha256'] = _write_rows('patthana_perdidas.tsv.gz', (
        'unit', 'edition', 'kind', 'cause', 'from', 'to', 'at', 'before', 'lemma', 'today', 'after', 'now'),
        [x for j in jobs for x in got[j]['lost']])
    out['intercambios sha256'] = _write_rows('patthana_intercambios.tsv', (
        'unit', 'edition', 'first', 'second', 'base first', 'base second', 'page', 'base text'),
        [x for j in jobs for x in got[j]['exchanges']])
    out['cuentas distintas sha256'] = _write_rows('patthana_cuentas_pts.tsv', (
        'unit', 'section', 'line', 'printed', 'number', 'base', 'its number'),
        [x for j in jobs for x in got[j]['initials']])
    _write_json('patthana_alineador.json', out)
    print(f'{sum(r["seconds"] for r in got.values()):.0f} s of CPU, {max(r["MB"] for r in got.values())} MB at most')
    return {k: out[k] for k in ('hoy', 'causa', 'intercambios', 'apartado', 'cuentas por iniciales')}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--banco', action='store_true')
    ap.add_argument('--reservado', action='store_true')
    ap.add_argument('--ediciones', action='store_true')
    ap.add_argument('--procesos', type=int, default=min(3, multiprocessing.cpu_count()))
    a = ap.parse_args()
    if not a.banco and not a.reservado and not a.ediciones:
        ap.error('--banco, --reservado or --ediciones')
    for wanted, job in ((a.banco, run_bench), (a.reservado, lambda n: run_bench(n, 'reservado')), (a.ediciones, run_editions)):
        if wanted:
            t0 = time.time()
            print(json.dumps(job(a.procesos), ensure_ascii=False, indent=1))
            print(f'{time.time() - t0:.0f} s')


if __name__ == '__main__':
    main()
