# Plan: localización de las unidades

Estado: fases 0, 1 y 2 hechas, con los interruptores apagados; fase 3 corregida y medida en todo el
corpus: cumple el criterio de los bordes y, en lo leído, el de texto propio; alineador encendido en el
código (Jorge, 2026-12-22), sin regenerar; notas de la muestra revisadas y corregidas (fases 3b y 3c); módulos compilados; 4–6 en diseño. Origen: auditoría de la localización del mismo día.
Pedido de Jorge: «Crea un plan para implementar las 10 sugerencias».

## Objetivo

Implementar las 10 sugerencias de la auditoría. La localización es la cadena que halla cada unidad
en cada edición: tabla → página de inicio → ventana → anclas → recorte → bloques.

| N.º | Sugerencia | Fase |
|---|---|---|
| 1 | Página de la PTS tomada del párrafo propio, no del anterior | 1 |
| 2 | Excluir las marcas de página de otra edición (Dhp, Vv, Pv, Khp) | 1 |
| 3 | Exigir pruebas en todo desplazamiento de página | 1 |
| 9 | Pruebas de la página de inicio | 1 |
| 5 | Salida para los textos con menos de dos anclas | 2 |
| 6 | Aviso cuando el texto retenido supera con mucho la base | 2 |
| 4 | Validar el alineador de límites y decidir si se enciende | 3 |
| 7 | Comprobar el contexto de cada corte de bloque | 4 |
| 8 | Ventanas del cotejo y del revisor (corregida, ver fase 5) | 5 |
| 10 | Documentación y revisión de las excepciones manuales | 6 |

El orden importa: el alineador se mide cuando las ventanas ya empiezan en su sitio, y las
excepciones se revisan cuando todo lo demás está decidido.

## Reglas para todas las fases

- Cada cambio del cotejo lleva un interruptor. Apagado, el resultado es el de hoy.
- Se mide en memoria, con el interruptor apagado y encendido. No se escribe el XML publicado.
- Eᵉ no se mide en Yamaka, Paṭṭhāna ni Cūḷaniddesa (`docs/rules.md` §3).
- Las lecturas pāli que cambian se le presentan a Jorge; ningún subagente las juzga.
- Lo que exista en Python y en C se cambia en los dos sitios, con prueba de identidad.
- **La regeneración no forma parte del plan.** Se propone una sola, al final del lote aprobado,
  con los módulos compilados al día y las unidades mayores probadas antes.
- Cada fase termina con un informe y espera aprobación. Los commits, solo a petición.

## Fase 0: línea base

1. Guardar las listas de unidades afectadas: 63 por la página del párrafo anterior (62 Vin, Snp 1.5)
   y 18 por marcas ajenas (9 Dhp, 6 Pv, 3 Vv); aparte, SN 47.1.
2. Guardar el estado de las 29 unidades de control con `fix_bench snapshot`.
3. Escribir `research/precision/measure_pts_start.py` sobre el modelo de `measure_bjt_window.py`:
   por unidad, página de inicio, palabras de la ventana y retenidas, paso por la compuerta, y notas
   de todas las ediciones que aparecen, desaparecen o cambian.

## Fase 1: página de inicio de la PTS (sugerencias 1, 2, 3 y 9)

Todo en `collate.texts`, donde se corrige la página (hoy, líneas 1346–1370).

**1. Marca del párrafo propio** (`PTS_START_OWN_MARK`). La marca P se lee del párrafo de la unidad,
no de la primera pieza del tramo.
- No se toca `_by_title` ni `TITLE_PIECE_PAGES`: las páginas de esa pieza dan también la dirección de
  la edición base (`base_directions`), y cambiarían.
- Las unidades con ventana manual conservan la página de hoy. De las que se mueven solo hay una,
  Vin VII.52: la compuerta juzga las páginas enteras antes del corte manual, y la suya (Vin II 231)
  es casi toda uddāna, de modo que perdería a Eᵉ.
- Si el párrafo propio y la tabla coinciden, la página anterior solo se consulta cuando la marca de
  hoy está justo en ella (Vin VII.38 iría a la 197, que repite la fórmula; abre en la 199).

**2. Marcas ajenas.** `PTS_OTHER_PAGINATION` pasa a ser Cp, Bv, Dhp, Vv, Pv y Khp. En Khp no cambia
ninguna ventana hoy: Khp 8 y 9 tienen la marca una página antes, pero la regla de una página ya la
rechaza. Se añade para que la lista diga lo mismo que los comentarios del código.

**3. Prueba por comparación** (`PTS_START_EVIDENCE`). Se compara qué parte de la apertura contiene la
página de la VRI y cuál la de la tabla, cada una leída junto con la siguiente. Página por página
fallaba: AN 3.88 y AN 3.141 abren al pie, y el sutta siguiente repite la fórmula entera.

| Resultado | Acción |
|---|---|
| La de la VRI gana por 0,2 o más | se empieza en la de la VRI |
| La de la tabla gana por 0,2 o más | se queda la de la tabla |
| Diferencia menor, o apertura demasiado corta para medir | lo que se hace hoy, y se cuenta en el informe |

Se compara en vez de exigir un mínimo de 0,6, que SN 45.84 no alcanza en su página (0,58). En caso
de duda no se acorta la ventana: el texto que falta se convierte en omisión falsa.

