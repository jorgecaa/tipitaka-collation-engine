# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""The extended peyyālas of Cᵉ: passages it writes whole where the formula can be abbreviated, found
before the collation and without it (docs/PLAN-peyyalas-extendidos-ce.md, phase 1; Jorge, 2026-12-25).

**What shows that a formula is abbreviated** is a mark (`…pe…`, `-pe-`, `…`) of Cᵉ or of the VRI, each
read alone, never aligned (D3): the `CONTEXT` words before the mark are the formula's beginning and the
`CONTEXT` after it, its end. Where Cᵉ prints the same beginning and later the same end, with no mark, no
title and no declaration («vitthāretabbaṃ») between them, what lies between is the passage extended:

    mark       vigarahi buddho bhagavā -pe- kathaṃ hi nāma                       vp-cv-5:174
    extended   vigarahi buddho bhagavā [ananucchavikaṃ … akaraṇīyaṃ] kathaṃ hi nāma    vp-cv:4

**The longer the passage, the more context is asked** (`NEEDED`): six words shared with one same mark
are enough for ten words between them, and not for forty. Measured against chance —each beginning with
the end of another formula of the same file, eight draws (`measure_ce_marks --chance`)—: with six words
for every length chance gives 21 % as many passages as the text, half as many between twenty and forty
words and more than the text from there on; with `NEEDED`, 6 %.

**Doubtful, listed apart with the reason and not marked** (`DOUBTS`): the beginning is printed more than
once before the end, so where the passage starts cannot be told; the passage is longer than `LONGEST`;
it shares too little context for its length; or it overlaps another as good. A single mark as evidence is
written down (`times`) and is no doubt by itself.

**Between two that overlap**, the formula abbreviated more times, then the shorter.

Out: the commentaries and the Visuddhimagga (`anya-vm`), which are not collated, and the Paṭṭhāna (D2).

    python -m foureditions.sources.ce_peyyala --write      # data/support/ce-peyyala*.json
    python -m foureditions.sources.ce_peyyala --check      # are they what the sources give today?

**Marking is not suppressing**: most of these passages are whole in every edition.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.sources.ce_peyyala')

import argparse
import collections
import functools
import hashlib
import json
import os
import re
import sys
from typing import NamedTuple

from foureditions.config.runtime import project_path

#: words on each side of a mark that make its formula
CONTEXT = 3
#: words on each side of a mark compared with the passage's, to know how much they share
SHARED = 6
#: words from the beginning within which the end is looked for
REACH = 400
#: words from which a passage is doubtful, whatever its context
LONGEST = 100
#: (words of the passage up to, words of context shared with one same mark, both sides together)
NEEDED = ((10, 6), (20, 8), (40, 10), (LONGEST, 12))

REPEATED, LONG, LITTLE, EQUAL = ('beginning repeated before the end', f'longer than {LONGEST} words',
                                 'too little context for its length', 'overlaps another as good')
DOUBTS = (REPEATED, LONG, LITTLE, EQUAL)

OUT_OF_SCOPE = ('atta-', 'anya-', 'ap-pat')
#: the VRI files of the Paṭṭhāna
_VRI_PATTHANA = re.compile(r'abh03m(?:[789]|1[01])')
#: the kinds of paragraph of the VRI that are text; the others are titles
_VRI_TEXT = re.compile(r'bodytext|unindented|indent|gatha')

MARKED = project_path('data', 'support', 'ce-peyyala.json')
DOUBTFUL = project_path('data', 'support', 'ce-peyyala-dudosos.json')

_PIECE = re.compile(r'…pe…|…|[^\W\d_]+')
#: words that say in full letters that something is abbreviated: no whole passage has them inside
_DECLARED = re.compile(r'peyyāl|vitthāretabb|gaṇ[ie]tabb', re.I)
MARK, STOP = 1, 2


class Stream(NamedTuple):
    """The words of a file, one after another: `words[i]` is None at a mark, a title or a declaration."""
    words: list
    places: list                # (page or paragraph, number of the word in it, from 1)
    stops: list                 # 0 for a word, `MARK` or `STOP`


class Candidate(NamedTuple):
    file: str
    start: int                  # positions in the stream, the end not included
    end: int
    before: tuple
    after: tuple


# ------------------------------------------------------------------------- the words of each edition
def _add(stream: Stream, page, tokens, titles=None) -> None:
    words, places, stops = stream
    for n, token in enumerate(tokens, 1):
        if (titles is not None and titles[n - 1]) or _DECLARED.search(token):
            words.append(None)
            places.append((page, n))
            stops.append(STOP)
            continue
        for piece in _PIECE.findall(token):
            mark = piece[0] == '…'
            words.append(None if mark else piece.lower())
            places.append((page, n))
            stops.append(MARK if mark else 0)


