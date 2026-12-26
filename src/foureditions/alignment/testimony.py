#!/usr/bin/env python3
# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""testimonio — what each edition declares in ITS apparatus, placed in the base.

    python3 testimonio.py "MN 14"

The apparatus `collate` builds says **what the four editions print**.
This module brings the other half: **what each one declares of the others in its
own critical apparatus**. They are two different things: `Cᵉ` prints *vyāpādo* (that the
collation sees) and also notes at the foot that the Burmese reads *byāpādo* (that it says
itself).

**And they are two things NOT composed together** (Jorge, 2026-08-17): the critical
edition delivers the four principal editions, so this does not go onto the
page. What does go onto the page is a similar case and not this one: an
edition's declaration about another carries inside it a witness that is not one of
the four —manuscripts, regional sub-editions, commentaries—, and that way one witness too many
slipped into the foot. The datum lives here whole, which is where it is
consulted and where it is measured; what was withdrawn is its composition in `tex.py`.

The siglum is nested, with the notation of `siglas`: **`CᵉBᵉ`** = "the Burmese,
as the Jayanti declares it". The outer one is who says it and the inner one who
reads, and that is why `split()` has to be able to undo it.

WHAT APPARATUS EACH ONE HAS
    Cᵉ  Buddha Jayanti   25,732 notes · the only one declaring about the other three
    Sᵉ  Syāmaraṭṭha      22,798 notes · already placed by the edition itself
    Bᵉ  VRI              its apparatus, poorer and only towards the PTS
    Eᵉ  PTS              it has footnotes, but they are NOT analysed into sigla;
                         this module does not bring them and does not pretend they do not exist

THE TRAP OF THIS MODULE, which is the one this project has documented three
times: **the positions of the notes are counted in one text and used in
another**. `Page.apparatus` numbers words of the *clean* body; the collation works
on `_for_collation(pn.normalize(...))`, which removes peyyāla marks,
punctuation and digits. Per page they usually agree; across a window they
drift apart 3.2 %, some twenty words, enough for every measurement to come out
meaningless. Here the position of each note is **reconverted**: the
prefix of the clean body up to the annotated word is taken and exactly the
same path the text followed when collated is applied to it. There is no shortcut.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.alignment.testimony')

import cython                     # its records are C types when compiled (`cython.cclass`)
from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import sys
from dataclasses import dataclass, replace

import re

from foureditions.sources import bjt as _bjt
from foureditions.alignment import collate as C
from foureditions.alignment import pali_norm as pn
from foureditions.sources import pts as _pts
from foureditions.sources import se as _se
from foureditions.apparatus import sigla as siglas
from foureditions.sources import vri as _vri

# Those with an apparatus analysed into sigla. The PTS is not there: its footnotes
# exist and have not been analysed, and bringing them by halves would be worse than not bringing them.
WITH_APPARATUS = ('bjt', 'se', 'vri')


@cython.cclass
@dataclass(frozen=True)
class Declaration:
    """A note of an edition's apparatus, placed in words of the base."""
    declare: str                   # who says it: 'bjt' | 'se' | 'vri'
    position: int                  # word of the base (0-based), or -1 if it does not fall
    annotated: str                   # the word of the base it falls on
    #: What the witness reads, **already normalised** by `pali_norm.lectura` with the
    #: notation of whoever declares it ('' = declares absence). Never raw: it is
    #: the same notation `annotated` is in, so both sides of the
    #: entry are comparable and whoever prints it does not have to normalise anything.
    lectura: str
    siglas: tuple                  # ('CᵉBᵉ', 'CᵉSᵉ') already nested
    cita: str                      # where that edition says it

    def __str__(self) -> str:
        que = self.lectura or '(declara que falta)'
        return (f'{self.position:>5}  {self.annotated:<18} '
                f'{" ".join(self.siglas):<16} {que}   [{self.cita}]')


def nest(declara: str, witness: str) -> str:
    """'bjt', 'Bᵉ' → 'CᵉBᵉ'. The outer one says; the inner one reads.

    **Inside an edition's apparatus that edition is not cited** (Jorge,
    2026-08-15): it is redundant. `CᵉCˢ` is written `Cˢ`, because the region
    letter already says which apparatus it comes from — a `Cˢ` is not collated by any other
    route and can only come from the Jayanti. Likewise `SᵉSᵉ`, which says nothing
    `Sᵉ` does not and would suggest two witnesses where there is one. The suffix is kept:
    `Sᵉ-p` is not "the Thai reads X" but "the Thai records that X used to be
    read", which is another kind of reading and not the edition's siglum.

    **The prefix drops where it distinguishes nothing, not always**, and that half is the
    one supporting the rule. `SᵉEᵉ` keeps it because the PTS **is collated
    directly**: without it, in one entry of MN 116 came out `Eᵉ reads
    -ekabuddho` —what the PTS prints— and `Eᵉ reads sabbattha paccekabuddho`
    —what the Thai declares of the PTS—, the same siglum with two readings and
    the reader with nothing to resolve it. Tested by removing it altogether and seen
    on the composed page; with witnesses we do not collate (`Cˢ`, `Bᵐˢ`, `Cᵐˢ`)
    it cannot happen, and in fact 131 of 131 placed declarations in twelve
    units of the four nikāyas fall in that clean case.
    """
    excluded = siglas.of_edition(declara)
    # The region is the first letter, and no siglum carries another capital inside
    # —an invariant `siglas.check` watches and `split()` lives on—, so
    # comparing them is comparing regions.
    if witness[:1] == excluded[:1]:
        return witness
    return excluded + witness


