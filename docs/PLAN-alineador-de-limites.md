# Plan: alineador automático de límites, en Cython

Pedido de Jorge (2026-12-12): «Añade un algoritmo de alineación automática en Cython. La idea es
esta (1) la tabla no siempre apunta al lugar exacto del texto para alinear, (2) el alineador
automático arregla esto en vivo, sabiendo donde apuntar, dando exactitud.» Elegida la
interpretación 1: una pieza nueva que, por unidad y por edición, halla el comienzo y el final
exactos del texto alrededor de lo que dice la tabla, y reemplaza al recorte por anclas y a las
reglas de inicio de la PTS.

## Objetivo

Para cada unidad y cada edición citada por página o por línea (Eᵉ, Cᵉ, Sᵉ, Kᵉ), el texto que entra
al cotejo empieza en la primera palabra de la unidad en esa edición y acaba en la última, aunque
la tabla apunte antes o después.

Fuera: Mᵉ (`ms_books`, mapeo 1 a 1 del libro entero) y la VRI (base).

## Lo que hay hoy

| Pieza | Qué hace | Límite conocido |
|---|---|---|
| `collate.trim_window` (Cython: `prep_fast.trim_window`) | recorta la ventana a la cadena de anclas compartidas con la VRI | deja `ANCHOR_MARGIN` = 20 palabras de margen a cada lado: el texto vecino entra y el alineador lo reparte |
| `_start_only_in`, `_opening_share`, `VRI_PTS_PAGE` | mueven la página de inicio de Eᵉ con las marcas `<pb ed="P">` de la VRI | reglas por casos (2–20 páginas, una página con margen, más de 20 con proporción) |
| `_bjt_window`, `BJT_WINDOW_*` | ventana de páginas de Cᵉ | por páginas, sin límite dentro de la página |
| Sᵉ, Kᵉ por líneas de la tabla | tramo de líneas | 235 unidades con el título de Sᵉ justo antes del tramo (fase 1 de títulos) |

## Diseño propuesto

1. **Ventana amplia.** Por edición, la tabla da un punto; el alineador lee una ventana mayor
   alrededor (páginas o líneas antes y después, tamaño medido por la longitud de la unidad en la
   VRI), para poder corregir cuando la tabla apunta tarde.
2. **Límites por alineación semiglobal.** Las primeras y últimas N palabras de la base (con su
   título y su colofón, que la VRI trae desde la fase 2b) se alinean contra la ventana por
   programación dinámica con costo por letras (no por palabra igual): el comienzo es el punto de
   la ventana donde empieza la mejor alineación del arranque; el final, donde acaba la del cierre.
   Sin margen fijo.
3. **Señales de la edición.** Los títulos y colofones que cada edición ya marca
   (`sources.layout_kinds`) fijan el límite cuando están: el comienzo no puede caer después del
   título propio de la edición ni el final antes de su colofón.
4. **Rechazo.** Si la mejor alineación es pobre (umbral medido), la unidad conserva la ventana de
   hoy y se cuenta; nunca se inventa un límite.
5. **Cython.** El núcleo (programación dinámica por letras, en `accelerators/bounds_fast.pyx`) con
   la misma función en Python como referencia, y una prueba de identidad entre las dos.
6. **Interruptor** `collate.AUTO_BOUNDS`; apagado, todo como hoy.

## Fase 0: línea base (antes de escribir el alineador)

Por unidad y edición, con la ventana de hoy ya recortada: cuántas palabras sobran al comienzo y al
final (texto de otra unidad) y cuántas faltan (texto de la unidad que no llegó), medido alineando
las primeras y últimas 12 palabras de la base contra el texto de la edición. Muestra: una unidad de
cada 10 con esa edición, fuera de cuarentena (unas 600). Costo estimado: 10–15 min con 3 núcleos.

## Criterios de éxito

