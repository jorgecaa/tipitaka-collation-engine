# Plan: mapeo 1:1 entre la VRI y la Mahāsaṅgīti (Mᵉ)

Redactado el 2026-12-11, a pedido de Jorge: «Primero asegúrate que la alineación en Ms (o Me)
funcione bien. Esta edición deriva de VRI con algunos cambios de lectura. El mapeo debería
funcionar 1:1».

## Objetivo

Que la alineación de la Mahāsaṅgīti funcione bien, con mapeo 1:1 frente a la VRI: cada palabra
de la VRI emparejada con su palabra en Ms, de modo que cada unidad reciba exactamente su tramo
de Ms, ni más ni menos.

## Diagnóstico (mediciones del 2026-12-11)

El tramo de Ms de cada unidad sale hoy del identificador de SuttaCentral de la fila
(`ms.link`), alargado si Ms parece corta (`ms.span`, `collate.MS_SPAN`), con excepciones por
unidad (`collate.MS_NO_SPAN`) y lectura por páginas tailandesas (`collate.MS_BY_PAGES`).

Comparación VRI ↔ Ms por identificador, en las 6.838 unidades con identificador de SuttaCentral:

| Libros | Palabras de la VRI idénticas en Ms |
|---|---|
| DN, MN, AN, Ja, Mil, Peṭ, Nett, Ud, Iti, Snp, Dhp, Bv, Cp, Thī-ap | 97,5–99,5 % |
| SN, Thag, Vv, Thig, Ps, Vibh, Nidd I | 95,7–97,4 % |
| Vin | 82,3 % (en 302 unidades el identificador trae el capítulo entero) |
| Dhātuk, Nidd II, Kv | 73–87 % |
| Dhs, Paṭṭh, Yam | 7–35 % |

Cuatro fallas que producen notas de Ms que no existen:

1. **Identificadores que abarcan mucho más que la unidad (Vinaya).** Vin VI.57: 411 palabras
   de la VRI, 15.227 de Ms.
2. **Identificadores que no corresponden a la unidad (Abhidhamma, Nidd II).** Dhs I.11: 5.130
   palabras de la VRI, 1.347 de Ms.
3. **Alargamiento cuando Ms parece corta** (menos del 80 % de las palabras de la VRI), aunque
   lo sea porque abrevia o porque le falta un pasaje. SN 35.24: Ms abrevia con «…pe…», se le
   añade SN 35.25 y salen siete notas falsas «Ms inserts abhiññā pariññā». MN 10: la VRI trae
   la exposición completa de las cuatro verdades y Ms no (diferencia real), y se le añaden
   1.012 palabras de MN 11.
4. **Abreviaciones distintas en unidades cortas del SN y el AN.** Es una diferencia real entre
   las ediciones, no un error del tramo.

## La premisa, comprobada en tres libros (en memoria)

Alineación de cada libro entero de una vez con `sequences.blocks` (en C):

| Libro | Palabras de la VRI | Palabras de Ms leídas | Tiempo | Idénticas |
|---|---|---|---|---|
| MN I (MN 1–50) | 81.351 | 80.650 | 0,3 s | 97,0 % |
| Vin I (Pārājika) | 53.412 | 118.477 | 0,3 s | 92,5 % |
| Paṭṭh I | 42.186 | 184.603 | 1,6 s | 92,2 % |

En Vin I y Paṭṭh I se leyó a propósito más Ms de la cuenta. El alineador encuentra igualmente
el texto de cada unidad: Paṭṭh I.3, hoy sin tramo, sale al 92 %, y Vin I tiene 36 de sus 40
unidades por encima del 90 %. Sin explicar todavía: Vin I.39 y Vin I.40, al 0 %.

## Diseño

1. **Qué Ms le corresponde a cada libro de la VRI.** Una tabla con, para cada libro de la VRI,
   la lista ordenada de identificadores de la Mahāsaṅgīti (MN I = `mn1`…`mn50`). Se obtiene de
   los identificadores que ya tienen las unidades del libro, del primero al último en el orden
   de la copia, y se revisa a mano donde la Mahāsaṅgīti divide los libros de otra forma
   (Vinaya, Abhidhamma).
