# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""Phase 3 of PLAN-concordancia-con-la-base.md: the witnesses that read the
lemma as the base at each note, **verified**, written as `concord="Ce Se"`.

    python -m foureditions.verification.concord [--marca] [--muestra N]

The collation says which collated witnesses read every word of the lemma
identically to the base by Jorge's list (`collate.same_reading`,
`Variant.concord`), and the page each was read from (`Variant.concord_page`);
`colacionada` writes both, as edition references, into the data sidecar
(`informes/notas-del-xml.json`, key `concuerda`). Nothing of it is in the XML
until this module marks it.

Each such witness is a claim of class `concuerda`: «at this note, the witness
reads the lemma». Three routes, those of a reading turned round (the claimed
reading is the lemma; the competing hypotheses are the other readings of the
note, or the lemma with the addition, or nothing for a silence):

  letras   «previous + lemma + next», letters run together, is on the page.
  orden    the VRI span and the page aligned word by word; at the site, between the
           lemma's aligned neighbours, a run of whole witness words is the lemma by
           Jorge's list (`LEMMA_ONLY_ORDER`, 2026-11-25: the route judges the lemma
           only; before, the whole stretch had to be the VRI's letter for letter,
           and a varying neighbouring word made it fail). `EXCEPTIONS` names the
           witnesses that read the VRI's words there and cut them otherwise.
  general  `verify.decide`: the passage found by context, the lemma fits it
           better than every competing reading.

Two of three: the witness enters `concord`. Measured before use against
fabricated truth (`research/precision/concord_bench.py`, whole-page search as
`verify` does it today, `AT_SITE = False`): 96.5 % of true concordant witnesses
pass (90.2 % with the order route on the whole stretch), 5 of 12 false ones,
0.2 % of a negative control (the lemma respelled). A second control — the lemma
repeated elsewhere on the page and the witness reading otherwise at its own
site — passes 15.8 % (15.4 % before): the letters and general routes find it in
the other repetition.

A witness not demonstrated is simply not written: it is information that is
missing, not a claim set aside. This class does not enter the filter rounds,
`CONCORDANCIA.tsv`, `agree3`/`agree2` nor `REVISION-MANUAL.tsv`. Removing the
attribute gives the XML back as it was.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.verification.concord')

from foureditions.config.runtime import workers

import collections
import os
import re
import sys

ATTRIBUTE = 'concord'
#: the base reads its own lemma: `Be` heads `concord` in every note, so that the note says something
#: of each of the six editions (Jorge, 2026-11-27: «deja Be, es importante que esté»; «yo quiero que
#: las que no salgan, salgan y digan algo»). It is not a claim: it is not verified nor counted.
BASE = 'Be'
_ATTRIBUTE = re.compile(r' concord="[^"]*"')
_AFTER = re.compile(r'( agree2="[^"]*")')
_KINDS = ('lectura', 'omisión', 'adición (inserts X)')


def population(notes: dict = None) -> list:
    """The `concuerda` claims of the current XML: one per note and witness the
    collation gives as concordant, built from the note's own claims (its site,
    its VRI words, its file) and the sidecar's references."""
    from foureditions.verification import verify as ve
    notes = notes if notes is not None else ve._notes()
    by_note = collections.OrderedDict()
    for p in ve.claims():
        if p.get('dentro') is not None:
            continue                       # a subsegment's clause: not the note's lemma
        by_note.setdefault((p['archivo'], p['_ini']), []).append(p)
    out = []
    for (_, _), ps in by_note.items():
        p0 = ps[0]
        entry = notes.get(f"{p0['unidad']}|{p0['nota']}") or {}
        if entry.get('pe'):
            continue
        rivals = []
        for p in ps:
            if p['aparato'] or p['clase'] not in _KINDS:
                continue
            text = p.get('lectura') or ve._reading(p['clausula'])
            rivals.append((p['clase'], ve.letters(text)))
        for sig, refs in sorted((entry.get('concuerda') or {}).items()):
            if not refs.get(sig):
                continue
            q = ve.Claim(p0)
            q.update({'edicion': sig, 'sigla': sig, 'aparato': False,
                      'clase': 'concuerda', 'clausula': '', 'lectura': None,
                      'referencias': dict(refs), 'rivales': rivals})
            out.append(q)
    return out


