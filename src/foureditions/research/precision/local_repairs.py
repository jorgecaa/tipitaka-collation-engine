"""The two local repairs of the losses of 2026-11-26 as prototypes that nothing else uses
(`var/regresiones-2026-11-26/cierre-104.json`: «fusión» and «desalineadas · exención de
adición»). They stand in for the collation's steps inside a `with`; the regeneration does not
import them, and each one is measured on its own (`measure_local_repairs.py`).

**The fusion keeps both cells.** `collate._coherence` merges two one-word entries when a
witness reads one word for both, and keeps only the first cell's readings: the other
witnesses' readings of the second word are erased (Ja 271: Sᵉ and Kᵉ `pivitvā`, Eᵉ `pītvā`
under `pitvā`, lost when Cᵉ's `yampītvā` fused `yaṃ pitvā`). Here the merged entry carries the
correspondences of both cells: over the two words, each witness reads its reading where it
had one and the base's word where it did not, as the composition does with notes that
overlap (`tex._merge`). What cannot be said that way is counted in the report, not
overwritten: a witness silent on one word only, or with a reading on both.

**The exemption of the misalignment filter by the witness's own evidence.** The filter
removes a reading with two or more words than its lemma unless CollateX had put the extra
words in rows without base (an «addition»). Whether it does depends on the other witnesses:
with the four editions reading `sovaṇṇamaye ca pāsāde` for `sovaṇṇamayapāsāde`, CollateX keeps
the three words in the base word's cell and the exemption is gone, though no edition changed
its text (Ja 506). Here the exemption asks the witness: is its reading the lemma's word cut
in two —the first and the last word are the two halves of the lemma, by `_merge` read
backwards— with a few words inserted between, and does the witness go on in step with the
base on its next words?
"""
import contextlib
import dataclasses

from foureditions.alignment import collate as co

#: words a reading may insert between the two halves of the lemma (composition prints up to three)
INSERTED = 3
FUSION = 'coherencia: fusión con las dos celdas'
ONE_WORD_SILENCE = 'coherencia: fusión con silencio en una sola palabra'
TWO_READINGS = 'coherencia: fusión con lectura en las dos palabras'
NOT_ADJACENT = 'coherencia: fusión de palabras no contiguas (sin reparar)'
EXEMPT = 'exención de desalineadas por división del lema'
NOT_READING_ON = 'división del lema sin continuación de la base (sin eximir)'


def _sigla(*dicts):
    out = []
    for d in dicts:
        out += [s for s in (d or {}) if s not in out]
    return out


def _union(*tuples):
    out = []
    for t in tuples:
        out += [s for s in (t or ()) if s not in out]
    return tuple(out)


def fused_entry(v, w, report):
    """One entry over `v.base` and `w.base` with the correspondences of both cells, when a
    witness reads one word for both adjacent base words; `None` otherwise."""
    a, b = v.base.strip(), w.base.strip()
    if len(a.split()) != 1 or len(b.split()) != 1:
        return None
    fused = _fusing_witness(v, w, a, b)
    if fused is None:
        return None
    who, said = fused
    if w.position != v.position + 1:
        # not two adjoining words: as today (its lemma is not in the text, and the composition
        # drops it), counted: left apart, the second entry would print a false omission
        report[NOT_ADJACENT] = report.get(NOT_ADJACENT, 0) + 1
        return dataclasses.replace(w if (v.readings or {})[who] == '' else v,
                                   base=f'{a} {b}', position=max(v.position, w.position),
                                   readings=(w if (v.readings or {})[who] == '' else v).readings, lectura=None)
    readings, page, address, conflicted = {}, {}, {}, []
    for s in _sigla(v.readings, w.readings):
        rv, rw = (v.readings or {}).get(s), (w.readings or {}).get(s)
        if s == who:
            readings[s] = said
        else:
            parts = []
            if rv:
                parts.append(rv)
            elif rv is None:
                parts.append(a)
            if rw:
                parts.append(rw)
            elif rw is None:
                parts.append(b)
            if ' '.join(parts) != f'{a} {b}':
                readings[s] = ' '.join(parts)
        if rv == '' or rw == '' or (rv and rw):
            conflicted.append(s)
        for s2, d in ((s, v.page), (s, w.page)):
            if d and s2 in d:
                page[s] = d[s]
        address[s] = _span((v.address or {}).get(s), (w.address or {}).get(s), rv, rw)
    for kind, sigla in ((ONE_WORD_SILENCE, [s for s in conflicted
                                            if '' in ((v.readings or {}).get(s), (w.readings or {}).get(s))]),
                        (TWO_READINGS, [s for s in conflicted
                                        if (v.readings or {}).get(s) and (w.readings or {}).get(s)])):
        if sigla:
            report.setdefault(kind, {}).setdefault(who, []).extend(sigla)
    report[FUSION] = report.get(FUSION, 0) + 1
    return dataclasses.replace(
        v, position=w.position, base=f'{a} {b}', readings=readings, lectura=None,
        abbreviate=_union(v.abbreviate, w.abbreviate), always=(), reach=(),
        complete=_union(v.complete, w.complete), mark=_union(v.mark, w.mark),
        page=page or None, address=address or None, concord=(), concord_page=None, quiet=None, run=False)