2. **Una sola alineación por libro.** Cada libro entero de la VRI se alinea con su Ms, en el
   mismo formato de letras con que se compara hoy. El resultado se guarda en caché con una
   clave que depende de las dos copias. Cada palabra de Ms conserva el segmento del que sale
   (`mn10:44.1`), que es lo que la nota cita.
3. **El tramo de cada unidad.** Lo que va de la primera a la última palabra de Ms emparejadas
   con las palabras de la VRI de esa unidad, incluido lo que Ms añade en medio. Los límites de
   cada unidad son los de la VRI. Lo que Ms añade justo en la frontera entre dos unidades:
   - un rótulo de comienzo va a la unidad siguiente;
   - un cierre (`end…`, el número del sutta) va a la anterior;
   - cualquier otra cosa va a la unidad cuyo trozo de la VRI sin emparejar está en ese hueco.
4. **Conectarlo al cotejo.** En `collate.texts`, el tramo del punto 3 sustituye a `ms.link`,
   `MS_SPAN`, `MS_NO_SPAN` y `MS_BY_PAGES`. El formato que recibe el cotejo no cambia: lista de
   (segmento, texto). Todo va detrás de una bandera, con la forma anterior disponible para
   comparar.
5. **Lo que no cambia.**
   - Si Ms abrevia donde la VRI desarrolla, Ms se queda con su «…pe…». El tramo de la VRI
     correspondiente queda sin Ms emparejada, y el cotejo lo anota como abreviación de Ms,
     como ya hace.
   - Si a Ms le falta un pasaje (MN 10, las cuatro verdades), su tramo no se completa con otro
     sutta. La diferencia queda como omisión real.

## Fases y criterios de éxito

Cada fase se mide en memoria; nada se regenera sin una orden de Jorge.

| Fase | Qué se hace | Criterio |
|---|---|---|
| 1 | Tabla de correspondencia libro VRI → Ms, para todos los libros | Ningún libro con Ms disponible queda sin asignar. Las asignaciones dudosas, listadas para revisión |
| 2 | Alineación de cada libro y tramo por unidad | Por libro, el % de palabras idénticas iguala o supera al de la medición por identificador en los suttas (96–99,5 %). En el Vinaya y el Abhidhamma, que suba (hoy 7–87 %) |
| 3 | Ninguna unidad recibe texto de otra | Comprobación automática: ninguna palabra de Ms va a dos unidades, y ningún tramo trae el comienzo de la unidad siguiente. Casos de prueba: SN 35.24, MN 10, Vin VI.57, Dhs I.11 |
| 4 | Efecto en las notas, componiendo como al regenerar pero sin escribir | Cuántas notas de Ms desaparecen y cuántas aparecen, por libro. Que no se pierda ninguna afirmación de otra edición (el problema que motivó `MS_NO_SPAN`: 738 afirmaciones perdidas el 2026-11-26) |
| 5 | Volver a probar `MS_CHECKED` y la regla de rótulos (`MS_HEADINGS_OUT`) sobre los tramos nuevos | Volver a medir las 1.715 notas del principio y las 5.982 lecturas de Ms |

Después de la fase 4: verificación por un agente Opus independiente. Contrastaría una muestra
de tramos con los archivos originales de la VRI y de la Mahāsaṅgīti, no con el resultado del
programa.

## Puntos abiertos

1. **Vinaya y Abhidhamma:** fijar con cuidado qué identificadores van con cada libro de la
   VRI. En la prueba entró también el Bhikkhunīvibhaṅga.
2. **Vin I.39 y Vin I.40:** 0 % de palabras idénticas. No se ha mirado si su texto está en
   otro identificador de Ms o si es un problema del tramo de la VRI.