- Unidades cuyo texto empieza y acaba en su lugar (±0 palabras de sobra o falta, contra título y
  colofón de la edición cuando los hay), por edición: medido en fase 0 y tras el alineador.
- Notas falsas de borde (lecturas de la unidad vecina, «omite» en el borde) por edición: bajan.
- Ninguna unidad pierde texto propio que hoy entra.
- Tiempo del cotejo completo: no más de +10 %.

## Pendiente de Jorge

- Aprobar la fase 0 (medida).
- Tras la medida: si el diseño sigue, o se ajusta a lo que muestre la línea base.

## Fase 0: resultado (2026-12-12)

626 unidades (una de cada 10 fuera de cuarentena), 2 min 18 s con 3 núcleos; script
`scratchpad/bounds/base.py`. Medida: desplazamiento del primer bloque de ≥3 palabras que el texto
de la edición, tal como entra hoy al cotejo (tras la compuerta y el recorte), comparte con las 40
primeras (o últimas) palabras de la base. Positivo: palabras de otra unidad que sobran; negativo:
palabras de la base que no llegan.

Comienzo:

| Edición | n | exacto | sobran 1–3 | 4–10 | 11–20 | >20 | faltan 1–3 | 4–10 | >10 | sin ancla |
|---|---|---|---|---|---|---|---|---|---|---|
| Eᵉ | 613 | 49 | 13 | 16 | 404 | 63 | 60 | 1 | 2 | 5 |
| Cᵉ | 601 | 94 | 72 | 21 | 300 | 71 | 38 | 3 | 2 | 0 |
| Sᵉ | 596 | 124 | 110 | 10 | 1 | 3 | 329 | 17 | 2 | 0 |
| Kᵉ | 578 | 46 | 114 | 8 | 1 | 2 | 395 | 8 | 2 | 2 |

Final:

| Edición | n | exacto | sobran 1–3 | 4–10 | 11–20 | >20 | faltan 1–3 | 4–10 | >10 | sin ancla |
|---|---|---|---|---|---|---|---|---|---|---|
| Eᵉ | 613 | 14 | 13 | 25 | 399 | 86 | 57 | 2 | 11 | 6 |
| Cᵉ | 601 | 2 | 4 | 3 | 478 | 103 | 7 | 4 | 0 | 0 |
| Sᵉ | 596 | 249 | 60 | 28 | 9 | 4 | 213 | 21 | 12 | 0 |
| Kᵉ | 578 | 166 | 122 | 14 | 10 | 10 | 235 | 7 | 9 | 5 |

Exactas en los dos bordes: Eᵉ 0 de 613, Cᵉ 0 de 601, Sᵉ 52 de 596, Kᵉ 14 de 578.

Leído en muestras:

- Eᵉ y Cᵉ: el grueso (11–20) es el margen fijo de 20 palabras del recorte (`ANCHOR_MARGIN`); más de
  20 (63–103 por borde) es texto de otra unidad que el recorte no quitó (SN 22.30: 123 palabras).
- Sᵉ y Kᵉ, «faltan 1–3» al comienzo: el título de la unidad no está en su tramo (SN 46.15, SN 15.20,
  Thag 1.13…). Al final: el ordinal de cierre de la VRI («tatiyaṃ», «navamaṃ») no llega.
  HIPÓTESIS: el tramo de líneas de la tabla empieza tras el título y acaba antes del ordinal. Lo
  decide leer, en esos casos, la línea anterior y la siguiente del tramo de Sᵉ y Kᵉ.
- Una parte de «faltan 1–3» es práctica editorial y no error de la tabla: Eᵉ sin título en MN y AN,
  y «sāvatthinidānaṃ» de la VRI frente a «sāvatthiyaṃ» (SN 3.17). La medida por palabras no
  distingue los dos casos; las marcas de título y colofón de cada edición (`layout_kinds`) sí.
