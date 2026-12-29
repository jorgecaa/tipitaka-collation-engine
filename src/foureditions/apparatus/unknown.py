# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""unknown — of every edition the unit collates, what a note does not say of it, and why.

    python -m foureditions.apparatus.unknown            # counts only
    python -m foureditions.apparatus.unknown --mark     # `collated --all` runs this at the end
    python -m foureditions.apparatus.unknown --strip    # restores XML without the attribute
"""
from __future__ import annotations
# Runs compiled by Cython when its compiled copy is sealed to this very source
# (`PLAN-cython-colacion.md`, phase 8; `accelerators/pure.py`; Jorge, 2026-12-10: «compila
# unknow si es posible»).
from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.apparatus.unknown')

import collections
import functools
import html
import json
import os
from pathlib import Path
import re
import sys

ATTRIBUTE = 'unknown'
# «absent» says one thing only, the reading is not there (Jorge, 2026-12-12: «Se fusionan los dos.
# absent solo debe decir una cosa "la lectura no está". period.»): an omission set aside and an
# edition without the unit alike; «omits» is no longer said.
CAUSES = ('unreached', 'abbreviates', 'abbreviated-passage', 'absent-checked', 'absent', 'absent-refuted', 'variant', 'spelling', 'vowel',
          'base', 'infull', 'heading', 'absent-heading', 'no-heading', 'no-title-printed', 'unavailable')
ORDER = ('Ce', 'Ee', 'Ke', 'Se', 'Ms')
LIKE = 'like-'
CALLAN = {'fuera': 'unreached', 'abreviado': 'abbreviated-passage', 'abbr.': 'abbreviates', 'om.': 'absent', 'igual': 'base',
          'otro': 'spelling'}
SPELLING = ('grafía', 'unión o división', 'sandhi de elisión', 'diferencia de forma')
#: a long or short vowel (or a retroflex) not attested in the witness's edition: not a reading set
#: aside but a form, as spelling is (Jorge, 2026-12-08: «salen de exclusión y ahora entran en la
#: tarjeta. No crean variante»); before, the card said `variant` («reads otherwise»)
VOWEL = ('variante de vocal',)
#: the causes whose witness's own form goes in `READING_ATTRIBUTE` (Jorge, 2026-12-08, «B»: the
#: edition stays out of the note's readings; the card shows the form it prints, for
#: «visualmente abyākatā no es lo mismo que avyākatā»)
FORM_CAUSES = ('spelling', 'vowel', 'heading')
_NOT_LETTER = re.compile(r'[\W\d_]+')
_ATTRIBUTE = re.compile(r' unknown(?:-reading)?="[^"]*"')
#: the text a witness reads where the card says `variant` because its page was read
#: (`SILENCE_VERDICTS`, Jorge 2026-12-08: «atributo nuevo»): `Ke:ahitāya dukkhāyāti|Ce:bahukāro`;
#: and the form it prints where the card says `spelling`, `vowel` or `heading` (`FORM_CAUSES`)
READING_ATTRIBUTE = 'unknown-reading'
#: after `concord-freq` when there is one: `frequency.mark_concord` puts it right after `concord`,
#: so the card behind it keeps both steps from moving each other on every run (2026-12-10)
_AFTER = (re.compile(r' concord-freq="[^"]*"'), re.compile(r' concord="[^"]*"'), re.compile(r' agree2="[^"]*"'))
_RDG = re.compile(r'<rdg ([^>]*)/>')
#: **Unreliable readings in the note** (Jorge, 2026-12-09: «deberían llegar al xml, pero marcarlas
#: como unreliable»; «1», «si»): where the card would say an edition reads otherwise or omits, and
#: the collation set that aside, the note carries it as a reading of its own, marked
#: `unreliable="true"`, and the card says nothing more of that edition. The text is the one the
#: record kept (set aside, kept without a reading, or read on the page); without a text, what the
#: record says the edition does there (abbreviates, omits); with neither, the card stays. Only
#: these editions: Eᵉ since that day, and Cᵉ since the same day (Jorge: «lo que muestre Ee, debe
#: mostrar Ce»; «es copiar lógica y procedimiento según sea posible»), by the same procedure.
#: Each cites its page as it does in its cited readings: Eᵉ takes the page of the note's P mark
#: (`page_of_unreliable`); Cᵉ has no mark by note, and takes the word address the collation
#: checked for its reading on its page (`address_of`), or none. Not measured is Eᵉ alone in the
#: books `ee_validators.out_of_scope` names: there its card stays, and Cᵉ goes on.
#: Sᵉ and Kᵉ since 2026-12-10 (Jorge: «es importante marcar como unreliable cuando sea necesario,
#: porque la webapp debe recibir información homogenea entre ediciones»), as Cᵉ: each takes the
#: word address the collation checked for its reading (`address_of`). Unlike Eᵉ and Cᵉ, no page
#: check has read them afterwards. Measured in memory over the XML of that day: 5,281 of Sᵉ
#: (3,042 readings, 2,239 silences; 2,303 with an address) and 5,052 of Kᵉ (2,924, 2,128; 2,106).
#: **Every set-aside reading, of every edition** (Jorge, 2026-12-11: «es por transparencia, todas
#: deben ir, todas llevan su referencia para encontrar su scan»): Mᵉ too, and Eᵉ also in the books
#: where it is not measured (`ee_validators.out_of_scope`); and not only `variant` and `omits`:
#: an abbreviation (`abbreviates`), a text written in full (`infull`, with `full="true"`), and the
#: omissions the card names otherwise (`omits-refuted`, `omits-checked`, `omits-heading`) go in as
#: unreliable readings too. The spelling forms (`FORM_CAUSES`) keep going in `unknown-reading`.
#: `False` (`ALL_SET_ASIDE`): as before.
ALL_SET_ASIDE = True
UNRELIABLE = ('Ee', 'Ce', 'Se', 'Ke', 'Ms') if ALL_SET_ASIDE else ('Ee', 'Ce', 'Se', 'Ke')
#: the editions whose unreliable reading cites the word address the collation checked
ADDRESSED = ('Ce', 'Se', 'Ke', 'Ms')
VISIBLE_ALL = True
CRITERION_MARK = False
UNRELIABLE_RDG = re.compile(r'<rdg [^>]*\b(?:unreliable="true"|set-aside="[^"]*")[^>]*/>')
#: **Set aside by criterion is not unreliable** (Jorge, 2026-12-11: «las que son correctas y han
#: pasado los filtros, pero que solo han sido dejadas de lado por criterio, no pueden ser
#: consideradas unreliable»). A reading the project leaves out of the apparatus by one of its rules
#: (the reason's start, as `collated` writes it), with a score at the threshold or none, goes into
#: the note as `<rdg … set-aside="KIND"/>`, without `unreliable`; one the score or the verification
#: set aside, or under the threshold, as `unreliable="true"`. The spelling forms (`FORM_CAUSES`) go
#: in the same way, as a reading with its address.
CRITERION = (('grafía', 'spelling'), ('variante de vocal', 'spelling'),
             ('diferencia de forma', 'spelling'), ('unión o división', 'division'),
             ('sandhi de elisión', 'division'), ('título o colofón', 'heading'),
             ('abreviación del testigo', 'abbreviation'), ('diferencia estructural', 'structure'),
             ('forma errónea', 'dop-error'))
_CRITERION_OF_CAUSE = {'spelling': 'spelling', 'vowel': 'spelling', 'heading': 'heading',
                       'absent-heading': 'heading', 'abbreviates': 'abbreviation'}


def criterion_of(entry: dict, e: str, cause: str) -> str:
    """The rule a set-aside reading of `e` was left out by (`CRITERION`), or '' if the score or the
    verification set it aside."""
    from foureditions.apparatus.collated import THRESHOLD
    q = (entry.get('puntajes') or {}).get(e)
    if q is not None and q < THRESHOLD:
        return ''
    why = ((entry.get('apartan') or {}).get(e) or {}).get('por') or ''
    for start, kind in CRITERION:
        if why.startswith(start):
            return kind
    return '' if why else _CRITERION_OF_CAUSE.get(cause, '')
_SILENCE_OF = {'om.': 'absent', 'abbr.': 'abbreviates', 'silencio': 'absent'}
_APP = re.compile(r'<app ([^>]*)>')


def _safe_child(base_dir: str, name: str) -> Path:
    base = Path(base_dir).resolve()
    target = (base / name).resolve()
    if not target.is_relative_to(base):
        raise ValueError(f'path escapes directory {base}: {target}')
    return target


def _safe_parse_xml(raw: str) -> None:
    try:
        from defusedxml import ElementTree as SafeET
        SafeET.fromstring(raw.encode('utf-16'))
        return
    except ImportError:
        pass
    from xml.parsers import expat

    def _forbid(*_args):
        raise ValueError('unexpected DTD/ENTITY declaration in XML')

    parser = expat.ParserCreate()
    parser.StartDoctypeDeclHandler = _forbid
    parser.EntityDeclHandler = _forbid
    parser.UnparsedEntityDeclHandler = _forbid
    parser.Parse(raw.encode('utf-16'), True)


# ─────────────────────────────────────────────── one note
#: the start of `collated.PRESENT` (2026-12-13)
FALSE_ABSENCE = 'la edición trae las palabras en su sitio'


def cause_of(why: str, clase: str) -> str:
    w = why or ''
    if w.startswith(FALSE_ABSENCE):
        return 'base'                   # the silence was false: the edition reads the lemma
    if w.startswith('título o colofón'):
        from foureditions.apparatus.collated import LAYOUT_REASONS, NO_TITLE_PRINTED
        end = w.rsplit(': ', 1)[-1]
        if TITLES_BY_LAYOUT and end == NO_TITLE_PRINTED:
            # D1, Jorge 2026-12-12: «no recibe omits» where the edition prints no sutta title
            return 'no-title-printed'
        if TITLES_BY_LAYOUT and end in LAYOUT_REASONS:
            # what the edition has there is not its title, nor its colophon (`title_claim`)
            return 'no-heading'
        # the edition has no title there: «omite el título» (Jorge, 2026-12-08)
        return 'absent-heading' if clase in ('silencio', 'omisión') else 'heading'
    if w.startswith(SPELLING):
        return 'spelling'
    if w.startswith(VOWEL):
        return 'vowel'
    if w.startswith('abreviación'):
        return 'abbreviates'
    if clase in ('silencio', 'omisión'):
        return 'absent'
    if clase == 'in full' or w.startswith('no hay método'):
        return 'infull'
    return 'variant'


def letters(text: str) -> str:
    return _NOT_LETTER.sub('', (text or '').lower())


def _class_of(que: dict) -> str:
    if que.get('completa'):
        return 'in full'
    if que.get('silencio'):
        return 'abbr.' if que['silencio'] == 'abbr.' else 'silencio'
    return 'lectura'


def ordered(collated: list) -> list:
    seen = list(dict.fromkeys(s.split('-')[0] for s in collated))
    return sorted(seen, key=lambda s: ORDER.index(s) if s in ORDER else len(ORDER))


def twin_of(reading: str, cited: dict) -> str:
    ours = letters(reading)
    if not ours:
        return ''
    return next((s for s in ORDER if s in cited and letters(cited[s]) == ours), '')


#: Omissions the collation set aside and a reading of the witness's printed page confirmed
#: (Jorge, 2026-12-08: «llévalas a la tarjeta»): the note keeps its readings; the card says the
#: witness omits, checked on the page, instead of «omission set aside».
CHECKED_OMISSIONS = os.path.join('editorial', 'cotejo', 'omisiones-comprobadas.json')


def _verdict_rows(file: str, key: str) -> list:
    from foureditions.config.runtime import project_path
    path = project_path(*file.split(os.sep))
    if not os.path.exists(path):
        return []
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)[key]


def by_place(rows: list) -> dict:
    """(unit, base position, siglum) → row. **A verdict belongs to a place of the text, not to a
    note number** (2026-12-22, docs/PLAN-omisiones.md, phase 3): the numbers change with every
    regeneration, and of 2,024 verdicts the last one applied 11. A row without `posicion` could not
    be placed (`research/precision/place_verdicts.py`): it is kept in its file and not applied."""
    return {(x['nota'].rpartition('|')[0], x['posicion'], x['testigo']): x
            for x in rows if x.get('posicion') is not None}


@functools.lru_cache(maxsize=1)
def unplaced_verdicts() -> collections.Counter:
    """unit → verdicts of both files that have no place."""
    return collections.Counter(
        x['nota'].rpartition('|')[0]
        for x in _verdict_rows(CHECKED_OMISSIONS, 'omisiones') + _verdict_rows(SILENCE_VERDICTS, 'veredictos')
        if x.get('posicion') is None)


def place_of(unit: str, position) -> tuple:
    """The key of `by_place`, without the siglum, of a note with that `base-position`."""
    return unit, int(position) if position not in (None, '') else None


@functools.lru_cache(maxsize=1)
def checked_omissions() -> dict:
    """(unit, base position, siglum) → the collation lemma it was checked on."""
    return {k: x['lema'] for k, x in by_place(_verdict_rows(CHECKED_OMISSIONS, 'omisiones')).items()}


def with_checked(value: str, place: tuple, lemma: str, told: collections.Counter) -> str:
    """`Ce:omits` → `Ce:omits-checked` where that omission was checked on the page, while the note
    still stands on the lemma it was checked on (one of the two ends with the other: the XML may
    print only the lemma's last words)."""
    checked = checked_omissions()
    if not checked:
        return value
    parts = value.split()
    for i, part in enumerate(parts):
        e, _, cause = part.partition(':')
        if cause != 'absent' or (*place, e) not in checked:
            continue
        ours, theirs = letters(lemma), letters(checked[(*place, e)])
        if not ours or not theirs or not (ours.endswith(theirs) or theirs.endswith(ours)):
            told['omisión comprobada cuyo lema ya no casa con la nota'] += 1
            continue
        parts[i] = f'{e}:absent-checked'
        told['omisiones comprobadas en la página'] += 1
    return ' '.join(parts)


#: What the witness's page has where an SN set-aside omission stands (`verification/silence.py`,
#: Jorge 2026-12-08: «conectar»): the card says that instead of «omission set aside». Applied after
#: `CHECKED_OMISSIONS`, to the omissions that file left as they were; NOT_FOUND changes nothing.
#: An OTHER's text goes in `READING_ATTRIBUTE`: the classifier's only, no model in the chain
#: (Jorge 2026-12-08).
SILENCE_VERDICTS = os.path.join('editorial', 'cotejo', 'silencio-veredictos.json')
_SILENCE_CAUSE = {'OMITS': 'absent-checked', 'ABBREVIATES': 'abbreviates', 'TITLE': 'heading'}


@functools.lru_cache(maxsize=1)
def silence_verdicts() -> dict:
    """(unit, base position, siglum) → its verdict row (`lema`, `veredicto`, `lectura`)."""
    return by_place(_verdict_rows(SILENCE_VERDICTS, 'veredictos'))


def silence_cause(row: dict, lemma: str, cited: dict) -> str:
    """The card's cause for one verdict: `omits-checked`, `abbreviates`, `heading`; HAS → `base`
    (the lemma's letters) or `spelling`; OTHER → `variant`; either with its twin among the cited
    witnesses. '' for NOT_FOUND."""
    v, reading = row.get('veredicto'), row.get('lectura') or ''
    if v in _SILENCE_CAUSE:
        return _SILENCE_CAUSE[v]
    if v == 'HAS':
        cause = 'base' if not reading or letters(reading) == letters(lemma) else 'spelling'
    elif v == 'OTHER':
        cause = 'variant'
    else:
        return ''
    like = twin_of(reading, cited) if cause != 'base' else ''
    return cause + (f'-{LIKE}{like}' if like else '')


def with_silence(value: str, place: tuple, lemma: str, cited: dict, told: collections.Counter,
                 readings: dict = None) -> str:
    """`Ce:omits` → what the page has there (`silence_cause`), while the note still stands on the
    lemma the verdict was read on (one of the two ends with the other). An OTHER's text goes into
    `readings` (siglum → text)."""
    verdicts = silence_verdicts()
    if not verdicts:
        return value
    parts = value.split()
    for i, part in enumerate(parts):
        e, _, cause = part.partition(':')
        row = verdicts.get((*place, e))
        if cause != 'absent' or not row:
            continue
        ours, theirs = letters(lemma), letters(row.get('lema') or '')
        if not ours or not theirs or not (ours.endswith(theirs) or theirs.endswith(ours)):
            told['veredicto de silencio cuyo lema ya no casa con la nota'] += 1
            continue
        new = silence_cause(row, lemma, cited)
        if not new:
            told['omisiones apartadas sin sitio en la página'] += 1
            continue
        parts[i] = f'{e}:{new}'
        told[f"omisiones apartadas leídas en la página: {row['veredicto']}"] += 1
        if readings is not None and new.startswith(('variant', 'spelling')) and (row.get('lectura') or '').strip():
            readings[e] = row['lectura']
    return ' '.join(parts)


#: An omission the quality score set aside because the collation's own check of the witness found
#: the lemma there (`collated.omission_heat` «el testigo la trae», the reliability table's cell
#: `omisión|silencio|el testigo la trae`) is not published as an omission (Jorge, 2026-12-10:
#: «Este proyecto busca entregar información lo más veraz posible»; option A). Measured that day:
#: of 1,229 such omissions of Sᵉ and Kᵉ searched in their text (`measure_window_search`), 9
#: omit; of 358 in the SN of the four editions read on the page (`verification/silence.py`), 13.
#: Applied after the page verdicts (`with_checked`, `with_silence`): what the page says goes first.
REFUTED = 'absent-refuted'
_REFUTED_CELL = ('omisión', 'silencio', 'el testigo la trae')


@functools.lru_cache(maxsize=1)
def refuted_reason() -> str:
    """The start of the set-aside reason (`por`) of an omission scored in `_REFUTED_CELL`: for the
    records that do not keep the check's result (`como`), those made before 2026-12-22."""
    from foureditions.apparatus import collated as cl
    return f'puntaje {cl.puntaje(*_REFUTED_CELL):.2f},'


def with_refuted(value: str, entry: dict, set_aside: dict, told: collections.Counter) -> str:
    """`Ce:omits` → `Ce:omits-refuted` where the omission was set aside by its score and the
    collation's check found the lemma in the witness. The record says what the check found (`como`,
    2026-12-22); without it, it is read from the score of `_REFUTED_CELL` in the reason, which two
    cells of the table may share."""
    if 'absent' not in value:
        return value
    mark, parts = refuted_reason(), value.split()
    for i, part in enumerate(parts):
        e, _, cause = part.partition(':')
        if cause != 'absent':
            continue
        kept = (entry.get('apartan') or {}).get(e) or {}
        why = kept.get('por') or (set_aside.get(e) or ('',))[0] or ''
        if (why.startswith('puntaje ') and kept['como'] == _REFUTED_CELL[2]) if 'como' in kept \
                else why.startswith(mark):
            parts[i] = f'{e}:{REFUTED}'
            told['omisiones que la comprobación del cotejo contradice'] += 1
    return ' '.join(parts)


_FOLD = str.maketrans('āīūṭḍṇḷṃṁṅñ', 'aiutdnlmmnn')


def _fold(text: str) -> str:
    """Letters with what a spelling or vowel difference changes taken out: marks, `vy`/`by`, a
    double letter for a single one."""
    t = re.sub(r'[^a-z]', '', (text or '').lower().translate(_FOLD)).replace('vy', 'by')
    return re.sub(r'(.)\1', r'\1', t)


def full_form(lemma: str, form: str) -> str:
    """The whole word an edition prints where the record keeps only the part that differs
    (`sūrā-` on «surāmerayamajjapamādaṭṭhānā»: Jorge, 2026-12-08, «fuera de formato»): the part
    put in place of the lemma's letters it stands for (`X-` its start, `-X` its end, `-X-` inside).
    Of the places whose letters fold alike (`_fold`), those nearest the part letter by letter; if
    they give exactly one word other than the lemma, that word; else `form` as it is
    (`taṃpayogappaṭippassaddhattā`, `-pa-`: four places alike)."""
    f = (form or '').strip()
    core = f.strip('-')
    if not core or core == f or ' ' in f or '-' in core:
        return form
    at_start, at_end = not f.startswith('-'), not f.endswith('-')
    want, words, found = _fold(core), lemma.split(), {}
    for k, w in enumerate(words):
        for i in ([0] if at_start else range(1, len(w))):
            for j in ([len(w)] if at_end else range(i + 1, len(w))):
                if _fold(w[i:j]) == want:
                    word = ' '.join(words[:k] + [w[:i] + core + w[j:]] + words[k + 1:])
                    found[word] = min(found.get(word, 99), _distance(w[i:j], core))
    found.pop(lemma, None)
    best = [x for x, d in found.items() if d == min(found.values(), default=0)]
    return best[0] if len(best) == 1 else form


def _distance(a: str, b: str) -> int:
    """Levenshtein distance between two short strings."""
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (x != y))
    return row[-1]


