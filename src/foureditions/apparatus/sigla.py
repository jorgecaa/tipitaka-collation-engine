#!/usr/bin/env python3
# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""siglas — how a witness is written, in the four editions at once.

Jorge's scheme (2026-08-12), brought from `../SuttaCAT`. Here lives **only the
composition rule**; the table of what each siglum means is carried by each
module, because the glossary belongs to each edition and crossing them is an error this
project has documented: `yu.` is the PTS in the Thai apparatus and that siglum
does not even exist in the VRI's; `sī` is ONE palm-leaf manuscript in the
Jayanti and the whole Sinhalese manuscript tradition in the other two.

(The example that used to appear here —«`ka.` is Burmese there and Cambodian here»—
was false and was withdrawn on 2026-08-12: it means the same in both, and it was the
Thai module's gloss that was wrong. The rule holds with the
examples above, which have been checked.)

    C          the region: B/S/E/C/K/N/M
    Cᵉ         the NATIONAL edition of that region — there can only be one
    Cˢᵖ        any other witness of it: own code in superscript
    Cˢ₅        and the series index in subscript
    Bᵉ-a       its commentary, and `-ṭ` its subcommentary
    Sᵉ-p       the attested ancient reading (`porāṇapāṭha`)

What makes it work: **`ᵉ` is not a separate mark but one more value of the
superscript slot**, the one meaning «the national of this region». So
`Cᵉ` names the Buddha Jayanti and only it, and the other forty Sinhalese ones fit
without colliding or inventing letters — which was the problem that had this stuck.

