#!/usr/bin/env python3
"""pali_verdict — is a written form Pāli, and why (rebuilt in this repository, 2026-12-10).

    PYTHONPATH=src python3 -m foureditions.alignment.pali_verdict addakkhim saṇkhārakando
    echo 'ahitañ' | PYTHONPATH=src python3 -m foureditions.alignment.pali_verdict --notation pts

**Why it is here.** `judge_pts.py` ran `../dpd-db/tools/pali_verdict.py` (made on 2026-10-16) with
that repository's own Python. That file was never in any published copy of `dpd-db` (neither in
`digitalpalidictionary/dpd-db` nor in `jorgecaa/dpd-db-es`), and no log keeps its source: by
2026-11 the call already failed with `ModuleNotFoundError`. Jorge, 2026-12-10: «Si no está crealos
otra vez, pero en este directorio, como parte de este repo»; run in this process (no subprocess,
no `dpd-db/.venv`), the six bases of the original, and without its SN IV word list
(`pts_sn4_wordlist_path`), whose content is recorded nowhere. **It is a reconstruction, not the
original**: the interface is the same (`check(form, with_compound, notation)` → `is_pali`,
`basis`, `reasons`, `corrections`), the rules below are new, and the figures `judge_pts` cites
from the original (9,277 forms: 8,059 `known`, 569 `attested`, …) are not expected to repeat.

It is a program, not a model: the same input and the same `dpd.db` give the same output.

**Bases**, tried in this order; the first that holds is the verdict:

| basis | is Pāli | holds when |
|---|---|---|
| `known` | yes | DPD's `lookup` analyses the form: an inflection of a headword, or (with `with_compound`) a deconstruction |
| `attested` | yes | the form is in the normalised text of the VRI, Sᵉ or Cᵉ (`peyyala-fts.sqlite`), or DPD records it as an edition's variant reading (`lookup.variant`) |
| `variant` | yes | it differs from a `known` or `attested` form only in how a nasal is written before a stop (`saṃkhāra` / `saṅkhāra`) |
| `not_pali` | no | its letters or letter groups are not Pāli (see `PHONOTACTICS`) |
| `possible` | no | well formed and nobody carries it, but it derives from what is known: a stem of a DPD headword (`dpd_headwords.stem`) with an ending of any of DPD's `inflection_templates` (its own paradigm's forms are already `known`), or (with `with_compound`) a compound of known members |
| `no_word` | no | well formed, nobody carries it, and it derives from nothing known |

The PTS is **not** a corpus of attestation: its errata repeat on its own pages (`criterion_a_ee`,
2026-10-27); that is why the index's `pts` chunks are left out.

**Corrections** (only when the form is not Pāli): the targets DPD's `lookup.spelling` gives for
the form; the form with its nasal put in the class of the next stop, if that is known; and the
`known` forms at Levenshtein distance ≤ 2 (≤ 1 below six letters) with the same first letter,
nearest first and, at equal distance, the one more headwords analyse. At most `MAX_CORRECTIONS`.

**Notation** (`notation`): `pts` reads the niggahīta the PTS writes as a word-final `m`, `ñ` or `ṅ`
(`addakkhim`, `ahitañ`) as `ṃ`; `vri` and `dpd` take the form as written. All three read `ṁ` and
`ŋ` as `ṃ`, compose to NFC and lower-case.

**Data**, read only: DPD's database (`dpd_db_path()`, in the order the collation looks for it,
`tipitaka_collation_engine/dpd.py`: `$FOUREDITIONS_DPD`, else this repository's `data/dpd/dpd.db`,
else `/dev/shm/dpd.db`; read from its copy in memory, `config.ram`) and this repository's search index
(`alignment/index.PATH`). Loading both takes some seconds and some hundred MB; it is
done once per process.
"""
from __future__ import annotations
from foureditions.config.runtime import workspace_root

import dataclasses
import functools
import json
import os
import re
import sqlite3
import sys
import unicodedata