3. **Unidades que comparten pasajes de la VRI:** cómo repartir las palabras de Ms entre ellas.
4. **Repeticiones largas (Paṭṭhāna):** fórmulas casi idénticas pueden emparejarse con la
   repetición equivocada. El alineador por bloques no lo impide; la fase 3 debe medirlo.
5. **Las reglas actuales sobre el tramo de Ms** (`MS_SPAN`, `MS_NO_SPAN`, `MS_BY_PAGES`)
   pasarían a ser innecesarias. Se desactivan detrás de la bandera, no se borran.

### Pendientes tras la regeneración del 2026-12-11

6. **71 afirmaciones menos de las otras ediciones** en `CONCORDANCIA.tsv` de la regeneración
   del 2026-12-11 (19:31) frente a la anterior: Sᵉ 110.997 → 110.986, Eᵉ 106.444 → 106.425,
   Kᵉ 100.290 → 100.279, Cᵉ 99.647 → 99.617. La fase 4 había dado −2 netas. Causa no medida:
   la corrección de las 18 unidades posterior a la fase 4, `MS_CHECKED` (que la fase 4 no
   aisló) o las etapas de la regeneración después de `aparato`. El XML anterior se
   sobrescribió. Medida propuesta (opción B): componer, con los tres cambios de Ms apagados y
   encendidos, solo las unidades donde Ms dice algo en el registro, y comparar las
   afirmaciones de Cᵉ, Eᵉ, Sᵉ y Kᵉ. Script de la sesión: `compare_old_new.py` (scratchpad);
   la corrida sobre las 6.246 unidades se paró por su duración (~25 min).
7. **«ningún camino la reconstruye» en Ms:** de 25 a 342 en la misma regeneración. No medido.
8. **Serie SN 48.83-114:** qué texto de Ms recibe cada fila. Pendiente de Jorge.
9. **Notas nuevas de Ms en el Paṭṭhāna** («catukkaṃ» / «catukka», rótulos de sección):
   711 de las 1.060 bajo el umbral. Pendiente de Jorge.

### Ideas (no decididas)

10. **Umbral o puntaje por edición.** Hoy hay un único umbral, 0,93 (`collated.THRESHOLD`),
    y el puntaje se calibra por clase de afirmación sobre testigos fabricados, no por edición.
    En el XML del 2026-12-11 la parte bajo el umbral varía por edición: Cᵉ 27 %, Eᵉ 24 %,
    Sᵉ 18 %, Kᵉ 17 %, Mᵉ 17 %. No está medido si eso es texto más difícil o calibración peor.
    Lo decidiría una muestra de unas 300 lecturas (30 por edición en las franjas 0,85–0,93 y
    ≥ 0,93) juzgadas por Jorge. Se dejó como idea (Jorge, 2026-12-11): es caro, y desde que
    las lecturas bajo el umbral se publican como no fiables el umbral solo cambia la
    etiqueta, no qué lecturas aparecen. Retomarla si aparece una diferencia de calidad entre
    ediciones.

## Fase 1: resultado (2026-12-11)

Código: `src/foureditions/sources/ms_books.py` (`table()`, `doubts()`). Tabla:
`research/ms_mapping/fase1-tabla.tsv`; dudas: `research/ms_mapping/fase1-dudas.tsv`.

- **Orden del texto.** El orden de la copia (`ms._in_order`) es alfabético, no canónico. En el
  Vinaya y el Abhidhamma las familias de ids se ordenan por su primera página tailandesa
  (`syaV.P`). Medido sobre sus 1.524 ids: dentro de cada familia el orden numérico nunca
  contradice las páginas (0 inversiones), ninguna familia se intercala con otra, y donde
  también está la numeración propia de la Mahāsaṅgīti (`ms1V_2`) da el mismo orden.
- **Cobertura.** Los 61 libros de la VRI tienen tramo de Ms. Solo quedan sin libro los dos
  Pātimokkha (`pli-tv-bu-pm`, `pli-tv-bi-pm`), que no tienen páginas y no están en los
  libros de la VRI de la tabla.
