"""The «wr» notes of the Dictionary of Pāli (Cone) on DN, MN, SN and AN, and on the Jātaka
(Jorge, 2026-11-07: "Cone's corrections of the jataka must be enabled"), read into
fields and located in our copy of the PTS (`docs/planes/PLAN-dop.md`, Jorge, 2026-11-05).

Phase 1 (`notes`): each note is read with the DOP's typographic marks (`dop_volcado`; Jorge,
2026-11-10), with its own citation (book, volume, page and **line**), and split into fields: which
editions read the quoted text, what each other edition reads, which one Cone gives as erroneous (`wr`,
`prob. wr`, `perhaps wr`…), and where the word is in the quotation (the «gap»). Italics carry the
editions and the judgements; roman, the forms. What it cannot read it leaves as `no leída`
with its reason; it does not guess.

Phase 2 (`locate`): the site is searched by the context Cone quotes (what comes before and after
the gap), on the cited line and its neighbours, comparing only letters; where the note carries no
context, by the erroneous or the good form on that line. If there is more than one possible site, it says
`ambigua`; if there is none, `no ubicada` with the reason. Only facts: what the copy reads at the
site, and whether it is the form Cone gives as erroneous, the one she gives as good, or another.
"""
from __future__ import annotations

import json
import re
import unicodedata

from foureditions.alignment import dop_dump

BOOKS = {'D': 'DN', 'M': 'MN', 'S': 'SN', 'A': 'AN', 'Ja': 'Ja'}
EDITIONS = ('Be', 'Ce', 'Ee', 'Se')
_LETTER = 'a-zA-Zāīūṭḍṇṅñḷṃṁ'
_CITATION = re.compile(
    r'(?:(?<![\w’-])(?P<b>[A-Z][a-zāīūṭḍṇṅñḷṃ]*(?:-[a-zṭ]+)?)\s+)?'
    r'(?:(?<![\w’-])(?P<v>[IVX]+)\s+)?(?P<p>\d+)\s*,\s*(?P<l>\d+)(?P<s>[*´\']?)')
#: «wr», or its plural «wrr» when Cone judges several readings at once («Ee X, Se Y, prob. wrr»)
_VERDICT = re.compile(r'\b(?:(probably|prob|perhaps|possibly)\.?\s+)?wrr?\b')
_EDS = r'(?:Be|Ce|Ee|Se|eds)'
#: a piece of italics, in its parts
_ITALIC = re.compile(r'(?P<ed>\b(?:Be|Ce|Ee|Se|eds)\b)'
                      r'|(?P<ver>\b(?:(?:probably|prob\.?|perhaps|possibly|poss\.?)\s+)?wrr?\b)'
                      r'|(?P<pal>\b(?:so|for|or|in|at|is|are|and|but|read|with)\b)'
                      r'|(?P<sep>[;()])'
                      r'|(?P<coma>[,.?:]+)'
                      r'|(?P<otro>[^\s,;()]+)')
#: what the DOP sometimes leaves in roman although it usually goes in italics
_WITHOUT_ITALIC = re.compile(r'\b(?:is|are)\s+(?:(?:prob\.|perhaps|possibly|poss\.)\s+)?wrr?\b(?:\s+for\b)?'
                          r'|\b(?:is|are)(?:\s+prob\.)?\s*$|^\s*wrr?\s|^\s*for\s')


def letters(text: str) -> str:
    """Only the letters, in lower case, with `ṁ` as `ṃ`: what is compared."""
    t = unicodedata.normalize('NFC', text or '').replace('ṁ', 'ṃ')
    return ''.join(c.lower() for c in t if unicodedata.category(c)[0] in 'LM')


def _head(article: str) -> str:
    """The DOP entry without its number (`1agga` → `agga`) nor what goes in parentheses."""
    from foureditions.alignment.ptslib import normalize
    return normalize(re.sub(r'\(.*?\)|\d', '', article.split(',')[0]))


def _tilde_forms(lemma: str, hyphen: str, end: str) -> list:
    """What `~fin` can be under `lemma`. Cone derives from the base form and does not keep
    extending the derived one (Jorge, 2026-11-07: "Cone uses derivations, but against - she keeps
    the previous base form, she does not keep extending it"):

    - `~-fin`: the base form as is plus what follows (`ptslib._of_tilde`);
    - under a verb (`paveseti`, `pasārayati`, `osakkati`), the stem without the present
      ending plus the ending: `~itānaṃ` = `pavesitānaṃ`, `~iyittha` = `pasāriyittha`,
      `~amānaṃ` = `osakkamānaṃ` — not `osakkatamānaṃ`;
    - under a lemma ending in niggahīta (`jīvagāhaṃ`, adverb), `~aṃ` replaces its end
      (`jīvagāhaṃ`, not `jīvagāhaṃaṃ`);
    - otherwise, the general rule: the lemma without its final vowel plus the ending.

    The first is the one that holds; the others stay as alternatives."""
    from foureditions.alignment import ptslib as P
    f = P.normalize(end)
    out = []
    if not hyphen and f:
        for d in ('ayati', 'eti', 'āti', 'ati', 'iti', 'oti'):
            if lemma.endswith(d) and len(lemma) > len(d) + 1:
                out.append(lemma[:-len(d)] + f)
                break
        if not out and lemma.endswith('ṃ') and len(lemma) > 2 and f[0] in P._VOWELS:
            base = lemma[:-1]
            out.append((base[:-1] if base[-1] in P._VOWELS else base) + f)
    out.append(P._of_tilde(lemma, hyphen, end))
    return list(dict.fromkeys(out))


_DPD = None


def _known(forma: str) -> bool:
    """Whether the DPD knows the form (without it, none: the order stays as it was)."""
    global _DPD
    if _DPD is None:
        from foureditions.apparatus.compounds import DpdLexicon
        _DPD = DpdLexicon()
    return _DPD.known(unicodedata.normalize('NFC', forma).replace('ṁ', 'ṃ'))


def _lemma(lemma: str, head: str) -> str:
    """The section's lemma, whole: `~ayati` under `paveseti` = `pavesayati`."""
    from foureditions.alignment import ptslib as P
    parts = [x.strip() for x in lemma.split(',') if x.strip()]
    base = next((P.normalize(x) for x in parts if '~' not in x), None) or head
    last = parts[-1] if parts else lemma
    m = re.fullmatch(r'~(-?)([^\W\d_]*)', last)
    if m and base:
        return _tilde_forms(base, m.group(1), m.group(2))[0]
    return P.normalize(parts[0] if parts else lemma)