def ce_files() -> list:
    from foureditions.sources import bjt
    return [f for f in bjt._names() if not f.startswith(OUT_OF_SCOPE)]


def ce_stream(file: str) -> Stream:
    """The words of Cᵉ as the collation numbers them (`layout_kinds.bjt_sheet`)."""
    from foureditions.sources import bjt, layout_kinds
    out = Stream([], [], [])
    for page in sorted(bjt._pages(file)):
        tokens, kinds = layout_kinds.bjt_sheet(file, page, True)
        _add(out, page, tokens, [k != layout_kinds.BODY for k in kinds])
    return out


def vri_files() -> list:
    from foureditions.sources import vri
    return [f.name for f in vri.files() if not _VRI_PATTHANA.fullmatch(f.name)]


def vri_stream(file: str) -> Stream:
    from foureditions.alignment import pali_norm
    from foureditions.sources import vri
    out = Stream([], [], [])
    for p in vri.paragraphs(file):
        for kind, block in zip(p.kinds, p.blocks):
            if _VRI_TEXT.match(kind):
                _add(out, p.number, pali_norm.normalize(block, 'vri', fold_case=False).split())
            else:
                _add(out, p.number, ('title',), (True,))
    return out


# -------------------------------------------------------------------------------------- the formulas
def _side(words: list, i: int, step: int) -> tuple:
    """Up to `SHARED` words from position `i` on, in the direction of `step`, up to the first stop."""
    out = []
    while 0 <= i < len(words) and len(out) < SHARED and words[i] is not None:
        out.append(words[i])
        i += step
    return tuple(out)


def add_formulas(formulas: dict, edition: str, file: str, stream: Stream) -> dict:
    """To `formulas`, {beginning: {end: [(edition, place, words before backwards, words after)]}}, the
    marks of a file with `CONTEXT` words clean on each side."""
    words, places, stops = stream
    for i, kind in enumerate(stops):
        if kind != MARK:
            continue
        before, after = _side(words, i - 1, -1), _side(words, i + 1, 1)
        if len(before) < CONTEXT or len(after) < CONTEXT:
            continue
        page, n = places[i - 1]
        place = f'{file}:{page}#{n}' if edition == 'Ce' else f'{file}:{page}'
        formulas.setdefault(before[:CONTEXT][::-1], {}).setdefault(after[:CONTEXT], []).append(
            (edition, place, before, after))
    return formulas


# ---------------------------------------------------------------------------------------- the search
def candidates(formulas: dict, file: str, stream: Stream) -> list:
    """Every beginning of a formula with one of its ends within `REACH` words, the first time each end
    comes, with only words between them."""
    words, places = stream.words, stream.places
    size, out = len(words), []
    groups, last = [None] * size, -1
    for i in range(size):
        if words[i] is None:
            last = i
        elif i - last >= CONTEXT:
            groups[i - CONTEXT + 1] = tuple(words[i - CONTEXT + 1:i + 1])
    for i in range(size - CONTEXT):
        ends = formulas.get(groups[i]) if groups[i] is not None else None
        if ends is None:
            continue
        start, seen = i + CONTEXT, set()
        for j in range(start, min(size, start + REACH + 1)):
            if words[j] is None:
                break
            after = groups[j]
            if after is None or after not in ends or after in seen:
                continue
            seen.add(after)
            # a token can hold two words («āmantā?tena»): a passage does not cut one in two
            if j > start and places[start] != places[start - 1] and places[j] != places[j - 1]:
                out.append(Candidate(file, start, j, groups[i], after))
    return out


def shared(stream: Stream, c: Candidate, mark: tuple) -> int:
    """Words before and after the passage equal to those around the mark."""
    words, n = stream.words, 0
    for k, w in enumerate(mark[2]):
        if c.start - 1 - k < 0 or words[c.start - 1 - k] != w:
            break
        n += 1
    for k, w in enumerate(mark[3]):
        if c.end + k >= len(words) or words[c.end + k] != w:
            break
        n += 1
    return n


def needed(size: int) -> int:
    return next((n for top, n in NEEDED if size <= top), 2 * SHARED + 1)


