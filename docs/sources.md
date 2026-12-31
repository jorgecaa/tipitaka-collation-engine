# Sources, pins and licences

## The six editions

| Siglum | Edition | Project code | Origin |
|---|---|---|---|
| Bᵉ | VRI / Chaṭṭha Saṅgāyana (Burmese) | `vri` | `VipassanaTech/tipitaka-xml`, `deva master/`, turned into Roman letters (`deva2latn`) |
| Sᵉ | Syāmaraṭṭha / Thai Royal | `se` | `jorgecaa/tipitaka.rte`, `Canonical/` |
| Kᵉ | Cambodian (Kambūja) | `ke` | Taipei group; working copy |
| Eᵉ | Pali Text Society / GRETIL | `pts` | `gretil.sub.uni-goettingen.de` |
| Cᵉ | Buddha Jayanti (Sinhalese) | `bjt` | `pathnirvana/tipitaka.lk`, `public/static/text` |
| Mᵉ | Mahāsaṅgīti | `ms` | `suttacentral/bilara-data`, `root/pli/ms` |

The internal codes map to the visible sigla through
`foureditions.apparatus.sigla`.

## Licences

| Component | Licence / condition |
|---|---|
| VRI | non-commercial use with attribution to Vipassana Research Institute |
| Thai | Unlicense / public domain |
| Cambodian | free distribution; Taipei group (Cambodian Edition) |
| PTS/GRETIL | CC BY-SA 4.0; © Pali Text Society and Dhammakaya Foundation, 2015 |
| Buddha Jayanti | CC BY-ND 4.0; the complete Roman-letter text is included in `data/raw/bjt-roman/` |
| Mahāsaṅgīti | CC0 1.0 |
| Engine code (`src/foureditions/`) | GPL-3.0-only |
| CollateX | GPL-3.0 |
| RangeSet | CeCILL-C |
| Project code (`tipitaka_collation_engine`) | GPL-3.0-only |
| Sandhi splitter code | GPL-3.0 |
| Sandhi splitter data | CC BY-NC-SA 4.0 (derived from DPD; no commercial use) |
| Generated XML | non-commercial use, with VRI attribution; other texts keep their licences |

See [`NOTICE.md`](../NOTICE.md) for the full statement. The source texts
are included in `data/raw/`. PTS corrections, review data and transcriptions are in
`editorial/pts/`. `fetch` checks the files used by a build and downloads only those
that are missing or differ from the lock.

## Lock files

### `sources.lock.json` — SN 56.11

Top-level fields:

| Field | Meaning |
|---|---|
| `unit` | `SN 56.11` |
| `title` | Pāli title |
| `retrieved` | date recorded when the lock was written |
| `note` | free text |
| `expected` | counts the check must see (`base_words`, `apparatus`, `readings`) |
| `sources` | list of source records |
| `support` | auxiliary files copied alongside the sources |

### `sources-sn1.lock.json` — SN I volume

Additional top-level fields:

| Field | Meaning |
|---|---|
| `volume` | `SN I` |
| `units` | path to the unit table |
| `expected_units` | 271 |
| `expected` | counts the check must see; the volume lock pins `variants` (4,331) |
| `sentinel` | next table row used to bound the last unit (`SN 12.1`) |
| `sample_unit` | default unit for the full trace (`SN 1.20`) |

### Source record fields

| Field | Used by | Meaning |
|---|---|---|
| `id` | all | lock identifier |
| `edition` | all | engine code |
| `siglum` | all | visible siglum |
| `name` | all | human name |
| `url` | downloads | pinned raw URL, or ZIP URL |
| `commit` | GitHub sources | commit SHA |
| `commit_date` | GitHub sources | commit timestamp |
| `sha256` | all | hash of the download or of the manifest |
| `dest` | normal sources | destination path |
| `local` | Cambodian | versioned working copy |
| `locator` | all | citation range |
| `license` | all | licence or condition |
| `derived_sha256` | BJT | hash of the transliterated JSON |
| `derived_dest` | BJT | destination of the transliterated JSON |
| `archive_member` | GRETIL | path inside the ZIP |
| `member_sha256` | GRETIL | hash of the extracted member |
| `manifest` | Mᵉ | path to the SHA-256 file list |
| `dest_root` | Mᵉ | root for the manifest paths |