def _sigla_of(declara: str, group) -> tuple:
    """The sigla of a note group, resolved with the glossary of ITS edition.

    Each apparatus has its own and it does not hold for the others: it is the project's
    rule and here is where it would be most easily misapplied, because all three
    call `sī.` things that are similar but not the same.
    """
    if declara == 'se':
        crudas = _se.note_siglum(group)
    else:
        mod = _bjt if declara == 'bjt' else _vri
        crudas = tuple(v[0] for s in group if (v := mod.visual_siglum(s)))
    return tuple(nest(declara, s) for s in crudas)


def _in_coordinates(clean_text: str, notas, edicion: str):
    """(text in collation coordinates, [(position, note)]).

    The conversion lives here. `nota.palabra` counts words of `texto_limpio`;
    what is returned counts them in the text as it reaches the collation.

    **`nota.palabra` counts up to the annotated word INCLUSIVE, it is not its index.** The
    Jayanti prints `anubaddhā{1} honti` and gives `palabra=75` for a note on
    `anubaddhā`, which is at index 74. Subtracting one is not an adjustment: without it
    every declaration is printed on the next word, and measuring it came out
    1 % hits with the example this repository has written as the
    signature of this failure —a note declaring `anubandhā` against a base that
    reads `honti`—. The earlier measurement of this apparatus absorbed it with a
    tolerance of ±2 words; a printed band does not have that slack.
    """
    pal = clean_text.split()
    conversion = C._for_collation(pn.normalize(clean_text, edicion))
    excluded = []
    for note in notas:
        # **The call is not always on the word the note discusses.** The
        # Jayanti glues it to it —`vyāpādo{1}`— and there `palabra - 1` is right; the
        # VRI places it where it suits the sentence, up to seven words
        # after, and that is why its module resolves the site and delivers it in
        # `annotated` (index 0). If it could not resolve it it returns None, and
        # then it falls back to the call — which is what there was before and is right
        # seven times in ten— instead of discarding the note.
        idx = getattr(note, 'annotated', None)
        if idx is None:
            idx = max(0, note.palabra - 1)
        before = ' '.join(pal[:idx])
        pre = C._for_collation(pn.normalize(before, edicion)) if before else ''
        excluded.append((len(pre.split()), note))
    return conversion, excluded


def _pieces(units: list, i: int, edicion: str):
    """[(citation, clean text, [notes])] of the window the collation uses.

    The SAME window as `collate.texts` is walked, not one of its own: if this
    module looked at other pages, its declarations would speak of a text the
    apparatus next door has not collated.
    """
    u = units[i]
    medida = None
    excluded = []
    if edicion == 'bjt':
        pb = C._bjt_page(u)
        if not pb:
            return []
        tope = C.limit('bjt', _measure(units, i))
        end = C._bjt_end(units, i, _measure(units, i))
        if end is None:
            return []
        for f, n in C._bjt_window(units, i, pb, end, tope):
            p = _bjt.page(f, n)
            if p:
                body = _bjt.clean('\n'.join(e.text for e in p.entries
                                              if e.is_body))
                excluded.append((f'{f}:{n}', body, list(p.apparatus or ())))
    elif edicion == 'se':
        ref = (u.get('se') or {}).get('ref') or ''
        r = _se.parse_ref(ref)
        if not r or getattr(r, 'kind', '') != 'page':
            return []
        end = C._until_the_next(units, i, _se_page,
                                    C.limit('pts', _measure(units, i)))
        if end is None:
            end = r.page_no
        for n in range(r.page_no, end + 1):
            p = _se.page(r.volume, n)
            if p:
                excluded.append((f'{ref} p.{n}', _se.clean(p.text),
                              list(p.apparatus or ())))
    else:                                   # vri: by passage, not by page
        for x in C._vri_span(units, i) or ():
            excluded.append((f'{x.file}:{x.number}', x.text,
                          list(x.apparatus or ())))
    return excluded


