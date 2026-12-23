"""What the sites the published XML does not cover are (step 1 of making the three coverage
measures converge; Jorge, 2026-11-28: «haz los tres pasos, empezando por el 1»).

`measure_coverage_bound` counts as a site every non-equal block between the base and a witness
(minus the declared identities) and as covered the sites a published claim touches.  Recall is
T / (T + (1 − p)·U), where U are the uncovered sites and p the share of them that are not
readings the XML should carry by its own written rules.  This classifies **every** uncovered
site of the same 60-unit PPS sample, mechanically, in this order (first that applies). Since
2026-12-06 each edition's figure uses its own 60 units, drawn from those that collate it
(`measure_coverage_bound.witness_frame`); the pooled figure keeps the common sample:

  grafía por regla        the form rule's spelling pairs, doubled consonant, `vya`/`bya`
                          (already out of S in `measure_coverage_bound`; listed, not counted)
  idéntica (lista)        `collate.same_reading`: identical by Jorge's list (word division,
                          `ṃy`/`ññ`, final `m`, separated `ti`…) — noise S should not hold
  sandhi (canónica…)      `collate.canonical_sandhi` equal: the niggahīta before a vowel, nasals
                          at word ends — what the collation undoes as sandhi before comparing
  rótulo o colofón        the base or the witness words are a heading, a colophon or a closing
                          ordinal (word patterns; `collated` sets these aside, «TITULOS_APARTE»
                          and the closing-ordinal rule)
  in full                 the witness carries words within 3 words of the base's abbreviation mark
                          (the XML writes no `in full`: no route demonstrates it)
  abreviación del testigo the witness prints an abbreviation mark at the site and lacks base
                          words (the XML writes one `inserts …pe…` at the mark, not one per site)
  borde de ventana        witness surplus within 10 base words of the unit's edge
  elisión                 `collated.is_elision` (the XML's elision rule)
  unión                   `collated.only_juncture` (the XML's union/division rule)
  nota vecina             a published claim of the same witness within 3 base words (difflib
                          and the collation cut the same difference at different words)
  apartada por el filtro  the collation composed a note of that witness there (the cached
                          record) and the XML's filters set it aside: a real loss of the filter
  sin nota compuesta      nothing above: the collation composed nothing of that witness there

The first nine are not losses of the XML under its rules; the last two are.  They are tried in
this order except that `elisión` and `unión` come before `in full`, and `apartada por el
filtro` before `rótulo o colofón`, `borde de ventana` and `nota vecina` (2026-12-11): a note composed on the site and set aside is a loss
whatever stands near it.

**Titles are no sites, covered or not** (Jorge, 2026-12-23). Since 2026-12-22 the XML does not
publish titles, labels and closings as variants (`collated.HEADINGS_NOT_VARIANTS`), and each one
set aside by that rule counted as a loss: Mᵉ, which writes the titles as bare stems, fell from
49.9 % to 17.9 % in the new style with its readings of the text untouched. Left out are the sites
whose base words are all headings of the VRI (`title_words`), and those a reading set aside as a
title touches (`title_reasons`).  Weighted as the
coverage estimate (each site 1/words of its unit), 95 % intervals by a bootstrap over units.
Writes `var/investigacion/uncovered-sites.tsv` (every site, with its context) and
`research/precision/uncovered_sites.json`.  Named `measure_`: outside the collation
fingerprint.  Recollates nothing.

    python -m foureditions.research.precision.measure_uncovered_sites
    python -m foureditions.research.precision.measure_uncovered_sites --new-style

`--new-style` measures `build/collated/tipitaka-new_style` (`apparatus.xml_notes_new_style`) on its
own universe (Jorge, 2026-12-13: «también bajaría el universo de las lecturas»): a site whose two
sides differ only in what that style does not owe (`OUTSIDE`: spelling, sandhi, word division,
nasals; `kind_of`, the style's own rule) is no site, **covered or not**. Covered are the sites a
reading kept in that XML touches. A reading set aside as unverified stays a loss. It writes
`uncovered_sites.new_style.json` and `uncovered-sites.new_style.tsv`; its figure and the other are
shares of different universes.
"""
from __future__ import annotations

import csv
import difflib
import functools
import glob
import json
import os
import pickle
import random
import re
import sys

from foureditions.config.runtime import workspace_root
from foureditions.research.precision import measure_coverage_bound as cb

