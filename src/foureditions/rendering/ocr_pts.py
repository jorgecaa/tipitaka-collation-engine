#!/usr/bin/env python3
"""ocr_pts — what the PRINTED BOOK of the PTS says on a page, read from the
scan with Mistral's OCR and **frozen** in `ocr-pts/`.

    python3 ocr_pts.py "MN I" 4 26 30         # those printed pages
    python3 ocr_pts.py "MN I" 4 --de-nuevo    # even if already saved

Why it exists (Jorge, 2026-10-11): what is collated of the PTS must be
provable with the scan beside it, and the digital base is not the book —it carries in
braces corrected forms the book does not print (`pts._LLAVE`)—. The scans
are in `SCANS`; the OCR reads them more cheaply than looking at them one by one.

With the same rule as DeepSeek's API (`CLAUDE.md`):

- **Off the path.** This is launched by hand. What it returns is saved in
  `ocr-pts/<volume>.json` —model, date, resolution, file, PDF page—
  and whoever uses it reads that JSON, never the API.
- **Never a verdict.** It is one more reading, and it is scored against what is known
  before believing it: `PILOT` are words read by eye on the scan.
- **The key goes in the environment** (`MISTRAL_API_KEY`), never in the repository.
- And the pages **leave home**: they are books in the public domain, but they leave.
"""
from __future__ import annotations
from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import base64
import datetime
import json
import os
import subprocess
import sys
import tempfile

ROOT = workspace_root()
TARGET = project_path('ocr-pts')
SCANS = resource_path('pts_scans', '~/PaliTexts/Edición Pali Text Society (PTS)')
MODEL = 'mistral-ocr-latest'
POINTS = 200            # resolution at which the page is extracted from the PDF

#: volume → (file, how much has to be added to the printed page to get the
#: PDF's). Only those checked: the offset is looked at page by page.
VOLUMES = {
    # Printed page 1 of each PDF was given by Jorge (2026-10-11), looking at the
    # books: the offset is that page minus one. Checked with the OCR only
    # that of MN I (with offset 0 pages 20, 25, 30… came out).
    'DN I': ('Digha Nikaya/The Dīgha Nikāya, Vol. 1 (PALI) - T.W.R. Davids et col., '
             'PTS,London-1890 (272p).pdf', 10),
    'DN II': ('Digha Nikaya/The Dīgha Nikāya, Vol. 2 (PALI) - T.W.R. Davids et col., '
              'PTS,London-1903 (396p).pdf', 9),
    'DN III': ('Digha Nikaya/PTS-Digha-Nikaya-Vol-III-Carpenter-1910.pdf', 4),
    'MN I': ('Majjhima Nikaya/PTS-Majjhima-Nikaya-Vol-I-Trenckner-1888.pdf', 6),
    'SN II': ('Samyutta Nikaya/PTS-Samyutta-Nikaya-Vol-2-Feer-1888.pdf', 12),
    'SN III': ('Samyutta Nikaya/PTS-Samyutta-Nikaya-Vol-3-Feer-1890.pdf', 12),
    # Feer's of 1894, which is the one the digital base follows; the one in the
    # scans folder (`SNIVcorrected.pdf`) is the edition revised by Jackson, and it is
    # text: it needs no OCR. The Google Books scan
    # (`samyuttanikaya4-old-best.pdf`) carries all pages 1–403.
    'SN IV': ('Samyutta Nikaya/samyuttanikaya4-old-best.pdf', 11),
    'SN V': ('Samyutta Nikaya/PTS-Samyutta-Nikaya-Vol-5-Feer-1898.pdf', 9),
    'AN I': ('Anguttara Nikaya/PTS-Anguttara-Nikaya-part-I-Morris-1885.pdf', 11),
    'AN II': ('Anguttara Nikaya/PTS-Anguttara-Nikaya-part-II-Morris-1888.pdf', 6),
    'AN III': ('Anguttara Nikaya/PTS-Anguttara-Nikaya-part-III-Hardy-1895.pdf', 7),
    'AN IV': ('Anguttara Nikaya/PTS-Anguttara-Nikaya-part-IV-Hardy-1899.pdf', 7),
    'AN V': ('Anguttara Nikaya/PTS-Anguttara-Nikaya-part-V-Hardy1900.pdf', 13),
    # the Dhammapada of Hinüber–Norman (1995), which Jorge left in the root of the
    # project. Printed page 1 is PDF 15 and 115 is 129: offset
    # 14, checked at both ends (2026-10-21). The scan ends at
    # 115; GRETIL's pages 116–120 have no scan.
    'Dhp': (project_path('Dhammapada-ed-PTS.pdf'), 14),
}