def _cards(text: str) -> list:
    """The words of a text of Cone's, with `° x` and `°- x` joined into one."""
    return re.sub(r'°(’)?\s*-?\s*', lambda m: '°' + (m.group(1) or '') + '-', text).split()


def forms(card: str, lemma: str, head: str) -> list | None:
    """The whole forms of a word of Cone's (`~aṃ`, `°-suttaṃ`, `atujā`), the general one
    first. `None` if it cannot be restored."""
    from foureditions.alignment import ptslib as P
    lemma_n = _lemma(lemma, head)
    m = re.fullmatch(r'(?P<pre>[^~°]*)~(?P<g>-?)(?P<fin>[^\W\d_]*)(?P<post>.*)', card)
    if m:
        if lemma.strip().startswith('~'):
            return None     # the subentry is only «~ayati»: it is not known from which form it comes
        return [m.group('pre') + f + m.group('post') for f in _tilde_forms(lemma_n, m.group('g'), m.group('fin'))]
    m = re.fullmatch(r'(?P<pre>[^°]*)°(?P<el>’)?-?(?P<tr>[^\W\d_]+)(?P<post>.*)', card)
    if m:
        if not head:
            return None
        return [m.group('pre') + P._compound(head, m.group('tr'), bool(m.group('el'))) + m.group('post')]
    if '~' in card or '°' in card:
        return None
    return [card]


def expand(text: str, lemma: str, head: str) -> str | None:
    """Cone's text with `~` (the section's lemma) and `°` (the entry) put in, with the
    general form of each abbreviation. `None` if one cannot be restored."""
    fs = [forms(w, lemma, head) for w in _cards(text)]
    if any(f is None for f in fs):
        return None
    return ' '.join(f[0] for f in fs)


def _parentheses(t: str, i: int) -> int:
    """The closing of the parenthesis opening at `i` (or -1)."""
    d = 0
    for j in range(i, len(t)):
        if t[j] == '(':
            d += 1
        elif t[j] == ')':
            d -= 1
            if d == 0:
                return j
    return -1


def _citations(t: str) -> list:
    """The citations of a DOP text, in order, with the book and volume inherited from the previous
    citation when Cone omits them («D I 20, 5 (…); 22, 16 (…)», «D I 51, 22 and II 284, 2»).
    `[(ini, fin, libro, volumen, pagina, linea, signo)]`."""
    out, book, vol = [], None, None
    for m in _CITATION.finditer(t):
        b, v = m.group('b'), m.group('v')
        if b:
            book, vol = b, v
        elif v:
            vol = v
        out.append((m.start(), m.end(), book, vol, int(m.group('p')), int(m.group('l')), m.group('s')))
    return out


def _eds(text: str) -> list:
    return [e.strip() for e in text.split(',') if e.strip()]


def _verdict(text: str) -> str | None:
    m = _VERDICT.search(text)
    if not m:
        return None
    g = {'probably': 'prob.', 'prob': 'prob.'}.get(m.group(1), m.group(1))
    return (g + ' wr') if g else 'wr'


def _units(chunks: list) -> list:
    """The pieces of a note in units: `('F', form)`, `('E', class, word)` of the italics,
    `('L', line)` and `('S', sign)`."""
    partidos = []
    for tipo, x in chunks:
        if tipo == 'roman' and _WITHOUT_ITALIC.search(x):
            i = 0
            for m in _WITHOUT_ITALIC.finditer(x):
                partidos += [('roman', x[i:m.start()]), ('editorial', m.group())]
                i = m.end()
            partidos.append(('roman', x[i:]))
        else:
            partidos.append((tipo, x))
    out = []
    for tipo, x in partidos:
        if tipo == 'line':
            out.append(('L', x.strip()))
        elif tipo == 'editorial':
            for m in _ITALIC.finditer(x):
                k = m.lastgroup
                if k == 'sep':
                    out.append(('S', m.group()))
                elif k != 'coma':
                    out.append(('E', k, m.group()))
        else:
            for pedazo in re.split(r'([;()])', x):
                if pedazo in (';', '(', ')'):
                    out.append(('S', pedazo))
                elif pedazo.strip(' ,.?:'):
                    out.append(('F', pedazo.strip(' ,.?:')))
    return out


def _judgement(text: str) -> str:
    g = re.match(r'(probably|prob\.?|perhaps|possibly|poss\.?)\s', text)
    if not g:
        return 'wr'
    return ('prob.' if g.group(1).startswith('prob') else
            'possibly' if g.group(1).startswith('poss') else g.group(1)) + ' wr'


def read_citation(us: list) -> dict:
    """The fields of a note in parentheses, up to the first other citation (a commentary, a
    parallel). `{cita, grupos: [{eds, lectura|None (=the citation), veredicto}], extra}` or `{motivo}`."""
    if us and us[0] == ('S', '('):
        us = us[1:]
    if us and us[-1] == ('S', ')'):
        us = us[:-1]
    i, citation, prof = 0, [], 0
    while i < len(us) and us[i][0] in 'FS':
        u = us[i]
        i += 1
        if u == ('S', ';') and prof == 0:
            break
        if u[0] == 'S':
            prof += {'(': 1, ')': -1}.get(u[1], 0)
        citation.append(u[1])
    groups, extra, pending, judgement, mode, comment, other_citation = [], [], [], None, None, False, False
    while i < len(us):
        u = us[i]
        i += 1
        if u[0] == 'L':
            other_citation = True
            break
        if u[0] == 'S':
            if u[1] == ';':
                pending, judgement, mode, comment = [], None, None, False
            continue
        if comment:
            continue
        if u[0] == 'E':
            kind, v = u[1], u[2]
            if kind == 'ed':
                if pending and mode == 'so':
                    pending = []
                mode = None
                pending.append(v)
            elif kind == 'ver':
                if pending:
                    judgement = _judgement(v)
                elif groups:
                    groups[-1]['veredicto'] = _judgement(v)
                    if 'wrr' in v:          # the plural also judges the readings in a row before
                        for g in reversed(groups[:-1]):
                            if g['lectura'] is None or g['veredicto']:
                                break
                            g['veredicto'] = _judgement(v)
            elif v == 'so':
                groups.append({'eds': pending, 'lectura': None, 'veredicto': None})
                pending, mode = [], 'so'
            elif v in ('for', 'or'):
                mode = v
            elif v not in ('but', 'and'):
                comment = True
        elif pending:
            groups.append({'eds': pending, 'lectura': u[1], 'veredicto': judgement})
            pending, judgement, mode = [], None, None
        elif mode in ('for', 'or'):
            extra.append({'relacion': mode, 'forma': u[1]})
            mode = None
    if not groups:
        if other_citation:
            return {'motivo': 'la nota habla del comentario, no del texto canónico', 'de_ee': False}
        return {'motivo': 'la nota no dice qué ediciones leen la cita'}
    return {'cita': ' '.join(citation).replace('( ', '(').replace(' )', ')'), 'grupos': groups, 'extra': extra}