#: **The order route judges the lemma only** (PLAN-concordancia-con-la-base.md, «la ruta de
#: orden mira solo el lema», 2026-11-25). Off, the route asks the witness's stretch between the
#: lemma's aligned neighbours to be, letter for letter, the VRI's (`verify.order_route`): any
#: neighbouring word that varies makes it fail, though the claim is about the lemma alone. On, it
#: asks for a run of WHOLE witness words in that stretch that is the lemma by Jorge's list
#: (`collate.same_reading`). Measured the same day on the bench (`concord_bench`) and on the
#: corpus (`research/precision/concord_lost.py`), and on since then; the claims it loses are
#: `EXCEPTIONS`.
LEMMA_ONLY_ORDER = True
LONGER_RUN = 2       # witness words beyond the lemma's own count a run may have (division)


def _lemma_at_site(B: list, ia: int, ip: int, Bp: list, T: list, Tl: list, sig: str):
    """True when a run of whole witness words between the lemma's aligned neighbours reads
    the lemma by Jorge's list; False when not; None without aligned neighbours."""
    from foureditions.alignment import collate as co
    from foureditions.verification import verify as ve
    mapa = ve._mapping(tuple(B), tuple(Tl))
    left = next((i for i in range(ia - 1, max(-1, ia - 1 - ve.NEIGHBORS), -1) if i in mapa), None)
    right = next((i for i in range(ip, min(len(B), ip + ve.NEIGHBORS)) if i in mapa), None)
    if left is None or right is None:
        return None
    W = list(T[mapa[left] + 1:mapa[right]])
    lemma = ' '.join(Bp[ia:ip])
    for i in range(len(W)):
        for k in range(1, ip - ia + LONGER_RUN + 1):
            if i + k > len(W):
                break
            if co.same_reading(' '.join(W[i:i + k]), lemma, sig):
                return True
    return False