def reading_value(readings: dict) -> str:
    """`READING_ATTRIBUTE`'s value: `siglum:text` in the order of `ORDER`, joined by `|` (a text's
    own `|` and blanks at its ends dropped)."""
    return '|'.join(f"{e}:{' '.join(readings[e].replace('|', ' ').split())}"
                    for e in ORDER if e in readings)


@functools.lru_cache(maxsize=1)
def _form_pairs() -> dict:
    from foureditions.apparatus import collated
    return collated._discard_pairs()


def spelling_only(lemma: str, text: str) -> bool:
    """Whether a witness's own text differs from the lemma only in spelling or word division:
    the same letters divided otherwise, `vya`/`bya`, a single consonant for a double, or a pair
    the form rule sets aside (`collated._discard_pairs`)."""
    from foureditions.rendering import tex
    lemma, text = (lemma or '').lower(), (text or '').lower()
    if not lemma or not text:
        return False
    if letters(lemma) == letters(text):
        return True
    if tex._vyabya_only(lemma, text) or tex._geminates_only(lemma, text):
        return True
    return len(lemma.split()) == 1 and len(text.split()) == 1 and f'{lemma}>{text}' in _form_pairs()


def value_of(cited: dict, concord: set, entry: dict, rows: dict, lemma: str = '',
             readings: dict = None, texts: dict = None, heading: bool = False) -> tuple:
    """The card's value and the witnesses it knows nothing of; the form of a witness whose cause is
    one of `FORM_CAUSES` goes into `readings` (siglum → text)."""
    callan, lecturas = entry.get('callan') or {}, entry.get('lecturas') or {}
    parts, unknown = [], []
    for e in ordered(entry.get('cotejados') or []):
        if e in cited or e in concord:
            continue
        form = ''
        if e in (entry.get('pasaje_remitido') or ()):
            # its edition sends the reader elsewhere for this passage, with a reference
            cause, like = 'abbreviated-passage', ''
        elif e in lecturas:
            read = lecturas[e] or {}
            why, clase = rows.get(e, ('', '', ''))[:2]
            form = read.get('lectura', '')
            cause, like = cause_of(why, clase or read.get('clase', 'lectura')), twin_of(form, cited)
        elif rows.get(e) and rows[e][0]:
            why, clase, form = rows[e]
            cause, like = cause_of(why, clase), twin_of(form, cited)
        elif e in (entry.get('apartan') or {}):
            que = entry['apartan'][e].get('que') or {}
            form = que.get('lectura', '')
            cause, like = cause_of(entry['apartan'][e].get('por') or '', _class_of(que)), \
                twin_of(form, cited)
        elif e in callan and callan[e] == 'otro' and heading and TITLES_BY_LAYOUT:
            # on a VRI title, the text the edition has there is not its title (`collated.
            # TITLES_BY_LAYOUT`, docs/PLAN-titulos.md 2c): nothing to publish
            cause, like = 'no-heading', ''
        elif e in callan and callan[e] == 'otro':
            # text of its own not made a reading (Jorge, 2026-12-08): «spelling only» when its text,
            # kept by the collation (`callan_texto`), differs from the lemma only so; else a
            # reading set aside, and without its text, too
            text = (entry.get('callan_texto') or {}).get(e) or ''
            cause = 'spelling' if spelling_only(lemma, text) else 'variant'
            like = twin_of(text, cited) if cause == 'spelling' else ''
            form = text
        elif e in callan:
            cause, like = CALLAN.get(callan[e], 'variant'), ''
        elif e in (entry.get('concuerda') or {}):
            cause, like = 'base', ''
        else:
            unknown.append(e)
            continue
        parts.append(f'{e}:{cause}' + (f'-{LIKE}{like}' if like and cause in ('variant', 'spelling', 'vowel') else ''))
        if readings is not None and cause in FORM_CAUSES and (form or '').strip():
            readings[e] = full_form(lemma, form)
        if texts is not None and (form or '').strip():
            texts[e] = form
    return ' '.join(parts), unknown


