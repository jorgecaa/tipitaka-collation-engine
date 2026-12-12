"""No note twice in the published XML (Jorge, 2026-12-12: «haz el test para el caso 3»).

Reads every `build/collated/tipitaka-collated/*.mul.xml` (UTF-16, as the VRI's) and looks, unit
by unit (`<note type="collation-unit" unit="…">`), for three kinds of duplication:

* the same apparatus entry twice at the same place: two `collation` notes of one unit with the
  same lemma, the same `base-position` and the same witnesses with the same readings;
* the same note twice in a row: two consecutive `collation` notes, identical character for
  character, with nothing but blanks between them (it also covers notes without an `<app>`);
* the same note number `n` twice in one unit.

Skipped when the regenerated XML is not there.
"""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
XML_DIR = ROOT / 'build' / 'collated' / 'tipitaka-collated'

_NOTE = re.compile(r'<note type="(collation-unit|collation)"([^>]*)>(.*?)</note>', re.S)
_ATTR = re.compile(r'([\w:-]+)="([^"]*)"')
_APP = re.compile(r'<app([^>]*)>')
_RDG = re.compile(r'<rdg([^>]*)/?>')


def duplicates(text: str) -> dict:
    """`{'mismo sitio': […], 'seguidas': […], 'mismo n': […]}` for one file's text."""
    found = {'mismo sitio': [], 'seguidas': [], 'mismo n': []}
    unit, seen_place, seen_n = '?', {}, {}
    previous = None                     # (end offset, markup) of the last collation note
    for m in _NOTE.finditer(text):
        kind, attrs, body = m.group(1), dict(_ATTR.findall(m.group(2))), m.group(3)
        if kind == 'collation-unit':
            unit, seen_place, seen_n, previous = attrs.get('unit', '?'), {}, {}, None
            continue
        markup = m.group(0)
        if previous and previous[1] == markup and not text[previous[0]:m.start()].strip():
            found['seguidas'].append((unit, attrs.get('n'), markup[:160]))
        previous = (m.end(), markup)
        n = attrs.get('n')
        if n is not None:
            if n in seen_n:
                found['mismo n'].append((unit, n))
            seen_n[n] = True
        app = _APP.search(body)
        if not app:
            continue
        a = dict(_ATTR.findall(app.group(1)))
        readings = tuple(sorted((r.get('wit'), r.get('reading'))
                                for r in (dict(_ATTR.findall(x)) for x in _RDG.findall(body))))
        key = (a.get('base-position'), a.get('lemma'), readings)
        if key in seen_place:
            found['mismo sitio'].append((unit, n, seen_place[key], a.get('lemma'), readings))
        else:
            seen_place[key] = n
    return found


def test_the_duplicate_finder_finds_each_kind():
    unit = '<note type="collation-unit" unit="X 1">X 1</note>'
    one = ('<note type="collation" n="1" q="0.9">Eᵉ b<app lemma="a" base-position="3">'
           '<rdg wit="Ee" reading="b"/></app></note>')
    other = one.replace('n="1"', 'n="2"')
    assert duplicates(unit + 'a' + one + ' c' + other)['mismo sitio']
    assert duplicates(unit + 'a' + one + ' ' + one)['seguidas']
    assert duplicates(unit + 'a' + one + ' c' + one)['mismo n']
    assert not any(duplicates(unit + 'a' + one + unit.replace('X 1', 'X 2') + 'a' + one).values())


def test_no_note_is_published_twice():
    files = sorted(XML_DIR.glob('*.mul.xml'))
    if not files:
        pytest.skip('needs the regenerated XML (build/collated/tipitaka-collated)')
    bad = {}
    for f in files:
        got = duplicates(f.read_text(encoding='utf-16'))
        if any(got.values()):
            bad[f.name] = {k: (len(v), v[:3]) for k, v in got.items() if v}
    assert not bad, bad