#: **Exceptions of the order route** (2026-11-25, Jorge: «las reglas generales no deben torcerse
#: por casos borde. es mejor tratar esos casos como excepciones»). The route asks for the lemma as
#: WHOLE witness words; these witnesses read the VRI's words at the note's site by Jorge's list
#: and only cut them otherwise: the lemma joined to a neighbour, a compound the VRI writes whole.
#: Per (file, witness): (site, the lemma, what the witness reads between the lemma's aligned
#: neighbours, how it cuts it), read case by case (`research/precision/concord_lost.py`). The
#: site is the claim's `_wi`, the number of VRI words before the note. Such a witness enters
#: `concord` whatever the routes say. If the lemma no longer stands there (the VRI changed) the
#: entry is not applied and `run` says so. Add an entry for a new case; no rule is involved.
#: The reason is one, by comparison only: «división pura» (103). The witness's stretch is the
#: VRI's reading by Jorge's list, but the lemma is not a run of WHOLE witness words: it is joined
#: to a neighbour (`hetū` / Sᵉ `nahetū`), or a compound the VRI writes whole is in parts
#: (`…atthiavigatanti` / Cᵉ `…atthi avigatanti`); AN 6.44 Kᵉ `imañhānanda` for `imaṃ hānanda`.
#: Later the same day 74 of the first 177 left the table: they pass by the routes since Jorge's
#: list is applied as it is written (`collate.same_reading`: pure division is asked first; `ñh`
#: is `ṃh`, the documented sandhi of the niggahīta before `h` — Jorge: «evañhi = evaṃ hi»).
EXCEPTIONS = {
    ('abh01m', 'Se'): [
        (37068, 'hetū', 'nahetū', 'división pura'),
    ],
    ('abh02m', 'Ce'): [
        (64789, 'cetokhilā', 'pañcacetokhilā', 'división pura'),
    ],
    ('abh03m1', 'Ce'): [
        (2402, 'hetū', 'hetūceva', 'división pura'),
    ],
    ('abh03m10', 'Se'): [
        (48543, 'naviññeyyo', 'kenacinaviññeyyo', 'división pura'),
    ],
    ('abh03m11', 'Ce'): [
        (36587, 'naanidassanasappaṭigho naappītiko',
         'na anidassana sappaṭigho na appītiko', 'división pura'),
    ],
    ('abh03m11', 'Se'): [
        (4806, 'sahetukañca', 'hetuñcevasahetukañca', 'división pura'),
        (6094, 'nadassanena', 'nadassanenapahātabbo', 'división pura'),
        (27083, 'sampayuttaṃ', 'adukkhamasukhāyavedanāyasampayuttaṃ', 'división pura'),
        (33423, 'nadassanena', 'nadassanenapahātabbaṃ', 'división pura'),
        (33445, 'nadassanena', 'nadassanenapahātabbaṃ', 'división pura'),
        (40091, 'nadassanena', 'nadassanenapahātabbaṃ', 'división pura'),
        (54081, 'naviññeyyo', 'kenacinaviññeyyo', 'división pura'),
    ],
    ('abh03m3', 'Ce'): [
        (14783, 'sattakkhattuparamo', 'ekadesaṃsattakkhattuparamo', 'división pura'),
    ],
    ('abh03m7', 'Ce'): [
        (24408, 'hetusahajātaaññamaññanissayaatthiavigatanti',
         'hetu sahajāta aññamañña nissaya atthi avigatanti', 'división pura'),
        (24528, 'adhipatinissayavippayuttaatthiavigatanti',
         'adhipati nissaya vippayutta atthi avigatanti', 'división pura'),
        (24535, 'adhipatiārammaṇanissayaupanissayapurejātavippayuttaatthiavigatanti',
         'adhipati ārammaṇa nissaya upanissaya purejāta vippayutta atthi avigatanti', 'división pura'),
        (24682, 'sahajātaaññamaññanissayavippayuttaatthiavigatanti',
         'sahajāta aññamañña nissaya vippayutta atthi avigatanti', 'división pura'),
        (24791, 'nissayaindriyavippayuttaatthiavigatanti',
         'nissaya indriya vippayutta atthi avigatanti', 'división pura'),
        (24800, 'nissayapurejātaindriyavippayuttaatthiavigatanti',
         'nissaya purejāta indriya vippayutta atthi avigatanti', 'división pura'),
        (24812, 'nissayasahajātaaññamaññavippayuttaatthiavigatanti',
         'nissaya sahajāta aññamañña vippayutta atthi avigatanti', 'división pura'),
        (24967, 'kammaanantarasamanantaraupanissaya natthivigatanti',
         'kamma anantara samanantara upanissaya natthi vigatanti', 'división pura'),
        (24976, 'kammasahajātanissayaāhāravippayuttaatthiavigatanti',
         'kamma sahajāta nissaya āhāra vippayutta atthi avigatanti', 'división pura'),
        (25067, 'āhārasahajātanissayavippayuttaatthiavigatanti',
         'āhāra sahajāta nissaya vippayutta atthi avigatanti', 'división pura'),
        (25078, 'āhārasahajātaaññamaññanissayavipākavippayuttaatthiavigatanti',
         'āhāra sahajāta aññamañña nissaya vipāka vippayutta atthi avigatanti', 'división pura'),
        (25088, 'āhārasahajātanissayakammavippayuttaatthiavigatanti',
         'āhāra sahajāta nissaya kamma vippayutta atthi avigatanti', 'división pura'),
        (25175, 'indriyanissayavippayuttaatthiavigatanti',
         'indriya nissaya vippayutta atthi avigatanti', 'división pura'),
        (25384, 'jhānasahajātanissayavippayuttaatthiavigatanti',
         'jhāna sahajāta nissaya vippayutta atthi avigatanti', 'división pura'),
        (25608, 'maggahetusahajātaaññamaññanissayavipākaindriyavippayuttaatthiavigatanti',
         'magga hetu sahajāta aññamañña nissaya vipāka indriya vippayutta atthi avigatanti', 'división pura'),
        (25707, 'vippayuttanissayaindriyaatthiavigatanti',
         'vippayutta nissaya indriya atthi avigatanti', 'división pura'),
        (25718, 'vippayuttanissayapurejātaindriyaatthiavigatanti',
         'vippayutta nissaya purejāta indriya atthi avigatanti', 'división pura'),
        (25792, 'atthinissayaindriyavippayuttaavigatanti',
         'atthi nissaya indriya vippayutta avigatanti', 'división pura'),
        (25809, 'atthinissayapurejātaindriyavippayuttaavigatanti',
         'atthi nissaya purejāta indriya vippayutta avigatanti', 'división pura'),
        (25820, 'atthisahajātaaññamaññanissayavippayuttaavigatanti',
         'atthi sahajāta aññamañña nissaya vippayutta avigatanti', 'división pura'),
        (45553, 'adhipatihetusahajātaaññamaññanissayavipākaindriyamaggasampayuttaatthiavigatanti',
         'adhipati hetu sahajāta aññamañña nissaya vipāka indriya magga sampayutta atthi avigatanti', 'división pura'),
        (45611, 'nissayasahajātaaññamaññavipākasampayuttaatthiavigatanti',
         'nissaya sahajāta aññamañña vipāka sampayutta atthi avigatanti', 'división pura'),
        (45640, 'upanissayaanantarasamanantarakammanatthivigatanti',
         'upanissaya anantara samanantara kamma natthi vigatanti', 'división pura'),
        (45688, 'kammaanantarasamanantaraupanissayanatthivigatanti',
         'kamma anantara samanantara upanissaya natthi vigatanti', 'división pura'),
        (45746, 'āhārasahajātaaññamaññanissayakammavipākasampayuttaatthiavigatanti',
         'āhāra sahajāta aññamañña nissaya kamma vipāka sampayutta atthi avigatanti', 'división pura'),
        (45810, 'indriyahetusahajātaaññamaññanissayavipākamaggasampayuttaatthiavigatanti',
         'indriya hetu sahajāta aññamañña nissaya vipāka magga sampayutta atthi avigatanti', 'división pura'),
        (63426, 'hetusahajātaaññamaññanissayaatthiavigatanti',
         'hetu sahajāta aññamañña nissaya atthi avigatanti', 'división pura'),
        (63430, 'hetusahajātanissayavippayuttaatthiavigatanti',
         'hetu sahajāta nissaya vippayutta atthi avigatanti', 'división pura'),
    ],
    ('abh03m8', 'Se'): [
        (23145, 'nabhāvanāya pahātabbo', 'nevadassanenanabhāvanāyapahātabbo', 'división pura'),
        (23203, 'nabhāvanāya pahātabbo', 'nevadassanenanabhāvanāyapahātabbo', 'división pura'),
        (23368, 'nabhāvanāya pahātabbo', 'nevadassanenanabhāvanāyapahātabbo', 'división pura'),
    ],
    ('s0102m', 'Ee'): [
        (49034, 'evaṃrajanīyo evaṅkamanīyo evaṃmadanīyo evaṃbandhanīyo evaṃmucchanīyoti',
         'evaṃ rajanīyo evaṃ kamanīyo evaṃ madanīyo evaṃ bandhanīyo evaṃ mucchanīyo ti', 'división pura'),
    ],
    ('s0103m', 'Ce'): [
        (40490, 'seyyathidaṃ', 'anussaratiseyyathidaṃ', 'división pura'),
    ],
    ('s0103m', 'Ee'): [
        (24197, 'kariya', 'kariyasukhāni', 'división pura'),
    ],
    ('s0201m', 'Ke'): [
        (65396, 'kiñci', 'yaṅkiñci', 'división pura'),
    ],
    ('s0202m', 'Ce'): [
        (7934, 'karitvā', 'manasikaritvā', 'división pura'),
        (74189, 'janikāmātu', 'janikāmātumātā', 'división pura'),
    ],
    ('s0203m', 'Ke'): [
        (36850, 'hāvuso', 'tenahāvuso', 'división pura'),
        (60040, 'ca', 'apica', 'división pura'),
    ],
    ('s0203m', 'Se'): [
        (36850, 'hāvuso', 'tenahāvuso', 'división pura'),
        (60040, 'ca', 'apica', 'división pura'),
    ],
    ('s0301m', 'Ce'): [
        (15400, 'baddhagū', 'baddhagūti', 'división pura'),
    ],
    ('s0302m', 'Ce'): [
        (35895, 'maññasi', 'kimmaññasi', 'división pura'),
    ],
    ('s0303m', 'Ee'): [
        (32426, 'vilāpo', 'musāvilāpo', 'división pura'),
    ],
    ('s0303m', 'Ke'): [
        (20061, 'ce', 'jīvitapariyantikañce', 'división pura'),
    ],
    ('s0303m', 'Ms'): [
        (20061, 'ce', 'jīvitapariyantikañce', 'división pura'),
    ],
    ('s0303m', 'Se'): [
        (20061, 'ce', 'jīvitapariyantikañce', 'división pura'),
    ],
    ('s0304m', 'Ke'): [
        (62081, 'te', 'tetaṃ', 'división pura'),
    ],
    ('s0305m', 'Ce'): [
        (64475, 'paṭipadāti', 'dukkhanirodhagāminīpaṭipadāti', 'división pura'),
    ],
    ('s0305m', 'Ke'): [
        (60976, 'paṭipadāti', 'dukkhanirodhagāminīpaṭipadāti', 'división pura'),
        (61248, 'paṭipadāti', 'dukkhanirodhagāminīpaṭipadāti', 'división pura'),
        (63777, 'paṭipadāti', 'dukkhanirodhagāminīpaṭipadāti', 'división pura'),
        (63921, 'paṭipadāti', 'dukkhanirodhagāminīpaṭipadāti', 'división pura'),
        (64475, 'paṭipadāti', 'dukkhanirodhagāminīpaṭipadāti', 'división pura'),
        (66979, 'paṭipadāti', 'dukkhanirodhagāminīpaṭipadāti', 'división pura'),
    ],
    ('s0305m', 'Ms'): [
        (30174, 'sammadaññā', 'sammadaññāvimuttoti', 'división pura'),
    ],
    ('s0403m1', 'Ee'): [
        (34824, 'kiṇantipi vikkiṇantipi sampiyenapi',
         'kiṇanti pi vikkiṇanti pi sampiyena pi', 'división pura'),
    ],
    ('s0403m1', 'Ke'): [
        (920, 'dāni', 'attaguttodāni', 'división pura'),
    ],
    ('s0403m2', 'Ke'): [
        (11330, 'hānanda', 'imañhānanda', 'división pura'),
    ],
    ('s0403m3', 'Ke'): [
        (14488, 'kāci', 'yākāci', 'división pura'),
        (18330, 'khvassa', 'athakhvassa', 'división pura'),
        (18357, 'khvassa', 'athakhvassa', 'división pura'),
    ],
    ('s0403m3', 'Se'): [
        (14488, 'kāci', 'yākāci', 'división pura'),
        (18330, 'khvassa', 'athakhvassa', 'división pura'),
        (18357, 'khvassa', 'athakhvassa', 'división pura'),
    ],
    ('s0404m1', 'Se'): [
        (29015, 'pana', 'paname', 'división pura'),
        (29063, 'pana', 'paname', 'división pura'),
    ],
    ('s0506m', 'Ce'): [
        (11316, 'nidha', 'konidha', 'división pura'),
    ],
    ('s0506m', 'Ee'): [
        (2718, 'tatthevantaradhāyathāti', 'tatth ev antaradhāyathā ti', 'división pura'),
    ],
    ('s0508m', 'Se'): [
        (1725, 'asīti', 'asītivassakoṭiyo', 'división pura'),
    ],
    ('s0509m', 'Ke'): [
        (1665, 'vīthi', 'vīthisaṅkārakūṭesu', 'división pura'),
    ],
    ('s0509m', 'Se'): [
        (1665, 'vīthi', 'vīthisaṅkārakūṭesu', 'división pura'),
    ],
    ('s0510m1', 'Ce'): [
        (38160, 'hevaṃ', 'nahevaṃ', 'división pura'),
    ],
    ('s0510m2', 'Ee'): [
        (20777, 'mamaṃ', 'ārammaṇaṃmamaṃ', 'división pura'),
    ],
    ('s0513m', 'Ce'): [
        (27673, 'mayha', 'mayhakāmāhi', 'división pura'),
        (30072, 'santike', 'devānasantike', 'división pura'),
        (36670, 'mabhisaṅgaṃ', 'rocayamabhisaṅgaṃ', 'división pura'),
    ],
    ('s0513m', 'Ee'): [
        (25889, 'se', 'tad āhu ariyāse', 'división pura'),
    ],
    ('s0514m', 'Ce'): [
        (503, 'samaṇa', 'samaṇabrāhmaṇesu', 'división pura'),
        (34919, 'dvāraṃ', 'labhedvāraṃ', 'división pura'),
    ],
    ('s0515m', 'Ce'): [
        (43689, 'paṭibhānaṃ', 'sayampaṭibhānaṃ', 'división pura'),
    ],
    ('s0517m', 'Ee'): [
        (10251, 'vuṭṭhānavivaṭṭane', 'bahiddhāvuṭṭhānavivaṭṭane', 'división pura'),
    ],
    ('s0517m', 'Ke'): [
        (10251, 'vuṭṭhānavivaṭṭane', 'bahiddhāvuṭṭhānavivaṭṭane', 'división pura'),
    ],
    ('s0517m', 'Se'): [
        (10251, 'vuṭṭhānavivaṭṭane', 'bahiddhāvuṭṭhānavivaṭṭane', 'división pura'),
    ],
    ('s0519m', 'Ee'): [
        (9022, 'otaraṇo', 'otaraṇohāro', 'división pura'),
        (11473, 'samāropano', 'samāropanohāro', 'división pura'),
    ],
    ('vin01m', 'Ce'): [
        (59334, 'negamassa', 'ajjanegamassa', 'división pura'),
    ],
    ('vin02m3', 'Ke'): [
        (67458, 'bhedā', 'rājibhedā', 'división pura'),
    ],
    ('vin02m3', 'Se'): [
        (67458, 'bhedā', 'rājibhedā', 'división pura'),
        (86678, 'vatthuvinicchayā', 'bālāvatthuvinicchayā', 'división pura'),
    ],
}


