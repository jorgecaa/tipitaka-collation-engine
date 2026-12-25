#!/usr/bin/env python3
# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
r"""tex — outputs a unit as a critical edition: LaTeX and PDF.

PILOT. It takes the text of the base edition (VRI) and the apparatus that
`collate` raises, and typesets them with **reledmac**, the package used for real critical
editions: text above with line numbering in the margin, apparatus at the
foot referred to that numbering.

    python3 tex.py "MN 116"                 # writes salida-tex/MN-116.tex and compiles the PDF
    python3 tex.py "MN 116" --solo-tex      # only the .tex
    python3 tex.py "MN 116" -o prueba       # another name, also in salida-tex/
    python3 tex.py "MN 116" -o /tmp/prueba  # with a folder: there, as is
    python3 tex.py "MN 116" --edition ce    # the Buddha Jayanti as base
    python3 tex.py "MN 116" --sin-numeros   # the foot by line, without note numbers

**The form of the apparatus is that of `NORMA-aparato.md`** (ratified by Jorge on
2026-10-09: "follow the model in everything"), whose model is the PTS revised edition of
the Saṃyutta IV (Jackson, 2014). On the page: a call with a superscript letter
—`a`, `b`, `c`…—, which restarts on each page, glued to the word (or to the left
of the second of a two-word lemma, or in paired marks `ᵃ–…–ᵃ`); and at the foot, in
run-on paragraph, the entry with its letter, the sigla before the reading in
alphabetical order and the reading in roman: `ᵃCᵉ Eᵉ -yo; Sᵉ \emph{omits}`. The
history of each piece goes where it is composed, with its date. `PLAN-tex-norma.md` says
how it got here from the earlier form.

**Each occurrence carries its entry; there are no cross-references** (N10, 2026-10-09: the apparatus
has to work also without pages). From 2026-10-04 to 2026-10-09 the
repetition referred to the number of the first. What repeats over a whole stretch is
grouped by `throughout` (N11).

**And the edition's address is not printed** (Jorge, 2026-10-04: "the xml marks
of the critical apparatus like 170,144 are neither useful nor legible for the user and at
least, they should not be visible"). It is raised from the base's layout
—`collate.base_directions`: its printed page and its line— and kept in the
data, but the reader does not see it in each entry: the pages the unit covers are
declared ONCE in the header —`Base text. Bᵉ = …, vol. 1 — pp. 9–16`—.

**The page carries the FOUR EDITIONS and nothing else** (Jorge, 2026-08-17): what
each of the four prints, which is what the collation raises. What an
edition declares in ITS apparatus about other witnesses —manuscripts, regional
sub-editions, commentaries— is not composed here. That lives in `testimonio.py` and stays
whole in the data; what is withdrawn is its composition on the page. «Who
declares it» is not «who reads it», and the two together were the only place in
this output where a witness that is not one of the four came in.

It is composed with XeLaTeX because Pāli carries diacritics the classic LaTeX
fonts do not have: the typeface is Gentium Plus, made for that.

reledmac needs **three passes** —one to write the apparatus, another to
place it and another to square the numbering—, and that is how it is launched.
"""
from __future__ import annotations
# Runs compiled by Cython when its compiled copy is sealed to this very source
# (`PLAN-cython-colacion.md`, phase 7; `accelerators/pure.py`).
from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.rendering.tex')
from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import bisect
import contextlib
import dataclasses
from foureditions.alignment import elementary
import functools
import io
import json
import os
import re
import shutil
import subprocess
import sys

from foureditions.alignment import collate as co
from foureditions.apparatus import compounds
from foureditions.alignment import pali_norm as pn
from foureditions.apparatus import sigla as siglas
from foureditions.alignment import testimony as T

SOURCE = 'Gentium Plus'
PASSES = 3

# The calls, ON by default (Jorge, 2026-10-04). Each entry carries its
# call in the text and its letter at the foot (N24). Since 2026-10-09 none
# refers to another (N10). With `--sin-numeros` the foot comes out without calls, pinned to the
# line, which is the mode before 2026-10-04.
NUMBERS = True

# The names as they are cited on a title page, without the project's internal
# sigla: putting «Ee romana» beside the siglum Eᵉ is saying the same thing twice.
# **In English** (N14, N28; Jorge, 2026-10-09: the apparatus goes in English).
NAMES = {'vri': 'Chaṭṭha Saṅgāyana, VRI edition (Burmese)',
           'se': 'Syāmaraṭṭha (Thai)',
           'pts': 'Pali Text Society (European)',
           'bjt': 'Buddha Jayanti (Sinhalese)',
           'ke': 'Kambūja (Cambodian)',
           'ms': 'Mahāsaṅgīti (SuttaCentral)'}
# These are kept and not those of `siglas.EDITIONS`: there the name identifies
# the witness inside the apparatus and here a title page is composed, which wants the
# name as it is cited in a book. They are two uses, not a duplication — and a test
# checks that they speak of the same four editions.


# ---------------------------------------------------------------- escapes
_ESCAPES = {'\\': r'\textbackslash{}', '&': r'\&', '%': r'\%', '$': r'\$',
            '#': r'\#', '_': r'\_', '{': r'\{', '}': r'\}',
            '~': r'\textasciitilde{}', '^': r'\textasciicircum{}'}


def esc(t: str) -> str:
    return ''.join(_ESCAPES.get(c, c) for c in t or '')


_TO_LATEX_SUP = {v: k for k, v in siglas._SUP.items()}
_TO_LATEX_SUB = {v: k for k, v in zip('0123456789', '₀₁₂₃₄₅₆₇₈₉')}


def to_latex(visual: str) -> str:
    """'Cˢ₅' → 'C\\textsuperscript{s}\\textsubscript{5}'.

    It composes whole runs, not character by character: `Cˢᵖ` has to come out with a
    single call to `\\textsuperscript` or the kerning splits the siglum in two.
    """
    out, i = [], 0
    while i < len(visual):
        for table, macro in ((_TO_LATEX_SUP, 'textsuperscript'),
                             (_TO_LATEX_SUB, 'textsubscript')):
            if visual[i] in table:
                j = i
                while j < len(visual) and visual[j] in table:
                    j += 1
                out.append(f'\\{macro}{{' + ''.join(table[c] for c in visual[i:j]) + '}')
                i = j
                break
        else:
            out.append(esc(visual[i]))
            i += 1
    return ''.join(out)


def sigla(s: str) -> str:
    """The siglum as it is composed in Pāli studies: Bᵉ, Sᵉ, Eᵉ, Cᵉ.

    The initial of the tradition —B(urmese), S(yāmaraṭṭha), E(uropean), C(eylonese)—
    with a superscript «e» for *editio*. Writing it «Ee» inline belongs to another trade.

    It comes from `siglas.EDITIONS`, which is also where the internal codes
    of `collate` and the labels of `gaia` come from: there were three places writing
    the same. And it goes through `to_latex` instead of gluing the «e» by hand, because the
    notation already has sigla with more than one superscript character (`Bᵐˢ` the Burmese
    manuscripts, `Cˢ₅` a Sinhalese one of the series) that the earlier form could not
    write.

    **And `v.l.` is not a witness, it is a mark** (Jorge, 2026-10-07: "they should all
    go under the umbrella of Ee, something like `Eᵉ v.l.`"). The clause
    `v.l.` says that what it carries is recorded by the APPARATUS of that edition and not by its
    text: that is why the siglum goes with the edition —the outer one is the one that says it— and
    carries the mark after it.

    **The mark goes SUPERSCRIPT** (N3, `NORMA-aparato.md`): that is how the model writes it,
    `Sᵉ ᵛ·ˡ· vimutt’ amhi`, glued to its edition.
    """
    m = re.fullmatch(r'([a-z]+)-vl\d*', s)
    if m:
        return to_latex(siglas.of_edition(m.group(1))) + r'\textsuperscript{\,v.l.}'
    return to_latex(siglas.of_edition(s))


def _siglum_order(s: str) -> tuple:
    """Where a witness goes in the entry (N2, N3): by ALPHABETICAL ORDER of the
    siglum of its edition —`Bᵉ Cᵉ Eᵉ Sᵉ`, like the model—, and the `v.l.` clause
    right after its edition, not at the end of all."""
    m = re.fullmatch(r'([a-z]+)-vl(\d*)', s)
    if m:
        return (siglas.of_edition(m.group(1)), 1, int(m.group(2) or 0))
    return (siglas.of_edition(s), 0, 0)


def is_vl(s: str) -> bool:
    """Is a witness's key a `v.l.` clause and not an edition?"""
    return bool(re.fullmatch(r'[a-z]+-vl\d*', s))


# ---------------------------------------------------------------- assembly
def form(word: str) -> str:
    """The printed word reduced to its collation form.

    It has to be EXACTLY the same path the text followed when collated
    —normalise and then remove punctuation—, and in that order. The other way round,
    `pabbata’’nti` splits in two when the quotes are turned into a space, the
    word count goes out of step and the apparatus lemmas fall displaced.

    **With memory** (`PLAN-tex-eficiencia.md`, step B): it is a pure function of
    the word and of `co.BASE` —`--edition` changes it—, and it is asked for the same
    word many times over the same stretch (`_words_of`, `_match`,
    `_mark`, `_witness_words`). The cache key carries `co.BASE` so
    that changing edition does not return the previous one's form.
    """
    return _form(word, co.BASE)


@functools.lru_cache(maxsize=None)
def _form(word: str, base: str) -> str:
    return co._for_collation(pn.normalize(word, base, fold_case=False))


#: **Notes inside another note** (Jorge, 2026-10-16: "that is repaired by adding an
#: attribute to the xml with the note number per segment and subsegment"; "for all
#: the cases"). When a note's lemma falls wholly inside another's, `_match`
#: kept the one that came first —the inner one, which ends earlier— and threw away
#: the outer one. With `NEST`, the outer one stays and the inner one goes with it as a
#: subsegment (`_match(…, subs=)`): it is not composed in the PDF, it goes to the acta marked
#: (`dentro_de`) and the XML writes it inside the outer note as `°reading°`.
#: Only `colacionada` (the XML) turns it on: **the PDF does not change** (Jorge). What
#: overlaps only in part goes on as always: the first wins.
NEST = False

#: **Overlapping notes, harmonised into one** (Jorge, 2026-10-28: "The notes should not
#: overlap, but be harmonised in a harmonic tag that takes the whole lemma in
#: question"; "that single rule is simpler and more intuitive"). If two notes share
#: even one word —they cross, one contains the other or one is of the
#: Mahāsaṅgīti—, they merge into ONE over the union of their lemmas, with the whole reading
#: of each witness in that span: its own where it had a note, the base's where not
#: (there it agrees), and its silence if it is silent over all of it. It replaces `NEST` and the
#: Ms yielding. What has no well-defined reading is not merged —it stays as before, the first wins—,
#: and it is counted: an `inserts …pe…` or an `in full`, a witness
#: with two readings of the same site, a lemma that starts before the block. The merged
#: note does not say `throughout`: its lemma is another. Only `colacionada` (the XML).
HARMONIZE = False

#: **`throughout`**: the witness that reads the same in all the occurrences of the span is
#: said once (`_collapse_always`). The PDF does it; the XML (`colacionada`) does not
#: (Jorge, 2026-10-28: "throughout can be removed, if we simply mark a
#: little more"): each occurrence carries its note, and so can be harmonised (`HARMONIZE`).
COLLAPSE_ALWAYS = True

#: **A lemma crossing the start of a block** (it starts in one paragraph and ends in
#: the next) is not composed in the PDF, which works by blocks. The XML does not
#: need them: with this on (only `colacionada`), the entry goes in, anchored to the
#: start of the block where it ends (Jorge, 2026-10-16; measured: 1,920 entries).
CROSS_BLOCK = False

#: **The simple geminate and `vya`/`bya`, pruned here** (Jorge's rules of 2026-10-05
#: and 10-06). For the XML (`colacionada`) it is turned off: there they are treated as spelling, in
#: Jackson's way (Jorge, 2026-10-16, option «c»). The PDF does not change.
PRUNE_SPELLING = True

#: **From which editions the own apparatus is raised** (`v.l.`, `vl_variants`). The PDF,
#: from the three. The XML (`colacionada`), from none (Jorge, 2026-10-28: "turn off
#: all the sub-variants of the collation… they only spend time and resources"; the VRI's
#: apparatus stays in its own `<note>`s, and ours that repeated it, `Bᵉ ᵛ·ˡ·`, goes).
VL_EDITIONS = ('vri', 'pts', 'bjt')


def _match(base: str, vars_: list, count: dict = None, subs: dict = None) -> list:
    """Pairs each variant with the words of the punctuated text.

    The collation was done without punctuation, so its positions do not serve as is
    over the printed text. The two sequences are walked in parallel —each
    word with punctuation has its bare form— and where each lemma starts and
    ends is marked. Returns [(from, to, variant)] in word indices.

    With `NEST`, the note whose lemma falls wholly inside that of another that stays goes to
    `subs[id(the outer one)]` as `(from, to, variant)`, instead of being thrown away.
    """
    words = base.split()
    bare = [form(p) for p in words]
    # index: collation token no. → printed word no.
    a_palabra, tok = {}, 0
    for i, d in enumerate(bare):
        for _ in d.split():
            a_palabra[tok] = i
            tok += 1

    # **The three doors through which an entry is left without a note**, and they are counted
    # (2026-10-06): without this, an entry the pruning kept could disappear from
    # the page without anyone saying so — which is the only thing the ACCOUNTING
    # (`PLAN-rendicion.md`) exists to prevent—. The three have a name:
    count = {} if count is None else count
    # **A Mahāsaṅgīti-only note yields** (2026-10-16): its collation goes apart, and its
    # lemma may be a word inside the several-word lemma of a note of the others
    # (`vigatachandassa` inside the six of Sᵉ in SN 22.2). Since here the first
    # wins, its own stayed and the others' was lost. Its own is discarded and
    # counted: what is said of the others does not change because there is a fifth witness.
    # With `NEST`, the one falling wholly inside a note of the others does not yield: it goes
    # with it as a subsegment (below). The one that overlaps in part or contains it yields.
    def _span(v):
        return v.position - len(v.base.split()), v.position - 1

    def _ms_only(v):
        return bool(v.readings) and set(v.readings) == {'Ms'}
    others = [_span(v) for v in vars_ if not _ms_only(v)]

    def _cede(v):
        if not _ms_only(v):
            return False
        a, b = _span(v)
        if NEST and any(x <= a and b <= y and (x, y) != (a, b) for x, y in others):
            return False
        return any(a <= y and x <= b for x, y in others)
    if not HARMONIZE and any(_cede(v) for v in vars_):
        n = sum(1 for v in vars_ if _cede(v))
        count['del Ms, solapa con una nota de los demás'] = \
            count.get('del Ms, solapa con una nota de los demás', 0) + n
        vars_ = [v for v in vars_ if not _cede(v)]
    candidatas, cross = [], set()
    for v in vars_:
        length = len(v.base.split())
        if not length:
            count['lema sin palabras'] = count.get('lema sin palabras', 0) + 1
            continue
        tok_end = v.position - 1            # `position` counts tokens already seen
        tok_start = tok_end - length + 1
        # **The lemma can be left outside the block in three ways, and they are
        # different** (2026-10-06, on classifying the six cases of the sample): the
        # whole lemma falls outside —the two alphabets do not match word for word,
        # like the subtitle's `2.` against the collation's `paṭhamaṃ`—, or it starts
        # inside and ends outside, or the reverse. The last two are a lemma that CROSSES
        # a block boundary: it is not that the alphabets differ, it is that the
        # collation has no blocks and the composition does.
        if tok_start not in a_palabra and tok_end not in a_palabra:
            count['lema fuera del bloque'] = \
                count.get('lema fuera del bloque', 0) + 1
            continue
        if tok_end not in a_palabra:
            count['lema que cruza el final del bloque'] = \
                count.get('lema que cruza el final del bloque', 0) + 1
            continue
        if tok_start not in a_palabra:
            # in the XML the block does not matter: the note goes after the last word of
            # its lemma, by its position (`CROSS_BLOCK`); here it is anchored to the start
            if CROSS_BLOCK:
                # it is composed: it is not counted as lost (the balance would square badly)
                candidatas.append((0, a_palabra[tok_end], v))
                cross.add(id(v))
                continue
            count['lema que cruza el principio del bloque'] = \
                count.get('lema que cruza el principio del bloque', 0) + 1
            continue
        candidatas.append((a_palabra[tok_start], a_palabra[tok_end], v))

    if HARMONIZE:
        return _harmonize(candidatas, bare, cross, count)

    def _inside(c):
        return NEST and any(d is not c and d[0] <= c[0] and c[1] <= d[1]
                             and (d[0], d[1]) != (c[0], c[1]) for d in candidatas)
    out, cursor, de_dentro = [], 0, []
    for c in candidatas:
        if _inside(c):
            de_dentro.append(c)
            continue
        desde, hasta, v = c
        if desde < cursor:                  # overlaps the previous one: discarded
            count['solapa con la anterior'] = \
                count.get('solapa con la anterior', 0) + 1
            continue
        out.append((desde, hasta, v))
        cursor = hasta + 1
    for desde, hasta, v in de_dentro:
        excluded = next((o for o in out if o[0] <= desde and hasta <= o[1]), None)
        if excluded is None:
            count['dentro de una nota que se descartó'] = \
                count.get('dentro de una nota que se descartó', 0) + 1
            continue
        count['dentro de otra nota (va con ella, solo en el XML)'] = \
            count.get('dentro de otra nota (va con ella, solo en el XML)', 0) + 1
        if subs is not None:
            subs.setdefault(id(excluded[2]), []).append((desde, hasta, v))
    return out


def _not_harmonized(group: list, cross: set) -> str:
    """Why a group of overlapping notes cannot be merged ('' if it can)."""
    for _, _, v in group:
        if id(v) in cross:
            return 'el lema empieza antes del bloque'
        if v.mark or v.complete or v.unfolded:
            return 'una es `inserts …pe…` o `in full`'
        if v.always:
            return 'una dice `throughout`'
    spans = {}
    for _, _, v in group:
        end = v.position - 1
        start = end - len(v.base.split()) + 1
        for s in v.readings:
            for a, b in spans.get(s, ()):
                if a <= end and start <= b:
                    return 'un testigo trae dos lecturas del mismo sitio'
            spans.setdefault(s, []).append((start, end))
    return ''


def _merge(group: list, tokens: list):
    """A variant over the union of the group's lemmas (`HARMONIZE`).

    Each witness reads, in that span, its reading where it had a note and the base's
    where it did not —there it agrees with it—. If what results is the base, it
    says nothing; if it is silent over all, it is silent (and abbreviates only if it abbreviated over all).
    """
    span = []
    for _, _, v in group:
        end = v.position - 1
        span.append((end - len(v.base.split()) + 1, end, v))
    start = min(t[0] for t in span)
    end = max(t[1] for t in span)
    base = list(tokens[start:end + 1])
    for a, b, v in span:                   # the lemma, with the words of the collation
        base[a - start:b - start + 1] = v.base.split()
    readings, abbreviate, page, filled = {}, [], {}, {}
    sigla_ = []
    for _, _, v in span:
        sigla_ += [s for s in v.readings if s not in sigla_]
    for s in sigla_:
        chunks, k = [], start
        unchosen = sorted((a, b, v) for a, b, v in span if s in v.readings)
        for a, b, v in unchosen:
            chunks += base[k - start:a - start]
            if v.readings[s]:
                chunks.append(v.readings[s])
            k = b + 1
        chunks += base[k - start:]
        reading = ' '.join(chunks)
        if reading == ' '.join(base):
            continue
        readings[s] = reading
        a, b, v = unchosen[0]
        if len(unchosen) == 1 and (a, b) == (start, end) and s in (v.filled or {}):
            filled[s] = v.filled[s]            # its reading is the one it had (AN 7.64, Cᵉ)
        if not reading and all(s in v.abbreviate for _, _, v in unchosen):
            abbreviate.append(s)
        for _, _, v in unchosen:
            if v.page and s in v.page:
                page[s] = v.page[s]
                break
    first = min(span, key=lambda t: (t[0], t[1]))[2]
    # identical on the whole harmonized span: identical in every entry joined
    # (they overlap, so they cover it) and with no reading in the result
    concord = set(first.concord).intersection(*(v.concord for _, _, v in span))
    concord_page = {}
    for _, _, v in span:                       # the page at the harmonized lemma's end
        concord_page.update(v.concord_page or {})
    keep = concord - set(readings)
    # what the collation knows of the other witnesses over the whole span (`Variant.quiet`,
    # PLAN-ediciones-sin-decir.md): the codes the joined entries carry, one per witness; of a
    # witness that had a note in one of them and none in the result, that it reads the base's
    # words (that is how its reading was composed above)
    quiet = {}
    for _, _, v in span:
        for s, code in (v.quiet or {}).items():
            quiet[s] = co.hushed([quiet[s], code]) if s in quiet else code
    for s in sigla_:
        if s not in readings and s not in keep:
            quiet.setdefault(s, co.SAME)
    # kept for those with a reading in the result too: the acta says of them only what the
    # entry does not tell (`_note`), and a reading taken away later must not take what is
    # known of its witness with it
    return dataclasses.replace(
        first, concord=tuple(sorted(keep)),
        concord_page={s: concord_page[s] for s in keep if s in concord_page} or None,
        quiet=quiet or None,
        position=end + 1, base=' '.join(base), readings=readings,
        lectura=None, abbreviate=tuple(abbreviate), always=(), reach=(),
        run=False, citations=None, complete=(), partial=(), extent=None, unfolded=None, mark=(), page=page or None,
        filled=filled or None)


def _ms_only(v) -> bool:
    """A note where only the Mahāsaṅgīti says something."""
    return bool(v.readings) and set(v.readings) == {'Ms'}


