"""Health of the GRETIL corrections layer, checked before the collation reads it.

The layer (`editorial/pts/correcciones-gretil.json`, plus the characters layer) is applied
by `gretil.corregida` on every read of a page, so a defect in it reaches the collation, the
XML and every review page. This module reads the layer **without applying it** and reports
what would go wrong. It decides nothing and writes nothing.

    python -m foureditions.review.layer_health          # report; exit 1 if there is an error
    layer_health.check()                                # list of `Finding`
    layer_health.require()                              # raises `LayerUnhealthy` on errors

Errors (the collation must not start):
  * `no-encaja`       the entry does not fit GRETIL as `gretil.corregida` would apply it
                      (sequentially: `de` must be on the page `veces` times, counted over the
                      text as the earlier entries leave it).
  * `vacia`           empty `de`.
  * `duplicada`       the same approved correction twice.
  * `conflicto`       the same `de` on one page with different `a`.
  * `llaves`          the entry changes text GRETIL prints between braces. What is in braces
                      carries the erratum and is not touched (Jorge, 2026-11-16). A change of
                      notation only (`e^so` → `êso`, `{cross}` → `†`) is let through, and so is
                      a correction taken from the volume's own corrigenda (`origen` «Fe de
                      erratas…»): the book's corrigenda prevails (Jorge, 2026-11-17: «manda la
                      errata del libro»; DN I 117 «{gāmakkhettaṃ} must be gāma-khettaṃ»).
  * `fragmento`      the entry starts or ends in the middle of a word of GRETIL's text (or of a
                      word split by a line-break hyphen): the unit of correction is the whole
                      word (Jorge, 2026-11-16: «la integridad plena de las unidades morfológicas»).
  * `duplicacion`    the correction leaves a word next to the same word (`dhammo dhammo`): when
                      repairing a word the new form was put beside the old one.
  * `guion`           `a` leaves a hyphen with a space beside it that is not a line break
                      (`yena -m`, `abhiññāsacchi- karaṇīyassa`, `dukkh -a`), or a hyphen at an
                      edge that `de` did not have. GRETIL breaks a word at a line end with
                      `-\\n`; a space next to the hyphen is a broken hyphenation.
  * `caracter`        `a` brings a character that `de` did not have and that is neither Pāli
                      nor in the allowed list.
Warnings:
  * `guion-nuevo`     `a` has more hyphens than `de`: a join or split of words that the scan
                      has to confirm.
  * `no-corrige`      `de == a`: harmless, but it corrects nothing.
  * `se-pisa`         two `de` overlap in GRETIL's text: they apply in order, the second over
                      what the first leaves (a sheet and then Jackson's); order matters.
  * `sin-pagina`      the page is not in GRETIL (nothing to correct).
  * `volumen-vetado`  the volume's PTS does not enter the collation (`collate.PTS_BANNED`).
  * `sin-aprobador`   approved with no `aprobada_por`.
  * `hoja-llaves`     a saved sheet (`hojas.json`) changes text GRETIL prints in braces.
"""
from __future__ import annotations

import json
import os
import re
import sys
import unicodedata
from dataclasses import dataclass

from foureditions.sources import gretil

#: what a word of GRETIL's text may bring, besides the Pāli letters (same list as the test
#: `test_el_texto_de_la_pts_no_trae_caracteres_nuevos`)
ALLOWED = set('!"&\'()*,-.0123456789:;<>?X[]^fx|°ḥ†…ṣâîûêô‘’“”║')
_PALI = set('aāiīuūeokgṅcjñṭḍṇtdnpbmyrlvshḷṃ')
_BRACES = re.compile(r'\{([^{}]*)\}')
SHEETS = os.path.join(os.path.dirname(gretil.CORRECTIONS), 'hojas.json')


@dataclass(frozen=True)
class Finding:
    level: str          # 'error' | 'aviso'
    code: str
    volume: str
    page: int
    message: str

    def __str__(self):
        return f'{self.level.upper():6} {self.code:15} {self.volume} {self.page}: {self.message}'


class LayerUnhealthy(RuntimeError):
    pass


def _entries() -> list:
    out = []
    for path in (gretil.CORRECTIONS, gretil.CHARACTER_LAYER):
        try:
            with open(path, encoding='utf-8') as fh:
                out += [c for c in json.load(fh)['correcciones']
                        if c.get('parte', 'texto') == 'texto']   # the checks look at the body
        except FileNotFoundError:
            pass
    return out


def _braced_spans(text: str) -> list:
    return [(m.start(), m.end()) for m in _BRACES.finditer(text)]


def _touches_braces(text: str, start: int, end: int) -> bool:
    return any(s < end and start < e for s, e in _braced_spans(text))


def _bad_characters(de: str, a: str) -> set:
    """What `a` brings that `de` did not have, and that is not Pāli or allowed."""
    return {c for c in a if c not in de and c.lower() not in _PALI and not c.isspace() and c not in ALLOWED}