- **Tamaño.** Palabras de Ms frente a las del archivo completo de la VRI: entre 0,947 (Ja,
  `s0513m`) y 1,182 (Paṭṭh, `abh03m11`) en los 61 libros; ninguno fuera de 0,8–1,25.
- **Texto de la VRI fuera de toda unidad.** No es un problema del mapeo, pero afecta a la
  fase 2: hay 30.248 palabras en `abh03m10`, 4.524 en `abh03m11`, 2.499 en `s0516m`, 2.319 en
  `vin02m4` y 716 en `s0510m2`. Son las unidades sin tramo de la VRI (en el Paṭṭhāna: II.2,
  III.2, V.4, VI.1, VI.7, VI.14). La alineación de la fase 2 debe usar el archivo completo de
  la VRI, no la suma de los tramos de las unidades.
- **Medición corregida.** Una primera medición daba proporciones de 2 a 15 en Tha-ap, Bv,
  Cp, Ja, Mil, Ps, Yam y Paṭṭh: contaba los párrafos de la VRI por (archivo, número), y esos
  libros reinician la numeración. Con el texto del párrafo en la clave, desaparecen.

## Fase 2: resultado (2026-12-11)

Código: `ms_books.book_alignment`, `ms_books.unit_runs`, `ms_books.unit_text`. Medición:
`python -m foureditions.research.measure_ms_mapping` (fase 2) y `--phase 1`; tablas en
`research/ms_mapping/fase2-libros.tsv` y `fase2-unidades.tsv`. Los 61 libros, unos minutos.

- **Total.** De las palabras de la VRI que están en unidades (2.696.912), el 96,6 % queda
  emparejado con una palabra idéntica de Ms dentro del tramo de su propia unidad. Con el
  identificador de cada fila, el 75,2 %. Unidades con ≥ 95 %: 4.940 de 6.887 con el mapeo,
  4.388 con el identificador.
- **Por libro.** En los suttas el mapeo iguala o mejora al identificador (DN, MN, Ja, Ud, Iti,
  Snp… idénticos; SN II, 90,6 → 95,2 %; AN I, 83,7 → 95,2 %). En el Vinaya: Mahāvagga
  (`vin02m2`) 64,5 → 97,8 %, Cūḷavagga 75,5 → 98,1 %, Parivāra 21,3 → 97,9 %. En el
  Abhidhamma: Dhs 35,3 → 93,1 %, Yam 3–4 → 98–99 %, Paṭṭh 3–43 → 90–93 %.
- **Casos de prueba.** SN 35.24 recibe `sn35.24` (83 palabras, sin SN 35.25); MN 10 recibe
  `mn10` sin MN 11; Vin VI.57, 413 palabras de Ms para 411 de la VRI (antes 15.227);
  Dhs I.11, 5.369 para 5.129 (antes 1.347).
- **Peor que con el identificador:** 2 unidades, Vv 75 y Vv 76. Sus textos son casi iguales y
  la alineación global emparejó el final de Vv 75 de la VRI con el comienzo de Vv 76 de Ms
  (punto abierto 4). Mejor en más de 2 puntos: 523 unidades.
- **Lo que hubo que corregir al construirlo.** `_vri_span` no siempre devuelve los mismos
  objetos que `vri.paragraphs` y puede recortar el último párrafo de una unidad (Vin VI.57,
  párrafo 101: 226 de 227 palabras): cada pasaje se ubica como trozo del párrafo del archivo
  con su número. La tabla a veces vuelve a un párrafo anterior: segundo intento desde el
  principio del archivo.
- **Tramos que se cruzan** (hasta 19 por libro): unidades que la tabla define sobre el mismo
  texto de la VRI (SN 35.35 y SN 35.52, SN 35.36 y SN 35.53…). Reciben el mismo tramo de Ms.
- **Límite de la medida.** «Idénticas» compara palabra por palabra: una diferencia de división
  («sammadaññā vimutto» / «sammadaññāvimutto») cuenta como no idéntica, aunque las letras sean
  las mismas. El porcentaje subestima la coincidencia real.