def _se_page(u: dict):
    """(volume, page) of a unit, to bound the window like the others."""
    r = _se.parse_ref((u.get('se') or {}).get('ref') or '')
    return (r.volume, r.page_no) if r and getattr(r, "kind", "") == "page" else None


def _measure(units: list, i: int) -> int:
    d = pn.document(units[i])
    raw = d.raw or {}
    return max((len((raw.get(e) or '').split()) for e in ('vri', 'se')),
               default=0) or 400


def declarations(units: list, i: int, editions=None, txt: dict = None) -> list:
    """Everything the other editions declare about this unit, in the base.

    Notes without a reading —the editor declaring an absence, «Machasaṃ
    natthi»— are kept with the empty reading: asserting that a witness does NOT carry
    something is a declaration, not a gap.

    `txt` is the same dictionary `collate.texts` already returns —it is passed
    when the caller has it, so as not to compute it again (`PLAN-tex-eficiencia.md`,
    step A); without it, it is asked for here as always.
    """
    base = (txt if txt is not None else C.texts(units, i)).get(C.BASE) or ''
    pw = C._for_collation(base).split()
    if not pw:
        return []
    excluded = []
    for edition in (editions or WITH_APPARATUS):
        if edition == C.BASE:
            continue                        # the base does not declare itself
        chunks, notes, off = [], [], 0
        for citation, body, ns in _pieces(units, i, edition):
            conversion, situadas = _in_coordinates(body, ns, edition)
            notes += [(off + p, n, citation) for p, n in situadas]
            chunks.append(conversion)
            off += len(conversion.split())
        if not notes:
            continue
        # `align(testigo, base)` returns, FOR EACH word of the witness, where
        # it falls in the base. The note comes counted in the witness, so it is indexed
        # that way; if that word has no pair the one next to it is tried before
        # giving it as not placed.
        mapa = C.align(' '.join(chunks).split(), pw)
        for p, note, citation in notes:
            b = None
            for q in (p, p - 1, p + 1):
                if 0 <= q < len(mapa) and mapa[q] is not None:
                    b = mapa[q]
                    break
            for reading, group in (note.readings or ()):
                sg = _sigla_of(edition, group)
                if not sg:
                    continue                # no one to attribute it to: it is kept silent
                # The reading enters NORMALISED, not as it came out of `parse_note`
                # —which returns a literal slice of the note's line—. The
                # lemma next to it (`pw[b]`) already comes through `_for_collation`, so
                # storing the raw reading left the two sides of the
                # entry in different notations: `nājjhagamaṁ` with the Thai
                # niggahīta against `nājjhagamaṃ`, or the capitalised `Hoti`
                # of the Jayanti against an apparatus that works in lower case.
                # Whoever printed it fixed it by hand, and that is reading raw
                # with a net behind (Jorge, 2026-08-13).
                excluded.append(Declaration(
                    edition, b if b is not None else -1,
                    pw[b] if b is not None and b < len(pw) else '',
                    pn.lectura(reading, edition), sg, citation))
    excluded.sort(key=lambda d: (d.position, d.declare))
    return excluded


# ------------------------------------------------------------------ v.l.
# **What each edition records in its own apparatus, without naming the witness**
# (Jorge, 2026-10-07): "they should all go under the umbrella of Ee, something like
# `Eᵉ v.l.`". With that there is no need to attribute —neither each volume's glossary
# of sigla, nor keeping the editor's letter— and the page can say "here the
# apparatus of this edition records a variant".
#
# It is not the same as `declarations`: there the siglum goes nested and says who
# declares it and who reads (`SᵉBᵐˢ`), and that is still not composed. Here the clause does not
# name anyone inside.
VL = {'vri': 'vri-vl', 'pts': 'pts-vl', 'bjt': 'bjt-vl'}

#: From the VRI's apparatus **these two are left out**, and by reading, not by
#: note: one reading can carry several witnesses at once. `pī.` is the PTS —which
#: the page already collates, so its reading is already said—; `syā.` is "Sya" in its
#: apparatus. **Careful with the second**: `vri.py` has it written that `syā.` is the
#: Siamese MANUSCRIPT tradition and not the printed Syāmaraṭṭha —`Sᵐˢ`, never `Sᵉ`—,
#: so excluding it "because the Thai is already on the page" would be the
#: confusion that invalidated the first measurement of that apparatus. It is excluded because
#: it was asked for; the reason is that one and not the other.
VRI_EXCLUDED = ('pī', 'syā')

