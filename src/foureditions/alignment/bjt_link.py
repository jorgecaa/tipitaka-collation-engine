#!/usr/bin/env python3
"""enlace_bjt — places our units with the index the BJT publishes.

The table's `bjt_loc` locator came from the master table's link, and in
the Aṅguttara it is broadly wrong: measured, 77 % of its units do not pass the
collation's gate, with median overlap 0.12. The edition publishes its own index
—`bjt-tree.json`, which `bjt.tree()` reads— and that is used here.

**Each link is checked against the VRI's text and only counts if it verifies.**
Proposing by order is exactly what could go wrong the first time, so
the check is not decoration: it is the only thing that distinguishes this link from the one
we already had. `link()` returns the site and the overlap; whoever uses it decides with
which threshold to stay, and `build_foureditions` stays with 0.5, the same as the
quarantine.

WHICH NIKĀYA IS LINKED AND WHICH IS NOT
    DN   34 tree nodes for 34 units. 34 of 34 verify.
    MN  152 for 152. 152 of 152 verify.
    AN  1,847 leaves for 1,515 units: our identifiers are peyyāla GROUPS
        —`AN 1.11-20` are ten suttas in one unit— so the
        range is mapped. 1,101 of 1,370 measurable verify (80 %).
    Ja  583 leaves for 547 jātakas: 537 in nipātas 1-21 —exactly what
        the canon counts for them, one leaf per jātaka— and 46 in the Mahānipāta, whose
        ten great ones come split into kaṇḍas. 507 of 541 verify.
    Thag 264 leaves for 264 units, and the distribution by nipāta matches that of
        the table (120, 49, 16, 12…). 264 of 264 verify.
    Ud   80 for 80, ten per vagga in both tables. 80 of 80 verify.
    Iti 112 for 112. 112 of 112 verify.
    Vv   85 for 85. 82 of 84 verify — but the neighbour control comes out BADLY
        here: sending each unit to the one beside it, the neighbouring site equals or
        beats the true one in 38 of 164 trials. Its vimāna are short and
        formulaic, so the overlap does not prove a unique correspondence and what
        holds the link is the structure (85 and 85) and the name. In the
        other four the neighbour NEVER ties.
    SN  **is not linked.** The BJT divides the Saṃyutta differently from the canon
        —its Nidānavagga has nine saṃyuttas and the canonical ten— and from SN 12
        each canonical number is one ahead. A correspondence table nobody
        has built would be needed, and above all: the locator
        already there WORKS in the SN (zero units set aside, median overlap
        0.88). Replacing what works by what needs a new table is
        the error this project has documented.
"""
from __future__ import annotations
from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import collections
import functools
import re

from foureditions.sources import bjt as bjt
from foureditions.alignment import pali_norm as pn

# The unit is the tree's LEAF: the node without children. The level does NOT serve
# as criterion and proving it cost a measurement: the Majjhima distributes its 152
# suttas between level 1 (132) and 2 (20), the Dīgha has them all at 3 and
# the Aṅguttara at 1. Asking for a fixed level left out 132 suttas of the Majjhima
# without anything creaking — they came out «without a site», which reads as «not there».
PREFIX = {'DN': 'dn', 'MN': 'mn', 'AN': 'an',
           'Ja': 'kn-jat', 'Thag': 'kn-thag', 'Vv': 'kn-vv',
           'Ud': 'kn-ud', 'Iti': 'kn-iti'}

_ID = re.compile(r'^(DN|MN|AN|Ja|Thag|Vv|Ud|Iti) (\d+)(?:\.(\d+))?(?:-(\d+))?$')

# The nipāta of the ten great jātakas, the only one the tree splits.
MAHANIPATA = 22

# The Khuddaka books whose identifier is a running number —`Ja 42`,
# `Vv 7`, `Iti 90`— against those carrying it in two parts —`Thag 5.3`,
# `Ud 1.1`—. The difference decides with which key the tree is searched, not how
# it is read: in both cases the order is set by the edition's index.
_SHIFTED = ('Ja', 'Vv', 'Iti')
_IN_TWO = ('Thag', 'Ud')


