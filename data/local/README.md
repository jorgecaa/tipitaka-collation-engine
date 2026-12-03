# Local copy of the Cambodian text (Kᵉ)

The Cambodian text has no public GitHub download. This working copy comes from
the Cambodian edition distributed by a Taipei group, free of charge.

Files:

- `39-sn11.txt`: volume 39, body of SN 56.11 with its lines and pages.
- `29-sn1.txt` and `30-sn2.txt`: volumes used by the SN I volume test.
- `ke-volumes.json`: metadata for the 96 volumes.
- `ke-headers.json`: running headers removed by the reader.
- `ke-page-basis.json`: pages whose number is printed or inferred.

`python -m demo fetch` copies these files to `data/raw/khmer/` and verifies their
SHA-256 against `sources.lock.json`. The text is not modified.