def read_phrase(us: list) -> dict:
    """«X in Ee at D I 31, 1 is wr for Y (Be, Ce so; Se Z)»: the erroneous forms, the good ones with
    the editions Cone attributes to them, and what each other edition reads."""
    i, before = 0, []
    while i < len(us) and us[i][0] != 'E':
        if us[i][0] == 'F':
            before.append(us[i][1])
        i += 1
    r = {'erroneas': before, 'eds': [], 'buenas': [], 'otras': []}
    phase, pending, prof, con = 'in', [], 0, False
    while i < len(us):
        u = us[i]
        i += 1
        if u[0] == 'L':
            continue
        if u[0] == 'S':
            if u[1] == '(':
                prof += 1
            elif u[1] == ')':
                prof -= 1
            elif u[1] == ';':
                pending = []
                follows = i < len(us) and us[i][0] == 'E' and (us[i][1] == 'ed' or us[i][2] == 'read')
                if prof == 0 and phase in ('tras', 'is') and not follows:
                    break
            continue
        if u[0] == 'E':
            kind, v = u[1], u[2]
            if phase == 'in':
                if kind == 'ed':
                    r['eds'].append(v)
                elif v == 'at':
                    phase = 'at'
                elif v in ('is', 'are'):
                    phase = 'is'
            elif phase == 'at':
                if v in ('is', 'are'):
                    phase = 'is'
            elif phase == 'is':
                if v in ('for', 'read'):
                    phase = 'for'
                elif kind == 'ed':
                    pending.append(v)
            elif kind == 'ed':
                if con and r['buenas']:
                    r['buenas'][-1]['eds'].append(v)
                else:
                    pending.append(v)
            elif v == 'so':
                if r['buenas']:
                    r['buenas'][-1]['eds'] += pending
                pending = []
            elif v == 'or':
                phase = 'for'
            elif v == 'with':
                pending, con = [], True
            elif v == 'in' or (kind == 'ver' and phase == 'tras'):
                break
        elif phase == 'for':
            r['buenas'].append({'forma': u[1], 'eds': []})
            phase = 'tras'
        elif phase in ('tras', 'is') and pending:
            r['otras'].append({'eds': pending, 'forma': u[1]})
            pending = []
            if phase == 'is':
                phase = 'tras'
    return r


def _partial(forma: str) -> str | None:
    """`ini` if Cone writes only the start of the word (`paccusa-`), `fin` if only the end
    (`-sarīro`), `medio` if a piece from inside (`-ttā-`); `None` if she writes it whole."""
    f = forma.strip()
    if ' ' in f or not letters(f):
        return None
    a, b = f.startswith('-'), f.endswith('-')
    return 'medio' if a and b else 'fin' if a else 'ini' if b else None


def _gap(cita: list, reading: list) -> tuple | None:
    """`(ini, fin, puntos)`: the stretch of words of the quotation occupied by the alternative reading
    (as many words as it, or one more or one fewer), the most similar by letters; if the
    reading is a piece of a word (`paccusa-`), the word of the quotation most similar to it in
    its part. Between equally similar stretches, `None`: none is chosen."""
    from rapidfuzz import fuzz
    li = letters(' '.join(reading))
    if not li:
        return None
    n = len(reading)
    candidate = []
    if n == 1 and _partial(reading[0]):
        for k, w in enumerate(cita):
            lw = letters(w)
            if lw:
                candidate.append((fuzz.partial_ratio(li, lw), 0, k, k + 1))
    else:
        for w in (n, n - 1, n + 1):
            if w < 1:
                continue
            for k in range(len(cita) - w + 1):
                p = fuzz.ratio(li, letters(' '.join(cita[k:k + w])))
                candidate.append((p, -abs(w - n), k, k + w))
    if not candidate:
        return None
    candidate.sort(reverse=True)
    best = candidate[0]
    if best[0] < 50:
        return None
    if len(candidate) > 1 and candidate[1][0] == best[0] and candidate[1][1] == best[1] \
            and (candidate[1][2], candidate[1][3]) != (best[2], best[3]):
        return None
    return best[2], best[3], round(best[0])


def _possible(cards: list, lemma: str, head: str, limit: int = 8) -> list | None:
    """The possible whole forms of some words of Cone's (all the combinations of the
    alternatives of each `~`, up to `limit`), the general one first."""
    import itertools
    fs = [forms(w, lemma, head) for w in cards]
    if any(f is None for f in fs):
        return None
    out = []
    for c in itertools.product(*fs):
        out.append(' '.join(c))
        if len(out) >= limit:
            break
    return out


def _row(base: dict, cita: tuple, **campos) -> dict:
    book, vol, pag, lin, sign = cita[2], cita[3], cita[4], cita[5], cita[6]
    return {**base, 'cita': {'libro': book, 'volumen': vol, 'pagina': pag, 'linea': lin,
                             'verso': sign in ('*', "'", '´'),
                             'texto': f'{book} {vol} {pag}, {lin}{sign}'}, **campos}