def _order(f):
    """The files of a book in their reading order: an-3, an-3-2, an-3-3.

    The number in the name says where the file starts —`an-3` the third
    nipāta, `kn-jat-22-6` the sixth section of the Mahānipāta— and only sorts if it is
    read AS A NUMBER: as text, `kn-jat-5` goes after `kn-jat-22` and the Jātaka
    would be read backwards. The prefix is not a single word either since there is
    Khuddaka (`kn-jat`), so it is split by the numeric tail and not by a
    letter pattern.
    """
    parts = f.split('-')
    nums = []
    while parts and parts[-1].isdigit():
        nums.insert(0, int(parts.pop()))
    return ('-'.join(parts), tuple(nums))


def _sheets(prefix: str) -> list:
    """The leaves —nodes without children— of a nikāya, in document order."""
    a = bjt.tree()
    padres = {k.rsplit('-', 1)[0] for k in a if '-' in k}
    v = [(k, n) for k, n in a.items()
         if k.startswith(prefix + '-') and k not in padres]
    v.sort(key=lambda x: (_order(x[1][2]), x[1][3], x[1][4]))
    return v


def _by_group(prefix: str) -> dict:
    """The leaves grouped by their first number: the nipāta, in the Aṅguttara.

    A number missing from a vagga's series (`an-4-3-1-5` followed by `an-4-3-1-7`: the
    edition's index has no `an-4-3-1-6`) leaves a `(clave, None)` in its place. Without it,
    the n-th leaf of what follows is that of sutta n+1 and the whole rest of the nipāta
    —AN 4.106 to 4.278— was linked to the next leaf (D3, 2026-10-26: of 108 measurable
    units, only 16 pointed to the leaf that verifies)."""
    out = collections.defaultdict(list)
    last = {}
    for k, n in _sheets(prefix):
        m = re.match(prefix + r'-(\d+)-', k)
        if not m:
            continue
        p = k.split('-')
        if len(p) == 5:                       # an-<nipāta>-<parte>-<vagga>-<sutta>
            pref, s = tuple(p[:4]), int(p[4])
            for falta in range(last.get(pref, 0) + 1, s):
                out[int(m.group(1))].append(('-'.join(pref + (str(falta),)), None))
            last[pref] = s
        out[int(m.group(1))].append((k, n))
    return out


# Offset of the BJT index against the table's numbering, measured by title and by text
# (AN 5.183 to 5.257: unit n is leaf n+1 of the list, not n; 5.182 —Cīvarasutta— has no
# leaf of its own). Beyond 5.257 the leaves carry grouped or numeric names and it is not
# corrected: what does not verify the bar of `link` stays without a link.
AN_OFFSET = {5: (182, 257)}


def _ja_group(sheets: list) -> list:
    """The 547 jātakas as the tree presents them.

    The tree has 583 leaves for 547 jātakas, and the 36 extra are ALL in the
    Mahānipāta: its ten great jātakas come split into kaṇḍas —the
    Vessantara contributes eleven leaves by itself—. Nipātas 1-21 add up to 537, which is
    exactly what the canon counts for them, so there each leaf is a jātaka
    and only in the 22nd do each one's sections have to be joined.

    It keeps the FIRST node of each jātaka, which is what `texto()` asks for:
    it reads from there to the next unit, with the sections in between
    inside.
    """
    out, last = [], object()
    for k, n in sheets:
        p = k.split('-')                        # kn-jat-<nipāta>-<n>[-<section>]
        key = ((int(p[2]), p[3]) if len(p) > 3 and int(p[2]) == MAHANIPATA
                 else object())                 # outside the 22nd, never grouped
        if key == last:
            continue                            # another section of the same jātaka
        last = key
        out.append(n)
    return out