- Límite de la medida: cuenta palabras, y las ediciones dividen distinto; un ±1 puede ser división
  de palabras.

## Fase 1: el alineador (2026-12-12, interruptor apagado)

Escrito: `alignment/bounds.py` (referencia en Python), `accelerators/bounds_fast.pyx` (núcleo en C,
añadido a `cli/build_cython.MODULES`), `collate.bounded`, interruptor `collate.AUTO_BOUNDS` (apagado)
y `collate.AUTO_BOUNDS_FOR = ('pts', 'bjt')`; pruebas en `tests/test_bounds.py`.

Cómo halla cada borde (el final, igual sobre los textos invertidos):

1. Las primeras 12 palabras de la base, como letras sin diacríticos, se alinean semiglobalmente
   (programación dinámica; toda la base, un tramo libre de la ventana) alrededor de la primera
   ancla. Se prueba también sin la primera o las dos primeras palabras (un título o un ordinal que
   la edición no imprime absorbería las últimas palabras del vecino: AN 3.112, Eᵉ); se salta solo si
   el costo por letra baja más de 0,05. Costo por letra > 0,45: rechazado, queda el borde de hoy.
2. El texto de la unidad anterior de la VRI (sus últimas 12 palabras, con el mismo salto) se busca
   justo antes: el comienzo es donde acaba, si el hueco hasta el texto seguro de la unidad es de
   12 palabras o menos (un comienzo que la edición escribe entero y la VRI abrevia: SN 1.2, Cᵉ). Lo
   que queda en medio es de la unidad.
3. Sin el vecino a la vista, solo una marca de la edición mueve el borde: el comienzo va tras su
   colofón o título más cercano; sin marca, queda el de hoy (SN 45.62, Eᵉ: la PTS escribe entera la
   fórmula que la VRI abrevia).
4. La maquetación de la edición (`layout_kinds`): un colofón al comienzo es de la unidad anterior y
   un título al final de la siguiente, salvo que sus letras estén en los bordes de la base o sean
   el título propio; el título propio antes del comienzo y el colofón propio tras el final entran.

Sᵉ y Kᵉ quedan fuera: llegan por las líneas de la tabla, sin texto vecino delante; recortadas hacia
dentro solo pierden (SN 11.2, Kᵉ: «dutiyaṃ susimasuttaṃ ekaṃ samayaṃ bhagavā»). Lo suyo es lo
contrario (les falta título u ordinal) y es otra fase.

Núcleo en C: igual a la referencia en 3.000 casos al azar; 0,15 ms por borde (Python: 10,6 ms).

### Medida, misma muestra de la fase 0 (626 unidades)

| | comienzo a ±3 palabras: hoy → ahora | final a ±3 | sobran >10 al comienzo | sobran >10 al final |
|---|---|---|---|---|
| Eᵉ (613) | 122 → 514 | 84 → 471 | 467 → 80 | 485 → 97 |
| Cᵉ (601) | 204 → 482 | 13 → 471 | 371 → 62 | 581 → 76 |

(Primera versión; la medida tras el afinado está en «Afinado».)

Palabras que hoy entran y ahora se quitan: 31.702 en 1.632 bordes. Revisión de pérdidas: bordes
donde las palabras quitadas junto al nuevo borde están entre las 6 primeras (últimas) de la base y no
en el texto que queda: 8 de 1.632; leídos los 8, ninguno quita texto de la unidad (sobras del vecino,
fórmulas repetidas). Muestras al azar de lo quitado (24 leídas): texto de la unidad vecina con su
colofón o su título. No medido: una prueba de pérdidas independiente de las palabras de la base.

### Efecto en el aparato, primera versión (156 unidades, una de cada 40)

182 notas de Eᵉ y Cᵉ dejaban de salir y 133 salían nuevas. Defectos leídos entre las nuevas:
omisiones del título que la edición trae en otra forma (Vin III.34, SN 8.9, SN 1.17), una lectura
de Cᵉ de casi 300 palabras (SN 11.11: el sutta siguiente entero), finales de Eᵉ que se llevaban la
apertura del sutta siguiente contra el ordinal de cierre (AN 5.95, AN 6.19).