**9. Pruebas** en `tests/test_engine.py`, con la página esperada leída en la PTS:
- Vin IV.17, Vin VII.41 y Dhp 129-145 empiezan en su página; SN 47.1, en la de la tabla.
- AN 3.112, SN 35.74 y SN 45.84 siguen corrigiéndose hacia atrás.
- Ningún libro que el código declare de otra paginación usa la marca de la VRI.

**Medida:** las 82 unidades, las otras 108 con desplazamiento de 2 a 20 páginas, y el control.

**Se adopta si:**
- ninguna unidad pierde a Eᵉ en la compuerta;
- ninguna empieza en una página con menos apertura que hoy, salvo casos leídos (Vin IV.25: 0,87 en la
  de hoy, 0,54 en la de la tabla);
- nada cambia fuera de las listas;
- las notas que desaparecen se han leído, y ninguna era correcta.

**Resultado (2026-12-22).** Se mueven 83 unidades: 61 Vin, 9 Dhp, 8 Pv, 3 Vv, Snp 1.5 y SN 47.1.
Cambian notas en 11; ninguna pierde a Eᵉ; las 29 de control quedan igual. **No se cumple el último
criterio**: Vin IV.25, Vin IV.96 y Pv 38 empiezan en su página, pero el recorte deja el final de lo
anterior y se pierden lecturas correctas de Eᵉ. Los interruptores siguen apagados. Datos en
`research/precision/pts_start*`.

## Fase 2: textos con pocas anclas (sugerencias 5 y 6)

**Hecha el 2026-12-22; el recorte queda apagado, a la espera de que Jorge acuerde la muestra.**

**6. Aviso** (siempre activo; no cambia ninguna nota). El informe de cada unidad nombra el texto
retenido que pasa del doble de la base más 40 palabras. En las 6.256 unidades: 341 textos de Eᵉ y
366 de Cᵉ; 272 y 318 de ellos tienen menos de dos anclas.

**5. Recorte** (`TRIM_UNANCHORED = False`). Solo con menos de dos anclas: 415 ventanas de Eᵉ (de 6.130)
y 436 de Cᵉ (de 5.999). Se corta donde se encuentran, por letras, las primeras y las últimas palabras
de la base, con 40 palabras de margen. La ventana queda entera si:
- falta uno de los dos bordes;
- hay entre ellos menos del 60 % de las palabras de la base (fórmula final hallada antes de tiempo en
  un texto abreviado: SN 51.9, Vin IV.140);
- la unidad vecina no aparece junto al corte (SN 22.147, Cᵉ; SN 22.148, Eᵉ);
- lo que se quitaría tiene tres palabras seguidas de la base que no están en lo que queda (Vin V.43,
  Eᵉ; Vin VI.88, Cᵉ).

**Cambios respecto al diseño:**
- Se quitó el paso de los pares de palabras únicos: perdía texto propio (SN 24.3, Cᵉ; SN 22.134 y
  SN 34.11, Eᵉ).
- El margen es de 40 palabras, no de 20. Con 20 se iban lecturas finales correctas (AN 3.19, AN 6.79,
  SN 37.27, SN 45.33, SN 46.18, SN 51.3): el resto del texto vecino era demasiado corto para que la
  regla del sobrante (`EDGE_SURPLUS`) lo reconociera.

**Medido** (`measure_unanchored.py` → `research/precision/unanchored*`):
- Umbral por letras 0,25: acepta el 92,6 % de los bordes propios y el 0,57 % de los de otro libro.
- Recorta 189 ventanas de Eᵉ y 202 de Cᵉ (391, en 318 unidades); salen 19.056 y 18.083 palabras.
  Textos muy mayores que la base después: 297 de Eᵉ y 312 de Cᵉ.
- Cambian las notas de 47 unidades; ninguna de las 29 de control.
- Con el recorte apagado, las 29 de control salen idénticas.
- Leídos: una muestra al azar de 70 recortes y los 13 que el margen de 40 añadió o desplazó. En
  ninguno falta texto propio.
- Por juzgar, porque cambian muchas notas: Vin VI.78, V.50 y V.51. En VI.78 se van lecturas de Eᵉ
  tomadas de la unidad siguiente («okkamati», «dvem dvem yācati») y entran muchas omisiones.

**Casos que esta fase no resuelve:** Vin IV.25 (12 anclas) y Pv 38 (285), propuestos en la fase 1 sin
haberlos medido. Tienen anclas de sobra, así que el recorte nuevo no actúa en ellos: van a la fase 3.
Vin IV.96 sí entra: con las fases 1 y 2 juntas, su lectura final de Eᵉ vuelve a su lugar.

**Se adopta si** ninguna pierde texto propio, leídos todos los recortes si son menos de 100, o una
muestra acordada si son más. Son 391: falta acordar la muestra.

## Fase 3: alineador de límites (sugerencia 4)

No hay código nuevo previsto: se mide `AUTO_BOUNDS`, ya escrito.

1. Muestra nueva: una unidad de cada 10, sin las 626 ni las 156 con que se afinaron las reglas.
2. Las mismas medidas de `PLAN-alineador-de-limites.md`: bordes a ±3 palabras, sobras de más de 10 y
   bordes a los que faltan 4 o más palabras, leídos todos.