## Fase 2b: anclas por identificador (2026-12-11)

`ms_books.ANCHORS`. En los libros de suttas (no en el Vinaya ni el Abhidhamma), una unidad
cuyo identificador de la tabla está en el tramo de su libro y no lo enlaza otra unidad se
vuelve a alinear solo contra ese identificador. Salvaguardas, cada una motivada por un caso
medido:

- no se ancla una unidad cuyo texto de la VRI lee también otra (SN 12.82–92: cada una se
  llevaba las palabras de todas a su identificador; 52 unidades);
- el ancla se rechaza si su identificador empareja menos palabras que la alineación del
  libro (2 puntos de margen) y la alineación del libro ya llegaba a ese identificador
  (SN 46.38: la VRI une Ms `sn46.37` y `sn46.38`, la tabla enlaza solo el primero; 17 casos);
- el ancla no puede quitarle palabras a una unidad sin identificador propio (AN 1.322-365
  enlaza `an1.333-377`, el texto de AN 1.333-377; 1 caso);
- en una frontera de los libros de suttas, las palabras de Ms de un identificador que enlaza
  una tercera unidad no van a ninguna de las dos vecinas (SN 48.115-124 y siguientes no tienen
  texto en la VRI; su Ms iba entero a SN 48.105-114; 17 fronteras), y las de un identificador
  que solo enlaza una de las dos, a esa (2 fronteras).

Resultado en los 61 libros: 5.586 unidades ancladas; 96,6 % de palabras idénticas (igual que
sin anclas); unidades ≥ 95 %: 4.937 (4.940 sin anclas); **ninguna unidad peor que con el
identificador**. Vv 75 y Vv 76 pasan de 40,9 % y 54,5 % a 93,9 % y 95,5 %.

Peor que sin anclas, 8 unidades:

- SN 48.71-82, 83-92, 93-104 y 105-114: la serie se abrevia («vitthāretabbo») y la VRI y Ms la
  reparten distinto; el texto de la VRI de SN 48.105-114 está en Ms `sn48.115-124`. Sin anclas
  cada unidad tomaba el texto de otra repetición de la fórmula; con anclas reciben su
  identificador (lo mismo que con el identificador). **Qué Ms corresponde a cada unidad en esta
  serie queda para Jorge.**
- AN 1.81 y AN 1.82-97 (94,5 → 88,5 %), Tha-ap 563 (94,9 → 92,0 %), Mil 1 (92,9 → 90,5 %): no
  examinadas.

## Fase 3: ninguna unidad recibe texto de otra (2026-12-11)

`python -m foureditions.research.measure_ms_mapping --phase 3`; tablas `fase3-resumen.tsv`,
`fase3-solapes.tsv`, `fase3-comienzos-ajenos.tsv`, `fase3-ids-ajenos.tsv`. Pruebas:
`tests/test_ms_books.py` (6: orden del Vinaya, SN 35.24, MN 10, Vin VI.57, Dhs I.11, Vv 75/76).

Comprobaciones, en los 61 libros:

1. **Solapes de tramos:** 281, todos de filas que leen el mismo texto de la VRI; 0 violaciones.
2. **Un tramo con el comienzo de un id que solo enlaza otra fila** (libros de suttas): 0
   violaciones; 84 de filas sobre el mismo texto de la VRI; 22 de filas sin texto en la VRI
   (series abreviadas: SN 48.115-178, AN 11).
3. **Palabras del tramo de ids que la unidad no enlaza** (libros de suttas): 11 unidades.
   - Nidd II 1–4: el mapeo acierta y la tabla no. Su texto de la VRI está en `cnd5`–`cnd8`
     (99,5 % idéntico); la tabla enlaza `cnd1`–`cnd4` (las estrofas introductorias).
   - SN 35.42, SN 35.43, SN 46.38, SN 23.24: el texto de la VRI de la unidad abarca más de un
     id de Ms, o uno distinto del que enlaza la tabla; el mapeo sigue al texto.
   - SN 48.83-92, 93-104, 105-114: la serie abreviada. Su texto de la VRI coincide con
     `sn48.115-124`, `sn48.125-136`, `sn48.169-178`, ids que enlazan otras filas sin texto en
     la VRI. **Pendiente de Jorge.**