## Afinado (2026-12-12)

Reglas añadidas, cada una por un caso leído:

1. Comienzo rechazado: el título propio que la edición imprime antes de la primera ancla abre la
   unidad (`own_title_at`; Vin III.34, Cᵉ, con apertura abreviada «sāvatthinidānaṃ»); si no, solo
   una marca de maquetación mueve el borde, y un título hallado entra con la unidad.
2. Ancla en la unidad vecina: si el tramo pasa de 1,5 veces la base más 20 palabras, se busca dentro
   el comienzo de la siguiente (o el final de la anterior), y se corta si el borde de la base queda
   al lado (`inner_end`, `inner_start`; SN 11.11, Cᵉ: 288 → 111 palabras).
3. Solapamiento: el vecino se busca hasta 8 palabras dentro de la unidad, solo con al menos 6 palabras
   de la edición fuera, costo ≤ 0,2 por letra y mejor que fuera por más de 0,05; donde base y vecino
   reclaman las mismas palabras, el corte que minimiza la suma de ambos costos, hasta 4 palabras de
   borde dejadas fuera a 1 cada una (`split_point`; AN 5.95, AN 6.19, Mil 3.7.9).
4. Maquetación: un título de la edición en el hueco antes de la primera ancla abre la unidad (SN
   43.15, Cᵉ), salvo que tenga las letras del título de la unidad anterior (Thag 1.22, Cᵉ: la BJT
   imprime el título tras los versos); un título en el hueco final abre la siguiente; el título
   propio en otra forma antes del comienzo entra (Tha-ap 520, Eᵉ: «ghosasaññaka», en la línea del
   colofón), el de la siguiente al final sale (mismo comienzo de letras, no una terminación común:
   «kusajātakaṃ», «soṇanandajātakaṃ»); el título propio tras el texto entra; ninguna recuperación
   cruza una palabra del borde del vecino (Thag 1.22, Eᵉ: «nigrodho thero»).
5. En el cotejo (`collate._uncross_at_edges`, `UNCROSS_AT_EDGES`): con bordes exactos, la primera
   palabra de la edición quedaba contra el título de la VRI y la fila siguiente en silencio (Ud 3.2,
   «Eᵉ evam» por «nandasuttaṃ» y «Eᵉ omite evaṃ»; Ja 15); y el título de la edición en otra forma
   quedaba en una fila sin base junto al ordinal que traen Sᵉ/Kᵉ (SN 8.9, «koṇḍañño»): pasan a su
   fila por letras. Se aplica también con el interruptor apagado; no medido su efecto ahí.

### Medida tras el afinado, misma muestra de 626 unidades

| | comienzo a ±3 palabras: hoy → ahora | final a ±3 | sobran >10 al comienzo | sobran >10 al final |
|---|---|---|---|---|
| Eᵉ (613) | 122 → 521 | 84 → 482 | 467 → 74 | 485 → 84 |
| Cᵉ (601) | 204 → 509 | 13 → 488 | 371 → 57 | 581 → 70 |

Bordes a los que faltan 4 o más palabras, leídos todos (Eᵉ 2 + 24, Cᵉ 9 + 8): en ninguno lo quitado
es texto de la unidad; son texto vecino, o palabras de la base que la edición no trae (Cᵉ abrevia la
apertura del Vinaya con «sāvatthinidānaṃ»; la PTS no trae los versos del comentario en el Jātaka).
Sospechosos por las palabras de la base: 4 de 1.664, leídos: sobras del vecino con la misma fórmula.

### Efecto en el aparato tras el afinado (las mismas 156 unidades)

