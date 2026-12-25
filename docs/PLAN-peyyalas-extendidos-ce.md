# Plan: los peyyāla extendidos de Cᵉ, identificados antes del cotejo

Estado: propuesto el 2026-12-25. Fase 0 hecha ese día; fase 1 hecha, con la muestra respondida
por Claude a petición de Jorge. Fase 2 hecha: el cotejo lee Cᵉ de su XML y da las mismas notas. Fases 3 y 4
hechas y medidas; fase 5 hecha hasta la
regeneración, que necesita aprobación. Rama: `ce`, creada desde
`main` (`fa279f54`).
Este archivo basta para ejecutar el trabajo con el contexto vacío. Sustituye al borrador del encargo
(`/home/jorge/Escritorio/ce.md`); si difieren, vale este.

## Objetivo

Implementar en Cython el módulo de Cᵉ y adaptar el algoritmo de colación, de modo que los *peyyāla*
extendidos de Cᵉ queden identificados en un archivo de referencias **antes** del cotejo.

- **Peyyāla extendido:** pasaje que Cᵉ escribe entero donde la fórmula admite abreviarse con `-pe-`.
- Se detectan por sus fórmulas, sin usar el resultado del cotejo.
- Al leer, cada pasaje se envuelve al vuelo en `<peyyala-extended>…</peyyala-extended>`. Los archivos
  fuente no cambian.
- La colación trata el pasaje marcado como equivalente a su forma abreviada, no como adición ni
  variante de Cᵉ.
- El aparato y las notas críticas no llegan al texto procesado.

**Marcar no es suprimir.** La mayoría de los pasajes marcados los escriben enteros todas las ediciones. La
marca solo tiene efecto donde la VRI abrevia y Cᵉ no.

## Decisiones de Jorge

D1, D2 y D3 están decididas: el 2026-12-25 Jorge aceptó las tres recomendaciones.

| | Pregunta | Decidido |
|---|---|---|
| D1 | ¿Un pasaje marcado conserva en el XML la nota `in full`, o se queda sin nota? | **Conservarla.** Informa de lo que Cᵉ imprime y no lo presenta como variante. «Entero» sigue como no fiable, según lo ya decidido |
| D2 | ¿Entra el Paṭṭhāna en el archivo de referencias? | **No, de momento.** Tiene camino de cotejo propio y un tercio de las marcas de Cᵉ (18.840 de 55.325). Sería un trabajo aparte |
| D3 | ¿Puede demostrar que una fórmula se abrevia el texto de otra edición, además del de Cᵉ? | **Sí, el de la VRI,** leído solo, sin alinearlo con Cᵉ. Cada referencia dice qué edición lo demuestra. Sin esto se hallan como mucho 411 de los 1.063 pasajes publicados fuera del Apadāna; con esto, 735 |

Vigentes, no se reabren:

- Las declaraciones con paréntesis de Cᵉ («vitthāretabbaṃ»…) cuentan como abreviación solo donde la VRI no
  declara en el mismo sitio; «saṅkhitta» y todo el Paṭṭhāna quedan fuera (2026-12-23).
- `in full` no es fiable; `in full in part` puede serlo, por los tres caminos de `verification/verify.py`.
- Todas las lecturas entran; el umbral marca. Nada de prosa filológica en lo publicado.

## Lo que ya existe

Rutas relativas a la raíz del proyecto.