def unreliable_of(e: str, cause: str, entry: dict, text: str, lemma: str = '') -> dict | None:
    """The `<rdg>` attributes of an unreliable reading (`UNRELIABLE`) for a card cause, or None."""
    if cause == 'absent' or (ALL_SET_ASIDE and cause in ('absent-refuted', 'absent-checked',
                                                          'absent-heading')):
        return {'silence': 'absent'}
    if ALL_SET_ASIDE and cause == 'abbreviates':
        return {'silence': 'abbreviates'}
    if ALL_SET_ASIDE and cause == 'infull':
        got = unreliable_of(e, 'variant', entry, text, lemma)
        que = ((entry.get('apartan') or {}).get(e) or {}).get('que') or {}
        from foureditions.apparatus import collated as cl
        return {**got, **cl.full_attributes(que)} if got and 'reading' in got else got
    if ALL_SET_ASIDE and cause in FORM_CAUSES:
        cause = 'variant'
    if cause != 'variant':
        return None
    if (text or '').strip():
        # the part the record kept, in its place in the lemma where it fits (`bhikkhunī-`)
        return {'reading': ' '.join(full_form(lemma, ' '.join(text.split())).split())}
    que = ((entry.get('apartan') or {}).get(e) or {}).get('que') or {}
    said = que.get('silencio') or (entry.get('callan') or {}).get(e)
    return {'silence': _SILENCE_OF[said]} if said in _SILENCE_OF else None


