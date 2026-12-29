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
alone: `python3 -m foureditions.apparatus.xml_notes_blacklist [folder]`, which ends with 1 if there is something to read.

A row added after a regeneration takes effect without another one: with `--set-aside`, `set_aside` marks `unreliable` in
the full XML of the folder what is `the same`, and writes nothing else; the new style is then cut again from it
(`xml_notes_new_style`), with the notes it had left out because that reading came first.

A second list, `editorial/cotejo/abreviadas-con-puntos.json`, holds what is not false but is no variant either: the places
where a note says «inserts …pe…» and the page has only its editor's notation, dots (`. . .`) or «etc.», no peyyāla. Its
rows (`signo`) are only looked for in the notes of insertion, at their very place."""
import collections
import html
import json
import os
import re
import sys

from foureditions.config.runtime import project_path, workspace_root

LIST = project_path('editorial', 'cotejo', 'falsas-una-por-una.json')
NOTATION = project_path('editorial', 'cotejo', 'abreviadas-con-puntos.json')
STYLES = ('tipitaka-collated', 'tipitaka-new_style')
NEAR = 30                                   # base words a place can have moved
SAME, CUT, MOVED = 'the same', 'another cut', 'another place'
_UNIT = re.compile(r'<note type="collation-unit"[^>]*? unit="([^"]*)"')
_NOTE = re.compile(r'<note type="collation" .*?</note>', re.S)
_APP = re.compile(r'<app\b([^>]*)>(.*?)</app>', re.S)
_RDG = re.compile(r'<rdg\b([^>]*?)/?>')
_ATTR = re.compile(r'([\w-]+)=(?:"([^"]*)"|\'([^\']*)\')')


def listed() -> list:
    """The rows of both lists."""
    rows = []
    for path in (LIST, NOTATION):
        with open(path, encoding='utf-8') as fh:
            rows += json.load(fh)['lecturas']
    return rows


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
    position, lemma, forms = claim[:3]
    if 'signo' in row:                      # an abbreviation mark added after the word, and no other claim
        return SAME if len(claim) > 3 and claim[3] and position == row['posicion'] and lemma == row['lema'] else None
    said, theirs, mine = _words(row['lectura']), _words(row['lema']), _words(lemma)
    if bool(said) != bool(forms):
        return None
    alike = not said or any(''.join(_words(f)) == ''.join(said) for f in forms)
    if alike and ''.join(mine) == ''.join(theirs) and abs(position - row['posicion']) <= NEAR:
        return SAME if position == row['posicion'] else MOVED
    apart = position - len(mine) >= row['posicion'] or row['posicion'] - len(theirs) >= position
    if apart:
        return None
    for form in map(_words, forms):
        if _holds(form, said) or 2 * len(form) >= len(said) and _holds(said, form):
            return CUT
    return None if said else CUT


def _adds(app: dict, forms: list) -> bool:
    """Whether a silence of the note is an abbreviation mark added after a word (`after`), not the absence of a lemma."""
    return not forms and 'after' in app and not app.get('lemma')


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
                    yield unit, r.get('wit'), (int(a['base-position']), lemma, forms, _adds(a, forms))


def run(folder: str, rows: list = None) -> dict:
    """`rows`, how many of them are in a unit of the files, and `found`: (style, how, row, claim)."""
    rows = listed() if rows is None else rows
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


def _cited_without(cited: str, siglum: str, kept: list) -> str:
    """A note's visible `cited` text without what it says of an edition, but for the readings `kept`, still reliable."""
    from foureditions.apparatus import raw_form
    head, mark, body = cited.rpartition('] ')
    clauses = []
    for clause in body.split('; ') if body else ():
        m = raw_form._CLAUSE.match(clause)
        if m and siglum in (raw_form.SHOWN[s] for s in m[1].split()):
            said = _words(raw_form._TAIL.sub('', raw_form._VERB.sub(r'\2', m[2])))
            if not any(_holds(_words(form), said) for form in kept):
                left = [s for s in m[1].split() if raw_form.SHOWN[s] != siglum]
                what = re.sub(r'^insert ', 'inserts ', m[2]) if len(left) == 1 else m[2]
                clause = ' '.join(left) + ' ' + what if left else ''
        if clause:
            clauses.append(clause)
    return head + mark + '; '.join(clauses) if clauses else ''


