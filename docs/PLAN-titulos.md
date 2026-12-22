# Plan: títulos en el cotejo

Estado: diseño, sin código (2026-12-12). Origen: nota MN 13|145 de la aplicación, donde el
título «cūḷadukkhakkhandhasuttaṃ» recibe «Kᵉ niṭṭhitaṃ» y «Cᵉ Eᵉ evaṃ me sutaṃ … nisīdi».

## Objetivo

En palabras de Jorge (2026-12-11): «Primero, el algoritmo debe ser capaz de detectar títulos».
Después, que esa detección impida notas como la de MN 13|145.

## Fase 1: medición (hecha, 2026-12-11/12)

Solo se leyeron archivos. Los scripts están en el borrador de la sesión y no se versionan.

### Cómo llega cada edición al cotejo

| Edición | ¿La fuente marca los títulos? | ¿El texto cotejado los conserva? |
|---|---|---|
| Bᵉ (VRI) | Sí: `<head>`, `<trailer>`, `rend` subhead/chapter/title/centre | Sí, salvo `<head>` de DN (no aparece en la composición; no comprobado directamente) |
| Cᵉ (BJT) | Sí: entradas `heading` y `centered` | No: `Page.text` se arma sin ellas |
| Kᵉ | No; `_heading_lines` los reconoce por palabras clave | No: se quitan del cuerpo; los colofones quedan |
| Mᵉ | Sí: tipo de segmento (rótulo o cierre) | No, desde `HEADINGS_IN = False` (2026-12-11); los cierres quedan |
| Sᵉ | No | Sí, como texto corriente |
| Eᵉ (PTS) | No | Sí, como texto corriente |

### Dónde pone la VRI el título de cada unidad (todas las unidades)

- En 5.050 unidades, el título está antes del número de párrafo de su unidad: la ventana, que se
  corta por número de párrafo, lo deja al final de la unidad anterior. Es el caso de MN 13|145.
- En 130 está al comienzo de un archivo; en 6, dentro del primer párrafo.
- En 1.190 no se encontró el título de la tabla (Tha-ap 536, Ja 356); en 489 no se pudo medir
  (párrafo no hallado o archivo ausente; Mil 248).
- Marcas: `<p rend="subhead">` 4.831; `<head rend="chapter">` 142; `<head rend="subhead">` 125;
  `rend="title"` 74; `centre`/`trailer` pocas.
- En los libros que ya se cortan por título (`CUT_BY_TITLE`: Ja, Cp, Snp, Thag, Thig, Vin; Dhp
  sin comprobar) el título queda al comienzo de su propia unidad.

### Sᵉ (todas las unidades de la tabla)

- Título en línea propia en 1.298 unidades: 1.063 al comienzo de su tramo, 235 justo antes. MN,
  DN, Ja, Kv, Dhs, Vibh, Paṭṭh, Ps, parte de SN.
- No se encontró en 4.988, sobre todo AN, SN, Thag, Tha-ap y Vin; en AN 4.87 y AN 5.204 Sᵉ no
  imprime título (empieza con «[87]»).

### Eᵉ (muestra de 8 unidades por libro)

- Cierra con título y ordinal («…suttam catutthaṃ.») en MN, DN, Kv, Nidd I, Snp, Ps y Khp.
- El nombre no aparece en SN, AN, Iti, Ud, Thag, Thig, Tha-ap, Thī-ap, Ja, Mil, Nett.
- La tabla de unidades no trae títulos de la PTS: solo la forma de la VRI (columna `title`).

### Efecto medido en el XML de 2026-12-11

- 3.923 de 6.813 unidades terminan en una nota sobre un título; en 3.037 alguna edición «no llega».
- En notas sobre un título: 1.425 lecturas no fiables y 21 fiables de cuerpo de texto con más de
  tres palabras de diferencia.

## Fase 2: diseño propuesto

### 2a. Detectar: cada edición entrega sus títulos marcados

El texto cotejado de cada edición lleva, junto a las palabras, cuáles de ellas son título.

| Edición | Regla de detección |
|---|---|
| Bᵉ | bloques `<head>`, `<trailer>` y `rend` distintos de cuerpo y verso |
| Cᵉ | entradas `heading` y `centered`, que vuelven al texto, marcadas |
| Kᵉ | las líneas de `_heading_lines`, que vuelven al texto, marcadas |
| Mᵉ | segmentos de rótulo, que vuelven al texto, marcados (revierte `HEADINGS_IN = False`) |
| Sᵉ | línea propia de hasta cuatro palabras, sin número de párrafo `[n]`, que contiene el título de la tabla |
| Eᵉ | en los siete libros de arriba: el título de la tabla seguido de ordinal o punto, al cierre |