def page_of_unreliable(app: str, nikaya: str) -> str:
    """The PTS page key (`pts:MN:I:12`) of an unreliable Eᵉ reading, from the P mark the note's
    `<app>` carries (`page-P="1.0012"`), as the notes that cite Eᵉ take their `Ee`; '' in the
    books whose Eᵉ page comes from the collation (`EE_FROM_COLLATION`) or without a mark.
    Jorge, 2026-12-09: «cuando veo alguna unreliable, dice que la imagen del escaneo no está
    disponible. el texto tampoco aparece como disponible.»"""
    from foureditions.apparatus import collated as cl
    m = re.search(r' page-P="(\d+)\.(\d+)"', app or '')
    if not m or not nikaya or nikaya in cl.EE_FROM_COLLATION:
        return ''
    return cl.facsimile_attribute(nikaya, f'{m.group(1)}.{int(m.group(2))}').get('Ee-facs', '')


def address_of(entry: dict, e: str) -> dict:
    """The `at`, `at-check` and `raw` of an unreliable reading of Cᵉ, Sᵉ or Kᵉ: the word address the
    collation checked for that reading on its page, kept in `apartan` (`direccion`), written as
    its cited readings carry it (`collated.word_address_attrs`); `{}` when the collation did not
    check it."""
    from foureditions.apparatus import collated as cl
    d = ((entry.get('apartan') or {}).get(e) or {}).get('direccion')
    return cl.word_address_attrs({'direcciones': {e: d}}, e) if d else {}


def wide_of(entry: dict, e: str, text: str) -> str:
    """The base words a set-aside `text` answers to, where the note's lemma was shortened after the
    edition was set aside (`collated.TRIM_LEMMA`); '' where they are the lemma itself.

    The trim shortens the cited readings with the lemma, never the ones set aside: Dhātuk I.23 had
    Kᵉ «sāhuppaññākusalesu» on «sādhu», which answers to «sādhu paññā kusalesu» (3,661 readings on
    the XML of 2026-12-23). Jorge, that day: the reading stays whole and says its words. It is not
    cut: in 1,716 no single cut leaves a reading, and the rest would be a form no edition was
    recorded with."""
    wide = entry.get('lema_cotejo') or ''
    if not wide or e in (entry.get('lecturas') or {}) or e in (entry.get('sin_recortar') or ()):
        return ''
    kept = (entry.get('apartan') or {}).get(e)
    own = (kept.get('que') or {}).get('lectura') if kept else (entry.get('callan_texto') or {}).get(e)
    # a text the page verdicts gave (`with_silence`) was read on the short lemma
    return wide if own and own.split() == (text or '').split() else ''


def printed_of(entry: dict, e: str, text: str, lemma: str) -> tuple:
    """`(attributes, words)`: what the `<rdg>` says of a set-aside `text` without the base words the collation put at its ends to
    reach the `lemma` of a joined note and the edition is not known to have (`Variant.filled`), and
    the base words it answers to then. `({}, '')` where there are none.

    SN 47.43, Sᵉ: «sāvatthīnidānaṃ», for «sāvatthinidānaṃ», where the note said «maggasuttaṃ
    sāvatthīnidānaṃ» and Sᵉ prints no title (Jorge, 2026-12-23)."""
    que = ((entry.get('apartan') or {}).get(e) or {}).get('que') or {}
    front, back, *silence = que.get('relleno') or (0, 0)
    words, base = (text or '').split(), (lemma or '').split()
    if not front and not back or words != (que.get('lectura') or '').split() \
            or front + back > min(len(words), len(base) - 1) or words[:front] != base[:front] \
            or words[len(words) - back:] != base[len(base) - back:]:
        return {}, ''
    printed = ' '.join(words[front:len(words) - back])
    if not printed and not silence:
        return {}, ''
    return {'reading': printed} if printed else {'silence': _SILENCE_OF[silence[0]]}, ' '.join(base[front:len(base) - back])


def with_unreliable(value: str, readings: dict, texts: dict, entry: dict, a: dict, unit: str,
                    lemma: str = '', facs: str = '') -> tuple:
    """`(value, rdgs)`: the card's value without the editions that go into the note as unreliable
    readings, and those readings' `<rdg>` elements. Eᵉ carries the page of the note's P mark
    (`facs`); Cᵉ, Sᵉ and Kᵉ, the word address the collation checked for it (`address_of`)."""
    from foureditions.verification.ee_validators import out_of_scope
    if not UNRELIABLE:
        return value, ''
    attributes = ''.join(f' {k}="{v}"' for k, v in a.items())
    fuera_ee = out_of_scope(unit, attributes) and not ALL_SET_ASIDE   # where Eᵉ is not measured
    keep, rdgs = [], []
    for part in value.split():
        e, _, cause = part.partition(':')
        text = texts.get(e) or readings.get(e) or ''
        wide = wide_of(entry, e, text)
        printed, own = printed_of(entry, e, text, wide or lemma)
        got = unreliable_of(e, cause.split('-' + LIKE)[0], entry, text, wide or lemma) \
            if e in UNRELIABLE and not (e == 'Ee' and fuera_ee) else None
        if got and own and 'reading' in got:
            got, wide = printed, own
        if not got:
            keep.append(part)
            continue
        readings.pop(e, None)
        if wide and wide != lemma and (got.get('reading') or own):
            got['for'] = wide
        if e == 'Ee' and facs:
            got['facs'] = facs
        elif e in ADDRESSED and got.get('reading'):
            got.update(address_of(entry, e))
        inner = ' '.join(f'{k}="{html.escape(v, quote=True)}"' for k, v in got.items())
        # no `set-aside` since 2026-12-11 (Jorge: «el atributo set-aside está en contra de la
        # política de transparencia»): what a rule set aside is a reading again (`collated.
        # CRITERION_AS_READINGS`); what is still here the score or the verification set aside
        kind = criterion_of(entry, e, cause.split('-' + LIKE)[0]) if CRITERION_MARK else ''
        rdgs.append(f'<rdg wit="{e}" {inner} set-aside="{kind}"/>' if kind
                    else f'<rdg wit="{e}" {inner} unreliable="true"/>')
    return ' '.join(keep), ''.join(rdgs)