#: Volumes whose offset is not a single one: `(file, offset, first printed page
#: of the stretch)`. The Saṃyutta I scan repeats a pair of pages twice
#: (70–71, PDF 83–86, and 234–235, PDF 249–252): the offset is 13,
#: from 72 it is 15 and from 236 it is 17 (seen 2026-10-11 checking the
#: links: «200» opened 198).
#: Majjhima II and III come in parts. Where the text of each starts was given by Jorge; which
#: printed number it carries was read with the OCR (2026-10-11: part 2 of II
#: starts at 145, those of III at 125 and 221).
PARTS = {
    'SN I': (('Samyutta Nikaya/PTS-Samyutta-Nikaya-Vol-1-Feer-1884.pdf', 13, 1),
             ('Samyutta Nikaya/PTS-Samyutta-Nikaya-Vol-1-Feer-1884.pdf', 15, 72),
             ('Samyutta Nikaya/PTS-Samyutta-Nikaya-Vol-1-Feer-1884.pdf', 17, 236)),
    'MN II': (('Majjhima Nikaya/PTS-Majjhima-Nikaya-Vol-II-part-1-Chalmers-1896.pdf', 2, 1),
              ('Majjhima Nikaya/PTS-Majjhima-Nikaya-Vol-II-part-2-Chalmers-1898.pdf', -142, 145)),
    'MN III': (('Majjhima Nikaya/PTS-Majjhima-Nikaya-Vol-III-part-1-Chalmers-1899.pdf', 4, 1),
               ('Majjhima Nikaya/PTS-Majjhima-Nikaya-Vol-III-part-2-Chalmers-1900.pdf', -123, 125),
               ('Majjhima Nikaya/PTS-Majjhima-Nikaya-Vol-III-part-3-Chalmers-1902.pdf', -219, 221)),
    # the Theragāthā and Therīgāthā of Oldenberg and Pischel (1883), two PDFs; GRETIL is
    # the 2nd edition (1966) and the pagination matches. Measured (2026-10-16) comparing
    # the PDF's text layer with GRETIL: Thag pp. 9, 29, 59, 89, 114 with +11; Thig
    # pp. 123, 143, 163, 173 with −113 (in each probe, the neighbouring page shares
    # much less).
    'Th & Th': (('Khuddaka Nikaya/The Thera-Gāthā, (Stanzas Ascribed to Elders of the '
                 'Buddhist Order of Reculuses) (PALI) - H. Oldenberg et col., PTS,London-1883 '
                 '(132p).pdf', 11, 1),
                ('Khuddaka Nikaya/The Therī-Gāthā, (Stanzas Ascribed to Elders of the '
                 'Buddhist Order of Reculuses) (PALI) - H. Oldenberg et col. (PRT 120-221), '
                 'PTS,London-1883 (109p).pdf', -113, 123)),
}


#: Printed pages the scan does not carry.
MISSING = {'Dhp': (116, 117, 118, 119, 120)}