def _of_section(s: dict) -> list:
    """The «wr» notes of a DOP section citing DN, MN, SN or AN."""
    t = s['texto']
    plain, origin = dop_dump.plain(s['trozos'])
    if plain != t:
        raise ValueError(f"los trozos de «{s['articulo']}» no dan su texto")

    def marks(ini: int, end: int) -> list:
        return _units(dop_dump.span(s['trozos'], t, origin, ini, end))

    lemma, head = s['lema'], _head(s['articulo'])
    citations = _citations(t)
    out = []
    base = {'articulo': s['articulo'], 'lema': lemma}
    # 1) notes in parentheses, with the citation preceding them
    for m in re.finditer(r'\(', t):
        j = _parentheses(t, m.start())
        if j < 0:
            continue
        interior = t[m.start() + 1:j]
        if not _VERDICT.search(interior):
            continue
        before = [c for c in citations if c[1] <= m.start() and m.start() - c[1] <= 12
                 and not t[c[1]:m.start()].strip(' foll.')]
        if not before or before[-1][2] not in BOOKS or not before[-1][3]:
            continue
        c = before[-1]
        note = t[m.start():j + 1]
        f = read_citation(marks(m.start(), j + 1))
        if 'motivo' in f:
            out.append(_row(base, c, tipo='cita', nota=note, leida=False, motivo=f['motivo'],
                             **({'de_ee': False} if f.get('de_ee') is False else {})))
            continue
        out.append(_row(base, c, tipo='cita', nota=note, **_with_proposal(f, lemma, head)))
    # 2) «X in Ee at D I 31, 1 is wr for Y»
    for m in re.finditer(r'(?:^|—|;|\.\s|\)\s)\s*(?P<x>[^;—()]*?)\s+(?:in\s+(?P<eds>(?:eds|Be|Ce|Ee|Se)'
                         r'(?:\s*,\s*(?:Be|Ce|Ee|Se))*)(?:,\s*eg)?\s+)?at\s+(?P<at>[^;—]*?)\s+is\s+'
                         r'(?P<ver>(?:(?:probably|prob|perhaps|possibly)\.?\s+)?wr)\b(?P<cola>[^—]*)', t):
        if len(m.group('x').split()) > 4:
            continue                # it is not a form: it is Cone's prose before «at»
        if not m.group('x').strip() or re.fullmatch(r'(?:in\s+)?(?:eds|Be|Ce|Ee|Se)', m.group('x').strip()):
            continue                # the form came before, out of reach: it is not this sentence
        eds = _eds(m.group('eds')) if m.group('eds') else ['eds']
        if 'Ee' not in eds and 'eds' not in eds:
            continue
        at_start = m.start('at')
        cs = [c for c in citations if at_start <= c[0] < m.end('at') and c[2] in BOOKS and c[3]]
        if not cs:
            continue
        raw = m.group(0)
        start = m.start() + len(raw) - len(raw.lstrip('—;.) '))
        note = raw.lstrip('—;.) ').strip()
        f = read_phrase(marks(start, start + len(note)))
        xs = []
        for form in re.split(r'\s*,\s*', ' '.join(f['erroneas'])):
            xs += _possible(_cards(form), lemma, head) or []
        xs = list(dict.fromkeys(xs)) or None
        x = xs[0] if xs else None
        ys, eds_good = [], []
        for b in f['buenas']:
            for form in re.split(r'\s*,\s*', b['forma']):
                # without the homonym number («uddhasta 2») nor the letter in parentheses («upapajjita(r)»)
                form = re.sub(r'\s+\d+$|\([a-z]\)$', '', form)
                ys += (_possible(_cards(form), lemma, head) or [])[:1]
            eds_good += [e for e in b['eds'] if e not in eds_good]
        y = ys[0] if ys else None
        context = _phrase_context(m.group('at'), xs, lemma, head) if xs else None
        other = []
        for o in f['otras']:
            fs = _possible(_cards(o['forma']), lemma, head)
            if fs:
                other.append({'eds': o['eds'], 'lectura': fs[0], 'formas': fs})
        for c in cs:
            if x is None:
                out.append(_row(base, c, tipo='frase', nota=note, leida=False,
                                 motivo='no se puede reponer la abreviatura de la forma'))
                continue
            out.append(_row(base, c, tipo='frase', nota=note, leida=True,
                             veredicto=_verdict(m.group('ver')), ediciones_erroneas=eds,
                             ediciones_buenas=eds_good,
                             erronea=x, erroneas=xs, buena=y, buenas=ys,
                             parcial=_partial(x), parcial_buena=_partial(y) if y else None,
                             otras=other,
                             contexto=context if len(cs) == 1 else None))
    # 3) the plural: «paliṃ khaneyya, paliṃ khaṇitvā in Ee at S II 88, 7 are wrr for palikhaṇeyya,
    # palikhaṇitvā», «pacchāgañchī ti in Ee and pacchāgacchī ti in Se at A I 278, 24 are prob. wrr
    # for paccāgacchī ti». Each «in EDS» carries its forms before it; the citation is its own or, if it has
    # none, that of the next group.
    for m in re.finditer(r'(?:^|—|;|\.\s|\)\s)\s*(?P<s>[^;—()]*?\bin\s+(?:eds|Be|Ce|Ee|Se)\b[^;—()]*?)\s+are\s+'
                         r'(?P<ver>(?:(?:probably|prob|perhaps|possibly)\.?\s+)?wrr)\b(?P<cola>[^—]*)', t):
        s0, s1 = m.span('s')
        occ = [(s0 + o.start(), s0 + o.end(), _eds(o.group('eds')))
               for o in re.finditer(rf'\s+in\s+(?P<eds>{_EDS}(?:\s*,\s*{_EDS})*)\b', t[s0:s1])]
        groups, desde = [], s0
        for k, (a_, b_, eds) in enumerate(occ):
            hasta = occ[k + 1][0] if k + 1 < len(occ) else s1
            cs = [c for c in citations if b_ <= c[0] < hasta]
            txt = re.sub(r'^\s*(?:,|and\b)\s*', '', t[desde:a_]).strip()
            groups.append({'formas': [x for x in re.split(r'\s*,\s*|\s+and\s+', txt) if x],
                           'eds': eds, 'citas': cs})
            desde = max([c[1] for c in cs], default=b_)
        mm = re.match(r'\s*for\s+(?P<y>[^();.]+?)(?:\s+qqv\b|\s+qv\b|\s*\(|\s*[.;]|\s+or\s|$)',
                      m.group('cola'))
        ys_txt = [x for x in re.split(r'\s*,\s*|\s+and\s+', mm.group('y').strip())] if mm else []
        raw = m.group(0)
        start = m.start() + len(raw) - len(raw.lstrip('—;.) '))
        note = raw.lstrip('—;.) ').strip()
        if not ys_txt:                  # «are wrr, prob. for X, Y»
            ys_txt = [y for b in read_phrase(marks(start, start + len(note)))['buenas']
                      for y in re.split(r'\s*,\s*', b['forma'])]
        total, seen_before = sum(len(g['formas']) for g in groups), 0
        for k, g in enumerate(groups):
            if 'Ee' not in g['eds'] and 'eds' not in g['eds']:
                continue
            cs = next((h['citas'] for h in groups[k:] if h['citas']), [])
            cs = [c for c in cs if c[2] in BOOKS and c[3]]
            n = len(g['formas'])
            for i, x_txt in enumerate(g['formas']):
                y_txt = (ys_txt[i] if len(ys_txt) == n else ys_txt[0] if len(ys_txt) == 1 else
                         ys_txt[seen_before + i] if len(ys_txt) == total else '')
                xs = _possible(_cards(x_txt), lemma, head)
                ys = _possible(_cards(y_txt), lemma, head) if y_txt else None
                piece = {'pieza': i + 1} if n > 1 else {}
                for c in cs:
                    if not xs:
                        out.append(_row(base, c, tipo='frase', nota=note, leida=False,
                                         motivo='no se puede reponer la abreviatura de la forma', **piece))
                        continue
                    out.append(_row(base, c, tipo='frase', nota=note, leida=True,
                                     veredicto=_verdict(m.group('ver')), ediciones_erroneas=g['eds'],
                                     erronea=xs[0], erroneas=xs, buena=ys[0] if ys else None,
                                     buenas=ys or [], parcial=_partial(xs[0]),
                                     parcial_buena=_partial(ys[0]) if ys else None,
                                     otras=[], contexto=None, **piece))
            seen_before += n
    return out