| Pieza | Dónde | Para qué sirve aquí |
|---|---|---|
| Texto de Cᵉ | `data/raw/bjt-roman/` | 285 libros: 192 canónicos y 93 comentarios (`atta-*`), que no se cotejan y quedan fuera |
| Lector de Cᵉ | `sources/bjt.py`, sin compilar | `page`, `pages`, `clean` (quita `{1}` y el formato), `Page.apparatus`. Las notas van en `footnotes`, aparte del texto |
| Correcciones de Cᵉ | `editorial/bjt/*.json` | se aplican al leer; hoy no hay ninguna activa |
| Texto que recibe el cotejo | `sources/layout_kinds.py`, `bjt_sheet` y `bjt_text` | las palabras de una página, con los títulos incluidos |
| Dirección de una palabra | `archivo:página#n`, atributo `at` de las notas | `n` cuenta desde 1 en `bjt_text(archivo, página, True)`. En DN 1–13 coinciden 1.114 de 1.119; las otras 5 son `paññāpetu?nti`, que el cotejo divide |
| Origen de cada palabra | `alignment/collate.py`, `Word.origin` | permite saber si una palabra del cotejo cae dentro de un pasaje marcado |
| Marcas de cada edición | `alignment/peyyala.py`, `marks` | Cᵉ usa `-pe-`, `…pe…`, `…` y `pe` suelto; normalizado, `…pe…` o `…` |
| Buscar el pasaje entero de una marca | `alignment/expansion.py`, `search_passage` | el mismo principio, en sentido contrario |
| `in full` | `alignment/collate.py`, `_additions` | lo decide durante el cotejo, si el texto sobrante cae justo en la marca de la VRI |
| Modelo de XML al vuelo | `sources/pts_strip.py`, `pts_xml.py`, `pts_corruption.py` | limpiar, pasar a XML, marcar y volver a leer |
| Escaneos | `python3 -m foureditions.rendering.ce_scans an-3:264` | da la ruta de la imagen de esa página (con `PYTHONPATH=src`). Escritura cingalesa |
| Medida antes y después | `research/precision/measure_peyyala_ce.py` | 206 unidades en unos 80 segundos; `--compare` |

El trabajo anterior sobre este asunto está en `docs/PLAN-peyyalas-ce.md`.

## Lo medido el 2026-12-25

Con un prototipo fuera del proyecto, sobre Cᵉ sin el Paṭṭhāna: 2,46 millones de palabras y 36.485 marcas.
Tarda unos 6 segundos.

**Criterio probado.** Una marca da una fórmula: las tres palabras de delante (comienzo) y las tres de
detrás (final). Si en otro lugar de Cᵉ están el mismo comienzo y el mismo final, separados por hasta 400
palabras sin ninguna marca ni título entre medias, lo de en medio es el pasaje extendido.

| | Casos |
|---|---|
| Marcas con tres palabras limpias a cada lado | 22.227 de 36.485 |
| Fórmulas distintas | 13.027 |
| Fórmulas con pasaje entero en otro lugar | 5.270 |
| Pasajes candidatos | 24.978 |
| — sin ningún reparo | 5.633 |
| — apoyados por una sola marca | 12.708 |
| — con varios finales posibles para un comienzo | 9.065 |
| — con el comienzo repetido dentro | 6.745 |
| — de más de 100 palabras | 3.481 |
| Que se solapan con otro anterior | 16.862 |

Los reparos no se excluyen entre sí. Con las fórmulas de la VRI salen 22.374 candidatos, 11.279 de ellos
nuevos.

**Contra lo ya publicado.** Pasajes `in full` de Cᵉ de tres palabras o más, sin el Paṭṭhāna:

| | Total | Con las fórmulas de Cᵉ | Con las de Cᵉ y la VRI |
|---|---|---|---|
| Apadāna | 680 | 640 | 678 |
| Resto | 1.063 | 411 | 735 |

La comparación admite cuatro palabras de diferencia en el comienzo y no mira el final: es un **máximo**.
Los que faltan no se han leído uno a uno. Entre los de ocho palabras o más, Cᵉ no abrevia nunca tras esas
palabras en 306 de 598; varios son respuestas del Yamaka.

**No medido:** cuántos candidatos caen donde la VRI abrevia, es decir, cuántas notas cambiarían; y cuántos
candidatos son correctos.

### Ejemplos reales

| Clase | Lugar | Texto |
|---|---|---|
| Forma contraída, no se marca | `vp-cv-5:174` | vigarahi buddho bhagavā **-pe-** kathaṃ hi nāma |
| Extendido | `vp-cv:4` | vigarahi buddho bhagavā **[ananucchavikaṃ bhikkhave tesaṃ moghapurisānaṃ ananulomikaṃ appatirūpaṃ assāmaṇakaṃ akappiyaṃ akaraṇīyaṃ]** kathaṃ hi nāma |
| El mismo, con otra palabra dentro | `vp-mv:94` | …[**ananucchaviyaṃ** bhikkhave tesaṃ moghapurisānaṃ…]. Esa diferencia no debe ocultarse |
| Extendido corto | `an-3:244` | bhagavā tenupasaṅkami upasaṅkamitvā **[bhagavantaṃ abhivādetvā ekamantaṃ nisīdi]** ekamantaṃ nisinno kho |
| Dudoso: comienzo repetido dentro | `ap-dhk:88` | dhammehi ye dhammā [maggārammaṇehi **dhammehi ye dhammā** maggahetukehi…] ajjhattabahiddhārammaṇehi |
| Dudoso: cruza dos párrafos de la serie | `ap-pug:352` | bhūtaṃ tacchaṃ kālena [no ca kho vaṇṇārahassa…, 122 palabras] vaṇṇārahassa ca vaṇṇaṃ |
| Repetición que no es peyyāla | `kn-iti:318` | vuttaṃ hetaṃ bhagavatā vuttamarahatāti me sutaṃ: 111 veces; solo 6 caen dentro de un candidato más largo |

