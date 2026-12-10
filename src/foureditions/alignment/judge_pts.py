#!/usr/bin/env python3
"""juzga_pts — the Pāli word judge over the PTS volumes that are corrected whole.

    python3 juzga_pts.py            # writes revision-pts/juez.json (about 10 s)

Jorge, 2026-10-16: "the idea is that you use dpd-db/ and/or errata/. I asked you
explicitly". For the volumes of `revisa_pts.WITHOUT_COLLATION` (the Theragāthā and the
Therīgāthā, and the Dhammapada since 2026-10-21) the review tool's suspect list does not come from the method
of the four nikāyas but from a word judge, first **`../dpd-db/tools/pali_verdict.py`** (made on
2026-10-16; lost, see below), now **`alignment/pali_verdict.py`**: for each form, whether it is Pāli and why —the dictionary analyses it, a corpus
carries it, it is another spelling of a known one (`known`, `attested`, `variant`)— or
not and why —nothing has it, its spelling does not derive, its syllable structure is not
Pāli (`possible`, `no_word`, `not_pali`)—, and the nearby valid spellings.

The forms are passed to it **in the PTS's notation** (`--notation pts`): without that it takes as
wrong the nasal written `m` or `ñ` (`addakkhim`, `ahitañ`). Measured over the 9,277 forms
of the volume, in 9.7 s: 8,059 `known`, 569 `attested`, 107 `variant`, 432 `possible`,
110 `no_word`; 542 «not Pāli», 150 of them with a proposed correction.

The figures above are the original judge's. That file was never in a published copy of
`dpd-db` and no log keeps its source; on 2026-12-10 it was rebuilt in this repository
(`pali_verdict.py`, Jorge: «crealos otra vez, pero en este directorio, como parte de este repo»),
with the same interface and new rules, run in this process. It reads DPD's database
(`DPD_DB`) read only and writes nothing there. It is a program, not a model: the same input
gives the same output.
"""
from __future__ import annotations
from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import datetime
import json
import os
import re
import sys
import unicodedata

from foureditions.alignment import pali_verdict

ROOT = workspace_root()
#: DPD's database, read only: `$FOUREDITIONS_DPD`, `/dev/shm/dpd.db`, or this repository's
#: `data/dpd/dpd.db` (`pali_verdict.dpd_db_path`, the collation's order)
DPD_DB = pali_verdict.dpd_db_path()
OUTPUT = project_path('revision-pts', 'juez.json')
_WORD_PATTERN = re.compile(r"[^\W\d_]+")


def forms(volume: str) -> set:
    """The forms of the volume, lower-cased, from the PTS text already normalised."""
    pass  # Package imports do not depend on the workspace directory.
    from foureditions.sources import pts as pts
    b = pts.book(volume).book_no
    out = set()
    for p in pts.pages(b):
        t = unicodedata.normalize('NFC', pts.text(b, p.page_no, p.page_no))
        out.update(w.lower() for w in _WORD_PATTERN.findall(t))
    return out


def judge(ws: list, notation: str = 'pts') -> dict:
    """The verdict for each form; `notation` that of `pali_verdict` (`pts`, `vri`, `dpd`)."""
    v = pali_verdict.PaliVerdict(DPD_DB)
    return {w: pali_verdict.as_record(v.check(w, with_compound=True, notation=notation))
            for w in ws}


def main(argv: list) -> int:
    from foureditions.web import review_pts
    hecho = {}
    for v in review_pts.WITHOUT_COLLATION:
        fs = sorted(forms(v))
        hecho[v] = judge(fs)
        print(f'{v}: {len(fs)} formas, {sum(not x["es_pali"] for x in hecho[v].values())} '
              'no pāli', file=sys.stderr)
    os.makedirs(os.path.dirname(OUTPUT), exist_ok=True)
    with open(OUTPUT, 'w', encoding='utf-8') as fh:
        json.dump({'que_es': ('Veredictos de `alignment/pali_verdict.py` (notación pts) '
                              'sobre cada forma de los volúmenes que se corrigen enteros. '
                              'Hecho por `juzga_pts.py`.'),
                   'hecho': datetime.datetime.now().isoformat(timespec='seconds'),
                   'volumenes': hecho}, fh, ensure_ascii=False)
    print(OUTPUT, file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
