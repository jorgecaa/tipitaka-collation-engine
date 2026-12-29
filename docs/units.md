# Unit tables

A unit table is the bridge between a project unit and the locators used by each
edition. This repository includes three, two files of windows for the works collated on
[their own path](rules.md#works-collated-on-their-own-path), and the windows of Cᵉ for the rest:

| File | Rows | Use |
|---|---|---|
| `data/units/sn56.json` | 5 | SN 56.11 plus the next four rows |
| `data/units/tipitaka.json` | 6,996 | complete table; the standalone targets do not use it |
| `data/units/patthana-ventanas.json` | 2,157 sections | not a unit table: where each section of the Paṭṭhāna begins and ends in the six editions (`docs/PLAN-patthana.md`, phase 1). Made by `python -m foureditions.alignment.patthana_windows_build` |
| `data/units/ee-aparte.json` | 29 units | not a unit table: which words of the PTS go with each paragraph of the Yamaka and of the Cūḷaniddesa. Made by `python -m foureditions.alignment.ee_apart_build` (under two minutes) |
| `data/units/ce-ventanas.json` | 6,381 units | not a unit table: the first and the last word of each unit in Cᵉ (`docs/PLAN-ventanas-ce.md`). Made by `python -m foureditions.alignment.ce_windows_build --write`; what was decided by reading is in `editorial/cotejo/ce-ventanas-excepciones.json` |
| `data/units/sn1.json` | 272 | 271 SN I units plus the `SN 12.1` sentinel |

The build copies the selected table to `data/derived/foureditions.json`, the path
the engine reads.

## Row format

Example of a row:

```json
{
  "id": "SN 1.1",
  "pitaka": "Sutta",
  "book": "SN",
  "title": "Oghataraṇasuttaṃ",
  "cst": {
    "file": "s0301m",
    "paragraph": "1",
    "pages": {
      "myanmar": {"volume": 1, "page": 1},
      "vri": {"volume": 1, "page": 2},
      "pts": {"volume": 1, "page": 1},
      "thai": {"volume": 1, "page": 2}
    }
  },
  "se": {"ref": "(Se) S I 1", "file": "15-Samyutta-1.txt", "lines": "12-34"},
  "ke": {"ref": "(Kh) 29 1", "file": "29-sn1.txt", "lines": "11-41"},
  "bjt": {"id": "sn 1. 1. 1. 1.", "file": "sn-1", "page": 2},
  "sc": {"id": "sn1.1", "link": "https://suttacentral.net/sn1.1/pli/ms"},
  "sources": ["cst", "sc", "bjt", "se", "pts", "ke"]
}
```

| Field | Meaning |
|---|---|
| `id` | project unit identifier |
| `title` | Pāli title |
| `cst` | VRI file, paragraph and page marks |
| `pts` | PTS citation |
| `se` | Thai file and line span |
| `ke` | Cambodian file and line span |
| `bjt` | Buddha Jayanti file and page |
| `sc` | SuttaCentral id and link for Mᵉ |
| `sources` | which editions the row links |
| `flags` | quality caveats from the source table |

The engine’s readers use the locators directly:

- `cst.file` + `cst.paragraph` → `sources/vri.py`;
- `se.file` + `se.lines` → `sources/se.py`;
- `ke.file` + `ke.lines` → `sources/ke.py`;
- `pts.ref` → `sources/pts.py`;
- `bjt.file` + `bjt.page` → `sources/bjt.py`;
- `sc.id` → `sources/ms.py`.

## Flags

Flags are notes about quality. The collation reads the locators as they are; it
does not read the flags of the table. Four are read after it, by
`apparatus/unknown.py` (`ABSENT_FLAGS`): a row marked with one says that the
edition does not contain the unit, and the card prints `absent` instead of
`unavailable`. The meanings below are only those the names state; the table's
builder is not part of this repository.

| Flag | Meaning of the name |
|---|---|
| `ke:pagina-inferida` | Cambodian page inferred |
| `ke:parcial` | partial Cambodian coverage |
| `ke:tramos-unidos` | Cambodian spans joined |
| `ke:no-confirma` | Cambodian text does not confirm the link |
| `ke:ausente` | no Cambodian text: the card says `Ke:absent` |
| `se:ausente` | the unit is not in the Siamese canon: the card says `Se:absent` |
| `pts:ausente` | the unit is not in the PTS: the card says `Ee:absent` |
| `bjt:ausente` | the unit is not in the Sinhalese edition: the card says `Ce:absent` |
| `bjt:corregida` | the page of the BJT was corrected against the text |
| `bjt:pagina-añadida` | a page of the BJT was given to a row that had none |
| `enlace:corregido` | link corrected |
| `quarantine` | the row was set apart by the table's builder: the unit is not collated |
| `quarantine-released` | put in memory only, by the layer of the next section: the row was in quarantine and is collated |

### Rows released from quarantine

The table's builder set a row apart, for all the editions, when the Siamese one alone gave trouble: no locator, a text that
shares less than half of its words, or lines that another row has too. Since 29 December 2026 a layer apart,
`editorial/cotejo/cuarentena-liberada.json`, releases 399 of those rows when the table is read (`config/unit_table.py`).
The table is not changed. The layer is made by

    python3 -m foureditions.alignment.quarantine_release --escribe

A row is released if at least two of Sᵉ, Kᵉ, Eᵉ and Cᵉ share 60% or more of the words of the base, and none of its lines of the
VRI belongs to a unit already collated. A locator that is not good is left aside, with its reason:

| Left aside | Rows | Reason |
|---|---|---|
| Kᵉ | 46 | the text there is another one: it shares less than half |
| Sᵉ | 59 | the same |
| Sᵉ | 96 | half or more of its lines are claimed by another row |
| Eᵉ | 80 | the page cited is not that of the P mark of the VRI; the page of the mark is used |

The start of a released row does not close the window of a unit that was never in quarantine (`collate.passed_over`). The layer
is worked out without looking at itself nor at the layers made from it, so it comes out the same each time. After it, make
the next layer and the windows of Cᵉ again, in this order. The rows that fail the rule stay in quarantine: 124 with a
place of their own in the XML, where they have no notes, and 89 without one, which only group or repeat others. Of these 89, 34 had
a place of their own while their neighbours were in quarantine; their text is now inside a released row (AN 5.295-302, in AN 5.294).

### Locators that stop short

Since 29 December 2026 the locators of Kᵉ and Sᵉ that stop short of their unit are
lengthened when the table is read (`config/unit_table.py`), by a layer apart:
`editorial/cotejo/tramos-bordes.json`. The table is not changed, and a row of the
layer holds only while the table has the locator it was made for (`antes`). In SN 1.5
the table gives lines 93-98 of the Cambodian file, the first stanza; the layer adds the
second, lines 99-102. The layer has 448 units of Kᵉ, 244 of them without a locator
before (`ke:ausente` is then taken off the row in memory), and 253 of Sᵉ, 160 of them without one. It is made by

    python3 -m foureditions.alignment.edge_spans --escribe

The lines between two consecutive locators are aligned against the Burmese text of both
units, and go to the unit whose words they are, if at least half of them are. The rest
stays out. Rows in quarantine and the works with a path of their own are not looked at.
When the table or the texts of Kᵉ, Sᵉ or Bᵉ change, make the layer again.

A row marked absent must not carry a locator of that edition: the card would
print `absent` over a reading. `ke:ausente` never has one; `se:ausente` may name
a Siamese page without lines. `python -m foureditions.cli.ref` explains the
flags in Spanish (`FLAGS`).

The Siamese canon, the 45 volumes the engine reads, has no Milindapañha,
Nettippakaraṇa or Peṭakopadesa. Their 294 rows (248, 37 and 9) carry `se:ausente`
since 2026-12-09. On the XML regenerated on 2026-12-10 the flag moves 7,411
notes in 262 units from `Se:unavailable` to `Se:absent`; two notes keep
`Se:unavailable`, in SN 24.39 and SN 34.35-40, rows in quarantine without a
Siamese locator. The edition prints the Milindapañha outside
its canon, in a file this project does not read: Jorge, 2026-12-09, «Non-Canonical
no entra en este proyecto, porque pertenece a la lectura comentarial y no al
canon pali». No row out of quarantine is left without a Siamese locator and
without the flag.

`ke:ausente` was wrong in Vv 84: the Cambodian edition prints the Serissaka
vimāna (`55-vv1.txt` 3818–4118), and the card said `Ke:absent` on its 111 notes.
The row has its Cambodian span since 2026-12-09 and carries `enlace:corregido`.
The other rows with the flag were not checked against the Cambodian text.

`AN 3.156` is the Pubbaṇhasutta (VRI §156), its own unit since 2026-12-09. The row
used to mix two suttas: the VRI paragraph, the Sinhalese page, the PTS reference
and the SuttaCentral id of the Paṭipadāsutta (§157), and the Siamese and Cambodian
spans and the commentary of the Pubbaṇhasutta. It was in quarantine, so the base
of AN 3.155 ran through §156. The Paṭipadā's locators are now in `AN 3.157`,
which stayed in quarantine, as the rest of the Accelavagga did (the
VRI prints §§157–163 once, as «157-163»); see [the rows released](#rows-released-from-quarantine).

Check the source text before trusting an inferred locator. `duplicada:…` does affect
the engine (`alignment/collate.py`), and `quarantine` affects `regenerate`.

## Why the extra rows

`collate.texts()` reads the VRI from the unit’s paragraph to the **next unit’s
paragraph**. The next row bounds the span and the page windows.

- For SN 56.11, the table includes SN 56.12–56.15.
- For SN I, the table includes all 271 SN I rows and the first SN II row
  (`SN 12.1`) as a sentinel.
- The volume loop collates only the first 271 rows; the sentinel is not built.

## Sentinel behaviour

For the last SN I unit, the next row is `SN 12.1` in another VRI file. The
span logic cannot find a later paragraph in `s0301m`, so it extends to the end of
the file. The sentinel still bounds the PTS and BJT page windows.

## Adding a unit

1. Add the row with all locators.
2. Add a following row if the unit needs a bound.
3. Add the required source files to the corresponding lock.
4. Run `fetch`, then `build` or the volume target.
5. Update the expected counts and tests if the new unit is part of a fixed
   target.

## Adding a volume

1. Create `data/units/<volume>.json` with the volume rows and one sentinel.
2. Create a lock with `expected_units`, `expected`, `sentinel`, `sample_unit` and
   sources. `expected` is the count the check enforces (for the volume target, `apparatus`).
3. Reuse `tipitaka_collation_engine.volume.build()` and point it at the new units and lock, or add a
   target-specific module.
4. Keep the sentinel out of the collated count.

The unit table is a scientific input. Do not rewrite locators without checking
the source text; a wrong locator silently changes the base passage.