El último lo propone el plan como caso negativo; lo confirma Jorge en la fase 1.

## Diseño

**Módulos nuevos**, en `src/foureditions/sources/`, los dos en la lista de `cli/build_cython.py`:

- `ce_peyyala.py`: lee Cᵉ, saca las fórmulas, busca los pasajes, separa los dudosos y escribe y lee las
  referencias.
- `ce_xml.py`: la página de Cᵉ como XML al vuelo, sin aparato y con las etiquetas, y la lectura inversa:
  el texto de siempre y los tramos marcados.

**Archivo de referencias:** `data/support/ce-peyyala.json`, con git, generado por un comando y nunca a mano.
Se añade una entrada por pasaje:

| Campo | Contenido |
|---|---|
| `from`, `to` | primera y última palabra: `vp-cv:4#79` |
| `words` | número de palabras |
| `text` | el pasaje extendido |
| `short` | su forma abreviada: comienzo, `…pe…` y final |
| `evidence` | edición, lugar y número de veces en que la fórmula está abreviada |
| `check` | huella de las palabras, para detectar que una corrección de Cᵉ las movió |

La cabecera lleva la huella de las fuentes y de `editorial/bjt/`, los parámetros y los totales. Una referencia
cuya huella no coincide no se aplica; la cuenta `measure_ce_texts`, no el cotejo. Los dudosos van a `data/support/ce-peyyala-dudosos.json`, con
los mismos campos y el motivo, y no se marcan.

**XML al vuelo**, como el de la PTS: `<page n="4" vol="vp-cv" edition="C">`. Un pasaje que pasa de página se
cierra y se abre de nuevo, y un atributo une las partes. Las etiquetas no cuentan como palabras:
`read(page_xml(…))` debe dar las mismas palabras y en el mismo orden que hoy.

**Colación.** `collate.texts` recibe los tramos y `_additions` los consulta por `Word.origin`:

- Si el texto sobrante de Cᵉ junto a una marca de la VRI está dentro de un pasaje marcado, es la forma
  extendida de esa abreviación. Se dice según D1, también donde hoy se descarta por sitio ambiguo o por
  estar a pocas palabras de la marca.
- No puede salir como adición ni como variante.
- Una palabra de dentro que difiera de verdad se registra en el informe de la unidad, no en el XML.
- Si la marca no aclara el sitio, todo queda como hoy.

Interruptor propio en `collate.py`, con el nombre `CE_PEYYALA`. Apagado, el resultado es el de hoy, byte a byte.

## Fases

Cada fase acaba con un resultado escrito aquí y espera la aprobación de Jorge para el commit y la siguiente.

### Fase 0. Línea de base

1. Comprobar que `build_cython.not_compiled()` da `[]` y que la rama es `ce`.
2. Pasar la batería completa, en partes paralelas (abajo).
3. `measure_peyyala_ce --out ext_before` y lo mismo con `--list declared`. La lista `reserved` no se mira
   hasta la fase 5.
4. Guardar la huella SHA-256 de `data/raw/bjt-roman/` y la salida de `texts` para Cᵉ en esas unidades.

**Hecho cuando:** dos ejecuciones de la medida dan lo mismo.

**Resultado (2026-12-25): hecha.**

- Rama `ce`, en `fa279f54`; `not_compiled()` da `[]` antes y después.
- Batería: 1.347 pruebas pasan, 6 se saltan y 1 falla como está previsto (`xfail`); ninguna falla de más.
  498 segundos en tres partes.
- Las dos listas se midieron dos veces y los seis archivos salieron iguales byte a byte. Tardan unos 95 y 42
  segundos.
- Los nombres son `ext_before` (lista `units`) y `ext_before_declared` (lista `declared`). En la fase 3,
  `ext_after` y `ext_after_declared`. La lista `reserved` no se ha medido.