Lo corregido durante la fase 3, cada caso medido:

- **Palabras pegadas por «…».** «Sāvatthiyaṃ…pe…» era una palabra de la VRI y dos de Ms; la
  primera palabra de SN 11.23, SN 12.33… no se emparejaba e iba a la unidad anterior (46
  comienzos ajenos). Las dos ediciones se cortan en «…» para emparejar; el texto de Ms que
  recibe el cotejo no cambia.
- **Fronteras por id:** en los libros de suttas cada palabra del hueco va primero a la unidad
  que es la única en enlazar su id.
- **Grupos:** las filas sobre exactamente el mismo texto de la VRI (AN 11.22–29) se anclan
  juntas, con la unión de sus ids.
- **Cuándo se confía en el libro y no en el ancla:** si sus emparejamientos tocan los ids de
  la unidad y solo pasan por ids que ninguna fila de la tabla enlaza (contados en toda la
  tabla, también filas sin texto en la VRI). Un id cuyas propias palabras casi no se emparejan
  no es el texto de la unidad (Nidd II 1).
- El ancla abarca también los ids siguientes que ninguna fila enlaza.

Con el corte en «…», «palabras idénticas» sube a 98,7 % (mapeo) y 76,2 % (id): los «pe»
sueltos se cuentan como palabras. No es comparable con el 96,6 % de la fase 2. Unidades con
≥ 95 %: 6.133 (mapeo), 5.422 (id); ninguna unidad peor que con el id.

### Margen de bordes en las anclas (2026-12-11)

Revisión manual de AN 1.81, AN 1.82-97, Tha-ap 563 y Mil 1: el ancla recortaba el tramo al
id de Ms donde la VRI pone el borde unas palabras más allá o más acá (an1.81 al final de
an1.71-81; «Pubbayogoti…» al comienzo de mil2; «Namo tassa…» en thi-ap1). Regla
(`MARGIN = 30`, `_borders`): hasta 30 palabras en cada extremo de los ids van a la unidad con
cuyo texto de la VRI las emparejó el libro; si los emparejamientos siguen más allá de 30, es
una repetición y no un borde (primer intento sin ese límite: SN 50.1-12, SN 12.85–92… tomaban
30 palabras de la repetición vecina).

Medido contra la versión sin margen: 22 unidades ganan 289 palabras emparejadas, ninguna pierde;
unidades ≥ 95 %: 6.144 (antes 6.133). Fase 3: 0 solapes y 0 comienzos ajenos en violación; 4
comienzos ajenos son «frontera desplazada» (Tha-ap 1→tha-ap2, Tha-ap 2→tha-ap3, Tha-ap 563→
thi-ap1, Mil 1→mil2): las palabras están en el texto de la VRI de la unidad, no en el de la
dueña del id. Vv 32 y Ps 1.2 reciben ahora el rótulo de la unidad siguiente, que la VRI pone al
final de su texto.

## Fase 4: efecto en las notas (2026-12-11)

`python -m foureditions.research.measure_ms_mapping --phase 4`; tablas `fase4-libros.tsv`,
`fase4-unidades.tsv`, `fase4-afirmaciones.tsv`, `fase4-unidades-cambiadas.tsv`. El cotejo lee
Ms por `collate.ms_pieces`; con `collate.MS_BOOKS` (`ms_books.unit_pieces`, tramos en
`.cache-cotejo/ms-tramos/`). Jorge, antes del resultado: encenderlo por defecto («Lo vamos
corrigiendo en el camino»).

- 720 de las 6.246 unidades publicadas cambian de texto de Ms (555 del Vinaya). Compuestas
  dos veces cada una: 922 s con 4 procesos; 0 errores.