#: **And from the Cᵉ's apparatus what it declares about the three the
#: page already collates is left out** (Jorge, 2026-10-07: "those that are not of the sixth council, nor
#: thai, nor pts, let them also be included"). The Jayanti is the only one of the
#: four that declares about the other three, and those are 67 % of its readings
#: (17,258 of 25,732): saying them would repeat what the collation already says, and moreover
#: in another's voice. What enters are its own witnesses —the Sinhalese
#: manuscript tradition and the printed Sinhalese editions, 8,474 readings
#: (33 %)— and the editions we do not have, such as the Cambodian and the nāgarī.
BJT_EXCLUDED = ('Bᵉ', 'Sᵉ', 'Eᵉ', 'Cᵉ')


@cython.cclass
@dataclass(frozen=True)
class VlClause:
    """A variant an edition records in its apparatus, placed in the base."""
    edicion: str                   # 'vri' | 'pts'
    position: int                  # base word number (1-based, like Variante)
    lemma: str                      # the base word, in collation form
    lectura: str                   # already normalised; never empty
    cita: str                      # where the edition says it

    def __str__(self) -> str:
        return f'{self.position:>5}  {self.lemma:<18} {self.lectura}   [{self.cita}]'


def vl_clauses(units: list, i: int,
                 editions=('vri', 'pts', 'bjt'), txt: dict = None) -> list:
    """The unit's `v.l.` clauses, placed in base coordinates.

    `txt` is optional —the same dictionary as `collate.texts`—; it is passed
    down to whoever needs it instead of each one asking for it again
    (`PLAN-tex-eficiencia.md`, step A). `_vl_vri` does not need it: it reads the
    VRI's stretch directly through `C._vri_span`.
    """
    excluded = []
    if 'vri' in editions:
        excluded += _vl_vri(units, i)
    if 'pts' in editions:
        excluded += _vl_pts(units, i, txt)
    if 'bjt' in editions:
        excluded += _vl_bjt(units, i, txt)
    if C.BASE != 'vri':
        # **The VRI's clauses come in VRI coordinates.** With another
        # base they have to be carried over, and it is done with the same aligner as those of the
        # PTS: without this, `--edition se` composed with positions of another text —the
        # failure this project has documented three times, and the worst, because
        # it breaks nothing and places each clause on the word next door.
        excluded = _to_base(units, i, excluded, txt)
    excluded.sort(key=lambda c: (c.position, c.edicion, c.lectura))
    return excluded


def _vl_bjt(units: list, i: int, txt: dict = None) -> list:
    """The Buddha Jayanti's apparatus, under the umbrella `Cᵉ v.l.`

    **Here nothing has to be extracted or placed**: `declarations` already carries its
    notes to base words with the same aligner, so what is left is to
    drop those that speak of the three editions the page collates. The Jayanti
    is the only one of the four that declares about the other three —`CᵉBᵉ` the
    Burmese, `CᵉSᵉ` the Thai, `CᵉEᵉ` the PTS—, and those are 67 % of its
    readings: saying them would repeat what the collation already prints.

    What enters are its own witnesses, which the page has by no
    other route: the Sinhalese manuscript tradition (`Cˢ`), the printed Sinhalese
    editions (`Cʰ` Hewawitarana, `Cˢᵐ`… ) and the editions we do not collate —the
    Cambodian, the nāgarī—. A third of its readings, 8,474 of 25,732.
    """
    excluded = []
    for d in declarations(units, i, editions=('bjt',), txt=txt):
        if not d.lectura or d.position < 0:
            continue                    # silence is not composed (yet)
        if any(s.endswith(BJT_EXCLUDED) for s in d.siglas):
            continue
        if _PEYYALA_IN_READING.search(d.lectura):
            continue                    # the abbreviation mark is not a reading
        excluded.append(VlClause('bjt', d.position + 1, d.annotated, d.lectura,
                                d.cita))
    return excluded


def _to_base(units: list, i: int, clauses: list, txt: dict = None) -> list:
    """Carries to the base the clauses counted in another text."""
    txt = txt if txt is not None else C.texts(units, i)
    pw = C._for_collation(txt.get(C.BASE, '')).split()
    vri = C._for_collation(txt.get('vri', '')).split()
    if not pw or not vri:
        return []
    mapa = C.align(vri, pw)
    excluded = []
    for c in clauses:
        if c.edicion != 'vri':
            excluded.append(c)
            continue
        b = None
        for k in (c.position - 1, c.position - 2, c.position):
            if 0 <= k < len(mapa) and mapa[k] is not None:
                b = mapa[k]
                break
        if b is None or b >= len(pw):
            continue
        excluded.append(replace(c, position=b + 1, lemma=pw[b]))
    return excluded