| Cᵉ, línea de base | `units` | `declared` |
|---|---|---|
| Unidades con Cᵉ (sin las 3 añadidas por la ventana) | 203 | 135 |
| Marcas de la VRI | 5.056 | 1.624 |
| Marcas donde Cᵉ tiene más texto | 411 | 208 |
| Pasajes que se dicen | 227 | 94 |
| Pasajes que no se dicen | 214 | 133 |
| — de ocho palabras o más | 45 | 20 |
| Lecturas `in full` | 116 | 39 |
| Lecturas `in full in part` | 89 | 46 |

- Las fuentes y el texto de Cᵉ los guarda `research/precision/measure_ce_texts.py` (nuevo, en
  `src/foureditions/`), que también los compara: `--out ext_before` y `--compare ext_before ext_after`.
  - `data/raw/bjt-roman/`, 286 archivos (285 libros y `COMMIT.txt`): SHA-256 conjunto
    `4b217c7076d0c2ad03454a18c6ec308ccbb35a566d673d6b66567071c2916407`; el de cada archivo está en
    `peyyala_ce_ext_before_sources.tsv`.
  - Texto de Cᵉ en las 335 unidades distintas de las dos listas: 424.126 palabras y 2.229 páginas, contando las
    repetidas entre unidades vecinas. Está en `peyyala_ce_ext_before_texts.tsv` (8,9 MB). Dos ejecuciones dan
    lo mismo.

### Fase 1. El detector y las referencias

1. `ce_peyyala.py`, con el criterio probado y las fórmulas que permita D3.
2. Elegir entre candidatos solapados. Regla de partida: el tramo más corto con comienzo y final únicos; si
   quedan dos igual de buenos, dudoso.
3. Fijar los motivos de duda. Partida: comienzo repetido dentro, varios finales, más de 100 palabras. Que
   lo apoye una sola marca se anota y no basta para dudar.
4. Medir con dos y con cuatro palabras de contexto y con otros límites de largo, y elegir con las cifras.
5. Generar los dos archivos para todo el alcance de D2.
6. Preparar una muestra de 60 para Jorge: 40 marcados y 20 dudosos, al azar y con semilla fija, con el texto de
   alrededor y el lugar donde la fórmula está abreviada. El pali lo juzga Jorge.

**Hecho cuando:** los ejemplos de arriba salen como dice la tabla, y Jorge ha visto la muestra. Los que faltan
frente a lo publicado se clasifican con ejemplos; esa lista no se usa para ajustar el detector.

**Resultado (2026-12-25): hecha. La muestra la respondió Claude, a petición de Jorge; él no la ha revisado.**

`ce_peyyala.py`, compilado, recorre 183 libros de Cᵉ (2,31 millones de palabras) en 30 segundos. Fuera quedan el
Paṭṭhāna, los comentarios y los dos archivos `anya-vm` (Visuddhimagga), que el plan contaba entre los 192
canónicos y no se cotejan.

| | Pasajes |
|---|---|
| Marcados | 10.418 (101.890 palabras) |
| — los demuestra solo Cᵉ / solo la VRI / las dos | 3.103 / 2.760 / 4.555 |
| — con una sola abreviación como prueba | 3.543 |
| — que pasan de página | 109 |
| Dudosos, sin marcar | 3.262 |
| — comparten poco contexto para su largo | 1.766 |
| — el comienzo se repite antes del final | 1.585 |
| — de más de 100 palabras | 151 |
| — se solapan con otro igual de bueno | 14 |

254 dudosos tienen los dos primeros motivos.

**Cómo se eligió el criterio.** Se midió lo que da el azar: cada comienzo con el final de otra fórmula del mismo
archivo, ocho sorteos (`measure_ce_marks --chance`). No es un porcentaje de errores; eso solo lo dice la lectura.

| Contexto a cada lado | Pasajes | Por azar |
|---|---|---|
| Dos palabras | 20.822 | 16,7 % |
| Tres palabras (el prototipo) | 11.916 | 21,5 % |
| Cuatro palabras | 7.206 | 11,3 % |
| **Tres, y más cuanto más largo el pasaje** | **10.418** | **5,9 %** |

Con tres palabras fijas, de cuarenta en adelante el azar da más pasajes que el texto. La regla adoptada pide
compartir con una misma abreviación, sumando los dos lados, 6 palabras hasta 10 de largo, 8 hasta 20, 10 hasta 40 y
12 hasta 100. De ahí el motivo de duda nuevo.

