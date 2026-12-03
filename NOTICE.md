# Provenance and licences

> **Non-commercial data.** The Bᵉ (VRI) text, the generated XML files and the sandhi
> splitter data may not be used commercially. The other texts keep their own licences.
> The code is GPL-3.0.

This repository combines its own code, vendored code and texts from six
editions. Each component keeps its licence.

## Code

- **Project code** (`src/tipitaka_collation_engine/`, tools): GPL-3.0-only.
  © 2026 Jorge Contreras.
- **Four Editions** (`src/foureditions/`): GPL-3.0-only here, except the
  third-party parts listed below. © 2026 Jorge Contreras. Trimmed copy of
  `github.com/jorgecaa/foureditions`, taken on 2026-12-01 from upstream HEAD
  `1980e72` with the working-tree changes present at that time. The
  runnable web application and viewer, and many review and research modules,
  were removed. Some web and review support modules, templates and static files
  remain in `web/` and `review/`.
- **CollateX** (`src/collatex/`): GPL-3.0. Local copy of
  `github.com/interedition/collatex` (version 2.3, commit `fc1917b`,
  2024-03-12), with the fixes documented by the Four Editions project.
  GPL-3.0 applies to the combined code, not to the sandhi splitter data or the
  edition texts, which keep their own licences.
- **RangeSet** (`src/foureditions/_vendor/rangeset.py`): CeCILL-C, historical
  ClusterShell adaptation.
- **Sandhi splitter** (`src/sandhi_engine/`): code GPL-3.0. Its `data/` derives
  from the Digital Pāḷi Dictionary (© Bodhirasa Bhikkhu) and is under
  CC BY-NC-SA 4.0: attribution, no commercial use, same licence. See its README.
- **pali-converter**: GPL-3.0. The BJT transliteration uses a Python
  reimplementation (`sources/pali_script.py`) verified against the original
  converter; Node is not executed during the build.

The full GPL-3.0 text is in [`LICENSE`](LICENSE).

## Generated XML

The generated XML files contain the VRI text, so they are for non-commercial use
only, with attribution to Vipassana Research Institute. Text from the other
editions keeps its own licence. This condition does not apply to the GPL-3.0 code.

## Texts

| Siglum | Edition | Licence / condition |
|---|---|---|
| Bᵉ | VRI / Chaṭṭha Saṅgāyana | Non-commercial use with attribution to Vipassana Research Institute |
| Sᵉ | Syāmaraṭṭha / Thai Royal | Unlicense / public domain |
| Kᵉ | Cambodian | Free distribution; Taipei group (Cambodian Edition) |
| Eᵉ | PTS / GRETIL | CC BY-SA 4.0; © Pali Text Society and Dhammakaya Foundation, 2015 |
| Cᵉ | Buddha Jayanti | CC BY-ND 4.0; text from tipitaka.lk. Included in `data/raw/bjt-roman/`, converted from Sinhala to Roman letters; corrections are not made here |
| Mᵉ | Mahāsaṅgīti / SuttaCentral | CC0 1.0 |

The source texts are included in `data/raw/`. Each keeps its own licence. An older
working copy of some Cambodian files is also in `data/local/khmer/`. `editorial/pts/` contains the PTS
correction layer, review data and transcriptions (Nett, Peṭ and an SN II
extract), and keeps the PTS/GRETIL licence;
`editorial/cotejo/` contains the collation exception table. Each source keeps
its own notice.