#: Offsets of the other volumes of the Khuddaka (2026-10-23): measured with the OCR of the
#: page header, with the printed number n on page p and n+1 on p+1 (probes from 30
#: or 45; the earlier pages are taken with the same offset). **Not recorded**, for not being
#: firm or not having a scan of this edition: Ja I and Ja III (refined on 2026-10-31, below), Nidd I part 2, Ap II,
#: Sn (+9 seen, not measured) and Vv, Pv, Bv, Cp, Ap I (the scan is of another edition or does not exist).
VOLUMES.update({
    'Ja II': ('Khuddaka Nikaya/Jataka/The Jātaka, Together with Its Commentary, Being Tales of the Anterior Births of Gotama Buddha, Vol. 2, Text (PALI) - V. Fausboll et col., Trübner&Co.,London-1879 (458p).pdf', 6),
    'Ja IV': ('Khuddaka Nikaya/Jataka/The Jātaka, Together with Its Commentary, Being Tales of the Anterior Births of Gotama Buddha, Vol. 4, Text (PALI) - V. Fausboll et col., Trübner&Co.,London-1887 (509p).pdf', 9),
    'Ja V': ('Khuddaka Nikaya/Jataka/The Jātaka, Together with Its Commentary, Being Tales of the Anterior Births of Gotama Buddha, Vol. 5, Text (PALI) - V. Fausboll et col., Trübner&Co.,London-1891 (519p).pdf', 7),
    'Ja VI': ('Khuddaka Nikaya/Jataka/The Jātaka, Together with Its Commentary, Being Tales of the Anterior Births of Gotama Buddha, Vol. 6, Text (PALI) - V. Fausboll et col., Trübner&Co.,London-1896 (606p).pdf', 9),
    'Ud': ('Khuddaka Nikaya/Udânaṃ (PALI) - P. Steinthal, PTS,London-1885 (110p).pdf', 6),
    'It': ('Khuddaka Nikaya/Itivuttaka (PALI) - E. Windisch, PTS,London-1889 (160p).pdf', 8),
    'Nidd II': ('Khuddaka Nikaya/Niddesa, 2. Cullaniddesa (PALI) - W. Stede, PTS,ByHumphreyMilford,London-1918 (318p).pdf', 23),
    'Patis I': ('Khuddaka Nikaya/Paṭisambhidāmagga, Vol. 1 (PALI) - A.C. Taylor, PTS,London-1905 (201p).pdf', 5),
    'Patis II': ('Khuddaka Nikaya/Paṭisambhidāmagga, Vol. 2 (PALI) - A.C. Taylor, PTS,London-1907 (254p).pdf', 6),
})

#: **The Khuddakapāṭha** (2026-11-03): the scan Jorge left in
#: `Khuddaka Nikaya/khuddakapatha.pdf` is the edition of Helmer Smith and Mabel Hunt (PTS 1915),
#: the same GRETIL follows. Printed page 1 is PDF 6 and 9 is 14 (offset +5),
#: read from the printed number of both and checked page by page against the text of
#: GRETIL: its own above all the other PDF pages on the 9 (0.48–0.75 of
#: shared vocabulary; the others, ≤ 0.13). The text ends at 9; the appendix (254–267)
#: is not linked.
VOLUMES['Khp'] = ('Khuddaka Nikaya/khuddakapatha.pdf', 5)

#: Mahāniddesa: scan of the PTS 1978 reprint, indicated by Jorge.
PARTS.update({
    # PTS 1978 reprint, parts I and II, indicated by Jorge (2026-11-03).
    # PDF +13 up to 463; leaves 464–465 are missing, then PDF +11.
    'Nidd I': (('Khuddaka Nikaya/Niddesa/Mahaniddesa-PTS-1978-344003.pdf', 13, 1),
               ('Khuddaka Nikaya/Niddesa/Mahaniddesa-PTS-1978-344003.pdf', 11, 466)),
})
MISSING['Nidd I'] = (464, 465)