def unfolded_of(entry: dict, facs: str = '') -> str:
    """The `<rdg>` of each passage written out after a marked word that is itself another reading
    (`collate.HEAD_WORD_APART`): beside that word's own claim, cited or not, and never reliable,
    since no method proves an `in full` in its place."""
    from foureditions.apparatus import collated as cl
    out = []
    for e in sorted(entry.get('desplegados') or {}, key=lambda s: ORDER.index(s) if s in ORDER else len(ORDER)):
        x = entry['desplegados'][e]
        got = {'reading': x['lectura'], **cl.full_attributes(x)}
        if e == 'Ee' and facs:
            got['facs'] = facs
        elif e in ADDRESSED and x.get('direccion'):
            got.update(cl.word_address_attrs({'direcciones': {e: x['direccion']}}, e))
        inner = ' '.join(f'{k}="{html.escape(v, quote=True)}"' for k, v in got.items())
        out.append(f'<rdg wit="{e}" {inner} unreliable="true"/>')
    return ''.join(out)


#: Table flags saying an edition does not contain the unit at all (`pts:ausente`: the PTS
#: Therāpadāna ends with the Bhaddiyavagga, Ap ii 511; Tha-ap 553-563 are not in it;
#: `bjt:ausente`: the Sinhalese edition has no Milinda, nor Tha-ap 562-563). Eᵉ since Jorge,
#: 2026-12-07: «debería decir "ausente" en inglés»; Cᵉ since 2026-12-09: «Sí, es lo correcto».
#: Kᵉ and Sᵉ the same day (Jorge: «Sí, con comprobación previa»), checked over the table first:
#: no row with `ke:ausente` has a Cambodian locator (998 rows, 514 of them read), and the nine
#: with `se:ausente` that name a Siamese page read no text of Sᵉ there. Measured on the
#: published XML: 21,804 notes in 463 units said `Ke:unavailable`, 52 in 8 `Se:unavailable`.
#: The 439 notes in 20 units that kept saying it of Kᵉ were in rows without the flag: the gate
#: set Kᵉ aside there, and that is not the table's to say (325 in 16 on the XML of
#: 2026-12-10: Pv 17, 37 and 39 are referred now, and AN 3.156 is its own unit).
#: The Siamese canon, the 45 volumes the engine reads, has no Milindapañha, Nettippakaraṇa
#: or Peṭakopadesa (Jorge, 2026-12-09: «Primero aplica el motivo 1»). That edition prints
#: the Milindapañha outside its canon, in a file this project does not read (Jorge, the same
#: day: «Non-Canonical no entra en este proyecto, porque pertenece a la lectura comentarial
#: y no al canon pali. Milindapanha en Se queda fuera»). None of the 115 files of the source
#: project prints the Nettippakaraṇa or the Peṭakopadesa. Their 294 rows carry the flag, and
#: 7,411 notes in 262 units say `Se:absent`.
ABSENT_FLAGS = {'pts:ausente': 'Ee', 'bjt:ausente': 'Ce', 'ke:ausente': 'Ke', 'se:ausente': 'Se'}


@functools.lru_cache(maxsize=1)
def _absent_table() -> dict:
    from foureditions.alignment import collate
    out = {}
    for u in collate._units():
        sig = {ABSENT_FLAGS[f] for f in u.get('flags') or () if f in ABSENT_FLAGS}
        if sig:
            out[u['id']] = sig
    return out


def absent_in(unit: str) -> set:
    """Sigla of the editions the units table marks as not containing `unit`."""
    try:
        return _absent_table().get(unit, set())
    except Exception:                       # no units table: nothing known to be absent
        return set()


def with_unavailable(value: str, cited: dict, concord: set, entry: dict, unit: str = '') -> str:
    collated = set(ordered(entry.get('cotejados') or []))
    # an edition not collated because it refers the whole unit elsewhere (the Jātakas the PTS
    # does not repeat) abbreviates the passage: it is not unavailable
    referred = set(entry.get('pasaje_remitido') or ())
    # one that does not contain the unit at all is absent, not unavailable
    absent = absent_in(unit) if unit else set()
    parts = value.split() + [f'{e}:abbreviated-passage' if e in referred
                             else f'{e}:absent' if e in absent else f'{e}:unavailable'
                             for e in ORDER
                             if e not in collated and e not in cited and e not in concord]
    return ' '.join(sorted(parts, key=lambda p: ORDER.index(p.split(':')[0])))


def with_unknown(attributes: str, value: str, readings: str = '') -> str:
    attributes = _ATTRIBUTE.sub('', attributes)
    if not value:
        return attributes
    new = f' {ATTRIBUTE}="{value}"'
    if readings:
        new += f' {READING_ATTRIBUTE}="{html.escape(readings, quote=True)}"'
    for after in _AFTER:
        m = after.search(attributes)
        if m:
            return attributes[:m.end()] + new + attributes[m.end():]
    return attributes + new


# ─────────────────────────────────────────────── the sources
def aside_of(entry: dict, siglum: str) -> tuple:
    """`(reason, class, text)` of what the note's own record set aside for the edition, or empty.

    **Only what was said of this very place** (Jorge, 2026-12-23). Until then the reason and the
    text came from `REVISION-MANUAL.tsv`, by unit, edition and lemma, told apart by the word before;
    where none had that word, any row of the lemma was taken. A word the unit repeats got the
    reading of another place: DN 11, a passage Cᵉ prints once, on 28 «kevaṭṭa». Measured on the XML
    of that day: over 11,000 of its 119,049 unreliable readings, 2,752 of them where the record
    says that the edition agrees with the base. The record holds all that was set aside at each
    place (`apartan`), so the table is not read."""
    kept = (entry.get('apartan') or {}).get(siglum)
    if not kept:
        return '', '', ''
    que = kept.get('que') or {}
    return kept.get('por') or '', _class_of(que), que.get('lectura') or ''


# ─────────────────────────────────────────────── the notes of a file
def notes_of(raw: str) -> list:
    from foureditions.apparatus import xml_notes
    out, unit = [], ''
    for m in xml_notes._NOTE.finditer(raw):
        a = xml_notes._attributes(m.group(2))
        if m.group(1):
            if a.get('status') == 'collated':
                unit = html.unescape(a.get('unit', ''))
            continue
        out.append((m, a, unit))
    return out


def site_of(whole: str) -> tuple:
    from foureditions.apparatus import xml_notes
    m = _APP.search(whole)
    a = xml_notes._attributes(m.group(1)) if m else {}
    return html.unescape(a.get('lemma') or ''), a.get('base-position')


def cited_of(whole: str) -> dict:
    from foureditions.apparatus import xml_notes
    out = {}
    for r in _RDG.finditer(UNRELIABLE_RDG.sub('', whole)):
        a = xml_notes._attributes(r.group(1))
        for s in (a.get('wit') or '').split():
            out.setdefault(s.split('-')[0], html.unescape(a.get('compared') or a.get('reading') or ''))
    return out