def excepcion(p: dict) -> str:
    """How the witness cuts the words when the claim is one of `EXCEPTIONS`, else ''."""
    for wi, lemma, _, how in EXCEPTIONS.get((p['archivo'], p['edicion']), ()):
        if wi == p['_wi'] and ' '.join(p['_W'][wi - len(lemma.split()):wi]) == lemma:
            return how
    return ''


def judge(Bp: list, ia: int, ip: int, T: list, chain: str, marks, ahead: str, behind: str,
          alts: set, sig: str, lemma_only: bool = None) -> dict:
    """The three routes on given texts: `Bp` the VRI words, the lemma `Bp[ia:ip]`; `T` the
    witness words and `chain` their letters run together; `ahead`/`behind` the VRI letters on
    each side; `alts` the competing readings in letters. The same code for the real pages
    (`routes`) and for the fabricated witnesses of `concord_bench`."""
    from foureditions.verification import verify as ve
    lemma_only = LEMMA_ONLY_ORDER if lemma_only is None else lemma_only
    B = [ve.letters(w) for w in Bp]
    lemma = ''.join(B[ia:ip])
    Tl = [ve.letters(w) for w in T]
    letras = (B[ia - 1] + lemma + B[ip]) in chain
    if lemma_only:
        orden = _lemma_at_site(B, ia, ip, Bp, T, Tl, sig) is True
    else:
        orden = ve.order_route(B, ia, ip, lemma, Tl) is True
    alts = (set(alts) - {lemma}) or {''}
    try:
        general = all(ve.decide('lectura', ahead, o, lemma, behind, chain, marks) for o in alts)
    except Exception:
        general = False
    return {'letras': bool(letras), 'orden': bool(orden), 'general': bool(general)}