def _vl_vri(units: list, i: int) -> list:
    """The VRI's apparatus, already analysed by `vri.py` —here nothing has to be extracted—.

    The position comes from the stretch's own text: it is counted by prefixes with the
    SAME path the collation followed (`_for_collation`), which is the project's trap no. 1
    and here it would be guaranteed —the stretch carries marks and digits the
    collation does not count—.
    """
    span = C._vri_span(units, i)
    if not span:
        return []
    todas, offs = [], []
    for pair in span:
        offs.append(len(todas))
        todas += pair.text.split()
    excluded = []
    for pair, off in zip(span, offs):
        ws = pair.text.split()
        for note in pair.apparatus:
            # `nota.palabra` counts up to the call INCLUSIVE, it is not an index:
            # without the minus one the note fell on the next word.
            idx = (note.annotated if note.annotated is not None
                   else max(0, note.palabra - 1))
            if not (0 <= idx < len(ws)):
                continue
            position = len(C._for_collation(' '.join(todas[:off + idx + 1])).split())
            lemma = C._for_collation(todas[off + idx])
            if not position or not lemma:
                continue
            for reading, ss in note.readings:
                if not reading or not (set(ss) - set(VRI_EXCLUDED)):
                    continue
                try:
                    limpia = pn.lectura(reading, 'vri')
                except Exception:
                    continue
                if _PEYYALA_IN_READING.search(limpia):
                    continue
                if C._for_collation(limpia) == lemma:
                    continue
                excluded.append(VlClause('vri', position, lemma, limpia,
                                        f'{pair.file}:{pair.number}'))
    return excluded


def _vl_pts(units: list, i: int, txt: dict = None) -> list:
    """The PTS's apparatus, under the umbrella and placed in the base.

    Three steps, and the last is the one that did not exist: the note's call is a
    digit GLUED to the word in the page's raw text; from there it goes to the
    text the page delivers —which no longer carries the calls nor the
    editor's instructions—, and from there to the base by the aligner, which is the
    same path `declarations` uses for the other three.
    """
    u = units[i]
    pg = C._pts_page(u)
    if not pg:
        return []
    txt = txt if txt is not None else C.texts(units, i)
    medida = max(len(txt.get('vri', '').split()), len(txt.get('se', '').split())) \
        or len(txt.get('pts', '').split())
    end = C._until_the_next(units, i, C._pts_page, C.limit('pts', medida), same_start_bounds=False)
    if end is None:
        return []
    book = pg[0]
    limpias, crudas = [], []
    for n in range(pg[1], end + 1):
        p = _pts.page(book, n)
        if p and p.text:
            limpias.append(p)
            crudas.append(_pts.page(book, n, raw=True))
    if not limpias:
        return []
    # The same text `collate.texts` collates: the WHOLE window is normalised
    # and with `libro=`, because in Feer's Saṃyutta `pa` is an abbreviation mark
    # and without saying so its token arrives loose as if it were a word.
    clean = ' '.join(p.text for p in limpias)
    ee = C._for_collation(pn.normalize(clean, 'pts', libro=book)).split()
    pw = C._for_collation(txt.get(C.BASE, '')).split()
    if not ee or not pw:
        return []
    mapa = C.align(ee, pw)
    excluded, off, words = [], 0, clean.split()
    for p, cruda in zip(limpias, crudas):
        if cruda is None:
            continue
        for num, text in apparatus_notes(cruda.apparatus or ''):
            idx = _call_word(cruda.text, p.text, num)
            if idx is None:
                continue
            q = len(C._for_collation(
                pn.normalize(' '.join(words[:off + idx]), 'pts',
                             libro=book)).split())
            b = None
            for k in (q, q - 1, q + 1):
                if 0 <= k < len(mapa) and mapa[k] is not None:
                    b = mapa[k]
                    break
            if b is None or b >= len(pw):
                continue
            for kind, reading in pts_variants(text):
                if kind not in ('lectura', 'añade') or not reading:
                    continue
                try:
                    limpia = pn.lectura(reading, 'pts')
                except Exception:
                    continue
                # **The abbreviation mark is looked for AFTER normalising**: in the
                # raw text the PTS writes it with spaced dots —`ºkā . . . ºkā`—
                # and normalisation brings it to `…pe…`, so checking it before
                # let through the reading `ºkā …pe… ºkā …pe… ºkā`.
                if _PEYYALA_IN_READING.search(limpia):
                    continue
                # **A reading equal to the lemma is not a variant**: it is the editor
                # saying that witness carries what the edition prints
                # —`Si muni.`—, which is an agreement and not a disagreement. Under the
                # umbrella `muni (Eᵉ v.l.)` came out printed over a text that already
                # said `muni`.
                if C._for_collation(limpia) == C._for_collation(pw[b]):
                    continue
                # The citation goes in RESOLVABLE form —`9:178`, book and page— and not
                # as a reader would write it (`DN I 178`): it is not printed, and the
                # reviewer has to be able to go back to that apparatus without guessing anything.
                excluded.append(VlClause('pts', b + 1, pw[b], limpia,
                                        f'{book}:{p.page_no}'))
        off += len(p.text.split())
    return excluded