Una prueba por edición fija la regla con casos reales: el de MN 13/14 y uno más por libro.

### 2b. Ubicar: el título de la VRI va con su propia unidad

En los libros fuera de `CUT_BY_TITLE`, la ventana de cada unidad empieza en su título y no en
su número de párrafo, y la de la anterior termina antes. Es la regla que ya rige para Ja, Cp,
Snp, Thag, Thig y Vin, extendida a todos los libros.

### 2c. Usar la marca

1. Contra un título de la VRI solo se anota un título de la edición (marcado, o reconocido por
   `title_against_title`). Desde `TITLES_AS_READINGS` (2026-12-11) esta exigencia no se aplicaba.
2. Si la edición no tiene título en ese lugar, se decide según D1.
3. El paso `unknown` no publica cuerpo de texto contra un título de la VRI.
4. Un título de la edición frente a cuerpo de texto de la VRI no se anota como lectura.

## Decisiones de Jorge (2026-12-12)

- **D1.** Edición sin título donde la VRI lo tiene: se anota «omits».
  Salvo en los libros donde la edición no imprime títulos de sutta (la PTS en AN, Iti y Ud):
  ahí no se anota «omits» (Jorge, 2026-12-12: «no recibe omits, porque son ediciones
  diferentes, prácticas editoriales diferentes y nombres válidamente diferentes»).
  La excepción vale solo ante la falta de título: dos títulos con nombres distintos
  («Nimokkho» en Eᵉ, «Nimokkhasuttaṃ» en Bᵉ) se anotan como lectura (Jorge, 2026-12-12).
  **Sustituida en parte (Jorge, 2026-12-22):** lo que solo difiere en títulos o cierres se aparta, no se
  publica como variante (`HEADINGS_NOT_VARIANTS`; `PLAN-localizacion.md`, fase 3b).
- **D2.** Mᵉ: sus rótulos vuelven al cotejo, marcados (revierte `HEADINGS_IN = False`).
- **D3.** Los colofones («…niṭṭhitaṃ tatiyaṃ») son otra categoría, distinta de título y de
  cuerpo: cada lector los marca aparte. El cierre de la PTS («…suttam catutthaṃ.») es colofón.
- **D4.** Eᵉ en libros sin títulos impresos: medir primero (abajo).

Pendiente: cómo se cotejan los colofones (por ejemplo, colofón solo contra colofón), por
decidir con la medida de la fase 2.

## Criterios de éxito

1. Detección: en cada edición, la fracción de títulos de la fuente que llegan marcados al cotejo,
   medida en una muestra revisada a mano.
2. MN 13|145 desaparece, o pasa a ser título contra título.
3. Las 3.923 unidades que terminan en nota de título bajan; se informa cuántas.
4. Lecturas de cuerpo de texto contra un título: de 1.446 a 0.

## Costo previsto

- 2a: código en seis lectores de fuentes y en `texts()`, más pruebas.
- 2b y 2c: código en `collate.py`, `collated.py` y `apparatus/unknown.py`.
- Una regeneración completa al final (unos 47 minutos a tres núcleos), y después las medidas
  de los criterios.

## Medida D4: forma de los títulos de la PTS en el GRETIL (2026-12-12)

25 unidades sorteadas por libro; se buscó el nombre de la tabla, sin sufijo, en las líneas de los
archivos anotados (`…ou.htm`) y se tomó la forma de la línea que no es texto corriente. Cada libro
tiene su propio patrón (Jorge: «en MN 1, solo va el número del sutta, y la info va en el
colofón. En el SN de Feer no es así»).