def _note_without(note: str, of: dict, done: list) -> str:
    """A note with the readings of the rows `of` (siglum → rows) marked unreliable: in the `<rdg>`, in the opening and
    in the visible text, where they go after the mark of what is not reliable. The rows found go to `done`."""
    from foureditions.apparatus import unknown
    app = _APP.search(note)
    a = _attributes(app[1]) if app else {}
    if not a.get('base-position', '').isdigit():
        return note
    lemma, out, kept = a.get('lemma') or a.get('after') or a.get('before') or '', set(), collections.defaultdict(list)

    def rdg(m):
        r = _attributes(m[1])
        siglum = r.get('wit')
        if 'unreliable' in r or 'set-aside' in r:
            return m[0]
        forms = [r[k] for k in ('reading', 'compared') if r.get(k)]
        if forms or r.get('silence') == 'absent':
            row = next((x for x in of.get(siglum, ()) if compare(x, (int(a['base-position']), lemma, forms, _adds(a, forms))) == SAME), None)
            if row:
                out.add(siglum)
                done.append(row)
                return m[0][:-2] + ' unreliable="true"/>'
        kept[siglum].append(' '.join(forms) or r.get('silence', ''))
        return m[0]
    changed = _RDG.sub(rdg, note)
    if not out:
        return note
    i, j = changed.index('>') + 1, changed.index('<app')
    opening, cited, rest = changed[:i], html.unescape(changed[i:j]).split(unknown.VISIBLE_MARK)[0].rstrip(), changed[j:]
    for siglum in out:
        cited = _cited_without(cited, siglum, kept[siglum])
    gone = {s for s in out if not kept[s]}
    opening = re.sub(r'( agree[23]=")([^"]*)"', lambda m: m[1] + ' '.join(w for w in m[2].split() if w not in gone) + '"',
                     opening)
    unreliable = ''.join(m[0] for m in _RDG.finditer(rest) if unknown.UNRELIABLE_RDG.fullmatch(m[0]))
    return opening + unknown.with_visible(html.escape(cited, quote=False) + rest, unreliable)


def set_aside(folder: str, rows: list = None) -> list:
    """The rows marked unreliable now in the full XML of `folder`; the files that have none are not touched."""
    rows = listed() if rows is None else rows
    of = collections.defaultdict(lambda: collections.defaultdict(list))
    for row in rows:
        of[row['unidad']][row['testigo']].append(row)
    done = []
    for name in sorted(os.listdir(os.path.join(folder, STYLES[0]))):
        path = os.path.join(folder, STYLES[0], name)
        if not name.endswith('.xml'):
            continue
        with open(path, encoding='utf-16', newline='') as fh:
            raw = fh.read()
        marks = [(m.start(), m[1]) for m in _UNIT.finditer(raw)] + [(len(raw), None)]
        parts, before = [raw[:marks[0][0]]], len(done)
        for (start, unit), (end, _) in zip(marks, marks[1:]):
            text = raw[start:end]
            parts.append(_NOTE.sub(lambda m: _note_without(m[0], of[unit], done), text) if unit in of else text)
        if len(done) > before:
            with open(path + '.new', 'w', encoding='utf-16', newline='') as fh:
                fh.write(''.join(parts))
            os.replace(path + '.new', path)
    return done


def told(result: dict) -> str:
    """The result in words, one line for each finding."""
    found = result['found']
    lines = [f"false readings of the list: {result['looked for']} of {result['rows']} looked for in the XML, "
             + (f'WARNING: {len(found)} to read, given as reliable' if found else 'none given as reliable')]
    for style, how, row, (position, lemma, forms, *_) in found:
        lines.append(f"  {style}: {how}: {row['unidad']} {row['testigo']} {row['posicion']} «{row['lema']}» → "
                     f"«{row.get('signo') or row['lectura'] or 'absent'}»; now {position} «{lemma}» → «{forms[0] if forms else 'absent'}»")
    return '\n'.join(lines)


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    write = '--set-aside' in argv
    if write:
        argv.remove('--set-aside')
    folder = argv[0] if argv else os.path.join(workspace_root(), 'build', 'collated')
    if write:
        print(f'set aside in the full XML: {len(set_aside(folder))}; the new style is to be cut again')
    result = run(folder)
    print(told(result))
    return 1 if result['found'] else 0


if __name__ == '__main__':
    sys.exit(main())