- **Otras ediciones:** 47 afirmaciones se van y 45 llegan. Revisadas las 47: ninguna
  desaparece; la misma diferencia queda con otro lema (más corto en Vin III.15, III.121,
  III.123, Dhs I.9; más largo en Kv I.6, Paṭṭh I.3, Paṭṭh VI.4, Vin IV.24, IV.25, IV.115,
  VI.36, VIII.38, Yam I.5).
- **Ms se va: 221** (193 del Vinaya, 11 de SN 35.24). Muestra revisada: adiciones largas de
  texto de otra unidad («abhiññā pariññā» de sn35.25 en SN 35.24; fórmulas repetidas en
  Vin VI.56, VI.57, VI.69…).
- **Ms llega: 2.097**, 1.683 del Paṭṭhāna: Ms recibe ahora todo el texto de la unidad
  (Paṭṭh I.3: 2.541 → 70.774 palabras). Muestra: «catukkaṃ» / «catukka», «tikaṃ» / «tika»,
  «purejātapaccayo» / «purejāta». Pendiente de Jorge.

## Fase 5: las afirmaciones de Ms con los tres cambios (2026-12-11)

`FOUREDITIONS_SALIDAS=build/collated python -m foureditions.research.measure_ms_mapping
--phase 5`; tablas `fase5-afirmaciones-ms.tsv`, `fase5-resumen.tsv`. Las 6.246 unidades
publicadas, compuestas con el revisor (lee los veredictos guardados; no escribe), con
`MS_BOOKS`, `MS_CHECKED` y `MS_HEADINGS_OUT`: 644 s, 0 errores.

| | Registro publicado | Fase 5 |
|---|---|---|
| Ms bajo el umbral 0,93 | 1.715 | 1.081 |
| Ms apartada por ser rótulo | — | 791 |
| Ms que entra | 5.982 (en el XML) | 8.516 (antes de los filtros posteriores de la regeneración) |

No es comparable fila a fila: el registro cuenta después de los filtros de la regeneración
(381 apartadas por «escribe entero», 25 sin camino…); la fase 5, a la salida de `aparato`.

Bajo el umbral, por libro (antes → ahora): Paṭṭh 478 → 712, Vibh 319 → 19, Vin 242 → 43,
Dhs 196 → 71, AN 108 → 5, SN 50 → 8, Tha-ap 49 → 1. Puntajes: 634 en 0,738, 247 en 0,924.

## Verificación independiente (2026-12-11)

Por Jorge («sonnet 40»): un agente Sonnet, que no participó en el trabajo, contrastó 40
tramos con los XML de la VRI y los JSON de Ms, sin el código del proyecto (fichas:
`muestra.json` de la sesión; informe del agente en el scratchpad de la sesión). Solo bordes:
comienzo 40/40 bien; final 37/40; texto ajeno en ningún tramo.

- **AN 11.118-165** y **SN 50.1-12**: su texto de la VRI abarca el de las filas siguientes
  (AN 11.166-213…, SN 50.13-22…), que no tienen texto propio en la VRI; el ancla no se
  extendía sobre sus ids porque alguna fila los enlaza. Corregido (`textless`): el ancla se
  extiende sobre ids cuyas filas no tienen texto en la VRI del libro, y esos ids solo aportan
  palabras que el libro no emparejó con el texto de otra unidad (sin ese límite, SN 48.105-114
  dejaba sin tramo a SN 48.83-92 y 93-104).
- **AN 1.81**: le falta «Soḷasamaṃ.» al final; no se publica (comparte texto con AN 1.82-97).

Medido después: 18 unidades ganan 3.028 palabras emparejadas, ninguna pierde; ≥ 95 %: 6.161
(antes 6.144). Entre ellas SN 12.82–92, AN 7.95, AN 7.615, AN 10.224, SN 46.129, SN 51.33-44,
SN 53.1-12. Las fases 4 y 5 se midieron antes de esta corrección.

## Párrafo por párrafo (2026-12-25)