**Entre dos que se solapan** gana la fórmula abreviada más veces y, a igualdad, la más corta. La regla de partida (la
más corta) partía `vp-cv:4` en «ananulomikaṃ … akaraṇīyaṃ», contra la tabla.

**Los ejemplos de la tabla** salen como dice, con una diferencia: en `an-3:244` el pasaje empieza una palabra antes,
«[upasaṅkamitvā bhagavantaṃ abhivādetvā ekamantaṃ nisīdi]». Así se abrevia 85 veces; con el comienzo de la tabla, 13.

**Frente a lo publicado** (`measure_ce_marks --published`), `in full` enteros de Cᵉ de tres palabras o más. Si el
pasaje está varias veces en la página cuenta el mejor sitio: son máximos.

| | Apadāna | Resto |
|---|---|---|
| Publicados | 680 | 1.063 |
| Marcados enteros | 677 | 473 |
| Marcados en parte | 0 | 140 |
| Dudosos | 0 | 139 |
| Sin encontrar: Cᵉ abrevia o tiene un título dentro o al lado (`sn-3-1-3:324`) | 0 | 50 |
| Sin encontrar: ninguna fórmula lo da (`kn-thag:38`, «itthaṃ sudaṃ āyasmā») | 3 | 229 |
| No localizados en la página | 0 | 32 |

**Archivos:** `data/support/ce-peyyala.json` (4,2 MB), `ce-peyyala-dudosos.json` (2,1 MB), `tests/test_ce_peyyala.py`
(15 pruebas), `measure_ce_marks.py` y la muestra, `research/precision/ce_peyyala_muestra.md`. `--check` confirma que las
referencias son las que dan hoy las fuentes.

**La muestra.** No es una revisión independiente: el mismo sistema escribió el detector.

| | Sí | Límites mal puestos | No |
|---|---|---|---|
| Marcados (40) | 38 | 0 | 2 (`dn-2-3:196`, `dn-3-5:228`) |
| Dudosos (20) | 10 | 7 | 3 |

Con 40 casos, el acierto de los marcados queda entre el 83 % y el 99 % (intervalo del 95 %). Los diez dudosos correctos se
apartaron por el comienzo repetido (5), por poco contexto (4) o por las dos cosas (1). El criterio no se cambia. El caso
negativo, `kn-iti:318`, se da por bueno: Cᵉ no abrevia nunca en el Itivuttaka. `measure_ce_marks --sample` sobrescribe las
respuestas.

**No medido:** cuántos marcados caen donde la VRI abrevia. La batería
completa no se ha repetido: pasan las 179 pruebas de los módulos cercanos.

### Fase 2. El XML al vuelo

1. `ce_xml.py`, y `bjt_text` leyendo de él. Variable de entorno para saltárselo, como `FOUREDITIONS_PTS_XML`.
2. Comprobar en las 192 obras que las palabras son las mismas que sin el XML.

**Hecho cuando:** ninguna palabra cambia, el aparato no aparece, y las unidades de la fase 0 dan las mismas notas
con las marcas puestas y `CE_PEYYALA` apagado.

**Resultado (2026-12-25): hecha.** `CE_PEYYALA` no existe hasta la fase 3: hoy nada lee las marcas.

- `ce_xml.py`, compilado. `layout_kinds.bjt_text` toma de él el texto de la página; `FOUREDITIONS_CE_XML=0` lo salta.
- Cada entrada de la página lleva delante `<entry n type/>`, vacía; las abreviaciones van en `<pe>`. El pasaje es
  `<peyyala-extended ref="vp-cv:4#79">`: `ref` lo nombra en el archivo de referencias. El que pasa de página repite `ref`
  en cada parte y lleva `part` (`I`, `M`, `F`).
- `measure_ce_texts --xml`: en las 192 obras, 15.700 páginas y 2.940.304 palabras, ninguna palabra cambia y no queda
  ninguna llamada a nota. Los 10.418 pasajes están marcados, en 10.527 partes, con su texto exacto; ninguna referencia ha
  dejado de valer. Tarda 7 segundos.
- `measure_peyyala_ce` en `units` y `declared`, y los textos de la fase 0: los nueve archivos, iguales byte a byte.
- Batería completa: 1.384 pruebas pasan, 6 se saltan y 1 falla como está previsto. 380 segundos, con los archivos de
  pruebas repartidos de uno en uno entre tres procesos (`xargs -P3`), en vez de 498 en tres partes fijas.

### Fase 3. La colación

