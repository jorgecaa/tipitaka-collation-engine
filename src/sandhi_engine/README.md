# Sandhi splitter (bundled copy)

Copy of the C engine of `sandhisplitter`, by the project's author. It needs neither
PyTorch nor an installed DPD database.

- Code: GPL-3.0 (`LICENSE`).
- `data/`: derived from the Digital Pāḷi Dictionary (DPD), © Bodhirasa Bhikkhu,
  and used under CC BY-NC-SA 4.0 (`data/LICENSE`): attribution, no commercial
  use, same licence. DPD material was converted to binary tables; other inputs
  were also used. The origin of those inputs is recorded in `manifest.txt`.

Changes from the original: the two DPD lookup layers (`dpd_decon.bin`,
`dpd_dic.bin`) are omitted and the local database path in `manifest.txt` was
replaced. `Sandhi.dpd()` and `Sandhi.dic()` therefore return no data.