def values_of(raw: str, notes: dict, told: collections.Counter,
              collated_of: dict = None, nikaya: str = '') -> dict:
    mine = notes_of(raw)
    sites = [site_of(m.group(0)) for m, _, _ in mine]
    at = collections.defaultdict(dict)
    for (m, a, unit), (lemma, position) in zip(mine, sites):
        if position is not None:
            at[(unit, position, lemma)].update(cited_of(m.group(0)))
    out = {}
    for unit in {unit for _, _, unit in mine}:
        if unplaced_verdicts()[unit]:
            told['veredictos de página sin sitio, no aplicados'] += unplaced_verdicts()[unit]
    for (m, a, unit), (lemma, position) in zip(mine, sites):
        entry = notes.get(f"{unit}|{a.get('n')}") or {}
        if not entry:
            told['notas sin entrada en el archivo auxiliar'] += 1
            continue
        if not entry.get('cotejados') and collated_of:
            entry = {**entry, 'cotejados': collated_of.get(unit) or []}
        cited = at.get((unit, position, lemma)) or cited_of(m.group(0))
        callan, lecturas = entry.get('callan') or {}, entry.get('lecturas') or {}
        set_aside = {e: aside_of(entry, e) for e in ordered(entry.get('cotejados') or [])
                     if e not in cited}
        set_aside = {e: x for e, x in set_aside.items() if x[0] or e in lecturas}
        concord = set((a.get('concord') or '').split())
        readings, texts = {}, {}
        value, nothing = value_of(cited, concord, entry, set_aside, lemma, readings, texts,
                                  heading=a.get('part') == 'heading')
        value = with_checked(value, place_of(unit, position), lemma, told)
        value = with_silence(value, place_of(unit, position), lemma, cited, told, readings)
        value = with_refuted(value, entry, set_aside, told)
        app = _APP.search(m.group(0))
        facs = page_of_unreliable(app.group(0) if app else '', nikaya)
        value, rdgs = with_unreliable(value, readings, texts, entry, a, unit, lemma, facs)
        if lemma and UNRELIABLE:        # not on the note after a mark, which has no lemma
            rdgs += unfolded_of(entry, facs)
        out[m.start()] = (with_unavailable(value, cited, concord, entry, unit), nothing,
                          reading_value(readings), rdgs)
        for e in out[m.start()][1]:
            told[f'sin causa: {unit} · {e}'] += 1
    if not OMITS_ADDITION_TWICE:
        _no_second_omission(mine, sites, out, told)
    return {k: _as_printed(*v) for k, v in out.items()}


def _as_printed(value: str, unknown: list, readings: str, rdgs: str) -> tuple:
    """What is written: an abbreviation is said `absent`, as an omission is (Jorge, 2026-12-12,
    option 1: «pueden no ser reales abreviaciones»; «absent solo debe decir una cosa: la lectura
    no está»). Only the written word: inside, the cause stays `abbreviates`, after every rule
    that tells the two apart has run; `abbreviated-passage` (a passage referred elsewhere, as
    the PTS prints it) is not touched, nor the note `inserts …pe…`, which says the edition prints
    its mark."""
    return (re.sub(r':abbreviates\b(?!-)', ':absent', value), unknown, readings,
            rdgs.replace('silence="abbreviates"', 'silence="absent"'))


#: **An edition that omits the lemma does not omit again the addition beside it** (Jorge,
#: 2026-12-11: «Ojo, que una edición que omite el lema no aparezca otra vez omitiendo el añadido
#: que va justo al lado»). Where a note with an addition («Sᵉ inserts codakassa», on the word
#: before it, or after a mark: «Eᵉ inserts …pe…», with no lemma) stands right beside a note whose
#: lemma an edition omits, the omission this module
#: would add to the addition's note for that edition is left out: the edition already appears as
#: omitting there. Beside means the two lemmas touch or overlap in the base (`_span`), in the same
#: unit; the note it omits in must not be an addition itself, so two additions side by side do
#: not take each other's omission away. Only the unreliable omissions this module writes; an
#: omission the collation cites stays. Counted on the XML of the evening of 2026-12-11: 1,230
#: unreliable omissions of an addition beside a lemma the edition omits, 1,047 of them in a note
#: after a mark. `True`: as before.
OMITS_ADDITION_TWICE = False
#: see `value_of`: on a VRI title, an edition's text that is not its title is not published
TITLES_BY_LAYOUT = True
#: `abbreviates` too: `_as_printed`, which runs later, writes it `absent` (2026-12-23: 154 of the 157
#: omissions that were left twice)
_OMITS_RDG = re.compile(r'<rdg wit="([^"]+)"[^>]*\bsilence="(?:absent|omits|abbreviates)"[^>]*/>')


def _span(lemma: str, position) -> tuple | None:
    """The base words `[start, end)` a note's lemma covers; a note after a mark (no lemma), the
    point where it stands, `(p, p)`; None without a position."""
    if position is None:
        return None
    end = int(position)
    return (end - len(lemma.split()), end) if lemma else (end, end)


#: one edition «inserts», several «insert» (28 December 2026: the second was not seen, and 62 omissions were told twice)
_INSERTS = re.compile(r'\binserts? ')


def _no_second_omission(mine: list, sites: list, out: dict, told: collections.Counter) -> None:
    """`OMITS_ADDITION_TWICE`: takes out of `out` the unreliable omissions of the addition notes
    whose edition omits the lemma of the note beside them."""
    info = []
    for (m, a, unit), (lemma, position) in zip(mine, sites):
        whole = m.group(0)
        shown = whole[:whole.find('<app')] if '<app' in whole else whole
        cited_part = shown.split(VISIBLE_MARK)[0]
        omits = {w for w in _OMITS_RDG.findall(UNRELIABLE_RDG.sub('', whole)) for w in w.split()}
        rdgs = out.get(m.start(), (None, None, None, ''))[3]
        omits |= set(_OMITS_RDG.findall(rdgs))
        # an addition: a reading that inserts words, or a note after a mark, which has no lemma
        # of its own to omit («Eᵉ inserts …pe…»)
        info.append((m.start(), unit, _span(lemma, position), bool(_INSERTS.search(cited_part)) or not lemma,
                     omits))
    for k, (start, unit, span, addition, _) in enumerate(info):
        if not addition or span is None or start not in out:
            continue
        rdgs = out[start][3]
        beside = set()
        for j in (k - 1, k + 1):
            if not 0 <= j < len(info):
                continue
            _, unit_, span_, addition_, omits_ = info[j]
            if unit_ != unit or span_ is None or addition_:
                continue
            if span[0] <= span_[1] and span_[0] <= span[1]:
                beside |= omits_
        if not beside:
            continue
        kept = []
        for r in re.findall(r'<rdg [^>]*/>', rdgs):
            w = (re.search(r'wit="([^"]+)"', r) or [None, ''])[1]
            if w in beside and 'unreliable="true"' in r and _OMITS_RDG.match(r):
                told['omisiones del añadido que la edición ya omite en la nota vecina'] += 1
                continue
            kept.append(r)
        value, unknown, readings, _ = out[start]
        out[start] = (value, unknown, readings, ''.join(kept))


# ─────────────────────────────────────────────── write, remove
def rewrite(raw: str, change, body=None) -> str:
    """Each collation note with its opening's attributes `change(attributes, whole, start)`, and,
    with `body`, the rest of it `body(rest, start)`."""
    from foureditions.apparatus import xml_notes
    out, last = [], 0
    for m in xml_notes._NOTE.finditer(raw):
        if m.group(1):
            continue
        out.append(raw[last:m.start()])
        opening = f'<note type="collation"{m.group(2)}>'
        whole = m.group(0)
        assert whole.startswith(opening), whole[:80]
        rest = whole[len(opening):]
        out.append(f'<note type="collation"{change(m.group(2), whole, m.start())}>'
                   + (body(rest, m.start()) if body else rest))
        last = m.end()
    out.append(raw[last:])
    return ''.join(out)