3. Efecto en las notas de todas las ediciones, no solo Eᵉ y Cᵉ.
4. Tiempo de cotejo con la máquina libre: límite, +10 %. La medida anterior no fue fiable.
5. Suite completa de pruebas, con el interruptor encendido y apagado.

**Decide Jorge.** Referencia documentada: comienzos a ±3 palabras, Eᵉ 122 → 521 de 613 y Cᵉ 204 → 509
de 601. Si la muestra nueva queda claramente por debajo, no se propone encenderlo.

**Fijado antes de medir (2026-12-22).** «Claramente por debajo»: más de 5 puntos menos que la
referencia en alguno de los cuatro bordes a ±3 palabras (comienzo de Eᵉ 85,0 % y de Cᵉ 84,7 %; final
de Eᵉ 78,6 % y de Cᵉ 81,2 %). Y ningún texto pierde palabras propias, leídos todos los sospechosos.

**Primer resultado (2026-12-22): cumple en los bordes, no en las pérdidas.** Medido con las fases 1 y 2
apagadas (`measure_auto_bounds.py` → `research/precision/auto_bounds*`): 618 unidades nuevas, 609 textos
de Eᵉ y 593 de Cᵉ.

| Borde a ±3 palabras | Apagado | Encendido | Referencia |
|---|---|---|---|
| Comienzo de Eᵉ | 21,7 % | 83,3 % | 85,0 % |
| Comienzo de Cᵉ | 35,1 % | 84,0 % | 84,7 % |
| Final de Eᵉ | 35,6 % | 79,1 % | 78,6 % |
| Final de Cᵉ | 59,5 % | 83,0 % | 81,2 % |

Bordes con más de 10 palabras de sobra: comienzo, Eᵉ 453 → 70 y Cᵉ 367 → 53; final, Eᵉ 344 → 69 y
Cᵉ 213 → 50.

**Textos dañados: 7** (6 en la muestra nueva y 1 en la antigua, que el plan del alineador no recogió).

| Unidad | Edición | Palabras, apagado → encendido | Qué pasa | Regla |
|---|---|---|---|---|
| DN 7 | Cᵉ | 875 → 2 | se va el sutta entero | vecino dentro, comienzo |
| SN 40.10 | Cᵉ | 2.039 → 1.614 | se van los grupos de 600, 700, 800 y 80.000 devatās | final |
| SN 45.42-47 | Eᵉ | 149 → 64 | se van los primeros suttas del grupo | vecino dentro, comienzo |
| SN 45.42-47 | Cᵉ | 259 → 108 | lo mismo | vecino dentro, comienzo |
| SN 45.69 | Eᵉ | 1.224 → 111 | se va su pasaje completo | recorte por títulos, tras los límites |
| AN 7.81 | Cᵉ | 42 → 55 | el texto correcto se cambia por el del sutta siguiente | final, y luego vecino dentro |
| AN 10.199 (muestra antigua) | Eᵉ | 84 → 38 | se va el pasaje «sevitabbo» | final |

Se hallaron con dos pruebas: palabras de la base que desaparecen (60 sospechosos, leídos) y palabras de
la base que pierden su pareja en orden, 5 o más (8, leídos). Una pérdida de menos de 5 palabras puede
haber quedado sin ver.

**Freno probado solo en memoria:** rechazar el corte por «vecino dentro» cuando lo que sale tiene
palabras de la base que no están en lo que queda. Repone DN 7 y SN 45.69, y casi todo SN 45.42-47 en Cᵉ.
No corrige SN 40.10, AN 10.199 ni SN 45.42-47 en Eᵉ, y en AN 7.81 deja los dos suttas juntos. Deshace
además 21 recortes correctos (12 en la muestra nueva y 9 en la antigua). No basta.

**Notas:** cambian en 294 de las 618 unidades. Salen y entran: Eᵉ 200 y 392, Cᵉ 125 y 247, Sᵉ 37 y 39,
Kᵉ 39 y 41, Mᵉ 1 y 1. Defecto visto: donde la base cierra solo con el ordinal («tatiyaṃ»), entra a veces
como lectura la primera palabra de la unidad siguiente («atha», «cattārimāni»). Hay 60 notas nuevas con
ese lema (47 de Eᵉ, 27 de ellas «samattaṃ», y 13 de Cᵉ); no se juzgaron una por una.

**Tiempo:** +8,2 % de procesador en 180 unidades, con la máquina libre (62,9 → 68,1 s): dentro del límite.
En los grupos de unidades cortas llega a +14 %.

**Suite completa:** 617 pasan, 6 se omiten y 2 fallan, igual encendido y apagado. Los dos fallos
(`test_the_page_of_ce_bears_out_a_set_aside_reading` y
`test_no_edition_omits_both_a_lemma_and_the_addition_beside_it_in_the_xml`) también están en `a3085997`.

**Casos de las fases 1 y 2:** con las fases 1 y 3 encendidas juntas, Vin IV.25 y Pv 38 empiezan donde
empieza la base. Con la 3 sola, Pv 38 también; Vin IV.25 no.

**Corrección de las reglas (2026-12-22, aprobada por Jorge).** En `alignment/bounds.py` y en
`collate.bounded`; solo actúa con `AUTO_BOUNDS` encendido, y el interruptor sigue apagado.