ROOT = workspace_root()
OUT_TSV = os.path.join(ROOT, 'var', 'investigacion', 'uncovered-sites.tsv')
OUT_JSON = os.path.join(ROOT, 'research', 'precision', 'uncovered_sites.json')
NOISE = ('idéntica (lista)', 'sandhi (canónica del cotejo)', 'rótulo o colofón', 'in full', 'abreviación del testigo',
         'borde de ventana', 'elisión', 'unión', 'nota vecina')
LOSS = ('apartada por el filtro', 'sin nota compuesta')
NEW_STYLE = 'tipitaka-new_style'
HEADING = re.compile(
    r'(niṭṭhit|suttaṃ$|suttanta[ṃ]?$|vaggo$|vaggassa|vaggaṃ$|uddān|pāḷi$|pāli$|^namo$|^tassa$'
    r'|sikkhāpad|kaṇḍaṃ$|kaṇḍo$|kathā$|nipāto$|paṇṇāsakaṃ$|saṃyuttaṃ$|pāḷiyā$|^bhagavato$|^arahato$'
    r'|^sammāsambuddhassa$|^paṭhamaṃ$|^dutiyaṃ$|^tatiyaṃ$|^catutthaṃ$|^pañcamaṃ$|^chaṭṭhaṃ$'
    r'|^sattamaṃ$|^aṭṭhamaṃ$|^navamaṃ$|^dasamaṃ$|ekādasamaṃ$|dvādasamaṃ$|samattaṃ$|samatto$)')
COLUMNS = ['unit', 'words', 'witness', 'i1', 'i2', 'base', 'reading', 'class', 'context']


def marks_map(text) -> tuple:
    """Collation words of a text and the word indices where an abbreviation mark stood.
    Counted token by token through `collate._for_collation`, checked equal to the whole."""
    from foureditions.alignment import collate as co
    words, marks = [], set()
    for tok in str(text).split():
        if '…' in tok:
            marks.add(len(words))
        words.extend(co._for_collation(tok).split())
    return words, marks


def blocks(base: list, wit: list) -> list:
    """As `measure_coverage_bound.sites`, with the witness coordinates."""
    cb_, cw = [cb.canon(x) for x in base], [cb.canon(x) for x in wit]
    out = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, cb_, cw, autojunk=False).get_opcodes():
        if tag == 'equal' or (tag == 'insert' and (i1 == 0 or i1 == len(base))):
            continue
        if cb.letters(cb_[i1:i2]) == cb.letters(cw[j1:j2]):
            continue
        out.append((i1, i2, j1, j2))
    return out


def near(spans, i1, i2, reach) -> bool:
    return any(a < i2 + reach and b > i1 - reach for a, b in spans)


def outside(lemma: str, reading: str) -> bool:
    """Whether the new style owes nothing for this site (`--new-style`)."""
    from foureditions.apparatus import xml_notes_new_style as ns
    return bool(lemma and reading) and ns.kind_of(lemma, reading) in (ns.SPELLING, ns.JOINING, ns.NASAL)


def kept_notes(notes: dict, xml_dir: str) -> dict:
    """`notes` with the readings the XML of `xml_dir` keeps, and no others."""
    from foureditions.apparatus import unknown
    kept = {}
    for f in glob.glob(os.path.join(xml_dir, '*.mul.xml')):
        with open(f, encoding='utf-16', newline='') as fh:
            for m, a, unit in unknown.notes_of(fh.read()):
                kept[f"{unit}|{a.get('n')}"] = set(re.findall(r'<rdg wit="([^"]+)"', m.group(0)))
    return {k: {**e, 'lecturas': {w: x for w, x in e['lecturas'].items() if w in kept[k]}}
            for k, e in notes.items() if k in kept}


_FILE_OF = {}


@functools.lru_cache(maxsize=4)
def _vri_file(name: str) -> tuple:
    from foureditions.apparatus import collated
    with open(collated._source(name), encoding='utf-16', newline='') as fh:
        raw = fh.read()
    return raw, collated.walk(raw, file=name)