def _harmonize(candidatas: list, bare: list, cross: set, count: dict) -> list:
    """`_match` with `HARMONIZE`: the notes that share a word, in one."""
    tokens = [t for d in bare for t in d.split()]
    groups = []
    for c in sorted(candidatas, key=lambda c: (c[0], c[1])):
        if groups and c[0] <= max(x[1] for x in groups[-1]):
            groups[-1].append(c)
        else:
            groups.append([c])
    out = []
    for g in groups:
        if len(g) == 1:
            out.append(g[0])
            continue
        reason = _not_harmonized(g, cross)
        # **The Mahāsaṅgīti yields where the group cannot be harmonised** (2026-12-10). Here
        # the first wins and the rest are lost; a note of Mᵉ alone (its titles, which it keeps
        # in the header and so reads as omitted, cross the block's start: «dasamavaggo
        # nirodhakathā» in Kv I.76) won and took the notes of Cᵉ and Eᵉ inside it with it. Its
        # collation goes apart, and what is said of the others does not change because there
        # is a fifth witness (as `_cede` before `HARMONIZE`): its notes leave the group, and the
        # others are grouped again as they would be without it. Measured over the 32 units
        # read by the Thai pages (`collate.MS_BY_PAGES`).
        if reason:
            rest = [c for c in g if not _ms_only(c[2])]
            if rest and len(rest) < len(g):
                count['del Ms, se pisa sin armonizar con una nota de los demás'] = \
                    count.get('del Ms, se pisa sin armonizar con una nota de los demás', 0) \
                    + len(g) - len(rest)
                out.extend(_harmonize(rest, bare, cross, count))
                continue
        if reason:                          # as before: the first wins
            count[f'se pisa, sin armonizar: {reason}'] = \
                count.get(f'se pisa, sin armonizar: {reason}', 0) + len(g) - 1
            out.append(g[0])
            continue
        v = _merge(g, tokens)
        count['armonizada con otra nota (se pisaban)'] = \
            count.get('armonizada con otra nota (se pisaban)', 0) + len(g) - 1
        if not v.readings:                  # nobody says anything in the whole span
            count['armonizada: ningún testigo difiere en el tramo'] = \
                count.get('armonizada: ningún testigo difiere en el tramo', 0) + 1
            continue
        out.append((min(x[0] for x in g), max(x[1] for x in g), v))
    return out


# **The apparatus does not explain the difference in parentheses.** It did for a while,
# with `abugida`'s phonological metric: `desissāmi Sᵉ (e↔i)`. It was removed on
# 11 August 2026, by Jorge's decision and with the measurement in front.
#
# The argument is the one he first gave for gemination and it holds for all:
# **it is seen in the two forms already printed**. The note carries the witness's
# reading and the text above carries the base's, so saying «(th↔ṭh)» beside
# `pathaviṃ` against `paṭhaviṃ` is repeating what the eye already did.
#
# And they were not a few cases: measured over five suttas, the 518 labels that
# were printed —91 distinct— were ALL of one letter or one diacritic. None
# explained anything that was not in view. Gemination was removed first
# and then vowel quantity, class by class, until the measurement showed
# that the class was a single one: the filler.
#
# The distance and the label **are still computed** and come out in `--json`, because
# there they do serve —for measuring, for ordering, for whoever wants to analyse them—. What
# is withdrawn is printing them on the page.


# When two words join, the initial consonant of the second DOUBLES:
# `gilāna` + `paccaya` is not written `gilānapaccaya` but `gilānappaccaya`. It is the
# same rule already handled for the nasal —`āpaṃ` + `meti` → `āpammeti`— with
# a stop instead of a nasal, and without it the junction is not recognised.
_VOWELS = set('aāiīuūeo')


def _undo_junctures(t: str) -> str:
    """The text without spaces and without the doubles the junction produces."""
    excluded, previa = [], ''
    for c in elementary.remove(t or '', ' '):
        if c == previa and c not in _VOWELS:
            continue                    # the second of a double is not copied
        excluded.append(c)
        previa = c
    return ''.join(excluded)


def _divides_only(base: str, reading: str) -> bool:
    """Does the reading differ only in where it splits the word?

    It is the PTS's convention —`etad avoca`, `aññā va`—, not a variant. The
    majority is already joined before collating (`collate._join_divisions`); this picks up
    those that escape it, for example when the lemma spans several words.

    **The junction doubles the consonant**, so literal equality after removing
    spaces is not enough: the base writes `…gilānappaccaya…` in one piece where the
    witness separates `gilāna paccaya`, and that note entered the apparatus
    fifty-six letters long without saying anything. They are compared undoing the doubles.

    Undoing them **is only allowed when the spacing also changes**, and that is
    the guard: `nigacchanti` against `niggacchanti` is a real variant
    and carries no space in between, so this rule does not reach it.
    """
    if not reading:
        return False
    if elementary.remove(base, ' ') == elementary.remove(reading, ' '):
        return True
    if base.count(' ') == reading.count(' '):
        return False                    # without a change of spacing it is not division
    return _undo_junctures(base) == _undo_junctures(reading)


#: `vya` and `bya` are the same thing written in two ways —a convention of the
#: tradition, not a reading—: `byākareyyāsīti` and `vyākareyyāsīti`, `byākaraṇa` and
#: `vyākaraṇa`. The PTS writes the consonant according to the source it copies from and the
#: Thai according to its own, and the collation has no reason to record that.
#:
#: Both forms go, with macron and without it, because the quantity is the VOWEL's and
#: it can carry a macron: `byā` as much as `bya`. Searching only for `bya` does not find
#: `byākareyyāsīti` —the case with known truth said so, not reasoning—.
#: Those with the macron go FIRST: if `bya` were tried first, `byākaraṇa` would never
#: match, because that sequence does not occur in the word.
_VYA = ('vyā', 'byā')
_VYA_BYA = ('vya', 'bya')


def _geminates_only(base: str, reading: str) -> bool:
    r"""Does the reading differ only in a SIMPLE CONSONANT for a DOUBLE?

    Jorge's rule (2026-10-06): "if a geminated vri word has a double
    consonant (like -pp-), and a variant suggests a reading with only one
    consonant (-p-), the reading with one consonant (-p-) is omitted from the critical
    apparatus". Gemination is the written junction —`gilāna` + `paccaya` gives
    `gilānappaccaya`—, not a reading, and the base carries it because its tradition
    writes it.

    **EVERYTHING else is required to be identical**, and that is why `nigacchanti` against
    `niggacchanti` **does not fall**: there the geminate is the lexeme's and the two forms are
    different readings, which is the guard `_divides_only` already had. The
    difference between the two rules is not the letter, it is that here the base doubles and the
    reading does not, without anything else changing.

    It is compared **with the vowel quantity in place**, as in `_vyabya_only`:
    neutralising it would take as equal two readings that differ in a long vowel.
    """
    if not reading or base == reading:
        return False
    a, b = base.strip().lower(), reading.strip().lower()
    if len(a) != len(b) + 1:
        return False
    # One of each double pair is removed from `a` and compared: the only difference
    # has to be that one. It is enough to try at each point where there is a pair.
    for i in range(len(a) - 1):
        if a[i] == a[i + 1]:
            if a[:i] + a[i + 1:] == b:
                return True
    return False


def _vyabya_only(base: str, reading: str) -> bool:
    r"""Does the reading differ only in `-vya-` / `-bya-`? (Jorge, 2026-10-05).

    It is a graphic convention and not a variant: both say exactly the
    same. Printing them creates a repetition that only spends ink, which is how
    Jorge put it on seeing them at the foot.

    **It is compared with the vowel quantity IN PLACE**, in both forms —with macron
    and without it— and in both directions. Neutralising the macron to compare took
    as equal two readings that differ only in a long vowel —`vyākaraṇaṃ`
    against `vyakaraṇaṃ`—, which are different readings; and searching for a literal `bya`
    did not find `byākareyyāsīti`, because the macron goes in between. Both things
    came out of the test with known truth.

    It only reaches the words that CONTAIN the sequence: `vyañjana` against
    `byañjana` falls, and `va`/`ba` without the `y` does not, because those are
    different readings and the project does not prune them.
    """
    if not reading or base == reading:
        return False
    if base.lower() == reading.lower():
        return False                    # they only differ in capitals: it is not this
    b, l = base.lower(), reading.lower()
    for pair in (_VYA, _VYA_BYA):
        for origin, target in (pair, pair[::-1]):
            if (origin in b or origin in l) and \
                    b.replace(origin, target) == l.replace(origin, target):
                return True
    return False


# Elision by hyphen, as philologists use it: when the reading only
# differs in a part of the word, what changes is printed and the hyphen says
# «and the rest, the same».
#
# **The rule is the model's (N12, `NORMA-aparato.md`; Jorge, 2026-10-09)**: the
# revised PTS of the Saṃyutta IV elides in short fragments —`-din-`, `-ana-`,
# `-vo`— and not only in long compounds. It replaces that of 2026-08-12 (only
# readings of 12 letters or more, margin of 3, saving of 4). The rule was fixed with
# the model's pairs and Jorge chose, between two that differed only at the edge,
# the one that reaches the edge when one letter or none is left.
ELISION_MARGIN = 1      # Pāli letters on each side of the difference
#: In the XML the edge is also reached when two letters are left (Jorge, 2026-10-27,
#: for `chasvevābhijātīsu] Eᵉ -ssevābhijātisu`: "it should take from cha"). Cutting
#: two letters saves nothing and leaves fragments that cannot be read (`-aye-`, `-yyan-`).
#: Measured on that day's XML: of 923 elided one-word readings, 109
#: change, all to a longer form. The PDF keeps one or none.
XML_EDGE = 2

#: The aspirates are written with two characters and are ONE letter: `kh` is not split.
_LETTER = re.compile(r'[kgcjṭḍtdpb]h|.', re.S)


def _letters(word: str) -> list:
    """The word in Pāli letters: `dukkhā` → `d u k kh ā`."""
    return _LETTER.findall(word)


def _nasal(reading: str) -> str:
    """The nasal before `c` is written `ñ`, not `ṃ` (Jorge, 2026-10-19).

    `upagaṃchi` and `upagañchi` are not two readings: it is the same word with the
    nasal written in two ways. They are unified when composing the entry —and the
    `ñ` form is printed— so that two clauses do not come out of what is one.
    """
    return (reading or '').replace('ṃc', 'ñc')


def elide(base: str, reading: str, borde: int = 1) -> str:
    """The reading with the common part elided by a hyphen (N12).

    The difference is printed plus one Pāli letter on each side. If from that side
    to the edge of the word one letter or none is left, the edge is reached
    and that side carries no hyphen:

        ādīnavo / ādinavo         → ādin-
        nissaraṇato / nissaranato → -ana-
        dukkhā / dukkhaṃ          → -khaṃ
        bhikkhave / bhikkhavo     → -vo

    Only word against word: lemmas of several words carry another
    convention —eliding whole words— and mixing them without deciding it would be
    inventing a third.

    The hyphen appears **only on the side that was cut**, which is what makes it
    legible. It is compared case-insensitively, because the base may open a
    sentence and the reading not: the capital is not the difference.
    """
    if not reading or not base or ' ' in reading or ' ' in base:
        return reading
    b, l = _letters(base.lower()), _letters(reading.lower())
    output = _letters(reading)
    if len(output) != len(l):            # the lower case changed the number of letters
        return reading
    pre = 0
    while pre < min(len(b), len(l)) and b[pre] == l[pre]:
        pre += 1
    suf = 0
    while suf < min(len(b), len(l)) - pre and b[-1 - suf] == l[-1 - suf]:
        suf += 1
    if not pre and not suf:
        return reading
    left = max(pre - ELISION_MARGIN, 0)
    end = min(len(l) - suf + ELISION_MARGIN, len(l))
    if left <= borde:
        left = 0
    if len(l) - end <= borde:
        end = len(l)
    if not left and end == len(l):
        return reading
    return ('-' if left else '') + ''.join(output[left:end]) + ('-' if end < len(l) else '')


def _differs_only_in_ti(base: str, reading: str) -> bool:
    """Is the only difference the quotative `ti` at the end?

    The VRI writes the particle glued and with quotes (`abhisambuddho’ti`,
    `passaddhānisaṃsā’’ti`); the witness that does not carry it leaves the word without
    `ti`. Eliding that by letters gives `-o`/`-ā`, which says nothing: the reader sees
    a different ending where only the particle is missing. In the XML
    the whole reading is printed, which is what the witness says.
    """
    return ((base.endswith('ti') and reading == base[:-2])
            or (reading.endswith('ti') and base == reading[:-2]))


def elide_xml(base: str, reading: str, _elide=elide) -> str:
    """The elision for the XML: only words of more than 12 characters
    (Jorge, 2026-10-19); short ones go whole.

    **And the cut is at word level** (Jorge, 2026-10-20): `compuestos`
    looks up the members of the compound in the DPD and keeps whole the one that differs
    —`supatiṭṭhita-`, `bhaddha-`, `-siriṃsapa-`, `-kammantaṃ`— instead of leaving
    the one-letter fragment that cannot be understood (`-pa-`, `-ddha-`, `-siriṃ-`,
    `-ant-`). If the word cannot be split, it falls back to the usual elision.
    The PDF still uses `elide` without a threshold and without this change.

    `_elide` is bound **in the definition**: `colacionada` does `tex.elide =
    elide_xml`, and in a module that rebinds the global `elide`; without the default
    value, the function would call itself."""
    if not reading:
        return reading
    # **Jorge's decision rules** (`revisa_abreviaciones.py`): if he fixed a
    # text for this pair, that one is printed, whether or not there is a cut by words.
    chosen = compounds.decision(base, reading)
    if chosen is not None:
        return chosen
    # The particle `ti` is not elided: `abhisambuddho’ti` / `abhisambuddho` is not
    # a word cut, and `-o` cannot be understood. The reading is printed.
    if _differs_only_in_ti(base, reading):
        return reading
    if len(reading) <= 12:
        return reading
    por_palabras = compounds.abbreviate(base, reading)
    return por_palabras if por_palabras is not None else _elide(base, reading, borde=XML_EDGE)


def prune(vars_: list, base=None, txt: dict = None,
         bloques=None) -> tuple[list, dict]:
    r"""Removes from the apparatus what does not inform, and counts what was removed.

    **State as of 2026-10-09** (`NORMA-aparato.md`, `PLAN-tex-norma.md`). Removed:
    word division, `-vya-`/`-bya-` and the simple geminate. **No longer
    removed**: abbreviation, which stays where the witness's mark is (N16,
    `_only_where_the_mark_is`), nor titles and colophons (N17). `everywhere`
    is printed `throughout`, without a number, and only if the witness has an entry at
    every occurrence of the span (N11); repetition does not cross-refer (N10). What
    follows is the record of each decision, with its date, and describes rules that
    no longer hold where this note says so.

    Three prunings, all three in common use in critical editions —and a
    fourth that says what is NOT pruned, because that is decided too—:

    - differences of word division, which are a convention of the edition;
    - **abbreviation** (Jorge, 2026-08-13). A witness that abbreviates does not disagree:
      it does not print there a text it printed itself elsewhere, and saying so in
      the foot does the reader no good —it gives neither the reading nor where to
      look for it—. It is of the same family as word division and the
      peyyāla mark itself, which do not enter either. WHAT DOES ENTER IS `omits`:
      there the witness is truly silent, and that is a datum about the transmission.
      It is counted BY EDITION, so that the headnote declares it: removing it
      from the foot is not hiding it.
    - **the omission came in, went out, and is back** (Jorge, 2026-10-04: "put the
      omissions back in the output"). It was in the foot from the start; on 2026-09-30
      it left —"remove the whole note, you can omit it when building the
      tex"— with the argument that it is a datum about the transmission and not a
      READING, and it returns for that very reason: what the page delivers is what the
      four editions read, and «does not have it» is one of the things an edition
      reads. It is printed as `omits`, in the same prose as a reading.
      **The withdrawal left a contradiction in the headnote** —the line on
      abbreviation still said «the omission is recorded» while the
      omission was not recorded— and that goes with it. What was truly
      withdrawn, and stays withdrawn, is abbreviation: the two silences are
      told apart by `Variante.silent()` —`abbr.` for the witness whose own mark
      is where the silence starts, `om.` for everything else—, and only
      the first is a printing convention.
    - **the repetition of the witness that reads the same at ALL the occurrences of the
      lemma** (Jorge, 2026-08-13). `Sᵉ reads niganthā` fifteen times are not
      fifteen disagreements: it is one, fifteen times. It is said once and
      «everywhere» is added, with THE UNIT as scope —his decision against
      «in all page», which would be more honest with what the reader has in front
      but requires knowing where the pages break, that is, bringing back the loop of
      recomposing and rereading the `.aux`—.

      **It is a CLAIM, not a summary**, so it is only made when it
      can be checked: that witness gives a single reading and the lemma appears in
      the base exactly that number of times. It is decided BY WITNESS and not by
      entry, which is what gives it reach: in `byākaramānā` Cᵉ reads the same the
      nine times and what broke the group was a single intervention of Eᵉ.
      Measured over 1,147 entries of six units, it saves 44 %.

      Without `base` nothing is collapsed: there is nothing to check it with, and claiming
      «everywhere» without being able to count the occurrences would be exactly what this
      pruning must not do.

      **And the scope is the SPAN, not the lemma** (Jorge, 2026-10-01). Here there were
      two rounds of arithmetic and both were withdrawn. The first counted only
      the entries of that exact lemma and abstained when occurrences were missing
      —MN 14 gave 15 against 18 of `nigaṇṭhā` and fifteen identical entries
      came out—. The second counted them with `_absorbidas` and confirmed them
      against the witness's text (`_lo_confirma_su_texto`, hence `prune`
      received `txt`); it worked, but still compared two different
      sets —the entries that are composed against the occurrences of the lemma in
      the whole base— and so it came to print `for pathaviṃ … Cᵉ reads
      paṭhaviṃ everywhere` with `Cᵉ` in **1 of 24** occurrences.
      Now `everywhere` means **«at all the occurrences of this span»**,
      the number is counted over the printed form of the lemma and goes in the note
      —`everywhere (24×)`—, and the occurrences that fall under a wider span or
      that have no entry over them are simply not of this scope.
      Neither `_absorbidas` nor `_lo_confirma_su_texto` is needed: there is nothing to
      absorb. The claim is checkable by counting, which is what was asked.
    The literal repetition is NO longer thrown away: if the same lemma receives the same
    reading again and again, each occurrence is recorded ON ITS LINE — with the
    apparatus pinned to the line there is no stable note number to refer to, and
    the repeated entry on its line is how the genre does it. It is counted, to
    be able to say so.

    **And here it was proposed to solve it by number, and the measurement withdrew it** (Jorge,
    2026-10-04). The idea: a library that would give each entry a running
    number per unit, print the repeated reading ONCE and refer the
    other occurrences to it. It was measured before writing it, and it falls in three
    places —all three measured, not reasoned—:

    - **The saving is 0.5 %, not the 2.3 % the examples suggested.** Over 150
      random catastro units (`medir_repeticion.py`, seed 7): 2,740
      entries, 569 already resolved by `everywhere` (20.8 %) and **15 of literal
      repetition**. The sample of eight units that had led to proposing the
      library was the BEST case —DN 1, DN 22 and the Majjhima—, chosen by hand as
      dense: this project's third way of measuring wrong, again.
    - **There is not a single clean case: 188 of 188 repeated lemmas change
      reading** somewhere else in the unit. A bare number does not tell
      which of that lemma's readings it refers to, so to disambiguate one has to
      name the reading — and then the cross-reference saves nothing, because it has
      printed it again. In DN 9, `te` prints an identical `Eᵉ omits` for two
      different readings: there the number cannot disambiguate even by saying the
      reading, because what separates them is what the lemma leaves unsaid.
    - **The seam in LaTeX does not exist.** `\Xwrapcontent` —the documented hook—
      prints and detects, but cannot DECIDE: it runs before the
      identifier exists, and the note's content is written unexpanded to a
      file and reread afterwards, so nothing decided in the body reaches the
      foot. `notas.aux` comes out empty, and `\label` inside the note writes the
      counter blank because the box's content writes it. The number
      would have to be decided before LaTeX, not between reledmac and the document.

    It stays said because the number cost an afternoon and because the same script asks
    the question again if the collation changes.

    **And on 2026-10-04, the same day, the foot was composed the same way** (Jorge: "it is
    precisely what I do not want: that everything stays as it is"). Withdrawing the library
    was not leaving the foot as it was: the defect the library pointed at —the same
    reading reprinted on every line, without the foot saying anywhere that it is the
    same— still stands, and what it costs to say it is paid in text. Now the first
    occurrence is printed whole and numbered and the others refer to its number with the
    reading in front; the counter runs over the whole unit. What is NOT touched: the
    pruning, the collapse and the by-line mode, which is kept with `--sin-numeros`.
    """
    # **The Mahāsaṅgīti notes are pruned apart** (2026-10-16). The pruning treats the whole
    # list in several steps —the `throughout`, the runs, the abbreviation— and a note
    # of the Ms, even apart, moved what was said of the others (AN 3.62: the
    # BJT's `throughout` came out in four notes, because of a wider span of the Ms that did not
    # even get printed). Apart, what is said of the four is as always.
    ms_only = [v for v in vars_ if v.readings and set(v.readings) == {'Ms'}]
    if ms_only and len(ms_only) < len(vars_):
        ids_ms = {id(v) for v in ms_only}
        a, fa = prune([v for v in vars_ if id(v) not in ids_ms], base, txt, bloques)
        b, fb = prune(ms_only, base, txt, bloques)
        for k, x in fb.items():
            if isinstance(x, dict):
                d = fa.setdefault(k, {})
                for kk, vv in x.items():
                    d[kk] = d.get(kk, 0) + vv
            else:
                fa[k] = fa.get(k, 0) + x
        juntas = sorted(a + b, key=lambda v: v.position)
        return [dataclasses.replace(v, indice=i) for i, v in enumerate(juntas)], fa

    excluded = {'división de palabra': 0, 'vya/bya': 0, 'geminada': 0,
             'repetición': 0}
    # **Titles and colophons are collated** (N17, `NORMA-aparato.md`; Jorge,
    # 2026-10-09), as in the model (`Bᵉ Cᵉ Sᵉ all omit this heading`). From
    # 2026-10-06 to 2026-10-09 they were removed here, before anything. Measured on the
    # 24-unit sample when removing that: of 90 entries, 82 are composed and 8 are not,
    # because the lemma crosses the start of a block; those 8 the accounting
    # counts like the others of that class, and they were not printed before either.
    abbreviate: dict = {}
    out = []
    for v in vars_:
        readings = {s: l for s, l in v.readings.items()
                    if not _divides_only(v.base, l)}
        excluded['división de palabra'] += len(v.readings) - len(readings)
        # **And out with `-vya-` / `-bya-`** (Jorge, 2026-10-05): the same thing written
        # in two ways according to the tradition, not a reading. `byākareyyāsīti` and
        # `vyākareyyāsīti` say the same and the entry only spends ink.
        spellings = {s: l for s, l in readings.items()
                   if not (PRUNE_SPELLING and _vyabya_only(v.base, l))}
        excluded['vya/bya'] += len(readings) - len(spellings)
        # **And the simple geminate** (Jorge, 2026-10-06): the base writes `-pp-` and the
        # reading `-p-`; gemination is the written junction and not a reading.
        simple = {s: l for s, l in spellings.items()
                   if not (PRUNE_SPELLING and _geminates_only(v.base, l))}
        excluded['geminada'] += len(spellings) - len(simple)
        readings = simple
        # Out with abbreviation, and only abbreviation: the witness that abbreviates
        # without a reading. If it carries a reading it is not a silence and is not touched.
        #
        # **And only if the lemma is LONG** (Jorge, 2026-08-16). A silence of one
        # word is a reading, whoever abbreviates it, and deleting it is the
        # invisible deletion this project fears: the entry does not reach the foot and
        # nothing warns. A formula of several words is something else — `Eᵉ om.` with
        # a lemma of twenty reports nothing the headnote does not say
        # better, which is how a real edition does it.
        #
        # **And there is no need to look at the lemma's length.** It was tried —pruning only what
        # had four words or more, with the threshold in the valley of what was measured— and
        # became redundant as soon as `collate` inspected the label: since
        # then `abbreviate` only carries what passed inspection, so pruning
        # «the abbreviated» already means pruning what has a mark in its place.
        # The threshold, moreover, broke the case the harness fabricates well —a
        # short, correctly marked abbreviation came out printed as `om.`,
        # which is the invented omission this project fears.
        abrevia = {s for s, l in readings.items() if not l and s in v.abbreviate}
        for s in abrevia:
            abbreviate[s] = abbreviate.get(s, 0) + 1
        # **And IT STAYS** (N16, `NORMA-aparato.md`; Jorge, 2026-10-09): the peyyāla
        # is collated, as in the model. From 2026-08-13 to 2026-10-09 it was removed
        # here. Which part stays is decided by `_only_where_the_mark_is`, below.
        # **The omission IS composed** (Jorge, 2026-10-04, "put the
        # omissions back in the output"), and so there is nothing to remove here.
        #
        # On 2026-09-30 it was removed —the clause and not the entry: the one that also
        # gave another witness's reading stayed with it, and it only
        # disappeared whole when the omission was all it carried—, with the
        # argument that silence is a datum about the transmission and not a
        # reading. It returns because the page delivers what the four editions
        # READ, and «does not have it» is one of the things an edition reads: `omits`
        # is a declared reading, like `reads`.
        #
        # The distinction is kept: `silent()` says `abbr.` of what has a mark
        # in its place in `abbreviate` —since 2026-10-09 printed as
        # `inserts …pe…` where the mark is (N16)— and `om.` of everything else. Removing the
        # omission here and not in `collate` was the old rule; the datum stays
        # whole in the apparatus, and what changes is that it is now composed.
        if not readings:
            continue
        # `replace` and not listing the fields: the hand-written list left
        # `abbreviate` behind as soon as it existed, and the fifteen abbreviations of
        # MN 27 were printed as omissions again without anything warning.
        out.append(dataclasses.replace(v, readings=readings))
    out, abbreviate, continuan = _only_where_the_mark_is(out)
    if abbreviate:
        excluded['abreviación'] = abbreviate
    if continuan:
        excluded['abreviación, continuación'] = continuan
    out, n_always = _collapse_always(out, base, _witness_words(txt),
                                      todos=vars_) if COLLAPSE_ALWAYS else (out, 0)
    if n_always:
        excluded['everywhere'] = n_always
    out, n_run = _one_per_run(out, bloques)
    if n_run:
        excluded['omisión en racha'] = n_run
    # The repetition is counted AFTER the collapse, or the headnote
    # contradicts itself: it would say at once «repeated on each line» and «so many
    # repetitions saved» of the same entries.
    seen = set()
    for v in out:
        key = (v.base.strip(), tuple(sorted(v.readings.items())))
        if key in seen:
            excluded['repetición'] += 1        # not thrown away: it will come out on its line
        seen.add(key)
    # **The identity for the accounting**: here the list is fixed, so each
    # kept entry receives its index, and `document` then checks that each
    # one is either in a note of the acta (`source`) or counted by a mechanism with a
    # name. Without identity no accounting is possible: the later `replace`s
    # rebuild the variants and would confuse them with one another.
    return [dataclasses.replace(v, indice=i) for i, v in enumerate(out)], excluded