def _letter(c: str) -> bool:
    """A letter of a word; `^` (the circumflex of GRETIL's notation, `me^so`) belongs to it."""
    return bool(c) and (c.isalpha() or c == '^' or unicodedata.category(c).startswith('M'))


def _fold(w: str) -> str:
    return ''.join(c for c in unicodedata.normalize('NFD', w.lower()) if c.isalpha() and not unicodedata.category(c).startswith('M'))


def _adjacent_duplicates(text: str) -> int:
    """How many times a word is followed by the same word (without diacritics). A repeat
    across punctuation (`cittaṃ. Cittaṃ`, `jhāyakā, jhāyakā`) is the text's own, not a
    duplication; a footnote call or a quote mark between the two does not separate them."""
    tokens = re.sub(r'-\n[ \t]*', '', text).split()
    n = 0
    for x, y in zip(tokens, tokens[1:]):
        bare = re.sub(r'[\d"\'’”“‘]+$', '', x)
        if re.search(r'[.,;:?!║)\]}]$', bare):
            continue
        if _fold(x) and _fold(x) == _fold(y):
            n += 1
    return n


def _cuts_a_word(t: str, at: int, de: str, a: str = '') -> bool:
    """Does the match start or end inside a word (a letter on both sides of the cut, or a
    line-break hyphen with letters on both sides)? Either the old or the new text starting
    (ending) with a letter counts."""
    if at < 0 or not de:
        return False
    end = at + len(de)
    left = at > 0 and (_letter(de[0]) or _letter(a[:1])) and (
        _letter(t[at - 1]) or (t[max(0, at - 2):at] == '-\n' and _letter(t[at - 3:at - 2])))
    right = end < len(t) and (_letter(de[-1]) or _letter(a[-1:])) and (
        _letter(t[end]) or (t[end:end + 2] == '-\n' and _letter(t[end + 2:end + 3])))
    return left or right


def _broken_hyphenation(de: str, a: str) -> list:
    """What `a` does badly with hyphens that `de` did not already do."""
    out = []
    # `-m-` joins the members of a compound (`yena-m-idha`): it is not a broken hyphenation
    de, a = re.sub(r'-m-', '', de), re.sub(r'-m-', '', a)
    spaced = re.compile(r'[^\W\d_][ \t]+-|-[ \t]+[^\W\d_]')
    if spaced.search(a) and len(spaced.findall(a)) > len(spaced.findall(de)):
        out.append('guion con un espacio al lado que no es salto de línea')
    if a.strip().startswith('-') and not de.strip().startswith('-'):
        out.append('guion inicial nuevo')
    if a.strip().endswith('-') and not de.strip().endswith('-'):
        out.append('guion final nuevo')
    return out


def _notation_only(de: str, a: str) -> bool:
    """`e^so` → `êso`, `{cross}` → `†`: the same letters in another notation."""
    fold = lambda t: re.sub(r'[\W_]', '', re.sub(r'(.)\^', lambda m: {'a': 'â', 'i': 'î', 'u': 'û', 'e': 'ê', 'o': 'ô'}.get(m.group(1), m.group(1)), t.replace('{cross}', '†')).replace('â', 'ā').replace('î', 'ī').replace('û', 'ū').replace('ê', 'e').replace('ô', 'o'))
    return fold(de) == fold(a)


def _page_text(volume: str, number: int):
    try:
        pg = gretil.paginas(volume).get(number)
    except Exception:
        return None
    return pg.texto if pg is not None else None