ROOT = workspace_root()
#: the index chunks of these editions are the corpus of attestation (not the PTS: see above)
CORPUS_EDITIONS = ('vri', 'se', 'bjt')
MAX_CORRECTIONS = 5
BASES = ('known', 'attested', 'variant', 'not_pali', 'possible', 'no_word')
PALI_BASES = ('known', 'attested', 'variant')

VOWELS = ('a', 'ā', 'i', 'ī', 'u', 'ū', 'e', 'o')
ASPIRATES = ('kh', 'gh', 'ch', 'jh', 'ṭh', 'ḍh', 'th', 'dh', 'ph', 'bh', 'ḷh')
CONSONANTS = ('k', 'g', 'ṅ', 'c', 'j', 'ñ', 'ṭ', 'ḍ', 'ṇ', 't', 'd', 'n', 'p', 'b', 'm',
              'y', 'r', 'l', 'ḷ', 'v', 's', 'h') + ASPIRATES
NIGGAHITA = 'ṃ'
LETTERS = set(''.join(VOWELS + CONSONANTS) + NIGGAHITA)
#: the nasal of each class and the stops it goes before
CLASS_NASAL = {'k': 'ṅ', 'kh': 'ṅ', 'g': 'ṅ', 'gh': 'ṅ',
               'c': 'ñ', 'ch': 'ñ', 'j': 'ñ', 'jh': 'ñ',
               'ṭ': 'ṇ', 'ṭh': 'ṇ', 'ḍ': 'ṇ', 'ḍh': 'ṇ',
               't': 'n', 'th': 'n', 'd': 'n', 'dh': 'n',
               'p': 'm', 'ph': 'm', 'b': 'm', 'bh': 'm'}
#: **PHONOTACTICS**: what each nasal may stand before inside a word (besides itself). `n`
#: before `v` and `y` (`nvaya`, `nyāsa`), `ṇ` and `n` before `h` (`kaṇha`, `nhāru`), `m`
#: before `h`, `y`, `v` (`amhākaṃ`, `sammā`, `samvara`) are written in the editions.
NASAL_BEFORE = {'ṅ': {'k', 'kh', 'g', 'gh'},
                'ñ': {'c', 'ch', 'j', 'jh'},
                'ṇ': {'ṭ', 'ṭh', 'ḍ', 'ḍh', 'h', 'y'},
                'n': {'t', 'th', 'd', 'dh', 'h', 'y', 'v'},
                'm': {'p', 'ph', 'b', 'bh', 'h', 'y', 'v', 'l'}}
#: the second member of a compound may double its first consonant (`saṅkhāra-kkhandha`)
GEMINATE = {'kk': 'k', 'kkh': 'kh', 'gg': 'g', 'ggh': 'gh', 'cc': 'c', 'cch': 'ch', 'jj': 'j',
            'jjh': 'jh', 'ṭṭ': 'ṭ', 'ṭṭh': 'ṭh', 'ḍḍ': 'ḍ', 'ḍḍh': 'ḍh', 'tt': 't', 'tth': 'th',
            'dd': 'd', 'ddh': 'dh', 'pp': 'p', 'pph': 'ph', 'bb': 'b', 'bbh': 'bh', 'mm': 'm',
            'yy': 'y', 'll': 'l', 'vv': 'v', 'ss': 's'}
_PHONEME = re.compile('|'.join(sorted(ASPIRATES, key=len, reverse=True)) + r'|.', re.S)
_WORD = re.compile(r'[^\W\d_]+')
#: stem forms a first compound member is found under in DPD's lookup
STEM_ENDINGS = ('', 'a', 'ā', 'i', 'ī', 'u', 'ū', 'o', 'aṃ', 'ṃ')
MIN_PART = 3


@dataclasses.dataclass(frozen=True)
class Reason:
    kind: str
    detail: str


@dataclasses.dataclass(frozen=True)
class Verdict:
    form: str            # as given
    normal: str          # as judged, after the notation
    is_pali: bool
    basis: str
    reasons: tuple
    corrections: tuple


# ──────────────────────────────────────────────────────────── notation
def normal(form: str, notation: str = 'pts') -> str:
    """The form as the judge reads it (see «Notation»)."""
    t = unicodedata.normalize('NFC', form).lower().replace('ṁ', NIGGAHITA).replace('ŋ', NIGGAHITA)
    t = ''.join(_WORD.findall(t))
    if notation == 'pts' and t and t[-1] in 'mñṅ' and len(t) > 1:
        t = t[:-1] + NIGGAHITA
    return t