Las ventanas se fijan en los dos extremos de la unidad, no en cada párrafo. Esto mide qué pasa dentro.
`python3 -m foureditions.research.measure_ms_paragraphs` (105 s con 3 procesos, solo lee); resultados en
`research/ms_mapping/paragraphs.json` y `paragraphs.tsv`; prueba en `tests/test_ms_paragraphs.py`.

**El Paṭṭhāna no usa este mapeo** desde el 2026-12-24: se coteja por secciones, con las ventanas de
`data/units/patthana-ventanas.json` (`own_path.whole`). Se mide aparte.

| Comprobación | Resultado |
|---|---|
| Párrafos de 8 palabras o más emparejados de corrido (56 libros, sin el Paṭṭhāna) | 37.335 de 37.528 = 99,5 % |
| Vinaya y Abhidhamma: a 5 palabras o menos de la división de Mᵉ con el mismo número, que el emparejamiento no lee | 9.733 de 9.887 = 98,4 % |
| Paṭṭhāna: secciones con ventana en Mᵉ | 2.157 de 2.157; 97,3 % de palabras emparejadas, la peor 70,7 % |

«De corrido»: al menos la mitad de las palabras emparejadas y ningún salto de más de 30 palabras en Mᵉ.

**Lejos de su número.** 154 párrafos, 142 de ellos en Dhs. A más de 30 palabras hay 147: en 106 el texto emparejado
es el del párrafo y lo corrido es la numeración; en 41, todos de Dhs, la comparación automática no decide.

**Los 193 párrafos que no van de corrido** (203 antes de leer las líneas de la cabecera):

| Párrafos | Dónde | Qué son |
|---|---|---|
| 170 | Cūḷaniddesa (`s0516m`) | Las estrofas del comienzo: no están en ninguna unidad, y no se cotejan |
| 16 | MN 10 | Mᵉ no trae la exposición larga de las cuatro verdades: diferencia real |
| 1 | Vin III.125 | La copia de Mᵉ se interrumpe en «sammukhāvinayo dātabbo,» |
| 3 | Dhs I.1 y I.9 | `saṃyojana` / `saññojana`: ventana correcta, otra grafía |
| 1 | Dhs I.3, párrafo 339 | Todo emparejado; las primeras palabras, con una repetición anterior de la misma unidad |
| 2 | AN 2.310-479 | Mᵉ abrevia lo que la VRI escribe entero (123 palabras frente a 418): ventana correcta |

Ninguno recibe el texto de otra unidad.

**Las líneas de la cabecera (corregido el 2026-12-25).** `ms.is_text` descartaba todos los segmentos `:0.x`, que son los
títulos de la colección; con ellos se perdían 10 líneas del Vinaya («Ime kho panāyasmanto … uddesaṃ āgacchanti»,
`<section class='patimokkha'>`) y 3 «Namo tassa» (`cnd1`, `ps1.0`, `ne1`). Ya se leen (`HEADER_TEXT_TEMPLATES`). Cambia el
texto de Mᵉ de 11 unidades: Vin I.16, I.38, I.39, II.1, II.123, II.127, III.5, III.15, III.27, III.121 y III.123; las
«Namo tassa» no entran en ninguna. El XML publicado es anterior: tiene por ello 5 lecturas falsas de Mᵉ (Vin I.38, II.1,
III.27, III.121 y III.123), todas no fiables, y ninguna en el estilo nuevo. Se irán en la próxima regeneración.

**Sin efecto hoy.** La tabla por libros pone `patthana2.12` al final de `abh03m9`, y su texto de la VRI empieza en
`abh03m10`: 102 párrafos sin Mᵉ. Solo contaría si se apagara el camino propio del Paṭṭhāna.

## Costo previsto

Alinear los libros tardó entre 0,3 y 1,6 s en las pruebas. Lo caro es la fase 4, que compone
las notas de todas las unidades afectadas. Su duración no se midió; en 5 unidades de prueba
tardó entre 1 y 34 s por unidad.
