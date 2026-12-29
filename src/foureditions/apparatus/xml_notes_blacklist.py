"""The list of false readings, looked for in the finished XML: whether one of them is given as reliable again.

`collated._set_aside_one_by_one` sets aside the rows of `editorial/cotejo/falsas-una-por-una.json` by unit, witness,
position, lemma and reading. A row that no longer matches a note does nothing and says nothing: if the base text
changes, or the collation cuts the note otherwise, the false reading can come back. Here each row is looked for in the
files as they are published, in both styles, among the readings that are not marked unreliable:

* `the same`: at its place, with its lemma and its reading;
* `another cut`: a note that takes in its place, and whose reading holds the listed one or is a part of it, half its words
  at least (`sāvatthi` alone, in SN 34.19, is a good reading of its own); of an absence, another absence;
* `another place`: its lemma and its reading, at most `NEAR` words away.

The last two may be good readings: they are to be read. Nothing is written or corrected. `regenerate --all` does it last;
alone: `python3 -m foureditions.apparatus.xml_notes_blacklist [folder]`, which ends with 1 if there is something to read."""
import collections
import html
import json
import os
import re
import sys

from foureditions.config.runtime import project_path, workspace_root

LIST = project_path('editorial', 'cotejo', 'falsas-una-por-una.json')
STYLES = ('tipitaka-collated', 'tipitaka-new_style')
NEAR = 30                                   # base words a place can have moved
SAME, CUT, MOVED = 'the same', 'another cut', 'another place'
_UNIT = re.compile(r'<note type="collation-unit"[^>]*? unit="([^"]*)"')
_NOTE = re.compile(r'<note type="collation" .*?</note>', re.S)
_APP = re.compile(r'<app\b([^>]*)>(.*?)</app>', re.S)
_RDG = re.compile(r'<rdg\b([^>]*?)/?>')
_ATTR = re.compile(r'([\w-]+)=(?:"([^"]*)"|\'([^\']*)\')')


def _attributes(text: str) -> dict:
    return {k: html.unescape(a or b) for k, a, b in _ATTR.findall(text)}


def _words(text: str) -> list:
    """The words, only their letters and in lower case; what has none is no word."""
    return [w for w in (''.join(c for c in x if c.isalpha()) for x in text.lower().split()) if w]


def _holds(longer: list, shorter: list) -> bool:
    """Whether some words in a row of `longer` are, joined, those of `shorter`: `evam eva` is `evameva`."""
    want = ''.join(shorter)
    return bool(want) and any(''.join(longer[i:j]) == want for i in range(len(longer))
                              for j in range(i + 1, len(longer) + 1))


def compare(row: dict, claim: tuple) -> str | None:
    """How a reliable claim of the row's unit and witness, `(position, lemma, readings)`, stands to the row; `readings`
    are its forms, as printed and as compared, none for an absence. The position is that of the lemma's last word."""
    position, lemma, forms = claim
    said, listed, mine = _words(row['lectura']), _words(row['lema']), _words(lemma)
    if bool(said) != bool(forms):
        return None
    alike = not said or any(''.join(_words(f)) == ''.join(said) for f in forms)
    if alike and ''.join(mine) == ''.join(listed) and abs(position - row['posicion']) <= NEAR:
        return SAME if position == row['posicion'] else MOVED
    apart = position - len(mine) >= row['posicion'] or row['posicion'] - len(listed) >= position
    if apart:
        return None
    for form in map(_words, forms):
        if _holds(form, said) or 2 * len(form) >= len(said) and _holds(said, form):
            return CUT
    return None if said else CUT


def _claims(raw: str, wanted: set):
    """(unit, siglum, claim) of every reliable reading and absence in the units `wanted`."""
    marks = [(m.start(), m[1]) for m in _UNIT.finditer(raw)] + [(len(raw), None)]
    for (start, unit), (end, _) in zip(marks, marks[1:]):
        for note in _NOTE.finditer(raw, start, end) if unit in wanted else ():
            for app in _APP.finditer(note[0]):
                a = _attributes(app[1])
                lemma = a.get('lemma') or a.get('after') or a.get('before') or ''
                if not a.get('base-position', '').isdigit():
                    continue
                for rdg in _RDG.finditer(app[2]):
                    r = _attributes(rdg[1])
                    if 'unreliable' in r or not ('reading' in r or r.get('silence') == 'absent'):
                        continue
                    forms = [r[k] for k in ('reading', 'compared') if r.get(k)]
                    yield unit, r.get('wit'), (int(a['base-position']), lemma, forms)


def run(folder: str, rows: list = None) -> dict:
    """`rows`, how many of them are in a unit of the files, and `found`: (style, how, row, claim)."""
    if rows is None:
        with open(LIST, encoding='utf-8') as fh:
            rows = json.load(fh)['lecturas']
    of = collections.defaultdict(list)
    for row in rows:
        of[row['unidad'], row['testigo']].append(row)
    wanted, there, found = {u for u, _ in of}, set(), []
    for style in STYLES:
        for name in sorted(os.listdir(os.path.join(folder, style))):
            if not name.endswith('.xml'):
                continue
            with open(os.path.join(folder, style, name), encoding='utf-16', newline='') as fh:
                raw = fh.read()
            units = wanted.intersection(_UNIT.findall(raw))
            there |= units
            for unit, siglum, claim in _claims(raw, units) if units else ():
                for row in of.get((unit, siglum), ()):
                    how = compare(row, claim)
                    if how:
                        found.append((style, how, row, claim))
    return {'rows': len(rows), 'looked for': sum(r['unidad'] in there for r in rows), 'found': found}


def told(result: dict) -> str:
    """The result in words, one line for each finding."""
    found = result['found']
    lines = [f"false readings of the list: {result['looked for']} of {result['rows']} looked for in the XML, "
             + (f'WARNING: {len(found)} to read, given as reliable' if found else 'none given as reliable')]
    for style, how, row, (position, lemma, forms) in found:
        lines.append(f"  {style}: {how}: {row['unidad']} {row['testigo']} {row['posicion']} «{row['lema']}» → "
                     f"«{row['lectura'] or 'absent'}»; now {position} «{lemma}» → «{forms[0] if forms else 'absent'}»")
    return '\n'.join(lines)


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    result = run(argv[0] if argv else os.path.join(workspace_root(), 'build', 'collated'))
    print(told(result))
    return 1 if result['found'] else 0


if __name__ == '__main__':
    sys.exit(main())