def title_words(uid: str, base: list) -> list:
    """Per base word, whether the VRI's file has it in a heading or as its closing ordinal: what
    `collated.heading_claims` is given. All False when the unit is not placed in its file."""
    from foureditions.apparatus import collated
    if not _FILE_OF:
        _FILE_OF.update({u['id']: f for f in collated.nikaya_files() for u in collated.units_of(f)})
    none = [False] * len(base)
    if uid not in _FILE_OF:
        return none
    raw, flow = _vri_file(_FILE_OF[uid])
    placed = collated.place(flow, base, 0, raw)
    if placed is None:
        return none
    for i, x in placed.items():
        none[i] = collated._in_title(raw, flow[x][2]) or bool(
            collated._ORDINAL_ONLY.match(base[i])
            and collated.closing_ordinal(raw, flow[x][2], base[i]))
    return none


def title_reasons(notes: list) -> dict:
    """`{witness: base positions}` of the readings set aside for being only a title or a label;
    `notes`: `(the note's entry of the sidecar, its first base word, the one after its last)`."""
    from foureditions.apparatus import collated
    out = {}
    for e, a, b in notes:
        for w, x in (e.get('apartan') or {}).items():
            why = (x or {}).get('por') or ''
            if why.startswith(collated.TITULO) or why == collated.MS_HEADING:
                out.setdefault(w, set()).update(range(a, b))
    return out


def only_title(i1: int, i2: int, titles: list, aside: set, is_covered: bool) -> bool:
    """Whether a site is one of titles alone, which the XML does not owe."""
    if i2 > i1 and all(titles[i1:i2]):
        return True
    return not is_covered and any(i in aside for i in (range(i1, i2) if i2 > i1 else (i1 - 1, i1)))


def classify(uid: str, folder: str, notes: dict, new_style: bool = False) -> tuple:
    from foureditions.alignment import collate as co
    from foureditions.apparatus import collated
    _, acta = pickle.load(open(os.path.join(folder, re.sub(r'\W', '_', uid) + '.pkl'), 'rb'))
    base = acta['lema_base']
    n = len(base)
    U = co._units()
    txt = co.texts(U, co.locate(U, uid), {}, sheets={})
    bw, bmarks = marks_map(txt['vri'])
    if bw != base:
        bmarks = set()          # coordinates do not match: no base marks (counted below)
    published, composed, entries = {}, {}, []
    for k, e in notes.items():
        if k.rsplit('|', 1)[0] != uid:
            continue
        note = acta['notas'][e['k']]
        L = max(len((note.get('lema') or '').split()), 1)
        entries.append((e, note['posicion'] - L, note['posicion']))
        for w in e['lecturas']:
            published.setdefault(w, []).append((note['posicion'] - L, note['posicion']))
    for note in acta['notas']:
        L = max(len((note.get('lema') or '').split()), 1)
        for w in note.get('testigos') or {}:
            composed.setdefault(w, []).append((note['posicion'] - L, note['posicion']))
    titles, aside = [False] * n, {}
    if collated.HEADINGS_NOT_VARIANTS:
        titles, aside = title_words(uid, base), title_reasons(entries)
    found = {}
    for w in acta.get('cotejados') or []:
        t = txt.get(cb.KEY.get(w))
        if not t:
            continue
        ww, wmarks = marks_map(t)
        found[w] = (ww, wmarks, blocks(base, ww))
    readings = {}
    for w, (ww, _, bl) in found.items():
        if w in ('Se', 'Ee', 'Ce', 'Ke'):
            for i1, i2, j1, j2 in bl:
                readings.setdefault((i1, i2), {})[w] = ' '.join(ww[j1:j2]).lower()
    editions = [w for w in found if w in ('Se', 'Ee', 'Ce', 'Ke')]
    rows, counts = [], {}
    for w, (ww, wmarks, bl) in found.items():
        pub, comp = published.get(w, []), composed.get(w, [])
        if new_style:
            bl = [(i1, i2, j1, j2) for i1, i2, j1, j2 in bl
                  if not outside(' '.join(base[i1:i2]), ' '.join(ww[j1:j2]))]
        bl = [(i1, i2, j1, j2) for i1, i2, j1, j2 in bl
              if not only_title(i1, i2, titles, aside.get(w, ()), cb.covered((i1, i2), pub))]
        counts[w] = {'S': len(bl), 'T': 0}
        for i1, i2, j1, j2 in bl:
            if cb.covered((i1, i2), pub):
                counts[w]['T'] += 1
                continue
            lem, rd = ' '.join(base[i1:i2]), ' '.join(ww[j1:j2])
            same = readings.get((i1, i2), {})
            cls = None
            if i2 - i1 == 1 and not (len(same) == len(editions) and len(set(same.values())) == 1) \
                    and cb.spelling_by_rule(base[i1], rd, w == 'Ee'):
                cls = 'grafía por regla'
            elif lem and rd and co.same_reading(rd, lem, w):
                cls = 'idéntica (lista)'
            elif lem and rd and co.canonical_sandhi(rd) == co.canonical_sandhi(lem):
                cls = 'sandhi (canónica del cotejo)'
            elif lem and rd and collated.is_elision(lem, rd):
                cls = 'elisión'
            elif lem and rd and collated.only_juncture(lem, rd):
                cls = 'unión'
            elif (j2 - j1) - (i2 - i1) >= 2 and any(abs(i1 - m) <= 3 or abs(i2 - m) <= 3 for m in bmarks):
                cls = 'in full'
            elif (i2 - i1) - (j2 - j1) >= 1 and any(j1 - 1 <= m <= j2 + 1 for m in wmarks):
                cls = 'abreviación del testigo'
            # a note composed on the site itself and set aside is a loss before any rule by
            # position (Jorge, 2026-12-11): in 45 Eᵉ sites judged by hand, 8 of the 9 losses
            # had been taken for a neighbouring note, a heading or the window's edge
            elif near(comp, i1, i2, 0) or (i1 == i2 and near(comp, i1, i1 + 1, 0)):
                cls = 'apartada por el filtro'
            elif any(HEADING.search(x) for x in base[i1:i2] + ww[j1:j2]) and \
                    (not rd or not lem or i2 - i1 <= 3 or j2 - j1 <= 3):
                cls = 'rótulo o colofón'
            elif (i1 < 10 or i2 > n - 10) and (j2 - j1) > (i2 - i1):
                cls = 'borde de ventana'
            elif near(pub, i1, i2, 3):
                cls = 'nota vecina'
            else:
                cls = 'sin nota compuesta'
            ctx = ' '.join(base[max(0, i1 - 4):i1]) + ' [' + lem + '] ' + ' '.join(base[i2:i2 + 4])
            rows.append({'unit': uid, 'words': n, 'witness': w, 'i1': i1, 'i2': i2,
                         'base': lem, 'reading': rd, 'class': cls, 'context': ctx})
    return rows, counts, bw == base


