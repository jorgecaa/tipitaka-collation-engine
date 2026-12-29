#!/usr/bin/env python3
# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""notas_xml — reading what the collated XML say and the page each note cites.

Deterministic functions of the chain that produces `tipitaka-collated/`: `verifica.py`
uses them to decide which note is demonstrated. They read and decide nothing; there is no chance,
nor network, nor language model.

They lived in `revision_ia.py`, next to the review by reading of the session's AI
(a random sample judged by reading). They were separated on 2026-10-15 (Jorge:
"this must be deterministic from end to end… purge completely any passage through
AI from the data"): the chain no longer depends on that file. `revision_ia.py` was
set aside in `.trash/` on 2026-10-22 (Jorge: "the AI review was eliminated").

- `population()`: every claim of the XML, one per note and witness cited.
- `written_lemmas(raw)`: the lemma of each note, read from its `<seg>`.
- `page(par)`: the witness page the note cites, from our copy.
"""
from __future__ import annotations
# Runs compiled by Cython when its compiled copy is sealed to this very source
# (`PLAN-cython-colacion.md`, phase 7; `accelerators/pure.py`).
from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.apparatus.xml_notes')
from foureditions.config.runtime import workspace_root, project_path, output_path, module_file, resource_path

import functools
import json
import os
import re

from foureditions.alignment import elementary

ROOT = workspace_root()
XML = output_path('tipitaka-collated')
NEIGHBORING = 70                 # words of the previous page and of the next

_NIKAYA = {'s01': 'DN', 's02': 'MN', 's03': 'SN', 's04': 'AN', 's05': 'Snp',
           's0501': 'Khp', 's0502': 'Dhp', 's0503': 'Ud', 's0504': 'Iti', 's0506': 'Vv', 's0507': 'Pv', 's0508': 'Thag', 's0509': 'Thig', 's0510': 'Tha-ap', 's0511': 'Bv', 's0512': 'Cp', 's0513': 'Ja', 's0514': 'Ja',
           's0515': 'Nidd I', 's0516': 'Nidd II', 's0517': 'Ps', 's0519': 'Nett', 's0520': 'Peṭ', 's0518': 'Mil',
           'vin': 'Vin',   # the Vinaya (2026-11-01): `vin01m`, `vin02m1`…`m4`
           # the Abhidhamma, 2026-11-01: by whole file (`abh03m1` is not `abh03m10`)
           'abh01m': 'Dhs', 'abh02m': 'Vibh', 'abh03m1': 'Dhātuk', 'abh03m2': 'Pp', 'abh03m3': 'Kv',
           'abh03m4': 'Yam', 'abh03m5': 'Yam', 'abh03m6': 'Yam', 'abh03m7': 'Paṭṭh', 'abh03m8': 'Paṭṭh',
           'abh03m9': 'Paṭṭh', 'abh03m10': 'Paṭṭh', 'abh03m11': 'Paṭṭh',
           }


def _key(name: str) -> str:
    """The `_NIKAYA` prefix corresponding to a file."""
    base = name.split('.')[0]
    if base in _NIKAYA:
        return base
    return name[:5] if name[:5] in _NIKAYA else name[:3]


def _group(nikaya: str) -> str:
    """The BJT page group (`kn-thag`, `kn-thig`, `kn-snp`)."""
    return {'Snp': 'kn-snp', 'Khp': 'kn-khp', 'Dhp': 'kn-dhp', 'Ud': 'kn-ud', 'Iti': 'kn-iti', 'Vv': 'kn-vv', 'Pv': 'kn-pv', 'Bv': 'kn-bv', 'Cp': 'kn-cp', 'Ja': 'kn-jat', 'Nidd I': 'kn-mn', 'Nidd II': 'kn-nc', 'Tha-ap': 'kn-ap', 'Ps': 'kn-ps', 'Nett': 'kn-nett', 'Peṭ': 'kn-petk', 'Thag': 'kn-thag', 'Thig': 'kn-thig', 'Vin': 'vp', 'Dhs': 'ap-dhs', 'Vibh': 'ap-vbh', 'Dhātuk': 'ap-dhk', 'Pp': 'ap-pug', 'Kv': 'ap-kvu', 'Yam': 'ap-yam', 'Paṭṭh': 'ap-pat'}.get(
        nikaya, nikaya.lower())
_SIGLUM = {'Bᵉ': 'Be', 'Cᵉ': 'Ce', 'Eᵉ': 'Ee', 'Sᵉ': 'Se', 'Ms': 'Ms',
          'Mᵉ': 'Ms', 'Kᵉ': 'Ke'}   # the Mahāsaṅgīti: `Mᵉ` in the XML text, `Ms` in its attributes
#: the sigla of whoever signs in the VRI's apparatus (`colacionada.VRI_SIGLA`): they are
#: what that apparatus declares, and they are checked against it (`Be`, `v.l.`)
#: `Kᵉ` is the collated Cambodian edition (PLAN-khmer-fase3.md, phase 4): the
#: VRI's `kaṃ.` reports are set apart (`collated.APART_VRI_SIGLA`, DECIDE 1)
_VRI_SIGLUM = ('C¹', 'B¹', 'B²')
_ATTRIBUTE = re.compile(r'([\w-]+)=(?:"([^"]*)"|\'([^\']*)\')')
_SIGLA_FIRST = re.compile(r'((?:(?:[BCES]ᵉ|Kᵉ|Mᵉ|Ms|[BC][¹²])(?: ᵛ·ˡ·)?\s+)+)')
_SIGLUM_IN = re.compile(r'([BCES]ᵉ|Kᵉ|Mᵉ|Ms|[BC][¹²])( ᵛ·ˡ·)?')
_INSERTS_PE = re.compile(r'\binserts? pe\b')
_IN_FULL = re.compile(r'\bin full\b')
_OMITS = re.compile(r'\b(?:omits?|absent)\b')
_INSERTS = re.compile(r'\binserts? ')
_UNCITED = re.compile(r' ?‖')
_RDG = re.compile(r'<rdg ([^>]*)/>')
_ANY_NOTE = re.compile(r'<note[^>]*>.*?</note>', re.S)
_ANY_TAG = re.compile(r'<[^>]+>')
_NOTE = re.compile(r'<note type="collation(-unit)?"([^>]*)>([^<]*)(?:<app\b.*?</app>)?</note>',
                   re.S)
_SEGMENT = re.compile(r'<seg type="collation" n="(\d+)">|<seg [^>]*>|</seg>'
                  r'|<note type="collation" n="(\d+)"')


_SUB = re.compile(r'<seg type="collation-sub" n="(\d+)" wit="([^"]*)">|<seg [^>]*>|</seg>')


def subsegments(raw: str) -> dict:
    """`{note number: [(site where it ends, witnesses, words)]}` of each unit
    walked, in order: the notes that go inside another (Jorge, 2026-10-16;
    `colacionada.NEST`), with their words marked `<seg type="collation-sub">`.
    The key is `(site of the outer note, n)`: the number repeats from unit to
    unit, so it is tied to the note carrying it, the next with that number."""
    from foureditions.alignment import collate as co
    from foureditions.alignment import pali_norm as pn
    stack, por_n = [], {}
    for m in _SUB.finditer(raw):
        s = m.group(0)
        if s == '</seg>':
            if stack:
                n, wit, a = stack.pop()
                if n is not None:
                    inside = _ANY_NOTE.sub(' ', raw[a:m.start()])
                    ws = co._for_collation(pn.normalize(_ANY_TAG.sub('', inside),
                                                       'vri')).split()
                    por_n.setdefault(n, []).append((m.start(), wit.split(), ws))
        elif m.group(1):
            stack.append((m.group(1), m.group(2), m.end()))
        else:
            stack.append((None, '', m.end()))
    out = {}
    for m in re.finditer(r'<note type="collation" n="(\d+)"', raw):
        lst = por_n.get(m.group(1)) or []
        class_rows = [x for x in lst if x[0] < m.start()]
        if class_rows:
            out[m.start()] = class_rows
            por_n[m.group(1)] = [x for x in lst if x[0] >= m.start()]
    return out


def written_lemmas(raw: str) -> dict:
    """`{site of the note in the file: the lemma as the note wrote it}`.

    Since 2026-10-15 the lemma is marked in the text (`<seg type="collation"
    n="N">…</seg>`, `colacionada.MARKED_LEMMA`) and the note no longer repeats it. Whoever
    reads the lemma from the note's text recovers it here, in the former shape
    (`pathaviṃ pathavito] `; of three words or more, `first … last] `; of
    one, nothing). The file's positions are not touched."""
    abiertas, pendientes, out = [], {}, {}
    for m in _SEGMENT.finditer(raw):
        s = m.group(0)
        if s.startswith('<seg'):
            # also the subsegments (`collation-sub`, a note inside another):
            # their closing is not that of the outer lemma, and without stacking them it swallowed it
            abiertas.append((m.group(1), m.end()))
        elif s == '</seg>':
            if abiertas:
                n, a = abiertas.pop()
                if n is not None:
                    pendientes[n] = raw[a:m.start()]
        else:
            inside = pendientes.pop(m.group(2), None)
            if inside is None:
                continue
            inside = _ANY_NOTE.sub(' ', inside)
            # in the collation's form, as the note wrote it: the VRI puts the
            # quotation with quotes inside (`byākareyya’’nti`) and without normalising
            # two words came out where the lemma has one
            from foureditions.alignment import collate as co
            from foureditions.alignment import pali_norm as pn
            ws = co._for_collation(pn.normalize(_ANY_TAG.sub('', inside), 'vri')).split()
            if len(ws) >= 2:
                out[m.start()] = (' '.join(ws) if len(ws) == 2 else f'{ws[0]} … {ws[-1]}') + '] '
    return out


# ─────────────────────────────────────────────── the pairs in the XML
def _attributes(s: str) -> dict:
    # single quotes too: `raw` is written with them when the edition's token
    # carries a `"` (`raw='vassānī" ti iti'`)
    return {k: a if a or not b else b
            for k, a, b in _ATTRIBUTE.findall(s)}


def _clauses(text: str) -> list:
    """The clauses of a note: `(edition, does its apparatus declare it?, clause)`,
    one per siglum. `kammāsadhammaṃ nāma] Cᵉ kammāssadammaṃ; Eᵉ …` → two."""
    return [x[:3] for x in clauses_with_siglum(text)]


def clauses_with_siglum(text: str) -> list:
    """Like `_clauses`, with the siglum as written at the end: those of the
    VRI's apparatus (`C¹`, `B¹`, `B²`) are `('Be', True, …, 'C¹')`."""
    body = text.split('] ', 1)[-1]
    out = []
    for cl in body.split('; '):
        # the sigla go before the reading, each `v.l.` after its own
        m = _SIGLA_FIRST.match(cl + ' ')
        if not m:
            continue                # rest of a reading that carried `; `
        for s in _SIGLUM_IN.finditer(m.group(1)):
            g = s.group(1)
            if g in _VRI_SIGLUM:
                out.append(('Be', True, cl, g))
            else:
                out.append((_SIGLUM[g], bool(s.group(2)), cl, g + (s.group(2) or '')))
    return out


def _kind(clause: str, vl: bool) -> str:
    if vl:
        return 'declarada por un aparato (v.l.)'
    if 'inserts …pe…' in clause or 'insert …pe…' in clause \
            or 'insert' in clause and _INSERTS_PE.search(clause):
        return 'inserts …pe…'
    if 'in full' in clause and _IN_FULL.search(clause):
        return 'in full'
    if ('omit' in clause or 'absent' in clause) and _OMITS.search(clause):
        return 'omisión'
    if 'insert' in clause and _INSERTS.search(clause):
        return 'adición (inserts X)'
    return 'lectura'


def archivos() -> list:
    """The collation's XML, in order: the file names (`s0101m.mul.xml`)."""
    return [n for n in sorted(os.listdir(XML)) if re.fullmatch(
        r'(s0[1-4]|s05(?:01|02|03|04|05|06|07|08|09|10|11|12|13|14|15|16|17|18|19|20)|vin0[12]|abh0[123]).*\.mul\.xml', n)]


def population() -> list:
    """All the claims of the XML: one per note and witness cited."""
    out = []
    for name in archivos():
        with open(os.path.join(XML, name), encoding='utf-16') as fh:
            out += population_of(name, fh.read())
    return out


def population_of(name: str, raw: str) -> list:
    """The claims of one XML (`nombre`, with its text `raw`): they depend only on it."""
    out = []
    unit = None
    lemmas = written_lemmas(raw)
    subs_de = subsegments(raw)
    for m in _NOTE.finditer(raw):
        attribute = _attributes(m.group(2))
        if m.group(1):
            # the notes belong to the last COLLATED unit: a quarantined one
            # may have its unit note at the same point and carries no
            # entries
            if attribute.get('status') == 'collated':
                unit = elementary.unescape(attribute.get('unit', ''))
            continue
        # what follows `‖` is what `unknown` shows of the readings it does not cite: not a claim
        text = lemmas.get(m.start(), '') + elementary.unescape(_UNCITED.split(m.group(3), 1)[0])
        # the WHOLE reading of each `<rdg>`: the note's text carries the
        # elided one for the viewer, and the check compares the whole one. The `<rdg>`
        # keeps it with the attribute's siglum (`Ce`, `Ee-vl`), not the text's
        # (`Cᵉ`): until 2026-10-30 only the `Ms`'s was found, and the abbreviated
        # readings of the others were verified abbreviated (`Cᵉ vir-`; in the
        # Khuddaka, 80 of 14,760 VERDAD; with the whole one, 13,909, and the negative
        # controls nearly the same, `PLAN-kn-alineacion.md` phase 3). By that siglum only
        # in readings: in an addition the `<rdg>` carries the word before plus what is
        # added (`maṃ bhante` for `inserts bhante`).
        completas, direcciones, pasajes = {}, {}, {}
        for r_ in _RDG.finditer(m.group(0)):
            a_ = _attributes(r_.group(1))
            if a_.get('unreliable') == 'true' or 'set-aside' in a_:
                continue        # set aside (`unknown`): not a reading the note cites
            if a_.get('reading') is not None:
                completas.setdefault(elementary.unescape(a_.get('wit') or ''),
                                     elementary.unescape(a_.get('compared') or a_['reading']))
            # the reading's word address and raw form (phase D of
            # PLAN-direccion-por-palabra.md): carried, never used to decide
            if a_.get('at'):
                direcciones.setdefault(elementary.unescape(a_.get('wit') or ''), {
                    k: elementary.unescape(a_[k]) for k in ('at', 'at-check', 'raw') if k in a_})
            if a_.get('full'):          # a passage written out: what `verify.passage_routes` asks
                pasajes[elementary.unescape(a_.get('wit') or '')] = {
                    k: elementary.unescape(a_.get('compared') or a_[k] if k == 'reading' else a_[k])
                    for k in ('reading', 'full', 'full-words', 'full-from', 'full-to')
                    if k in a_}
        # the `°…°` clauses speak of a subsegment: they are matched in order with
        # those of the note, each with the witnesses its `wit` says
        subs, si, used = subs_de.get(m.start(), []), 0, set()
        for ed, vl, clause, siglum_ in clauses_with_siglum(text):
            inside = None
            if '°' in clause:
                while si < len(subs) and (ed not in subs[si][1] or ed in used):
                    si, used = si + 1, set()
                # without a subsegment matching it, it stays as a clause of the
                # note: it will not be demonstrated, and the filter removes it
                if si < len(subs):
                    used.add(ed)
                    end_, _, ws = subs[si]
                    inside = {'i': si, 'fin': end_, 'palabras': ws}
            out.append({'archivo': name[:-len('.mul.xml')], 'sigla': siglum_,
                        'nikaya': _NIKAYA[_key(name)], 'unidad': unit,
                        'nota': int(attribute.get('n', 0)), 'texto': text,
                        'q': attribute.get('q', ''),
                        'edicion': ed, 'aparato': vl, 'clausula': clause,
                        'clase': _kind(clause, vl),
                        'lectura': completas.get(siglum_.split(' ᵛ·ˡ·')[0])
                                   or completas.get(siglum_)
                                   or (completas.get(ed + ('-vl' if vl else ''))
                                       if _kind(clause, vl) == 'lectura' else None),
                        # without the pages `collated.SIX_REFERENCES` adds (`ref-from`): the
                        # verification reads the pages it read before
                        'referencias': {k: attribute[k] for k in ('Be', 'Ce', 'Ee', 'Se', 'Ms', 'Ke')
                                        if k in attribute and k not in added_refs(attribute)},
                        'direccion': (direcciones.get(siglum_.split(' ᵛ·ˡ·')[0])
                                      or direcciones.get(siglum_)
                                      or direcciones.get(ed + ('-vl' if vl else '')) or {}),
                        '_ini': m.start(), '_fin': m.end()})
            if out[-1]['clase'] == 'in full' and pasajes.get(ed):
                out[-1]['pasaje'] = pasajes[ed]
            if inside:
                # the claim belongs to the subsegment: its lemma is its words, and
                # its site (`_site`), where it ends, like that of a note after its
                # lemma; `_ini` is still that of the note, which is the one marked
                ws = inside['palabras']
                out[-1].update({
                    'dentro': inside['i'], '_site': inside['fin'],
                    'texto': ((' '.join(ws) if len(ws) == 2 else f'{ws[0]} … {ws[-1]}')
                              + '] ' if len(ws) >= 2 else '') + clause})
    return out


def added_refs(attribute: dict) -> set:
    """The editions whose page `collated.SIX_REFERENCES` added to a note (`ref-from`)."""
    return {x.split(':', 1)[0] for x in (attribute.get('ref-from') or '').split()}


# ─────────────────────────────────────────────── the witness's page
def _trim(text: str, tail: bool) -> str:
    w = (text or '').split()
    return ' '.join(w[-NEIGHBORING:] if tail else w[:NEIGHBORING])


def _unit(uid: str) -> dict:
    return _unit_table().get(uid) or {}


@functools.lru_cache(maxsize=1)
def _unit_table() -> dict:
    from foureditions.config import unit_table
    return {u['id']: u for u in unit_table.load(project_path('foureditions.json'))}


def bjt_page(nikaya: str, ref: str, file: str = None) -> dict:
    """`1.136` → page 136 of volume 1 of the BJT of that nikāya, with the end
    of the previous leaf and the start of the next (leaves go two by
    two) and what its apparatus notes on it. With `file` (`ap-pat-2`), that
    file's page: one volume can hold several files, each with its own pages."""
    from foureditions.sources import bjt as bjt
    from foureditions.apparatus import collated
    vol, pag = (int(x) for x in ref.split('.'))
    vols = collated.bjt_volumes()
    group = _group(nikaya)
    files = [file] if file else [a for a, v in vols.items()
                                 if collated.bjt_group(a) == group and v == vol]

    def sheet(n):
        for a in files:
            p = bjt.page(a, n)
            if p:
                return a, p
        return None, None
    a, p = sheet(pag)
    if not p:
        return {'cita': f'BJT {nikaya} {vol}, p. {pag}', 'falta': True}
    _, ant = sheet(pag - 2)
    _, sig = sheet(pag + 2)
    return {'cita': f'BJT {nikaya} {vol}, p. {pag} ({a}:{pag})',
            'anterior': _trim(bjt.clean(ant.text), True) if ant else '',
            'texto': bjt.clean(p.text),
            'siguiente': _trim(bjt.clean(sig.text), False) if sig else '',
            'aparato': [str(n) for n in p.apparatus]}


_JA_VERSES: dict = {}


def ja_verses(libro: int, pag: int) -> str:
    """The PTS verses of the Jātaka starting on that page, without Fausbøll's
    commentary or GRETIL's verse labels: what is collated (`emparejar_ja.pts_pieces`,
    Jorge, 2026-10-29: "the commentary does not belong to the tipitaka"), cleaned and normalised the same way.

    The whole page carried the commentary, and against it what the collation read in
    the verses was not demonstrated (`PLAN-kn-alineacion.md`, phase 2, 2026-10-30): of 2,703 claims of the PTS
    of the Jātaka, 1,301 VERDAD with the whole page and 2,226 with the verses; the negative
    controls, 0 / 0 / 1 and 15 → 17 of 2,499. Checked that it only removes: in 1,745 of 1,768
    pages the verses' words are in order in the whole page, and in the other 23
    a nasal at a juncture differs or is missing from the page (Ja III 442: GRETIL's unclosed
    parenthesis swallows the stanza in `pts.text`)."""
    if not _JA_VERSES:
        from foureditions.alignment import pali_norm as pn
        from foureditions.sources import pts as pts
        from foureditions.alignment import pair_ja as ej
        for vs in ej.pts_verses().values():
            for _, t, _, vol, pg in vs:
                lib = ej.PTS_BOOK[vol]
                clean = pts.split_editorial(pts.clean(ej._NOT_VERSE.sub(' ', t)))[0]
                _JA_VERSES.setdefault((lib, pg), []).append(pn.normalize(clean, 'pts', libro=lib))
    return ' '.join(_JA_VERSES.get((libro, pag), []))


def pts_page(uid: str, ref: str) -> dict:
    """`1.56` → page 56 of the PTS volume where the unit is, in the
    already normalised text the window gives (`pts.text`), with its neighbours and its
    footnotes. The volume is taken from the unit's PTS citation. In the Jātaka,
    only its verses (`ja_verses`)."""
    from foureditions.sources import pts as pts
    from foureditions.alignment import collate as collate
    pag = int(ref.split('.')[1])
    # the book, as the collation takes it (in the Sutta Nipāta the citation is by sutta)
    lp = collate._pts_page(_unit(uid))
    if not lp:
        return {'cita': f'PTS {ref}', 'falta': True}
    book = lp[0]
    p = pts.page(book, pag)
    if not p:
        return {'cita': f'PTS {pts.book(book).abbr} {pag}', 'falta': True}

    def text(n):
        if uid.startswith('Ja '):
            return ja_verses(book, n)
        try:
            return pts.text(book, n, n) or ''
        except Exception:
            return ''
    return {'cita': f'PTS {pts.book(book).abbr} {pag}',
            'anterior': _trim(text(pag - 1), True),
            'texto': text(pag),
            'siguiente': _trim(text(pag + 1), False),
            'aparato': [p.apparatus] if p.apparatus else []}


def se_page(uid: str, ref: str) -> dict:
    """`1.103` → page 103 of the Thai volume where the unit is, with
    its neighbours and its footnotes."""
    from foureditions.sources import se as se
    file = (_unit(uid).get('se') or {}).get('file')
    pag = int(ref.split('.')[1])
    p = se.page(file, pag) if file else None
    if not p:
        return {'cita': f'tailandesa {ref}', 'falta': True}
    ant, sig = se.page(file, pag - 1), se.page(file, pag + 1)
    return {'cita': f'tailandesa, {file}, p. {pag}',
            'anterior': _trim(ant.text, True) if ant else '',
            'texto': p.text,
            'siguiente': _trim(sig.text, False) if sig else '',
            'aparato': list(p.footnotes)}


def ke_page(ref: str) -> dict:
    """`15.221` → page 221 of Cambodian volume 15 (the body `ke.page_text`
    gives, normalized as the collation reads it), with the end of the
    previous page and the start of the next. The Cambodian apparatus is
    not read (PLAN-khmer-fase3.md §8.5)."""
    from foureditions.sources import ke as ke
    from foureditions.alignment import pali_norm as pn
    vol, pag = (int(x) for x in ref.split('.'))
    t = ke.page_text(f'Kh {vol}:{pag}')
    if t is None:
        return {'cita': f'camboyana {ref}', 'falta': True}
    norm = lambda x: pn.normalize(x, 'ke', fold_case=False) if x else ''
    return {'cita': f'camboyana, vol. {vol}, p. {pag}',
            'anterior': _trim(norm(ke.page_text(f'Kh {vol}:{pag - 1}')), True),
            'texto': norm(t),
            'siguiente': _trim(norm(ke.page_text(f'Kh {vol}:{pag + 1}')), False),
            'aparato': []}


MS_SEGMENTS = 15       # Mahāsaṅgīti segments on each side of the cited one


def ms_page(ref: str) -> dict:
    """`dn2:13.3` → the Mahāsaṅgīti segments around the cited one: it is its
    «page», because it is cited by segment. With the headings, as it was collated."""
    from foureditions.sources import ms as ms
    sc = ms.file_of(ref.split(':', 1)[0])     # `dhp1:1` is in the file `dhp1-20`
    if not sc:
        return {'cita': f'Ms {ref}', 'falta': True}
    segs = ms.segments(sc, con_rotulos=True)
    i = next((k for k, (s, _) in enumerate(segs) if s == ref), None)
    if i is None:
        return {'cita': f'Ms {ref}', 'falta': True}
    a, b = max(0, i - MS_SEGMENTS), i + MS_SEGMENTS + 1
    return {'cita': f'Ms {ref}', 'anterior': '', 'siguiente': '',
            'texto': ' '.join(x for _, x in segs[a:b]), 'aparato': []}


def _with_calls(pair: dict, ref: str) -> str:
    """The witness page AS IT PRINTS IT, with the little numbers of its
    footnotes glued to the words (`nibbānāya3`, `me{1}`). It is needed for
    a sub-variant: it is not enough that the footnote exists, one has to see which
    word its call is glued to. In the first reading 23 sub-variants were taken as good
    looking only at whether the footnote was on the page."""
    try:
        if pair['edicion'] == 'Ee':
            from foureditions.sources import pts as pts
            from foureditions.alignment import collate as collate
            lp = collate._pts_page(_unit(pair['unidad']))
            p = pts.page(lp[0], int(ref.split('.')[1]), raw=True) if lp else None
            return re.sub(r'\s+', ' ', p.text) if p else ''
        if pair['edicion'] == 'Ce':
            from foureditions.sources import bjt as bjt
            from foureditions.apparatus import collated
            vol, pag = (int(v) for v in ref.split('.'))
            group = _group(pair['nikaya'])
            for a, v in collated.bjt_volumes().items():
                if collated.bjt_group(a) == group and v == vol:
                    p = bjt.page(a, pag)
                    if p:
                        return re.sub(r'\s+', ' ', p.crudo)
    except Exception:
        pass
    return ''


def page(pair: dict) -> dict:
    if pair['edicion'] == 'Be':
        # The base is the VRI: its apparatus is the notes in braces already
        # in the text above, each next to the word it annotates.
        return {'cita': 'la propia VRI: sus notas van entre llaves en el texto '
                        'de arriba', 'propia': True}
    ref = pair['referencias'].get(pair['edicion'])
    if not ref:
        return {'cita': 'la nota no trae página de esta edición', 'falta': True}
    try:
        if pair['edicion'] == 'Ce':
            t = bjt_page(pair['nikaya'], ref, pair.get('cita_ce'))
        elif pair['edicion'] == 'Ms':
            t = ms_page(ref)
        elif pair['edicion'] == 'Ke':
            t = ke_page(ref)
        elif pair['edicion'] == 'Ee':
            t = pts_page(pair['unidad'], ref)
        else:
            t = se_page(pair['unidad'], ref)
        if pair['aparato'] and not t.get('falta'):
            t['con_llamadas'] = _with_calls(pair, ref)
        return t
    except Exception as e:                  # it is said, not kept silent
        return {'cita': f'{pair["edicion"]} {ref}', 'falta': True,
                'error': f'{type(e).__name__}: {e}'}


def _run_as_main():
    raise SystemExit('este módulo no se ejecuta solo')