1. **Texto propio** (`takes_own`). Antes de cortar se mira lo que saldría. No se corta si contiene dos o
   más frases de tres palabras de la base que faltan en lo que queda y que la vecina no explica (se
   cuentan las repeticiones y hasta tres vecinas); si es la continuación de la base justo donde el resto
   se interrumpe (AN 10.199); o si lo que queda no tiene texto de la unidad. Entonces queda el borde de
   hoy. Vale para los dos bordes, para el vecino dentro y para el recorte por títulos.
2. **Dos sitios casi iguales** (`fewest`). Se elige el más cercano al que indican las anclas (AN 7.81).
3. **Apertura repartida entre varios suttas** (`opening_back`). El comienzo retrocede hasta ella
   (AN 5.248, Eᵉ).

Un diagnóstico del primer resultado era incorrecto y está corregido en la tabla: SN 45.69 no lo dañaba el
vecino dentro, sino el recorte por títulos posterior.

| Borde a ±3 palabras, encendido | Muestra nueva | Muestra antigua | Referencia |
|---|---|---|---|
| Comienzo de Eᵉ | 83,6 % | 85,5 % | 85,0 % |
| Comienzo de Cᵉ | 84,1 % | 84,4 % | 84,7 % |
| Final de Eᵉ | 79,1 % | 78,8 % | 78,6 % |
| Final de Cᵉ | 83,1 % | 81,2 % | 81,2 % |

**Pérdidas: ninguna conocida.** Los siete textos conservan lo suyo. Sospechosos por palabras que
desaparecen: 55 en la muestra nueva y 52 en la antigua; por palabras que pierden su pareja, desde 3: tres
(SN 48.55 y SN 20.1, Eᵉ; AN 3.53, Cᵉ). En todos sale texto de la vecina.

**Lo que se deja de ganar:** SN 45.84 (Eᵉ) vuelve a quedar largo (278 → 239 palabras, antes 55), SN 52.23
(Cᵉ) queda en 49 (antes 15), y AN 6.3 y Pv 14 (Cᵉ) quedan como hoy. En SN 24.10 (Cᵉ) y SN 51.28 (Eᵉ) la
ventana de hoy contiene el sutta anterior; ahora entra además el comienzo del propio.

**Límite de la medida:** las reglas nuevas se escribieron mirando estas mismas dos muestras. Ninguna de
las dos sirve ya como prueba independiente.

**Notas** (muestra nueva): cambian en 292 unidades. Salen y entran: Eᵉ 193 y 386, Cᵉ 108 y 163, Sᵉ 35 y
37, Kᵉ 34 y 38, Mᵉ 1 y 1.

**Tiempo:** +9,3 % en las mismas 180 unidades (61,7 → 67,5 s). La primera versión de la corrección daba
+12,5 %; se bajó guardando las letras de cada palabra (`KEPT_WORDS`), con resultados idénticos.

**Muestra fijada:** la muestra nueva excluye las unidades nombradas en este plan, y al anotar aquí los
textos dañados se salían de ella. Queda escrita en `research/precision/auto_bounds_sample.txt`.

**Suite completa:** 625 pasan (8 nuevas, en `tests/test_bounds.py`), 6 se omiten y 2 fallan, igual
encendido y apagado; son los dos fallos de antes. Vin IV.25 y Pv 38 dan lo mismo que en el primer resultado.

### Todo el corpus (2026-12-22)

6.256 unidades, sin errores, en memoria y con el interruptor apagado en el código. Las 4.824 unidades que
no se usaron para escribir las reglas son la prueba independiente.

| Borde a ±3 palabras, unidades independientes | Hoy | Encendido | Referencia |
|---|---|---|---|
| Comienzo de Eᵉ (4.762 textos) | 21,3 % | 86,5 % | 85,0 % |
| Comienzo de Cᵉ (4.633 textos) | 35,2 % | 86,7 % | 84,7 % |
| Final de Eᵉ | 36,6 % | 82,4 % | 78,6 % |
| Final de Cᵉ | 60,4 % | 84,3 % | 81,2 % |

**Bordes: criterio cumplido. Texto propio: criterio no cumplido.** Siete textos pierden una parte
identificable del sutta o de la estrofa:

| Texto | Qué sale |
|---|---|
| Vin VI.64, Cᵉ | 55 palabras de la petición del bhikkhu; el comienzo ya faltaba hoy |
| Thag 1.40, Eᵉ | la estrofa entera; quedan la firma y el uddāna |
| SN 34.16, Cᵉ | el sutta abreviado entero («samāpatti abhinīhāra kusala suttaṃ…»); quedan los anteriores |
| SN 34.17, Cᵉ | el sutta abreviado entero («samāpatti sakkaccakārī suttaṃ…»); quedan los anteriores |
| SN 40.11, Cᵉ | el primero de sus cinco suttas («nandanasuttāni…») |
| SN 17.31, Eᵉ | la apertura («chindi sāvatthi dāruṇo bhikkhave…») |
| Pv 17, Eᵉ | la remisión al Vimānavatthu, que es todo su texto; queda el de Pv 18, que ya estaba |

Además hay pérdidas pequeñas que se repiten:

- **Lugar del sutta** («sāvatthi», «sāvatthiyaṃ viharati»): 30 textos, casi todos del SN en Eᵉ. En 26 la
  base también lo lleva.
- **«abhāsitthāti»** al final de la fórmula de cierre, con el título que la sigue: 31 textos de Thag y
  Thig en Cᵉ. La base no lleva la fórmula en ninguno.