- Notas de Eᵉ y Cᵉ: 198 dejan de salir, 127 salen nuevas (de unas 5.700).
- Leídas todas las nuevas que cambiaron entre rondas: títulos de la edición en otra forma ahora
  emparejados con el de la VRI (Tha-ap, Eᵉ «sūcidāyaka»; SN 8.9 «koṇḍañño»); omisiones verdaderas
  de «niṭṭhitaṃ» (MN 49, 89, 129); lecturas en fórmulas repetidas, en su sitio (Vin VI.81).
- Quedan: Vin III.34 y III.74, «Eᵉ omite aṭṭhamasikkhāpadaṃ», apartada por puntaje (la PTS trae ahí
  «pācittiya»); SN 45.175 y Tha-ap 399, lecturas largas de Cᵉ que son diferencias reales de
  estructura (la BJT agrupa cuatro suttas en un párrafo; un estribillo escrito distinto).
- Tiempo de composición: no medido con fiabilidad; la misma muestra tardó entre 381 y 675 s
  encendido y 698 s apagado en una sola medida, con la máquina en otros usos.

Pendiente antes de encender: la suite completa; decidir si `UNCROSS_AT_EDGES` queda encendido con el
interruptor apagado; una medida en otra muestra (las reglas se afinaron sobre estas dos).

### Efecto sobre CollateX (2026-12-12, las mismas 156 unidades, cuatro composiciones)

- Interruptor apagado y `UNCROSS_AT_EDGES` apagado: notas de Eᵉ y Cᵉ idénticas, unidad por unidad, a
  las de antes del alineador: con el interruptor apagado CollateX recibe los mismos textos.
- `UNCROSS_AT_EDGES` con el interruptor apagado: actúa sobre la tabla que devuelve CollateX en 6
  unidades, siempre al comienzo (AN 4.27, 4.115, 4.155, Sᵉ/Kᵉ «cattārīmāni»; SN 55.37 «mahānāmo»;
  Snp 5.16 «mogharājasuttaṃ»; Ja 219 «hiraññam»). Dos falsos positivos leídos y corregidos: el tramo
  común en medio de la palabra (Vin I.6, «sāvatthiyaṃ» y «vinītavatthu» comparten «avatth») y el
  título de un vagga (SN 35.134, Kᵉ «devadahavaggo»): ahora el tramo empieza en la primera letra de
  lo que trae la edición, y un título de vagga o nipāta no pasa.
- Interruptor encendido: CollateX alinea todas las ediciones a la vez; con Eᵉ y Cᵉ recortadas cambian
  también notas de Sᵉ y Kᵉ, y notas lejos de los bordes (a más de 15 palabras) en 7 de 156
  unidades. Vin VI.81 y VIII.17: desaparecen emparejamientos erróneos causados por el texto vecino.
  Tha-ap 399, 439, 479, 519: el estribillo que la PTS abrevia («kilesā sāgataṃ paṭisambhidā») se
  empareja peor: «Eᵉ sāgataṃ» contra «jhāpitā mayhaṃ», apartada. Sin corregir.

Suite completa (2026-12-12): 537 pasan, 3 fallan, los mismos tres de antes del alineador
(acelerador Cython sin compilar en la prueba; `build/sn56.11.xml` viejo; Dhs I.2 sin lectura
apartada de Cᵉ desde `CE_TITLES_IN`). Dhs I.2 da lo mismo con y sin `UNCROSS_AT_EDGES`.

### El estribillo abreviado del Apadāna (2026-12-12)

La PTS abrevia el estribillo a la primera palabra de cada estrofa: «kilesā …pe… sāgataṃ …pe…
paṭisambhidā …pe…». Con el recorte de hoy, CollateX metía todo el resto de Eᵉ en la fila de
«jhāpitā mayhaṃ» y la celda se descartaba: sin nota, pero mal emparejado. Con los bordes exactos solo
«sāgataṃ» quedaba fuera de sitio: «jhāpitā mayhaṃ] Eᵉ sāgataṃ». Con el interruptor apagado ya se
publicaba así en Thī-ap 38.