def inputs(p: dict):
    """What `judge` is given for a claim, or None when there is no page, lemma or
    neighbouring word to judge it by."""
    from foureditions.verification import verify as ve
    sig = p['edicion']
    ref = p['referencias'].get(sig)
    if not ref:
        return None
    try:
        chain, marks, _, T = ve._page(sig, p['nikaya'], p['unidad'], ref)
    except Exception:                      # an unreadable page
        return None
    if not T:
        return None
    Bp, ia, ip = ve.tramo(p)
    if ia < 1 or ip >= len(Bp) or ia >= ip:
        return None
    lemma = ''.join(ve.letters(w) for w in Bp[ia:ip])
    if not lemma:
        return None
    before = p['_antes']
    n = ip - ia
    ahead = ve.letters(''.join(before[:len(before) - n]))
    behind = ve.letters(''.join(p['_despues']))
    alts = set()
    for kind, text in p.get('rivales') or ():
        # an addition claims «lemma + X»; a silence, nothing; a reading, its text
        alts.add(lemma + text if kind == 'adición (inserts X)' else
                 '' if kind == 'omisión' else text)
    return Bp, ia, ip, T, chain, marks, ahead, behind, alts, sig


def routes(p: dict, lemma_only: bool = None):
    """What each route says of «the witness reads the lemma here», or None
    when there is no page, lemma or neighbouring word to judge it by."""
    x = inputs(p)
    return None if x is None else judge(*x, lemma_only=lemma_only)