def phonemes(t: str) -> list:
    return _PHONEME.findall(t)


# ──────────────────────────────────────────────────────────── data
def dpd_db_path() -> str:
    """Where the collation finds `dpd.db` (`tipitaka_collation_engine/dpd.py`), the same order."""
    env = os.environ.get('FOUREDITIONS_DPD')
    if env:
        return os.path.realpath(os.path.expanduser(env))
    own, shm = os.path.join(ROOT, 'data', 'dpd', 'dpd.db'), '/dev/shm/dpd.db'
    return next((p for p in (own, shm) if os.path.isfile(p) and os.path.getsize(p)), own)


@dataclasses.dataclass
class Lexicon:
    known: dict          # form → number of headwords that analyse it (0: only a deconstruction)
    analysed: set        # forms with headwords
    deconstructed: set   # forms with a deconstruction
    edition_variant: set  # forms DPD records as an edition's variant reading
    spelling: dict       # form → DPD's corrections for it
    endings: tuple       # every ending of DPD's inflection templates, longest first
    stems: set           # the stems of DPD's headwords (`dpd_headwords.stem`, letters only)
    by_first_len: dict   # (first letter, length) → forms with headwords


@functools.lru_cache(maxsize=4)
def lexicon(path: str = None) -> Lexicon:
    path = path or dpd_db_path()
    if not os.path.isfile(path) or not os.path.getsize(path):
        raise FileNotFoundError(f'no DPD database at {path} (set FOUREDITIONS_DPD)')
    from foureditions.config import ram
    con = sqlite3.connect(f'file:{ram.dictionary(path)}?mode=ro', uri=True)
    known, analysed, deconstructed, edition_variant, spelling = {}, set(), set(), set(), {}
    by_first_len = {}
    for key, hw, dec, var, spell in con.execute(
            'SELECT lookup_key, headwords, deconstructor, variant, spelling FROM lookup'):
        key = unicodedata.normalize('NFC', key)
        n = (hw.count(',') + 1) if hw else 0
        if n:
            analysed.add(key)
            known[key] = max(known.get(key, 0), n)
            by_first_len.setdefault((key[:1], len(key)), []).append(key)
        if dec:
            deconstructed.add(key)
            known.setdefault(key, 0)
        if var:
            edition_variant.add(key)
        if spell:
            try:
                spelling[key] = tuple(json.loads(spell))
            except ValueError:
                pass
    endings = set()
    for (data,) in con.execute('SELECT data FROM inflection_templates'):
        for row in json.loads(data)[1:]:
            for cell in row[1::2]:
                endings.update(e for e in cell if isinstance(e, str))
    stems = set()
    for (stem,) in con.execute('SELECT DISTINCT stem FROM dpd_headwords'):
        stem = ''.join(_WORD.findall(unicodedata.normalize('NFC', stem or '')))
        if len(stem) >= 2:
            stems.add(stem)
    con.close()
    return Lexicon(known, analysed, deconstructed, edition_variant, spelling,
                   tuple(sorted(endings, key=len, reverse=True)), stems, by_first_len)


@functools.lru_cache(maxsize=2)
def corpus(path: str = None) -> dict:
    """form → the corpus editions whose normalised text carries it."""
    from foureditions.alignment import index
    path = path or index.PATH
    out = {}
    if not os.path.isfile(path) or not os.path.getsize(path):
        return out
    con = sqlite3.connect(f'file:{path}?mode=ro', uri=True)
    marks = '?' * len(CORPUS_EDITIONS)
    for ed, text in con.execute(f'SELECT edicion, texto FROM trozos WHERE edicion IN '
                                f'({",".join(marks)})', CORPUS_EDITIONS):
        for w in _WORD.findall(unicodedata.normalize('NFC', text).lower()):
            s = out.get(w)
            if s is None:
                out[w] = {ed}
            elif ed not in s:
                s.add(ed)
    con.close()
    return out


