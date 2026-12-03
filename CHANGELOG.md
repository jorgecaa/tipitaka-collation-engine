# Changelog

## 0.1.0 — unreleased

- Builds SN 56.11 (63 variants) and SN I (4,331 variants, tables only).
- Bundles the sandhi splitter. A missing splitter is now an error.
- `build` and `clean` remove only what they can make again.
- States separate licences for code, splitter data and source texts.
- Reproduces the full SN I XML byte for byte with `regenerate`.
- Cᵉ updated to tipitaka.lk commit ae84b8fb (1 December 2026), with its frequency
  table and search index. The XML files now differ from those made with the older text.
- Includes the source texts; requires `dpd.db` for the full XML.
- Collation leaves one processor core free, runs at low priority and limits its
  processes to the memory available.
- Adds the Cūḷaniddesa page table needed by the full collation.
- Documents the engine rules, settings and the `regenerate` command.