def choose(formulas: dict, stream: Stream, found: list) -> tuple:
    """(the passages to mark, [(a doubtful one, its reasons)], counts), in the order of the text, none
    over another."""
    counts = collections.Counter(candidates=len(found))
    short = [c for c in found if c.end - c.start <= LONGEST]
    starts = collections.Counter((c.end, c.before) for c in short)
    times, doubts = {}, collections.defaultdict(list)
    for c in found:
        marks, size = formulas[c.before][c.after], c.end - c.start
        times[c] = len(marks)
        if size > LONGEST:
            doubts[c].append(LONG)
            continue
        if starts[(c.end, c.before)] > 1:
            doubts[c].append(REPEATED)
        if max(shared(stream, c, m) for m in marks) < needed(size):
            doubts[c].append(LITTLE)

    def order(c):
        return -times[c], c.end - c.start, c.start
    owner, taken = [None] * len(stream.words), []
    for c in sorted((c for c in found if c not in doubts), key=order):
        over = {o for o in owner[c.start:c.end] if o is not None}
        if over:
            counts['overlapped by a marked one'] += 1
            for o in over:
                if order(o)[:2] == order(c)[:2] and EQUAL not in doubts[o]:
                    doubts[o].append(EQUAL)
            continue
        taken.append(c)
        owner[c.start:c.end] = [c] * (c.end - c.start)
    good = [c for c in taken if not doubts.get(c)]
    apart = [c for c in taken if doubts.get(c)]
    for c in sorted((c for c in found if doubts.get(c) and c not in apart), key=order):
        if any(o is not None for o in owner[c.start:c.end]):
            counts['doubtful, overlapped'] += 1
            continue
        apart.append(c)
        owner[c.start:c.end] = [c] * (c.end - c.start)
    good.sort(key=lambda c: c.start)
    apart.sort(key=lambda c: c.start)
    return good, [(c, doubts[c]) for c in apart], counts


# ------------------------------------------------------------------------------------ the references
def fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def printed(file: str, first: tuple, last: tuple) -> str:
    """The words of Cᵉ from one place to another, both included, as the sheet has them; '' when there is
    no such place."""
    from foureditions.sources import bjt, layout_kinds
    out = []
    for page in sorted(p for p in bjt._pages(file) if first[0] <= p <= last[0]):
        tokens = layout_kinds.bjt_sheet(file, page, True)[0]
        a = first[1] if page == first[0] else 1
        b = last[1] if page == last[0] else len(tokens)
        if not 1 <= a <= b + 1 or b > len(tokens):
            return ''
        out.extend(tokens[a - 1:b])
    return ' '.join(out)


def reference(formulas: dict, stream: Stream, c: Candidate, why=()) -> dict:
    first, last = stream.places[c.start], stream.places[c.end - 1]
    text = printed(c.file, first, last)
    evidence = []
    for edition in ('Ce', 'Be'):
        marks = [m for m in formulas[c.before][c.after] if m[0] == edition]
        if marks:
            best = max(marks, key=lambda m: shared(stream, c, m))       # the first of the best
            evidence.append({'edition': edition, 'at': best[1], 'times': len(marks),
                             'context': shared(stream, c, best)})
    out = {'from': f'{c.file}:{first[0]}#{first[1]}', 'to': f'{c.file}:{last[0]}#{last[1]}',
           'words': c.end - c.start, 'text': text,
           'short': f'{" ".join(c.before)} …pe… {" ".join(c.after)}',
           'evidence': evidence, 'check': fingerprint(text)}
    if why:
        out['doubt'] = list(why)
    return out


def _sha(paths: list) -> str:
    """One SHA-256 over the names and the contents."""
    total = hashlib.sha256()
    for path in sorted(paths, key=os.path.basename):
        with open(path, 'rb') as fh:
            total.update(f'{os.path.basename(path)} {hashlib.sha256(fh.read()).hexdigest()}\n'.encode())
    return total.hexdigest()


def sources() -> dict:
    from foureditions.sources import bjt, vri
    layers = project_path('revision-bjt')
    return {'Ce': _sha([os.path.join(bjt.CORPUS, f'{f}.json') for f in ce_files()]),
            'Ce, corrections': _sha([os.path.join(layers, f) for f in os.listdir(layers)
                                     if f.endswith('.json')]),
            'Be': _sha([vri.file(f).path for f in vri_files()])}