def _fusing_witness(v, w, a, b):
    """`(witness, what it reads)` when it is silent on one word and reads one word for both,
    as `_coherence` decides, or `None`."""
    for t, reading in (v.readings or {}).items():
        si = (w.readings or {}).get(t)
        if reading == '' and si and co._merge(a, b, si):
            return t, si
        if reading and si == '' and co._merge(a, b, reading):
            return t, reading
    return None


def _span(first, second, rv, rw):
    """Word address of a reading made of two: from the start of the first to the end of the
    second; the one there is when the witness had a reading on one word only."""
    if first is None:
        return second
    if second is None or not rw:
        return first
    if not rv:
        return second
    if isinstance(first, dict) and isinstance(second, dict) and 'start' in first and 'end' in second:
        return {**first, 'end': second['end']}
    return first


def coherence_with_both_cells(original):
    """`collate._coherence` with a fusion that keeps the correspondences of both cells
    (`original`: the step as it is, for what it does besides fusing)."""
    def coherence(vs, report=None):
        report = {} if report is None else report
        merge = co._merge
        co._merge = lambda *args: False          # (a) off here: done below; (b) as it is
        try:
            vs = original(vs, report)
        finally:
            co._merge = merge
        return _fuse_in_order(vs, report)
    return coherence


def _fuse_in_order(vs, report):
    out, k = [], 0
    while k < len(vs):
        fused = fused_entry(vs[k], vs[k + 1], report) if k + 1 < len(vs) else None
        if fused is None:
            out.append(vs[k])
            k += 1
        else:
            out.append(fused)
            k += 2
    return out


def divided_lemma(base, reading):
    """Is `reading` the one word `base` cut in two, with up to `INSERTED` words between?"""
    pieces = reading.split()
    return len(base.split()) == 1 and 3 <= len(pieces) <= 2 + INSERTED \
        and co._merge(pieces[0], pieces[-1], base)


def reads_on(following, j, jb):
    """Does the witness go on in step with the base —as many words as it on its next words?—
    in whatever spelling (Eᵉ reads `veluriyaphalakatthate` for `veḷuriyaphalakatthate`): the
    evidence is that it is not silent or in excess there, where the words it seems to add
    could have come from."""
    return bool(str(following[j])) and len(str(following[j]).split()) == len(str(following[jb]).split())


def _exempt_by_the_witness(additions):
    """`collate._additions`, adding to its additions the readings that are the lemma divided
    in two, when the witness reads the base on the next word."""
    def wrapped(rows, jb, witnesses, shift, primero, postrero, marcas, report, con_marcas=None):
        añadidas, completas = additions(rows, jb, witnesses, shift, primero, postrero, marcas,
                                        report, con_marcas)
        for i, row in enumerate(rows):
            base = str(row[jb])
            if len(base.split()) != 1:
                continue
            following = next((r for r in rows[i + 1:] if str(r[jb])), None)
            for j, t in enumerate(witnesses):
                if j == jb or (id(row), t) in añadidas or len(str(row[j]).split()) - len(base.split()) < 2 \
                        or not divided_lemma(base, str(row[j])):
                    continue
                if following is None or not reads_on(following, j, jb):
                    report.setdefault(NOT_READING_ON, {}).setdefault(t, []).append((base, str(row[j])))
                    continue
                añadidas.add((id(row), t))
                report.setdefault(EXEMPT, {}).setdefault(t, []).append((base, str(row[j])))
        return añadidas, completas
    return wrapped


@contextlib.contextmanager
def fusion_repair():
    """The collation fuses keeping both cells."""
    original = co._coherence
    co._coherence = coherence_with_both_cells(original)
    try:
        yield
    finally:
        co._coherence = original


@contextlib.contextmanager
def exemption_repair():
    """The misalignment filter exempts by the witness's own evidence."""
    original = co._additions
    co._additions = _exempt_by_the_witness(original)
    try:
        yield
    finally:
        co._additions = original