| Libro | Título al comienzo | Colofón | Ejemplo |
|---|---|---|---|
| MN | no: solo el número, centrado («3.») | mayúsculas centradas con ordinal | «CŪḶAGOSIṄGASUTTAṂ PAṬHAMAṂ.» |
| SN (Feer) | negrita con marcador y número, forma propia | — | «SN_1.2,3.9. Susimo.» |
| DN | centrado, a veces entre corchetes | con «niṭṭhitaṃ» y ordinal | «[xix. Mahā-Govinda Suttanta.]» |
| Snp, Dhp | centrado con número | mayúsculas con «niṭṭhitaṃ» | «15. Posālamāṇavapucchā (14).», «20. Maggavagga» |
| Ja | centrado con número, línea vacía arriba | ordinal | «9. Ayācitabhattajātaka.» |
| Cp, Pv, Vv | negrita centrada con número | — | «8 Goṇapetavatthu», «50 Rajjumālāvimānavatthu» |
| Bv, Vibh | mayúsculas centradas | — | «APPAMAÑÑAVIBHAṄGO.» |
| Nidd I | — | mayúsculas centradas con ordinal | «DASAMO PURĀBHEDASUTTANIDDESO.» |
| Nidd II | centrado entre corchetes, líneas vacías arriba y abajo | — | «[1. Ajitamāṇava-pucchā.]» |
| Tha-ap, Thī-ap | — | centrado, «… apadānaṃ samattaṃ.» | «Ekapuṇḍarīkattherassa apadānaṃ samattaṃ.» |
| Thag, Thig | — | nombre del thera centrado con «‖» | «Nanduttarā therī. ‖» |
| Vin | — | centrado con «niṭṭhitaṃ» | «tatiyapārājikaṃ niṭṭhitaṃ.» |
| Kv, Dhātuk | centrado, forma propia | centrado | «Arahantavaṇṇakathā.» |
| AN, Iti, Ud, Ps | no se halló forma propia en la muestra | — | — |
| Dhs, Khp, Mil | el nombre de la tabla no está en el GRETIL | — | — |

Límites: muestra de 25 por libro; el nombre también aparece en el cuerpo y en notas, lo que da
«texto corriente» en muchas unidades; formas de la PTS distintas de la tabla («Nimokkho» por
«Nimokkhasuttaṃ») escapan a la búsqueda. La regla de detección de Eᵉ será una por libro.

### AN, SN, Iti y Ud por la forma de la línea (2026-12-12)

Sobre los archivos completos, líneas cortas en negrita, centradas, en mayúsculas o con marcador.

- **SN (Feer):** 1.838 líneas en negrita con marcador de GRETIL («SN_1.1,1.2. Nimokkho.»), para
  1.862 unidades de la tabla: el título de cada sutta, en forma propia y más corta que la de la
  tabla. Vaggas y saṃyuttas en negrita y mayúsculas («CHAPTER II. NANDANA-VAGGA.», 204 + 34).
- **AN:** sin título de sutta. Cada sutta abre con su número solo, centrado («44.»; 437 líneas);
  el vagga cierra con un colofón centrado («Cakkavaggo catuttho.»). Como MN, salvo que MN sí
  lleva colofón por sutta.
- **Iti:** sin título; cada sutta abre con número y referencia en la misma línea del texto
  («1. (Ek. I.1) Vuttaṃ hetaṃ bhagavatā…»).
- **Ud:** sin título ni colofón de sutta; cada uno cierra con su número («||9||»). Solo los vaggas
  llevan título en mayúsculas centradas («VAGGA I. BODHIVAGGO.», 9).

## Estado de la fase 2 (2026-12-12, sin regenerar)

Escrito, con interruptor cada parte:

- **2a.** `sources/layout_kinds.py` marca cada palabra de la hoja como título, colofón o cuerpo:
  Cᵉ (`collate.CE_TITLES_IN`, la BJT entra con sus títulos), Sᵉ, Eᵉ (por la forma de la línea en
  cada libro), Kᵉ (`ke.TITLES_IN`), Mᵉ (rótulos y cierres, `ms_books.HEADINGS_IN`; y el título de
  sutta de la cabecera de SuttaCentral, `ms.SUTTA_TITLE_IN`, a pedido de Jorge: «Añade detección
  de títulos para Me, adicionalmente»).
- **2b.** `collate.CUT_BY_TITLE_ALL`: la ventana de la VRI empieza en el título de su unidad y
  acaba antes del siguiente, en todos los libros.
- **2c.** `collated.TITLES_BY_LAYOUT`: sobre un título de la VRI, una lectura que es cuerpo de
  texto o colofón de la edición se aparta; una omisión se aparta solo donde la edición no imprime
  títulos de sutta en ese libro (`NO_SUTTA_TITLES`). Sobre un colofón o un ordinal de cierre de la
  VRI, una lectura que es entera título o entera cuerpo de texto de la edición se aparta (D3: el
  colofón es otra categoría). Lo así apartado no lo publica `unknown` (causas `no-heading` y
  `no-title-printed`).

Probado en memoria, sin escribir el XML publicado:

| Muestra | Sin la regla | Con 2a, 2b y 2c |
|---|---|---|
| MN 14, nota del título | «Kᵉ niṭṭhitaṃ», «Cᵉ Eᵉ evaṃ me sutaṃ…» (XML de 2026-12-11) | solo «Mᵉ -sutta» |
| MN 13, «niṭṭhitaṃ» del colofón | con 2a y 2b solas: «Cᵉ cūḷadukkhakkhandhasuttaṃ» (título siguiente) | apartado |
| AN 4.141–4.150, ordinales de cierre | con 2a y 2b solas: Cᵉ trae el título del sutta siguiente en 8 y «Cᵉ Eᵉ cattārimāni» en 1 | ninguno |