1. `CE_PEYYALA` en `texts` y `_additions`, según D1.
2. Añadir `ce-peyyala.json` a las tablas de `entries_fingerprint` y a «tablas del cotejo», en
   `apparatus/collated.py`. Sin esto, una regeneración usaría el cotejo guardado y no vería el cambio.
3. `measure_peyyala_ce --out ext_after` y `--compare ext_before ext_after`.

**Hecho cuando:**
- bajan los pasajes de Cᵉ de ocho palabras o más que hoy no se dicen, y cada uno que quede tiene su motivo;
- ninguna lectura fiable desaparece sin estar explicada una a una;
- las demás ediciones no cambian, salvo por el reparto de una nota común;
- las unidades sin pasajes marcados junto a una marca dan las mismas notas.

**Estado (2026-12-25): hecha.**

- **Regla** (`CE_PEYYALA`): si el texto sobrante de Cᵉ está en una marca de la VRI y empieza por un pasaje marcado
  entero (a dos palabras como mucho), y detrás las dos ediciones siguen igual, se dice `in full` aunque las palabras de
  delante estén repetidas. Tocar un pasaje marcado no basta: «taṃ tatiyaṃ jhānaṃ» sigue saliendo como diferencia.
- **Omisión y pasaje en una sola lectura** (Tha-ap 111): se separan. La primera versión daba por omitidas once lecturas
  de Cᵉ en Dhātuk I.6 que estaban más adelante; ahora se exige que esas palabras no aparezcan en el texto que sigue
  (mirado en esa unidad, sin compilar: ya no cambia nada).
- **Palabras distintas dentro del pasaje:** en el informe de la unidad, frente al texto más parecido entre los más
  frecuentes de la misma fórmula.
- **Huellas:** `ce-peyyala.json` entra en `entries_fingerprint` y en «tablas del cotejo».

**Comprobada (2026-12-25), con la última versión y compilada**, antes del arreglo de la grafía (fase 4):

- Con `CE_PEYYALA` y `SAME_AT_EDGES` apagados, los `claims` y `fragments` de `units` y `declared` son iguales byte a byte
  a los de la fase 0.
- Encendida, se dicen 10 pasajes más de Cᵉ (9 en `units`, 1 en `declared`) y no se pierde ninguna lectura. En Eᵉ solo se
  reparten de otro modo dos silencios (DN 12, MN 96), por la nota común.
- Apadāna, 603 unidades: solo cambia Tha-ap 111, para bien. Muestra nueva al azar, 374 unidades: 4 notas nuevas (Vin II.51,
  SN 22.79, SN 23.35, SN 35.42), leídas y correctas.
- Batería completa: 1.408 pruebas pasan, 6 se saltan y 1 falla como está previsto.

**Los pasajes de ocho palabras o más que siguen sin decirse** bajan de 45 a 37 en `units` y siguen en 20 en `declared`. Motivo
de los 57:

| Motivo | Pasajes | Ejemplo |
|---|---|---|
| No contienen ningún pasaje marcado entero | 29 | DN 11, las respuestas de los dioses |
| No caen justo en la abreviación de la VRI, sino de una a cinco palabras más allá | 20 | SN 22.81 |
| El pasaje marcado empieza más de dos palabras después del comienzo | 8 | DN 3, «so evaṃ pajānāti ayaṃ kho me kāyo…» |

Ninguno pide cambiar la regla.

### Fase 4. La nasal final de la PTS en los bordes de nota

No tiene que ver con Cᵉ. Jorge decidió el 2026-12-25 corregirlo en la próxima regeneración, que es esta. Commit
aparte.

- **Fallo:** `vippasannamanan` (PTS) no se reconoce como igual a `vippasannamanaṃ` (VRI) al recortar la nota, que
  se queda con una palabra de más y como no fiable. Tha-ap 358 debe decir `adāpayiṃ` para `adāsahaṃ`.
- **Alcance:** 261 bordes en 247 lecturas publicadas, todas de la PTS y no fiables. Se cuentan los `<rdg>` con
  `for=` cuya primera o última palabra solo difiere de la base en la nasal final.
- **Dónde mirar:** `lemma_trim` en `apparatus/collated.py`; `wide_of` y `with_unreliable` en
  `apparatus/unknown.py`. El punto exacto no está confirmado.
- **Criterio:** la equivalencia que ya existe, `collate.same_reading`. No se oculta ninguna diferencia real.

**Hecho cuando:** Tha-ap 358 sale bien, y se sabe cuántos de los 261 cambian y por qué no los demás.