def verdict(p: dict) -> tuple:
    """`(passes?, what carried it)`: the number of accepting routes, two of three
    needed; `'excepción'` for a claim of `EXCEPTIONS`; `'candidata'` for a claim the
    letter-for-letter order route would carry and the lemma-only one does not — a case
    for `EXCEPTIONS` that is not one yet, which `run` counts; `0` with nothing to
    judge it by."""
    x = excepcion(p)
    if x:
        return True, 'excepción'
    y = inputs(p)
    if y is None:
        return False, 0
    r = judge(*y)
    n = sum(r.values())
    if n >= 2:
        return True, n
    if LEMMA_ONLY_ORDER and not r['orden'] and sum(judge(*y, lemma_only=False).values()) >= 2:
        return False, 'candidata'
    return False, n


def _lema(p: dict) -> str:
    """The claim's lemma: the VRI words the note is about."""
    from foureditions.verification import verify as ve
    Bp, ia, ip = ve.tramo(p)
    return ' '.join(Bp[ia:ip])


def _clave(si: bool, n) -> str:
    """The `por testigo` key of a verdict: `entra`, `excepción`, `candidata` or `N ruta(s)`."""
    if n in ('excepción', 'candidata'):
        return n
    return 'entra' if si else f'{n} ruta(s)'