Hallado y no corregido:

- SN 1.2: Eᵉ imprime «Nimokkho.», pero el cotejo la da como omisión de «nimokkhasuttaṃ» (apartada
  por puntaje 0,81). D1 pide anotarla como lectura. No corregido.
- AN 4.145: en la nota del título, Sᵉ, Kᵉ y Eᵉ quedan «fuera» del alcance (su texto no llega a ese
  sitio).
- AN 4.150 «dasamaṃ»: Cᵉ, Eᵉ y Sᵉ traen ahí el colofón del vagga («ābhāvaggo pañcamo»): es colofón
  contra colofón y se queda.
- La app (tipitaka.app-2.0) no tiene etiqueta para las causas nuevas `no-heading` y
  `no-title-printed` en `locales/en.json` y `locales/es.json`.
- Mᵉ: su título sin desinencia («…sutta» frente a «…suttaṃ») da una nota en casi cada sutta
  («Mᵉ -sutta»). No medido cuántas.

### Suite de pruebas (2026-12-12, sin regenerar)

525 pasan, 3 fallan. Corregido en el camino: la nota que solo trae Mᵉ (su título) no llevaba la
marca de Eᵉ remitido (`collate.MS_ONLY_REFERRED`); el título tomado del párrafo anterior llevaba la
página de ese párrafo y movía la ventana de la PTS (AN 3.112; `collate.TITLE_PIECE_PAGES`, salvo en
los libros de `CUT_BY_TITLE`). Siguen fallando:

- `test_cython_accelerators_load_when_compiled`: ya fallaba antes de este trabajo.
- `test_unit_xml_base_matches_collation_base_word_for_word`: compara con `build/sn56.11.xml`,
  construido antes de que el título entrara en la unidad; pide reconstruir `build`.
- `test_the_page_of_ce_bears_out_a_set_aside_reading`: con los títulos de Cᵉ en su texto
  (`CE_TITLES_IN`), la lectura de Cᵉ de Dhs I.2 «viriyaṃ virindriyaṃ viriyabalaṃ», misma dirección,
  pasa de puntaje 0,69 (apartada) a 0,891 (entra). El texto de Cᵉ solo difiere en 16 palabras de
  título. No medido cuántos puntajes de Cᵉ cambian en el corpus.

### Títulos de Cᵉ después del texto (Jorge, 2026-12-12: «Ce usa lógica impar-par para los títulos»)

Medido en el árbol de títulos de tipitaka.lk (`bjt-tree.json`), cuya página relativa se convierte
como `primera + 2·i` (`primera + i` en los 7 archivos del Paṭṭhāna): de 15.961 nodos ubicados en
archivos de paso 2, 15.069 apuntan a un título; 892 apuntan a texto. En los de paso 1, 212 de 212.
En el Jātaka la BJT alterna estrofa y título (entradas 7, 9, 11… estrofas; 8, 10, 12… «1. Apaṇṇaka-
jātakaṃ.», «2. Vaṇṇupathajātakaṃ.»…): el título va después del texto, donde la VRI pone su colofón;
igual en partes del Abhidhamma («Hetugocchakaṃ.» tras su mātikā). `layout_kinds.BJT_CLOSING_TITLES`:
ese rótulo, hallado tras la entrada del nodo por el nombre del nodo, es colofón. Marcados: kn-jat 492,
ap-yam 99, ap-dhs 79, ap-vbh 12. No cubierto: un rótulo de cierre cuyo nodo no apunta al texto que
cierra («Tikamātakā.», ap-dhs:6, sigue como título).

### Puntajes de Cᵉ con y sin sus títulos (2026-12-12)

150 unidades (una de cada 40 con página de la BJT, fuera de cuarentena y de las unidades sin
revisor), compuestas en memoria dos veces (`CE_TITLES_IN` encendido y apagado), 5 min con 3 núcleos:

| | |
|---|---|
| lecturas de Cᵉ en ambas | 2.536 |
| con puntaje distinto | 17 (0,7 %), en 14 unidades |
| de ellas, apartada → entra | 5 (4 son «omite viharati» al abrir un sutta del SN, 0,444 → 0,945) |
| lecturas solo con títulos | 109 (74 entran) |
| lecturas solo sin títulos | 177 (65 entran) |

Las lecturas que cambian se concentran en los bordes: títulos y colofones del Vinaya y del SN. Esta
medida es del aparato antes de la regla 2c, que se aplica al escribir el XML.