# ──────────────────────────────────────────────────────────── rules
def phonotactic_faults(t: str) -> list:
    """The reasons the letters of `t` are not Pāli (empty: well formed)."""
    out = []
    odd = sorted({c for c in t if c not in LETTERS})
    if odd:
        out.append(Reason('letter', 'letras ajenas al pāli: ' + ' '.join(odd)))
        return out
    ps = phonemes(t)
    if ps and ps[0] in CONSONANTS and len(ps) > 1 and ps[1] in CONSONANTS:
        a, b = ps[0], ps[1]
        if a == b or (b in ASPIRATES and b[0] == a):
            out.append(Reason('initial-geminate', f'empieza por consonante doble: {a}{b}'))
    for i, p in enumerate(ps[:-1]):
        q = ps[i + 1]
        if p in NASAL_BEFORE and q in CONSONANTS and q != p and q not in NASAL_BEFORE[p]:
            out.append(Reason('nasal-class', f'nasal fuera de su clase: {p}{q}'))
        if p in ASPIRATES and q == p:
            out.append(Reason('aspirate-doubled', f'aspirada doble: {p}{q}'))
        if p == NIGGAHITA and q == NIGGAHITA:
            out.append(Reason('niggahita-doubled', 'ṃṃ'))
    if ps and ps[-1] in CONSONANTS:
        out.append(Reason('final-consonant', f'acaba en consonante: {ps[-1]}'))
    run = 0
    for p in ps:
        run = run + 1 if p in CONSONANTS else 0
        if run == 4:
            out.append(Reason('cluster', 'cuatro consonantes seguidas'))
            break
    return out


def nasal_alternates(t: str) -> set:
    """`t` with each nasal before a stop written the other way (`ṃk` ↔ `ṅk`)."""
    ps = phonemes(t)
    out = set()
    for i, p in enumerate(ps[:-1]):
        q = ps[i + 1]
        if q in CLASS_NASAL:
            if p == NIGGAHITA:
                out.add(''.join(ps[:i] + [CLASS_NASAL[q]] + ps[i + 1:]))
            elif p in ('ṅ', 'ñ', 'ṇ', 'n', 'm') and p == CLASS_NASAL[q]:
                out.add(''.join(ps[:i] + [NIGGAHITA] + ps[i + 1:]))
    out.discard(t)
    return out


def nasal_fixed(t: str) -> str:
    """`t` with every nasal before a stop put in that stop's class (`saṇkh` → `saṅkh`)."""
    ps = phonemes(t)
    for i, p in enumerate(ps[:-1]):
        q = ps[i + 1]
        if q in CLASS_NASAL and p in ('ṅ', 'ñ', 'ṇ', 'n', 'm', NIGGAHITA):
            ps[i] = CLASS_NASAL[q]
    return ''.join(ps)


def derives(t: str, lx: Lexicon) -> str:
    """`t` as a DPD stem plus a DPD ending ('stem+ending'), or ''."""
    for e1 in lx.endings:
        if e1 and t.endswith(e1) and t[:len(t) - len(e1)] in lx.stems:
            return f'{t[:len(t) - len(e1)]}+{e1}'
    return ''


def _member(t: str, lx: Lexicon, last: bool) -> str:
    """How `t` is a known compound member ('' if not): the known form it is, or derives from."""
    if last:
        cands = [t] + [GEMINATE[g] + t[len(g):] for g in sorted(GEMINATE, key=len, reverse=True)
                       if t.startswith(g)][:1]
        for c in cands:
            if c in lx.known:
                return c
        for c in cands:
            d = derives(c, lx)
            if d:
                return d
        return ''
    for e in STEM_ENDINGS:
        if t + e in lx.analysed:
            return t + e
    return ''


def compound(t: str, lx: Lexicon) -> str:
    """`t` as two known members ('first + second'), or ''."""
    for i in range(MIN_PART, len(t) - MIN_PART + 1):
        a, b = t[:i], t[i:]
        ma = _member(a, lx, last=False)
        if not ma:
            continue
        mb = _member(b, lx, last=True)
        if mb:
            return f'{a} ({ma}) + {b} ({mb})'
    return ''