def _only_where_the_mark_is(vars_: list) -> tuple:
    """Abbreviation is printed **only where the witness's mark is**, as
    `Sᵉ inserts …pe…`, and without claiming how far it reaches (Jorge, 2026-10-09, option 2).

    The whole span was printed as `abridges`, and the reviewer contradicted 102 of
    443 in the 24-unit sample (23 %, against 2.6 % for the rest): 59 were
    pieces of a span split into several entries, and 43 started a span at a
    place without the witness's mark. The colony's spans over-declare
    —between 53 % and 88 % more than the witness stops printing, according to
    `CLAUDE.md`—, so the extent is not claimed: it is said where the mark is,
    which is what has been seen.

    A witness's abbreviation clause stays in the entry where it STARTS
    to abbreviate —the previous word it does not abbreviate—, which is where `silent()`
    requires the mark. In the continuation ones it is removed; if the entry is left with
    nothing to say, it goes. Returns the variants, how many abbreviations remain
    per witness and how many continuations were removed.

    **A witness removed here still abbreviates at those words**: it is said of it as of
    any other that carries no reading (`Variant.quiet`, `abbr.`), so that the note can tell
    what became of it (`unknown`, PLAN-ediciones-sin-decir.md). Until 2026-11-26 it left no
    trace: in the trial of one file, 80 editions without a cause, all of them this.
    """
    spans: dict = {}
    for v in vars_:
        length = len(v.base.split())
        for s_, l in v.readings.items():
            if not l and v.silent(s_) == 'abbr.':
                spans.setdefault(s_, set()).update(
                    range(v.position - length, v.position))
    out, remaining, continuan = [], {}, {}
    for v in vars_:
        inicio = v.position - len(v.base.split())
        readings, hush = {}, {}
        for s_, l in v.readings.items():
            if not l and v.silent(s_) == 'abbr.':
                # **Only where the witness has ITS mark right before**
                # (2026-10-10, `collate.witness_marks`). Before it was enough that
                # the previous word was not an abbreviation of its own, and a
                # stray agreement inside the span served as a start: one
                # mark of the witness, four `inserts …pe…` (MN 10, §107).
                if s_ not in v.mark:
                    continuan[s_] = continuan.get(s_, 0) + 1
                    hush[s_] = 'abbr.'
                    continue
                remaining[s_] = remaining.get(s_, 0) + 1
            readings[s_] = l
        if readings:
            # only touched where a witness was removed: elsewhere `quiet` stays as it came
            quiet = {**(v.quiet or {}), **hush} if hush else v.quiet
            out.append(dataclasses.replace(v, readings=readings, quiet=quiet))
    return out, remaining, continuan


def _silence(v) -> bool:
    """Is this entry ONLY a silence? No witness carries a reading here.

    It is the condition needed to join two entries into one: a run of
    omissions is N entries that say the same of the same witness —that it does not
    have it— and none brings a reading that has to be printed separately.
    """
    return bool(v.readings) and not any(v.readings.values())


def _block_spans(bloques, vars_: list = ()) -> list:
    """The token spans of each block, `(first, last)`, starting at one.

    It is the SAME count `cuerpo` does to distribute the variants among
    blocks (`desplazamiento < posicion <= desplazamiento + n`), and it has to
    be: if it were counted otherwise here, a run could join straddling
    a `\\pend` and the `\\edtext` that composes it cannot cross from one block to
    another. Without blocks —composition in one go, or the harness— there is a single span and
    no boundary to respect, which is also what `cuerpo` does.
    """
    if bloques is None:
        last = max((v.position for v in vars_), default=0)
        return [(1, last)] if last else []
    if isinstance(bloques, str):
        bloques = [('bodytext', bloques)]
    excluded, d = [], 0
    for block in bloques or ():
        text = block[1] if isinstance(block, (tuple, list)) else block
        if not text.split():
            continue
        n = len(form(text).split())
        if n:
            excluded.append((d + 1, d + n))
        d += n
    return excluded


def _same_block(desde: int, hasta: int, tramos: list) -> bool:
    """Does the token span `[desde, hasta]` fall wholly inside ONE block?"""
    return any(a <= desde and hasta <= b for a, b in tramos)


def _one_per_run(vars_: list, bloques) -> tuple[list, int]:
    r"""An omission followed by an identical one is ONE omission, and is printed once.

    A run of omissions is not twenty disagreements: it is one, over twenty
    words. The apparatus printed them as twenty entries because the collation
    records by column —DN 32 reaches 79 consecutive entries, DN 13 28—,
    and the foot became a list of identical lines. They are joined, and the whole run
    is composed **only once**, with paired marks at the start and at the
    end of the span (N26, since 2026-10-09).

    **Only silences are joined, and only if they are the SAME silence.** Required:
    that neither of the two carries a reading, that they say the same of the same
    witnesses (same set of sigla, same `abbr.`/`om.`, same `everywhere`),
    that they are contiguous IN THE BASE —if between the two there is a word without an entry
    the witness reads it, and joining them would claim an omission that does not exist—,
    and that the run fits inside a block, because an `\edtext` does not cross a
    `\pend` and one that crossed it would fall out of the composition without warning.

    Those the pruning already removed are not joined —abbreviation goes before this point—,
    and so a run cannot swallow an abbreviated span: between the two
    there would be the gap of the pruned entry and contiguity would not hold.
    """
    spans = _block_spans(bloques, vars_)
    out, juntadas = [], 0
    for v in vars_:
        if out and _run_continues(out[-1], v, spans):
            a = out[-1]
            out[-1] = dataclasses.replace(a, base=f'{a.base} {v.base}',
                                          position=v.position, run=True,
                                          concord=tuple(sorted(
                                              set(a.concord) & set(v.concord))),
                                          concord_page={k: c for k, c in
                                                        (v.concord_page or {}).items()
                                                        if k in a.concord} or None,
                                          quiet=_quiet_of_run(a, v))
            juntadas += 1
        else:
            out.append(v)
    return out, juntadas


def _quiet_of_run(a, b):
    """`quiet` of two entries joined into a run (`_una_por_racha`): of each witness, the one
    code over both lemmas (`collate.hushed`)."""
    out = dict(a.quiet or {})
    for s, code in (b.quiet or {}).items():
        out[s] = co.hushed([out[s], code]) if s in out else code
    return out or None


def _run_continues(a, b, tramos: list) -> bool:
    """Does `b` continue exactly the silence of `a`, inside the same block?"""
    if not (_silence(a) and _silence(b)):
        return False
    # **`everywhere` is not joined**, even if both say it: its scope —the
    # `(24×)` of the note— is counted over the lemma NOT joined, and the joined
    # entry claims the scope of a longer span. The number the reader
    # would check would be that of something else.
    if a.always or b.always:
        return False
    # Everything equal —witnesses, label, scope— except the span: it is the same
    # silence, lengthened. `replace` and not the list of fields, which falls behind
    # as soon as the type grows. `run` is made equal on purpose: one already joined
    # once has to be able to keep joining, or the runs would come out in twos.
    if dataclasses.replace(a, base=b.base, position=b.position,
                           run=b.run, concord=b.concord,
                           concord_page=b.concord_page, quiet=b.quiet) != b:
        return False
    if b.position - len(b.base.split()) != a.position:
        return False                    # not contiguous in the base
    return _same_block(a.position - len(a.base.split()) + 1, b.position, tramos)


def _words_of(bloques) -> list:
    """The words of the base IN COLLATION FORM, which is the coordinate
    system the lemmas are in. Counting over the printed text would give
    another number —the trap this project has documented three times—,
    so each word goes through `form`, the same path as the collation."""
    if isinstance(bloques, str):
        bloques = [('bodytext', bloques)]
    raw = ' '.join(b[1] if isinstance(b, (tuple, list)) else b for b in bloques)
    return ' '.join(form(p) for p in raw.split()).split()


def _occurrences(words: list, lemma: str) -> list:
    """The positions where the lemma appears LITERALLY in the base.

    It is the scope the note declares —«at all the occurrences of this
    span»—, and it is counted over the printed form of the lemma, which is what the
    reader can check on their own. Same yardstick as `_times`, but
    returning where and not how many: the collapse needs the place to know whether
    an occurrence falls under a wider span.
    """
    ls = lemma.split()
    if not ls:
        return []
    return [i for i in range(len(words) - len(ls) + 1)
            if words[i:i + len(ls)] == ls]


def _in_widest_span(vars_: list, lemma: str, position: int) -> bool:
    """Does that occurrence of the lemma fall inside an entry with a wider lemma?

    In MN 1 `pathaviṃ` appears 40 times: 24 on its own and 16 inside
    `pathaviṃ pathavito`. Those 16 are not occurrences of THIS span —its reading
    there is something else— and so they do not enter the scope the note declares.

    **The reference version, sweeping `vars_`.** It is the one that defines the rule
    —including non-strict containment— and the one `_collapse_always` used
    until `PLAN-tex-eficiencia.md` (step C); it stays so that the
    property test (`test_tex.py`) has something to compare the index below with, and
    it is not deleted with the change.
    """
    end = position + len(lemma.split()) - 1
    width = len(lemma.split())
    for v in vars_:
        suyo = len(v.base.split())
        start = v.position - suyo
        if suyo <= width:
            continue                     # not wider: it is this same span
        # **Non-strict containment**: the wide span can START with this
        # occurrence —`pathaviṃ pathavito` starts with `pathaviṃ`— and then
        # it is still its own. With a strict `<` none of the 16 was, and the
        # scope of `pathaviṃ` came out as 40 instead of 24.
        if start <= position and end <= v.position - 1:
            return True
    return False


def _occurrence_index(words: list) -> dict:
    """First word → positions where it starts, so as not to sweep the base for
    each lemma looked up (`PLAN-tex-eficiencia.md`, step C)."""
    out: dict = {}
    for i, w in enumerate(words):
        out.setdefault(w, []).append(i)
    return out


def _occurrences_idx(words: list, lemma: str, index: dict) -> list:
    """`_occurrences`, looking only at the positions where the FIRST
    word of the lemma starts —the rest of the comparison is the same— instead of
    trying each position of the base. The result is exact: it is the same
    comparison, made only where it can be true."""
    ls = lemma.split()
    if not ls:
        return []
    n = len(ls)
    return [i for i in index.get(ls[0], ())
            if i + n <= len(words) and words[i:i + n] == ls]


def _span_width_index(todos: list):
    """A function `ancho -> (inicios, máximo_fin)` for `_in_widest_span_idx`.

    For each WIDTH asked, the intervals `[v.posicion - suyo,
    v.posicion - 1]` of the variants STRICTLY wider than it,
    sorted by start, with the running maximum of the end —so the question «is there
    an interval that starts at `pos` or before and reaches `pos + ancho - 1`
    or beyond?» is a binary search over that maximum, not a sweep of `todos`
    for each occurrence. Memoises by `ancho`: in a unit there are few distinct lemma
    widths, so the work is done at most once for each.
    """
    spans = sorted((v.position - len(v.base.split()), v.position - 1,
                    len(v.base.split())) for v in todos)
    cache: dict = {}

    def para(width: int):
        if width not in cache:
            pairs = [(start, end) for start, end, suyo in spans if suyo > width]
            starts = [p[0] for p in pairs]
            max_end, m = [], -1
            for _, end in pairs:
                m = end if end > m else m
                max_end.append(m)
            cache[width] = (starts, max_end)
        return cache[width]
    return para


def _in_widest_span_idx(index, width: int, position: int) -> bool:
    """`_in_widest_span`, with the index of `_span_width_index`."""
    starts, max_end = index(width)
    if not starts:
        return False
    k = bisect.bisect_right(starts, position) - 1
    return k >= 0 and max_end[k] >= position + width - 1


def _times(words: list, lemma: str) -> int:
    ls = lemma.split()
    if not ls:
        return 0
    return sum(1 for i in range(len(words) - len(ls) + 1)
               if words[i:i + len(ls)] == ls)


def _witness_words(txt: dict) -> dict:
    """The text of each witness in collation form, by its internal siglum.

    Same path as `_words_of` for the base: counting in one coordinate
    system and using the result in another is the trap this project
    has documented three times."""
    if not txt:
        return {}
    return {co.SIGLUM[e]: ' '.join(form(p) for p in t.split()).split()
            for e, t in txt.items() if e in co.SIGLUM and t}


def _value(v, s: str):
    """What witness `s` says at `v`, to compare occurrences: the reading,
    or the silence with its label. **Omitting and abbreviating are not the same** (N16): with
    abbreviation in the foot, comparing only the empty reading would group under a
    `throughout` one who omits in some places and abbreviates in others."""
    l = v.readings[s]
    return l if l else ('', v.silent(s))