#: **Jātaka I and III and the Milindapañha** (2026-10-31): measured page by page, each page of
#: GRETIL against all those of the PDF by its text layer (without diacritics; its own page
#: above 0.3 and 0.1 above the next best). Ja II, IV, V and VI give the offset
#: above on all their pages (451, 499, 511, 596). Ja I: +12 on 1–187, +14 on 188–419, +16 from
#: 420 (163 has an unreadable text layer; its neighbours, +12). Ja III: +7 up to 73, +5
#: from 76: **the scan lacks 74 and 75** (the PDF goes from 73 to 76). Milinda
#: (Trenckner 1880, GRETIL's edition): +9 on its 420 pages.
PARTS.update({
    'Ja I': (('Khuddaka Nikaya/Jataka/The Jātaka, Together with Its Commentary, Being Tales of the Anterior Births of Gotama Buddha, Vol. 1, Text (PALI) - V. Fausboll et col., Trübner&Co.,London-1877 (528p).pdf', 12, 1),
             ('Khuddaka Nikaya/Jataka/The Jātaka, Together with Its Commentary, Being Tales of the Anterior Births of Gotama Buddha, Vol. 1, Text (PALI) - V. Fausboll et col., Trübner&Co.,London-1877 (528p).pdf', 14, 188),
             ('Khuddaka Nikaya/Jataka/The Jātaka, Together with Its Commentary, Being Tales of the Anterior Births of Gotama Buddha, Vol. 1, Text (PALI) - V. Fausboll et col., Trübner&Co.,London-1877 (528p).pdf', 16, 420)),
    'Ja III': (('Khuddaka Nikaya/Jataka/The Jātaka, Together with Its Commentary, Being Tales of the Anterior Births of Gotama Buddha, Vol. 3, Text (PALI) - V. Jausboll et col., Trübner&Co.,London-1883 (549p).pdf', 7, 1),
               ('Khuddaka Nikaya/Jataka/The Jātaka, Together with Its Commentary, Being Tales of the Anterior Births of Gotama Buddha, Vol. 3, Text (PALI) - V. Jausboll et col., Trübner&Co.,London-1883 (549p).pdf', 5, 76)),
})
MISSING['Ja III'] = (74, 75)
# the file name carries the ñ decomposed (NFD): copied as is
VOLUMES['Mil'] = ('Khuddaka Nikaya/' + 'The Milindapañho, being Dialogues Between King Milinda and the Buddhist Sage Nāgasena (PALI) - V. Trenckner, WilliamsAndNorgate,London-1880 (440p).pdf', 9)

# Sutta Nipāta: +9 checked against GRETIL's text, own page
# above its two neighbours on 223 of 223 pages (2026-11-02).
VOLUMES['Sn'] = ('Khuddaka Nikaya/Sutta-Nipāta (Suttanipata), (New Ed.) (PALI) - D. Andersen et col., PTSByGeoffreyCumberlege,London-1913 (234p).pdf', 9)


#: **Oldenberg's Vinaya** (2026-11-01), GRETIL's edition: measured like the Jātaka, each page
#: of GRETIL against all those of the PDF by its text layer (its own above 0.3 and 0.1
#: above the next best): Vin II +7 on 308 of 308 (51, alone, comes out ambiguous between +7 and +8;
#: its neighbours, +7), Vin III +6 on 266 of 266, Vin V +5 on 226 of 226. **Vin I**: +57 up to 14 and
#: +59 from 15 — the scan repeats 1 and 2 after 14 (PDF 72–73). **Vin IV**: +5 up to
#: 207 and +3 from 211; 208–210 (the half-title of the Bhikkhunīvibhaṅga, without text in GRETIL) are
#: a single leaf in the scan (PDF 213).
VOLUMES.update({
    'Vin II': ('Vinaya Pitaka/The Vinaya Piṭakaṃ, one of the Principal Buddhist Holy Scriptures in the Pali Language, Vol. 2, The Cullavagga (PALI) - H. Oldenberg, WillamsAndNorgate,London-1880 (338p).pdf', 7),
    'Vin III': ('Vinaya Pitaka/The Vinaya Piṭakaṃ, one of the Principal Buddhist Holy Scriptures in the Pâli Language, Vol. 3, The Suttavibhanga (PALI) - H. Oldenberg, WilliamsAndNorgate,London-1881 (347p).pdf', 6),
    'Vin V': ('Vinaya Pitaka/The Vinaya Piṭakaṃ, one of the Principal Buddhist Holy Scriptures in the Pâli Language, Vol. 5, The Parivâra (PALI) - H. Oldenberg, WilliamsAndNorgate,London-1883 (238p).pdf', 5),
})
PARTS.update({
    'Vin I': (('Vinaya Pitaka/The Vinaya Piṭakaṃ, one of the Principal Buddhist Holy Scriptures in the Pâli Language, Vol. 1, The Mahâvagga (PALI) - H. Oldenberg, WilliamsAndNorgate,London-1879 (455p).pdf', 57, 1), ('Vinaya Pitaka/The Vinaya Piṭakaṃ, one of the Principal Buddhist Holy Scriptures in the Pâli Language, Vol. 1, The Mahâvagga (PALI) - H. Oldenberg, WilliamsAndNorgate,London-1879 (455p).pdf', 59, 15)),
    'Vin IV': (('Vinaya Pitaka/The Vinaya Piṭakaṃ, one of the Principal Buddhist Holy Scriptures in the Pâli Language, Vol. 4 (PALI) - H. Oldenberg, WilliamsAndNogate,London-1882 (372p).pdf', 5, 1), ('Vinaya Pitaka/The Vinaya Piṭakaṃ, one of the Principal Buddhist Holy Scriptures in the Pâli Language, Vol. 4 (PALI) - H. Oldenberg, WilliamsAndNogate,London-1882 (372p).pdf', 3, 211)),
})
MISSING['Vin IV'] = (208, 209, 210)