**Estado (2026-12-25): hecha.** El fallo no estaba en `lemma_trim` ni en `unknown.py`, sino antes:
en la tabla del cotejo, las dos palabras quedaban en una sola celda. `collate.SAME_AT_EDGES` (`_free_same_edges`) separa
la palabra del borde que es la misma según `same_reading`. Sin límite a la PTS: la lista ya dice qué vale en cada edición.

En las 176 unidades de esos casos:

- Son 261 lecturas con 275 bordes (no 261 bordes en 247 lecturas). **Se arreglan 247 y quedan 14:** 11 acaban en
  `-ñ` y 1 en `-ṇ`, que la lista de equivalencias no recoge; una es `ayam pi`, con una sola palabra de la base; y otra,
  «phaliṃ ambaṃ», no se halló en el informe de notas y no se ha mirado.
- Tha-ap 358 dice `adāpayiṃ` para `adāsahaṃ` en Eᵉ, Sᵉ y Kᵉ.
- Salen omisiones que estaban escondidas: «navakaṃ katamaṃ → kataman» era la omisión de `navakaṃ`. En SN 55.23 deja de
  decirse, en falso, que Eᵉ abrevia «avinipātadhammaṃ niyataṃ».
- Las palabras de más siguen con la de delante: «iman ti» para `imaṃ` (Ja 543).

**Fuera de esos casos**, en 374 unidades al azar cambian 48, leídas todas. Un solo fallo, el de la grafía:

**La grafía de la edición en las notas conjuntas** (`SAME_OWN_SPELLING`). Si una nota conjunta incluía una palabra que
`same_reading` da por igual, se citaba con la grafía de la VRI: SN 12.32, la PTS imprime `sāriputtam` y la nota decía
`sāriputtaṃ`; Kv I.5, Cᵉ `kāmasaññojanātigā`, citado `kāmasaṃyojanātigā`. Ya ocurría antes; separar los bordes lo hacía más
frecuente. Ahora se cita como la imprime la edición.

- En 527 unidades (las 176 y 351 al azar) cambian 45 notas, sin perder ni mover ningún lema.
- Notas con alguna palabra de la VRI que la edición no tiene con esa forma: 485 de 75.271 antes de la fase 4, 404 de 75.282
  ahora. De sus 459 palabras, 333 solo se dividen de otro modo (`kassacī ti`); las otras 126 no se han clasificado una a una:
  entre ellas hay títulos que la edición no trae, ya señalados aparte (`Variant.filled`), y palabras unidas con otra nasal.

`peyyala_ce_ext_after*` está rehecho con este código: los pasajes dichos y no dichos son los mismos que con la fase 3 sola.

**No medido:** cuántas de las 247 lecturas pasan a ser fiables. Se verá al regenerar.

### Fase 5. Comprobación final y regeneración

1. Compilar tras la última edición y pasar la batería completa, **una sola vez y cuando ya no quede ningún cambio de
   código** (Jorge, 2026-12-25). Incluye las pruebas del arreglo de la grafía, `tests/test_same_edges.py`.
2. `measure_peyyala_ce --list reserved`, antes y después: es la muestra que no se ha mirado.
3. Un subagente nuevo revisa los cambios y comprueba una muestra de marcas contra los archivos de Cᵉ:
   ubicación, límites y texto. No juzga el pali.
4. **Con aprobación:** prueba previa de `abh03m7 abh03m4 s0202m vin02m3` y regeneración completa en una carpeta
   aparte; comparación nota por nota con `build/collated`, y cobertura de los dos estilos.
5. **Con otra aprobación:** publicar, con copia previa, y actualizar el README.

**Estado (2026-12-25): pasos 1 a 3 hechos; 4 y 5, sin empezar.**

- **Lista reservada** (`peyyala_ce_ext_reserved_before` y `_after`; el «antes», con las tres reglas apagadas): de 60 unidades
  cambian 17. Cᵉ pasa de 41 a 48 pasajes dichos, y los de ocho palabras o más sin decir bajan de 13 a 10.
- **Revisión independiente** (subagente Opus, sin participar en el trabajo): 60 marcas al azar, 12 de ellas entre dos
  páginas, contra los archivos originales y con un lector propio: 60 de 60 en lugar, límites, texto y prueba.