def _phrase_context(at: str, xs: list, lemma: str, head: str) -> dict | None:
    """«pati in Ee at A IV 191, 6 (laṅghi pati kubbaraṃ hanti) is wr»: the text Cone quotes
    in parentheses after the reference, split into what comes before and after the form.
    `None` if there is none or the form is not in it exactly once."""
    ps = re.findall(r'\(([^()]*)\)', at)
    if len(ps) != 1 or re.search(r'\b(?:Be|Ce|Se|Ee|eds)\b|\d', ps[0]):
        return None
    fs = [forms(w, lemma, head) for w in _cards(ps[0].strip(' .…'))]
    if not fs or any(f is None for f in fs):
        return None
    pal = [f[0] for f in fs]
    n = len(xs[0].split())
    sites = [k for k in range(len(pal) - n + 1)
              if any(letters(' '.join(pal[k:k + n])) == letters(x) for x in xs)]
    if len(sites) != 1:
        return None
    k = sites[0]
    left, right = pal[:k], pal[k + n:]
    if '…' in left:
        left = left[len(left) - left[::-1].index('…'):]
    if '…' in right:
        right = right[:right.index('…')]
    return {'antes': ' '.join(left), 'despues': ' '.join(right)}


def _with_proposal(f: dict, lemma: str, head: str) -> dict:
    """`_citation_fields`, and before the good ones the form Cone proposes («Ee so, perhaps wr for X»)."""
    c = _citation_fields(f, lemma, head)
    if c.get('leida'):
        por = [y for e in f['extra'] if e['relacion'] == 'for'
               for y in (_possible(_cards(e['forma']), lemma, head) or [])[:1]]
        if por:
            c['buenas'] = list(dict.fromkeys(por + c['buenas']))
            c['buena'] = c['buenas'][0]
    return c


def _citation_fields(f: dict, lemma: str, head: str) -> dict:
    """From an already split note in parentheses: the erroneous form (Eᵉ's, if Cone gives it as
    erroneous), the good one (that of the editions that do not err), the context and the gap."""
    cards = _cards(f['cita'])
    fs = [forms(w, lemma, head) for w in cards]
    if any(x is None for x in fs):
        return {'leida': False, 'motivo': 'no se puede reponer una abreviatura de la cita'}
    citation = [x[0] for x in fs]
    q = ' '.join(citation)
    groups = f['grupos']
    ee = [g for g in groups if ('Ee' in g['eds'] or 'eds' in g['eds']) and g['veredicto']] \
        or [g for g in groups if 'Ee' in g['eds'] or 'eds' in g['eds']]
    if not ee:
        return {'leida': False, 'de_ee': False, 'motivo': 'la nota no dice qué lee Eᵉ'}
    ee = ee[0]
    if not citation:
        # without quoted text: the good one is the entry's form at that site, which Cone does not write
        if ee['lectura'] is None and not ee['veredicto'] and any(
                g['veredicto'] for g in groups if 'Ee' not in g['eds'] and 'eds' not in g['eds']):
            return {'leida': False, 'de_ee': False,
                    'motivo': 'Eᵉ lee como las demás; la errata es de otra edición'}
        if ee['lectura'] is None or not ee['veredicto']:
            return {'leida': False, 'motivo': 'la nota no cita texto y Eᵉ no da otra lectura'}
        xs = _possible(_cards(ee['lectura']), lemma, head)
        if xs is None:
            return {'leida': False, 'motivo': 'no se puede reponer una abreviatura de la lectura'}
        return {'leida': True, 'veredicto': ee['veredicto'], 'ediciones_erroneas': ee['eds'],
                'ediciones_buenas': groups[0]['eds'], 'erronea': xs[0], 'erroneas': xs,
                'buena': None, 'buenas': [], 'buena_es_la_entrada': _lemma(lemma, head),
                'parcial': _partial(xs[0]), 'cita_expandida': '', 'contexto': None}
    if not ee['veredicto'] and not any(g['veredicto'] for g in groups if g is not ee and g['lectura'] is None):
        return {'leida': False, 'de_ee': False, 'motivo': 'Cone no da por errónea la lectura de Eᵉ'}
    if ee['lectura'] is None:
        # Eᵉ reads the quotation and Cone doubts it: the good one is another group's reading
        others = [g for g in groups if g['lectura'] is not None and not g['veredicto']]
        if not others:
            return {'leida': False, 'motivo': 'Eᵉ lee la cita y ninguna otra edición da otra lectura'}
        alt_txt, eds_good, erronea_en_cita = others[0]['lectura'], others[0]['eds'], True
    else:
        if not ee['veredicto']:
            return {'leida': False, 'de_ee': False, 'motivo': 'Cone no da por errónea la lectura de Eᵉ'}
        alt_txt, eds_good, erronea_en_cita = ee['lectura'], groups[0]['eds'], False
    if '…' in alt_txt:
        return {'leida': False, 'motivo': 'la lectura alternativa tiene varios trozos («…»)'}
    alt_f = _cards(alt_txt)
    alts = _possible(alt_f, lemma, head)
    if alts is None:
        return {'leida': False, 'motivo': 'no se puede reponer una abreviatura de la lectura'}
    h = _gap(citation, alts[0].split())
    if h is None:
        return {'leida': False, 'motivo': 'no se sabe qué palabra de la cita sustituye la lectura'}
    a, b, points = h
    spans = _possible(cards[a:b], lemma, head)
    left, right = citation[:a], citation[b:]
    if '…' in left:
        left = left[len(left) - left[::-1].index('…'):]
    if '…' in right:
        right = right[:right.index('…')]
    if erronea_en_cita:
        erroneous, good = spans, alts
    else:
        erroneous, good = alts, spans
    # what the other editions read, each with its own; if Eᵉ reads the quotation and the others do not all
    # read the same, Cone does not say which is the good one: none is chosen
    other = []
    for g in groups:
        if g['lectura'] is None or 'Ee' in g['eds'] or 'eds' in g['eds'] or '…' in g['lectura']:
            continue
        fs = _possible(_cards(g['lectura']), lemma, head)
        if fs:
            other.append({'eds': g['eds'], 'lectura': fs[0], 'formas': fs})
    if erronea_en_cita and len({letters(o['lectura']) for o in other}) > 1:
        good, eds_good = [], []
    return {'leida': True, 'veredicto': ee['veredicto'] or next(
                (g['veredicto'] for g in groups if g['veredicto']), None),
            'ediciones_erroneas': ee['eds'], 'ediciones_buenas': eds_good,
            'erronea': erroneous[0], 'erroneas': erroneous, 'buena': good[0] if good else None,
            'buenas': good, 'otras': other,
            'parcial': _partial(alts[0]), 'parcial_de': 'buena' if erronea_en_cita else 'erronea',
            'cita_expandida': q, 'contexto': {'antes': ' '.join(left), 'despues': ' '.join(right)},
            'parecido_hueco': points}