#: **The Abhidhamma** (2026-11-01), GRETIL's editions; measured the same way, each page of GRETIL against
#: all those of the PDF by its text layer, and then with the chosen offset, its own against its two
#: neighbours: Dhs +13 (262 of 264 above; the other two, ties of formulas), Dhātuk +4 (113 of 113),
#: Kv volume 1 +9 for pp. 1–316 (312 of 316) and volume 2 −305 for pp. 317–628 (309 of 312): Taylor's two
#: volumes follow the pagination. Those of the Paṭṭhāna (Dukap +14, Tikap I +14, Tikap II −62) were
#: measured and are not recorded: the Paṭṭhāna is collated without the PTS, no note would cite them. Puggalapaññatti and Yamaka added on 2026-11-04.
VOLUMES.update({
    # Vibhaṅga: PTS 1978 (reprint of 1904), PDF = printed + 23.
    'Yam I': ('Abhidhamma/Yamaka-PTS-I.pdf', 25),
    'Yam II': ('Abhidhamma/Yamaka-PTS-II.pdf', 13),
    'Pp': ('Abhidhamma/Puggalapannatti-PTS-Morris-1883.pdf', 19),
    'Vibh': ('Abhidhamma/Vibhanga-PTS-Rhys-Davids-1978.pdf', 23),
    # Dhammasaṅgaṇi: since 2026-11-11 the scan Jorge brought (Müller 1885, 304 pp., without a text
    # layer): Tesseract of the 304 pages against GRETIL, +17 on the 264 (257 above their two
    # neighbours; the other 7, almost identical formulas, with their printed number in the header). Before, Google's
    # (297 pp., +13); the readings frozen in `ocr-pts/Dhs.json` are from that one and say so.
    'Dhs': ('Abhidhamma/Dhammasangani-PTS-Muller-1885.pdf', 17),
    'Dhātuk': ('Abhidhamma/Dhatukatha-PTS-Gooneratne-1987.pdf', 4),
})
PARTS.update({
    # Joint reprint of 1979: two pages interleaved between volumes.
    'Kv': (('Abhidhamma/Kathavatthu-PTS-Taylor-I-II-1979.pdf', 25, 1),
           ('Abhidhamma/Kathavatthu-PTS-Taylor-I-II-1979.pdf', 27, 317)),
})


#: **Lilley's Apadāna, Part II** (2026-11-02), GRETIL's edition (pp. 339–615): printed page
#: = the PDF's + 322 (archive.org scan, without a text layer); checked page by page with
#: Tesseract against our GRETIL text, its own above its two neighbours on 277 of 277.
#: Of Part I (pp. 1–338) there is no scan on this machine.
# Withdrawn by Jorge, 2026-11-03: the images themselves lose underdots;
# neither their derived images nor their OCR are reliable evidence.
# Withdrawn by Jorge, 2026-11-03 (the scan above): `WITHDRAWN` kept, empty, for whoever asks it.
WITHDRAWN = {}