def check(entries=None, sheets=None) -> list:
    """Every `Finding` of the layer. `entries` and `sheets` can be given (tests)."""
    from foureditions.alignment.collate import PTS_BANNED
    entries = _entries() if entries is None else entries
    findings: list = []
    add = lambda lvl, code, e, msg: findings.append(Finding(lvl, code, e['volumen'], e['pagina'], msg))
    approved = [e for e in entries if e.get('aprobada')]
    seen = set()
    by_page: dict = {}
    for e in approved:
        by_page.setdefault((e['volumen'], e['pagina']), []).append(e)
    for e in approved:
        de, a = e.get('de', ''), e.get('a', '')
        if e['volumen'].startswith(tuple(PTS_BANNED)):
            add('aviso', 'volumen-vetado', e, 'la PTS de este volumen no entra al cotejo')
        if not e.get('aprobada_por'):
            add('aviso', 'sin-aprobador', e, f'{de!r} aprobada sin `aprobada_por`')
        if not de.strip():
            add('error', 'vacia', e, 'la entrada no dice qué corrige')
            continue
        if de == a:
            add('aviso', 'no-corrige', e, f'{de!r} → {a!r} no cambia nada')
        key = (e['volumen'], e['pagina'], de, a)
        if key in seen:
            add('error', 'duplicada', e, f'{de!r} → {a!r} está dos veces')
        seen.add(key)
        bad = _bad_characters(de, a)
        if bad:
            add('error', 'caracter', e, f'{a!r} trae {"".join(sorted(bad))!r}, fuera de la lista')
    for (volume, number), es in sorted(by_page.items()):
        raw = _page_text(volume, number)
        if raw is None:
            for e in es:
                add('aviso', 'sin-pagina', e, 'GRETIL no tiene esa página')
            continue
        # sequential, as `gretil.corregida` applies them
        t = raw
        for e in es:
            de, a, veces = e.get('de', ''), e.get('a', ''), e.get('veces', 1)
            if not de:
                continue
            if t.count(de) != veces:
                add('error', 'no-encaja', e, f'{de!r} está {t.count(de)} veces, la entrada dice {veces}')
                continue
            # hyphenation is judged in its context: an entry shrunk to its core (without the
            # footnote call beside it) must not look like a stray hyphen at its edge
            at = t.find(de)
            if _cuts_a_word(t, at, de, a):
                add('error', 'fragmento', e, f'{de!r} → {a!r} corta una palabra: «{t[max(0, at - 6):at + len(de) + 6]}»')
            near = (t[max(0, at - 40):at], t[at + len(de):at + len(de) + 40])
            if not e.get('repeticion_legitima') and _adjacent_duplicates(near[0] + a + near[1]) > _adjacent_duplicates(near[0] + de + near[1]):
                add('error', 'duplicacion', e, f'{de!r} → {a!r} deja una palabra repetida: «{(near[0] + a + near[1])[25:-25]}»')
            context = (t[max(0, at - 12):at], t[at + len(de):at + len(de) + 12])
            broken = _broken_hyphenation(context[0] + de + context[1], context[0] + a + context[1])
            for b in broken:
                add('error', 'guion', e, f'{de!r} → {a!r}: {b}')
            if a.count('-') > de.count('-') and not broken:
                add('aviso', 'guion-nuevo', e, f'{de!r} → {a!r}')
            t = t.replace(de, a)
        # braces and overlaps, over GRETIL's own text
        spans = []
        for e in es:
            de = e.get('de', '')
            if not de:
                continue
            for m in re.finditer(re.escape(de), raw):
                spans.append((m.start(), m.end(), e))
                if (_touches_braces(raw, m.start(), m.end()) and not _notation_only(de, e.get('a', ''))
                        # the official errata, and what Jorge read on the scan of the page
                        and not e.get('origen', '').startswith(('Fe de erratas', 'escaneo de la página, leído por Jorge'))):
                    add('error', 'llaves', e, f'{de!r} → {e.get("a", "")!r} toca texto entre llaves')
                    break
        spans.sort(key=lambda x: (x[0], x[1]))
        for (s1, e1, x), (s2, e2, y) in zip(spans, spans[1:]):
            if x is not y and s2 < e1:
                add('aviso', 'se-pisa', y, f'{y["de"]!r} se pisa con {x["de"]!r}')
        same = {}
        for e in es:
            same.setdefault(e.get('de'), set()).add(e.get('a'))
        for de, alts in same.items():
            if len(alts) > 1:
                add('error', 'conflicto', es[0], f'{de!r} se corrige de {len(alts)} maneras: {sorted(alts)}')
    # sheets that change what GRETIL prints in braces
    if sheets is None:
        try:
            with open(SHEETS, encoding='utf-8') as fh:
                sheets = json.load(fh)['hojas']
        except FileNotFoundError:
            sheets = {}
    for key, h in sorted(sheets.items()):
        copy = h.get('copia', '')
        if not _BRACES.search(copy):
            continue
        for c in h.get('cambios', []):
            old, new = c.get('copia', ''), c.get('libro', '')
            if re.search(r'[{}]', old) and old != new and not _notation_only(old, new):
                volume, page = key.split('|')[:2]
                findings.append(Finding('aviso', 'hoja-llaves', volume, int(page),
                                        f'la hoja cambia {old!r} → {new!r}, texto entre llaves'))
    return findings


def require(findings=None) -> list:
    """The findings; raises `LayerUnhealthy` if any is an error."""
    findings = check() if findings is None else findings
    errors = [f for f in findings if f.level == 'error']
    if errors:
        raise LayerUnhealthy(f'{len(errors)} errores en la capa de GRETIL:\n' + '\n'.join(map(str, errors[:40])))
    return findings


def main(argv=None) -> int:
    findings = check()
    for f in findings:
        print(f)
    errors = sum(1 for f in findings if f.level == 'error')
    print(f'\n{errors} errores, {len(findings) - errors} avisos, '
          f'{sum(1 for e in _entries() if e.get("aprobada"))} entradas aprobadas')
    return 1 if errors else 0


if __name__ == '__main__':
    sys.exit(main())