- **Firma** («ekuddāniyo thero»): 7 textos de Thag en Eᵉ.
- **Título o colofón final:** 8 textos (Vin III.109, Vv 84, Ps 1.4 y Dhs I.11 en Cᵉ; MN 152, Dhātuk I.11 y
  Kv I.31 en Eᵉ; Thī-ap 40 en Cᵉ).
- **Primera palabra:** SN 45.151, Eᵉ («himavantam»).

**Corrección del resultado anterior:** «Pérdidas: ninguna conocida» era erróneo. En la muestra nueva
estaban Pv 17 y siete pérdidas pequeñas (SN 12.25, SN 27.8, SN 28.8 y Thag 1.56 en Eᵉ; Thag 1.56, 2.46 y
7.3 en Cᵉ), y en la antigua seis (SN 28.5 y SN 45.9 en Eᵉ; Thag 1.73, 1.93, 2.33 y Thig 3.1 en Cᵉ).

**Textos que se alargan con texto ajeno:** AN 6.82 (Cᵉ, 90 → 107) recibe el final de AN 6.81, y SN 45.77
(Cᵉ, 114 → 147) sigue en un lugar equivocado, como hoy.

**Cómo se buscaron.** Hay 583 textos con alguna palabra propia que desaparece y 32 con tres o más parejas
perdidas. Se leyeron los 32; los bordes de los 130 textos en que sale una palabra o una frase que las
vecinas (hasta tres) no explican; los 30 que pasan de estar casi enteros a menos del 60 % de la base; y
los 7 cuya apertura encaja mejor en lo que sale. Los grupos se solapan.

**Límites.** Los demás de los 583 se descartaron por programa, sin leerlos: en las series repetidas puede
quedar una pérdida que la vecina «explica». En 13 textos de más de 20.000 palabras no se contaron las
parejas. Las notas y el tiempo no se midieron en todo el corpus. Siguen flojos, con el final a ±3 en
menos de la mitad de los textos, Thag y Thig (Cᵉ), Bv, Mahāniddesa y Thī-ap (Eᵉ) y Paṭṭh (Cᵉ).

### Corrección de las pérdidas (2026-12-22)

**Causa común:** los bordes se hallaban bien, y los movían después los pasos que siguen los títulos
impresos. Lo que cambia en las reglas:

1. El comienzo no avanza hasta un título interior si ya está sobre un título de la unidad o si salta sus
   primeras palabras.
2. Un título al final se queda si es de la unidad: el que cierra la base, o el suyo escrito en varias
   palabras. Se distingue del de la unidad siguiente comparando el nombre, sin «suttaṃ» ni «vaggo», y
   el ordinal.
3. El título propio impreso en la ventana sirve para hallar el comienzo.
4. El lugar («sāvatthi») y «abhāsitthāti» van con el texto.
5. El título de la sección va con la unidad anterior solo si la base lo pone al final de esa unidad. Si la
   base lo nombra de otro modo («rajjavaggo», «dutiyavaggo»), se queda donde está.

**Resultado:** 6.256 unidades, sin errores. Cambian 786 textos respecto a las reglas anteriores. Con el
interruptor apagado no cambia ninguno.

| Borde a ±3 palabras | Hoy | Antes de corregir | Corregido | Referencia |
|---|---|---|---|---|
| Comienzo de Eᵉ (4.744 textos) | 21,3 % | 86,5 % | 86,7 % | 85,0 % |
| Comienzo de Cᵉ (4.615 textos) | 35,2 % | 86,7 % | 87,7 % | 84,7 % |
| Final de Eᵉ | 36,6 % | 82,4 % | 82,2 % | 78,6 % |
| Final de Cᵉ | 60,5 % | 84,3 % | 84,3 % | 81,2 % |

Son las 4.806 unidades que no se citan en las reglas ni se usaron en las muestras. **Ya no son una prueba
independiente:** las pérdidas que se corrigieron salieron de ellas.

- Los siete textos de la tabla anterior conservan su texto, y también los grupos de pérdidas pequeñas.
- **Pérdida que faltaba en la lista anterior:** MN 16, Cᵉ, perdía sus primeras 251 palabras. Corregida.
- Se leyeron los 26 textos con tres o más parejas perdidas, los 84 en que sale una palabra que las
  vecinas no explican y los 19 que quedan por debajo del 60 % de la base. En ninguno se vio una pérdida
  de texto propio.
- **Sin dueño:** tres títulos de sección en Cᵉ (gahapativaggo, navapurāṇavaggo, oghavaggo), porque la
  unidad anterior no tiene texto en esa edición, y dos nombres de apadāna en Eᵉ (Tha-ap 203, Thī-ap 33).
- **Texto ajeno que queda:** Vin V.97 (Eᵉ) y SN 45.69 (Eᵉ) siguen largos; SN 45.77 (Cᵉ) sigue en un lugar
  equivocado, como hoy; Pv 17 (Eᵉ) lleva también Pv 18, como hoy.

**Notas** (las mismas 618 unidades): cambian en 290. Salen y entran: Eᵉ 177 y 384, Cᵉ 109 y 169, Sᵉ 31 y
32, Kᵉ 30 y 33, Ms 1 y 1. La lista para la revisión de Jorge, por grupos, está en
`research/precision/auto_bounds_notas_revision.md`.