def _call_word(raw: str, body: str, num: str):
    """Index, in the text the page DELIVERS, of the word carrying the call.

    Two translations, and both are needed: from the call glued in the raw text to
    the word of the text clean of calls, and from there to the delivered text, from which
    the editor's instructions —parentheses in English— that
    `split_editorial` removes have also gone. Counting in one text and using the count in another is the
    failure this project has documented three times.
    """
    m = re.search(r'(?<=[^\W\d_])' + re.escape(num) + r'(?!\d)', raw)
    if not m:
        return None
    i_raw = len(_pts.clean(raw[:m.end()]).split()) - 1
    if i_raw < 0:
        return None
    # the walk: both texts are advanced through and what is left over in the first is what
    # the editorial filter took away
    a, b = _pts.clean(raw).split(), body.split()
    j = 0
    for k, tok in enumerate(a):
        if j < len(b) and tok == b[j]:
            if k == i_raw:
                return j
            j += 1
        elif k == i_raw:
            return None
    return None


#: Words that betray that the clause is no longer a reading. The list is not an
#: English dictionary: it is what is needed so that `M. Ph. M8 add hoti` gives
#: `hoti` and `S1-3 uḍḍito here only` does not give `here only` as a reading.
ENGLISH = set(
    'reads read omitted omit omits adds add always here there with note See Vol MSS '
    'vol see comp ibid ed pp repeat repeats repeated twice once again '
    'supported but and in the of a is are that this it as by for from so all other '
    'same first second third time times before after next has have not no only also '
    'which who when where cf Cf throughout infra supra except'.split())

DECLARATION_VERB = re.compile(r'\b(reads|read|omits|omit|adds|add|inserts|insert|'
                        r'has|have|gives|writes)\b', re.I)
_TOK_SIGLUM = re.compile(r'^(?:[A-Z][A-Za-z]{0,2}\d?(?:-\d)?|MSS?|Comy|Com|Sum|Skt'
                        r'|Tr|Bh|Ms|Gr|Ds)$')
_ROMAN_NUMERAL = re.compile(r'^[ivxlcdm]+$', re.I)
_PE = re.compile(r'^(?:adds?|inserts?)?\s*pe\.?$', re.I)

#: The verbs and fillers with which the PTS opens a note in English, and which cut
#: the reading when they appear inside. They are written here and not derived from
#: `ENGLISH` because that is the list that REJECTS, and this the one that CUTS.
_ENGLISH_VERBS = {
    'puts', 'put', 'text', 'sheet', 'long', 'interruption', 'reappears',
    'probably', 'perhaps', 'should', 'compare', 'reads', 'read', 'adds',
    'inserts', 'omits', 'omitted', 'missing', 'deest', 'against', 'instead',
    'repeats', 'repeated', 'twice'}


def apparatus_notes(apparatus: str) -> list:
    r"""[(number, text)] of a PTS apparatus.

    Notes are numbered and continued by more indented lines; the breaks are
    `\r\n` in the base and **the `\r` was the first defect of the measure**: it left the
    end of every reading outside the Pāli alphabet and the whole AN I fell to 8 %
    for that, not for its notes.

    **And not all volumes number alike**: the Dhp numbers its own `&1`, `&2`
    and the Theragāthā `1,` with a glued comma. Requiring `\d+\s` left those two
    volumes nearly whole out. **The indentation decides**: a numbered line opens
    a note if it is not further indented than the one that opened the previous, which is what separates
    `1 pajahata B.` from a continuation starting with a digit.
    """
    out, n, buf, sangria = [], None, [], None   # indentation of the previous line
    for line in apparatus.replace('\r\n', '\n').replace('\r', '\n').split('\n'):
        # the number can go ALONE on its line —the Dhp writes `&1` and goes on
        # below—, so whatever comes after is optional
        m = re.match(r'^(\s*)(?:&(\d+)|(\d+)[,.]?)(?:\s+(.*))?$', line)
        # **The indentation is compared with the PREVIOUS line**, which is the
        # typographic convention: the continuation is indented more than the line that opens its
        # note. Comparing it with the open note failed as soon as a page's first note
        # came at column zero and the next ones at five —which is how
        # they come—: those after did not open a note and their text went to the first.
        if m and (sangria is None or len(m.group(1)) <= sangria):
            if n is not None:
                out.append((n, ' '.join(buf).strip()))
            n, buf = (m.group(2) or m.group(3)), [m.group(4) or '']
        elif line.strip().startswith('*'):
            if n is not None:
                out.append((n, ' '.join(buf).strip()))
                n, buf = None, []
            out.append(('*', line.strip()))
        elif n is not None:
            buf.append(line.strip())
        if line.strip():
            sangria = len(line) - len(line.lstrip())
    if n is not None:
        out.append((n, ' '.join(buf).strip()))
    return out


