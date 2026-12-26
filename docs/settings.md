# Settings

Most users need none of these. “Internal” means the program sets it for itself or
it belongs to a tool outside the main builds.

| Variable | Effect |
|---|---|
| `TIPITAKA_ENGINE_HOME` | project folder |
| `TIPITAKA_DEMO_HOME` | older name for the same setting |
| `FOUREDITIONS_HOME` | workspace folder; set by the CLI |
| `FOUREDITIONS_CONFIG` | TOML file with paths and resources |
| `FOUREDITIONS_ALINEADOR` | `c` (the default) uses the compiled aligner; `python`, the Python one |
| `FOUREDITIONS_COLMENA` | `c` (the default) uses the compiled abbreviation walk; `python`, the Python one |
| `FOUREDITIONS_PURE_PY` | `1` ignores all compiled Python modules; `regenerate` then refuses to run |
| `FOUREDITIONS_COLLATE_PY` | `1` ignores the compiled `collate` module |
| `COLACIONADA_CAMINO_PROPIO` | `0` sends the Paṭṭhāna, and Eᵉ in the Yamaka and the Cūḷaniddesa, back to the general engine |
| `FOUREDITIONS_MS`, `FOUREDITIONS_KE` | set to `1` by the CLI; `0` turns off Mᵉ or Kᵉ |
| `FOUREDITIONS_MS_SPAN`, `FOUREDITIONS_KE_SPAN` | `0` turns off the longer Mᵉ or Kᵉ window |
| `FOUREDITIONS_CE_WINDOWS` | `0` turns off the prepared windows of Cᵉ (`data/units/ce-ventanas.json`) |
| `FOUREDITIONS_MS_BOOKS` | `0` reads Mᵉ by the row's id and its windows instead of the whole-book mapping (`sources/ms_books.py`) |
| `FOUREDITIONS_PTS` | PTS source; default `gretil` |
| `FOUREDITIONS_PTS_LIMPIO` | `0` does not use the cleaned PTS files |
| `FOUREDITIONS_PTS_XML` | `0` takes the text of a PTS page from the cleaned files, not from its XML |
| `FOUREDITIONS_CE_XML` | `0` takes the words of a Cᵉ page from its sheet, not from its XML |
| `FOUREDITIONS_CACHE_LEXICO_PTS` | `0` does not keep the hyphen counts on disk |
| `FOUREDITIONS_SALIDAS` | output folder; set by `regenerate` |
| `FOUREDITIONS_VERIFY_CORES` | processes used for verification; as `COLACIONADA_PROCESOS` |
| `FOUREDITIONS_DPD` | path of a DPD database; it is read from its copy in `/dev/shm` |
| `FOUREDITIONS_WORD_INDEX` | folder of the word-index PDFs |
| `FOUREDITIONS_SCANS_PTS`, `FOUREDITIONS_SCANS_BJT`, `FOUREDITIONS_SCANS_REPO` | scan folders |
| `FOUREDITIONS_EMBEDDER` | model folder for one verification criterion |
| `FOUREDITIONS_ACTOR` | name recorded in review decisions |
| `COLACIONADA_PROCESOS` | worker processes for `regenerate`: always three (`config.runtime.CORES`); only a lower number is obeyed |
| `COLACIONADA_RSS_MAX_MB` | memory limit per worker; default 1800 |
| `COLACIONADA_DESTINO` | XML output folder; set by `sn1-full` |
| `COLACIONADA_CONSERVA_FUSION` | `1` keeps clear vowel fusions |
| `COLACIONADA_SIN_CACHE` | `1` disables caches (`--no-cache`) |
| `COLACIONADA_REVISA` | `0` skips the reviewer (`--no-review`) |
| `COLACIONADA_VEREDICTOS` | `0` ignores saved verdicts (`--review-all`) |
| `COLACIONADA_SUBVARIANTES` | `1` adds apparatus reports (`--with-subvariants`) |
| `COLACIONADA_NO_REVISAR` | units the reviewer skips |
| `COLACIONADA_CACHE_POR_UNIDAD` | `0` turns off the per-unit cache |
| `COLACIONADA_VUELTA_ENTERA` | `1` repeats whole verification rounds |
| `COLACIONADA_CACHE`, `COLACIONADA_CLAVES_VALIDAS`, `COLACIONADA_VERDAD`, `COLACIONADA_VUELTAS` | internal |