def _collapse_always(vars_: list, base, texts: dict = None,
                     todos: list = None) -> tuple[list, int]:
    """The witness that reads the same at all the occurrences of the SPAN is said
    once, with «everywhere» and the number of occurrences, and is silent at the others.

    Returns the variants and how many repetitions were saved. An entry left
    without any witness disappears.

    **`vars_` is the PRUNED list and `todos` the raw one, and both are needed.** The
    first thing collapsed is abbreviation, and one of the entries that go
    that way may have a wider lemma than the one being looked at: without
    the raw list, `pathaviṃ` would not see that 16 of its 40 occurrences fall inside
    `pathaviṃ pathavito` —which the pruning no longer has in front of it— and the scope
    would come out as 40 instead of 24. It is measured over the raw one and collapsed over the
    pruned one.
    """
    if base is None:
        return vars_, 0
    words = _words_of(base)
    readings: dict = {}                  # (lemma, siglum) → {reading: times}
    for v in vars_:
        for s, l in v.readings.items():
            # **`v.l.` clauses are not collapsed** (Jorge, 2026-10-07). An
            # «everywhere» claims that the witness reads so at all the
            # occurrences of the span, and of a `v.l.` clause the only thing
            # known is what the editor said IN EACH NOTE: that they coincide does not
            # authorise claiming he said it in all, which is what the word
            # «everywhere» would say. They are printed one by one.
            if is_vl(s):
                continue
            l = _value(v, s)
            readings.setdefault((v.base.strip(), s), {})
            readings[(v.base.strip(), s)][l] = \
                readings[(v.base.strip(), s)].get(l, 0) + 1
    # **The scope is the SPAN, and it is counted.** (Jorge, 2026-10-01.) Until today the
    # condition compared two counts of different sets —the entries that
    # carry that lemma against the occurrences of the lemma in the whole base—, and with that
    # the note over-claimed: `for pathaviṃ Sᵉ~Eᵉ read paṭhaviṃ, Cᵉ reads
    # paṭhaviṃ everywhere` said «at the 40 occurrences» while `Cᵉ` has a
    # key in **1** of the 24 entries of that lemma, because the collapse was decided
    # over the 158 pruned variants and `_match` discards 51 when composing.
    #
    # Now `everywhere` means **«at all the occurrences of THIS
    # span»**, which is what the reader can check by counting, and so the
    # number travels in `reach` and is printed: `everywhere (24×)`. Three things
    # fall from here, and all three are improvements:
    #
    #   · the occurrences of the lemma that fall under a WIDER span stop
    #     blocking — they are not occurrences of this span;
    #   · those with no entry over them stopped blocking too
    #     (they were 27 % in MN 1: `maññi` 7 of 8, `āpaṃ` 11 of 12). **No longer**
    #     (N11, 2026-10-09): without the printed number, an occurrence without an entry
    #     would make the `throughout` false, and it blocks again (see `mayor`);
    #   · `_absorbidas` and its arithmetic are no longer needed, because there is
    #     nothing to absorb: either the occurrence is of this span, or it is not.
    #
    # **And each witness's value has to be the same AT THE OCCURRENCES OF THE
    # SPAN**, which is what makes the claim true. If an entry carries no
    # key for that witness, that occurrence does not count as «reads the same».
    # **Each witness is collapsed over the group where it reads the same, even if they are not
    # ALL the occurrences of the span.** (Jorge, 2026-10-01.) The earlier
    # all-or-nothing rule left out the spans with one exception: in
    # `pathaviṃ pathavito`, 15 of its 16 occurrences read `paṭhaviṃ paṭhavito` and
    # the one at position 1001 reads `paṭhavi` (Sᵉ) and `paṭhaviṃ` (Eᵉ Cᵉ). With the
    # all-or-nothing rule, the fifteen identical entries were printed whole —
    # which is the redundancy left in the foot.
    #
    # Now the LARGEST group is declared: fifteen occurrences are said once and the
    # exception stays printed where it is, which is all the reader
    # needs to place it. Since 2026-10-09 (N11) it says `similarly
    # throughout, except as noted`, without a number, and only if ALL the occurrences
    # of the span have an entry: the exception is noted, and the rest is the same.
    #
    # **An entry is collapsed only if ALL its witnesses have their largest group
    # there**: if one of them is in its exception, the entry is printed —it is
    # one of the exceptions, and silencing it would lose it—.
    word_index = _occurrence_index(words)
    width_index = _span_width_index(todos if todos is not None else vars_)
    ocs_de: dict = {}
    for v in vars_:
        lemma = v.base.strip()
        if lemma not in ocs_de:
            width = len(lemma.split())
            ocs_de[lemma] = [q for q in _occurrences_idx(words, lemma, word_index)
                            if not _in_widest_span_idx(width_index, width, q)]
    # what each witness reads at each occurrence of the span
    coverage: dict = {}                 # (lemma, siglum) → {value: {occurrences}}
    for v in vars_:
        lemma = v.base.strip()
        # **Coordinates again**: `_occurrences` gives 0-based indices and
        # `v.position` counts tokens already seen, 1-based, so the span goes from
        # `posicion - palabras - 1` to `posicion - 2`. With the span shifted one
        # position, the exceptional occurrence matched none and the
        # entry was discarded silently: 16 occurrences and only 15 counted.
        start, end = v.position - len(lemma.split()), v.position - 1
        inside = [q for q in ocs_de.get(lemma, ()) if start <= q <= end]
        for s, l in v.readings.items():
            if is_vl(s):
                continue
            coverage.setdefault((lemma, s), {}).setdefault(_value(v, s), set()).update(inside)
    mayor: dict = {}           # (lemma, siglum) → (value, no. of occurrences, exceptions)
    for k, d in coverage.items():
        order = sorted(d.items(), key=lambda x: -len(x[1]))
        if len(order[0][1]) < 2:
            continue                     # a single occurrence: there is nothing to say
        # **Without a number, `throughout` claims ALL the occurrences of the span**
        # (N11; Jorge, 2026-10-09). While the number —`(6×)`— was printed the
        # reader saw how many it covered; without it, an occurrence where that witness
        # has no entry —it reads like the base, or its reading was pruned— makes it
        # false, and `except as noted` does not save it either, because that exception is not
        # noted anywhere. Measured on the 24-unit sample:
        # 183 of 578 groups were like that. It is grouped only if the witness has an
        # entry at ALL the occurrences of the span.
        covered = set().union(*d.values())
        if covered != set(ocs_de.get(k[0], ())):
            continue
        if len(order) == 1:
            # A single reading over the whole span: `throughout`.
            mayor[k] = (order[0][0], len(order[0][1]), False)
            continue
        # The largest group has to be STRICTLY larger: with 1 against 1 there
        # is no majority to declare, and the `<=` compared lengths of lists that
        # can be equal by chance —a 1-against-1 blocked the collapse
        # of the whole span, which is exactly what this rule exists to avoid.
        if len(order[0][1]) <= len(order[1][1]):
            continue
        # With exceptions, all noted in their place: `similarly throughout,
        # except as noted` (N11).
        mayor[k] = (order[0][0], len(order[0][1]), True)
    # an entry is collapsed if all its witnesses are in their largest group AND
    # all those that read there read the same (if not, the entry is an exception)
    always, reach, declare = set(), {}, {}
    for v in vars_:
        lemma = v.base.strip()
        # **An entry with a `v.l.` clause is not collapsed whole**: the clause
        # has no span scope, so silencing it at all the occurrences
        # but one would lose it —and `everywhere` would claim of it what is not
        # known—. It is printed where it is.
        if any(is_vl(s) for s in v.readings):
            continue
        pairs = [(s, _value(v, s)) for s in v.readings
                 if mayor.get((lemma, s), (None,))[0] == _value(v, s)]
        # **The Mahāsaṅgīti is not required** (2026-10-16): its reading goes in the note of the
        # same word (a single note per lemma), and requiring it also to be in its
        # largest group broke the others' `throughout` (AN 3.62). If the others
        # are grouped and it is not, at those occurrences the note keeps its own.
        required = [s for s in v.readings if s != 'Ms'] or list(v.readings)
        en_pares = {s for s, _ in pairs}
        if not pairs or any(s not in en_pares for s in required):
            continue
        # the scope is the SMALLEST of the groups: the entry is silent at the
        # occurrences all cover, and is surplus where some do not reach
        n = min(mayor[(lemma, s)][1] for s, _ in pairs if s in required or s == 'Ms'
                and required == ['Ms'])
        for s, l in pairs:
            always.add((lemma, s))
            reach[(lemma, s)] = (n, mayor[(lemma, s)][2])
            # **And with which value**, not only that the key is declared. An
            # entry of the same lemma whose reading is NOT the declared one is an
            # exception, and has to be printed: looking only at the key
            # silenced it, because the key was there —`('nigaṇṭhā','Se')`— even though
            # the value was another. The exception disappeared from the foot.
            declare[(lemma, s)] = l
    if not always:
        return vars_, 0
    witness_claim, out, saving = set(), [], 0
    for v in vars_:
        mark, remaining = [], {}
        for s, l in v.readings.items():
            k = (v.base.strip(), s)
            if k not in always or declare[k] != _value(v, s):
                # It is not declared, or IT IS but with another value: in both
                # cases this entry says something the note does not say.
                remaining[s] = l
            elif k not in witness_claim:
                witness_claim.add(k)
                mark.append(s)
                remaining[s] = l
            else:
                saving += 1              # already said: silent here
        if not remaining:
            continue
        # The `reach` key goes ALREADY COMPOSED —`S\\textsuperscript{e}`—, which
        # is what `_note` has in hand when grouping: storing it with the internal
        # code forced whoever prints to recompose the siglum, and the first
        # attempt lost the number because of that, silently.
        # **Only the sigla of `mark` have scope** —those this entry
        # declares—: asking for the others is a `KeyError` that takes the
        # entry away silently. It happened with the exception of a span, which
        # is not in `always` and yet was built with the table of
        # scopes: the exception disappeared from the foot and nobody noticed.
        out.append(dataclasses.replace(
            v, readings=remaining, always=tuple(mark),
            # `(siglum, occurrences, with exceptions)`: the number is not printed
            # (N11) but is kept in the data; the third field chooses between
            # `throughout` and `similarly throughout, except as noted`.
            reach=tuple((sigla(s), *reach[(v.base.strip(), s)])
                          for s in mark if (v.base.strip(), s) in reach)))
    return out, saving


# Neighbouring variants are no longer grouped. They were grouped when the note carried
# lemma and line number and several in a row piled up; with the numbered call
# each one is marked in its place, as in the model. And grouping by proximity had
# a flaw of its own: a formula repeated every eight words chained the
# whole group and all the calls fell on the same word —in MN 116, a
# «1212131213…» of twenty-two consecutive marks.


# **`clave_nota` and `_reading` lived here, and they are gone** (2026-08-15). Both
# were of the era of the bracket and the superscript call: `clave_nota` gave the key by
# which repeated notes were grouped to refer from one to another by its number,
# and `_reading` composed «reading~siglum» with the phonological explanation beside it.
# Nobody called them —neither the module nor the tests— since the note is pinned to
# the line and there is no number to refer to, and since the phonological parenthesis
# was withdrawn. Their docstring still claimed that «the note carries no lemma, the
# call says it», which today is doubly false: the entry opens with the lemma in
# prose and there is no call at all. A dead function with the documentation of another
# era is worse than none: it reads as if it described what the module does.


def keys_of(vars_: list, bloques) -> dict:
    r"""The KEY of each note: `[passage].N` — Diego (Jorge, 2026-10-06).

    It is the coordinate the reader can follow **without knowing which edition we cite**.
    **Today it is not printed** (it was tried the same 2026-10-06 and the entry opens with the
    letter of its call; see `NORMA-aparato.md`, C2): it goes to the acta, where the
    reviewer uses it to name each note.

    **It is made of two things the reader already has in front of them:**

    - the **passage number**, printed at the head of each passage —`[14]`—,
      which is the reference by which the edition cites itself;
    - the **ordinal of the note within that passage**, counted in order.

    So `[14].3` reads «passage 14, third note», and the reader finds it
    going down the text to the `[14]` and counting the calls. **It is returned
    WITHOUT brackets** —`14.3`— because the macro puts them when printing, and so the datum
    and its presentation do not step on each other.

    **Measured before writing it, on 40 catastro units (412 notes): 0 notes
    outside a numbered passage and 0 duplicate keys.** The ordinal is counted per
    passage, not per unit, and so the key is unaware of the pagination: the
    number PRINTED in the call restarts on each page —a separate rule— and
    this one does not, which is just what is needed to be able to cite.

    A note that does not fall in a numbered passage is left without a key: the absence is
    declared with the datum, not by inventing a number.
    """
    if not vars_have_position(vars_):
        return {}
    # Which word opens and closes each block, to place each note. The blocks
    # arrive in two forms —`('rend', text, address, passage)` from the catastro and a
    # loose string in the tests— and both have to be accepted, like `_words_of`:
    # requiring the tuple blew up with `IndexError` as soon as a block came bare.
    if isinstance(bloques, str):
        bloques = [('bodytext', bloques)]
    spans, end = [], 0
    for block in bloques:
        if isinstance(block, (tuple, list)):
            text = block[1] if len(block) > 1 else ''
            paragraph = block[3] if len(block) > 3 else None
        else:
            text, paragraph = block, None
        n = len(text.split())
        spans.append((end + 1, end + n, paragraph))
        end += n

    def pasaje_de(posicion):
        for start, f, paragraph in spans:
            if start <= posicion <= f:
                return paragraph
        return None

    keys, counter = {}, {}
    for v in vars_:
        paragraph = pasaje_de(v.position)
        if paragraph is None:
            continue
        counter[paragraph] = counter.get(paragraph, 0) + 1
        keys[_identity(v)] = f'{paragraph}.{counter[paragraph]}'
    return keys


def _identity(v, posicion: int = None) -> tuple:
    r"""What the key of a variant is looked up by: its lemma and its ABSOLUTE POSITION.

    **`id(v)` does not do**: `co.aparato` builds new variants on each call, so
    the key dictionary and the variant being composed come from two different sets of
    objects and the key was never found —the entry came out without it and
    nothing warned—. Measured: two calls in a row give zero `id()` in common.

    **Nor the bare position**: `_mark` works in coordinates OF THE BLOCK —it adjusts
    each variant with `posicion - desplazamiento`— and the position it carries there is
    relative. That is why the absolute one is passed apart, and it is the one used to distribute
    the keys. Without this all the keys were lost except the first, which is
    exactly the case where the offset is zero.

    And it does not carry the readings: `prune` rewrites them along the way, so including them
    would make the identity change between computing the key and using it.
    """
    return (v.base.strip(), v.position if posicion is None else posicion)


def vars_have_position(vars_: list) -> bool:
    """Do the variants carry a position? Without it there is no key to compute."""
    return bool(vars_) and all(hasattr(v, 'position') for v in vars_)


#: `similarly throughout, except as noted` in the entry (N11). The XML turns it off while
#: it composes its notes (Jorge, 2026-10-15: "for an XML apparatus it is excessively long"):
#: there `throughout` stays alone, without splitting into two groups witnesses that read the same, and
#: who has exceptions goes in an attribute. The PDF does not change.
EXCEPT_IN_NOTE = True


def _note(v, clave: str = None, n: int = None, first: bool = False) -> str:
    r"""An apparatus entry, in the form of `NORMA-aparato.md` (2026-10-09):

        Cᵉ Eᵉ -yo; Sᵉ \emph{omits} throughout

    - **the siglum before the reading**, without parentheses (N4), and the sigla in
      **alphabetical order**, with each `v.l.` superscript after its edition (N2, N3);
    - **the reading in roman** and the editorial in italics (N5), elided with a hyphen
      where it differs (N12, `elide`);
    - the silences, **concordant English verb**: `omits`/`omit`, and `inserts …pe…`
      for the one that abbreviates, where its mark is (N6, N16);
    - `throughout` or `similarly throughout, except as noted`, without a number (N11);
    - different readings separated by semicolons, **without a closing sign** (N9).

    It does not repeat the lemma: the call points to it (N8). `clave` is accepted and not
    printed —it goes to the acta—; `n` is the number `\entradapie` prints as a letter.

    History, for whoever looks for it: the entry was `lemma ] Sᵉ reading` until
    2026-08-13, prose with `for <lemma> Sᵉ reads …;` until 2026-10-06, and
    `reading (Sᵉ);` with `om.` until 2026-10-09.
    """
    # **The entry's number is THE SAME the reader sees in the text**: that of
    # its page, distributed by `distribute_by_printed_page`, and which `\letra` prints as a letter
    # (N24, N25). On 2026-10-06 opening the entry with the passage ordinal was tried
    # —`[438].6`— and it does not work: the number in the text restarts on each page, and whoever
    # counted from the `[438]` would reach a different number from the foot's.
    #
    # `\entradaprimera` marks the first on the page. It compensated a shift
    # of 17.9 pt of the notes box until 2026-10-09; since then that
    # shift is removed at the source and the two macros are the same.
    macro = 'entradaprimera' if first else 'entradapie'
    cabecera = f'\\{macro}{{{n}}}' if n else f'\\{macro}{{}}'
    # Grouped by what will be printed, not only by the reading: two witnesses
    # that are silent do not say the same if one omits and the other abbreviates, and joining them
    # under a single siglum would erase precisely that difference.
    by_reading = {}
    # **The order is alphabetical** (N2): the witnesses are walked by the siglum of their
    # edition, with each `v.l.` after its own (N3). Walking them this way orders at once
    # the sigla inside each clause and the clauses among themselves, which go by
    # their first witness.
    # `(composed siglum, occurrences, with exceptions)` of whoever reads so over the whole
    # span: the third field tells `throughout` from `similarly throughout,
    # except as noted` (N11).
    excepto = {a[0]: a[2] for a in v.reach if len(a) > 2}
    lemma = _nasal(v.base.strip())
    for s in sorted(v.readings, key=_siglum_order):
        l = _nasal(v.readings[s])
        # The one that reads so over the WHOLE span is not grouped with the one that only reads so
        # here: they are two different claims and joining them would extend the
        # `throughout` to one that does not have it checked. Nor the one that does it
        # without exceptions with the one that has them: they would say different things.
        todas = s in v.always
        # An addition (N18) belongs to the three collated witnesses: the reading of a
        # `v.l.` that starts with the lemma is a declaration of its apparatus and is
        # printed as always.
        insert = bool(l) and l.startswith(lemma + ' ') and not is_vl(s)
        # …and the one that writes in full what the base abbreviates (N16, phase 4) is said
        # `in full`, without copying the passage, like the model.
        whole = s in (v.complete or ()) and co.in_full_text(
            s in (v.partial or ()), ((v.extent or {}).get(s) or {}).get('words'))
        by_reading.setdefault((l, '' if l else v.silent(s), todas,
                               todas and EXCEPT_IN_NOTE and excepto.get(sigla(s), False),
                               insert, whole),
                              []).append(sigla(s))
    parts = []
    for (l, silence, todas, con_excepciones, insert, whole), marks \
            in by_reading.items():
        # **The sigla are separated by a space and without parentheses** (N2): `Cᵉ Eᵉ`.
        # The space is non-breaking, so that a clause does not leave its siglum
        # alone at the end of the line.
        mark = '~'.join(marks)
        several = len(marks) > 1
        # The scope goes after the clause, which is where it is truly predicated:
        # glued to the verb it was not known whether it counted the occurrences of the lemma or those of
        # the omission. **In lower case and without a full stop** (Jorge, 2026-10-07), as the
        # PTS prints it.
        #
        # **And IN ITALICS** (N5, `NORMA-aparato.md`): in the model italics are for
        # the editorial —`as n. 1`, `inserts`, `similarly throughout`— and the
        # reading goes in roman. On 2026-10-07 the italics were removed because
        # then italics were the reading's and it was confused with one; with
        # the reading in roman, the reason is reversed.
        # **Without a number** (N11, like the model): the number stays in the data
        # (`reach`), and the claim is true because it is grouped only when the
        # witness has an entry at ALL the occurrences of the span. If one reads
        # something else, it is noted in its place, and the clause says so.
        if not todas:
            reach = ''
        elif con_excepciones:
            reach = ' \\emph{similarly throughout, except as noted}'
        else:
            reach = ' \\emph{throughout}'
        # The scope of a run no longer goes in words —`(31 palabras)`, F10,
        # 2026-10-06—: the paired marks in the text say it (N26).
        # **The siglum goes BEFORE** (N4) and the reading in ROMAN (N5): `Cᵉ -yo`,
        # like the model. The verb of the silence goes in italics, because it is the
        # editorial, and agrees with how many witnesses sign it (N6).
        if whole:
            parts.append(f'{mark} \\emph{{{whole}}}{reach}')
        elif insert:
            # **An addition** (N18, N7; PLAN-collate-norma.md, phase 3): the
            # witness reads the base's word and something more, and `collate`
            # stores it so, `Y X`, so that the acta and the reviewer treat it like
            # any reading. Only the extra is printed, with the model's
            # verb: `Sᵉ inserts X`, the same as `inserts …pe…`.
            verb = _SILENCE['abbr.'][1 if several else 0]
            parts.append(f'{mark} \\emph{{{verb}}} '
                          f'{esc(l[len(lemma) + 1:])}{reach}')
        elif l:
            parts.append(f'{mark} {esc(elide(lemma, l))}{reach}')
        else:
            verb = _SILENCE[silence][1 if several else 0]
            # **The one that abbreviates, where its mark is** (N16; Jorge, 2026-10-09,
            # option 2): `Sᵉ inserts …pe…`, like the model (`Ce inserts …pe…`). It was
            # tried `Sᵉ abridges X … pe … Y`, with what it prints around (P3), and
            # it claimed an extent the colony cannot give.
            # The one that abbreviates: `Sᵉ inserts …pe…`, without the extent (option 2).
            route_decision = ' …pe…' if silence == 'abbr.' else ''
            parts.append(f'{mark} \\emph{{{verb}}}{route_decision}{reach}')
    return cabecera + '{' + _entry(parts) + '}'


#: How many words of the passage written in full the acta keeps after the lemma.
START_IN_FULL = 3


def _claimed(v, s: str, l: str) -> str:
    """What the acta keeps as a witness's reading: what the foot claims.

    For almost everything it is the reading. **For `in full` it is only its start**, as in
    the model (Jackson, SN IV): `Cᵉ in full` is a claim about a POINT,
    the base's mark, and says that there that witness does not abbreviate. It does not copy the
    passage nor delimit it. What can be checked in the source is that: that at
    that place the witness goes on with text, which are the lemma and a few more words.
    Keeping the whole passage (phase 4 of PLAN-collate-norma.md, first version)
    asked the reviewer to place readings of 15 to 250 words in formulaic text, and
    it contradicted 27 % with 96 % of the passages written continuously in the witness.
    """
    if s not in (v.complete or ()):
        return l
    return ' '.join(l.split()[:len(v.base.split()) + START_IN_FULL])


def _entry(partes) -> str:
    """An entry of the foot: the clauses separated by semicolons.

    **It no longer opens with `for <lemma>`** (Jorge, 2026-10-06): the reader has the lemma
    in the text, pointed out by the call. The semicolon separates the
    different readings, and **the entry carries no closing sign** (N9): in the
    model what separates it from the next is the next one's call.
    """
    return '; '.join(partes)


# **The two silences, as a concordant English verb** (N6, `NORMA-aparato.md`):
# `Sᵉ omits`, `Cᵉ Eᵉ omit`, like the model, which does not write `om.` once in the
# volume. The project's distinction between omitting a reading and not repeating a
# formula already given is kept: they are two verbs. The one that abbreviates is said `inserts …pe…`
# where its mark is (Jorge, 2026-10-09, option 2 of phase 5 of
# `PLAN-tex-norma.md`): `abridges` was tried with what it prints around (P3), and
# it claimed an extent the colony cannot give.
#
# The key is still the internal label (`om.`/`abbr.`), which is the one the acta
# keeps and the reviewer reads: what changes is only how it is printed.
#: Since 2026-12-12 the silence is said `absent`, singular and plural alike (Jorge: «omit implica
#: juicio filológico […] absent solo debe decir una cosa: la lectura no está»).
_SILENCE = {'om.': ('absent', 'absent'), 'abbr.': ('inserts', 'insert')}


#: **THE AIR BETWEEN PARAGRAPHS AND AROUND THE TITLES** (Jorge, 2026-10-06:
#: "add space between paragraphs, titles, as the vri xml suggests"). The
#: XML carries no space attributes —`spaceBefore` appears in none—, so
#: «as it suggests» means according to its HIERARCHY: the text goes in passages, the
#: passages are separated, and the titles are separated more because they are not text.
#:
#: The values are in `em`, which scales with the type size: the air has to
#: grow with the text or it stops separating when the type is large.
_AIR = {'parrafo': r'\vspace{0.55em}',
         'estrofa': r'\vspace{0.35em}',
         'titulo': r'\vspace{0.9em}',
         'tras_titulo': r'\vspace{0.45em}'}

VERSE = ('gatha1', 'gatha2', 'gatha3', 'gathalast', 'gatha')
TITLE = ('subhead', 'centre', 'centered', 'hangnum')


def repetition_key(v) -> tuple:
    """The editorial identity of an entry: lemma + readings.

    It is the SAME key with which `prune` counts repetition (tex.py:397), and it has
    to be: if «repeated» were said here by another criterion, the headnote's counter
    and the foot's cross-references would speak of different sets.

    The lemma and the readings and not the printed text, because that is what addresses a
    note: two entries with the same lemma and the same readings claim the same,
    and one can refer to the other. Two with the same lemma and different readings are NOT
    the same note, and so they are not grouped.
    """
    return (v.base.strip(), tuple(sorted(v.readings.items())))


def _variant_page(blocks_dir: list, v, shift: int = 0):
    """The edition's page where the lemma of that variant falls, or None.

    It is looked up by where the lemma OPENS —a variant's position is that of its
    last word— and only the page is returned: the line number is not
    needed to number by page.
    """
    abre = v.position - len(form(v.base.strip()).split()) + 1 + shift
    box = block_of(blocks_dir or [], abre)
    return box[2] if box else None


def number(vars_: list, where: list = None) -> dict:
    r"""Numbers the entries: `{(clave, ordinal): ((id, pagina, numero), False)}`.

    `ordinal` says WHICH OCCURRENCE of that claim it is —0 the first, 1 the
    second…—: `prune` delivers one variant per occurrence, and two identical
    occurrences have the same key, so without the ordinal they cannot be told apart.

    **Each occurrence carries its own number and none is a repetition** (N10,
    2026-10-09); from 2026-10-04 to 2026-10-09 the following ones referred to the
    first. The number runs through the whole unit; the one PRINTED
    restarts on each page, and `distribute_by_printed_page` distributes it reading from the `.aux` on
    which page each note falls (N25). The second field still exists so that
    `_mark` stops if a repetition ever arrives again.
    """
    out, por_clave = {}, {}
    unit_id = 0
    for v in vars_:
        k = repetition_key(v)
        ordinal = por_clave.get(k, 0)
        por_clave[k] = ordinal + 1
        # **Each occurrence carries its own number, and none cross-refers** (N10,
        # `NORMA-aparato.md`; Jorge, 2026-10-09: "cross-referencing between pages NO,
        # because this must work even in a purely digital edition, without
        # pages"). Until today the second occurrence of a claim referred to the
        # number of the first (2026-10-04); with the series restarting per page
        # —and without pages in digital— that number names nothing outside its page.
        # What repeats over a whole span is still grouped by `throughout`.
        unit_id += 1
        # `page` is kept in case it has to be cited; the number is the
        # running position, which `distribute_by_printed_page` splits by page.
        pag = _variant_page(where, v) if where else None
        out[(k, ordinal)] = ((unit_id, pag, unit_id), False)
    return out