#: **Pāli is not written with these letters** (f, w, q, x, z), which is the
#: hint `corrupcion` uses for the same: if they appear, what there is is the
#: English instruction the PTS prints inside the text, or the editor's prose.
_NO_PALI = re.compile(r'[fwqxz]', re.I)


def is_pali(txt: str, limit: int = 6) -> bool:
    """Does the reading look like Pāli and not the editor's prose?"""
    for w in txt.split()[:limit]:
        clean = w.strip('.,;:!?()[]{}º-…*‘’“”"\'')
        if not clean:
            continue
        if clean in ENGLISH or _NO_PALI.search(clean) or re.search(
                r"[^A-Za-zĀāĪīŪūṂṃṆṇÑñṄṅṬṭḌḍḶḷŚśṢṣḤḥŊŋ'’º…]", clean):
            return False
    return True


def _resembles_reading(t: str) -> bool:
    """Is this a reading and not a cross-reference nor prose?

    Three guards, each for a measured false positive: Pāli is not written
    with digits —`D. ii. 64` and `See Vol I pp 513` entered as a reading—; the
    PTS's elision is a reading (`ºri`, `upaº`, `abhiº`), and the mark
    `º` or two letters is required, because Pāli has no one-letter words; and two English
    words in a row are not a reading (`Not skr. dosha, but skr. dvesha…`
    passed because `Not` has a capital).
    """
    if not t or not is_pali(t):
        return False
    if re.search(r'\d', t):
        return False
    if sum(1 for w in t.split()
           if w.strip('.,;:!?()[]{}"\'’‘“”').lower() in ENGLISH) >= 2:
        return False
    for w in t.split():
        clean = w.strip('.,;:!?()[]{}º-…*‘’“”"\'')
        if 'º' in w and len(clean) >= 1:
            return True
        if len(clean) >= 2 and not _ROMAN_NUMERAL.match(clean):
            return True
    return False


def _clean_reading(t: str) -> str:
    # **It is cut at the first parenthesis**, the paired group is not removed: in
    # notes that arrive split —`upaneyya ( comp. A. iii. 60. 7; M. i.
    # 251).`— the parenthesis does not close and the group survives, and with it the
    # editor's prose (` comp`) entered the reading. An apparatus does not print parentheses
    # inside a reading, so whatever comes after is not the reading.
    t = re.split(r'[()]', t)[0]
    t = re.split(r';', t)[0].strip()
    t = t.split('--')[0].strip()                      # the Theragāthā's separator
    t = re.split(r'\.\s+(?=[A-Z“"])', t)[0].strip()  # end of sentence: conjectures
    t = re.split(r'[,;]\s+(?=[A-Z][A-Za-z]{0,2}\d?[.,]?\s)', t)[0].strip()
    t = re.sub(r'\s+(?:here|infra|supra|always|throughout|but|and|with|cf|Cf)\b.*$',
               '', t)
    # **And it is cut at the editor's first abbreviation**: `Māg-, see vol. i. p.
    # 127` and `aññe n. p. aññe u. p.` gave readings with the notation of the
    # cross-references inside. None of those forms is a Pāli word.
    t = re.split(r'(?:^|\s+)(?:see|comp|cf|vol|pp?|ll?|ed|n)\.(?:\s|$)', t)[0].strip()
    # **And it is cut at the first word that is not Pāli** (2026-10-07): so
    # `saccaṃ without ariya` gives `saccaṃ` and not a reading with prose inside. The
    # `w` does not exist in Pāli, and those that do exist —`only`, `puts`— are in the
    # list. Cutting by the alphabet is firmer than lengthening the list.
    # It is cut at the first word that is not Pāli, and by two hints: the
    # letters Pāli does not use (`saccaṃ without ariya` → `saccaṃ`) and the
    # English words **of four letters or more**, which is where there is no collision
    # with Pāli —`so`, `me`, `te`, `na`, `ca`, `pi` are Pāli and are not touched—:
    # `puts pana` gave `puts pana` because `puts` is written with letters
    # Pāli does have.
    excluded = []
    for w in t.split():
        clean = w.strip('.,;:!?()[]{}º-…*‘’“”"\'').lower()
        if not is_pali(w, 1) or (clean in ENGLISH and len(clean) >= 4) \
                or clean in _ENGLISH_VERBS:
            break
        excluded.append(w)
    t = ' '.join(excluded) if excluded else t
    return t.strip(' .,-()')


def _generic_sigla(cl: str) -> tuple:
    """The sigla in front, WITHOUT checking against any inventory."""
    toks = cl.split()
    i = 0
    while i < len(toks):
        w = re.sub(r'\(\d+\)$', '', toks[i]).strip('.,;()')
        if not w or w in ENGLISH or not _TOK_SIGLUM.match(w):
            break
        i += 1
    return (toks[:i], ' '.join(toks[i:])) if i else (None, cl)