def corrections(t: str, lx: Lexicon) -> tuple:
    from rapidfuzz.distance import Levenshtein
    out = list(lx.spelling.get(t, ()))
    fixed = nasal_fixed(t)
    if fixed != t and fixed in lx.analysed:
        out.append(fixed)
    limit = 2 if len(t) >= 6 else 1
    near = []
    for q in {t, fixed}:
        for n in range(len(q) - limit, len(q) + limit + 1):
            for k in lx.by_first_len.get((q[:1], n), ()):
                d = Levenshtein.distance(q, k, score_cutoff=limit)
                if d <= limit:
                    near.append((d, -lx.known.get(k, 0), k))
    for _, _, k in sorted(set(near)):
        out.append(k)
    seen, unique = set(), []
    for k in out:
        if k not in seen and k != t:
            seen.add(k)
            unique.append(k)
    return tuple(unique[:MAX_CORRECTIONS])


# ──────────────────────────────────────────────────────────── the judge
class PaliVerdict:
    """The judge. `db_path`: DPD's database (default `dpd_db_path()`); `corpus_path`: the search
    index whose VRI, Sᵉ and Cᵉ text is the corpus (default `index.PATH`; '' for none)."""

    def __init__(self, db_path: str = None, corpus_path: str = None):
        self.lx = lexicon(db_path or dpd_db_path())
        self.corpus = corpus(corpus_path) if corpus_path != '' else {}

    def check(self, form: str, with_compound: bool = True, notation: str = 'pts') -> Verdict:
        t = normal(form, notation)
        lx, reasons = self.lx, []

        def verdict(basis, extra=()):
            return Verdict(form, t, basis in PALI_BASES, basis, tuple(reasons),
                           tuple(extra))

        if not t:
            reasons.append(Reason('empty', 'sin letras'))
            return verdict('not_pali')
        if t in lx.analysed:
            reasons.append(Reason('dictionary', f'{lx.known[t]} entradas de DPD la analizan'))
            return verdict('known')
        if with_compound and t in lx.deconstructed:
            reasons.append(Reason('deconstructor', 'DPD la descompone'))
            return verdict('known')
        eds = self.corpus.get(t)
        if eds or t in lx.edition_variant:
            if eds:
                reasons.append(Reason('corpus', 'en el texto de ' + ' '.join(sorted(eds))))
            if t in lx.edition_variant:
                reasons.append(Reason('edition-variant', 'DPD la da como lectura variante de una edición'))
            return verdict('attested')
        for alt in sorted(nasal_alternates(t)):
            if alt in lx.known or alt in self.corpus:
                reasons.append(Reason('nasal', f'la misma nasal escrita de otro modo: {alt}'))
                return verdict('variant')
        if t in lx.spelling:
            reasons.append(Reason('dpd-spelling', 'DPD la registra como error de grafía'))
        faults = phonotactic_faults(t)
        if faults:
            reasons.extend(faults)
            return verdict('not_pali', corrections(t, lx))
        d = derives(t, lx)
        if d:
            reasons.append(Reason('ending', d))
            return verdict('possible', corrections(t, lx))
        if with_compound:
            c = compound(t, lx)
            if c:
                reasons.append(Reason('compound', c))
                return verdict('possible', corrections(t, lx))
        reasons.append(Reason('nothing', 'nadie la trae y no deriva de nada conocido'))
        return verdict('no_word', corrections(t, lx))


def as_record(v: Verdict) -> dict:
    """The record `judge_pts` kept for each form (`es_pali`, `base`, `motivos`, `correcciones`)."""
    return {'es_pali': v.is_pali, 'base': v.basis,
            'motivos': [[r.kind, r.detail] for r in v.reasons],
            'correcciones': list(v.corrections)}


def main(argv: list) -> int:
    notation = 'pts'
    if '--notation' in argv:
        i = argv.index('--notation')
        notation = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]
    words = argv or sys.stdin.read().split()
    judge = PaliVerdict()
    for w in words:
        print(json.dumps({'forma': w, **as_record(judge.check(w, notation=notation))},
                         ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