def notes(texts: list | None = None) -> list:
    """All the «wr» notes of DN, MN, SN, AN and the Jātaka, one per note and citation, without repeating (the
    DOP's index gives the same section under many entries)."""
    from foureditions.alignment import ptslib as P
    texts = P._texts_with_notes() if texts is None else texts
    vistas, out = set(), []
    unicas = {}
    for s in texts:
        unicas.setdefault(s['texto'], s)
    for s in unicas.values():
        for f in _of_section(s):
            k = (f['nota'], f['cita']['texto'], f.get('pieza'))
            if k in vistas:
                continue
            vistas.add(k)
            out.append(f)
    for f in out:
        f['id'] = _id(f)
    out.sort(key=lambda f: (list(BOOKS).index(f['cita']['libro']), _roman_numeral(f['cita']['volumen']),
                            f['cita']['pagina'], f['cita']['linea'], f['nota']))
    return out


def _roman_numeral(v: str) -> int:
    val = {'I': 1, 'V': 5, 'X': 10}
    n = 0
    for i, c in enumerate(v or ''):
        n += -val[c] if i + 1 < len(v) and val[v[i + 1]] > val[c] else val[c]
    return n


def _id(f: dict) -> str:
    import hashlib
    piece = f"|{f['pieza']}" if f.get('pieza') else ''   # several forms of one note in the plural
    return hashlib.sha1(f"{f['nota']}|{f['cita']['texto']}{piece}".encode()).hexdigest()[:10]


# ---------------------------------------------------------------- phase 2: where it falls in the copy

def _lines(text: str) -> list:
    """`[(ini, fin)]` of each line of the page (1 is the first)."""
    out, i = [], 0
    for r in text.split('\n'):
        out.append((i, i + len(r)))
        i += len(r) + 1
    return out


def _key(c: str, sig: str) -> str:
    """The letter as it is compared: the nasal at word end or before a stop is a single one
    (`uttaman ti` = `uttamaṃ`, `saṅgha` = `saṃgha`): the PTS writes it `m`, `n`, `ṅ` or `ṃ` according to
    what follows; it is notation, not reading."""
    if c in 'ṃṁ':
        return 'm'
    if c == 'ṅ' and sig in 'kg':
        return 'm'
    if c in 'nm' and not sig:
        return 'm'
    return c


def _mapping(text: str, a: int = 0, b: int | None = None) -> tuple:
    """The letters of `texto[a:b]` as they are compared, the position in `texto` of each and the
    set of those opening a word."""
    t = unicodedata.normalize('NFC', text)
    b = len(t) if b is None else b
    idx = [i for i in range(a, b) if unicodedata.category(t[i])[0] == 'L']
    ls, position, abre = [], [], set()

    def joined(x: str) -> bool:
        # between two letters of the same word: nothing, or a hyphen (of a compound, or of a line
        # end followed by the break, or the page cut `page_with_next` puts)
        if not x:
            return True
        y = x.strip(' \n')
        return bool(y) and x.rstrip(' \n─').endswith(('-', '­')) and set(y) <= set('-­─\n ')

    for k, i in enumerate(idx):
        c = t[i].lower()
        j = idx[k + 1] if k + 1 < len(idx) else None
        sig = t[j].lower() if j is not None and joined(t[i + 1:j]) else ''
        if k == 0 or not joined(t[idx[k - 1] + 1:i]):
            abre.add(k)
        ls.append(_key(c, sig))
        position.append(i)
    return ''.join(ls), position, abre


def clave(text: str) -> str:
    """The letters of a text of Cone's as they are compared with the copy."""
    return _mapping(text)[0]


def _words(text: str, a: int, b: int) -> tuple:
    """Widens `[a, b)` to whole words of the copy."""
    while a > 0 and not text[a - 1].isspace():
        a -= 1
    while b < len(text) and not text[b].isspace():
        b += 1
    return a, b


def _forms_of(f: dict) -> tuple:
    """`(erroneous, good)` of a note, as they are compared, with what each has of a piece
    (`ini`, `fin`, `medio` or `None`)."""
    pe = f.get('parcial') if f.get('parcial_de', 'erronea') == 'erronea' else None
    pb = f.get('parcial') if f.get('parcial_de') == 'buena' else f.get('parcial_buena')
    errs = [(clave(x), pe) for x in (f.get('erroneas') or [f['erronea']]) if clave(x)]
    good_keys = [(clave(x), pb) for x in (f.get('buenas') or ([f['buena']] if f.get('buena') else []))
            if clave(x)]
    return errs, good_keys