Regla nueva (`collate.RESUME_AFTER_MARK`, `_resume_after_mark`, `_part_before`): una sola palabra
de la edición entre dos marcas suyas, en una fila donde no está su palabra (o en una de varias
palabras), va a la fila con una palabra de la base a ≤ 0,25 cambios por letra, en esa fila o en
las 8 siguientes en silencio; la fila se parte alrededor de esa palabra, y las adiciones de las otras
ediciones quedan al final de su fila. Resultado: «jhāpitā mayhaṃ … viharāmi anāsavo» abreviado,
«svāgataṃ] Eᵉ sāgataṃ», «vata me āsi» abreviado; las adiciones de Sᵉ, Kᵉ, Cᵉ («mama buddhassa
santike…») quedan tras «vata me āsi».

Muestra de 156 unidades: actúa en 2 con el interruptor apagado (Thī-ap 38; Vin I.6, «gīvāyaṃ] Eᵉ
gīvāya», antes «ghaṭṭehi] Eᵉ gīvāya») y en 6 encendido (además Tha-ap 399, 439, 479, 519). Queda en
Vin I.6 el mismo defecto hacia atrás, sin tocar: «udaravaṭṭiyaṃ] Eᵉ nābhiyā», «ehi bhante] Eᵉ
udaravaṭṭiyā» (la palabra suya está antes; la regla solo busca hacia adelante).

### Excepciones de bordes (2026-12-12)

`bounds.EXCEPTIONS` (aplicadas en `collate.bounded` tras todas las reglas, `bounds.by_exception`):
palabras de la unidad vecina que las reglas dejan en un borde, leídas una por una. Cada excepción
nombra las palabras que quita y solo actúa si el borde las trae exactamente (por letras); si no,
no quita nada y el informe la cuenta como «excepción sin efecto».

| Unidad | Edición | Borde | Palabra quitada | Qué es |
|---|---|---|---|---|
| SN 11.11 | Eᵉ | final | devā | primera palabra del título de SN 11.12 en la PTS |
| AN 4.234 | Eᵉ | final | cattārimāni | apertura de AN 4.235 |
| AN 4.90 | Cᵉ | comienzo | samaṇamacala | última palabra del verso-resumen del vagga anterior |

Solo con el interruptor encendido. SN 2.16, Cᵉ («vāsudattasuttaṃ] Cᵉ vasudattasuttaṃ sāvatthiyaṃ»)
no lleva excepción: Cᵉ imprime esas dos palabras, y el motor escribe así una adición (unida a la
lectura anterior), como en AN 5.179 «gihisuttaṃ] Cᵉ gihīsuttaṃ sāvatthinidānaṃ».

### Encabezados de regla de la PTS (2026-12-12, Jorge: «implementa las dos como regla general»)

En el Suttavibhaṅga (Vin III y IV de la PTS) cada regla lleva un encabezado «PĀCITTIYA, VIII.»; las
unidades del motor que lo tienen se citan en esos volúmenes (Vin III.34 → Vin IV 265-266). Cambios:

1. `layout_kinds`: una línea de hasta 3 palabras en mayúsculas acabada en coma y número romano es
   título (la coma la hacía verso; centrada o no). En toda la PTS cambian 263 líneas, todas
   encabezados de regla de Vin III y IV.
2. Cotejo (`_uncross_at_edges`): lo primero que trae una edición antes del título de la VRI, en
   una fila sin base, va a la fila del título si la edición lo maqueta como título y no es un título
   de vagga o nipāta: «aṭṭhamasikkhāpadaṃ] Eᵉ pācittiya» en vez de «Eᵉ omite». Con el interruptor
   apagado el recorte de hoy trae texto vecino antes y esto no ocurre.