#: **What the note shows, it shows of every edition** (Jorge, 2026-12-11: «de qué sirve mostrar
#: todo si escondes su contenido?»). The readings this module puts in the note (`unreliable`,
#: `set-aside`) are also written in its visible text, after `VISIBLE_MARK`, the reading bare, with
#: no comment (Jorge, 2026-12-11: «la lectura va a secas, sin ningún comentario»; why it is not
#: cited stays in the `<rdg>`'s attributes): `‖ Sᵉ apaharite; Cᵉ omits`. Only the base words it answers to
#: follow it where they are not the note's lemma (`wide_of`, Jorge, 2026-12-23):
#: `‖ Kᵉ sāhuppaññākusalesu (for sādhu paññā kusalesu)`. What follows the mark is not a
#: claim: `xml_notes` reads the text before it, so verification sees what it saw before.
VISIBLE_MARK = '‖'
_VISIBLE = re.compile(r' ?' + VISIBLE_MARK + r' [^<]*(?=<app\b)')
_SHOWN = {'Ce': 'Cᵉ', 'Ee': 'Eᵉ', 'Se': 'Sᵉ', 'Ke': 'Kᵉ', 'Ms': 'Mᵉ', 'Be': 'Bᵉ'}


def visible_of(rdgs: str) -> str:
    """The visible clauses of the readings `with_unreliable` wrote, bare: editions with the same
    reading together, in their order."""
    from foureditions.alignment import collate
    from foureditions.apparatus import xml_notes
    groups = {}
    for r_ in _RDG.finditer(rdgs):
        a = xml_notes._attributes(r_.group(1))
        what = html.unescape(a.get('reading') or a.get('silence') or '')
        if not what:
            continue
        if a.get('full'):
            what += ' ' + collate.in_full_text(a['full'] == 'partial', a.get('full-words'))
        if a.get('for'):
            what += f" (for {html.unescape(a['for'])})"
        groups.setdefault(what, []).append(_SHOWN.get(a.get('wit'), a.get('wit') or ''))
    return '; '.join(f"{' '.join(eds)} {what}" for what, eds in groups.items())


def with_visible(rest: str, rdgs: str) -> str:
    """`rest` (the note after its opening) with `visible_of(rdgs)` after `VISIBLE_MARK`."""
    rest = _VISIBLE.sub('', rest)
    shown = visible_of(rdgs)
    i = rest.find('<app')
    if not shown or i < 0:
        return rest
    text = rest[:i]
    return text + (' ' if text else '') + f'{VISIBLE_MARK} {html.escape(shown, quote=False)}' + rest[i:]


def _bare(raw: str) -> str:
    """The XML without what this module adds: the card's attributes, the unreliable readings and
    their visible text."""
    return UNRELIABLE_RDG.sub('', _VISIBLE.sub('', _ATTRIBUTE.sub('', raw)))


def count_of(value: str, unknown: list, counts: collections.Counter, by_cause: collections.Counter) -> None:
    counts['notas'] += 1
    counts['ediciones de las que no se sabe nada'] += len(unknown)
    for part in value.split():
        cause, _, like = part.split(':')[1].partition('-' + LIKE)
        by_cause[cause] += 1
        counts['ediciones'] += 1
        counts['ediciones gemelas'] += bool(like)


def mark(xml_dir: str = None, sidecar: str = None, write: bool = True,
         collated_of: dict = None) -> dict:
    from foureditions.apparatus import collated as cl, xml_notes
    xml_dir = xml_dir or xml_notes.XML
    with open(sidecar or cl.XML_NOTES, encoding='utf-8') as fh:
        notes = json.load(fh)
    counts, by_cause, told = collections.Counter(), collections.Counter(), collections.Counter()
    for name in _files(xml_dir):
        path = _safe_child(xml_dir, name)
        with path.open(encoding='utf-16', newline='') as fh:
            raw = fh.read()
        from foureditions.rendering import facsimile
        values = values_of(raw, notes, told, collated_of, facsimile.file_nikaya(name))

        def put(attributes, whole, start):
            if start not in values:
                return _ATTRIBUTE.sub('', attributes)
            value, unknown, readings, rdgs = values[start]
            count_of(value, unknown, counts, by_cause)
            counts['lecturas no fiables en la nota'] += rdgs.count('unreliable="true"')
            counts['lecturas apartadas por criterio en la nota'] += rdgs.count(' set-aside="')
            counts['lecturas no fiables con página'] += rdgs.count(' facs="') + rdgs.count(' at="')
            for x in (readings.split('|') if readings else ()):
                cause = next((p.split(':', 1)[1].split('-' + LIKE)[0] for p in value.split()
                              if p.startswith(x.split(':', 1)[0] + ':')), '')
                counts['formas en la tarjeta' if cause in FORM_CAUSES else 'textos leídos en la página'] += 1
            return with_unknown(attributes, value, readings)
        def body(rest, start):
            rest = UNRELIABLE_RDG.sub('', _VISIBLE.sub('', rest))
            rdgs = values[start][3] if start in values else ''
            if not rdgs:
                return rest
            if '</app>' not in rest:
                told['lecturas no fiables sin <app> donde ponerlas'] += rdgs.count('<rdg ')
                return rest
            i = rest.index('</app>')
            rest = rest[:i] + rdgs + rest[i:]
            if VISIBLE_ALL:
                new_ = with_visible(rest, rdgs)
                told['notas que muestran lecturas no citadas'] += new_ != rest
                rest = new_
            return rest
        new = rewrite(raw, put, body)
        if _bare(new) != _bare(raw):
            raise SystemExit(f'{name}: al marcar `{ATTRIBUTE}` cambiaría algo más que el '
                             'atributo y las lecturas no fiables; no se escribe')
        if new == raw:
            continue
        _safe_parse_xml(new)
        counts['archivos'] += 1
        if write:
            with path.open('w', encoding='utf-16', newline='') as fh:
                fh.write(new)
    out = {'notas': counts['notas'], 'archivos': counts['archivos'],
           'ediciones': counts['ediciones'], 'ediciones gemelas': counts['ediciones gemelas'],
           'ediciones de las que no se sabe nada': counts['ediciones de las que no se sabe nada'],
           'textos leídos en la página': counts['textos leídos en la página'],
           'formas en la tarjeta': counts['formas en la tarjeta'],
           'lecturas no fiables en la nota': counts['lecturas no fiables en la nota'],
           'lecturas apartadas por criterio en la nota':
               counts['lecturas apartadas por criterio en la nota'],
           'lecturas no fiables con página': counts['lecturas no fiables con página'],
           'por causa': dict(by_cause.most_common())}
    out.update({k: v for k, v in told.items()})
    return out


def _files(xml_dir: str) -> list:
    from foureditions.apparatus import xml_notes
    saved, xml_notes.XML = xml_notes.XML, xml_dir
    try:
        return xml_notes.archivos()
    finally:
        xml_notes.XML = saved


def strip(xml_dir: str = None, write: bool = True) -> dict:
    from foureditions.apparatus import xml_notes
    base_dir = xml_dir or xml_notes.XML
    counts = collections.Counter()
    for name in _files(base_dir):
        path = _safe_child(base_dir, name)
        with path.open(encoding='utf-16', newline='') as fh:
            raw = fh.read()
        new = rewrite(raw, lambda attributes, whole, start: _ATTRIBUTE.sub('', attributes),
                      lambda rest, start: UNRELIABLE_RDG.sub('', _VISIBLE.sub('', rest)))
        if new == raw:
            continue
        counts['archivos'] += 1
        if write:
            with path.open('w', encoding='utf-16', newline='') as fh:
                fh.write(new)
    return dict(counts)