_TASKS: dict = {}


def _of_file(file: str) -> tuple:
    return file, [verdict(p) for p in _TASKS[file]]


def verdicts(pop: list, cores: int = None) -> list:
    """`verdict` of each claim, in order; one file per task across the cores
    (forked: the population is inherited, only the results come back)."""
    by_file = collections.OrderedDict()
    for n, p in enumerate(pop):
        by_file.setdefault(p['archivo'], []).append(n)
    global _TASKS
    _TASKS = {f: [pop[n] for n in ns] for f, ns in by_file.items()}
    out = [None] * len(pop)
    try:
        cores = min(len(by_file), cores or workers())
        files = sorted(by_file, key=lambda f: -len(by_file[f]))
        if cores > 1:
            import concurrent.futures
            import multiprocessing
            with concurrent.futures.ProcessPoolExecutor(
                    cores, mp_context=multiprocessing.get_context('fork')) as pool:
                done = list(pool.map(_of_file, files))
        else:
            done = [_of_file(f) for f in files]
    finally:
        _TASKS = {}
    for file, vs in done:
        for n, v in zip(by_file[file], vs):
            out[n] = v
    return out


def concord_value(witnesses) -> str:
    """The value of `concord`: the base first, then the verified witnesses in their order."""
    return ' '.join([BASE] + [w for w in witnesses if w != BASE])


def with_concord(attributes: str, value: str) -> str:
    """Note attributes with `concord="…"` after `agree2` (or at the end),
    replacing an old one; none when no witness is demonstrated."""
    attributes = _ATTRIBUTE.sub('', attributes)
    if not value:
        return attributes
    new = f' {ATTRIBUTE}="{value}"'
    if _AFTER.search(attributes):
        return _AFTER.sub(lambda m: m.group(1) + new, attributes, count=1)
    return attributes + new