def build() -> tuple:
    """(what `ce-peyyala.json` holds, what `ce-peyyala-dudosos.json` holds)."""
    streams = {f: ce_stream(f) for f in ce_files()}
    formulas = {}
    for f, stream in streams.items():
        add_formulas(formulas, 'Ce', f, stream)
    for f in vri_files():
        add_formulas(formulas, 'Be', f, vri_stream(f))
    marked, doubtful, counts = [], [], collections.Counter()
    for f, stream in streams.items():
        good, apart, n = choose(formulas, stream, candidates(formulas, f, stream))
        counts.update(n)
        marked += [reference(formulas, stream, c) for c in good]
        doubtful += [reference(formulas, stream, c, why) for c, why in apart]
    marks = collections.Counter(m[0] for ends in formulas.values() for ms in ends.values() for m in ms)
    head = {'made by': 'python -m foureditions.sources.ce_peyyala --write',
            'sources': sources(),
            'parameters': {'context': CONTEXT, 'shared': SHARED, 'reach': REACH, 'longest': LONGEST,
                           'needed': [list(x) for x in NEEDED]},
            'totals': {'files': len(streams), 'words of Ce': sum(len(s.words) - sum(map(bool, s.stops))
                                                                for s in streams.values()),
                       'marks with a formula': dict(sorted(marks.items())),
                       'formulas': sum(map(len, formulas.values())), **dict(sorted(counts.items())),
                       'marked': len(marked), 'words marked': sum(x['words'] for x in marked),
                       'doubtful': len(doubtful)}}
    return {**head, 'passages': marked}, {**head, 'passages': doubtful}


def dumps(table: dict) -> str:
    """The table with one passage a line, so that a change is read in `git diff`."""
    head = json.dumps({k: v for k, v in table.items() if k != 'passages'}, ensure_ascii=False, indent=1)
    rows = ',\n'.join(json.dumps(x, ensure_ascii=False) for x in table['passages'])
    return f'{head[:-2]},\n "passages": [\n{rows}\n]}}\n'


def place(at: str) -> tuple:
    """`'vp-cv:4#79'` → `('vp-cv', 4, 79)`"""
    file, rest = at.rsplit(':', 1)
    page, n = rest.split('#')
    return file, int(page), int(n)


@functools.lru_cache(maxsize=2)
def _table(path: str) -> dict:
    out = collections.defaultdict(list)
    if os.path.exists(path):
        with open(path, encoding='utf-8') as fh:
            for x in json.load(fh)['passages']:
                out[place(x['from'])[0]].append(x)
    return dict(out)


def current(file: str, entries: list) -> tuple:
    """(the references whose words are still where they say, how many are not): a correction of Cᵉ moves
    the words after it, and a reference that no longer names its own is not used."""
    good = [x for x in entries
            if fingerprint(printed(file, place(x['from'])[1:], place(x['to'])[1:])) == x['check']]
    return good, len(entries) - len(good)


@functools.lru_cache(maxsize=None)
def passages(file: str) -> tuple:
    """`current` of the marked passages of a file of Cᵉ."""
    return current(file, _table(MARKED).get(file, []))


def _plain(text: str) -> str:
    """The words alone, without capitals nor punctuation."""
    return ' '.join(re.findall(r'[^\W\d_]+', text.lower()))


@functools.lru_cache(maxsize=1)
def _by_formula() -> tuple:
    """`({ref: its entry}, {formula: Counter of its texts})` of all the marked passages."""
    entries, texts = {}, {}
    for found in _table(MARKED).values():
        for x in found:
            entries[x['from']] = x
            texts.setdefault(x['short'], collections.Counter())[_plain(x['text'])] += 1
    return entries, texts


def usual(ref: str) -> tuple:
    """`(text, usual)` of the marked passage `ref`: as it is printed there, and the most alike of the texts
    that Cᵉ prints more often for the same formula; '' if there is none. One formula leaves out
    several texts (`ananucchaviyaṃ moghapurisa…`, to one monk; `… bhikkhave tesaṃ moghapurisānaṃ…`)."""
    from foureditions.alignment import sequences
    entries, texts = _by_formula()
    x = entries.get(ref)
    if x is None:
        return '', ''
    here, times = _plain(x['text']), texts[x['short']]
    words = here.split()

    def alike(text):
        return sequences.ratio(words, text.split(), autojunk=False), times[text], text
    return here, max((t for t in times if times[t] > times[here]), key=alike, default='')


def main(argv: list) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    what = ap.add_mutually_exclusive_group(required=True)
    what.add_argument('--write', action='store_true')
    what.add_argument('--check', action='store_true')
    a = ap.parse_args(argv)
    tables, same = build(), True
    for path, table in zip((MARKED, DOUBTFUL), tables):
        text = dumps(table)
        if a.write:
            with open(path, 'w', encoding='utf-8') as fh:
                fh.write(text)
        else:
            with open(path, encoding='utf-8') as fh:
                equal = fh.read() == text
            same = same and equal
            print(os.path.basename(path), 'the same' if equal else 'DIFFERENT')
    print(json.dumps(tables[0]['totals'], ensure_ascii=False, indent=1))
    return 0 if same else 1


def _run_as_main():
    sys.exit(main(sys.argv[1:]))


if __name__ == '__main__':
    _run_as_main()