def summarize(units: dict, sample: list) -> dict:
    """Weighted shares (each site 1/words of its unit, each unit as often as drawn)."""
    def tally(us):
        T = Uw = 0.0
        cls = {}
        for u in us:
            d = units[u]
            w = 1.0 / d['words']
            for c in d['counts'].values():
                T += c['T'] * w
            for r in d['rows']:
                if r['class'] == 'grafía por regla':
                    continue
                Uw += w
                cls[r['class']] = cls.get(r['class'], 0.0) + w
        p = sum(cls.get(c, 0.0) for c in NOISE) / Uw if Uw else 0.0
        recall = T / (T + (1 - p) * Uw) if T + Uw else 0.0
        return T, Uw, cls, p, recall
    T, Uw, cls, p, recall = tally(sample)
    a = cls.get('apartada por el filtro', 0.0)
    rnd = random.Random(cb.SEED)
    bs = sorted(tally([rnd.choice(sample) for _ in sample])[3:] for _ in range(2000))
    ps = sorted(x[0] for x in bs)
    rs = sorted(x[1] for x in bs)
    return {'p_noise': p, 'p_noise_95': [ps[49], ps[1949]],
            'recall': recall, 'recall_95': [rs[49], rs[1949]],
            # of the sample's sites with a reading of the witness, the share whose only one
            # was set aside: to set beside `xml_unreliable` (see `xml_readings`)
            'unreliable_site_share': a / (T + a) if T + a else 0.0,
            'shares': {k: v / Uw for k, v in sorted(cls.items(), key=lambda x: -x[1])}}


def xml_readings(xml: str = 'tipitaka-collated') -> dict:
    """Per witness, the published XML's readings: `{'reliable': n, 'unreliable': n}`.

    A check of the classification, not a part of the estimate (Jorge, 2026-12-11): if the
    sample's share of sites read only by an unreliable reading (`unreliable_site_share`)
    is far below the XML's share of unreliable readings, the classes by position may be
    hiding set-aside notes, as they did before 2026-12-11. Readings are not sites (a note
    may cover several sites, and an unreliable reading may stand where no note was due),
    so the two shares need not be equal."""
    rx = re.compile(r'<rdg wit="([^"]+)"([^>]*)>')
    out = {}
    for f in glob.glob(os.path.join(cb.PUBLISHED, xml, '*.mul.xml')):
        raw = open(f, 'rb').read()
        text = raw.decode('utf-16' if raw[:2] in (b'\xff\xfe', b'\xfe\xff') else 'utf-8')
        for wits, rest in rx.findall(text):
            kind = 'unreliable' if 'unreliable="true"' in rest else 'reliable'
            for w in wits.split():
                d = out.setdefault(w, {'reliable': 0, 'unreliable': 0})
                d[kind] += 1
    return out