def mark(pop: list, vs: list) -> dict:
    """Write `concord` on every note of the XML from the verdicts. Before
    writing a file, check that removing our notes gives the same text, that
    only the `concord` attribute changed, and that the XML is well formed."""
    import xml.etree.ElementTree as ET
    from foureditions.apparatus import xml_notes
    from foureditions.verification import verify as ve
    por = collections.defaultdict(lambda: collections.defaultdict(list))
    for p, (si, _) in zip(pop, vs):
        if si:
            por[p['archivo']][p['_ini']].append(p['edicion'])
    counts = collections.Counter()
    for name in xml_notes.archivos():
        file = name[:-len('.mul.xml')]
        path = os.path.join(xml_notes.XML, name)
        with open(path, encoding='utf-16') as fh:
            order = {m.start(): k for k, m in enumerate(
                m for m in xml_notes._NOTE.finditer(fh.read()) if not m.group(1))}
        value = {order[s]: ' '.join(sorted(set(ws))) for s, ws in por.get(file, {}).items()}
        with open(path, encoding='utf-16', newline='') as fh:
            raw = fh.read()
        k = -1

        def put(m):
            nonlocal k
            if m.group(1):
                return m.group(0)
            k += 1
            v = concord_value(value.get(k, '').split())
            if v != BASE:
                counts['notas con concord'] += 1
                counts['testigos en concord'] += len(v.split())
            opening = f'<note type="collation"{m.group(2)}>'
            whole = m.group(0)
            assert whole.startswith(opening), whole[:80]
            return f'<note type="collation"{with_concord(m.group(2), v)}>' + whole[len(opening):]
        new = xml_notes._NOTE.sub(put, raw)
        if k + 1 != len(order) or _ATTRIBUTE.sub('', new) != _ATTRIBUTE.sub('', raw):
            raise SystemExit(f'{file}: al marcar `concord` cambiaría algo más que el '
                             'atributo; no se escribe')
        if new == raw:
            continue
        ET.fromstring(new.encode('utf-16'))
        with open(path, 'w', encoding='utf-16', newline='') as fh:
            fh.write(new)
        counts['archivos escritos'] += 1
    ve._index.cache_clear()
    ve._FILE_CLAIMS.clear()
    return dict(counts)


def run(write: bool = True, sample: int = None, cores: int = None) -> dict:
    """Build, verify and (with `write`) mark. Returns the counts."""
    import random
    import time
    t0 = time.time()
    pop = population()
    if sample:
        pop = random.Random(20261125).sample(pop, min(sample, len(pop)))
    vs = verdicts(pop, cores)
    by = collections.Counter()
    usadas, candidatas = set(), []
    for p, (si, n) in zip(pop, vs):
        if si and n == 'excepción':
            usadas.add((p['archivo'], p['edicion'], p['_wi']))
        by[(p['edicion'], _clave(si, n))] += 1
        if n == 'candidata':
            candidatas.append(f"{p['unidad']}|{p['nota']} {p['edicion']} {_lema(p)}")
    out = {'afirmaciones concuerda': len(pop), 'entran': sum(si for si, _ in vs),
           'por testigo': {f'{e} {k}': c for (e, k), c in sorted(by.items())},
           'segundos de verificación': round(time.time() - t0)}
    if candidatas:          # cases for `EXCEPTIONS` that are not ones yet: read them, then add
        out['candidatas a excepción'] = len(candidatas)
        out['candidatas (las primeras 50)'] = candidatas[:50]
    if not sample:          # an exception without its claim today, or with the VRI changed
        out['excepciones sin uso'] = [
            f'{f} {sig} {wi}' for (f, sig), es in sorted(EXCEPTIONS.items())
            for wi, *_ in es if (f, sig, wi) not in usadas]
    if write and not sample:
        out.update(mark(pop, vs))
    return out


def _run_as_main():
    import json
    argv = sys.argv[1:]
    sample = int(argv[argv.index('--sample') + 1]) if '--sample' in argv else None
    print(json.dumps(run(write='--mark' in argv, sample=sample), ensure_ascii=False, indent=1))


if __name__ == '__main__':
    _run_as_main()
