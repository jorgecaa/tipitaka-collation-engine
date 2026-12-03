# LACK.md — Missing information

Updated 2026-12-03. Of the 20 gaps listed before, 17 are now documented in
`docs/rules.md`, `docs/units.md` and `docs/sources.md`. These three remain:

| ID | What is missing | What it means |
|---|---|---|
| F5-01 | The log does not record every check inside the row loop. | A reader cannot trace every decision for every variant. Needs code. |
| T-02 | How the editorial correction files were made from scans. | The files can be used, but not rebuilt for another edition. Needs the editor's description. |
| T-04 | The build does not print whether the Python or compiled path ran. | It must be checked by hand. Needs code. |

To check T-04 by hand: the optional compiled path can run only if compiled
accelerators exist in `src/foureditions/accelerators/` and its switches are on.

Not all statements in the older pages were checked again against the code.