**Defecto hallado después, en todo el corpus:** 469 textos (Eᵉ 360, Cᵉ 109) acababan en una palabra que
abre la unidad siguiente. Corregido: véase la subsección siguiente.

**Encendido (2026-12-22):** `AUTO_BOUNDS = True`. El módulo compilado del proyecto es de una versión
anterior de `collate.py`: antes de regenerar hay que compilar.

**Tiempo** (180 unidades, compilado en una copia aparte): +7,8 % de CPU; el límite es 10 %.

**Pruebas:** 21 nuevas en `tests/test_bounds.py`. Suite completa, apagado y encendido: 646 pasan, 6 se
omiten, 1 falla como se espera y 2 fallan, las mismas que en `a3085997`.

**Límites.** Los otros textos con alguna palabra que desaparece se descartaron por programa. En 13 textos
muy largos no se contaron las parejas. Los finales de Thag y Thig en Cᵉ quedan lejos de la base porque la
edición imprime una fórmula y un título que la base no lleva.

Datos: `research/precision/auto_bounds_todas.tsv`, `auto_bounds_todas_summary.json`, y las notas en
`auto_bounds_claims.tsv` (sustituye a la medida anterior).

### Corrección de los finales (2026-12-22)

**Causa:** la base acaba en un ordinal o en un rótulo que la edición no lleva, y al alinearlo se tomaba la
primera palabra de la unidad siguiente: «navamaṃ» → «pañcimāni» (AN 5.79, Eᵉ). En el AN y el Ud eran a
veces las dos primeras («evam me ‖ sutaṃ»). En Tha-ap, Eᵉ, era el título siguiente impreso a medias:
«samattaṃ ekatthambhika ‖ siddhatthassa» (Tha-ap 13).

**Regla** (`bounds.before_next`, `before_next_title`): el final retrocede hasta donde la edición empieza a
leer como la unidad siguiente. No retrocede si la base acaba con esas mismas palabras, si con ellas se va texto de la base o si
son el título de la propia unidad, impreso al final (Thag 1.83, Cᵉ: «sīhattheragāthā»).

**Resultado:** 6.256 unidades, sin errores. Cambian 526 textos, y en todos solo el final. Con el
interruptor apagado no cambia ninguno.

| Borde a ±3 palabras (4.798 unidades) | Hoy | Antes de esta corrección | Ahora | Referencia |
|---|---|---|---|---|
| Comienzo de Eᵉ | 21,3 % | 86,7 % | 86,8 % | 85,0 % |
| Comienzo de Cᵉ | 35,2 % | 87,7 % | 87,7 % | 84,7 % |
| Final de Eᵉ | 36,6 % | 82,2 % | 82,6 % | 78,6 % |
| Final de Cᵉ | 60,5 % | 84,3 % | 84,3 % | 81,2 % |

La medida admite ±3 palabras y el defecto era de una o dos: por eso los porcentajes casi no se mueven.

- **Quedan 45 de los 469.** En cuatro, todos de Eᵉ, se ven aún palabras de la unidad siguiente: Kv I.12,
  Iti 27, SN 14.25 y Thī-ap 29. Los demás acaban en palabras propias o tienen el final mal situado por otra
  causa.
- **La cuenta de 469 no veía los títulos impresos a medias.** De esos quedan seis claros: SN 1.9, SN 23.15 y
  SN 45.69 (Eᵉ), y SN 48.29, SN 48.45 y SN 55.19 (Cᵉ, «dutiya» o «tatiya» suelto).
- **Texto propio:** ninguno de los 526 pierde grupos de tres palabras de la base que antes tuviera (por
  programa). Los textos con tres o más parejas perdidas son los mismos 26 de antes.
- **Notas** (las mismas 618 unidades): cambian en 260, no en 290. Salen y entran: Eᵉ 180 y 358, Cᵉ 108 y
  154, Sᵉ 31 y 32, Kᵉ 30 y 33, Ms 1 y 1. La lista para la revisión está rehecha.
- **Hallado al revisar las notas:** unas pocas lecturas muestran palabras del cierre de la base que el texto
  de la edición no tiene. Pasa también con el alineador apagado (Ja 494, Cᵉ: «ekādasamaṃ»); Kv I.73, Eᵉ
  («niṭṭhitā navamavaggo»), solo encendido. En 110 unidades cortas: 2 de 1.546 lecturas apagado, 3 de 1.588 encendido. No se
  ha corregido.

**Tiempo** (180 unidades, compilado en una copia aparte): +9,2 % y +9,3 % de CPU en dos pasadas; el límite
es 10 %. En el grupo de 60 unidades que menos tarda es un 17 %.

**Pruebas:** 10 nuevas en `tests/test_bounds.py`. Suite completa, apagado y encendido: 656 pasan, 6 se omiten, 1
falla como se espera y 2 fallan, las mismas que en `a3085997`.

## Fase 3b: correcciones de la revisión filológica (2026-12-22)

Aprobado por Jorge («si») tras la revisión de los 704 lugares
(`research/precision/auto_bounds_revision_filologica.md`): recuperar el texto propio perdido; quitar los
títulos y colofones vecinos; no publicar como variante títulos, rótulos ni fórmulas de cierre. Sin
regenerar el XML.