`support` records contain `local`, `dest` and `sha256`.

## Download behaviour

`fetch`:

1. reads the lock;
2. if the destination exists and matches its hash, skips it;
3. otherwise downloads to a temporary file and verifies;
4. writes the provenance manifest.

`--force` bypasses the cache. `--offline` never downloads; it fails if a file is
missing.

The GRETIL ZIP is cached in `data/cache/gretil/2_pali.zip`; only the requested
member is extracted to `data/raw/`.

BJT is downloaded in Sinhala and transliterated by
`foureditions.sources.pali_script.to_roman`. The derived JSON is verified
against `derived_sha256`.

Mᵉ is downloaded file by file from `data/manifests/ms-sn1.sha256`. Each line is:

```text
<sha256>  <path relative to the repository>
```

The manifest itself is verified against the `sha256` in the lock.

### The PTS page in XML

The collation reads each PTS page from an XML made on the fly; nothing of it is stored:

```
GRETIL HTML → pts_strip (apparatus, calls, running head out) → pts_clean (kept) → pts_xml → pts.page → collation
```

```xml
<page n="172" vol="I" edition="P">
<lb n="31"/>pubbe evarūpaṃ <corruption type="crux">†vabbhācitam-etan-ti</corruption>. …
</page>
```

| Element | What it is | Collated |
|---|---|---|
| `page` | a printed page; `n`, `vol` (only in works of several volumes), `edition` (`P`, the VRI's letter for the PTS) | yes |
| `lb` | a printed line | — |
| `pe` | an abbreviation mark, as printed | yes |
| `editorial` | the editor's English; with `type="reference"`, a bracket that sends to another passage | no; a reference is read as a row of dots |
| `folio` | a leaf of the edition before, `[F. 14]` | no |
| `corruption` | a corrupt stretch; `type` says what was seen | yes: it is marked, not decided |

`pts.xml('MN I', 171, 173)` gives a stretch as a whole document (`TEI.2`), and `pts.corruptions('MN I')` lists
what is marked. The criterion of each `type` is in `sources/pts_corruption.py`. The Jātaka (verses only), the
Yamaka, the Paṭṭhāna and the Cūḷaniddesa go by their own paths, which read GRETIL's lines by number, and do not
pass through this XML.

## Updating Buddha Jayanti and Mᵉ files

**Buddha Jayanti.** The fetch step keeps `type`, `level` and `noAudio`, converts
`text` with `to_roman()`, keeps page entries and footnotes, and drops empty pages.
`to_roman()` replaces letters with a fixed table, restores the inherent vowel and
adjusts capitals and punctuation. To get the new `derived_sha256`:

1. Put the new `sha256` in the lock and run `fetch`. It stops with
   `BJT transliteration does not reproduce the expected hash: …`.
2. Check the new text. Then copy the printed value to `derived_sha256`.

**Mᵉ.** For a volume, list the `root/pli/ms/…_root-pli-ms.json` and
`html/pli/ms/…_html.json` files of the ids in the unit table (`sc.id`). The current
list has one of each for the 81 SN 1 units, sorted by path. From the source checkout:

```bash
sha256sum FILE... | sort -k2 > ms-volume.sha256
```

Use that list in the lock's `manifest`, with its own SHA-256 in `sha256`.

## Original Sinhala text (Cᵉ)

`data/raw/bjt-fuente/` holds the 285 original Sinhala files of the Buddha Jayanti
edition (about 340 MB), unchanged, with their licence (CC BY-ND 4.0, tipitaka.lk).
The collation reads the romanised copy in `data/raw/bjt-roman/`. The originals are
included so that anyone can check the romanisation. `vendor/pali-converter/` is the
original converter (GPL-3.0), used by a test that compares both.

The scanned pages are not included. To see one, give its file and page:

```bash
PYTHONPATH=src python3 -m foureditions.rendering.ce_scans an-3:264
```

It prints the path of the image. The page is fetched from pitaka.lk the first time and kept in
`data/cache/escaneos-bjt/`, which git ignores. `data/manifests/escaneos.json` says which image each
page is. A folder of scans of your own goes first (`FOUREDITIONS_SCANS_BJT`).

## Cambodian text (Kᵉ)

`data/raw/khmer/` contains:

- `Canonical/`: the 96 text volumes the collation reads;
- `canon/`: the same 96 volumes as JSON, in Khmer script, about 206 MB. They are the
  frozen reference and record whether each page number is printed or inferred. They
  were used to make `ke-page-basis.json`; the code reads them only to rebuild that file;
- `SHA256SUMS.canon`: checksums of `canon/`.

`editorial/khmer/tramos.json` records the gaps joined between parts of a sutta.

## Cambodian local copy

`data/local/khmer/` contains:

- `39-sn11.txt` for SN 56.11;
- `29-sn1.txt` and `30-sn2.txt` for SN I;
- `ke-volumes.json`, `ke-headers.json`, `ke-page-basis.json`.

The text comes from the Cambodian edition distributed by a Taipei group, free of
charge. It has no public GitHub download, so it is versioned here and copied by
`fetch`.

## Editorial data

| Path | Content |
|---|---|
| `editorial/pts/correcciones-gretil.json` | 3,483 PTS corrections in 42 volumes; the 3,396 approved ones can be applied |
| `editorial/pts/capa-caracteres.json` | 55 approved character-level corrections |
| `editorial/se/correcciones.json` | 23 corrections of the digital text of Sᵉ (vol. 15), in 24 places |
| `editorial/cotejo/excepciones-a.json` | 92 collation exceptions keyed by witness and base/witness stretch |

Keys such as `volumen`, `pagina`, `de`, `a` are read by the engine and keep their
upstream names. Values are in English except where the upstream data has not
been translated.

### PTS corrections and character layer

`correcciones-gretil.json` and `capa-caracteres.json` share one container and
one entry schema. `gretil.corrections()` reads both, keeps entries with
`aprobada: true`, and applies them per page before the PTS text enters a window.

```json
{
  "que_es": "human-readable scope note",
  "correcciones": [
    {
      "volumen": "SN I",
      "pagina": 3,
      "de": "viccatīti",
      "a": "vuccatīti",
      "veces": 1,
      "parte": "texto",
      "origen": "where and how it was checked",
      "aprobada": true,
      "aprobada_por": "Jorge, 2026-10-12"
    }
  ]
}
```

| Field | Meaning |
|---|---|
| `volumen`, `pagina` | PTS volume and printed page the entry applies to |
| `de` | what GRETIL carries there, after its own body parsing |
| `a` | what the printed book carries |
| `veces` | required occurrence count; a mismatch aborts the build instead of applying half a correction |
| `parte` | `texto` (default), `aparato` (footnotes) or `encabezado` |
| `origen` | provenance of the check (scan, review tool, DOP note) |
| `aprobada`, `aprobada_por` | only approved entries are applied; the rest document rejected proposals |
| `nota`, `desaprobada`, `lecturas` | optional editorial notes; not read by `corrections()` |

`capa-caracteres.json` uses the same fields for character-level substitutions
(for example GRETIL angle brackets that the book prints as parentheses); it is
read after `correcciones-gretil.json`.

### Corrections of Sᵉ

`editorial/se/correcciones.json` has the errors of the digital text of Sᵉ that the printed book does not have, each
read on the scan of its page. It has the container and the fields of the PTS corrections, without `parte`: `volumen`
is the number of the volume (15), `pagina` the printed page, `de` what the digital text carries, in its own notation
(`ṁ`), and `unidad` the sutta, for the reader. `se._raw` puts the approved ones when it reads the file, in the text
of the page and not in its notes. Each stays in its line, so that no locator moves. One that is not there exactly
`veces` times stops the reading. The files of `data/raw/Canonical/` are not touched.

### Collation exceptions

`excepciones-a.json` is a JSON list. `_a_correspondences()` loads it into
`A_EXCEPTIONS` keyed by `(testigo, base, testigo_palabras)`: when a stretch
between two exact anchors matches all three strings, rule A abstains and the
`motivo` is recorded in `07-diagnostics.json`. `unidad` records where the case
was found; the engine does not key on it, so the exception applies wherever the
same stretch recurs.

```json
[
  {
    "unidad": "SN 11.5",
    "testigo": "Ee",
    "base": "vepacitti asurindaṃ",
    "testigo_palabras": "vepacittim asurindam",
    "motivo": "A would move the reading and lose an Ee attestation"
  }
]
```

A missing file is an error: A without its exceptions loses readings. The file is
not a general suppression list; it only stops A’s re-correspondence for the
exact stretch.

## Adding or swapping an edition

Adding a unit or a volume is described in [units.md](units.md#adding-a-unit) and
in the last section below. Swapping an edition touches these structural points;
miss one and the build either fails late or changes the apparatus silently.

1. **Base edition.** `BASE` in `alignment/collate.py` and the normalisation
   target in `pali_norm.normalize()` are fixed to `vri`. A different base needs
   engine work, not only a table change.
2. **Edition order.** `EDITIONS` in `tipitaka_collation_engine/collation.py` fixes the six columns;
   `WITNESS_ORDER`, `SIGLA` and `NAMES` in `tipitaka_collation_engine/tei.py` fix TEI order and
   labels.
3. **Sigla tables.** `apparatus/sigla.py` maps internal codes to visible
   sigla; a new edition needs an entry in `of_edition` and `name_of`.
4. **Volume maps.** `workspace.py` and `gretil.py` hold the GRETIL volume map;
   `volume.py` holds the volume file maps. A new edition or volume needs its
   file names and page basis.
5. **Reader format.** The new digitisation must satisfy the assumptions in
   [modules.md](modules.md#reader-assumptions); otherwise the reader must be
   adapted before the table is trusted.
6. **Locks and counts.** Add the source records, the unit rows, and the expected
   counts the check enforces (`expected`, `expected_units`). Update the tests and
   the documentation counts only after investigating a change.

## Updating a source

1. Choose a new commit or release.
2. Update `url`, `commit` and `commit_date` in the lock.
3. Download the file and compute its SHA-256:

   ```bash
   sha256sum file
   ```

4. Update `sha256` and, for BJT/GRETIL, the derived or member hash.
5. For Mᵉ, regenerate `data/manifests/ms-sn1.sha256` and update its hash in the
   lock.
6. Run:

   ```bash
   python -m tipitaka_collation_engine fetch --force
   python -m tipitaka_collation_engine build
   python -m tipitaka_collation_engine sn1
   ```

7. Compare the counts in `build/REPORT.md` and `build/sn1/REPORT.md`.
8. If a count changes, investigate before accepting it. A changed source is a
   changed scientific input, not a cosmetic update.
9. Update `expected` in the lock only after that investigation: `check` and
   `check-sn1` fail while the counts do not match the lock.

Do not update a hash to make a build pass. A mismatch means the source is not the
pinned source.

## Adding a unit or volume

- Add rows to a unit table under `data/units/`.
- Add a lock with the required sources.
- Reuse `collation.run_unit()` for a single unit or `volume.build()` for a loop.
- Keep the next table row as a sentinel when page windows need a bound.
- Update `expected`/`expected_units` in the lock, and the counts in the docs and
  tests, only after the new build is understood.
