# Tipitaka camboyano (edicion jemer) — corpus extraido e indice de locus

Copia de trabajo del corpus camboyano usado por el proyecto "Edicion de Camboya
(Pali-Camboyano)" e integrado en foureditions como testigo Kᵉ.

## Contenido

- canon/: 96 tomos en JSON, esquema 1.5. Es la referencia congelada: no editar a mano.
- Canonical/: 96 TXT derivados de canon/ en sintaxis compatible con RTE. La
  numeracion de pagina es de exportacion, no la impresa.
- ke-loci.tsv: una fila por unidad canonica de foureditions con locus, cita y
  cobertura camboyana. Es el indice que lee build_foureditions.py.
- ke-volumes.json: metadata de los 96 tomos (numero, id, titulo, archivo PDF).
- ke-headers.json: encabezados corrientes que el lector ke.py elimina del cuerpo.
- SHA256SUMS.canon, SHA256SUMS.Canonical y SHA256SUMS.loci: hashes.

## Procedencia

- Proyecto de origen: Edicion de Camboya (Pali-Camboyano), directorio bedok_downloads.
- Manifiesto de referencia 1.5: SHA-256
  56e13ac3f051a29d51cd21bb0b3ea600e53d390deeb2a6c2495bf4aa226942de
  (reproducibility/manifest-1.5-reproducible.json).
- Alineacion camboyana contra la edicion tailandesa: SHA-256
  a7144fdc96bf0696c08520cc7f302783e959258f616dfc2bfa626cb243d2796c
  (txt/alignment.jsonl del proyecto de origen).
- ke-loci.tsv se genera en el proyecto de origen con build_khmer_loci.py,
  leyendo esa alineacion, txt/passages/rte.jsonl, txt/passages/running-headers.json
  y foureditions.tsv. El script y sus entradas se citan en el README de origen.
- Fecha de copia: 2026-11-20.

## Integracion en foureditions

- Sigla nacional: Kᵉ (codigo interno ke).
- Cita: (Kh) volumen pagina; localizador interno: archivo:lineas, con varios
  tramos separados por punto y coma cuando la unidad no es continua.
- Lector: src/foureditions/sources/ke.py.
- Colacion: ke entra en WITNESSES y en el aparato como Kᵉ.
- Cobertura: 5.997 de 6.995 unidades canonicas tienen locus camboyano.
  998 no lo tienen (RTE 41-45 y obras que solo tiene PTS).
  Banderas: ke:parcial (4.087), ke:pagina-inferida (1.090),
  ke:pagina-desconocida (4), ke:multi-volumen (6), ke:ausente (998) y
  ke:no-confirma (1.172, texto VRI y camboyano con menos de la mitad de
  vocabulario comun; no se cuarentena, se marca).

## Regeneracion

Desde el proyecto de origen:

- python3 reproduce_canon.py verify
- python3 json_to_txt.py export --replace
- python3 run_pipeline.py audit
- python3 build_khmer_loci.py

En foureditions:

- PYTHONPATH=src python3 -m foureditions.cli.build_foureditions
- PYTHONPATH=src python3 -m foureditions.cli.build_json

## Limites

- canon/ no se modifica en las etapas posteriores.
- La copia no incluye los PDF originales.
- Los TXT son una exportacion: igualdad de contenido verificada, no certificacion
  filologica.
- La licencia de la edicion camboyana esta en tramite. Hasta resolverla, este
  corpus no debe presentarse como redistribuible: la CC0 del proyecto cubre el
  codigo y los indices propios, no el texto de la edicion.
