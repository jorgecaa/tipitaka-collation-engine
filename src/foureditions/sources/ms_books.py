# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""ms_books — which Mahāsaṅgīti ids each VRI book holds, in the order of the text.

Phase 1 of `docs/PLAN-ms-mapeo-1a1.md` (Jorge, 2026-12-11: «Sí, guárdalo y empieza la fase 1»).
The Mahāsaṅgīti derives from the VRI, so a whole VRI book (one `.mul.xml` file) can be aligned
with the whole run of Mahāsaṅgīti text it corresponds to, and each unit then takes the Ms words
aligned with its own VRI words. This module only says which run that is.

**The order of the text.** `ms._in_order` sorts ids alphabetically (`pli-tv-bu-vb-ay` before
`pli-tv-bu-vb-pj`), which is not the order of the text. Here:

- every id belongs to a *family*: the id without its trailing number (`pli-tv-bu-vb-sk12` →
  `pli-tv-bu-vb-sk`, `patthana1.10` → `patthana`, `mn10` → `mn`); within a family the numeric
  order (`ms.order`) is the order of the text;
- in the Vinaya and the Abhidhamma the families are ordered by the first Thai page (`syaV.P`)
  the copy's reference files mark in them. Measured 2026-12-11 over the 1,524 ids of those
  books: within every family the numeric order never contradicts the Thai pages (0
  inversions); no two families interleave; where the Mahāsaṅgīti's own paragraph numbers
  (`ms1V_2`) are also marked, they give the same order (0 inversions). The two Pātimokkhas
  carry no page and are left out (the VRI's books here have no Pātimokkha);
- elsewhere a VRI book holds one family (two in `s0510m2`: `tha-ap`, `thi-ap`), ordered by the
  first unit that links it.

**The run of each book.** From the first id any of its units links, to the id before the
first id the next book links, in that order; the last book of a collection runs to the end
of the families it links. Every check of the run is listed by `doubts`.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.sources.ms_books')

import collections
import functools
import json
import os
import re

from foureditions.sources import ms

FAMILY = re.compile(r'[\d.\-]+$')
_SYA = re.compile(r'\bsya(\d+)\.(\d+)\b')
#: the collections whose families are ordered by the Thai pages
PAGED = ('vin', 'abh')
#: Ms words per VRI word outside which a book's run is listed as a doubt
RATIO = (0.8, 1.25)


def family(sc: str) -> str:
    return FAMILY.sub('', sc)


def collection(sc: str) -> str:
    """`vin`, `abh`, `dn`, `mn`, `sn`, `an`, `kn`, `snp`…: the copy's top folder of an id."""
    path = ms.archivos()[sc][0]
    return path.split(os.sep + 'root' + os.sep, 1)[1].split(os.sep, 1)[0]


@functools.lru_cache(maxsize=1)
def first_pages() -> dict:
    """`{id: (Thai volume, page)}`: the first Thai page marked in each id's reference file."""
    out = {}
    for d, _, fs in os.walk(ms.REFERENCE):
        for f in fs:
            if not f.endswith('_reference.json'):
                continue
            sc = f[:-len('_reference.json')]
            with open(os.path.join(d, f), encoding='utf-8') as fh:
                for v in json.load(fh).values():
                    m = _SYA.search(v)
                    if m:
                        out[sc] = (int(m.group(1)), int(m.group(2)))
                        break
    return out


def _vri_files(units: list) -> list:
    """`[(VRI file, [unit index…])]` in the order the table runs, each unit under the file of
    its first VRI passage."""
    from foureditions.alignment import collate as co
    by = collections.OrderedDict()
    for i in range(len(units)):
        sp = co._vri_span(units, i) or []
        if sp:
            by.setdefault(sp[0].file, []).append(i)
    return list(by.items())


@functools.lru_cache(maxsize=1)
def _table_cached() -> tuple:
    from foureditions.alignment import collate as co
    from foureditions.config.runtime import kept_in_run
    return kept_in_run('tabla-ms', lambda: _build(co._units()))


def table() -> dict:
    """`{VRI file: [Ms ids in the order of the text]}` for the corpus table."""
    return _table_cached()[0]


def _build(units: list) -> tuple:
    files = _vri_files(units)
    linked = collections.OrderedDict()          # VRI file → ids its units link, table order
    for f, idx in files:
        ids = []
        for i in idx:
            try:
                ids += [k for k in ms.link(units[i], units)[0] if k not in ids]
            except ms.MSError:
                pass
        linked[f] = ids
    # the families, in the order of the text
    fams = collections.defaultdict(list)
    for sc in ms.archivos():
        fams[(collection(sc), family(sc))].append(sc)
    for v in fams.values():
        v.sort(key=ms.order)
    pages = first_pages()
    first_link = {}
    for n, (f, ids) in enumerate(linked.items()):
        for k, sc in enumerate(ids):
            first_link.setdefault((collection(sc), family(sc)), (n, k))

    def fam_key(cf):
        c, _ = cf
        if c in PAGED:
            ps = [pages[s] for s in fams[cf] if s in pages]
            return (0, c, min(ps) if ps else (10 ** 9, 0), (0, 0))
        return (1, c, (0, 0), first_link.get(cf, (10 ** 9, 0)))
    ordered = [cf for cf in sorted(fams, key=fam_key)
               if not (cf[0] in PAGED and not any(s in pages for s in fams[cf]))]
    seq = [sc for cf in ordered for sc in fams[cf]]
    pos = {sc: n for n, sc in enumerate(seq)}
    # each file's run: from its first linked id to the id before the next file's first
    starts = [(f, min((pos[s] for s in ids if s in pos), default=None))
              for f, ids in linked.items()]
    out = {}
    for n, (f, a) in enumerate(starts):
        if a is None:
            out[f] = []
            continue
        nxt = next((b for _, b in starts[n + 1:] if b is not None and b > a), None)
        if nxt is None or collection(seq[nxt]) != collection(seq[a]):
            # last book of its collection: to the end of the families it links
            nxt = max(pos[fams[(collection(s), family(s))][-1]]
                      for s in linked[f] if s in pos) + 1
        out[f] = seq[a:nxt]
    return out, linked, seq


def doubts() -> list:
    """Rows `(kind, VRI file, detail)` for review: what in the table may be wrong. The Ms/VRI
    word ratio of each run is measured apart (`research/ms_mapping`), as it reads every text."""
    out_, linked, seq = _table_cached()
    rows = []
    owner = {}
    for f, ids in out_.items():
        for s in ids:
            owner.setdefault(s, f)
    pos = {s: n for n, s in enumerate(seq)}
    prev = {}                                   # collection → first position of the last book
    for f, ids in linked.items():
        a = min((pos[s] for s in ids if s in pos), default=None)
        if a is None:
            continue
        c = collection(seq[a])
        if c in prev and a < prev[c]:
            rows.append(('libro fuera de orden', f,
                         'su primer id está antes que el del libro anterior de su colección'))
        prev[c] = a
    for f, ids in linked.items():
        if not ids:
            rows.append(('libro sin ids enlazados', f, ''))
        for s in ids:
            if s not in seq:
                rows.append(('id enlazado fuera del orden', f, s))
            elif owner.get(s) != f:
                rows.append(('id enlazado asignado a otro libro', f, f'{s} → {owner.get(s)}'))
    for s in ms.archivos():
        if s not in owner:
            rows.append(('id de Ms sin libro', '', s))
    return rows


# ── Phase 2: one alignment per book, and each unit's run ──────────────────────────────────
#
# A whole VRI file (every paragraph, also those in no unit: 30,248 words of `abh03m10` are in
# none) is aligned once with its Ms run (`table`), word by word on their letters
# (`collated.letters`), by `sequences.blocks`. Each Ms word keeps its segment and its place
# in it. A unit's Ms run goes from the first to the last Ms word paired with its VRI words,
# with what Ms adds between them. What Ms adds at a border between two units (an unpaired gap
# whose VRI side ends one unit or begins the next):
#
# - a heading segment (a heading of the layout, not body text) goes to the following unit;
# - a closing (`end…` in the layout: a section's or a chapter's end; the sutta's own closing
#   `endsutta` too) goes to the preceding unit;
# - body text goes to the unit whose unpaired VRI words are in the gap; if both units have
#   unpaired VRI words there, it is cut in proportion to them (`straddle`, counted).

HEADING, CLOSING, BODY = 'heading', 'closing', 'body'


@functools.lru_cache(maxsize=64)
def _templates(sc: str) -> dict:
    html = ms.archivos()[sc][1]
    if not html:
        return {}
    with open(html, encoding='utf-8') as fh:
        return json.load(fh)


def segment_kind(sc: str, key: str) -> str:
    """A segment's role in the layout: `heading`, `closing` or `body`."""
    p = (_templates(sc).get(key) or '').split('{')[0]
    if 'end' in p:
        return CLOSING
    if any(x in p for x in ms._EXCLUDED):
        return HEADING
    return BODY


@functools.lru_cache(maxsize=4)
def book_alignment(vri_file: str) -> dict:
    """The alignment of a whole VRI file with its Ms run.

    `vri`: per VRI letter-word, (paragraph index, word index in the paragraph's text);
    `ms`: per Ms raw word, (id, segment key, word index in the segment, letters, kind);
    `ms_letter`: indices in `ms` of the words with letters (the aligned sequence);
    `pairs`: VRI letter-word index → index in `ms` of its identical Ms word."""
    from foureditions.alignment import sequences
    from foureditions.apparatus.collated import letters
    from foureditions.sources import vri as _vri
    v_words, v_where = [], []
    for n, p in enumerate(_vri.paragraphs(vri_file)):
        # «Sāvatthiyaṃ…pe…» is one word of the VRI and two of Ms («Sāvatthiyaṃ …pe…»): to
        # pair them, a VRI word is cut at its «…» (SN 11.23, SN 12.33: the unit's first word
        # did not pair and went to the unit before). Only for the pairing; `(n, k)` keeps the
        # word's place in the paragraph's text, shared by its pieces.
        for k, tok in enumerate(p.text.split()):
            for w in letters(tok.replace('…', ' ').split()):
                if w:
                    v_words.append(w)
                    v_where.append((n, k))
    ms_raw, ms_letter, m_words = [], [], []
    for sc in table().get(vri_file, ()):
        for key, text in ms.segments(sc, con_rotulos=True):
            kind = segment_kind(sc, key)
            for k, raw in enumerate(text.split()):
                # cut at «…» as the VRI's words are («Cakkhuviññāṇe…pe…»): only for the
                # pairing; the raw word, whole, is what the collation receives
                for w in letters(raw.replace('…', ' ').split()):
                    if w:
                        ms_letter.append(len(ms_raw))
                        m_words.append(w)
                ms_raw.append((sc, key, k, raw, kind))
    pairs = {}
    for a, b, size in sequences.blocks(v_words, m_words):
        for d in range(size):
            pairs[a + d] = ms_letter[b + d]
    return {'vri': v_where, 'ms': ms_raw, 'ms_letter': ms_letter, 'pairs': pairs,
            'vri_words': len(v_words), 'v_words': v_words, 'm_words': m_words}


#: **Anchors by id** (Jorge, 2026-12-11: «Sí»). Where texts repeat almost word for word, the
#: whole-book alignment can pair a unit's words with the next unit's repetition: Vv 75 and
#: Vv 76 (the same verses, another mansion's name) were the two units it left worse than the
#: row's id. In the books of suttas, a unit whose ids (`ms.link`) are all in its book's run and
#: linked by no other unit, and whose VRI words no other unit reads, is realigned against
#: those ids' words only; its pairs there replace the book's. Not in the Vinaya and the Abhidhamma (`PAGED`), whose ids are not the units'.
ANCHORS = True


@functools.lru_cache(maxsize=1)
def linking_rows() -> dict:
    """`{Ms id: indices of the table's rows that link it}`, with or without VRI text."""
    from foureditions.alignment import collate as co
    units = co._units()
    out = collections.defaultdict(set)
    for k in range(len(units)):
        try:
            for s_ in ms.link(units[k], units)[0]:
                out[s_].add(k)
        except ms.MSError:
            pass
    return dict(out)


@functools.lru_cache(maxsize=1)
def table_links() -> dict:
    """`{Ms id: rows of the whole table that link it}`, with or without VRI text."""
    from foureditions.alignment import collate as co
    units = co._units()
    out = collections.Counter()
    for k in range(len(units)):
        try:
            out.update(set(ms.link(units[k], units)[0]))
        except ms.MSError:
            pass
    return dict(out)


MARGIN = 30          # letter-words: how far the VRI and Ms may put a text's border apart


def _borders(qs: list, a: int, b: int, al: dict, orig_back) -> tuple:
    """`(qs, before, after)`: the group's Ms letter-words `qs` without the stretches at
    either end that the book paired with VRI text outside `[a, b)`; `before`, `after`: the
    `(VRI word, Ms word)` pairs of the book just outside `qs` that fall inside `[a, b)`.
    Each stretch at most MARGIN long, and next to words the book paired inside."""
    ml = al['ms_letter']
    def side(q):                                        # -1 before, 0 inside, 1 after, None
        ts = orig_back.get(ml[q])
        if not ts:
            return None
        return -1 if max(ts) < a else 1 if min(ts) >= b else 0
    def stretch(seq, outside):
        """How many of `seq`'s first words go out: those paired `outside` (unpaired ones
        between them too), if what follows is paired inside, within MARGIN."""
        last = 0
        for k, q in enumerate(seq[:MARGIN + 1]):
            sd = side(q)
            if sd == 0:
                return last
            if sd is not None and sd != outside:
                return 0
            if sd == outside:
                last = k + 1
        return 0
    if not qs:
        return qs, [], []
    head = stretch(qs, -1)
    tail = stretch(qs[::-1], 1)
    q0, q1 = qs[0], qs[-1]
    kept = qs[head:len(qs) - tail] if head + tail < len(qs) else qs
    def take(seq):                                      # words past the ids paired inside
        out = []
        for q in seq[:MARGIN + 1]:
            sd = side(q)
            if sd is None:
                continue
            if sd != 0:
                return out
            out += [(t, ml[q]) for t in orig_back[ml[q]] if a <= t < b]
        # the book's pairs go on past MARGIN: a repeated formula, not a border (SN 50.1-12
        # reached sn50.13-22, whose row has no VRI text of its own)
        return [] if len(seq) > MARGIN else out
    before = take(list(range(q0 - 1, -1, -1)))
    after = take(list(range(q1 + 1, len(ml))))
    return kept, before, after


def _anchor(al: dict, units: list, vri_of: dict, counts) -> dict:
    from foureditions.alignment import sequences
    pairs = dict(al['pairs'])
    id_letters = collections.defaultdict(list)          # id → its positions in `m_words`
    id_order = list(dict.fromkeys(w[0] for w in al['ms']))

    def textless(s_):
        """An id no row links, or only rows without VRI text in this book: the VRI text it
        answers is inside another unit's (AN 11.118-165's VRI holds paragraphs 166-213 to
        454-501, whose rows AN 11.166-213… have none; SN 50.1-12's, the vaggas 2–4 of
        sn50.13-22…). Returns True when such an id may be taken by its neighbour."""
        rows = linking_rows().get(s_)
        return not rows or all(k not in vri_of for k in rows)
    for q, r in enumerate(al['ms_letter']):
        id_letters[al['ms'][r][0]].append(q)
    # **Rows over exactly the same VRI words are one group** (AN 11.22 to 11.29: eight rows,
    # one VRI text; AN 11.22 links an11.22-29, the others nothing): the group links the union
    # of its rows' ids and is anchored once. Rows that overlap only in part are not anchored:
    # each would take the shared words to its own id (SN 12.82–92 before the groups).
    groups = collections.defaultdict(list)              # (a, b) → its units
    for i, ab in vri_of.items():
        groups[ab].append(i)
    links = {}
    for ab, members in groups.items():
        ids = []
        for i in members:
            try:
                ids += [s_ for s_ in ms.link(units[i], units)[0] if s_ not in ids]
            except ms.MSError:
                pass
        links[ab] = ids
    by_id = collections.Counter(s_ for ids in links.values() for s_ in set(ids))
    back = collections.defaultdict(set)                 # Ms word → VRI letter-words paired with it
    orig_back = collections.defaultdict(set)            # the same, in the book's alignment
    for t, m in al['pairs'].items():
        orig_back[m].add(t)
    for t, m in pairs.items():
        back[m].add(t)
    group_of = {}                                       # VRI letter-word → its group
    for ab in groups:
        for t in range(*ab):
            group_of[t] = ab
    spans = sorted(groups)
    shared = set()
    hi, last = 0, None
    for ab in spans:                                    # partial overlaps, any distance
        if ab[0] < hi:
            shared.update((ab, last))
        if ab[1] > hi:
            hi, last = ab[1], ab
    for ab, ids in links.items():
        if not ids or any(s_ not in id_letters or by_id[s_] > 1 or collection(s_) in PAGED
                          for s_ in ids):
            continue
        if ab in shared:
            counts['unidad sin ancla: comparte texto de la VRI con otra'] += len(groups[ab])
            continue
        # the ids that follow the group's, up to the next id a row links, are its too: the VRI
        # may spell out there what Ms keeps under ids no row has (AN 11.118-165: its VRI goes
        # on through an11.166-213, an11.214-261…; SN 46.38: sn46.38 after sn46.37)
        ext = list(ids)
        k_ = id_order.index(ids[-1]) + 1 if ids[-1] in id_order else len(id_order)
        while k_ < len(id_order) and textless(id_order[k_]):
            ext.append(id_order[k_])
            k_ += 1
        a, b = ab
        # the added ids give the group only the words no other group's VRI is paired with
        # (SN 48.105-114 would take sn48.115-136, which SN 48.83-92 and 93-104 pair with)
        qs = [q for s_ in ids for q in id_letters[s_]] + [
            q for s_ in ext[len(ids):] for q in id_letters[s_]
            if all(a <= t < b for t in back.get(al['ms_letter'][q], ()))]
        # **Borders:** the VRI and Ms may end a text a few words apart (AN 1.81's VRI begins
        # with an1.81, the last line of an1.71-81; Mil 1's ends with «Pubbayogoti…», mil2's
        # first line; Tha-ap 563's with «Namo tassa…», thi-ap1's). Up to MARGIN words at either
        # end of the ids go to the group on whose side the book paired them, and as many words
        # past either end come into the group if the book paired them with its VRI text. A
        # longer stretch is no border but a repetition taken for another (Vv 75, Vv 76).
        qs, before, after = _borders(qs, a, b, al, orig_back)
        local = sequences.blocks(al['v_words'][a:b], [al['m_words'][q] for q in qs])
        # the table's id is not always the unit's whole text (SN 46.38: the VRI joins Ms
        # sn46.37 and sn46.38; the row links the first) nor its own (AN 1.322-365 links
        # an1.333-377, the next row's): the anchor stands if its id pairs as many words as
        # the book's alignment did (2 points of margin: Vv 75, Vv 76), or if the book's
        # alignment did not reach the id at all (SN 48.83-92 went to sn48.115-124's formula)
        #
        # Where the book paired matters more than how much: in a repeated formula it pairs more
        # by spreading over others' repetitions (AN 11.22–29 reached an11.166-213, past
        # an11.118-165, another row's). The book is trusted only if its pairs stay in the
        # group's ids or in ids next to them that no row links (SN 46.38: sn46.37, sn46.38).
        # And an id that pairs under half the words where the book pairs over 90 % is not the
        # unit's text (Nidd II 1 links cnd1; its text is cnd5), unless the id's own words pair
        # (AN 11.118-165: Ms abbreviates, its 63 words all pair with 133 of the VRI's).
        own_book = [pairs[t] for t in range(a, b) if t in pairs]
        n_local = sum(x[2] for x in local)
        trusted = False
        if own_book:
            lo_, hi_ = min(own_book), max(own_book)
            spanned = {al['ms'][m][0] for m in range(lo_, hi_ + 1)}
            trusted = bool(spanned & set(ids)) and \
                all(s_ in ids or textless(s_) for s_ in spanned)
        not_its_text = n_local < 0.5 * len(qs) and n_local < 0.5 * (b - a) \
            and len(own_book) >= 0.9 * (b - a)
        if (trusted and n_local < len(own_book) - 0.02 * (b - a)) or not_its_text:
            counts['ancla rechazada: el id de la tabla empareja menos que el libro'] += 1
            continue
        # it may take its ids' words from a group that has an id of its own elsewhere (Vv
        # 76's words had gone to vv75), not from one with none (AN 1.333-377 has no id; its
        # words are in an1.333-377, which AN 1.322-365 links)
        takes = {group_of.get(t) for q in qs for t in back.get(al['ms_letter'][q], ())} - {ab, None}
        if any(not links.get(g) or set(links[g]) & set(ids) for g in takes):
            counts['ancla rechazada: tomaría palabras de otra unidad sin id propio'] += 1
            continue
        for t in range(a, b):                           # the group's old pairs
            m = pairs.pop(t, None)
            if m is not None:
                back[m].discard(t)
        for q in qs:                                    # others' pairs into its ids
            for t in back.pop(al['ms_letter'][q], ()):
                pairs.pop(t, None)
        for x, y, size in local:
            for d in range(size):
                m = al['ms_letter'][qs[y + d]]
                pairs[a + x + d] = m
                back[m].add(a + x + d)
        lo_t = min((a + x for x, _, size in local if size), default=b)
        hi_t = max((a + x + size - 1 for x, _, size in local if size), default=a - 1)
        for t, m in before + after:
            if t in pairs or any(not a <= u < b for u in back.get(m, ())):
                continue
            if (t < lo_t) if (t, m) in before else (t > hi_t):
                pairs[t] = m
                back[m].add(t)
                counts['palabra de borde: va con el texto de la VRI que empareja'] += 1
        counts['unidad anclada por su id'] += len(groups[ab])
    return pairs


def unit_runs(vri_file: str, units: list = None) -> tuple:
    """`(runs, counts, vri)` for the units whose VRI paragraphs are in this file. `runs`:
    `{unit index: (first, last+1) in book_alignment(vri_file)['ms']}`; `counts`: what was
    decided at the borders; `vri`: `{unit index: (first, last+1) of its VRI letter-words}`;
    `pairs`: the book's pairs, with the anchored units realigned (`_anchor`)."""
    from foureditions.alignment import collate as co
    from foureditions.sources import vri as _vri
    units = units if units is not None else co._units()
    al = book_alignment(vri_file)
    paras = list(_vri.paragraphs(vri_file))
    # A unit's paragraphs are found by number and text, not by identity: `_vri_span` does not
    # always return the objects `paragraphs` gives (Vin VI.57: 79 of `vin02m3`'s 184 units),
    # and it may cut a paragraph where the next unit begins (Vin VI.57's paragraph 101: 226 of
    # its 227 words). Each passage is the file paragraph of its number that contains its text;
    # numbers repeat (Jātaka, Apadāna), so the first such at or after the previous unit's.
    by_number = collections.defaultdict(list)
    for n, p in enumerate(paras):
        by_number[p.number].append(n)
    n_words = len(al['vri'])
    at = collections.defaultdict(list)          # (paragraph, word in its text) → letter-words
    for t, nk in enumerate(al['vri']):
        at[nk].append(t)

    def locate(x, after):
        for n in by_number.get(x.number, ()):
            if n >= after and x.text in paras[n].text:
                k0 = len(paras[n].text[:paras[n].text.index(x.text)].split())
                return n, k0, k0 + len(x.text.split())
        return None

    def letter_range(n, k0, k1):
        ts = [t for k in range(k0, k1) for t in at.get((n, k), ())]
        return (ts[0], ts[-1] + 1) if ts else None
    counts = collections.Counter()
    runs, vri_of = {}, {}
    after = 0
    for i in range(len(units)):
        sp = [x for x in (co._vri_span(units, i) or []) if x.file == vri_file]
        if not sp:
            continue
        for start in (after, 0):                # the table may step back (shared paragraphs)
            found, prev = [], start
            for x in sp:
                got = locate(x, prev)
                if got is None:
                    break
                found.append(got)
                prev = got[0]
            if len(found) == len(sp):
                if start == 0 and after:
                    counts['unidad hallada antes que la anterior'] += 1
                break
        if len(found) < len(sp):
            counts['unidad cuyos párrafos no se hallan en el archivo'] += 1
            continue
        after = found[0][0]
        rs = [r for r in (letter_range(*g) for g in found) if r]
        if not rs:
            counts['unidad sin palabras en la VRI'] += 1
            continue
        vri_of[i] = (rs[0][0], rs[-1][1])
    pairs = _anchor(al, units, vri_of, counts) if ANCHORS else dict(al['pairs'])
    # the ids each unit of the table links, here or not: a border's Ms words of an id that a
    # third unit links go to neither neighbour (SN 48.115-124 to 169-178 have no VRI text;
    # their Ms ids went whole to SN 48.105-114)
    linked_by = collections.defaultdict(set)
    book_ids = set(table().get(vri_file, ()))
    for k in range(len(units)):
        try:
            for s_ in ms.link(units[k], units)[0]:
                if s_ in book_ids:
                    linked_by[s_].add(k)
        except ms.MSError:
            pass
    for i, (a, b) in list(vri_of.items()):
        paired = [pairs[t] for t in range(a, b) if t in pairs]
        if not paired:
            counts['unidad sin palabras emparejadas'] += 1
            del vri_of[i]
            continue
        runs[i] = [paired[0], paired[-1] + 1]
    in_unit = set()
    for a, b in vri_of.values():
        in_unit.update(range(a, b))
    paired_ms = {m: t for t, m in pairs.items()}
    order = sorted(runs, key=lambda k: runs[k][0])
    for i, j in zip(order, order[1:]):
        lo, hi = runs[i][1], runs[j][0]
        if hi < lo:
            counts['tramos que se cruzan'] += 1
            continue
        if hi == lo:
            continue
        gap = range(lo, hi)
        if any(g in paired_ms and paired_ms[g] not in in_unit for g in gap):
            counts['hueco con texto de la VRI que no está en ninguna unidad'] += 1
            continue
        def only(g):
            """The single unit that links this Ms word's id, in the books of suttas."""
            sc_ = al['ms'][g][0]
            ks = linked_by.get(sc_, set())
            return next(iter(ks)) if len(ks) == 1 and collection(sc_) not in PAGED else None
        third = [g for g in gap if only(g) not in (None, i, j)]
        if third:
            # the preceding unit keeps what is its own right after it; the next its start
            counts['hueco con ids de Ms de otra unidad: no va a las vecinas'] += 1
            end = lo                    # closings, and words of ids only it links
            while end < third[0] and (al['ms'][end][4] == CLOSING or only(end) == i):
                end += 1
            runs[i][1] = end
            continue
        kinds = [al['ms'][g][4] for g in gap]
        # closings go back to i, headings forward to j, body by the unpaired VRI words
        cut = lo
        for g, kd in zip(gap, kinds):
            if kd == CLOSING:
                cut = g + 1
        head = next((g for g, kd in zip(gap, kinds) if g >= cut and kd == HEADING), hi)
        body = range(cut, head)
        if len(body):
            ai, bi = vri_of[i]
            aj, bj = vri_of[j]
            last_i = max(t for t in range(ai, bi) if t in pairs)
            first_j = min(t for t in range(aj, bj) if t in pairs)
            un_i, un_j = bi - 1 - last_i, first_j - aj
            # in the books of suttas each word goes first to the unit that alone links its id
            # (SN 11.23's «Sāvatthiyaṃ», of sn11.23, had gone to SN 11.22 by the proportion)
            own_i = [g for g in body if only(g) == i]
            own_j = [g for g in body if only(g) == j]
            by_id_cut = (own_i[-1] + 1) if own_i else (own_j[0] if own_j else None)
            if by_id_cut is not None and all(g >= by_id_cut for g in own_j) \
                    and all(g < by_id_cut for g in own_i):
                counts['frontera cortada por los ids de las unidades'] += 1
                cut = by_id_cut
            elif un_i and un_j:
                counts['frontera repartida en proporción'] += 1
                cut = body.start + round(len(body) * un_i / (un_i + un_j))
            elif un_j:
                cut = body.start
            else:
                cut = body.stop
                if not un_i:
                    counts['texto añadido por Ms en la frontera, sin VRI a ningún lado: a la anterior'] += 1
        runs[i][1] = runs[j][0] = cut
    if order:                                   # closings after the last unit go to it
        last = runs[order[-1]]
        while last[1] < len(al['ms']) and al['ms'][last[1]][4] == CLOSING:
            last[1] += 1
    return {i: tuple(r) for i, r in runs.items()}, counts, vri_of, pairs


#: **The Mahāsaṅgīti's section headings do not reach the collation** (Jorge, 2026-12-11:
#: «Arregla Ms, para evitar rótulos»). Its headings are SuttaCentral's labels, not text
#: (`collated.MS_TITLES`): uninflected stems («pañhāvāra paccayānuloma vibhaṅgavāra hetu» for the
#: VRI's «pañhāvāro paccayānulomaṃ vibhaṅgavāro hetupaccayo») and labels the VRI has not
#: («upādāduka», «vipākattika»). Of the 1,459 Ms sites the XML of 2026-12-11 left with no
#: composed note (`measure_uncovered_sites`), 1,235 were words of an Ms heading. The heading
#: segments still take part in the book's alignment; only the text the unit receives leaves
#: them out. Closings («Paṭhamaṃ.», «…niṭṭhito»), which the VRI also prints, stay.
#: **Back in, marked** (docs/PLAN-titulos.md, D2; Jorge, 2026-12-12: «D2 sí»): each heading word
#: is known to be a title (`layout_kinds.kinds`), and a title is annotated only against a title.
HEADINGS_IN = True


def unit_text(vri_file: str, i: int, runs: dict) -> list:
    """`[(segment key, text)]` of unit `i`'s Ms run: what `collate.texts` takes as
    `pieces['ms']`. A segment cut at a border keeps only its words in the run."""
    al = book_alignment(vri_file)
    a, b = runs[i]
    out = []
    for sc, key, _, raw, kind in al['ms'][a:b]:
        if kind == HEADING and not HEADINGS_IN:
            continue
        if out and out[-1][0] == key:
            out[-1][1].append(raw)
        else:
            out.append((key, [raw]))
    return [(k, ' '.join(ws)) for k, ws in out]


def _cache_key(vri_file: str) -> str:
    """What the runs of a book depend on: this module, the VRI file, the Ms segments of its
    run. Not the letter normalization (`collated.letters`) nor `ms.link`'s table."""
    import hashlib
    from foureditions.sources import vri as _vri
    h = hashlib.sha1(open(__file__, 'rb').read())
    for p in _vri.paragraphs(vri_file):
        h.update(f'{p.number}\t{p.text}\n'.encode())
    for sc in table().get(vri_file, ()):
        for key, text in ms.segments(sc, con_rotulos=True):
            h.update(f'{key}\t{text}\n'.encode())
    return h.hexdigest()[:16]


@functools.lru_cache(maxsize=None)
def book_texts(vri_file: str) -> dict:
    """`{unit id: [(segment key, text)]}` of every unit whose VRI text is in `vri_file`:
    the Ms the collation receives with `collate.MS_BOOKS`. Kept on disk under
    `.cache-cotejo/ms-tramos/`, by `_cache_key`."""
    from foureditions.alignment import collate as co
    from foureditions.config.runtime import project_path
    root = project_path('.cache-cotejo', 'ms-tramos')
    path = os.path.join(root, f'{vri_file}-{_cache_key(vri_file)}.json')
    if os.path.exists(path):
        with open(path, encoding='utf-8') as fh:
            return {k: [tuple(x) for x in v] for k, v in json.load(fh).items()}
    units = co._units()
    runs = unit_runs(vri_file, units)[0]
    out = {units[i]['id']: unit_text(vri_file, i, runs) for i in runs}
    os.makedirs(root, exist_ok=True)
    tmp = f'{path}.{os.getpid()}.tmp'       # several processes may make it at once
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(out, fh, ensure_ascii=False)
    os.replace(tmp, path)
    return out


def unit_pieces(units: list, i: int):
    """`[(segment key, text)]` of unit `i`'s Ms by the book mapping, or `None` when its VRI
    text is in no book with Ms, or its passages were not found there (the caller then reads
    the row's id). A unit over two VRI files takes its run in each, in order."""
    from foureditions.alignment import collate as co
    files = list(dict.fromkeys(x.file for x in (co._vri_span(units, i) or [])))
    if not files or any(f not in table() for f in files):
        return None
    out = []
    for f in files:
        got = book_texts(f).get(units[i]['id'])
        if got is None:
            return None
        out += got
    return out