**Rectificación.** La revisión y las medidas anteriores contaban las notas antes de montar el XML. El
montaje ya apartaba parte de ellas, así que sus cifras no son las de lo publicado. Aquí se cuenta
lo publicado: `make_file` en una carpeta temporal.

**1 y 2. Los bordes** (`alignment/bounds_settle.py`, interruptor `collate.AUTO_BOUNDS_SETTLE`):
- donde la edición titula cada sutta (SN en Eᵉ; SN y AN en Cᵉ), la unidad va de su título al siguiente;
- delante del texto no queda el final, el nombre ni el colofón de la unidad anterior;
- en los Apadāna, nada sigue al «samattaṃ» propio;
- frenos: no se mueve si se pierden demasiadas palabras de la base, ni si se va la última palabra que solo
  tiene esa unidad (SN 56.89, SN 29.8).

Cambian 1.430 textos de 12.123, sin errores.

| Borde a ±3 palabras (6.256 unidades) | Apagado | Antes de 3b | Ahora |
|---|---|---|---|
| Comienzo de Eᵉ | 21,3 % | 86,1 % | 91,5 % |
| Comienzo de Cᵉ | 35,2 % | 87,0 % | 92,0 % |
| Final de Eᵉ | 36,3 % | 81,6 % | 83,7 % |
| Final de Cᵉ | 59,9 % | 83,7 % | 87,4 % |

Bordes con más de 10 palabras de sobra: comienzo, Eᵉ 658 → 364 y Cᵉ 451 → 204; final, Eᵉ 605 → 471 y
Cᵉ 521 → 286. Textos con tres o más parejas perdidas: Eᵉ 16 → 41, Cᵉ 10 → 28. Los leídos son suttas abreviados
cuyas palabras de más eran del vecino; no se han leído todos. Pérdida propia vista: SN 35.35, Cᵉ (14 palabras
del índice de títulos final).

**3. Los títulos** (`collated.HEADINGS_NOT_VARIANTS`): una lectura se aparta cuando, quitados los títulos y
cierres de los dos lados, el resto es igual letra por letra. Sigue en la nota como apartada por criterio
(`set-aside="heading"`), con la forma que imprime la edición. Si además difiere el texto, queda entera.
Vale para todas las ediciones. Sustituye en parte a D1 de `PLAN-titulos.md` y a `TITLES_AS_READINGS`.

**Resultado en lo publicado** (292 unidades con cambios, de las 618 de la muestra):

| Veredicto de la revisión (notas nuevas) | Publicadas antes de 3b | Publicadas ahora |
|---|---|---|
| Variante real | 53 | 53 |
| Convención | 373 | 209 |
| Nota falsa | 75 | 38 |
| Sin decidir | 14 | 14 |

- La regla de los títulos aparta además 674 lecturas que hoy se publican en esas unidades: Ms 215, Sᵉ 139,
  Kᵉ 120, Cᵉ 113, Eᵉ 87.
- De las 209 de convención, 76 llevan un título o cierre junto a otra diferencia, casi siempre la fórmula
  de lugar («sāvatthinidānaṃ» frente a «sāvatthiyaṃ»).
- Las 38 falsas están en seis unidades: Vin VIII.13 (10), SN 35.34 (9), Vin VI.45 (4), SN 55.19 (3) y SN 34.15
  (2, en Eᵉ y Cᵉ), y AN 9.26, Cᵉ (10). En AN 9.26 el fallo es del emparejamiento, no del corte.
- 148 notas publicadas son nuevas respecto a la revisión, en 43 unidades: no se han revisado.

**Pruebas:** 19 nuevas (`tests/test_bounds_settle.py`, `tests/test_layout_kinds.py`) y una expectativa cambiada
(Tha-ap 103, Cᵉ: ya no conserva el título del vagga). Suite completa: 674 pasan, 6 se omiten, 1 falla como se
espera y 3 fallan. Dos son las de siempre; la tercera pide el módulo compilado, atrasado desde `a5b535da`.
Tiempo de cotejo: no medido.

## Fase 3c: lo que quedaba antes de regenerar (2026-12-22)

Pedido de Jorge: «haz lo pendiente». Sin regenerar el XML.

**1. Las 148 notas nuevas**, revisadas (`research/precision/auto_bounds_revision_filologica_2.md`): 26 variantes
reales, 101 de convención, 16 falsas y 5 sin decidir (SN 51.28, Kᵉ: su texto digital no trae el comienzo). Las
16 falsas están corregidas.

**2. Las 38 notas falsas de la fase 3b**: 30 ya no se publican y en los otros 8 lugares la nota dice lo que la
edición trae.

- Reglas (`alignment/bounds_settle.py`):
  - entre dos títulos que encajan, vale el que lleva debajo más palabras propias de la unidad (SN 55.55, Cᵉ);
  - si la base acaba en el colofón de su vagga y la edición lo imprime igual, la unidad acaba ahí (Vin VIII.13, Eᵉ);
  - en los Apadāna, un título de varias palabras no se corta por la mitad (Thī-ap 32, Eᵉ).
- `WINDOW_EXCEPTIONS`: SN 35.34 y Vin VI.45 no se cotejan en Eᵉ, porque la PTS solo imprime un esquema.
- `NOTE_EXCEPTIONS`: AN 9.26 (Cᵉ); SN 34.15, 35.24, 36.27, 51.5 y 55.19 (Eᵉ). La edición abrevia y el cotejo
  emparejaba lo impreso con otra repetición.