#: **The scans Jorge brought on 2026-11-21** (`Khuddaka Nikaya/PTS/`, without a text layer
#: save Tikap-2): each PDF page read with Tesseract and placed by vocabulary on our GRETIL
#: pages, then the chosen offset checked page by page, its own page above its two neighbours.
#: Lilley's Apadāna (Ap1, reprint of 2000; Ap2): pp. 1–267 at +12 and 270–338 at +10 (the scan
#: lacks pp. 268–269), pp. 339–615 at −324 — 611 of 612 (p. 8: its text runs on p. 9; header
#: read). Jayawickrama's Buddhavaṃsa and Cariyāpiṭaka (1974, one PDF): Bv +8, 89 of 89 pages
#: with text (13 more are empty in GRETIL; their printed number read in the header), Cp +138,
#: 36 of 36 (+1 empty). Tikapaṭṭhāna I (1921, repr. 1988) +16, 7 of 7 (GRETIL's text is pp. 1–7);
#: II (1922, Google scan) −62, 141 of 160 by vocabulary (formula tables), printed number in
#: the header 147 of 161, and p. 186 (OCR empty) between 185 and 187.
_KN_PTS = 'Khuddaka Nikaya/PTS/'
VOLUMES.update({
    'Bv': (_KN_PTS + 'Bv_Cp.pdf', 8),
    'Cp': (_KN_PTS + 'Bv_Cp.pdf', 138),
    'Tikap I': (_KN_PTS + 'Tikap-1.pdf', 16),
    'Tikap II': (_KN_PTS + 'Tikap-2.pdf', -62),
})
PARTS['Ap'] = ((_KN_PTS + 'Ap1.pdf', 12, 1), (_KN_PTS + 'Ap1.pdf', 10, 270),
               (_KN_PTS + 'Ap2.pdf', -324, 339))
MISSING['Ap'] = (268, 269)
#: printed page range of each scan; kept in `transcriptions` (data, not OCR) so
#: that `pts` reads it without importing this module (no OCR in the XML chain)
from foureditions.sources.transcriptions import SCAN_LIMITS as LIMITS  # noqa: E402
#: **Jayawickrama's Vimānavatthu and Petavatthu** (PTS 1977, one PDF, each paginated from 1;
#: Jorge, 2026-11-29), GRETIL's edition. Read with Tesseract, placed by vocabulary and checked
#: by the printed number in the header: Vv +16 on 1–64 and +18 from 65 (the scan repeats
#: pp. 63–64, PDF 81–82), Pv +186 on 1–95. Own page above both neighbours on 131 of 135 (Vv)
#: and 94 of 95 (Pv); the rest (Vv 1, 75, 101, 112; Pv 5) are ties settled by the header.
PARTS['Vv'] = ((_KN_PTS + 'Vv-Pv.pdf', 16, 1), (_KN_PTS + 'Vv-Pv.pdf', 18, 65))
VOLUMES['Pv'] = (_KN_PTS + 'Vv-Pv.pdf', 186)
VOLUMES['Peṭ'] = ('Khuddaka Nikaya/Petakopadesa-PTS-Arabinda-Barua.pdf', 10)
VOLUMES['Nett'] = ('netti.pdf', 42)

def donde(volume: str, pagina: int) -> tuple:
    """`(PDF path, PDF page)` of a printed PTS page, or None
    if no scan of that volume is recorded or the scan lacks that page."""
    if volume in WITHDRAWN or pagina in MISSING.get(volume, ()) or (volume in LIMITS and not LIMITS[volume][0] <= pagina <= LIMITS[volume][1]):
        return None
    if volume in VOLUMES:
        file, offset = VOLUMES[volume]
    elif volume in PARTS:
        file, offset, _ = [x for x in PARTS[volume] if x[2] <= pagina][-1]
    else:
        return None
    return os.path.join(SCANS, file), pagina + offset

#: Words read BY EYE on the scan, magnified until the diacritic is seen
#: (2026-10-11): the yardstick by which the OCR is measured. `(page, printed form, how many
#: times, the form that it is NOT)`.
PILOT = {
    'MN I': [
        (4, 'maññi', 8, 'maññī'), (4, 'abhinandi', 2, 'abhinandī'),
        (26, 'aṅgaṇan', 1, 'aṅganan'), (30, 'paṭikulyatā', 1, 'pāṭikulyatā'),
        (31, 'harīyati', 1, 'hariyati'), (36, 'sikkhatha', 1, 'sikkhathā'),
        (38, 'khīṇā', 1, 'khīnā'), (39, 've', 1, 'ye'),
        (43, 'duppaññā', 1, 'duppañña'),
    ],
}


def _path(volume: str) -> str:
    return os.path.join(TARGET, volume.replace(' ', '-') + '.json')


