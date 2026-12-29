"""The printed line of the readings of Cᵉ, by calculation, in the finished XML (Jorge, 2026-12-29).

The digital text of the Buddha Jayanti keeps the paragraphs of a page and not its lines, so a reading of Cᵉ says only
`paragraph="6:43"`: the paragraph and the word in it, both exact. But the edition is set in one type, in one size and to one
measure, so its lines come from the widths of the letters. This adds to those `<rdg>`

    calculated-line="38"        a reading, or the two words beside an absence, on that line
    calculated-line="38-39"     a reading from one line to another
    calculated-line="38^39"     an absence between the last word of a line and the first of another

counted from the top of the page's text, headings included. It is a guide to find the word on the page, not a reading
of it, and so it has a name of its own: `line`, of Eᵉ, Sᵉ and Kᵉ, is that of the edition's own text. The word on the line is not
told, since the division of the words at the end of a line is not known.

The widths, in thousandths of the measure, were fitted on 240 paragraphs of 51 scanned pages. Against the scans, 142
paragraphs begin on the line calculated in 70% of the cases, and within one line of it in 94%; a scale for each volume did not
improve it. The web app marks its pages with the same calculation (`tools/edition-scans/bjt_lines.py` there).

It writes both styles, changes nothing else and may be run again:

    python3 -m foureditions.apparatus.calculated_lines [folder]"""
import collections
import functools
import os
import re
import sys

from foureditions.config.runtime import workspace_root
from foureditions.sources import bjt

STYLES = ('tipitaka-collated', 'tipitaka-new_style')
MEASURE = 1000
INDENT = {'paragraph': 61, 'gatha': 100, 'unindented': 0}
SPACE, PUNCTUATION, DIGIT, INITIAL_VOWEL, NASAL = 15, 10, 13, 21, 15
CONSONANTS = {**dict.fromkeys('k g j ṭ ḍ t d p b r l v s ḷ ph'.split(), 23),
              **dict.fromkeys('kh gh jh ṭh th dh bh ñ ṇ n m y h c ch ṅ'.split(), 29), 'ḍh': 23}
SIGNS = {'a': 0, 'ā': 11, 'e': 9, 'o': 36, 'i': 0, 'ī': 0, 'u': 0, 'ū': 0}   # those above or below take no width
LETTER = re.compile('|'.join(sorted(CONSONANTS, key=len, reverse=True)))
_RDG = re.compile(r'<rdg wit="Ce"[^>]*? paragraph="[^>]*>')
_OURS = re.compile(r' calculated-line="[^"]*"')
_PLACE = re.compile(r'(\d+):(\d+)(?:([-^])(?:(\d+):)?(\d+))?$')
_ADDRESS = re.compile(r' (?:at|gap)="([^"#]+)#\d+(?:(?:\.\.|\^)([^"#]+)#\d+)?')


def width(word):
    total, i, after_consonant, word = 0, 0, False, word.lower()
    while i < len(word):
        consonant = LETTER.match(word, i)
        if consonant:
            total, i, after_consonant = total + CONSONANTS[consonant[0]], consonant.end(), True
            continue
        letter = word[i]
        if letter in SIGNS:
            total += SIGNS[letter] if after_consonant else INITIAL_VOWEL
        else:
            total += NASAL if letter in 'ṃṁ' else DIGIT if letter.isdigit() else PUNCTUATION
        i, after_consonant = i + 1, False
    return total


def lines_of(entries, clean=bjt.clean) -> list:
    """For each paragraph or verse line of a page, the printed line on which each of its words with letters begins."""
    line, out = 0, []
    for number, entry in enumerate(entries):
        text = clean(entry.text)
        if not entry.is_body:                       # a heading takes its line, though the collated text leaves it out
            line += text.count('\n') + 1
            continue
        carried = number == 0 and text[:1].islower()        # it comes from the page before: no indent
        for part in text.split('\n'):
            if not part.strip():
                continue
            line += 1
            at, begins_of = 0 if carried else INDENT.get(entry.type, 0), []
            for word in part.split():
                size, begins = width(word), line
                if at + size * .95 > MEASURE:       # the spaces of a full line give a little
                    if MEASURE - at > 30:           # the word is divided, as the edition does freely
                        at = max(0, at + size - MEASURE)
                    else:
                        begins, at = line + 1, size
                    line += 1
                else:
                    at += size
                at += SPACE
                if any(c.isalpha() for c in word):
                    begins_of.append(begins)
            out.append(begins_of)
    return out


@functools.lru_cache(maxsize=None)
def _page(address: str) -> list:
    book, _, number = address.rpartition(':')
    try:
        page = bjt.page(book, int(number))
    except (bjt.BJTError, ValueError):
        page = None
    return lines_of(page.entries) if page else []


def line_of(rdg: str) -> str:
    """The calculated line of a `<rdg>` of Cᵉ, or `''` where its page does not have that place."""
    address, place = _ADDRESS.search(rdg), _PLACE.match(re.search(r' paragraph="([^"]*)"', rdg)[1])
    if not address or not place:
        return ''
    first = address[1]
    p1, w1, sign, p2, w2 = place.groups()
    try:
        start = _page(first)[int(p1) - 1][int(w1) - 1]
        if not sign:
            return str(start)
        end = _page(address[2] or first)[int(p2 or p1) - 1][int(w2) - 1]
    except IndexError:
        return ''
    return str(start) if start == end and first == (address[2] or first) else f'{start}{sign}{end}'


def write(folder: str) -> dict:
    """The lines of both styles of `folder`; how many readings have one, and how many not, in each."""
    told = collections.defaultdict(collections.Counter)

    def with_line(m):
        rdg = _OURS.sub('', m[0])
        line = line_of(rdg)
        told[style]['with a line' if line else 'without'] += 1
        return re.sub(r'( paragraph="[^"]*")', rf'\1 calculated-line="{line}"', rdg) if line else rdg
    for style in STYLES:
        for name in sorted(os.listdir(os.path.join(folder, style))):
            path = os.path.join(folder, style, name)
            if not name.endswith('.xml'):
                continue
            with open(path, encoding='utf-16', newline='') as fh:
                raw = fh.read()
            new = _RDG.sub(with_line, raw)
            if new != raw:
                with open(path + '.new', 'w', encoding='utf-16', newline='') as fh:
                    fh.write(new)
                os.replace(path + '.new', path)
    return {style: dict(c) for style, c in told.items()}


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    for style, counts in write(argv[0] if argv else os.path.join(workspace_root(), 'build', 'collated')).items():
        print(f'{style}: calculated line of Cᵉ: {counts}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