@functools.lru_cache(maxsize=None)
def _listing(libro: str) -> tuple:
    """(key of our identifier → position, nodes in reading order).

    The key comes from the TREE and not from a count of mine. In the Theragāthā and the Udāna
    our identifier goes in two parts —`Thag 5.3` is the third of the fifth
    nipāta— and the tree groups the same way: 120, 49, 16, 12… in the Theragāthā and ten
    per vagga in the Udāna, **identical to what the table has**. Reading its groups
    instead of adding positions by hand is what makes a mismatch jump out instead
    of propagating.

    The next node is taken from the GLOBAL list, not from the group: otherwise the last
    unit of each vagga would have no bound ahead and `texto()` would read
    blindly up to the cap.
    """
    sheets = _sheets(PREFIX[libro])
    if libro == 'Ja':
        nodes = _ja_group(sheets)
        return {(i + 1,): i for i in range(len(nodes))}, nodes
    if libro in _SHIFTED:
        nodes = [n for _, n in sheets]
        return {(i + 1,): i for i in range(len(nodes))}, nodes
    keys, nodes, count = {}, [], collections.Counter()
    for k, n in sheets:
        g = int(k.split('-')[2])
        count[g] += 1
        keys[(g, count[g])] = len(nodes)
        nodes.append(n)
    return keys, nodes


def site(unit_id: str):
    """(node, next_node) of the tree for a unit, or (None, None).

    The next node bounds the stretch: the index says where each thing STARTS, and
    the end of a unit is the start of the one beside it.
    """
    m = _ID.match(unit_id or '')
    if not m:
        return None, None
    book, a, b, c = m.group(1), m.group(2), m.group(3), m.group(4)
    if book in _SHIFTED or book in _IN_TWO:
        keys, nodes = _listing(book)
        key = (int(a),) if book in _SHIFTED else (int(a), int(b or 0))
        i = keys.get(key)
        if i is None:
            return None, None
        return nodes[i], (nodes[i + 1] if i + 1 < len(nodes) else None)
    if book in ('DN', 'MN'):
        v = _sheets(PREFIX[book])
        i = int(a) - 1
        if not 0 <= i < len(v):
            return None, None
        return v[i][1], (v[i + 1][1] if i + 1 < len(v) else None)
    # Aṅguttara: the identifier is `AN nipāta.from[-to]`
    v = _by_group('an').get(int(a)) or []
    if b is None:
        return None, None
    desde, hasta = int(b), int(c or b)
    d = AN_OFFSET.get(int(a))
    if d and d[0] <= desde <= d[1]:
        if desde == d[0] or hasta > d[1]:
            return None, None
        if hasta + 1 > len(v):
            return None, None
        sig = next((x[1] for x in v[hasta + 1:] if x[1] is not None), None)
        return v[desde][1], sig
    if not v or hasta > len(v) or desde < 1 or v[desde - 1][1] is None:
        return None, None                   # without its own leaf in the index: not invented
    # the end is set by the next leaf that exists (the gap has no page)
    sig = next((x[1] for x in v[hasta:] if x[1] is not None), None)
    return v[desde - 1][1], sig


def texto(node, siguiente) -> str:
    """The BJT text from an entry up to the next unit, excluded."""
    fich, pag, ei = node[2], node[3], node[4]
    end = siguiente[3] if siguiente and siguiente[2] == fich else None
    chunks = []
    for p in bjt.pages(fich, pag, end):
        e = p.entries
        desde = ei if p.page_no == pag else 0
        hasta = (siguiente[4] if (siguiente and siguiente[2] == fich
                                  and p.page_no == end) else len(e))
        chunks += [x.text for x in e[desde:hasta] if x.is_body]
        if end is None and len(chunks) > 400:
            break                       # without a bound, the whole book is not read
    return bjt.clean('\n'.join(chunks))


def link(unit_id: str, vri_text: str):
    """(locator, overlap) for a unit, or (None, 0.0).

    The locator comes in the column's format —`fichero:página`— and not in
    the tree's, which reaches the entry. The entry is known and not written
    yet: changing the column's format is another decision, and this one already changes
    where it points.
    """
    node, sig = site(unit_id)
    if not node or not vri_text:
        return None, 0.0
    t = texto(node, sig)
    if not t:
        return None, 0.0
    s = pn.vocabulary_overlap(pn.normalize(vri_text, 'vri'), pn.normalize(t, 'bjt'))
    return f'{node[2]}:{node[3]}', s