3. Final (`collate._trailing_titles`, `TRIM_TRAILING_TITLES`, con o sin el alineador, todas las
   ediciones): el recorte termina en el primer título de la edición tras la última ancla sobre las
   12 últimas palabras de la base (la que empareja la palabra más tardía), salvo el colofón propio en
   otra forma (≤ 0,15 cambios por letra, solo o con la palabra vecina: «pañcamo vaggo»,
   «aṭṭhārasamo vaggo»); o antes, en el título de la unidad siguiente impreso por la edición
   (`_next_title`: con terminación de título, contenido en el otro con ≥ 60 % o con el mismo comienzo
   ≥ 80 %: «kappinasuttaṃ» / «mahākappinasuttaṃ»).
4. Sobra del borde (`_surplus_reading`): cuando CollateX pega el texto vecino a la última palabra
   de la base, las primeras palabras de la lectura, si son casi la palabra de la base (≤ 0,25), se
   conservan (AN 4.69, «pāpuṇeti] Eᵉ pāpuṇāti»); antes se descartaba todo.

Medida (composición en memoria; referencia: el código antes de estos cambios):

| | notas publicadas que desaparecen | publicadas nuevas |
|---|---|---|
| muestra general, 156 unidades, interruptor apagado | 71 | 10 |
| Vin III/IV, 252 unidades, apagado | 538 | 27 |
| Vin III/IV, 252 unidades, encendido | 332 | 155 (146 son el encabezado como título) |

Las que desaparecen, leídas: el ordinal o el título de la VRI contra la unidad siguiente («chaṭṭhaṃ]
Sᵉ sattamasikkhāpadaṃ», «aṭṭhamasikkhāpadaṃ] Eᵉ pācittiya»), «abbr.» de ordinales que la PTS no
imprime, emparejamientos corridos. Las nuevas sobre texto, leídas: lecturas que la edición trae
(«sāmaṇeriyā] Cᵉ sāmaṇerāya», «ānāpānassati] Cᵉ ānāpānasati», «janaṃ» como título de Feer),
abreviaciones de la PTS antes tapadas.

Empeoramientos medidos y corregidos uno por uno (Jorge: «arregla los empeoramientos, de manera
individual y excepcional en el código, aunque sea hardcoded»):
- Thig 4.1: cortar el nipāta siguiente en Cᵉ juntaba «kāpilānī] Eᵉ kapilānī» (publicada) y «therī]
  Eᵉ om.» en una apartada: excepción `collate.TRAILING_TITLE_EXCEPTIONS` ('Thig 4.1', 'Ce'); las
  notas vuelven a ser las de antes.
- Vin III.13: cortar «dasamasaṅghādisesaṃ…» en Sᵉ ponía «khittacittānaṃ» de Sᵉ, Kᵉ, Cᵉ contra el
  cierre de la VRI: excepción ('Vin III.13', 'Se').
- Vv 37: la lectura de Cᵉ «visālakkhī vimānaṃ» se iba con la sobra pegada a ella: `_surplus_reading`
  prueba ahora de una palabra menos a dos más que la base y se queda con la mejor. Efecto medido en
  las dos muestras: además recupera Ja 460 «yudhañcayajātakaṃ] Cᵉ yudhañjaya jātakaṃ» y Vin II.89
  «cīvaraapanidhānasikkhāpadaṃ] Cᵉ cīvarāpanidhāna sikkhāpadaṃ»; nada más cambia.

Problemas que esta revisión encontró por el camino y se corrigieron antes de la medida final: el
corte partía unidades en un título genérico («sikkhāpadaṃ», Vin II.43, Cᵉ, todas sus lecturas) o en
una sección propia («kammantikathā», Kv I.84); el colofón propio con otra grafía se cortaba («pañcamo
vaggo», Kv I.38, omisión falsa publicada); los títulos de vagga de Kᵉ se emparejaban con el del sutta.