def direction(bloques) -> list:
    r"""The blocks of the span with the base edition's ADDRESS, in a list.

    Returns `[(start, end, 'page', offset)]`, with the positions counted in
    the collation's system, which is where the variants' positions are counted. The
    LIST is returned and not a map by position because the consumer looks for where
    a word falls, and **a word may not be in the map**: the lemma of a
    variant is several words and the apparatus addresses it by where it OPENS, which is not
    a variant position and so was in no map —measured on
    MN 2, 17 of 49 entries came out without an address because of this—.

    It is the underlying fix of 2026-10-04 (Jorge: "the numbering format does not
    follow the philological standard"). Until today the apparatus opened each entry with the
    number reledmac gave it when composing, and **those coordinates are of this
    composition, not of the edition**: measured on MN 2, the PDF comes out with 4 pages
    where the base's span takes 8, so a `5,127` points at nothing that
    exists outside this document. A critical apparatus is cited by the page and the
    line OF THE EDITION —`M I 92,15` is the PTS, not the page of whoever
    reprints it—, and the address is raised by `collate.base_directions`.

    THE LINE IS COUNTED RUNNING PER PAGE, which is how the genre cites: it comes from the
    position minus the offset where the page opens.
    """
    out, position, page, abre = [], 0, None, 0
    for block in (bloques if not isinstance(bloques, str)
                   else [('bodytext', bloques, None)]):
        text = block[1]
        where = block[2] if len(block) > 2 else None
        n = len(form(text).split())
        if where:
            pag, _, before = where.partition(':')
            if pag != page:
                page, abre = pag, int(before or 0)
            out.append((position, position + n, page, abre))
        position += n
    return out


def _direction_of(blocks_dir: list, v) -> str:
    r"""The address of ONE variant: `'page,line'`, or empty if not known.

    **The PAGE is printed, not the XML's notation.** The span's datum comes as
    `1.0009` —volume and page of the VRI file, with the page in four
    digits— and that is not a citation: it is a file identifier. Jorge, 2026-10-04:
    "notes like 1.0009,28 look like nothing the pali text society does.
    This is not human-readable". The unit's header declares the volume
    once, and each entry says its page and its line: `9,28`.

    The line counts running within the page —position of the lemma minus where
    the page opens— and points to where the lemma OPENS, not where it ends: the position of
    a variant is that of its last word.
    """
    abre = v.position - len(form(v.base.strip()).split()) + 1
    box = block_of(blocks_dir or [], abre)
    if not box:
        return ''
    _, _, pag, offset = box
    # Both counts are 1-indexed: the first word of the page is
    # line 1, and `desfase` is the (1-indexed) position where the page opens.
    return f'{_page_number(pag)},{abre - offset}'


def _base_header(bloques) -> str:
    r"""The «Base» line of the header, with the edition's VOLUME.

    **The volume is declared here once, and not in each entry** (Jorge,
    2026-10-04: "notes like 1.0009,28 … are not human-readable"). It is how the
    PTS itself does it: `M I 92,15` says the volume inside the citation because the
    citation goes loose, but in the foot of an edition the volume is the same over the whole
    unit and repeating it forty times is noise. The datum carries it —`1.0009` is
    volume 1, page 9—, so it is said where it is said once: here.

    When the unit crosses volumes it is said too, because then it is no longer a
    header datum: it is a change, and silencing it would leave two entries with the same
    page and different provenance.
    """
    volumes = []
    for block in (bloques if not isinstance(bloques, str)
                   else [('bodytext', bloques, None)]):
        pag = block[2].partition(':')[0] if len(block) > 2 and block[2] else ''
        v = page_volume(pag)
        if v and v not in volumes:
            volumes.append(v)
    name = esc(NAMES[co.BASE])
    header = f'{sigla(co.SIGLUM[co.BASE])} = {name}'
    if len(volumes) == 1:
        header += f', vol.~{volumes[0]}'
    elif len(volumes) > 1:
        header += f", vols.~{'--'.join(volumes)}"
    rango = _page_range(bloques)
    if rango:
        header += f' --- {rango}'
    return header


def _page_range(bloques) -> str:
    r"""The edition's pages the unit covers: `pp.~9--16`, or `p.~162`.

    **Where the unit falls, said ONCE** (Jorge, 2026-10-04: "the xml marks
    of the critical apparatus like 170,144 are neither useful nor legible for the user and at
    least, they should not be visible"). The coordinate does not disappear from the document:
    it is said here, which is how editions do it —the reference is declared once
    and each entry carries its number—, instead of repeating it in the forty
    entries of a unit.

    It is computed over the marks of the blocks and comes out empty if there are none, which
    is the case of a unit without layout: then nothing is declared, instead
    of declaring an invented range.
    """
    pages = []
    for block in (bloques if not isinstance(bloques, str)
                   else [('bodytext', bloques, None)]):
        if len(block) < 3 or not block[2]:
            continue
        pag = block[2].partition(':')[0]
        if pag and pag not in pages:
            pages.append(pag)
    nums = [int(p.split('.')[1]) for p in pages if '.' in p]
    if not nums:
        return ''
    if len(set(nums)) == 1:
        return f'p.~{nums[0]}'
    return f'pp.~{min(nums)}--{max(nums)}'


def _page_number(pag: str) -> str:
    """`'1.0009'` → `'9'`. The volume does not go in each entry.

    The XML datum carries volume and page —`1.0009` is volume 1, page 9, with
    the page in four digits—, and the volume is the same over the whole unit: saying it
    in each entry repeats what the header already says, and saying it in the file's
    form does not say it at all. `page_volume` keeps the volume,
    which is needed for the header and to know whether a unit changes it.
    """
    return str(int(pag.split('.')[1])) if '.' in pag else pag


def page_volume(pag: str) -> str:
    """The volume of the VRI file that page belongs to."""
    return pag.split('.')[0] if '.' in pag else ''


def block_of(blocks_dir: list, posicion: int):
    """The block containing that collation position, or None."""
    for inicio, end, page, abre in blocks_dir:
        # 1-indexed positions: the block goes from `inicio + 1` to `fin + 1`.
        if inicio < posicion <= end + 1:
            return inicio, end, page, abre
    return None


def ordinal_of(v, vistas: dict) -> int:
    """Which occurrence this is, within its group, and records it.

    Counts the times the key of `v` has already appeared, and adds its own. It is used
    from `_mark`, which walks the block word by word and needs to know whether
    the one in front is the first of its group or a repetition. It goes here and not
    inside `number` because the ordinal depends on WHERE THE COMPOSITION IS,
    and who knows that is who composes.
    """
    k = repetition_key(v)
    n = vistas.get(k, 0)
    vistas[k] = n + 1
    return n


def _mark(words: list, vars_: list, shift: int,
           numbers: dict = None, vistas: dict = None,
           where: list = None, keys: dict = None,
           first: dict = None, record: list = None,
           count: dict = None) -> str:
    r"""Wraps the variants of ONE block in `\edtext`, reledmac's critical
    note. `desplazamiento` is how many words go ahead in the
    previous blocks, to match the positions.

    **With `numbers` —what `number` returns— each entry carries its call**:
    a superscript letter in the text, placed according to how many words the lemma has
    (N26: on the right, to the left of the second, or in paired marks), and the
    same letter at the head of its entry in the foot. Since 2026-10-09 none
    refers to another (N10). Without `numbers` the foot comes out without calls, pinned to the
    line, which is how it was until 2026-10-04.

    **A single apparatus, and of the four editions**: the declarations of the
    others' apparatus also came in here, in the same entry, and left on
    2026-08-17 by Jorge's decision — the page delivers the four main
    editions and no other witness (see the module header). What
    remains is the collation: the lemmas with a variant and, when nobody disagrees, nothing.
    """
    text = ' '.join(words)
    vistas = {} if vistas is None else vistas
    # `replace` and not listing the fields: here and in `prune` the hand-written
    # list dropped those added later, and silently — the
    # abbreviations were printed as omissions again.
    adjusted = [dataclasses.replace(v, position=v.position - shift)
                 for v in vars_]
    subs = {}
    spans = {d: (h, v) for d, h, v in _match(text, adjusted, count, subs)}

    def clean_lemma(_lemma=None):
        r"""reledmac's lemma prefix, suppressed.

        The entry does not repeat the lemma —the call points to it (N8)—, so
        reledmac's prefix would say it in the foot without anyone asking. An empty
        `\lemma{}` changes only what the foot shows; the body text keeps its
        punctuation intact.
        """
        return '\\lemma{}'

    out, i = [], 0
    # COLLATION words ahead inside this block: it is the lemma's
    # line, and it is counted in the same form as the collation —`form`— because a
    # printed word can be two collation words (`etad avoca`).
    ahead = 0
    while i < len(words):
        if i in spans:
            hasta, v = spans[i]
            lemma = ' '.join(words[i:hasta + 1])
            mark = ''                     # what goes in the BODY, before the text
            # THE ENTRY'S ADDRESS, of the edition and not of this composition.
            # `\linenum{página|línea||}` is the command reledmac documents to
            # fix it (6.2.5): without it the package puts its own, which is that of this
            # page and does not serve to cite. `donde` brings it from `collate`.
            # The block's base address, PLUS the line the lemma takes inside
            # it. Without the second, a VRI paragraph —forty-three
            # words— gives the same address to the five entries that fall
            # inside, and an address that does not tell two entries apart addresses
            # none.
            #
            # **It points to where the lemma OPENS, not where it ends**: `Variante.position`
            # is the position of its LAST word —measured on MN 2, the 17 lemmas
            # of several words come out exact computing the start this way—, and an
            # address that pointed at the end would send the reader to the last word
            # of the lemma instead of the first.
            abre = v.position - len(form(v.base.strip()).split()) + 1
            box = block_of(where or [], abre + shift)
            # `n` and `repite` also hold when not numbering: the by-line mode
            # carries no calls, and without initialising them here the call's branch
            # looks for them and they do not exist.
            pag = lin = n = unit_id = None
            repeat = False
            address = ''
            if box:
                _, _, pag, offset = box
                # The RUNNING line within the page: the position where the lemma
                # opens, minus where the page opens. The first word of the
                # page is line 1.
                lin = abre + shift - offset
                # The PAGE is printed, not the file identifier: `9`, not
                # `1.0009` — see `_direction_of`.
                pag = _page_number(pag)
                # `\linenum` FIXES the address for the package, which is its documented
                # job (§6.2.5). It is not printed —the reader sees the number and the
                # header declares the pages— but it is fixed, so that
                # reledmac's internal references speak of the edition and not of
                # this page.
                address = f'\\linenum{{{pag}|{lin}||}}'
            # **The address is NOT printed** (Jorge, 2026-10-04: "the xml marks
            # of the critical apparatus like 170,144 are neither useful nor legible for the
            # user and at least, they should not be visible"). It is kept in the
            # data —the cross-reference uses it and the header declares it— and not in the
            # entry: what the reader needs to find the variant is the
            # number, which is the one seen beside the word.
            #
            # And with the address out of sight, the cross-reference cannot
            # send to it either: it sends to the entry's NUMBER, which is what the reader
            # can look for in the foot.
            rotula = ''
            option = '[nonum]' if pag else ''
            if numbers is None:
                entry = (f'{rotula}{address}'
                           f'{_note(v, (keys or {}).get(_identity(v, v.position + shift)), n, first.get(_identity(v, v.position + shift), False))}')
            else:
                pair, repeat = numbers.get(
                    (repetition_key(v), ordinal_of(v, vistas)), (None, False))
                # `par` is `(id, page, number)`: the ID identifies the note in the whole
                # unit and the NUMBER is the one printed, which restarts on each
                # page. They are used for different things and so both go.
                unit_id = pair[0] if pair else None
                n = pair[2] if pair else None
                # **No cross-reference** (N10): `number` no longer returns repetitions, so
                # each occurrence opens its whole entry. If one arrived
                # marked as a repetition, `number` has started cross-referring again, and
                # that no longer has a printed form: it stops instead of composing it.
                if repeat:
                    raise ValueError('numera devolvió una remisión: N10 no las admite')
                # The entry opens with ITS NUMBER and its ADDRESS: the number
                # is the one the reader saw beside the word and the
                # address is the edition's page and line, which is what
                # allows citing it.
                # `#1` the id —what names the labels and the number of the
                # entry— and `#2` the number per page, which is what the
                # counter has to be worth there.
                mark = f'\\notacritica{{{unit_id}}}{{{n}}}'
                # The entry's number is put by `\entradapie`, as a letter (N24).
                entry = (f'{rotula}{address}'
                           f'{_note(v, (keys or {}).get(_identity(v, v.position + shift)), n, first.get(_identity(v, v.position + shift), False))}')
            # THE CALL GOES INSIDE THE TEXT, glued to the lemma (Jorge, 2026-10-04:
            # "the critical notes after the word in question are missing, a
            # number in <sup> beside the word that must refer to the same
            # number in the critical apparatus: that is how critical apparatus work").
            # It goes in the second argument of `\edtext` —the one that composes the text— and
            # not in the first, which is the lemma.
            # The call goes GLUED TO THE WORD, and BEFORE ITS PUNCTUATION: the
            # genre writes `hoti¹,` and not `hoti,¹`. The lemma that arrives carries the
            # edition's punctuation —`desessāmi.`, `vuccanti,`— so the closing
            # is separated and the call is put between the word and it.
            #
            # And the LEMMA is wrapped, which is what `\edtext` composes in the text,
            # it is not put before `\Afootnote`: there it would come out before the word
            # —`1 desessāmi`— instead of after, which is where the reader looks for it.
            inside = esc(lemma)
            if unit_id is not None and not repeat:
                core, closing = _part_closing(inside)
                # **The lemma's extent is said by the call's POSITION** (N26,
                # `NORMA-aparato.md`), as in the model, and **without underlining**:
                #   · one word: the call on its right —`wordᵃ`—;
                #   · two words: to the left of the second —`w1 ᵃw2`—, which
                #     in the model means «this word and the previous one»;
                #   · three or more, and the runs: paired marks —`ᵃ–w1 … wn–ᵃ`—.
                # It replaces the underlining of the last word (F9, 2026-10-06) and
                # the call on the first word of a run with its number of
                # words (F10): the paired mark already says where it starts and ends.
                lemma_words = core.split()
                # Closing punctuation goes INSIDE the right call: the padding
                # of the fixed width goes after it, and not between the call and its
                # comma (see `\\llamadader` in the preamble).
                if len(lemma_words) >= 3:
                    core = (f'\\llamadaabre{{{unit_id}}}{{{n}}}{core}'
                              f'\\llamadacierra{{{unit_id}}}{{{n}}}{{{closing}}}')
                elif len(lemma_words) == 2:
                    core = (f'{lemma_words[0]} '
                              f'\\llamadaizquierda{{{unit_id}}}{{{n}}}'
                              f'{lemma_words[1]}{closing}')
                else:
                    core = f'{core}\\llamada{{{unit_id}}}{{{n}}}{{{closing}}}'
                inside = core
            out.append(f'{mark}\\edtext{{{inside}}}'
                       f'{{{clean_lemma(lemma)}'
                       f'\\Afootnote{option}{{{entry}}}}}')
            if record is not None:
                record.append(_record_of(
                    v, unit_id, n, ' '.join(words[i:hasta + 1]), repeat,
                    # **The ABSOLUTE position**, not the block's: inside
                    # `_mark` the variants come lowered to the block, and the
                    # acta is read against the whole unit. Confusing them is
                    # trap no. 1 of this project, and the reviewer uncovered it
                    # by flagging as contradicted thirty claims that were
                    # right: it looked for the lemma where it was not.
                    posicion=v.position + shift,
                    clave=((keys or {}).get(
                        _identity(v, v.position + shift))),
                    primer=words[i]))
                # the notes that fall inside this one (`NEST`): to the acta, marked,
                # and not composed in the PDF. `_note` is called the same as for the
                # others, because `colacionada` takes the text of each entry from there
                # and matches its calls with the acta by order.
                for sd, sh, sv in sorted(subs.get(id(v), ()), key=lambda x: x[2].position):
                    # no number nor call: it is not printed, and counting it in `vistas`
                    # would move the numbering of those that come after
                    segment_id = _identity(sv, sv.position + shift)
                    _note(sv, (keys or {}).get(segment_id), None,
                          (first or {}).get(segment_id, False))
                    record.append(_record_of(
                        sv, None, None,
                        ' '.join(words[sd:sh + 1]), False,
                        posicion=sv.position + shift,
                        clave=(keys or {}).get(segment_id), primer=words[sd])
                        | {'dentro_de': {'posicion': v.position + shift,
                                         'lema': v.base}})
            ahead += len(form(' '.join(words[i:hasta + 1])).split())
            i = hasta + 1
        else:
            out.append(esc(words[i]))
            ahead += len(form(words[i]).split())
            i += 1
    return ' '.join(out)


def _record_of(v, unit_id, n, anchor: str, repeat: bool, posicion: int = None,
             clave: str = None, primer: str = '') -> dict:
    """An acta entry: what was printed, as data.

    The composer writes it **at the moment of composing**, it is not rebuilt
    afterwards, and `revision.py` reads it —which is a separate algorithm and cannot
    ask the collation whether it got it right—. It carries the PRINTED word where the call
    fell, which also lets the placement be checked, and the lemma in collation
    form, which is what has to be looked for in the source.

    The witnesses go with what is claimed of them: the reading, or the silence
    with its internal label (`om.`/`abbr.`; in the foot, `omits` and `inserts …pe…`).
    `remite` is always false since 2026-10-09 (N10: there are no cross-references);
    the field is kept because the reviewer and `senala.py` read it.
    """
    return {
        'clave': clave,
        'id': unit_id,
        'n': n,
        'ancla': anchor,
        'primer': primer,
        'lema': v.base,
        # **Which pruning entry it comes from** (`Variante.indice`): it is the identity
        # that closes the accounting —each kept index has to be here or
        # counted by a mechanism—, and along the way it lets one follow a note to its
        # variant when one has to look at why it was printed so.
        'fuente': v.indice,
        'posicion': v.position if posicion is None else posicion,
        'racha': bool(v.run),
        'remite': bool(repeat),
        'testigos': {s: ({'lectura': _claimed(v, s, l)} if l
                         else {'silencio': v.silent(s)})
                        | ({'completa': True} if s in (v.complete or ()) else {})
                        | ({'parcial': True} if s in (v.partial or ()) else {})
                        | ({'extension': dict(v.extent[s])} if s in (v.extent or {}) else {})
                        | ({'relleno': list(v.filled[s])} if s in (getattr(v, 'filled', None) or {}) else {})
                     for s, l in v.readings.items()},
        # **Where each `v.l.` clause says it from**, so that the reviewer can go
        # to the apparatus that declares it without placing it again. Only the clauses that
        # are really composed: a citation of something not in the entry would be
        # a promise without an addressee.
        'citas': {k: c for k, c in (v.citations or {}).items() if k in v.readings},
        # On which page of each page-read witness the entry falls
        # (`collate.witness_pages`): `{'Ce': 'mn-1:136'}`.
        'paginas': {k: c for k, c in (v.page or {}).items() if k in v.readings},
        # Word address of each reading in its witness (`collate._addresses`):
        # `{'Ce': {'start': ('mn-1:136', 4), 'end': ('mn-1:136', 5), 'check': 'literal'}}`.
        'direcciones': {k: c for k, c in (v.address or {}).items() if k in v.readings},
        # The passage written out after a marked word that is itself another reading
        # (`Variant.unfolded`), in the terms of `testigos`: the card adds it, never reliable.
        'desplegados': {s: {'lectura': ' '.join(x['reading'].split()
                                                [:len(v.base.split()) + START_IN_FULL]),
                            'completa': True} | ({'parcial': True} if x['partial'] else {})
                        | ({'extension': dict(x['extent'])} if x['extent'] else {})
                        | ({'direccion': x['address']} if x['address'] else {})
                        for s, x in (v.unfolded or {}).items()},
        # Witnesses that read the lemma as the base (`Variant.concord`;
        # PLAN-concordancia-con-la-base.md): collation's claim, not yet verified.
        'concuerda': [s for s in (v.concord or ()) if s not in v.readings],
        # and the page of each there, where the verification looks for it (phase 3)
        'paginas_concuerda': {s: c for s, c in (v.concord_page or {}).items()
                              if s in (v.concord or ()) and s not in v.readings},
        # What the collation knows of the witnesses that neither read the lemma as the base
        # nor have a reading in this entry (`Variant.quiet`,
        # PLAN-ediciones-sin-decir.md): `{'Ke': 'om.', 'Ms': 'fuera', 'Ee': 'otro'}`.
        'callan': {s: c for s, c in (v.quiet or {}).items() if s not in v.readings},
        # and of those that say `otro`, the witness's own text there (`Variant.other`)
        'callan_texto': {s: x for s, x in (getattr(v, 'other', None) or {}).items()
                         if s not in v.readings and (v.quiet or {}).get(s) == 'otro'},
        # Witnesses silent here because their edition sends the reader elsewhere for the
        # passage with an explicit reference (`Variant.referred`): `['Ee']`. Not `remite`,
        # which the reviewer reads as a note without claims of its own and skips.
        'pasaje_remitido': list(getattr(v, 'referred', ()) or ()),
    }