def saved(volume: str) -> dict:
    """What has already been read of a volume: `{printed page (text): {…}}`."""
    if volume in WITHDRAWN:
        return {}
    try:
        with open(_path(volume), encoding='utf-8') as fh:
            return json.load(fh)
    except FileNotFoundError:
        return {}


def lee(volume: str, paginas: list, de_nuevo: bool = False) -> dict:
    """Sends Mistral the missing pages and returns everything saved."""
    if volume in WITHDRAWN:
        raise ValueError(WITHDRAWN[volume])
    from mistralai.client import Mistral
    hecho = saved(volume)
    missing = [p for p in paginas if de_nuevo or str(p) not in hecho]
    if missing:
        client = Mistral(api_key=os.environ['MISTRAL_API_KEY'])
        with tempfile.TemporaryDirectory() as tmp:
            for p in missing:
                pdf, n = donde(volume, p)
                file = os.path.relpath(pdf, SCANS)
                base = os.path.join(tmp, 'p')
                subprocess.run(['pdftoppm', '-f', str(n), '-l', str(n), '-r',
                                str(POINTS), '-png', '-singlefile', pdf, base],
                               check=True)
                with open(base + '.png', 'rb') as fh:
                    b64 = base64.b64encode(fh.read()).decode()
                r = client.ocr.process(model=MODEL, document={
                    'type': 'image_url',
                    'image_url': 'data:image/png;base64,' + b64})
                hecho[str(p)] = {
                    'texto': '\n'.join(pg.markdown for pg in r.pages),
                    'modelo': r.model, 'pedido': MODEL,
                    'fecha': datetime.datetime.now().isoformat(timespec='seconds'),
                    'archivo': file, 'pagina_pdf': n, 'puntos': POINTS,
                    'uso': getattr(r.usage_info, 'pages_processed', None)}
                print(f'{volume} {p}: {len(hecho[str(p)]["texto"])} letras',
                      file=sys.stderr)
        os.makedirs(TARGET, exist_ok=True)
        with open(_path(volume), 'w', encoding='utf-8') as fh:
            json.dump(dict(sorted(hecho.items(), key=lambda kv: int(kv[0]))), fh,
                      ensure_ascii=False, indent=1)
            fh.write('\n')
    return hecho


def pilot(volume: str) -> tuple:
    """The OCR against what was read by eye: `(hits, total, rows)`."""
    import re
    import unicodedata
    hecho = saved(volume)

    def words(t):
        t = unicodedata.normalize('NFC', t).replace('ṁ', 'ṃ').replace('ɱ', 'ṃ')
        return re.findall(r'[^\W\d_]+', t.lower())
    is_ok = total = 0
    rows = []
    for pag, impresa, times, otra in PILOT.get(volume, ()):
        ws = words((hecho.get(str(pag)) or {}).get('texto', ''))
        a, b = ws.count(impresa.lower()), ws.count(otra.lower())
        if len(impresa) <= 2:           # `ve`: only valid in its verse
            t = unicodedata.normalize('NFC', hecho.get(str(pag), {}).get('texto', ''))
            a = len(re.findall(r'suddhassa ve\b', t))
            b = len(re.findall(r'suddhassa ye\b', t))
        total += times
        is_ok += min(a, times)
        rows.append((pag, impresa, times, a, otra, b))
    return is_ok, total, rows


def main(argv: list) -> int:
    args = [a for a in argv if not a.startswith('--')]
    if '--piloto' in argv:
        vol = args[0] if args else 'MN I'
        lee(vol, sorted({p for p, *_ in PILOT[vol]}), '--de-nuevo' in argv)
        is_ok, total, rows = pilot(vol)
        print(f'{"pág.":>5} {"el libro imprime":<18}{"veces":>6}{"el OCR la da":>14}'
              f'   {"y la otra forma":<18}{"veces":>6}')
        for pag, impresa, times, a, otra, b in rows:
            print(f'{pag:>5} {impresa:<18}{times:>6}{a:>14}   {otra:<18}{b:>6}')
        print(f'aciertos: {is_ok} de {total}')
        return 0
    if len(args) < 2:
        print(__doc__)
        return 1
    lee(args[0], [int(x) for x in args[1:]], '--de-nuevo' in argv)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