MEANS = {
    'unreached': 'su texto no llega a ese sitio',
    'abbreviates': 'abrevia ahí (se escribe `absent`: la lectura no está)',
    'abbreviated-passage': 'abrevia el pasaje entero y remite con una referencia a donde está escrito '
                           '(PTS: «repeat from Vol. I p. 163 … to p. 167»); en el Paṭṭhāna, el Yamaka y el Cūḷaniddesa, '
                           'corta la palabra o la resume con `…pe…`',
    'absent-checked': 'la lectura no está: la nota se apartó, y la lectura de su página impresa lo comprobó',
    'absent-refuted': 'el cotejo propuso que la lectura no está, y su propia comprobación halló el lema en la '
                      'edición: no se publica como ausente; qué trae ahí no se leyó',
    'variant': 'lee otra cosa, y la lectura se apartó',
    'spelling': 'solo grafía o división de palabras: no crea variante; su forma va en `unknown-reading`',
    'vowel': 'solo vocal larga o breve, o retrofleja, sin atestiguar en su edición: no crea variante; '
             'su forma va en `unknown-reading`',
    'base': 'el cotejo la lee como la base ahí, y la verificación no la confirmó',
    'infull': 'escribe entero donde la base abrevia: aún no hay ruta que lo demuestre en su sitio',
    'heading': 'la nota es sobre un título o colofón de la VRI, y la edición trae el suyo: su texto va en '
               '`unknown-reading`',
    'absent-heading': 'la nota es sobre un título o colofón de la VRI, y la edición no lo trae',
    'no-heading': 'la nota es sobre un título o colofón de la VRI, y la edición trae ahí texto de '
                  'otra clase (cuerpo de texto, colofón o título): no se publica',
    'no-title-printed': 'la nota es sobre un título de la VRI, y la edición no imprime títulos de '
                        'sutta en este libro: no se publica como omisión',
    'absent': 'la lectura no está: la edición no trae ahí el lema, y la nota se apartó; o no contiene '
              'esta unidad: lo marca la tabla, tras comprobarlo Jorge a '
              'mano (la PTS del Therāpadāna acaba en el vagga 55; la cingalesa no trae el '
              'Milinda; la tailandesa no trae en su canon el Milinda, el Nettippakaraṇa ni el '
              'Peṭakopadesa; '
              'de la camboyana y de la tailandesa hay unidades sin texto suyo)',
    'unavailable': 'la unidad no la coteja: la edición no tiene lugar para ella en la tabla, o su texto '
                   'no entró al cotejo',
}
_OPEN, _CLOSE = '<!-- unknown -->', '<!-- /unknown-->'
EXAMPLE = 'unknown="Ee:base Ke:abbreviates"'
_SHOW = {'Be': 'Bᵉ', 'Ce': 'Cᵉ', 'Ee': 'Eᵉ', 'Se': 'Sᵉ', 'Ke': 'Kᵉ', 'Ms': 'Mᵉ'}
NOTHING = 'sin causa: '


def _mil(n) -> str:
    return f'{int(n):,}'.replace(',', '.')


def section(out: dict) -> str:
    said, twins = _mil(out['ediciones']), _mil(out['ediciones gemelas'])
    t = ['## Lo que cada nota no dice de cada edición, y por qué', '',
         'Generado por `apparatus/unknown.py`. No se edita a mano: se regenera.', '',
         'Cada nota cita a las ediciones que leen una variante y nombra en `concord` a',
         'las que leen el lema como la base. De toda otra edición que la unidad coteja,',
         'dice por qué no dice nada de ella, en `' + EXAMPLE + '`.', '',
         '| Causa | Qué quiere decir | Afirmaciones (notas por edición) |', '|---|---|---|']
    for cause, n in out['por causa'].items():
        t.append(f'| `{cause}` | {MEANS.get(cause, "")} | {_mil(n)} |')
    t += [f'| **Total** | | **{said}** |', '',
          f'De {said}, en {twins} la lectura es la de otra edición que la nota cita (`-like-X`).', '']
    read = out.get('textos leídos en la página')
    if read:
        t += [f'En {_mil(read)} `variant` el texto de la edición se leyó en su página impresa '
              '(`verification/silence.py`) y va en `' + READING_ATTRIBUTE + '="Ke:…|Ce:…"`.', '']
    forms = out.get('formas en la tarjeta')
    if forms:
        t += [f'En {_mil(forms)} `spelling`, `vowel` y `heading` la forma que imprime la edición va en `'
              + READING_ATTRIBUTE + '`.', '']
    unrel = out.get('lecturas no fiables en la nota')
    if unrel:
        t += [f'En {_mil(unrel)} la lectura u omisión que el cotejo apartó de Eᵉ, Cᵉ, Sᵉ o Kᵉ va dentro '
              'de la nota, marcada `unreliable="true"`, y la tarjeta ya no nombra allí a la '
              f'edición; {_mil(out.get("lecturas no fiables con página", 0))} llevan su página: Eᵉ la '
              'del rótulo P, Cᵉ, Sᵉ y Kᵉ la dirección que el cotejo comprobó en su página.', '']
    nothing = out.get('ediciones de las que no se sabe nada')
    if nothing:
        where = sorted(((k[len(NOTHING):], n) for k, n in out.items() if k.startswith(NOTHING)),
                       key=lambda x: -x[1])
        t += [f'**De {_mil(nothing)} no se sabe nada** (debería de no haber ninguna): '
              + '; '.join(f'`{unit}` {_SHOW.get(e, e)} {n}' for unit_e, n in where
                          for unit, _, e in [unit_e.rpartition(' · ')]) + '.', '']
    for k, v in out.items():
        if k.startswith('notas sin entrada'):
            t += [f'**{k}: {_mil(v)}.**', '']
    return '\n'.join(t)


def write_section(out: dict, path: str = None) -> str:
    from foureditions.apparatus import xml_notes
    xml_root = Path(xml_notes.XML).resolve()
    target = Path(path).resolve() if path else _safe_child(xml_notes.XML, 'REVISION.md')
    if not target.is_relative_to(xml_root):
        raise ValueError(f'report path outside XML directory: {target}')
    try:
        with target.open(encoding='utf-8') as fh:
            text = fh.read()
    except OSError:
        text = ''
    new = _OPEN + '\n' + section(out) + _CLOSE
    if _OPEN in text and _CLOSE in text.split(_OPEN, 1)[1]:
        head, rest = text.split(_OPEN, 1)
        text = head.rstrip('\n') + '\n\n' + new + rest.split(_CLOSE, 1)[1]
    else:
        text = text.rstrip('\n') + '\n\n' + new + '\n'
    with target.open('w', encoding='utf-8') as fh:
        fh.write(text)
    return str(target)


def run() -> dict:
    from foureditions.verification import verify as ve
    out = mark()
    out['REVISION.md'] = write_section(out)
    from foureditions.apparatus import xml_notes
    base = _safe_child(xml_notes.XML, 'REVISION-base.md')
    if base.exists():
        out['REVISION-base.md'] = write_section(out, str(base))
    ve._index.cache_clear()
    ve._FILE_CLAIMS.clear()
    # `concord-freq` reads this card (`frequency._like_base`): written after it, never before
    from foureditions.apparatus import frequency
    if frequency.have_tables():
        out['concord-freq'] = frequency.mark_concord(xml_notes.XML)
        # `freq` on the readings this module puts in the note (`unreliable`, `set-aside`): the
        # frequency step runs before it and never saw them (Jorge, 2026-12-11: «los xml deben
        # indicar frecuencia»). Every reading is marked anew; twice gives the same XML.
        out['freq'] = frequency.mark(xml_notes.XML)
    # last, for it reads every note as it stands: each reading as its edition prints it, and the exact
    # place of each reading and absence
    from foureditions.apparatus import word_place
    out['word_place'] = word_place.run(xml_notes.XML)
    return out


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if '--strip' in argv:
        out = strip()
    else:
        out = run() if '--mark' in argv else mark(write=False)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


def _run_as_main():
    sys.exit(main())


if __name__ == '__main__':
    _run_as_main()