**Efecto en todo el corpus:** cambian 42 textos de 12.175; los cortes que mueven las reglas se leyeron en
lista. Los porcentajes a ±3 palabras quedan casi iguales: comienzo, Eᵉ 91,5 % y Cᵉ 92,1 %; final, Eᵉ 83,8 % y
Cᵉ 87,4 %. Con más de 10 palabras de sobra: comienzo, Eᵉ 364 → 359 y Cᵉ 204 → 198; final, Eᵉ 471 → 459 y Cᵉ
286 → 281. En seis textos bajan las palabras emparejadas (Vin II.127, VIII.14, VIII.43 y VIII.46; SN 29.8 y
34.17): las que salen son de la unidad vecina.

**3. Compilación:** los nueve módulos de Python compilados llevan el sello del código actual.

**Pruebas:** 18 nuevas y una expectativa cambiada (SN 56.76, Eᵉ: ahora empieza en su título, «pharusam»). Suite
completa con los módulos compilados: 693 pasan, 6 se omiten, 1 falla como se espera y 2 fallan, las dos de siempre.

**Queda:** dos notas mal colocadas que ya lo estaban (Vin VIII.55 y Vin II.127, Eᵉ); las 5 de SN 51.28, Kᵉ; las
notas de fuera de la muestra, sin revisar; y la prueba de las unidades mayores, previa a regenerar.

## Fase 4: cortes de bloque (sugerencia 7)

1. **Medir antes de cambiar.** En las unidades de 800 palabras o más, por cada corte: cuántas de las 3
   palabras anteriores y posteriores coinciden en cada edición. Se leen los cortes sin ninguna.
2. **Si ninguno es erróneo, la fase acaba** y se documenta la medida.
3. Si los hay (`BLOCK_CUT_CONTEXT`): un ancla sin contexto no sirve de corte y se usa la siguiente
   común. Se cambia en `collate.py` y en `prep_fast.pyx`.

**Se adopta si** desaparecen los cortes erróneos leídos, ningún bloque pasa de `BLOCK_LIMIT` por el
cambio y las unidades mayores se siguen cotejando.

## Fase 5: ventana del revisor (sugerencia 8, corregida)

La auditoría propuso unificar los dos cálculos. **No conviene:** `revision._windows` declara que no usa
las ventanas del cotejo, para que su confirmación sea independiente. Con código común, un error de
página pasaría inadvertido en los dos.

En su lugar:
1. Leer de dónde sale la cita que recibe el revisor (`rendering/tex.py`, `loci`) y contar en cuántas
   unidades su ventana no cubre la del cotejo. Candidatas: las 262 cuya cita va 2 o más páginas
   después.
2. El revisor lee por su cuenta la marca P del párrafo propio y empieza en la primera de las dos
   páginas. Sus notas dicen que el texto de más no falsea una confirmación, y el que falta la impide.
   La marca no se usa en los libros de otra paginación.
3. Una prueba comprueba que la ventana del revisor cubre la del cotejo, sin compartir código.

**Se adopta si** ningún veredicto confirmado deja de estarlo; los que cambian se listan.

## Fase 6: documentación y excepciones (sugerencia 10)

**Documentación:**
- `rules.md` §1: la ventana de Eᵉ no empieza siempre en la página citada; tabla de correcciones.
- `settings.md`: los interruptores nuevos, `AUTO_BOUNDS` y `TRIM_TRAILING_TITLES`.
- `limitations.md`: margen de 20 palabras, textos sin anclas y lo que quede sin resolver.
- `pipeline.md`: el paso de la página de inicio y, si se enciende, el alineador.

**Excepciones:** las 54 ventanas manuales se recalculan sin la excepción. Donde salgan las mismas
palabras, se propone retirarla; donde no, se queda. La lista la aprueba Jorge antes de borrar nada.

## Costo de cómputo

| Fase | Cómputo | Base de la estimación |
|---|---|---|
| 0–1 | unas 220 unidades, dos veces: 20–35 min | 156 unidades tardaron 381–698 s |
| 2 | preparar todas las unidades: unos 15 min con 3 núcleos | 150 unidades en 61 s con uno |
| 3 | unas 600 unidades, dos veces: 1 h 20 min–1 h 30 min, más la suite | la misma |
| 4 | no estimado: falta contar las unidades de 800 palabras o más | — |
| 5 | no estimado: depende del paso 1 | — |
| 6 | 54 unidades: menos de 1 min para las ventanas | 150 unidades en 61 s |

Son estimaciones, no medidas. Las fases 2, 3 y 4 son medidas amplias y se aprueban por separado.

## Fuera del plan

- El formato de página en `relocate_se.py:135` (afecta a 0 de 669 filas) y la tabla de rareza de
  palabras desactualizada: la auditoría los señaló, pero no están entre las 10 sugerencias.
- Acortar el final de la ventana cuando el inicio retrocede de 2 a 20 páginas, como ya se hace con más
  de 20. La fase 1 mostrará si hace falta.

## Pendiente de Jorge

1. Aprobar las fases 0 y 1, con su medida.
2. Confirmar la corrección de la sugerencia 8.
3. Decidir después, con los datos delante, el encendido del alineador (fase 3), la retirada de
   excepciones (fase 6) y la regeneración.