**The invariant holding the nesting** (`SᵉBᵐˢ`, «the Burmese manuscripts
according to the Thai edition»): no siglum carries a capital inside and all
start with the region letter, so splitting at capitals always separates
correctly. Nineteen sigla are prefixes of another —`Cˢ` is of `Cˢʳ`, `Cˢ₁`…— and without
that invariant the nesting would be ambiguous. `split()` uses it and `check()`
verifies it; there is a test per module pinning it.
"""

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.apparatus.sigla')

from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path
import re
from typing import Optional

REGION = {
    'B': 'Birmania',
    'S': 'Tailandia (siamesa)',
    'E': 'Europa (PTS)',
    'C': 'Sri Lanka (cingalesa)',
    'K': 'Camboya (khmer)',
    'N': 'India (nāgarī)',
    'M': 'Mon (Rāmañña)',
}

# Superscript codes that mean the same in the four editions. They are
# written here and not in each table precisely so that they do not drift apart: `ᵐˢ` is
# «the manuscript tradition of this region» whether the VRI's apparatus says it
# (`sī.` → Cᵐˢ) or the Thai (`sī.` → Cᵐˢ) or the Jayanti's (`sī` → Cᵐˢ).
COMMON = {
    'ms': 'tradición manuscrita',
    'k':  'algunos manuscritos (katthaci)',
}

# Suffixes. They do not name a witness: they say which text of that witness, or of what kind
# the reading is. Same mechanism for all three.
SUFFIX = {
    'com': ('-a', 'comentario'),
    'sub': ('-ṭ', 'subcomentario'),
    'por': ('-p', 'lectura antigua atestiguada (porāṇapāṭha)'),
}

# The conjecture hangs from nobody —that is what it asserts— so it is not a suffix.
CONJECTURE = '?'
CONJECTURE_LABEL = 'lectura conjeturada como antigua (takkitapāṭho)'

# --------------------------------------------- the four this project has
# The apparatus name witnesses that for the most part we do not have; these four are
# the ones we do, the ones `collate` collates. They go in the same table as the others so
# that the cross-check includes them: if an apparatus called `Bᵉ` something other
# than what we collate under `Bᵉ`, a reader would read the same siglum with two
# senses and nothing would give it away. `test_siglas` demands it.
#
# The four are the NATIONAL edition of their region, so all four carry `ᵉ`
# and none an own code.
EDITIONS = {
    'vri': ('B', '', True, 'Chaṭṭhasaṅgāyana: la edición del Concilio Sexto'),
    'se':  ('S', '', True, 'Syāmaraṭṭha: la edición tailandesa'),
    'ke':  ('K', '', True, 'Kambūja: la edición camboyana'),
    'pts': ('E', '', True, 'Pali Text Society'),
    'bjt': ('C', '', True, 'Buddha Jayanti: la edición cingalesa'),
}

# The internal code with which CollateX identifies each witness. It is DERIVED from the
# table instead of being written apart: they were three maps of the same thing in three modules
# —`collate`, `gaia` and `tex`— and three places where they could drift apart.
# --------------------------------------------- witnesses with their own siglum
# **Outside the region grammar, on purpose** (Jorge, 2026-10-15: "Mahāsaṅgīti
# must carry Ms… yes, as is"). SuttaCentral's Mahāsaṅgīti is the fifth witness
# of the collation and is written `Ms` as is, although in this grammar `M` is the Mon region
# and superscript `ᵐˢ` the «manuscript tradition» (`Bᵐˢ`): he was warned of the resemblance and
# confirmed it. They are told apart by the `s` on the line, not superscript. It is also its internal code.
OWN = {
    'ms': ('Ms', 'Mahāsaṅgīti de SuttaCentral'),
}

INTERNAL = {c: l + 'e' for c, (l, _, _, _) in EDITIONS.items()}
INTERNAL.update({c: s for c, (s, _) in OWN.items()})
FROM_INTERNAL = {v: k for k, v in INTERNAL.items()}


def of_edition(clave: str, suffix: str = '') -> str:
    """'se' → 'Sᵉ'. Also accepts the internal code ('Se')."""
    clave = FROM_INTERNAL.get(clave, clave)
    if clave in OWN:
        if suffix:
            raise SiglumError(f'{clave}: una sigla propia no lleva sufijo; llegó {suffix!r}')
        return OWN[clave][0]
    if clave not in EDITIONS:
        raise SiglumError(f'no es una de las cotejadas: {clave!r}; '
                         f'usa {sorted(EDITIONS) + sorted(OWN)}')
    letter, code, national, _ = EDITIONS[clave]
    return compose(letter, code, national, suffix=suffix)


def name_of(clave: str) -> str:
    """'se' → 'Syāmaraṭṭha: la edición tailandesa'."""
    clave = FROM_INTERNAL.get(clave, clave)
    return OWN[clave][1] if clave in OWN else EDITIONS[clave][3]


_SUP = {'a': 'ᵃ', 'b': 'ᵇ', 'c': 'ᶜ', 'd': 'ᵈ', 'e': 'ᵉ', 'f': 'ᶠ', 'g': 'ᵍ',
        'h': 'ʰ', 'i': 'ⁱ', 'j': 'ʲ', 'k': 'ᵏ', 'l': 'ˡ', 'm': 'ᵐ', 'n': 'ⁿ',
        'o': 'ᵒ', 'p': 'ᵖ', 'r': 'ʳ', 's': 'ˢ', 't': 'ᵗ', 'u': 'ᵘ', 'v': 'ᵛ',
        'w': 'ʷ', 'x': 'ˣ', 'y': 'ʸ', 'z': 'ᶻ'}
_SUB = str.maketrans('0123456789', '₀₁₂₃₄₅₆₇₈₉')
_PART = re.compile(r'[A-Z][^A-Z]*')


class SiglumError(ValueError):
    """A siglum that cannot be composed. One is never guessed."""


def compose(letter: str, code: str = '', national: bool = False,
            index: str = '', suffix: str = '') -> str:
    """('C', 's', False, '5') → 'Cˢ₅'; ('C', '', True) → 'Cᵉ'.

    `nacional` is the national edition of that region, the one taking the `ᵉ`.
    There can only be one per region and whoever builds the table guarantees it;
    `check()` verifies it.

    **`indice` is the number the edition itself writes in the siglum, and it does not
    mean «volume»** — the source scheme calls this slot «volume» and
    for the Jayanti that is false: `sīmu1`…`sīmu11` are eleven different editions,
    with their own editor and year, not eleven volumes of one. `sīmu10` and `sīmu11` are the
    Mahāniddesa in 1916 and in 1933, and no edition has two volumes that are the
    same book. Here it is called a series index because that is the only thing that can
    be asserted without looking at the name: that the edition numbers them. What each
    one is, its name says, not its number.
    """
    if letter not in REGION:
        raise SiglumError(f'región desconocida: {letter!r}; usa {sorted(REGION)}')
    if national and code:
        raise SiglumError(
            f'{letter}: la nacional se marca con «ᵉ» y no lleva código propio; '
            f'llegó {code!r}')
    if national:
        vis = letter + (index.translate(_SUB) if index else '') + 'ᵉ'
    else:
        vis = letter + ''.join(_SUP.get(c, c) for c in code)
        vis += index.translate(_SUB)
    if suffix:
        if suffix not in SUFFIX:
            raise SiglumError(
                f'sufijo desconocido: {suffix!r}; usa {sorted(SUFFIX)}')
        vis += SUFFIX[suffix][0]
    return vis


def describe(name: str, suffix: str = '') -> str:
    """The long name accompanying the siglum, with its suffix explained."""
    return f'{name} — {SUFFIX[suffix][1]}' if suffix else name


def split(nested: str) -> tuple:
    """'SᵉBᵐˢ' → ('Sᵉ', 'Bᵐˢ'). Undoes the nesting.

    It relies on the module's invariant: no siglum carries a capital inside,
    so each capital opens a new siglum. Without it the nesting would be
    ambiguous, because there are sigla that are prefixes of others.
    """
    return tuple(_PART.findall(nested))


def check(*tablas) -> dict:
    """Takes the modules' tables and says whether the notation holds.

    Each table is `{sigla_cruda: (letra, codigo, nacional, nombre)}`. Returns
    the problems found, grouped; empty means there are none. The
    four ways of breaking it are checked, not only the duplicate:

    · two DIFFERENT witnesses with the same drawing — they would be read as one;
    · two national editions in one region — there can only be one;
    · a capital inside a siglum — it breaks `split()` and with it the
      nesting, which is where this ends up being used;
    · the same drawing meaning different things in two editions — which is the
      crossing of glossaries this project forbids, seen from the output.
    """
    drawings, doubles, malos = {}, {}, []
    for table in tablas:
        # Two nationals are counted INSIDE a table, not adding modules: the
        # same national edition legitimately appears in several apparatus, and
        # counting it there gave a false positive for each correct convergence.
        nacional_de = {}
        for cruda, (letter, code, national, name) in table.items():
            vis = compose(letter, code, national)
            if any(c.isupper() and c.isascii() for c in vis[1:]):
                malos.append(vis)
            drawings.setdefault(vis, set()).add(name)
            if national:
                nacional_de.setdefault(letter, set()).add(name)
        for letter, names in nacional_de.items():
            if len(names) > 1:
                doubles.setdefault(letter, set()).update(names)
    return {
        # The same drawing with two names: either they are two witnesses that would be read
        # as one, or it is the same witness written in two ways. Both
        # things have to be fixed, and from outside they cannot be told apart.
        'dibujo repetido': {v: sorted(n) for v, n in drawings.items()
                            if len(n) > 1},
        'dos nacionales': {l: sorted(n) for l, n in doubles.items()},
        'mayúscula dentro': sorted(set(malos)),
    }


def visual(table: dict, cruda: str, suffix: str = '',
           con_digito: bool = False) -> Optional[tuple]:
    """Resolves a raw siglum against a module's table.

    Returns `(sigla, nombre, región)` or None if that siglum names no witness —
    a qualifier, a reference to another work, something the edition does not explain.
    Returning None and not an invented siglum is half the matter: where there is
    nobody to attribute the reading to, it is not attributed.

    `con_digito` takes a final digit to the subscript (`sīmu5` → `Cˢ₅`). Only
    the Jayanti asks for it, whose `sīmu` series numbers eleven different editions; what
    identifies each one is its name, and `bjt._EXACT_NAME` carries them.
    """
    base, vol = cruda, ''
    if con_digito:
        m = re.match(r'^(.*?)(\d+)$', cruda)
        if m and m.group(1) in table:
            base, vol = m.group(1), m.group(2)
    datum = table.get(base)
    if datum is None:
        return None
    letter, code, national, name = datum
    return (compose(letter, code, national, vol, suffix),
            describe(name, suffix), REGION[letter])