def _matches(copy: str, forma: str, parcial: str | None) -> bool:
    if parcial == 'ini':
        return copy.startswith(forma)
    if parcial == 'fin':
        return copy.endswith(forma)
    if parcial == 'medio':
        return forma in copy
    return copy == forma


_FINAL_VOWEL = 'aāiīuū'


def _stem(forma: str) -> str | None:
    """The stem of a dictionary form (`onaha` → `onah`), to find it declined; `None`
    if it is short (fewer than 5 letters) or does not end in a vowel."""
    if len(forma) < 5 or forma[-1] not in _FINAL_VOWEL:
        return None
    return forma[:-1]


def _similarity(x: str, forms_: list) -> float:
    from rapidfuzz import fuzz
    return max([fuzz.ratio(x, f) for f in forms_] or [0])


def page_with_next(text: str, siguiente: str, renglones: int = 3) -> str:
    """The page with the first lines of the next, after a dash: a word the
    PTS splits between two pages (`nihata-` / `paccāmitto`) is read whole."""
    if not siguiente:
        return text
    return text + '\n' + '─' * 24 + '\n' + '\n'.join(siguiente.split('\n')[:renglones])


def locate(f: dict, text: str, margin: int = 2) -> dict:
    """Where note `f` falls on page `texto` (laid out, line by line; it may carry at the
    end, after a dash, the start of the next: `page_with_next`).

    `{estado, metodo, ini, fin, linea, copia, lee, motivo, bandas}`: `state` is `ubicada`,
    `ambigua` or `no ubicada`; `lee` says whether the copy carries there the form Cone gives as erroneous
    (`erronea`), the one she gives as good (`buena`) or something else (`otra`); `bandas`, the cited line.

    The site is searched, in this order, by the context Cone quotes on both sides of the gap;
    by that of one side, with the gap occupied by the erroneous or the good one; by that of one side only,
    reading what the copy carries next; and, without context, by the erroneous or the good form
    (or its stem, if Cone gives the dictionary form) at the start of a word. All on the cited
    line and on the `margen` ones on each side."""
    rs = _lines(text)
    n_cone = f['cita']['linea']
    # Cone counts the lines with text: without the empty ones above a title (measured on the
    # sites found: 586 of 607 on their line this way, 546 counting all)
    full = [i for i, (x, y) in enumerate(rs) if text[x:y].strip()]
    n = full[n_cone - 1] + 1 if 1 <= n_cone <= len(full) else len(rs) + n_cone
    bands = [list(rs[n - 1])] if 1 <= n <= len(rs) else []
    result = {'bandas': bands, 'linea_cone': n_cone}

    def counted(x: int) -> int:
        """The line number as Cone counts it, of the line on which position `x` falls."""
        k = text[:x].count('\n')
        return sum(1 for i in full if i <= k)
    if not text:
        return {**result, 'estado': 'no ubicada', 'motivo': 'la página no está en la copia'}
    if not f.get('leida'):
        return {**result, 'estado': 'no ubicada', 'motivo': 'la nota no se pudo leer: ' + f.get('motivo', '')}
    lo, hi = max(0, n - 1 - margin), min(len(rs), n + margin)
    if '─' * 24 in text:
        hi = len(rs) if n + margin >= text[:text.index('─' * 24)].count('\n') else hi
    if lo >= hi:
        return {**result, 'estado': 'no ubicada',
                'motivo': f'la página de la copia tiene {len(full)} renglones con texto; Cone cita el {n_cone}'}
    a, b = rs[lo][0], rs[hi - 1][1]
    ls, position, abre = _mapping(text, a, b)
    errs, good_keys = _forms_of(f)
    other = [(clave(x), o['eds']) for o in f.get('otras') or [] for x in o['formas'] if clave(x)]
    # also what Cone says the other editions read: if the copy carries that, there is the site
    forms_ = list(dict.fromkeys([x for x, _ in errs + good_keys] + [x for x, _ in other]))
    parciales = {x: p for x, p in errs + good_keys}
    length = max(len(x) for x in forms_) if forms_ else 10
    words = max([len(x.split()) for x in (f.get('erroneas') or []) + (f.get('buenas') or [])] or [1])
    context = f.get('contexto') or {}
    left, right = clave(context.get('antes', ''))[-25:], clave(context.get('despues', ''))[:25]
    sites = []

    def en_palabra(k: int, forma: str) -> bool:
        return k in abre or parciales.get(forma) in ('fin', 'medio')

    if left and right:
        for m in re.finditer(re.escape(left) + '(.{0,%d}?)' % (length + 15) + re.escape(right), ls):
            sites.append((m.start(1), m.end(1), 'contexto a los dos lados'))
    if not sites and (left or right):
        for form in forms_:
            if left:
                for m in re.finditer(re.escape(left + form), ls):
                    k = m.start() + len(left)
                    if en_palabra(k, form):
                        sites.append((k, k + len(form), 'contexto de un lado'))
            if right:
                for m in re.finditer(re.escape(form + right), ls):
                    if en_palabra(m.start(), form):
                        sites.append((m.start(), m.start() + len(form), 'contexto de un lado'))
    if not sites and (left or right):
        # the context of one side is there, but neither the erroneous nor the good follows it: what
        # the copy carries in its place is read (as many words as the gap)
        side = [(m.end(), 'antes') for m in re.finditer(re.escape(left), ls)] if len(left) >= 8 else []
        side += [(m.start(), 'despues') for m in re.finditer(re.escape(right), ls)] if len(right) >= 8 else []
        side = [(k, l) for k, l in side if (k in abre if l == 'antes' else k in abre or k == len(ls))]
        if len(side) == 1:
            k, l = side[0]
            start_p = sorted(x for x in abre if (x >= k if l == 'antes' else x < k))
            gap = None
            if l == 'antes' and len(start_p) >= 1:
                gap = (start_p[0], start_p[words] if len(start_p) > words else len(ls))
            elif l == 'despues' and len(start_p) >= words:
                gap = (start_p[-words], k)
            # what the copy carries in the gap has to resemble what Cone says: if not, the
            # context was found but the gap is not reliable (measured against the neighbouring page)
            if gap and _similarity(ls[gap[0]:gap[1]], forms_) >= 70:
                sites.append((*gap, 'contexto de un lado, la copia trae otra cosa'))
    if not sites:
        for form in forms_:
            for m in re.finditer(re.escape(form), ls):
                if en_palabra(m.start(), form):
                    sites.append((m.start(), m.end(), 'forma en la línea'))
    if not sites and f.get('tipo') == 'frase':
        for form in forms_:
            stem = _stem(form) if not parciales.get(form) else None
            if not stem:
                continue
            # after the stem, an ending of that stem (`onaha` → `onāhā`, `onahena`), not a
            # derivative (`āghatana` is not `āghatanikā`): it starts with the stem's vowel or its long one,
            # `e`, `o` (or `y`, `v` in stems in -i, -u), and does not exceed five letters
            inicio = {'a': 'aāeo', 'ā': 'aāeo', 'i': 'iīye', 'ī': 'iīye', 'u': 'uūvo', 'ū': 'uūvo'}[form[-1]]
            for m in re.finditer(re.escape(stem), ls):
                if m.start() in abre:
                    end = min([x for x in abre if x > m.start()] + [len(ls)])
                    rest = ls[m.end():end]
                    if rest and rest[0] in inicio and len(rest) <= 5:
                        sites.append((m.start(), end, 'tema de la forma en la línea'))
    if not sites:
        # nothing equal: the word of the cited line (only that one) most similar to one of Cone's
        # forms, if it is very similar (85 of 100) and the form is not short; it is said as «similar»
        r0, r1 = rs[n - 1] if 1 <= n <= len(rs) else (0, 0)
        candidate = []
        for k in sorted(abre):
            if not (r0 <= position[k] < r1):
                continue
            end = min([x for x in abre if x > k] + [len(ls)])
            for w in range(words):
                sig = sorted(x for x in abre if x > k)
                end = sig[w] if len(sig) > w else len(ls)
                p = _similarity(ls[k:end], [x for x in forms_ if len(x) >= 6 and not parciales.get(x)])
                if p >= 85:
                    candidate.append((p, k, end))
        if candidate:
            candidate.sort(reverse=True)
            if len(candidate) == 1 or candidate[1][0] < candidate[0][0]:
                sites.append((candidate[0][1], candidate[0][2], 'parecida en la línea citada'))
    sites.sort(key=lambda x: (x[0], -x[1]))
    unique = []
    for x in sites:
        if unique and x[0] >= unique[-1][0] and x[1] <= unique[-1][1]:
            continue
        unique.append(x)
    if not unique:
        return {**result, 'estado': 'no ubicada',
                'motivo': 'ni el contexto que cita Cone ni la forma errónea o la buena están en la '
                          f'línea {n_cone} ni en las {margin} de cada lado'}
    if len(unique) > 1:
        marks = [list(_words(text, position[s0], position[s1 - 1] + 1)) for s0, s1, _ in unique if s1 > s0]
        return {**result, 'estado': 'ambigua', 'metodo': unique[0][2], 'sitios': marks,
                'motivo': f'{len(unique)} sitios posibles en la línea {n_cone} y sus vecinas'}
    s0, s1, method = unique[0]
    if s1 <= s0:
        x = position[s0] if s0 < len(position) else b
        return {**result, 'estado': 'ubicada', 'metodo': method, 'ini': x, 'fin': x,
                'linea': counted(x), 'copia': '', 'lee': 'otra'}
    x0, x1 = position[s0], position[s1 - 1] + 1
    w0, w1 = _words(text, x0, x1)
    copy = ls[s0:s1]
    end_w = min([x for x in abre if x >= s1] + [len(ls)])
    start_w = max([x for x in abre if x <= s0] + [0])
    copy_w = ls[start_w:end_w]
    def es(forma: str, p: str | None) -> int:
        """How much of the form the copy carries: whole (a thousand), or its declined stem (its length), or nothing."""
        if _matches(copy_w if p else copy, forma, p):
            return 1000
        # the dictionary form of a phrase («āghatana»), declined in the copy («āghātanā»)
        stem = _stem(forma) if f.get('tipo') == 'frase' and not p else None
        if not stem or not copy_w.startswith(stem):
            return 0
        rest = copy_w[len(stem):]
        inicio = {'a': 'aāeo', 'ā': 'aāeo', 'i': 'iīye', 'ī': 'iīye', 'u': 'uūvo', 'ū': 'uūvo'}[forma[-1]]
        return len(stem) if rest and rest[0] in inicio and len(rest) <= 5 else 0
    pe = max([es(e, p) for e, p in errs] or [0])
    pb = max([es(e, p) for e, p in good_keys] or [0])
    # if both fit, the one fitting more (`khattiyī` against `khattī` in «khattiyiṃ»)
    read = 'erronea' if pe and pe >= pb else 'buena' if pb else 'otra'
    de = sorted({e for x, eds in other if x in (copy, copy_w) for e in eds}) if read == 'otra' else []
    return {**result, 'estado': 'ubicada', 'metodo': method, 'ini': w0, 'fin': w1, 'lee_de': de,
            'letras_ini': x0, 'letras_fin': x1, 'linea': counted(x0),
            'copia': text[x0:x1], 'lee': read}