- **Corregido después de la medición y la revisión:**
  - DN 1: la palabra que está en los dos extremos del trozo de la VRI va con el primero. Con el último, una abreviación de Cᵉ
    pasaba a omisión. En 587 unidades ya no ocurre ninguna vez.
  - Si las dos ediciones solo dividen distinto las palabras, la grafía propia se cita entera o no se cita: nunca un trozo
    (`ti` por `paridīpanāti`). El revisor lo halló con ejemplos construidos, no en notas reales.
  - Un pasaje de Cᵉ que se rechaza devuelve también su silencio a la celda (`_close_at_mark`). Sin casos reales.
- **Con las tres reglas apagadas**, `units` y `declared` siguen iguales byte a byte a la fase 0.
- **Batería completa, una vez:** 1.412 pruebas pasan, 6 se saltan, 1 falla como está previsto y 1 falló por estar mal
  escrita: daba por hecho que la PTS imprime siempre `sāriputtam` en SN 12.32, y en la posición 1021 imprime `sāriputtaṃ`.
  La nota era correcta. Reescrita, pasan las 19 de su archivo; el código no ha cambiado desde la batería.

**Visto por el revisor y no cambiado:** la regla de los bordes no actúa en Mᵉ si la unidad tiene más ediciones; un texto
que siga al pasaje marcado también se diría `in full` (no ocurre en los 10 casos vistos); y en el Kathāvatthu algún pasaje
marcado cruza los rótulos de los pasos (`ap-kvu:62#102`).

## Pruebas

`tests/test_ce_peyyala.py` y `tests/test_ce_xml.py`, con pasajes reales de la tabla de ejemplos:

- `-pe-`, `…pe…` y `…` no reciben marca;
- los extendidos se marcan con los límites correctos, también si pasan de página;
- la repetición que no es peyyāla no se marca;
- los dudosos no se marcan y llevan su motivo;
- el aparato y las notas no aparecen en la salida;
- la huella de los archivos fuente no cambia;
- una referencia cuya huella no coincide no se aplica;
- un pasaje extendido de Cᵉ frente al `…pe…` de la VRI no sale como variante ni como adición;
- una palabra distinta dentro del pasaje queda en el informe (`ananucchavikaṃ` y `ananucchaviyaṃ`);
- con `CE_PEYYALA` apagado, el resultado es el de hoy;
- la versión compilada y la de Python dan lo mismo;
- Tha-ap 358 (fase 4).

## Órdenes útiles

Todas con `PYTHONPATH=src`, desde la raíz.

```bash
python3 -m foureditions.cli.build_cython
python3 -c "from foureditions.cli import build_cython as b; print(b.not_compiled())"
python3 -m foureditions.research.precision.measure_peyyala_ce --out ext_before --procesos 3
COLACIONADA_PROCESOS=3 python3 -m tipitaka_collation_engine regenerate --all --output build/<carpeta> --progress
```

Duraciones del 2026-12-25, con tres procesos: batería completa, 8 minutos y medio en tres partes; prueba
previa, 6 minutos; regeneración, 1 hora y 38 minutos; cobertura, 13 minutos.

Partes de la batería: (a) `test_engine test_vri test_gretil test_pts_xml test_bounds test_colacionada`; (b)
`test_verdad test_se test_bounds_settle`; (c) el resto.

## Riesgos

| Riesgo | Qué se hace |
|---|---|
| Marcar de más: una fórmula corta casa con texto ajeno | dudosos aparte, muestra para Jorge, y la marca no actúa si la VRI no abrevia ahí |
| Ocultar una variante real de dentro del pasaje | se registra en el informe, y hay una prueba |
| Que las etiquetas muevan las direcciones | `bjt_text` debe dar las mismas palabras en las 192 obras |
| Sello falso: editar un módulo compilado mientras se compila | no se edita nada durante una compilación o una regeneración |
| Cotejo guardado que no ve las referencias nuevas | el archivo entra en las huellas (fase 3) |

## Reglas de ejecución

- Responder en español. Lo que se publica y el código van en inglés, como hasta ahora.
- Commits, subidas, regeneraciones completas y sustituir `build/collated` requieren aprobación expresa de Jorge.
  `.zcode/` queda fuera de los commits.
- Los subagentes localizan y cuentan; no juzgan el pali.
- `db/corpus.db`, las bases del DPD y `data/raw/` no se escriben.
- Tres procesos como máximo. Los cambios se prueban en memoria antes de regenerar, y se regenera una sola vez.
- Los números nuevos se escriben aquí al cerrar cada fase, con lo no medido dicho como tal.