def _inverted(cl: str):
    """`pajahata B.` → `pajahata`: in the Itivuttaka and the Theragāthā the reading goes
    IN FRONT and the sigla after."""
    m = re.match(r'^(?P<lec>.+?)[,;]?\s+(?P<sig>(?:[A-Z][A-Za-z]{0,2}\d?[.,]?\s*)+)\.?$',
                 cl)
    if not m:
        return None
    for t in m.group('sig').split():
        if not _TOK_SIGLUM.match(re.sub(r'\(\d+\)$', '', t).strip('.,;()')):
            return None
    return _clean_reading(m.group('lec'))


#: The abbreviation mark inside what was thought a reading: `K . . . pe . . .
#: hirimatā`. It is pruned like any abbreviation —the witness does not disagree, it does not repeat— and
#: it came out printed as a reading (`ºkā …pe… ºkā …pe… ºkā`).
_PEYYALA_IN_READING = re.compile(r'…|\.\s*\.(?:\s*\.)*|(?<!\w)pe(?!\w)')


def pts_variants(text: str) -> list:
    """[(class, reading)] of a PTS note, **without saying which witness carries it**.

    Everything goes under `Eᵉ`, so the detector relies on the FORM —sigla in
    front, or one of the declaring verbs— and not on an inventory that has to be read
    volume by volume. The classes are `lectura`, `añade`, `silencio`, `acuerdo`
    («So X»), `todos menos` («all MSS. exc. X») and `abbr.` (the mark `pe`);
    **only the first two carry text the page can print**.
    """
    out = []
    for cl in re.split(r'(?<=[;])\s+', text):
        cl = cl.strip()
        if not cl:
            continue
        if re.match(r'^(omitted by|missing in|deest|om\.)\b', cl, re.I):
            out.append(('silencio', None))
            continue
        if re.match(r'^all MSS\b', cl, re.I):
            m = DECLARATION_VERB.search(cl)
            lec = _clean_reading(cl[m.end():]) if m else ''
            out.append(('todos menos', lec if _resembles_reading(lec) else None))
            continue
        if re.match(r'^So\b', cl):
            out.append(('acuerdo', None))
            continue
        sig, rest = _generic_sigla(cl)
        if sig:
            if re.match(r'^(omit|omits|om\.)\b', rest, re.I):
                out.append(('silencio', None))
                continue
            m = re.match(r'^(add|adds|insert|inserts)\s+(.*)$', rest, re.I)
            if m:
                if _PE.match(m.group(2).strip()):
                    out.append(('abbr.', None))
                    continue
                lec = _clean_reading(m.group(2))
                if _PEYYALA_IN_READING.search(lec):
                    out.append(('abbr.', None))
                elif _resembles_reading(lec):
                    out.append(('añade', lec))
                continue
            lec = _clean_reading(
                re.sub(r'^(reads|read|has|have|for|gives|writes|insert|inserts|'
                       r'add|adds)\s+', '', rest, flags=re.I))
            if _PE.match(lec) or _PEYYALA_IN_READING.search(lec):
                out.append(('abbr.', None))
            elif _resembles_reading(lec):
                out.append(('lectura', lec))
            continue
        m = DECLARATION_VERB.search(cl)
        if m:
            lec = _clean_reading(cl[m.end():])
            if _PEYYALA_IN_READING.search(lec):
                out.append(('abbr.', None))
            elif _resembles_reading(lec):
                out.append(('lectura', lec))
            continue
        lec = _inverted(cl)
        if lec and not _PEYYALA_IN_READING.search(lec) and _resembles_reading(lec):
            out.append(('lectura', lec))
    return out


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__.strip().split('\n\n')[0])
        return 1
    units = C._units()
    unit_id = sys.argv[1]
    i = next((k for k, x in enumerate(units) if x['id'] == unit_id), None)
    if i is None:
        print(f'no encuentro «{unit_id}»')
        return 1
    ds = declarations(units, i)
    print(f"{unit_id}  ·  {len(ds)} declaraciones de los aparatos ajenos")
    print(f"{'':>5}  {'palabra de la base':<18} {'quién lo dice':<16} lectura")
    print('─' * 78)
    for d in ds:
        print(d)
    sin = sum(1 for d in ds if d.position < 0)
    if sin:
        print(f'\n{sin} sin sitio en la base: la nota existe y el alineamiento '
              f'no la coloca; se declaran, no se descartan en silencio.')
    print('\nEᵉ (PTS) no aparece: tiene notas al pie y no están analizadas en '
          'siglas.')
    return 0


def _run_as_main():
    raise SystemExit(main())


if __name__ == '__main__':
    _run_as_main()