def _same_list(out: list, path: str) -> None:
    """Which notes deal with the PTS text is not changed by a rereading: those already known stay
    inside or outside the list as they were (Jorge, 2026-11-10: the answers are not touched)."""
    try:
        with open(path, encoding='utf-8') as fh:
            previas = {f['id']: f.get('de_ee', True) for f in json.load(fh)['notas']}
    except FileNotFoundError:
        return
    for f in out:
        if f['id'] not in previas:
            continue
        if previas[f['id']]:
            f.pop('de_ee', None)
        else:
            f['de_ee'] = False


def escribe(path: str, texts: list | None = None) -> dict:
    out = notes(texts)
    _same_list(out, path)
    d = {'fuente': 'A Dictionary of Pāli (Margaret Cone): notas «wr» que citan D, M, S, A y Ja; '
                   'leídas por foureditions.alignment.dop_notas',
         'total': len(out), 'leidas': sum(f['leida'] for f in out), 'notas': out}
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(d, fh, ensure_ascii=False, indent=1)
        fh.write('\n')
    return d


if __name__ == '__main__':
    import sys
    from foureditions.config.runtime import project_path
    r = escribe(sys.argv[1] if len(sys.argv) > 1 else
                str(project_path('data', 'derived', 'dop-notas-4-nikayas.json')))
    print(r['total'], 'notas;', r['leidas'], 'leídas')