def _part_closing(text: str) -> tuple:
    """Separates the final closing punctuation: `'desessāmi.'` → `('desessāmi', '.')`.

    It exists to place the call between the word and its closing. The lemma arrives with
    the edition's punctuation inside —`desessāmi.`, `vuccanti,`— and without separating it
    the call would fall after the full stop, which is where no edition puts it.
    """
    closing = ''
    while text and text[-1] in '.,;:!?”'')]':
        closing = text[-1] + closing
        text = text[:-1]
    return text, closing


def cuerpo(bloques, vars_: list, numbers: dict = None,
           where: dict = None, keys: dict = None,
           primeras: set = None, record: list = None,
           count: dict = None) -> str:
    """Composes the text respecting the layout the VRI proposes.

    Each `<p>` of the XML is a block with its class: prose goes in separate
    paragraphs, verses in stanzas with one verse per line, subtitles
    centred. Flattening everything into one running paragraph —as the first
    version did— turns an edition into a dump.

    An `\\edtext` cannot cross a `\\pend`, so the variants are grouped
    inside each block and never between two.

    `numbers` —what `number` returns— gives each entry its call. Without it,
    the foot comes out without calls, pinned to the line.
    """
    if isinstance(bloques, str):                  # convenience: a prose block
        bloques = [('bodytext', bloques)]

    output, shift = [], 0
    stanza = []
    # Which occurrence of each claim we are at: `_mark` needs to know whether the
    # one in front is the first of its group or a repetition, and that count
    # belongs to the whole composition —of the unit, not of a block—.
    vistas = {}

    def close_stanza():
        if stanza:
            output.append('\\pstart\n\\sangriaverso\n'
                          + ' \\\\\n'.join(stanza) + '\n\\pend')
            stanza.clear()

    seen_passage = None
    primero = True          # the first block carries no air before it
    for block in bloques:
        rend, text = block[0], block[1]
        # The passage number is printed when OPENING each one, and once: a passage is
        # several blocks —133 of MN 116 is seven— and repeating it in each would
        # say it seven times. Blocks without words do not use it up: the passage in
        # verse carries the number in an empty `<p>` and the text in the following ones.
        passage = block[3] if len(block) > 3 else None
        mark_paragraph = ''
        if passage and passage != seen_passage and text.split():
            seen_passage = passage
            mark_paragraph = f'\\parrafo{{{passage}}}'
        words = text.split()
        if not words:
            continue
        n = len(form(text).split())
        mios = [v for v in vars_
                if shift < v.position <= shift + n]
        # **The FIRST entry of each page** is marked: it is the one that carries the
        # shift of the notes box and it has to be cancelled. The page of
        # each note is said by the `.aux`, which already writes it for the distribution.
        #
        # `ultima_plana` lives OUTSIDE the loop: if it were reset in each block,
        # each block would mark its first entry as first of the page and the
        # shift would be cancelled where it should not.
        first = {}
        compound = mark_paragraph + _mark(words, mios, shift,
                                           numbers, vistas, where, keys,
                                           first, record, count)
        shift += n

        # **THE AIR GOES BETWEEN PARAGRAPHS, and inside a `\pstart` it does nothing.**
        # reledmac composes the paragraphs it is given glued together, so `\vspace`
        # has to go before opening the next. Measured: inside the `\pstart`
        # the paragraphs came out together, between them they come out separated.
        spacing = '' if primero and not output else _AIR['parrafo']

        if rend in VERSE:
            if not stanza:
                spacing = spacing + _AIR['estrofa']
            stanza.append(compound)
            if rend == 'gathalast':
                close_stanza()
        elif rend in TITLE:
            close_stanza()
            output.append(spacing + _AIR['titulo'] + '\\pstart\n'
                          '{\\centering\\itshape ' + compound
                          + '\\par}\n\\pend' + _AIR['tras_titulo'])
        else:
            close_stanza()
            output.append(spacing + '\\pstart\n' + compound + '\n\\pend')
        primero = False
    close_stanza()
    return '\n\n'.join(output)


