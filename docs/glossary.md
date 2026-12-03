# Glossary

## Editions and sigla

| Visible | Internal | Edition |
|---|---|---|
| Bᵉ | `Be`, `vri` | VRI / Chaṭṭha Saṅgāyana, Burmese |
| Sᵉ | `Se`, `se` | Syāmaraṭṭha, Thai Royal |
| Kᵉ | `Ke`, `ke` | Cambodian (Kambūja) |
| Eᵉ | `Ee`, `pts` | Pali Text Society, read through GRETIL |
| Cᵉ | `Ce`, `bjt` | Buddha Jayanti, Sinhalese |
| Mᵉ | `Ms`, `ms` | Mahāsaṅgīti, SuttaCentral |

The superscript `ᵉ` means “national edition”. The internal codes are used in
paths, JSON keys and engine arguments.

## Collation terms

| Term | Meaning |
|---|---|
| **base** | the edition printed as the running text; here Bᵉ (VRI) |
| **witness** | any other edition collated against the base |
| **lemma** | the base reading at a variant location |
| **reading** | what a witness has at that location |
| **apparatus** | the set of variants and their readings |
| **collation** | the alignment and comparison of the editions |
| **normalisation** | conversion to a common notation for comparison |
| **window** | the source span read for a unit, especially page-cited editions |
| **block** | a span split at shared anchors for alignment |
| **peyyāla** | abbreviation mark (`pe…`) indicating repeated text |
| **sandhi** | sound change where words or parts of words meet |
| **sandhi splitter** | required program that proposes how to divide a joined word |
| **omission** | the witness does not have the lemma; `om.` |
| **`=`** | no supported difference at that lemma, not proof of identity |
| **Sutta** | a discourse; the collation unit |
| **Saṃyutta** | a group of connected suttas |
| **Vagga** | a chapter of a Saṃyutta |
| **Uddāna** | a summary verse or list at the end of a vagga |

## SN I

`SN I` is the first volume of the Saṃyutta Nikāya, the Sagāthāvagga. In the
project table it runs from `SN 1.1` to `SN 11.25`: 11 saṃyuttas, 271 units.

## Engine stages

| Name | Function | Meaning |
|---|---|---|
| collation form | `_for_collation` | punctuation-free comparison form |
| window trim | `trim_window` | cuts a page window to the base span |
| blocks | `blocks` | splits long spans at anchors |
| colony | `colony.swarm` | walks abbreviations to locate their extent |
| expansion | `expansion.spans_in_base` | locates abbreviated spans from expansion |
| block collation | `_collate` | builds the CollateX table and the variants |
| Mᵉ merge | `_junta_ms` | joins the separate Mahāsaṅgīti collation |
| concord | `_with_concord` | records witnesses that read the lemma |

## Variant fields

The following fields appear in `04-variants.json`. The engine keeps these names.

| Field | Meaning |
|---|---|
| `position` | 1-based position of the **end** of the lemma in the collated base |
| `base` | lemma text |
| `readings` | siglum → reading; empty string means omission |
| `lectura` | siglum → `[distance, phonological_label]` |
| `abbreviate` | witnesses abbreviating rather than omitting here |
| `always` | witnesses reading identically at all occurrences of the lemma |
| `reach` | occurrences of the lemma in the unit, for `always` |
| `indice` | internal entry index |
| `run` | entry merged from consecutive columns |
| `citations` | source locus for each reading |
| `complete` | witnesses writing the full passage abbreviated by the base |
| `mark` | witnesses whose own abbreviation mark precedes the lemma |
| `page` | page citation for a reading |
| `address` | word address: sheet and ordinal |
| `concord` | witnesses that read the lemma under the verification rule |
| `quiet` | engine classification of non-agreement |
| `concord_page` | page per witness for the concordance |

The orchestration layer derives `start` as `position - len(base.split()) + 1` and `end` as
`position`.

## Editorial fields

| Field | Meaning |
|---|---|
| `volumen`, `pagina` | PTS volume and printed page an editorial correction applies to |
| `de`, `a` | what GRETIL carries (`de`) and what the printed book carries (`a`) |
| `veces`, `parte` | required occurrence count and page part (`texto`, `aparato`, `encabezado`) |
| `aprobada`, `aprobada_por` | whether the correction is applied and who approved it |
| `testigo`, `base`, `testigo_palabras` | key of a collation exception: siglum, base stretch and witness stretch |
| `motivo` | reason recorded when an exception makes A abstain |

## Build fields

| Field | Meaning |
|---|---|
| `used_collation_text` | XML uses the punctuation-free collated form |
| `display_map_failures` | variants that could not be anchored in the visible text |
| `window_words` | words in the full collation window |
| `base_words` | words in the XML base after title cutoff |
| `apps` | `<app>` elements written |
| `n_Be` … `n_Ms` | variants in which each witness appears |
| `seconds` | wall-clock time for a unit |

## Special tokens

| Token | Meaning |
|---|---|
| `qnullq` | engine sentinel for a word truncated in the PTS source; not Pāli |
| `…` | display replacement for `qnullq` in alignment tables |
| `∅` | empty cell or gap |
| `pe…` | abbreviation mark |
| `om.` | omission |
| `=` | no recorded difference |

## Source terms

| Term | Meaning |
|---|---|
| VRI | Vipassana Research Institute |
| PTS | Pali Text Society |
| GRETIL | Göttingen Register of Electronic Texts in Indian Languages |
| BJT | Buddha Jayanti Tripiṭaka |
| CST | Chaṭṭha Saṅgāyana Tipiṭaka |
| Mᵉ | Mahāsaṅgīti |
| CC0 | Creative Commons Public Domain Dedication |
| CC BY-SA | Creative Commons Attribution-ShareAlike |
| CC BY-ND | Creative Commons Attribution-NoDerivatives |
| GPL-3.0 | GNU General Public License version 3 |
| CeCILL-C | French free-software licence |