def _one(task: tuple) -> tuple:
    uid, folder, notes, new_style = task
    return uid, classify(uid, folder, notes, new_style)


def main(argv=None):
    import multiprocessing
    argv = sys.argv[1:] if argv is None else argv
    new_style = '--new-style' in argv
    workers = int(argv[argv.index('--workers') + 1]) if '--workers' in argv else 1
    tag = '.new_style' if new_style else ''
    out_tsv, out_json = (re.sub(r'(\.\w+)$', tag + r'\1', x) for x in (OUT_TSV, OUT_JSON))
    folder, sidecar = cb.published()
    print(f'caché: {folder}\nnotas: {sidecar}', file=sys.stderr, flush=True)
    sizes = cb.frame(folder)
    sample = cb.pps(sizes, 60, cb.SEED)
    # each edition on its own sample of the units that collate it (`cb.witness_frame`)
    samples = {w: cb.pps(cb.witness_frame(folder, w), 60, cb.witness_seed(cb.SEED, w))
               for w in cb.KEY}
    notes = json.load(open(sidecar))
    if new_style:
        notes = kept_notes(notes, os.path.join(cb.PUBLISHED, NEW_STYLE))
    by_unit = {}
    for k, e in notes.items():
        by_unit.setdefault(k.rsplit('|', 1)[0], {})[k] = e
    wanted = list(dict.fromkeys(sample + [u for s_ in samples.values() for u in s_]))
    # the largest first: one left for the end would keep a single worker busy
    tasks = [(u, folder, by_unit.get(u, {}), new_style) for u in sorted(wanted, key=lambda u: -sizes[u])]
    got = {}
    with multiprocessing.get_context('fork').Pool(workers) as pool:
        for u, found in pool.imap_unordered(_one, tasks):
            got[u] = found
            print(f'{len(got)}/{len(tasks)} {u}', file=sys.stderr, flush=True)
    units = {u: {'words': sizes[u], 'rows': got[u][0], 'counts': got[u][1], 'marks_ok': got[u][2]}
             for u in wanted}
    os.makedirs(os.path.dirname(out_tsv), exist_ok=True)
    with open(out_tsv, 'w', newline='', encoding='utf-8') as fh:
        wr = csv.DictWriter(fh, COLUMNS, delimiter='\t')
        wr.writeheader()
        for u in units.values():
            wr.writerows(u['rows'])
    res = {'sample': sample, 'samples': samples,
           'units_without_base_marks': [u for u, d in units.items() if not d['marks_ok']],
           'all': summarize(units, sample), 'by_witness': {}}
    for w in cb.KEY:
        if not samples[w]:
            continue
        sub = {u: {'words': d['words'], 'counts': {w: d['counts'][w]} if w in d['counts'] else {},
                   'rows': [r for r in d['rows'] if r['witness'] == w]} for u, d in units.items()}
        res['by_witness'][w] = summarize(sub, samples[w])
    xml = xml_readings(NEW_STYLE if new_style else 'tipitaka-collated')
    for w, d in res['by_witness'].items():
        x = xml.get(w) or {}
        n = x.get('reliable', 0) + x.get('unreliable', 0)
        d['xml_readings'] = x
        d['xml_unreliable'] = x.get('unreliable', 0) / n if n else 0.0
    tot = {k: sum(x.get(k, 0) for x in xml.values()) for k in ('reliable', 'unreliable')}
    res['all']['xml_readings'] = tot
    res['all']['xml_unreliable'] = tot['unreliable'] / max(1, sum(tot.values()))
    os.makedirs(os.path.dirname(out_json), exist_ok=True)
    json.dump(res, open(out_json, 'w'), ensure_ascii=False, indent=1)
    print(json.dumps({k: res[k] for k in ('units_without_base_marks', 'all', 'by_witness')},
                     ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