def letter(n: int) -> str:
    """The call `n` as a letter (N24): `a`…`z`, and then `aa`, `bb`, `cc`…"""
    return chr(ord('a') + (n - 1) % 26) * ((n - 1) // 26 + 1)


#: The letters of `\\letra`, up to 260 notes on a page (in the 24-unit sample
#: the maximum is 31).
LATEX_LETTERS = '\\or '.join(letter(n) for n in range(1, 261))


PREAMBLE = r"""\documentclass[11pt,a4paper]{article}
\usepackage[a4paper,margin=2.6cm]{geometry}
\usepackage{fontspec}
\usepackage{reledmac}
%% `refcount`: lee el VALOR de una etiqueta sin componerla. Lo pidió la línea de
%% la remisión —`\getrefnumber{linea:95}`—, que se retiró el 2026-10-09 (N10); se
%% conserva porque quitarlo no se ha comprobado sin efectos en la composición. Sin él, `\ref` dentro del contenido de una nota no resuelve: el aparato
%% escribe ese contenido a un fichero y lo relee, y ahí no hay referencia que
%% valga. Va después de reledmac, que ya trae etoolbox.
\usepackage{refcount}

%% El pali lleva ā ī ū ṃ ṅ ñ ṭ ḍ ṇ ḷ: hace falta una fuente que los traiga y un
%% motor Unicode. Gentium Plus está hecha para transcripción fonética.
\setmainfont{%(fuente)s}

%% Aparato CRÍTICO, clavado al número de línea (Jorge, 2026-08-12). **Hoy**
%% (2026-10-09, `NORMA-aparato.md`) la entrada abre con la letra de su llamada y
%% no con la línea; la lineación sigue, para los números del margen.
%% La lineación es POR PÁGINA, que es como cita la propia PTS (`M I 92,15` es
%% página y línea): el número de línea reinicia en cada plana, así que el pie
%% de cada página empieza en su línea 1 y no acumula nada de la anterior.
%% UNA SOLA SERIE, la A (Jorge, 2026-08-13): el cotejo y lo que las otras
%% ediciones declaran en su propio aparato van en la MISMA entrada, porque dos
%% bandas partían el pie e imprimían dos veces la misma palabra. Quién imprime
%% y quién declara lo dice la sigla anidada, que para eso está.
%% En párrafo corrido, que es como componen el pie las ediciones críticas para
%% que no se coma la página; se lee buscando la línea, no un número de nota.
\lineation{page}
\Xarrangement[A]{paragraph}
%% **Sin el hueco de reledmac en lugar del número de línea** (Jorge, 2026-10-09). Cada
%% nota `[nonum]` lleva delante `\Xinplaceofnumber`, 1em por omisión. En párrafo
%% corrido eso separaba las entradas —sumado a `\Xafternote`, que ya las separa— y
%% sangraba la primera de cada plana. Se compensaba con −17,9 pt en esa entrada, y
%% al depender de cuál abría la plana, el ancho útil de la primera línea del pie
%% cambiaba con el reparto y la paginación oscilaba (DN 22). A cero, ninguna entrada
%% es especial y las separa solo `\Xafternote`.
\Xinplaceofnumber[A]{0pt}
%% Y la separación entre entradas va al FINAL de cada una, no delante: reledmac pone
%% `\Xafternote` delante de cada nota, y en la primera de la plana eso es sangría.
%% Al final de una entrada, el espacio se pierde en el corte de línea, como debe.
\Xafternote[A]{0pt}
%% Y sin el hueco que reledmac pone en lugar del separador del lema: con
%% `\Xnolemmaseparator` mete `\Xinplaceoflemmaseparator` delante del contenido de
%% cada nota, y en la primera de la plana eso era sangría (9 pt medidos en el PDF).
%% Era la otra mitad de los 17,9 pt que se compensaban a mano en esa entrada.
\Xinplaceoflemmaseparator[A]{0pt}
%% La entrada no repite el lema —lo señala la llamada (N8)—, así que el prefijo
%% `lema ]` de reledmac sobra: se emite \lemma{} vacío y se quita el separador.
\Xnolemmaseparator[A]
%% Los números de línea van SIEMPRE a la izquierda (Jorge, 2026-08-13).
%% Estaban en `outer`, el margen EXTERIOR, que en un documento a dos caras
%% alterna: izquierda en el verso y derecha en el recto. Se veían saltando
%% de lado en lado de página en página.
\linenummargin{left}
\firstlinenum{5}
\linenumincrement{5}
%% **Hoy las entradas no imprimen número de línea** (`[nonum]`, F6/N27): esto
%% solo alcanza a una entrada sin dirección, que la imprimiría.
%% EL NÚMERO DE LÍNEA DEL APARATO VA EN NEGRITA (Jorge, 2026-09-30), y solo él:
%% es la dirección de la entrada —sin él, «for hoti Eᵉ reads ahosi» no dice
%% dónde—, así que se busca en el pie y tiene que saltar a la vista. El número
%% del MARGEN no se toca: ahí la negrita no guía nada, y la página se llenaría
%% de tinta negra cada cinco líneas.
%%
%% Va por `\Xwrapnumbers`, que es la orden que reledmac documenta para envolver
%% los números de la nota —pstart, página, línea y anotación—, y NO redefiniendo
%% `\linenumrep`. Se probaron las dos: redefinirlo revienta la compilación con
%% «Missing number, treated as zero» en el primer `\pstart`, porque no solo
%% compone el número, también lo usa el paquete para contar; `\Xwrapnumbers` sí
%% y está pensado para esto. Medido sobre la fonte del PDF: el número del pie
%% sale en `GentiumPlus-Bold` y el del margen y el texto de la nota, no.
\newcommand{\numerosdelpie}[1]{\textbf{#1}}
\Xwrapnumbers{\numerosdelpie}

%% El pali encadena palabras largas sin puntos de corte que LaTeX conozca, así
%% que sin holgura extra se sale del margen. Medido: sin esto, MN 116 desborda
%% en tres líneas.
\emergencystretch=3em
%% Sangría de los versos: la VRI los marca como gāthā y así se componen, una
%% línea por verso y el bloque entrado respecto de la prosa.
\newcommand{\sangriaverso}{\leftskip=2em\relax}   %% reledmac ya usa \stanzaindent
\hbadness=10000

%% EL NÚMERO DE NOTA (Jorge, 2026-10-04). **Hoy** (2026-10-09) cada aparición
%% lleva su entrada y ninguna remite (N10); el número que se imprime reinicia en
%% cada plana y sale como letra (N24, N25). Lo que sigue es el registro de cómo se
%% llegó a escribirlo desde Python.
%%
%% **El contador y las etiquetas van en el CUERPO, y el número lo IMPRIME la
%% entrada** (Jorge, 2026-10-04: «reledmac no trae orden de referencia al número
%% de línea — la librería era necesaria»). Es la separación que hace falta, y
%% costó tres intentos entenderla:
%%
%% - `\label` DENTRO de la nota se escribe cuando la nota se compone en su caja,
%%   y para entonces el contador ya es el de la última: las dos etiquetas salían
%%   con el mismo número, o en blanco. Va en el cuerpo, donde vale lo que vale.
%% - el NÚMERO no puede leerse de una global en el pie: cuando la nota se compone,
%%   la global ya es la de la siguiente. Viaja escrito en el contenido de la nota
%%   —lo pone Python—, y `\numdenota` es ROBUSTA (`\protected\def`) porque el
%%   aparato ESCRIBE el contenido a un fichero y lo relee: una macro sin proteger
%%   se expande en la escritura, y ahí el número todavía no es el suyo.
%% - **LA LÍNEA SÍ SE PUEDE, y es lo que la librería viene a hacer**: reledmac
%%   escribe la línea de cada `\edlabel` en el `.aux`:
%%   `\l@dmake@labels 1|1|0|1||1|{linea:95}`, y `\getrefnumber` la lee en el
%%   cuerpo —donde el `.aux` de la pasada anterior ya está cargado, así que a la
%%   tercera pasada está resuelta—. Se probó antes buscando una orden del paquete
%%   (`\linenumref` no existe) y se dio por imposible; el camino es al revés, y es
%%   el que hace que la remisión se pueda seguir en la página que se tiene delante.
%% **EL NÚMERO REINICIA EN CADA PLANA COMPUESTA, y la primera nota de cada plana
%% es 1** (Jorge, 2026-10-05): «se evitan numeros acumulados abultados como 1000 …
%% asi lo hacen todos los aparatos criticos de obras sobre pali como PTS».
%%
%% **Reinicia por la pagina del PAPEL y no por la de la edicion**, y la diferencia
%% se midio: con el contador siguiendo la pagina de la base, la plana 2 del PDF
%% salia `[3, 4, …, 1, 3, 4 …]` —el numero bajaba a 1 en mitad de la plana y
%% volvia a subir— porque una plana compuesta lleva varias paginas de la edicion.
%% Eso no evita lo que se quiere evitar: quien mira el pie ve la plana.
%%
\newcommand{\notacritica}[2]{%%
  \label{nota:#1}%%
  \edlabel{linea:#1}}%%
%% LA LLAMADA Y EL NUMERO DE LA ENTRADA (Jorge, 2026-10-04). El numero va volado
%% en el texto, pegado a la palabra de la que la nota habla, y el mismo numero abre
%% la entrada del aparato. **Hoy** se imprime como letra (N24).
%%
%% **Los dos numeros los escribe Python y viajan escritos**, en la llamada y en la
%% entrada. No se pueden calcular en LaTeX, y se intento por dos caminos antes de
%% entender por que:
%%
%% - una GLOBAL no vale: el aparato escribe el contenido de la nota a un fichero y
%%   lo relee, y las entradas se componen cuando ya paso el cuerpo entero, asi que
%%   la global valdria lo de la ultima nota —salian `1, 5, 5, 5, 6`—;
%% - y una macro POR NOTA tampoco: el `\gdef` que la define corre al ESCRIBIR el
%%   contenido —pasada 1— y las entradas se componen en la pasada 2, que es otro
%%   proceso. La sonda lo dijo sin lugar a dudas: en el cuerpo `guarda [1]`, y al
%%   componer la entrada `guarda []`.
%%
%% Asi que el numero que se imprime es el que Python calculo, que es el mismo en
%% los dos sitios por construccion. **El contador del cuerpo se queda como
%% COMPROBACION**: `\notacritica` avisa si el numero de Python y el suyo discrepan,
%% que es lo que pasa cuando la paginacion se mueve y el reparto por plana cambia.
%% LA LLAMADA Y EL NUMERO DE LA ENTRADA (Jorge, 2026-10-04). El numero va volado
%% en el texto, pegado a la palabra de la que la nota habla, y el mismo numero abre
%% la entrada del aparato. **Hoy** se imprime como letra (N24).
%%
%% **El numero lo escribe Python en los dos sitios**, no LaTeX: se intento que lo
%% calculara el paquete con una etiqueta de la plana y no vale —`\getrefnumber`
%% sobre una etiqueta escrita en el mismo cuerpo sale vacio, asi que las llamadas y
%% las entradas quedaban SIN NUMERO, y el `.tex` parecia correcto—. Medido en el
%% papel, no en el fichero.
%%
%% `#1` es el id de la nota —lo que nombra sus etiquetas— y `#2` el numero que se
%% imprime, que es el que `reparte_por_plana` reparte por plana.
%% **LA LLAMADA ES UNA LETRA VOLADA, SIN NEGRITA** (N24, `NORMA-aparato.md`), como
%% en el modelo: `a`, `b`, `c`… y, después de la z, `aa`, `bb`, `cc`… (Jorge,
%% 2026-10-09). Python sigue escribiendo NÚMEROS —los reparte por plana
%% `reparte_por_plana`— y `\letra` los imprime como letras: así el reparto, que
%% reescribe números, no cambia. Sustituye al número en negrita del 2026-10-06.
%% Con el argumento vacío —el modo sin números— no imprime nada.
\newcommand{\letra}[1]{\ifx\relax#1\relax\else\ifcase#1\or %(letras)s\fi\fi}
%%
%% **LA LETRA OCUPA SIEMPRE EL MISMO ANCHO** (Jorge, 2026-10-09). La serie reinicia
%% en cada plana, y qué letra lleva una nota depende de en qué plana cae; pero la
%% letra también decide en qué plana cae, porque `dd` es más ancha que `a` y basta
%% para que una línea quepa o no. El reparto oscilaba entre dos estados y no
%% convergía: medido en DN 9, 89 notas quedaban con la letra de la plana anterior
%% tras catorce vueltas. Con un ancho fijo —el de las letras más anchas, `mm` o
%% `ww`, medido en el cuerpo de letra de cada sitio— la paginación ya no depende de
%% la letra.
%%
%% **El relleno va donde no corta nada.** A la derecha de su palabra, detrás de la
%% puntuación —`bahupāyāsāᵃ,␣␣ādīnavo`—, para no separar la llamada de su coma. A
%% la izquierda —lema de dos palabras, apertura de marca—, delante de la letra,
%% que queda pegada a lo suyo. En la letra que abre una entrada del pie, detrás:
%% delante sería sangría en la primera entrada de cada plana.
%%
%% `\protected` porque la entrada del pie se escribe a un fichero y se relee: sin
%% proteger, la cuenta de anchos se expandiría al escribir.
%% **El ancho es el de la letra más ancha que la unidad puede usar en una plana**:
%% de `a` a `z` por omisión —el de la `m` o la `w`—, y más si alguna plana pasa de
%% 26 notas (DN 11 llega a 75: hasta `www`). `\maxllamadas` lo sube
%% `reparte_por_plana` y **nunca lo baja**: si pudiera bajar, el ancho volvería a
%% depender del reparto y el bucle a oscilar. Medirlo con `ww` fijo daba el mismo
%% resultado con mucho más aire detrás de cada llamada.
\newcommand{\maxllamadas}{26}
\newbox\cajaletra
\newdimen\huecollamada
\newcount\cuentaletra
\protected\def\llamadahueco#1{%%
  \sbox\cajaletra{\textsuperscript{#1}}%%
  \huecollamada=0pt \cuentaletra=0
  \loop\advance\cuentaletra by 1
    \sbox2{\textsuperscript{\letra{\the\cuentaletra}}}%%
    \ifdim\wd2>\huecollamada \huecollamada=\wd2 \fi
  \ifnum\cuentaletra<\maxllamadas\repeat
  \advance\huecollamada by -\wd\cajaletra
  \ifdim\huecollamada<0pt \huecollamada=0pt \fi}
\protected\def\llamadader#1#2{\llamadahueco{#1}\usebox\cajaletra#2\hspace*{\huecollamada}}
\protected\def\llamadaizq#1{\llamadahueco{#1}\hspace*{\huecollamada}\usebox\cajaletra}
%% `\llamada{id}{n}{cierre}`: a la derecha de una palabra, con su puntuación.
%% `\llamadaizquierda{id}{n}`: a la izquierda de la segunda palabra de un lema de dos.
\newcommand{\llamada}[3]{\llamadader{\letra{#2}}{#3}}
\newcommand{\llamadaizquierda}[2]{\llamadaizq{\letra{#2}}}
%% **Las marcas pareadas** (N26): un lema de tres palabras o más, y una racha de
%% omisiones, se marca al principio y al final —`ᵃ–… –ᵃ`—, como el modelo. Las dos
%% llevan la misma letra: `reparte_por_plana` las renumera por la identidad de la
%% nota, no por su posición.
\newcommand{\llamadaabre}[2]{\llamadaizq{\letra{#2}}--}
\newcommand{\llamadacierra}[3]{--\llamadader{\letra{#2}}{#3}}
%% **SIN SUBRAYADO** (N26): el alcance del lema lo dice la posición de la llamada.
%% Se retira el `\palabranotada` del 2026-10-06.
%%
%% **EL PIE VA EN PÁRRAFO CORRIDO** (N23), como el modelo: cada entrada abre con su
%% letra volada y sigue la anterior en la misma línea. `\Xarrangement[A]{paragraph}`
%% ya lo pide; lo que lo impedía era la caja de cada entrada (`\parbox` con sangría
%% francesa, 2026-10-06, «como en el png»), que se retira.
%%
%% **La calibración de −17,9 pt de la primera entrada de cada plana se retira**
%% (2026-10-09). Compensaba dos espacios que reledmac pone delante de cada nota
%% —`\Xinplaceofnumber` y `\Xinplaceoflemmaseparator`—, que ahora van a cero junto a
%% `\Xarrangement`. Mientras existió, el ancho útil de la primera línea del pie
%% dependía de qué entrada abría la plana, y eso hacía oscilar el reparto. Las dos
%% macros quedan iguales; `reparte_por_plana` sigue distinguiéndolas.
\newcommand{\entradapie}[2]{\llamadader{\letra{#1}}{}\,#2\hskip 1em plus .4em minus .4em\relax}
\newcommand{\entradaprimera}[2]{\entradapie{#1}{#2}}
%% EL NUMERO DE PASAJE, al frente de cada pasaje. Es la referencia con que la
%% edicion se cita a si misma —`s0201m:178`— y va en negrita y entre corchetes
%% para que no se confunda con el texto ni con las llamadas de nota, que van
%% voladas. El numero solo basta dentro de la unidad: el fichero se declara una
%% vez en la cabecera, porque una unidad del catastro vive en uno solo.
\newcommand{\parrafo}[1]{\textbf{[#1]}\hspace{0.4em}}

%% **Sin remisiones** (N10, `NORMA-aparato.md`; Jorge, 2026-10-09): cada aparición
%% de una lectura lleva su entrada entera, porque la remisión al número de otra
%% nota no funciona sin páginas. La macro `\remision` se fue con ella.
\title{%(titulo)s}
\author{%(autor)s}
\date{}

\begin{document}
\maketitle
\thispagestyle{empty}

\noindent\textbf{Witnesses.} %(testigos)s

\medskip
\noindent\textbf{Base text.} %(base)s

\medskip
\noindent\textbf{Apparatus.} %(nota)s

\bigskip
\hrule
\bigskip

\beginnumbering
%(cuerpo)s
\endnumbering

\end{document}
"""


def _record_body(unit: dict, base, collation, notas: list) -> dict:
    """The whole acta: the unit, its loci in the four editions and the notes.

    The loci come from the table row —the same with which the collation went to
    fetch each text—, and are what the reviewer needs to go to the source without
    asking the aligner anything. `lema_base` is the unit in collation form,
    which is the coordinate system `nota['posicion']` is in.
    """
    u = unit or {}
    loci = {}
    if (u.get('cst') or {}).get('file'):
        loci['vri'] = {'fichero': u['cst']['file'],
                       'paranumeros': [u['cst'].get('paragraph')]}
    if u.get('se'):
        loci['se'] = {'fichero': u['se'].get('file'),
                      'lineas': u['se'].get('lines'),
                      'cita': u['se'].get('ref')}
    if u.get('pts'):
        loci['pts'] = {'cita': u['pts'].get('ref')}
    if (u.get('ke') or {}).get('lines'):
        loci['ke'] = {'fichero': u['ke'].get('file'),
                      'lineas': u['ke'].get('lines'),
                      'cita': u['ke'].get('ref')}
    if (u.get('bjt') or {}).get('file'):
        loci['bjt'] = {'fichero': u['bjt']['file'],
                       'pagina': u['bjt'].get('page')}
    return {
        'unidad': u.get('id'),
        'titulo': u.get('title'),
        'base': co.BASE,
        'loci': loci,
        # The base's words in collation form: the reviewer counts over
        # them and not over the printed text, which is the project's trap no. 1.
        'lema_base': co._for_collation(collation or (base if isinstance(base, str) else '')).split()
        if (collation or isinstance(base, str)) else [],
        'notas': notas,
    }


def vl_variants(units: list, i: int, vars_: list, txt: dict = None) -> tuple:
    """Puts the `v.l.` clauses into the collation's variants, and counts them.

    **They are merged by POSITION, and that is what keeps the page from repeating itself.**
    A clause that falls on a word that already has an entry is added to that
    entry as one more clause —and if it says the same reading as a witness,
    `_note` groups them under one—; only when the word has no entry of its
    own (the four editions print the same there) is a new one opened. Measured
    before doing it: 25–38 % of what the VRI's apparatus declares was already
    printed by the collation, and without merging it would come out twice in the same entry.

    Two clauses of the SAME edition on the SAME word carry different
    keys —`vri-vl`, `vri-vl2`— because the collation's model is a witness
    with one reading per point, and an edition's apparatus can say two things
    of the same place (`satthuvasena` and `satthāravasena` in MN 1). The mark
    printed is the same.

    Returns (variants, count), with the count per edition for the
    headnote: it is what declares that this is composed and how much.

    `txt` is the dictionary `collate.texts` already returned —it is passed
    down so that `testimonio` does not compute it again (`PLAN-tex-eficiencia.md`,
    step A); without it, each `testimonio` function asks for it on its own.
    """
    if not VL_EDITIONS:
        return vars_, {}
    clauses = T.vl_clauses(units, i, editions=VL_EDITIONS, txt=txt)
    if not clauses:
        return vars_, {}
    # which variant covers each collation position
    por_posicion = {}
    for k, v in enumerate(vars_):
        # a `v.l.` clause does not hang from a Mahāsaṅgīti-only note: its
        # silence can span hundreds of words (AN 3.62) and swallowed it
        if v.readings and set(v.readings) == {'Ms'}:
            continue
        length = max(1, len(v.base.split()))
        for p in range(v.position - length + 1, v.position + 1):
            por_posicion.setdefault(p, k)
    count, nuevas = {}, 0
    for c in clauses:
        key = T.VL[c.edicion]
        k = por_posicion.get(c.position)
        if k is not None:
            v = vars_[k]
            if key in v.readings:                    # two notes on the same
                n = 2                                  # word: a different key
                while f'{key}{n}' in v.readings:
                    n += 1
                key = f'{key}{n}'
            vars_[k] = dataclasses.replace(
                v, readings={**v.readings, key: c.lectura},
                citations={**(v.citations or {}), key: c.cita})
        else:
            vars_.append(co.Variant(position=c.position, base=c.lemma,
                                     readings={key: c.lectura},
                                     citations={key: c.cita}))
            por_posicion[c.position] = len(vars_) - 1
            nuevas += 1
        count[c.edicion] = count.get(c.edicion, 0) + 1
    count['nuevas'] = nuevas
    return sorted(vars_, key=lambda v: v.position), count


def document(unit: dict, base, vars_: list, txt: dict, report: dict = None,
              declarations: list = None, collation: str = None,
              bloques=None, tex_path: str = None, record_path: str = None,
              accounting: dict = None, vl: dict = None) -> str:
    r"""The composed unit: the four editions and their collation.

    **`declarations` is not composed** (Jorge, 2026-08-17). It is what the other
    editions declare in their own apparatus —`testimonio.declarations`— and it carries
    the nested siglum, which is where a witness that is not one of the four comes in:
    `SᵉBᵐˢ` are the Burmese manuscripts declared by the Thai, `CᵉBᵉ` the
    Burmese declared by the Sinhalese. This page delivers the four main
    editions and nothing else, so that stays out whole —also the case
    where the inner one IS one of the four, `SᵉEᵉ`, because it is still the
    declaration of one edition about another and not what the four print—.

    The datum is not lost: it is still whole in `testimonio`, which is where it can be
    consulted and measured. It is withdrawn from the page, and the headnote declares it
    so that the reader knows the absence is of this output and not of the
    testimony. The argument is kept so that it can be checked on the
    page that passing it prints NOTHING —if it were removed, that check would be
    over the void—.

    `informe` is the collation's accounting (`collate.aparato`): what was pruned
    and why, which is what the headnote has to say.
    """
    # **Measure with the COLLATION text, compose with the blocks** (Jorge,
    # 2026-10-01). Until today the two were the same argument, and they cannot be:
    # `base` carries the sentence-initial capital and the edition's
    # punctuation —it is what is composed— while `Variante.position` is counted
    # over the collation text, in lower case and without punctuation. Measuring over the
    # blocks gave **135 different words in MN 1 alone** —`evaṃ`/`Evaṃ`,
    # `tatra`/`Tatra`, `bhagavā`/`Bhagavā`— and with that the scope of
    # `everywhere` counted wrong: the foot came out with 22 entries and 8 repetitions
    # where the same datum gives 18 without repeating any.
    #
    # It is this project's trap no. 1 in its most literal form: **two
    # alphabets**, not an offset of one. If `collation` is not passed it is measured over
    # `base`, which is what it did before, so as not to change the contract at once.
    vars_, excluded = prune(vars_, collation if collation is not None else base, txt,
                        bloques)
    # **The accounting** (`PLAN-rendicion.md`): of the entries the pruning keeps,
    # each has to end in an acta note —`source`— or be counted by
    # a named mechanism. What does not square is a mismatch, and it is said.
    # The balance can be asked for from outside (`rendicion=`) so that the console says
    # what was really composed instead of the variants from before the pruning.
    if accounting is not None:
        accounting.clear()
        accounting.update({'conservadas': len(vars_), 'sin_nota': {}})
        mio = accounting
    else:
        mio = {'conservadas': len(vars_), 'sin_nota': {}}
    accounting = mio
    # The note number comes from the SAME variants that are going to be composed, and
    # after the pruning: two that `prune` counts as a repetition are the two
    # that share a number here, and vice versa. It is the same key (`repetition_key`),
    # and so the headnote's counter and the foot's cross-references cannot
    # speak of different sets.
    # The addresses of the blocks —page and line of the EDITION— are computed
    # BEFORE numbering: the page is what restarts the number.
    _dirs = direction(bloques if bloques is not None else base)
    numbers = number(vars_, _dirs) if NUMBERS else None
    # The KEY of each note —`[14].3`—: the passage number and the ordinal of the
    # call inside it. It is not printed (C2 of `NORMA-aparato.md`); it goes to the acta.
    # It is computed here, once, because the ordinal depends on all the notes.
    _keys = keys_of(vars_, bloques if bloques is not None else base)
    # **On which page each note falls, by POSITION.** The `.aux` says the page of each
    # note by its ID, and what `cuerpo` handles are positions; here both
    # things are at hand —the ID is written by `\notacritica` and the variant carries the position—
    # so the matching is done here and not in two places that do not see each other.

    excluded.update(report or {})
    # A witness set aside by the sanity gate is not a witness of this
    # edition: it cannot appear in the list of sigla as if it had declared.
    set_aside = excluded.get('testigos descartados') or {}
    present = [e for e in co.WITNESSES
                 if e in txt and e != co.BASE and co.SIGLUM[e] not in set_aside]
    witnesses = ' \\quad '.join(
        f'{sigla(co.SIGLUM[e])} = {esc(NAMES[e])}' for e in present)
    def plural(n, sing, pl):
        return f'{n} {sing if n == 1 else pl}'

    def lista(xs):
        """Enumeration in Spanish: «Sᵉ, Eᵉ y Cᵉ», not «Sᵉ y Eᵉ y Cᵉ».
        Empty when there are no witnesses, which is the case of an uncollated unit.
        **In English** (N14): `Sᵉ, Eᵉ and Cᵉ`."""
        xs = list(xs)
        if not xs:
            return ''
        return xs[0] if len(xs) == 1 else ', '.join(xs[:-1]) + ' and ' + xs[-1]

    # Only what was really done in THIS unit is declared: a
    # headnote that lists rules without cases declares more than there is.
    who = lista(sigla(co.SIGLUM[e]) for e in present)
    note = []
    # What is NOT composed is said, and goes first: it is the rule that bounds everything
    # else. Silencing it would leave the reader not knowing whether the four editions
    # have nothing more to say or whether it is this output that does not print it — the same
    # confusion `pts.siglas_de` avoids with its None.
    note.append(
        'the apparatus records what the four editions print and, marked '
        '\\emph{v.l.}, what each of them records in its OWN apparatus about the '
        'manuscripts and sub-editions it collated — without naming them, because '
        'that witness is not one of the four, and attributing the reading to it '
        'would require the glossary of each volume')
    if vl:
        # **What was composed is counted** (and what is left out), which is the
        # rule of this note: only what was really done in THIS unit.
        # The `%` below is escaped because in LaTeX it opens a comment.
        parts = []
        for e, n in sorted(vl.items()):
            if e not in ('vri', 'pts', 'bjt'):
                continue
            parts.append(f'{n} from {sigla(co.SIGLUM[e])}')
        if parts:
            nuevas = vl.get('nuevas') or 0
            tail = (f' — {nuevas} '
                    + ('opens an entry of its own' if nuevas == 1
                       else 'open entries of their own')
                    + ', because the collation had nothing to say at that word'
                    ) if nuevas else ''
            note.append('the clauses of each edition’s own apparatus are printed, '
                        'marked \\emph{v.l.}: ' + lista(parts) + tail)
        if vl.get('vri'):
            # What is excluded is declared, and declared WITH its reason: otherwise, the
            # absence reads as the edition having had nothing to say there.
            note.append(
                'from the apparatus of the base text, readings attested only by '
                'the PTS and the Siamese manuscript tradition '
                f'({to_latex("Eᵉ")} and {to_latex("Sᵐˢ")} in its notation) are not '
                'printed: the former is collated here, so its reading is already '
                'given')
        if vl.get('bjt'):
            # And the other side of the same: the Cᵉ is the only one that declares about the
            # other three, so what it says of them is silenced and what it
            # says of its own witnesses comes in, which the page has no other way of having.
            note.append(
                f'from the apparatus of {to_latex("Cᵉ")}, readings it reports for '
                'the three editions collated here '
                f'({to_latex("Bᵉ")}, {to_latex("Sᵉ")} and {to_latex("Eᵉ")}) are not '
                'printed: what those print is already given by the collation, in '
                'their own voice')
    if set_aside:
        # What was NOT collated is part of the edition, and goes first: a
        # unit with one witness fewer is not a unit with fewer variants.
        # The % is escaped: in LaTeX it opens a comment and would eat the rest of the
        # note —precisely the part that says what was NOT collated.
        note.append(
            'not collated: ' + lista(f'{sigla(s)} (shares {v * 100:.0f}\\% of the '
                                     f'vocabulary of the base text)'
                                     for s, v in set_aside.items())
            + ', because the text its reference leads to is not this unit')
    if excluded.get('peyyāla'):
        # It is declared with the breakdown by edition because THAT is the datum that is
        # lost when the mark is not collated: not how many there are, but who abbreviates.
        p = excluded['peyyāla']
        note.append(
            'the abbreviation mark (peyyāla), which each edition places where it '
            'sees fit, is not collated: it occurs in '
            + lista(f'{sigla(s)} {n} {"time" if n == 1 else "times"}'
                    for s, n in p.items()))
    if excluded.get('lecturas desalineadas'):
        # **The alignment did not square word for word, and that is said.**
        # (Jorge, 2026-09-30.) CollateX puts in one column what it cannot
        # align —the PTS writes `paṭhavimme ti` where the VRI has `pathaviṃ meti`—
        # and the entry came out **comparing one word with three**: `for maññi Eᵉ
        # reads maññī paṭhavimme ti`. Those entries are not composed, and here
        # it is declared how many and whose, because an unsaid gap reads as
        # the edition having had nothing to say.
        #
        # It says «word for word» and not «unequal» because that is all
        # the count proves: that the lemma and the reading do not have the same number
        # of words. It does not prove the reading is false —the sequence is the
        # same in both editions— nor that the alignment is wrong; it proves
        # the entry is no use for comparing, which is what is withdrawn.
        cases = excluded['lecturas desalineadas']
        count: dict = {}
        for _, t, _, _ in cases:
            count[t] = count.get(t, 0) + 1
        note.append(
            'entries in which the reading has two or more words more than the '
            'lemma — what the alignment could not match, and which would compare '
            'one word with three — are not printed, and the whole entry is '
            'withdrawn, not just the reading: '
            + lista(f'{sigla(s)} in {plural(n, "entry", "entries")}'
                    for s, n in sorted(count.items())))
    if excluded.get('transpone'):
        # A transposition is not several substitutions, and saying so matters: the
        # apparatus claimed that one edition reads *uttarāya* where the other has
        # *pacchimāya* when what there is is the same list of cardinal points
        # in another order. It is pruned and declared, like abbreviation.
        note.append(
            'the same words in a different order are not printed as a variant: '
            + lista(f'{sigla(s)} in {n} '
                    f'{"place" if n == 1 else "places"}'
                    for s, n in excluded['transpone'].items()))
    # **Additions and `in full`** (N18, N16; PLAN-collate-norma.md, phase 6): how many
    # the unit carries, and how much text of the witnesses without a base word was
    # left unprinted and why, so that its absence does not read as it not
    # being there.
    añadidas = excluded.get('adiciones', 0)
    enteras = excluded.get('escrito entero donde la base abrevia', 0)
    if añadidas or enteras:
        note.append(
            'what a witness reads where the text has nothing is recorded as '
            '\\emph{inserts} (' + plural(añadidas, 'place', 'places') + '); a witness '
            'that writes out a passage the text abbreviates, as \\emph{in full} ('
            + plural(enteras, 'place', 'places') + ')')
    callado = sum(excluded.get(k, 0) for k in (
        'añadido junto a la marca de la base', 'añadido junto a un silencio',
        'añadido que el testigo calla al lado', 'añadido sin palabra delante',
        'in full con sitio ambiguo', 'in full donde el testigo también abrevia',
        'en la marca, con otra lectura delante'))
    if callado:
        note.append(
            'text a witness has where the text has nothing is not printed when '
            'it cannot be placed with confidence — beside its own omission, near '
            'an abbreviation of the text, in an ambiguous position, or where the '
            'witness abbreviates as well (' + plural(callado, 'place', 'places') + ')')
    # `abreviaciones no llamadas om.` is NOT declared here: it counts the same as
    # the line above —the recognised abbreviations— and adding two counts
    # of the same marks is double accounting. The breakdown by edition says
    # more and keeps the place.
    if excluded.get('abrevia sin alcance conocido'):
        # What was NOT known, said where the reader sees it. Silencing it left a
        # silence with the look of success: the edition abbreviates, the apparatus prints
        # «om.», and nothing warned that it was known that it abbreviated but not how far.
        s_ = excluded['abrevia sin alcance conocido']
        note.append(
            'some witnesses are known to abbreviate but not how far, so their '
            'silence there is recorded as an omission, which it may not be — the '
            'one place where the apparatus may claim too much: '
            + lista(f'{sigla(s)} at {plural(n, "point", "points")}'
                    for s, n in s_.items()))
    if excluded.get('abreviación sin marca en su sitio'):
        # The inspection of the label, declared: abbreviation was suspected and
        # could not be sustained with a mark at that point, so the silence is
        # recorded as an omission. Silencing it would leave the reader an `om.` without knowing
        # there was a doubt — and it is the same courtesy as the line above.
        s_ = excluded['abreviación sin marca en su sitio']
        note.append(
            'an abbreviation was suspected but the witness has no mark of its own '
            'at that point, so its silence is recorded as an omission: '
            + lista(f'{sigla(s)} at {plural(n, "point", "points")}'
                    for s, n in s_.items()))
    if excluded.get('tramo base sin acotar'):
        note.append('the extent of the base text could not be determined: what is '
                    'printed is the passage given by the table, not the whole unit')
    divisions = excluded.get('divisiones unidas', 0) + excluded['división de palabra']
    if divisions:
        note.append(f"differences of word division are not recorded "
                    f"({plural(divisions, 'case', 'cases')}): in {who} they are "
                    f"a convention, not a reading")
    # **Nor `-vya-` / `-bya-`** (Jorge, 2026-10-05): the same thing written in
    # two ways according to the tradition —`byākareyyāsīti` and `vyākareyyāsīti`—, not a
    # reading. It is declared because removing it from the foot is not hiding it: the reader has
    # to be able to know that in this edition it is not recorded.
    if excluded.get('geminada'):
        # Gemination is the written junction —`gilāna` + `paccaya` gives
        # `gilānappaccaya`—, not a reading, and the base carries it because its tradition
        # writes it. It is declared: removing it from the foot is not hiding it.
        note.append(f"a single consonant where the base text writes a double one "
                    f"— ‘-p-’ for ‘-pp-’ — is not recorded "
                    f"({plural(excluded['geminada'], 'case', 'cases')}): it is how the "
                    f"juncture is written, not a reading")
    if excluded.get('vya/bya'):
        note.append(f"the difference between -vya- and -bya- is not recorded "
                    f"({plural(excluded['vya/bya'], 'case', 'cases')}): it is a "
                    f"spelling convention of each tradition, not a reading")
    if excluded.get('abreviación'):
        # The witness that abbreviates does NOT disagree: it does not print here a text it
        # printed itself elsewhere. Out of the foot by Jorge's decision
        # (2026-08-13) —it gave the reader neither the reading nor where to look for it—,
        # but declared here, which is what separates removing it from hiding it.
        s_ = excluded['abreviación']
        note.append(
            'a witness that does not repeat a formula already given, and marks it '
            'itself, is recorded where its mark stands, as \\emph{inserts} …pe…, '
            'without claiming how far it abbreviates, and kept apart from '
            'a reading that is not there (\\emph{absent}): '
            + lista(f'{sigla(s)} in {plural(n, "place", "places")}'
                    for s, n in sorted(s_.items())))
    if excluded.get('abreviatura'):
        note.append(f"nor the abbreviation by initials with which "
                    f"{sigla(co.SIGLUM['pts'])} avoids repeating a formula already "
                    f"given — ‘c u’ for ‘cittassa upakkileso’ "
                    f"({plural(excluded['abreviatura'], 'case', 'cases')})")
    if excluded.get('omisión en racha'):
        # **The run of omissions is printed once, and it is declared** (Jorge,
        # 2026-10-06). The reader sees fewer entries than the collation raised
        # —an omission of twenty words arrives split into several columns, and each
        # column was an entry—, and has the right to know that the brevity comes
        # from joining what says the same and not from having counted less. The call
        # goes on the first word and the scope, in words, in the entry itself.
        #
        # **The span is not underlined**: it was tried —it was the form asked for— and in DN 32
        # the runs come out at 8, 11, 31, 72 and 125 words, half a page ruled,
        # which is what the underlining rule avoids since 2026-10-06.
        note.append(
            f"an omission that the aligner splits into several consecutive "
            f"columns is printed as ONE entry, with marks at the beginning and end "
            f"of the passage, because it is one disagreement and not several "
            f"({plural(excluded['omisión en racha'], 'entry joined', 'entries joined')})")
    if excluded.get('sandhi externo'):
        note.append(f"external sandhi is not recorded, being a rule of the "
                    f"language and not a reading: ‘evaṃ cāhaṃ’, ‘evaṃcāhaṃ’, "
                    f"‘evamcāhaṃ’ and ‘evañcāhaṃ’ are the same sequence "
                    f"({plural(excluded['sandhi externo'], 'case', 'cases')})")
    if excluded.get('junturas de sandhi'):
        note.append(f"sandhi junctures are undone where that reconstructs what "
                    f"the base text writes "
                    f"({plural(excluded['junturas de sandhi'], 'case', 'cases')})")
    if excluded.get('everywhere'):
        # Saying it matters: the reader sees a shorter apparatus and has the right to
        # know that the brevity comes from grouping and not from having collated less.
        note.append(
            f"a witness that gives the same reading at every occurrence of a "
            f"passage is recorded once, at the first, marked \\emph{{throughout}} "
            f"— or \\emph{{similarly throughout, except as noted}} if it reads "
            f"otherwise at some occurrences, each exception being recorded where "
            f"it occurs "
            f"({plural(excluded['everywhere'], 'repetition saved', 'repetitions saved')})")
    # **The form of the entry is declared**, because it is a convention and the reader
    # has to be able to read it without guessing: the call's letter, the sigla
    # before the reading and what each call covers (like Jackson in the model).
    note.append(
        r"each entry opens with the letter of its call and gives the witnesses "
        r"before their reading, listing together those with the same reading and "
        r"separating different readings by semicolons — a call to the right of a "
        r"word refers to that word, one to the left of a word to that word and the "
        r"one before it, and a pair of calls, \textsuperscript{a}--\dots"
        r"--\textsuperscript{a}, to everything between them")
    if excluded['repetición']:
        # **The repetition is recorded in its place again, with numbers or without
        # them** (N10; Jorge, 2026-10-09). From 2026-10-04 to 2026-10-09 the
        # repeated one referred to the number of the first, and this line declared it;
        # without cross-references, the sentence is the same in both modes.
        note.append(f"a reading that recurs is recorded again at each place where "
                    f"it occurs "
                    f"({plural(excluded['repetición'], 'case', 'cases')})")

    # **Here it was declared that the omission was not recorded** (2026-09-30), and now
    # there is nothing to declare: since 2026-10-04 the omission is back in the foot as
    # `omits` (Jorge: "put the omissions back in the output"), so the reader
    # sees it where it is and there is no need to warn of a withdrawal that did not happen. The
    # sentence goes with the pruning, and the one left in the abbreviation line
    # —«the omission is recorded»— is true again for the same reason.

    # **The others' declarations were composed here**, and no longer (Jorge,
    # 2026-08-17). They carried the nested siglum —`SᵉBᵐˢ` the Burmese manuscripts
    # according to the Thai, `CᵉBᵉ` the Burmese according to the Sinhalese— and through there
    # a witness that is not one of the four main editions came into the page.
    # They are withdrawn whole, including those that cite another of the four (`SᵉEᵉ`),
    # because a declaration is not what that edition prints. The datum is still
    # whole in `testimonio.declarations` and the rule is declared above, in the
    # headnote: removing it from the foot is not hiding it.
    #
    # The citation of where each edition declares it —`Declaracion.cita`— was left without a
    # consumer when this went. It is not a loss: it was never printed, and it stays
    # where it was for whoever wants to check a note against its source.

    # **The headnote does NOT promise the phonological parenthesis** (2026-08-15).
    # It promised it —«in parentheses, how the close readings differ»—
    # whenever `abugida` was installed, and that parenthesis was withdrawn on
    # 11 August 2026 (see the long comment above). The reader received
    # an instruction to look for something that is not in the foot, which is worse than
    # saying nothing. The distance is still computed and comes out in `--json`.
    # The sentences are written in lower case and the one left first is capitalised
    # here: which one it is depends on what was done in THIS unit. Only
    # the initial letter — `capitalize()` would lower-case everything else and would
    # take the sigla and the Pāli examples with it.
    note_text = ''
    if note:
        t = '; '.join(note)
        note_text = t[0].upper() + t[1:] + '.'

    # **The body is composed ONCE and before writing the acta**, which is what
    # fills it: composing it inside the `return` left the acta empty —it was written
    # before anything existed to note— and an empty acta does not fail, it lies.
    _record: list = []
    body_text = cuerpo(bloques if bloques is not None else base, vars_,
                          numbers, _dirs, _keys,
                          None, _record, accounting['sin_nota'])
    # **The balance, closed here and not promised**: what was composed is what has
    # `source`; the rest has to be counted by a named mechanism. A
    # mismatch is not silenced — it comes out in the composition report and on the
    # console, because the place where an entry is lost is the place where
    # nobody looks.
    accounting['compuestas'] = sum(1 for _n in _record if _n.get('fuente') is not None
                                  and not _n.get('dentro_de'))
    accounting['sin_fuente'] = sum(1 for _n in _record if _n.get('fuente') is None)
    accounting['contadas'] = sum(accounting['sin_nota'].values())
    accounting['descuadre'] = (accounting['conservadas'] - accounting['compuestas']
                              - accounting['contadas'])
    if accounting['descuadre']:
        # A mismatch is not silenced: it is an entry the pruning kept that is
        # neither on the page nor counted by a named mechanism.
        print(f"RENDICIÓN: descuadre de {accounting['descuadre']} en "
              f"{unit.get('id')}: conservadas {accounting['conservadas']}, "
              f"compuestas {accounting['compuestas']}, contadas "
              f"{accounting['contadas']}", file=sys.stderr)
    # **The acta of what was composed** (Jorge, 2026-10-06). It is read by `revision.py`, which is
    # a SEPARATE ALGORITHM: it checks what was claimed against the witness's source,
    # without going through the collation, the colony or the pruning — if it did, it would be
    # judge and party. It carries, per entry, the PRINTED word where the call fell
    # —to be able to check the placement too—, the lemma in collation form and what
    # is claimed of each witness.
    if record_path:
        with open(record_path, 'w') as fh:
            d = _record_body(unit, base, collation, _record)
            d['rendicion'] = accounting
            # the witnesses actually collated in the unit (present and not set
            # aside by the gate): the rules that ask «all the other editions»
            # count these (DECIDE 2 of PLAN-khmer-fase3.md)
            d['cotejados'] = [co.SIGLUM[e] for e in present]
            from foureditions.alignment import own_path
            if own_path.ee_apart(unit.get('id') or '') and 'Ee' not in d['cotejados']:
                d['cotejados'].append('Ee')          # collated apart, without a text in `txt`
            json.dump(d, fh, ensure_ascii=False, indent=1)

    return PREAMBLE % {
        'letras': LATEX_LETTERS,
        'nota': note_text,
        'fuente': SOURCE,
        'titulo': esc(f"{unit['id']} · {unit.get('title', '')}"),
        'autor': esc('foureditions — trial critical edition'),
        'testigos': witnesses or '(ninguno)',
        'base': _base_header(bloques if bloques is not None else base),
        # **It is composed with the BLOCKS, not with `base`**, because each block carries
        # its address in the edition —see `collate.base_directions`— and without it
        # the apparatus is addressed with the coordinates of this composition.
        'cuerpo': body_text,
    }


# ---------------------------------------------------------------- compilation
# What XeLaTeX and reledmac leave along the way: the .aux, the log, one
# file per apparatus series and another per section, and the numbered ones per pass.
REMAINS = ('.aux', '.log', '.out', '.toc', '.end', '.fdb_latexmk',
          '.Aend', '.Bend', '.Cend', '.Dend', '.Eend')


def _clean(tex_path: str) -> None:
    r"""Deletes the leftovers of a previous compilation before starting.

    It is not tidiness: it is correctness. The .aux is reread in the first pass, and if it comes
    from a different preamble it carries commands that no longer exist — on removing `perpage`
    from the preamble, an old .aux still asked for `\pp@pagectr` and the compilation
    died with «Undefined control sequence» on an impeccable document.
    """
    root = os.path.splitext(os.path.abspath(tex_path))[0]
    for ext in REMAINS:
        try:
            os.remove(root + ext)
        except OSError:
            pass
    import glob
    for patron in ('.[0-9]*', '.eledsec*'):
        for f in glob.glob(root + patron):
            try:
                os.remove(f)
            except OSError:
                pass


def _passes(tex_path: str, times: int, pdf: bool = True) -> None:
    """Runs XeLaTeX. With `pdf=False` it does not make the PDF, which is almost never needed.

    **And that is measured time, not a hunch**: a large unit compiles **14
    passes** —2 and then up to 6 rounds of 2—, and of all of them the PDF is only
    needed in the last: what the others leave is the `.aux`, which is where it is read
    on which page each note fell. With `-no-pdf` XeLaTeX writes the `.xdv` and skips
    making the PDF; at the end, `xdvipdfmx` over that `.xdv` gives the same PDF
    the last pass would have given —it is the same program XeLaTeX uses
    inside—. If `xdvipdfmx` were missing, it falls back to a normal pass.
    """
    folder = os.path.dirname(os.path.abspath(tex_path)) or '.'
    for n in range(times):
        order = ['xelatex', '-interaction=nonstopmode', '-halt-on-error']
        if not pdf:
            order.append('-no-pdf')
        order.append(os.path.basename(tex_path))
        r = subprocess.run(order, cwd=folder, capture_output=True, text=True)
        if r.returncode != 0:
            tail = '\n'.join(r.stdout.splitlines()[-25:])
            raise RuntimeError(f'XeLaTeX falló en la pasada {n + 1}:\n{tail}')


def _to_pdf(tex_path: str) -> str:
    """The PDF of that `.tex`: from the `.xdv` if there is one, or from a normal pass if not."""
    root = os.path.splitext(os.path.abspath(tex_path))[0]
    output = root + '.pdf'
    xdv = root + '.xdv'
    if os.path.exists(xdv):
        if shutil.which('xdvipdfmx'):
            r = subprocess.run(['xdvipdfmx', '-q', os.path.basename(xdv)],
                               cwd=os.path.dirname(root), capture_output=True,
                               text=True)
            if r.returncode == 0 and os.path.exists(output):
                return output
        # Without `xdvipdfmx` —or if it failed— it compiles once more, which is the usual.
        _passes(tex_path, 1)
    return output


def _printed_pages_from_aux(tex_path: str) -> dict:
    r"""The page and the line of each note, from the `.aux`: `{id: (plana, linea)}`.

    **The number printed is the note's LINE**, and that was discovered
    looking at what reledmac writes: with the line numbering restarted on each page
    —which is how this is composed— the first note of each page has line 1, the
    second line 2, and so on. Which is exactly the rule asked for.

        \l@dmake@labels 1|3|0|3||1|{linea:1}      ← page 1, line 3
        \l@dmake@labels 2|1|0|8||7|{linea:7}      ← page 2, line 1

    The fields are `page|line|...` and the last the note's id. And **the page of
    `\edlabel` is the right one**, even though that of `\label` is not: `\label` writes the
    page counter when the note's box is composed, which is before the
    page advances; `\edlabel` resolves it with the package's line machinery.
    """
    out, path = {}, tex_path[:-4] + '.aux'
    try:
        with io.open(path, encoding='utf-8', errors='replace') as fh:
            text = fh.read()
    except OSError:
        return out
    for m in re.finditer(r'l@dmake@labels\s+(\d+)\|(\d+)\|[^}]*\{linea:(\d+)\}',
                         text):
        out[m.group(3)] = (int(m.group(1)), int(m.group(2)))
    return out


def distribute_by_printed_page(tex_path: str) -> int:
    r"""Renumbers the `.tex` so that each page starts at 1. Returns how many.

    **Jorge's rule of 2026-10-05**: "On each page, the number of the first
    critical note restarts and is always 1 … that is how all the critical apparatus
    of works on pali like PTS do it". Which word falls on which page **Python does
    not know** —the layout decides it— so it is compiled, read from the PDF on
    which page each note fell, renumbered and recomposed; and repeated until the
    distribution changes nothing, because renumbering can move the pagination.

    It is rewritten by POSITION and not with a map from old numbers to new: the
    old and the new step on each other —old 1 is new 1, and old 7 is new
    1 too— so a map would replace occurrences already changed and leave the
    distribution half done.
    """
    with io.open(tex_path, encoding='utf-8') as fh:
        text = fh.read()
    mark = r'\begin{document}'
    cut = text.index(mark) if mark in text else 0
    cabecera, body = text[:cut], text[cut:]
    identities = re.findall(r'\\notacritica\{(\d+)\}', body)
    if not identities:
        return 0
    sites = _printed_pages_from_aux(tex_path)
    if len(sites) < len(identities):
        return 0
    # **The number printed is the note's POSITION on its page**, not its
    # absolute line: the first of each page is 1 and the following 2, 3… It is the
    # rule asked for, and it comes from ordering each page's notes by their line.
    por_plana = {}
    for unit_id in identities:
        if unit_id not in sites:
            return 0
        por_plana.setdefault(sites[unit_id][0], []).append((sites[unit_id][1], unit_id))
    destino_de = {}
    for pag, notes in por_plana.items():
        # **Ties are broken by document order**, which is `ident`: two notes
        # can fall on the same line —a line of the foot carries several entries—
        # and ordering them only by line leaves them in arbitrary order. Seen in the
        # foot: page 2 printed `4 for vā` before `3 for assa`.
        for n, (_line, unit_id) in enumerate(sorted(notes, key=lambda x: (x[0], int(x[1]))), 1):
            destino_de[unit_id] = n
    target = [destino_de[i] for i in identities]
    # **The width of the call's box goes up if some page asks for more letters**
    # —more than 26 notes, or more than in the previous round—, and never goes down: so the
    # loop ends. DN 11 reaches 75 notes on one page.
    maximum = max(target) if target else 0
    m = re.search(r'\\newcommand\{\\maxllamadas\}\{(\d+)\}', cabecera)
    change_width = bool(m) and maximum > int(m.group(1))
    if change_width:
        cabecera = re.sub(r'(\\newcommand\{\\maxllamadas\}\{)\d+\}',
                          r'\g<1>%d}' % maximum, cabecera)
    # **It also looks at which entries open their page**, not only the numbers: a
    # unit whose notes already carry the right number —all on one page, for
    # example— left here without marking its first entry as `\entradaprimera`,
    # and that entry carried the 17.9 pt shift of the notes box.
    actuales = [(m.group(1), int(m.group(2))) for m in
                re.finditer(r'\\entrada(primera|pie)\{(\d+)\}', body)]
    if actuales == [('primera' if n == 1 else 'pie', n) for n in target] \
            and not change_width:
        return 0
    box = {'n': 0}

    def _entry(_m):
        k = box['n']
        box['n'] += 1
        # **The one renumbered to 1 opens its page**, and is the only one that carries the
        # shift of the notes box: it goes with `\entradaprimera`, which
        # cancels it. The others already start at the margin.
        macro = 'entradaprimera' if target[k] == 1 else 'entradapie'
        return '\\%s{%d}' % (macro, target[k])

    def _call(m):
        # **By the note's identity, not by its position** (N26): a note with
        # paired marks carries TWO calls —`\llamadaabre` and `\llamadacierra`—
        # and both have to carry the same letter.
        return '\\%s{%s}{%d}' % (m.group(1), m.group(2), destino_de[m.group(2)])

    # **The map from identity to page is left written in the `.tex` itself**, because
    # it is the only place where both things are known at once: the id is written by
    # `\notacritica` and the identity is computed by `_identity`, and here they are walked in
    # the same order. `document` reads it in the next pass to know which
    # entry opens each page and cancel the notes box shift for it.
    # It is emitted as a comment: LaTeX does not see it and the datum travels with the document.
    body = re.sub(r'\\(llamada(?:abre|cierra|izquierda)?)\{(\d+)\}\{\d+\}', _call, body)
    body = re.sub(r'\\entrada(?:primera|pie)\{\d+\}', _entry, body)
    with io.open(tex_path, 'w', encoding='utf-8') as fh:
        fh.write(cabecera + body)
    # **The entries that open their page are left written**, which are those
    # renumbered to 1. `document` reads them in the next pass to emit
    # `\entradaprimera` on them instead of `\entradapie`. The POSITION is kept
    # —the word of the text— and not the number: the number changes with the distribution and the
    # position is what the composition has in front of it.
    return len(identities)


def compile_tex(tex_path: str) -> str:
    """Runs XeLaTeX as many times as reledmac needs and returns the PDF's path.

    **Three passes, and no seam** (Jorge, 2026-10-04). Here there was a pass that
    read each note's line from the `.aux` and baked it into the `.tex`, because the
    cross-reference pointed to a composed line number. No longer: **the whole apparatus
    speaks in the edition's coordinates** —page and line of the base— and those
    are composed by Python, which raises them from the layout (`collate`). reledmac
    composes the foot and assigns its line numbering in the margin, which is its job; the
    apparatus's address does not go through the `.aux`.

    Here there was also, before, a rewriting loop to number the notes by
    page, withdrawn on 2026-08-12. Both went for the same reason: the apparatus does not
    need anyone to resolve its identity after composing.
    """
    if not shutil.which('xelatex'):
        raise RuntimeError('no encuentro xelatex; instala TeX Live o usa --solo-tex')
    _clean(tex_path)
    # **THE DISTRIBUTION BY PAGE GOES AFTER THE SECOND PASS.** The note numbers
    # restart on each composed page (Jorge, 2026-10-05) and the number
    # printed is decided by which page each note falls on, which **Python does not know**: the
    # layout decides it. LaTeX knows it, and writes each note's page in the
    # `.aux` with `\edlabel` —`\l@dmake@labels 2|8|0|26||7|{linea:7}`—, so it is
    # compiled, distributed and recomposed.
    #
    # It is compiled TWICE before distributing because in the first the `.aux` has just
    # been born and its pages are not the document's: distributing with them changed
    # nothing —measured, it returned 0— and the foot came out with running numbering.
    #
    # And it iterates until the distribution changes nothing: renumbering can move the
    # pagination, and then the distribution just made is no longer valid. The
    # loop stops when the foot and the page say the same.
    # Two passes for the pagination to settle, and then distribute and
    # recompose until the distribution changes nothing.
    # The passes that only serve to read the `.aux` do not make a PDF (`pdf=False`):
    # with 14 passes in a large unit, thirteen PDFs were thrown in the bin.
    _passes(tex_path, 2, pdf=False)
    if NUMBERS:
        for _ in range(6):
            if not distribute_by_printed_page(tex_path):
                break
            _passes(tex_path, 2, pdf=False)
    return _to_pdf(tex_path)


# Which edition serves as base. It is named by its siglum, as in the apparatus.
CLI_EDITIONS = {'be': 'vri', 'se': 'se', 'ee': 'pts', 'ce': 'bjt'}


@contextlib.contextmanager
def _maximum_speed():
    """Turns on the two C accelerators for this composition, unless the caller
    asked otherwise (Jorge, 2026-10-07: "tex.py must always be as
    efficient as possible, by default it must be configured so").

    Sets `FOUREDITIONS_ALINEADOR` and `FOUREDITIONS_COLMENA` to `c` **only if they are
    not already set** —whoever set them by hand, even to `0` to measure the
    Python path, overrides this— and restores them to how they were on
    exit, so that `tex.main()` called inside another process (a test, a
    script) does not leave the switch on for someone who did not ask for it.

    Without the compiled `.so`, or without its model, the two variables do nothing:
    `cython_alineador.activa_si_toca()` and `colmena._fast_requested()` check
    `disponible()` first, and without that everything stays in Python exactly as
    before this phase — it is the same contract `PLAN-cython.md` and
    `PLAN-generacion.md` already had, not a new one.
    """
    anteriores = {}
    for var in ('FOUREDITIONS_ALINEADOR', 'FOUREDITIONS_COLMENA'):
        anteriores[var] = os.environ.get(var)
        if var not in os.environ:
            os.environ[var] = 'c'
    try:
        yield
    finally:
        for var, value in anteriores.items():
            if value is None:
                os.environ.pop(var, None)
            else:
                os.environ[var] = value


OUTPUT = project_path('salida-tex')


def main(argv: list[str]) -> int:
    with _maximum_speed():
        return _main(argv)


def _main(argv: list[str]) -> int:
    if not argv:
        print(__doc__.strip())
        return 2
    if '--edition' in argv:
        j = argv.index('--edition')
        name = argv[j + 1].lower() if j + 1 < len(argv) else ''
        if name not in CLI_EDITIONS:
            print(f'edición desconocida: {name!r}; usa una de '
                  f'{", ".join(CLI_EDITIONS)}', file=sys.stderr)
            return 1
        co.BASE = CLI_EDITIONS[name]
        argv = argv[:j] + argv[j + 2:]
    tex_only = '--tex-only' in argv
    if '--no-numbers' in argv:
        global NUMBERS
        NUMBERS = False
        argv = [a for a in argv if a != '--no-numbers']
    target = None
    if '-o' in argv:
        target = argv[argv.index('-o') + 1]
        argv = [a for a in argv if a != target]
    q = ' '.join(a for a in argv if not a.startswith('-')).strip()

    units = co._units()
    i = co.locate(units, q)        # the same tolerant search as collate
    if i is None:
        return 1
    base, vars_, txt, report = co.aparato(units, i)
    if not base:
        print(f'{units[i]["id"]}: sin texto de la edición base', file=sys.stderr)
        return 1
    # The blocks WITH THEIR ADDRESS in the base edition: it is what lets each
    # apparatus entry be addressed as the genre does it, by the page and the
    # line of the edition, and not by those of this composition.
    # The blocks with their ADDRESS —page and line of the base— and their PASSAGE
    # NUMBER, which is the reference by which the edition cites itself.
    blocks = co.base_blocks(units, i) or co.layout_base(units, i) or base

    # **The `v.l.` clauses, by default** (Jorge, 2026-10-07). They are merged by
    # position with the collation's and enter the same list, so they go through the
    # pruning and the numberer like any other entry. `vl` is what the
    # headnote declares.
    vars_, vl = vl_variants(units, i, vars_, txt)

    # **The others' declarations are not even raised** (Jorge, 2026-08-17).
    # They were raised here and entered the foot with their nested siglum; the page
    # delivers the four main editions and no other witness, so there
    # is nothing to compose. And they are not raised even to count them: the count
    # would put back into the output exactly what is withdrawn. The datum is still alive in
    # `testimonio.declarations`, which is where it is consulted.
    #
    # With this `--sin-declaraciones` goes too, which existed to turn off what
    # is no longer turned on.

    # **The output goes to `salida-tex/`, not to the root** (Jorge, 2026-10-22): the `.tex`,
    # the PDF, the acta and the by-products of XeLaTeX and reledmac. An `-o` with a folder
    # —`colacionada`'s temporary directory, a test's `tmp_path`— is
    # respected as is; a bare name also goes to `salida-tex/`.
    root = target or units[i]['id'].replace(' ', '-').replace('.', '_')
    if not os.path.dirname(root):
        root = os.path.join(OUTPUT, root)
        os.makedirs(OUTPUT, exist_ok=True)
    path = root + '.tex'
    # **The acta goes beside the `.tex`**, and is always written: it is the input of the
    # review subsystem —`revision.py`—, which needs it with the word where
    # each call fell and with the lemma in collation form. A reviewer without an acta
    # would have to rebuild what was printed, and rebuilding it is deciding it again.
    balance: dict = {}
    with open(path, 'w') as fh:
        fh.write(document(units[i], blocks, vars_, txt, report,
                          collation=base, bloques=blocks, tex_path=path,
                          record_path=root + '.acta.json', accounting=balance, vl=vl))
    # **The accounting on the console** (`PLAN-rendicion.md`): before it said «notes» and
    # counted the variants from BEFORE the pruning —66 in MN 116, with 42 composed—,
    # which is a label that lies. Now it says the balance: what was kept is what was
    # composed plus what a named mechanism took.
    closing = f"{balance['conservadas']} = {balance['compuestas']} + {balance['contadas']}"
    if balance['descuadre']:
        closing += f"  ¡DESCUADRE {balance['descuadre']}!"
    print(f'{path}  ({len(base.split())} palabras, {balance["compuestas"]} notas · '
          f'rendición {closing})')
    if tex_only:
        return 0
    pdf = compile_tex(path)
    print(f'{pdf}  ({os.path.getsize(pdf) / 1024:.0f} kB)')
    return 0


def _run_as_main():
    sys.exit(main(sys.argv[1:]))


if __name__ == '__main__':
    _run_as_main()
