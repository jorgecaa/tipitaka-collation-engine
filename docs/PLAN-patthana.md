# Plan: un algoritmo de colación propio para el Paṭṭhāna

Estado: propuesto el 2026-12-24. **Fases 0 a 7 hechas ese día: el motor ya usa este camino y la PTS de las tres obras
entra en el cotejo. Los 61 volúmenes de la regeneración completa (D6, `build/completa-pts`) están publicados en
`build/collated` desde ese día, con la aprobación de Jorge; los anteriores, en `build/anterior-2026-12-24-b`.** Las muestras las juzgó un modelo de lenguaje.
Decisiones D1–D7 tomadas según las recomendaciones; no queda ninguna pendiente. La lista de secciones dudosas
está revisada, por encargo de Jorge, y los cortes entre secciones corregidos (fase 1, «Revisión de los cortes»).

## Objetivo

Pedido de Jorge: «crear un algoritmo de colación dedicado solo para el patthana. Aquí se habilita PTS,
pero las palabras abreviadas que llevan una ° no deben ser consideradas como variantes. la información
de referencia/ventana debe ser precocida».

| | Requisito | Cómo se lee en este plan |
|---|---|---|
| R1 | Algoritmo dedicado | Actúa solo en las unidades `Paṭṭh`. El motor general no cambia para el resto del canon |
| R2 | PTS habilitada | Eᵉ entra en el Paṭṭhāna, donde la PTS lo imprime. Yamaka y Cūḷaniddesa seguían fuera; Jorge los añadió después (fase 7) |
| R3 | Las palabras con ° no son variantes | No dan lectura, ni omisión, ni acuerdo: Eᵉ no dice nada de esa palabra |
| R4 | Referencia y ventana precocidas | Se calculan una vez, se revisan y se guardan en un archivo. El cotejo solo las lee: no busca, no estima y no corrige páginas al ejecutarse |

## Lo medido (2026-12-24)

Mediciones de solo lectura sobre los XML y las fuentes vigentes. Las rehace
`research/precision/measure_patthana.py`: todas las tablas de esta sección dan las mismas cifras.

### El resultado actual

26 unidades cotejadas, 43.840 notas.

| Edición | Lecturas fiables | No fiables | Parte no fiable |
|---|---|---|---|
| Cᵉ | 12.720 | 16.814 | 57 % |
| Sᵉ | 15.566 | 7.242 | 32 % |
| Mᵉ | 467 | 3.985 | 90 % |
| Kᵉ (solo I.2 y I.3) | 1.880 | 674 | 26 % |
| **Todas** | **30.633** | **28.715** | **48 %** |

En el canon completo la parte no fiable es del 22 %. Cuántas de esas lecturas son correctas: no medido.

Coste actual: 535 s de cotejo y 58 s de montaje, sumando las 26 unidades, y hasta 2,1 GB en un proceso.

### Texto de la base que no está en ninguna unidad

De las 370.994 palabras de la VRI, **34.741 (9,4 %) no pertenecen a ninguna unidad y no se cotejan**.

| Tramo de la VRI | Palabras | Qué es | Dónde está en Sᵉ |
|---|---|---|---|
| `abh03m10`, pp. 4.1–4.194 | 30.217 | De los dukas 75 y siguientes al final del Dukapaṭṭhāna | Dentro de Paṭṭh IV.1 |
| `abh03m11`, pp. 5.1–5.38 | 4.524 | Todo el Tikatikapaṭṭhāna del Anuloma | Dentro de Paṭṭh V.2, líneas 14675–15823 |

La lectura del tramo se detiene donde acaba el archivo. En Paṭṭh IV.1 la base tiene 36.031 palabras y Sᵉ,
62.775: el testigo trae texto que la base no le ofrece.

### Las repeticiones

En las cinco unidades mayores solo es único el 14–17 % de los grupos de tres palabras y el 33–38 % de los
de cinco. Paṭṭh II.1 usa 2.254 palabras distintas en 73.008. Las anclas del motor general son palabras
únicas, y aquí casi no hay (1–2 %).

### La estructura sirve de coordenada

Se buscaron dos clases de «hitos»: la condición que cierra cada respuesta («…paccayena paccayo») y las
cuentas («hetuyā satta»). Se compararon sin espacios ni diferencias de sandhi y cantidad.

| Unidad | Hitos de la base | Sᵉ en orden | Mᵉ en orden | Cᵉ en orden |
|---|---|---|---|---|
| I.3 | 2.988 | 97 % | 100 % | 94 % |
| II.1 | 4.055 | 96 % | 100 % | 39 % |
| III.1 | 3.310 | 99 % | 100 % | 15 % |
| IV.1 | 2.077 | 99 % | 100 % | 7 % |
| V.1 | 1.707 | 98 % | 100 % | 91 % |
| V.2 | 1.301 | 94 % | 100 % | 93 % |

- «En orden» no prueba que cada hito caiga en su lugar: con tantas repeticiones puede emparejarse con el
  vecino. Lo comprueba la fase 2.
- Kᵉ llega al 66 % en I.3; su texto de la unidad tiene 41.803 palabras, frente a 64.093 de la base.
- Cᵉ cae en II.1, III.1 y IV.1 porque **corta la fórmula**: imprime «anantara…pe…» o «anantara-» donde la
  base dice «anantarapaccayena paccayo». Hay que reconocer también esas formas.

### La PTS

| Volumen | Páginas con texto canónico | Palabras | Unidad | Palabras con º |
|---|---|---|---|---|
| Tikap I | 1–7 | 1.026 | I.2 | 1 |
| Tikap II | 69–229 | 36.456 | I.3 (Kusalattika) | 28 |
| Tikap III | 317–344 | 4.309 | I.3 (Vedanāttika y siguientes); al final, resúmenes | 4 |
| Dukap | 1–353 | 62.850 | III.1; el final, sin confirmar | 185 |

- **La PTS solo imprime una parte.** Las páginas intermedias del Tikap son el comentario. Las partes V y VI
  no tienen texto seguido en la PTS, salvo resúmenes.
- **Es una edición esquemática.** Hay 8.889 elipsis, notas en inglés («as in 4») y tablas de cuentas.
- **El signo ° aparece en 218 palabras.** GRETIL lo escribe con guion y el lector lo recupera por regla. Al
  menos un caso es dudoso: «ºnāsaññāyatanakusalaṃ» parece el resto de una palabra partida entre líneas.
  (Comparado con el escaneo en la fase 4: el libro imprime un guion, y cuatro de los casos no son cortes.)
- **Hay otras abreviaturas sin °**, a las que R3 no se refiere:
  - palabras cortadas con punto: «atthip.», «nissayap.», «ārammaṇap. pacc.»;
  - iniciales con número: «H 7», «Ā 9», «Avg 7». Son 3.994 en Tikap II y 163 en Tikap III.

## Decisiones

Jorge, 2026-12-24: «Sigue las recomendaciones, y anótalas en el plan, pero no lo inicies».

| | Pregunta | Decidido |
|---|---|---|
| D1 | ¿Las abreviaturas de la PTS sin ° («atthip.», «H») reciben el trato de las que llevan °? | Sí, porque también son palabras cortadas. R3 solo nombra las de °, así que sin esta decisión quedarían como lecturas. No dan lectura, ni omisión, ni acuerdo |
| D2 | En «H 7», ¿se compara el número con «hetuyā satta»? | No en la primera versión. Un número distinto sí sería una variante real: se cuenta aparte y se decide con los casos delante |
| D3 | ¿Dónde entran las 34.741 palabras sin unidad? | El tramo de `abh03m10`, en Paṭṭh IV.1, que pasaría a leer dos archivos. El Tikatika, en una fila nueva entre V.2 y V.3: **`Paṭṭh V.5`, `anulomatikattikapaṭṭhānaṁ`** (el título de Sᵉ). V.3 y V.4 conservan su nombre |
| D4 | ¿Qué dice la nota de Eᵉ donde la PTS abrevia y donde no imprime nada? | Dos estados distintos, y ninguno es omisión. Se usan los valores que el XML ya tiene, sin crear otros |
| D5 | ¿Quién juzga la muestra final? | Jorge. El sistema prepara los casos sin veredicto |
| D6 | ¿Se autoriza una regeneración completa al final? | Sí, una sola, en carpeta aparte, cuando se cumplan los criterios |
| D7 | Dos fórmulas vecinas con las condiciones intercambiadas: ¿son dos variantes o un cambio de orden? | Dos variantes, cada una en su lugar: cada condición pertenece a su respuesta. Excepción: en las enumeraciones seguidas («hetupaccayo, ārammaṇapaccayo…») es un cambio de orden, como hoy. Solo en el algoritmo del Paṭṭhāna; el motor general sigue retirándolas |

El nombre de D3 y la D7 se decidieron el mismo día, tras la fase 0. D6 fija cómo será la regeneración; antes de lanzarla
se confirma con Jorge. Estas decisiones no autorizan commits ni la publicación.

## El algoritmo

    archivo de ventanas ──> 1. leer la sección ya delimitada en cada edición
                            2. situar los hitos: casillas pequeñas
                            3. alinear cada casilla, una edición cada vez
                            4. separar abreviatura, omisión y lectura
                            5. entregar las notas en el formato del motor actual

**1. Ventanas precocidas.** La unidad de trabajo deja de ser la unidad del XML (hasta 73.000 palabras) y pasa
a ser la **sección**: un tika o duka y, dentro, un capítulo (Paṭiccavāra, Sahajātavāra… Pañhāvāra) y su modo
(anuloma, paccanīya y los dos mixtos). El XML conserva sus unidades y su numeración.

**2. Hitos.** Cada fórmula recibe una coordenada: sección, pregunta («kusalaṃ → akusalo») y condición (una de
las 24, afirmada o negada). Se emparejan coordenadas en orden, no palabras. Un hito repetido solo vale si
también casan sus vecinos.

**3. Alineación por casillas.** Entre dos hitos quedan pocas palabras, así que cabe una alineación exacta
palabra por palabra. Cada edición se coteja sola contra la base, sin la tabla conjunta de todas, que es la
que obliga hoy a apartar testigos en los tramos grandes.

- La misma pareja de textos se alinea una vez y se reutiliza. HIPÓTESIS: con tanta repetición, el ahorro será
  grande. La prueba es contar parejas distintas frente a parejas totales (fase 2).
- La reutilización es solo del cálculo. Cada aparición conserva su nota, su página y su puntaje.

**4. Abreviatura, omisión o lectura.** El orden de las preguntas es fijo:

1. ¿La palabra impresa lleva °? Se sustituye por una marca vacía que ocupa su lugar y no casa con nada (R3).
   El motor ya hace esto en el Saṃyutta (`TRUNCATED_OUT`).
2. ¿Es otra palabra cortada o una fórmula abreviada («anantara…pe…», «atthip.»)? Es abreviatura y recibe el mismo trato (D1).
3. ¿El testigo remite a otro lugar («as in 4», «evaṃ vitthāretabbaṃ»)? No se afirma nada de lo remitido.
4. ¿Falta una casilla entera entre dos hitos seguros, sin marca? Solo entonces puede ser omisión.
5. Lo demás es lectura. Compuesto frente a frase sigue siendo variante.

Una abreviatura nunca se desarrolla en el texto publicado.

**5. Salida.** El mismo formato que entrega hoy `collate.variantes`. Así la verificación, el XML y el estilo
nuevo siguen igual. Todo entra en el XML; el umbral 0,93 solo marca.

## El archivo de ventanas

`data/units/patthana-ventanas.json`, versionado en git. Una fila por sección y edición:

| Campo | Contenido |
|---|---|
| Sección | Unidad del XML, tika o duka, capítulo y modo |
| Inicio y fin | VRI: archivo y párrafo. Sᵉ y Kᵉ: archivo y líneas. Cᵉ: archivo, página y entrada. Mᵉ: segmentos. Eᵉ: volumen, página y línea |
| Referencias | La página de cada edición en cada salto, para citar sin buscar |
| Control | Primeras y últimas palabras, número de palabras y número de hitos |
| Origen | Automático o revisado; fecha y motivo de cada corrección a mano |
| Huella | Suma SHA-256 de cada archivo fuente |

Reglas:

- Si cambia una fuente, su huella no coincide y el cotejo **se detiene con un aviso**. No recalcula solo.
- Una sección que una edición no tiene se declara «no impresa» o «abreviada». Nunca queda en blanco.
- Las secciones de una edición no se solapan, y los huecos entre ellas se enumeran.
- El programa que lo genera es aparte y no forma parte del cotejo. Las correcciones a mano se guardan como
  excepciones con su motivo y sobreviven a una nueva generación.

## Para empezar en una sesión nueva

Dónde está cada cosa en el código:

| Qué | Dónde |
|---|---|
| Textos de una unidad y sus ventanas actuales | `alignment/collate.py`: `texts`, `_vri_span` (se detiene al acabar el archivo), `_until_the_next`, `limit` |
| Cotejo cuyo formato de salida hay que respetar | `alignment/collate.py`: `variantes`; lo llama `apparatus/collated.py` |
| Exclusión de Eᵉ | `alignment/collate.py`: `EE_OUT_OF_SCOPE`, `ee_out_of_scope`; `verification/ee_validators.py`: `out_of_scope` |
| Palabras con ° | `alignment/collate.py`: `TRUNCATED_OUT`, `TRUNCATED_TOKEN`. `sources/gretil.py` recupera el signo como `º`; `pali_norm.normalize` lo pasa a `°` |
| Páginas de la PTS | `sources/gretil.py`: `paginas('Tikap I' … 'Dukap')`; `alignment/collate.py`: `_patth_page` (marcas impresas en Sᵉ); `editorial/pts/tikap-paginas-sin-texto.csv` |
| Hitos, emparejamiento y casillas | `alignment/patthana_milestones.py`: `milestones`, `pair`, `cells` |
| Alineador y notas | `alignment/patthana_align.py`: `collate` (una sección, una edición), `of_edition` (una unidad), `variantes` (todas las ediciones, en el formato del motor) |
| Texto de la PTS preparado para cotejar | `alignment/patthana_pts.py`: `text` (un tramo), `ready` (palabras sueltas) |
| Verificación en el sitio | `verification/patthana_verify.py`: `Place.routes`, `level` |
| Fiabilidad y muestra para Jorge | `research/precision/measure_patthana_truth.py`, `research/precision/sample_patthana.py` |
| Unidades | `data/units/tipitaka.json`: 32 filas `Paṭṭh`, 26 con texto de la VRI |
| Pruebas que hoy exigen que Eᵉ no entre | `tests/test_engine.py` |

Las rutas parten de `src/foureditions/`, salvo `data/`, `editorial/` y `tests/`.

Cómo se contaron los hitos: texto sin espacios ni signos, vocales largas como breves, letras dobles como
simples y nasal ante consonante como ṃ; secuencias comparadas con `difflib`. Límites de esa medición:

- las preguntas («kusalaṃ dhammaṃ paṭicca…») no llegaron a contarse: el patrón no reconoció ninguna;
- con la PTS solo casaron en orden 866 de 3.310 hitos en III.1 y 301 de 2.988 en I.3, porque el patrón no
  reconoce sus formas cortadas.

## Fases

Cada fase se prueba en memoria. No se regenera nada hasta la fase 6. Se propone una rama nueva, `patthana`,
con un commit por fase cuando Jorge lo pida.

### Fase 0. Línea de base

1. Guardar en `research/precision/` los scripts que rehacen las tablas de arriba.
2. Preparar un banco de cambios fabricados sobre texto real: sustituciones, omisiones, adiciones, fórmulas
   movidas a la casilla vecina y abreviaturas. Una parte se reserva y no se mira hasta la fase 5.
3. Medir el motor actual en ese banco: cuánto encuentra y cuánto inventa.
4. Contar cuánto texto deja hoy sin cotejar en los tramos grandes, por edición.

**Hecho cuando:** dos ejecuciones dan las mismas cifras.

#### Resultado (2026-12-24)

Cumplido: las tablas y el banco salen idénticos en dos ejecuciones, con distinta semilla interna de Python.

| Qué | Dónde |
|---|---|
| Tablas del plan y texto sin cotejar | `research/precision/measure_patthana.py` → `patthana_linea_base.json` |
| Tiempo y memoria del cotejo real | el mismo, con `--coste` → `patthana_coste.json` |
| Banco | `research/precision/measure_patthana_bench.py` → `patthana_banco.json` y `patthana_banco_{abierto,reservado}.jsonl.gz` |
| El motor de hoy en el banco | `--medir hoy` → `patthana_banco_hoy.json` y `patthana_banco_hoy.tsv.gz` (un caso por línea) |
| Pruebas | `tests/test_patthana_bench.py` |

Los programas están en `src/foureditions/research/precision/`; los datos, en `research/precision/`.

**El banco.** El texto de la VRI con cambios fabricados, unos 35 por cada mil palabras en cada edición. La cantidad
de cada clase se eligió; no está medida en las ediciones. Está congelado, con su suma SHA-256.

| Parte | Unidades | Palabras | Cambios |
|---|---|---|---|
| Abierta | 13: I.2, I.3, III.1, V.2 y nueve de VI | 160.734 | 27.865 |
| Reservada, abierta en la fase 5 con las reglas ya fijas | 13: I.1, II.1, IV.1, V.1, V.3 y ocho de VI | 163.678 | 28.412 |

**El motor de hoy, en la parte abierta:**

| Edición | Cambios que debía decir | Dichos en su sitio | Dichos con otro reparto | Retirados como cambio de orden | Notas falsas |
|---|---|---|---|---|---|
| Sᵉ | 4.380 | 88,3 % | 135 | 318 | 1,2 % |
| Kᵉ | 4.399 | 88,7 % | 133 | 330 | 0,9 % |
| Cᵉ | 4.393 | 87,9 % | 153 | 322 | 10,6 % |
| Mᵉ | 4.402 | 85,2 % | 88 | 332 | 1,2 % |

- **«Con otro reparto»:** las notas, juntas, dan el texto exacto de la edición, pero dividen o sitúan la
  diferencia de otra manera.
- **Condiciones intercambiadas entre dos fórmulas vecinas:** el motor retira más de la mitad (308 de 562 en Sᵉ).
  Sin contar esa clase, dice en su sitio el 95 % en Sᵉ y Cᵉ, el 96 % en Kᵉ y el 92 % en Mᵉ.
- **La fórmula cortada de Cᵉ** («anantara…pe…») sale como lectura en 621 de 622 casos. Es casi todo lo falso de
  Cᵉ. En el XML publicado hay 4.604 lecturas de Cᵉ con esa forma, y 1.001 figuran como fiables; no se
  comprobaron una a una.
- **Mᵉ calla más adiciones:** 48 de 803, y 131 de las 292 mitades de cláusulas trasladadas.

**Texto sin cotejar.** Solo ocurre con Kᵉ en I.3: 40.364 de las 62.500 palabras de la base se quedan sin Kᵉ
(65 %), y 16.659 palabras de Kᵉ no se leen. En Sᵉ, Cᵉ y Mᵉ, ninguna. Aparte, el motor recorta en los bordes
el texto que no casa con la base: en IV.1, unas 27.000 palabras de Sᵉ y 12.000 de Cᵉ, donde falta el tramo de
`abh03m10` (D3).

**Tiempo y memoria del cotejo real:** 369 s sumando las 26 unidades, con tres procesos a la vez, y un pico de
1,7 GB en un proceso (I.3). Solo cuenta el cotejo y la poda, sin leer los textos ni montar el XML. No coincide
con los 535 s y 2,1 GB de arriba, que venían de otro registro; la causa de la diferencia no se ha medido. Para
comparar el algoritmo nuevo se usará esta orden, que se puede repetir. El tiempo varía de una ejecución a otra.

**Límites del banco:**

- mide las notas del cotejo antes del puntaje y de la verificación, así que no dice cuáles saldrían como fiables;
- las ediciones reales difieren de la base mucho más que un texto con 35 cambios por mil palabras: las cifras
  sirven para comparar dos motores, no para estimar la precisión del XML;
- no fabrica texto vecino en los bordes, marcas de abreviatura de la VRI, divisiones de palabra ni sandhi;
- Kᵉ se fabrica en todas las unidades, aunque la edición solo se lee en dos;
- Eᵉ está fabricada, con sus tres abreviaturas (°, punto e inicial), pero no se midió: hoy está excluida.

### Fase 1. Ventanas precocidas

1. Aplicar D3, para que toda la base tenga sección. Comprobar antes que nada supone que los números de las
   unidades van en orden: la lectura sería V.2, V.5, V.3.
2. Generar el archivo con los títulos de cada edición y, donde falten, con los hitos.
3. Situar la PTS por sus páginas. Sᵉ lleva impresas marcas de página de la PTS: 155 del Tikap y 262 del
   Dukap. Son un punto de partida, no una prueba: en una medición anterior coincidían 68 de 155 y 192 de 262.
4. Confirmar dónde termina el Dukap y a qué sección va cada página de los resúmenes.
5. Entregar a Jorge la lista de secciones dudosas.

**Hecho cuando:** las 370.994 palabras de la base están en una sección y solo en una; cada sección tiene
inicio y fin, o una ausencia declarada, en las seis ediciones; las primeras y últimas palabras coinciden con
la fuente en todas; cambiar una letra de una fuente detiene el cotejo.

#### Resultado (2026-12-24)

Cumplido. El archivo sale idéntico en dos generaciones, en unos 30 segundos.

| Qué | Dónde |
|---|---|
| Las ventanas | `data/units/patthana-ventanas.json`, una línea por sección |
| Correcciones a mano, con fecha y motivo | `editorial/cotejo/patthana-ventanas-excepciones.json` |
| Lista de lugares dudosos | `research/precision/patthana_ventanas_dudosas.tsv` |
| Lo que lee el cotejo | `src/foureditions/alignment/patthana_windows.py` |
| El generador, aparte | `src/foureditions/alignment/patthana_windows_build.py` |
| Pruebas | `tests/test_patthana_windows.py` |

**D3.** La fila `Paṭṭh V.5` está en la tabla, entre V.2 y V.3. En V.2, Sᵉ termina ahora en la línea 14674. No se
encontró código que ordene las unidades por su número. El tramo de `abh03m10` entra en Paṭṭh IV.1 **solo en el
archivo de ventanas**: el motor general sigue leyendo un archivo por unidad.

**La base:** 2.157 secciones, que cubren las 370.994 palabras una sola vez.

| Edición | Secciones con texto | Corte por título propio | Por el texto | A mano | Estimado | Sin texto, declarado |
|---|---|---|---|---|---|---|
| Sᵉ | 2.153 | 1.356 | 784 | 10 | 3 | 4 |
| Kᵉ | 97 | 61 | 32 | 1 | 3 | 2.060 fuera de la copia |
| Cᵉ | 2.153 | 181 | 1.919 | 19 | 34 | 4 |
| Mᵉ | 2.157 | 2.133 | 24 | 0 | 0 | 0 |
| Eᵉ | 327 | 162 | 137 | 20 | 8 | 1.830 abreviadas |

- **«Fuera de la copia»** es una declaración que el plan no preveía: los tres volúmenes de Kᵉ acaban en el
  saṅkiliṭṭhattika de I.3, y decir «no impresa» sería falso.
- **Los cortes por el texto, puestos a prueba:** se rehicieron sin usar los títulos los 3.478 que lo tienen en Sᵉ,
  Cᵉ y Mᵉ. En 3.413 el corte cae a seis palabras o menos; en 64, entre 7 y 20; en uno, a más de 20. La
  prueba es anterior a las reglas del punto siguiente y a la revisión de los cortes; no se ha repetido.
- **Comprobación aparte:** se comparó cada ventana con su sección y con las dos vecinas. Aparecieron cortes mal
  puestos que constaban como seguros; se corrigieron con dos reglas generales y a mano. Un corte desplazado pocas
  palabras puede escapar a esta comprobación.

**La PTS.** Las 549 páginas tienen sección.

| Páginas | Contenido | Unidad |
|---|---|---|
| Dukap 1–353 | Hetuduka a parāmāsavippayuttaparāmaṭṭhaduka, completo | III.1, que termina en la misma sección |
| Tikap 1–7 | Paccayuddesa y paccayaniddesa | I.1 y I.2 |
| Tikap 69–229 | Kusalattika | I.3 |
| Tikap 317–332 | Vedanāttika, vipākattika y upādinnattika, en extracto | I.3, situado a mano |
| Tikap 333–335 | Tikas 5 a 21, enumerados | I.3 y II.1 |
| Tikap 336–339 | Dukas desde el sārammaṇaduka, enumerados | IV.1 |
| Tikap 340, 341, 342 y 343 | Dukatika, tikaduka, tikatika y dukaduka | V.1, V.2, V.5 y V.3 |
| Tikap 343–344 | Paccanīya, anulomapaccanīya y paccanīyānuloma | VI |

De las 417 marcas de la PTS que imprime Sᵉ, 415 caen dentro de las páginas de su sección y 2 a una página. En las
secciones largas, que ocupan muchas páginas, la prueba es débil. Quedan fuera de toda sección 168 palabras del
Tikap III, en seis huecos anotados: casi todo, notas del editor en inglés.

**Lugares dudosos: 54** (eran 56). Son 48 cortes estimados y 6 secciones sin texto. Leídos uno a uno contra la
fuente: ninguno está en la sección equivocada y las 6 ausencias son ciertas. Ningún título los respalda, y por eso
siguen en la lista.

#### Revisión de los cortes (2026-12-24)

Jorge encargó hacer en su lugar la revisión que le correspondía. La lista de dudosos no bastaba: había cortes mal
puestos que constaban como seguros. Se buscaron en todos los límites entre secciones, repartiendo el texto de cada
dos vecinas entre las dos secciones de la base, y se leyeron todos los señalados: 338.

| Qué se corrigió | Cómo | Sᵉ | Kᵉ | Cᵉ | Mᵉ | Eᵉ |
|---|---|---|---|---|---|---|
| La frase «… niṭṭhitaṃ», que cierra una sección, abría la siguiente | Regla general | 157 | 3 | 7 | 0 | 2 |
| El número de la fórmula o del título quedaba en la sección anterior | Regla general | 0 | 0 | 20 | 1 | 15 |
| Un «na» suelto quedaba separado de lo que niega | Regla general | 0 | 0 | 6 | 0 | 0 |
| Una fórmula, o parte de ella, estaba en la sección vecina | A mano, con su motivo | 4 | 1 | 12 | 0 | 2 |

- Los desplazamientos mayores están en Cᵉ: 70 palabras en VI.5, 35 en VI.2 y 27 en VI.10. Allí se siguen, sin
  títulos, fórmulas que solo se distinguen por una negación.
- **Un corte que se deja como está:** en el sahajātavāra del saññojanaduka (III.1), Cᵉ imprime «saññojanaṃ dhammaṃ
  saññojanaṃ dhammaṃ…pe…. paccayā». Las dos primeras palabras quedan en el sahajātavāra, donde Sᵉ y Eᵉ leen lo
  mismo seguido de «sahajāto …pe…». También podrían ser una repetición del impresor; el texto no lo decide.
- **Alcance de la búsqueda.** Se probó con cortes movidos a propósito. Movidos 10 o 20 palabras, halla del 78 al
  100 % en Sᵉ, Cᵉ y Mᵉ; movidos 2 o 4, del 14 al 98 %. En Kᵉ y Eᵉ, movidos 10 o 20 hacia atrás, del 33 al 60 %.
  Puede quedar algún desplazamiento de pocas palabras. Los cortes a mitad de frase se buscaron además por separado.
- La búsqueda, la lectura y las correcciones son de la misma mano. Una revisión independiente: no hecha.

### Fase 2. Hitos

1. Reconocer las 24 condiciones, sus negaciones, las preguntas y las cuentas, con las grafías de cada
   edición y las formas cortadas de Cᵉ y de la PTS.
2. Emparejar en orden dentro de cada sección.
3. Comprobar con fórmulas movidas que un hito no se empareja con el vecino.
4. Contar casillas, su tamaño y cuántas parejas son distintas.

**Hecho cuando:** ninguna fórmula movida del banco se acepta en la casilla equivocada; Sᵉ y Mᵉ no bajan de las
cifras de arriba; se conoce el tamaño de la mayor casilla sin hitos.

#### Resultado (2026-12-24)

Las tres condiciones se cumplen. El código está en `alignment/patthana_milestones.py`; el motor no lo usa aún. Las
cifras las rehace `research/precision/measure_patthana_milestones.py` en unos 25 s y quedan en
`research/precision/patthana_hitos.json`; dos ejecuciones dan el mismo archivo.

Un hito emparejado no es lo mismo que un **punto fijo**. Emparejado: las dos ediciones dicen lo mismo en ese orden.
Punto fijo: además casan los vecinos por los dos lados, ninguna otra colocación puntúa casi igual y no hay cerca
una fórmula gemela sin pareja. Solo los puntos fijos cortan casillas. Una duda agranda la casilla; no la corta mal.

**En el banco abierto** se sabe dónde va cada palabra:

| Edición fabricada | Puntos fijos | Mal puestos | Fórmulas intercambiadas en casilla ajena | Fórmulas trasladadas dadas por fijas | Palabras fuera de su casilla |
|---|---|---|---|---|---|
| Sᵉ | 26.897 | 2 | 0 de 562 | 0 | 31 de 151.736 |
| Kᵉ | 27.092 | 0 | 0 de 580 | 0 | 1 de 151.864 |
| Cᵉ | 27.175 | 1 | 0 de 570 | 0 | 18 de 151.347 |
| Mᵉ | 26.940 | 2 | 0 de 578 | 0 | 26 de 151.877 |
| Eᵉ | 25.868 | 0 | 0 de 564 | 0 | 1 de 150.748 |

- Los 5 mal puestos están junto a un `…pe…` o una omisión fabricados.
- Las reglas se ajustaron con este mismo banco. El cero no es una medida independiente: esa la dará la parte
  reservada en la fase 5, que no se ha abierto.
- El banco da unidades enteras, sin secciones ni números. No fabrica las preguntas sin «dhammo… dhammassa» de Cᵉ.

**En las ediciones**, primero los mismos hitos que contó la fase 0 (respuestas y parte de las cuentas), y después los
puntos fijos entre todos los hitos, preguntas incluidas:

| Unidad | Sᵉ fase 0 → ahora | Mᵉ | Cᵉ fase 0 → ahora | Puntos fijos Sᵉ | Mᵉ | Cᵉ |
|---|---|---|---|---|---|---|
| I.3 | 97 → 97,6 % | 100 % | 94 → 97,1 % | 93 % | 97 % | 92 % |
| II.1 | 96 → 96,4 % | 100 % | 39 → 96,2 % | 85 % | 94 % | 71 % |
| III.1 | 99 → 99,3 % | 100 % | 15 → 91,9 % | 87 % | 92 % | 59 % |
| IV.1 | 99 → 99,4 % | 100 % | 7 → 94,3 % | 89 % | 93 % | 60 % |
| V.1 | 98 → 98,5 % | 100 % | 91 → 97,3 % | 84 % | 92 % | 79 % |
| V.2 | 94 → 96,4 % | 100 % | 93 → 96,2 % | 84 % | 89 % | 77 % |

La fase 0 exigía además el mismo número en la cuenta; ahora un número distinto es una lectura y no impide
emparejar. IV.1 creció en la fase 1 con el tramo de `abh03m10`. Kᵉ da en I.3 97,5 % y 93 % de puntos fijos. Cuántos
puntos fijos son correctos en las ediciones reales: no medido.

**Casillas:**

| Edición | Casillas | Parejas distintas | Con 10 palabras o menos | Mayor casilla | Palabras de la base en casillas de más de 50 |
|---|---|---|---|---|---|
| Sᵉ | 67.249 | 28.298 | 89 % | 302 | 7 % |
| Mᵉ | 71.792 | 29.072 | 89 % | 512 | 5 % |
| Cᵉ | 57.487 | 25.317 | 87 % | 566 | 22 % |
| Kᵉ (I.2 y I.3) | 18.433 | 4.956 | 95 % | 227 | 8 % |
| Eᵉ | 2.639 | 2.240 | 49 % | 5.338 | 77 % |

- La hipótesis del ahorro se confirma en parte: sobran el 56–60 % de las alineaciones en Sᵉ, Mᵉ y Cᵉ, el 73 % en
  Kᵉ y solo el 15 % en Eᵉ. Es ahorro en número de casillas; en tiempo no está medido.
- Las doce mayores de Mᵉ, y diez de las de Sᵉ, están en V.3 y VI, donde enumeran muchas matrices sin fórmula que casar. Las tres mayores
  de Cᵉ, en II.1 y IV.1.
- Las cifras de Cᵉ son las de la fase 3: entonces se reconoció como cortada la condición sola con su signo
  («atthi,» por «atthipaccayena paccayo»), que Cᵉ usa sobre todo en IV.1.

**La PTS** casa el 36,0 % de aquellos hitos en I.3 y el 51,7 % en III.1 (en la fase 0, 301 de 2.988 y 866 de 3.310),
pero solo el 6 % y el 13 % de todos llegan a punto fijo. Resume secciones enteras, y sus casillas quedan grandes.
Propuesta para la fase 4, sin probar: acotarlas además por página o por el número de la pregunta.

### Fase 3. Alineador y clasificación, sin la PTS

1. Alinear Sᵉ, Kᵉ, Cᵉ y Mᵉ por casillas.
2. Aplicar las cinco preguntas del paso 4 del algoritmo, y D7. Contar cuántos intercambios de condiciones hay en
   las ediciones reales y listarlos.
3. Comparar con las notas de hoy: iguales, nuevas, perdidas y cambiadas. Leer una muestra de cada grupo
   contra la fuente.

**Hecho cuando:** en el banco encuentra al menos lo mismo que el motor actual y no inventa más, en cada edición
por separado; toda nota fiable que se pierda tiene una causa escrita.

#### Resultado (2026-12-24)

Las dos condiciones se cumplen. El código está en `alignment/patthana_align.py`; el motor no lo usa aún. Las cifras las
rehace `research/precision/measure_patthana_align.py`, y dos ejecuciones dan los mismos archivos:

| Qué | Dónde |
|---|---|
| El alineador en el banco abierto | `--banco` (31 s) → `patthana_banco_nuevo.json` y `patthana_banco_nuevo.tsv.gz` |
| Comparación con el XML publicado | `--ediciones` (57 s) → `patthana_alineador.json` |
| Cada nota fiable de hoy que no se conserva, con su causa | el mismo → `patthana_perdidas.tsv.gz` |
| Intercambios de condiciones | el mismo → `patthana_intercambios.tsv` (solo la cabecera: no hay ninguno) |
| Pruebas | `tests/test_patthana_align.py` |

**En el banco abierto:**

| Edición fabricada | Cambios dichos en su lugar, hoy → ahora | Notas falsas, hoy → ahora |
|---|---|---|
| Sᵉ | 88,3 → 99,0 % | 1,2 → 0,2 % |
| Kᵉ | 88,7 → 99,0 % | 0,9 → 0,0 % |
| Cᵉ | 87,9 → 98,6 % | 10,6 → 0,1 % |
| Mᵉ | 85,2 → 98,9 % | 1,2 → 0,1 % |

- De las 2.290 condiciones intercambiadas se dicen 2.289; hoy, 956. Las 622 fórmulas cortadas de Cᵉ se respetan todas.
- Las reglas se ajustaron con este mismo banco: no es una medida independiente. La dará la parte reservada en la
  fase 5, que sigue sin abrirse.
- Al motor se le midió tras el filtro que precede al XML, y a este alineador antes de unir las notas de las ediciones.

**Las notas fiables de hoy** (30.633 en el XML publicado):

| Edición | Fiables hoy | Se conservan | Pasan a abreviatura | Cambian de otra forma |
|---|---|---|---|---|
| Sᵉ | 15.566 | 15.186 (97,6 %) | 88 | 292 |
| Kᵉ | 1.880 | 1.859 (98,9 %) | 0 | 21 |
| Cᵉ | 12.720 | 9.434 (74,2 %) | 2.559 | 727 |
| Mᵉ | 467 | 459 (98,3 %) | 3 | 5 |

«Se conservan»: la misma lectura u omisión en el mismo lugar, o el mismo texto repartido en otras notas. Las 3.695
que no se conservan, por causa:

| Causa | Sᵉ | Kᵉ | Cᵉ | Mᵉ |
|---|---|---|---|---|
| Hoy se publica como lectura una palabra cortada («atthi», «upanissaya pacca», «na…pe…hetuko») o texto que la edición abrevia | 56 | 0 | 2.797 | 3 |
| Hoy omisión; la edición tiene ahí su `…pe…` | 21 | 0 | 44 | 0 |
| Mismo lugar, con el lema o la lectura delimitados de otro modo | 159 | 17 | 140 | 0 |
| La omisión queda dentro de una lectura más larga («indriyapaccayā» por «indriyapaccayena paccayo») | 6 | 1 | 188 | 0 |
| Las palabras de la lectura responden a otras de la base, o son un añadido junto a otra palabra | 47 | 1 | 36 | 2 |
| Hoy lectura; ahora omisión | 10 | 0 | 8 | 0 |
| Hoy omisión; la edición sí tiene texto, o falta otro tramo | 52 | 2 | 40 | 0 |
| La edición lee ahí lo mismo que la base | 27 | 0 | 27 | 3 |
| Hoy omisión o lectura; ahí no llega el texto de la edición | 0 | 0 | 6 | 0 |
| Lectura que ya no está en ninguna nota (dos casos, VI.5) | 2 | 0 | 0 | 0 |

**Notas nuevas** en palabras que hoy no tienen ninguna de esa edición:

| Edición | Lecturas | Pasajes que la base abrevia | Omisiones | Abreviaturas |
|---|---|---|---|---|
| Sᵉ | 3.595 | 342 | 1.276 | 948 |
| Kᵉ | 4.022 | 25 | 907 | 63 |
| Cᵉ | 2.807 | 166 | 1.763 | 2.976 |
| Mᵉ | 4.776 | 990 | 398 | 66 |

Se leyeron muestras de las causas principales y de cada clase de nota nueva, y se comparó con el texto impreso.
Entre las nuevas predominan las grafías, los títulos y el texto que hoy no se coteja. **La muestra sirvió para corregir
el alineador; la proporción de notas correctas en las ediciones reales no está medida** (fase 5).

**Intercambios de condiciones (D7): ninguno en las ediciones reales.** El buscador se probó antes con los
intercambios plantados en tres unidades del banco y los encuentra. En los casos de duda, revisados aparte en I.3, II.1–IV.1 y V.1–V.3,
una edición cambia una condición, pero la fórmula vecina no recibe la otra.

**Coste.** Cotejar y unir las 27 unidades: 129 s de cómputo, 45 s con tres procesos y 0,8 GB como máximo por proceso.
En la fase 0, el motor empleó 535 s y 2,1 GB en 26 unidades.

**Cómo se aplicaron las preguntas del paso 4:**

- D1 vale para las cuatro ediciones: una palabra cortada nunca es una lectura, tampoco si es de otra condición. Cᵉ
  corta de seis maneras: `hetu…pe….`, `hetu -…pe…-`, `hetupacca,`, `atthi,`, `vatthu pure,` y `na -…pe…- hetuko`.
- Un tema que podría ser palabra entera y no lleva signo («paṭisandhi» por «paṭisandhikkhaṇe», «kaṭattā») sigue siendo lectura.
- `(saṅkhittaṃ)` es palabra impresa: entra como lectura, pero no como pasaje escrito entero.
- La omisión que toca un corte solo estimado no se afirma: 41 casos en total.

**Límites conocidos:**

- Una adición larga puede contener dentro alguna palabra cortada, y se publicaría tal cual: 41 en Cᵉ y otras en Sᵉ no
  tienen palabra al lado y no salen; el resto sí.
- Los cambios de orden dentro de una frase (220 bloques en Cᵉ, 30 en Sᵉ, 2 en Kᵉ) se retiran sin nota, como hoy.
- Donde la base repite un pasaje y la edición lo trae una vez, el lugar de la omisión no está determinado. Se elige
  la colocación más barata.
- La fiabilidad de estas notas no está calculada: es la fase 5.

### Fase 4. La PTS

1. Comparar con el escaneo las 218 palabras con ° y corregir las que no lo lleven. Buscar también guiones
   que la regla no haya convertido.
2. Separar el inglés, los números de párrafo, las llamadas y las tablas de cuentas.
3. Aplicar R3 y dar el mismo trato a las abreviaturas sin ° (D1). Contar aparte los números de «H 7» que no
   coincidan con la base, sin publicarlos (D2).
4. Abrir Eᵉ **solo por el camino nuevo**. La regla general que lo excluye (`EE_OUT_OF_SCOPE`) sigue vigente en
   el motor general y para Yamaka y Cūḷaniddesa.

**Hecho cuando:** ninguna nota de Eᵉ, sea lectura, omisión o acuerdo, se apoya en una palabra con °; ni en una abreviatura sin °; ninguna
nota de Eᵉ cae fuera de las páginas impresas; las elipsis no producen omisiones; Eᵉ no aparece en Yamaka ni en
Cūḷaniddesa.

El riesgo está documentado: el 2026-12-21, un ensayo dio a Eᵉ 11.554 lecturas en Paṭṭh I.3, y 9.991 eran
silencios contados como omisiones. Ese caso será una prueba automática.

#### Resultado (2026-12-24)

Las cuatro condiciones se cumplen y están en `tests/test_patthana_pts.py`. El motor no usa aún nada de esto. Eᵉ
entra solo por `alignment/patthana_align.py`; `EE_OUT_OF_SCOPE` no ha cambiado.

| Qué | Dónde |
|---|---|
| Preparación del texto de la PTS | `alignment/patthana_pts.py` |
| Eᵉ en el banco abierto | `measure_patthana_align --banco` → `patthana_banco_nuevo.json` |
| Notas de Eᵉ por clase | `measure_patthana_align --ediciones` → `patthana_alineador.json`, apartado `nuevas`, `Ee` |
| Cuentas por iniciales que no coinciden con la base (D2) | el mismo → `patthana_cuentas_pts.tsv` |
| Lectura del escaneo de las palabras con ° | `patthana_guiones_pts.tsv` |

**El signo ° no está en el libro.** Se leyeron en el escaneo 214 de las 218 palabras. Lo impreso es siempre un guion
colgante (`sahajāta- . . .`), que GRETIL conserva y el lector convierte en °.

- 210 son palabras cortadas. 4 no lo son: `na-sampayutta`, `Na- S 1`, `nevasaññā-nāsaññāyatanakusalaṃ` y `Ās-Nat ti 3`.
- Las otras 4 están en Tikap III (320, 327, 336 y 339), del que no se encontró escaneo: sin comprobar.
- La regla no convertía los guiones a final de línea, ante una llamada o ante una coma. Ahora sí. Tres se confunden
  con una palabra partida y están escritos a mano, tras leerlos en el escaneo (`CUT_AT_LINE_END`).

**Qué se prepara:** se unen las palabras partidas entre líneas; las tablas se leen por columnas; el inglés, lo que va
entre corchetes y las sumas por iniciales quedan como un `…pe…`; se quitan números de párrafo y llamadas. `atthip.`,
`nevavip.-navip.-dh.-dhammo` y «H 7» son palabras cortadas (D1).

**Qué se exige a una nota de Eᵉ, además de lo que se exige a las otras ediciones:** no descansa en una palabra cortada
ni cruza un `…pe…`; lo que falta junto a uno es abreviatura; lo que sobra junto a uno no se publica (425 casos).

**Las notas:**

| Unidad | Lecturas | Pasajes que la base abrevia | Omisiones | Abreviaturas |
|---|---|---|---|---|
| I.1 | 1 | 0 | 0 | 1 |
| I.2 | 47 | 0 | 4 | 57 |
| I.3 | 1.136 | 4 | 293 | 1.883 |
| III.1 | 1.710 | 64 | 956 | 2.679 |

- Son las de cada sección. Al pasar a la unidad se descartan 8 omisiones junto a un corte solo estimado.
- El ensayo del 2026-12-21 daba en I.3 11.554 lecturas, 9.991 de ellas silencios contados como omisiones. Ahora son
  1.140 lecturas y 293 omisiones; 40.380 palabras de la base quedan como abreviadas.
- Más de la mitad de las omisiones (717 de 1253, por un patrón aproximado) son títulos de la base que el libro no imprime.
  Se tratan como en las otras ediciones.

**En el banco abierto:** 98,6 % de los cambios dichos en su lugar y 0,1 % de notas falsas. Se respetan 2.709 de las
2.711 abreviaturas plantadas. Las cifras de Sᵉ, Kᵉ, Cᵉ y Mᵉ no cambian. El banco no imita las tablas, el inglés
ni las erratas de la PTS, y sus reglas se ajustaron con él.

**Las cuentas por iniciales (D2).** De 4.849, 3.979 dan el número de la base (41 de ellas con el número de una nota
pegado), 152 dan otro y 718 no tienen enfrente una cuenta de la base. No se publica ninguna. Sin comprobar en el
escaneo si las 152 son del libro, de GRETIL o de un emparejamiento equivocado.

**Límites conocidos:**

- **Las erratas de GRETIL salen como lecturas de Eᵉ.** Cotejadas con el escaneo: `nanatara` por `anantara`, `aññanañña`
  por `aññamañña`, `idriya` por `indriya`. 227 de 2.962 lecturas tienen una palabra que aparece una sola vez en la PTS y
  ninguna en la VRI, Sᵉ ni Cᵉ; cuántas son errata no está medido. No se corrigen aquí: el plan no lo incluye.
- Se leyeron cuatro muestras contra el texto de GRETIL, y sirvieron para corregir la preparación. **La proporción de
  notas correctas no está medida** (fase 5).
- Alguna tabla irregular puede leerse aún en otro orden (Dukap 247).
- La PTS imprime «avyākato» y «nārammaṇe» donde la VRI tiene «abyākato» y «naārammaṇe». Salen como
  lecturas, igual que en el resto del canon.

### Fase 5. Fiabilidad y verificación

1. Medir la fiabilidad en el Paṭṭhāna. La tabla actual se calibró con 22 suttas de DN, MN, SN y AN; ninguna
   unidad es del Abhidhamma.
2. Adaptar la verificación: una fórmula que está cien veces en la página no demuestra que esté **en ese
   lugar**. La prueba debe incluir la coordenada.
3. Medir con la parte reservada del banco.
4. Preparar para Jorge 40 casos por edición, sin veredicto (D5).

**Hecho cuando:** hay cifras propias, con su margen, por edición; la tabla nueva solo se aplica al Paṭṭhāna y con
aprobación.

**Resultado (2026-12-24).** Tres programas: `verification/patthana_verify.py` (la verificación),
`research/precision/measure_patthana_truth.py` (la medida) y `research/precision/sample_patthana.py` (la muestra).

*La verificación.* Una nota queda demostrada si la reconstruyen dos de tres caminos, y cada uno tiene que llegar al
**sitio**, no solo encontrar la fórmula en la página:

| Camino | Qué comprueba |
|---|---|
| Letras | Entre las fórmulas que rodean la nota, la edición trae la lectura entre los mismos vecinos que VRI |
| Orden | Se alinea otra vez la sección, sin usar los hitos: en ese hueco está la lectura |
| Sitio | Donde la nota cita la edición rigen la misma pregunta y la misma condición que en VRI |

Una abreviatura exige además que uno de los dos sea «orden». Un pasaje que VRI abrevia y la edición trae entero no
tiene camino: queda sin demostrar, como en el resto del canon. Los tres caminos leen el mismo texto normalizado y
«letras» comparte los hitos con el cotejo: no son independientes.

*El banco.* Las reglas y la tabla se fijaron con la parte abierta; la reservada se leyó después y no cambió nada.

| Parte reservada | Notas | Verdaderas (margen del 95 %) | Verdaderas que se demuestran | Trasladadas a una fórmula gemela que se aceptan |
|---|---|---|---|---|
| Sᵉ | 5.139 | 99,92 % (99,80–99,97) | 97,1 % | 0 de 6.457 |
| Kᵉ | 5.131 | 99,84 % (99,69–99,92) | 96,9 % | 0 de 6.346 |
| Eᵉ | 7.267 | 99,92 % (99,82–99,96) | 97,9 % | 0 de 8.253 |
| Cᵉ | 5.749 | 100 % (99,93–100) | 96,7 % | 0 de 6.854 |
| Mᵉ | 5.132 | 99,98 % (99,89–100) | 97,1 % | 0 de 6.498 |

El alineador dice en esa parte entre el 98,5 y el 98,9 % de los cambios, según la edición (en la abierta, entre el 98,6 y el 99,0).

*Las ediciones reales.* Notas de cada edición por separado, antes de juntar las que coinciden:

| Edición | Notas | Demostradas | Sin demostrar | Pasajes enteros, que no tienen camino |
|---|---|---|---|---|
| Sᵉ | 30.461 | 29.109 (95,6 %) | 847 | 505 |
| Kᵉ | 7.698 | 7.549 (98,1 %) | 102 | 47 |
| Eᵉ | 8.827 | 7.589 (86,0 %) | 1.170 | 68 |
| Cᵉ | 36.263 | 32.499 (89,6 %) | 3.406 | 358 |
| Mᵉ | 11.941 | 10.400 (87,1 %) | 426 | 1.115 |

Demostrada no quiere decir correcta, ni sin demostrar, falsa.

*La tabla propuesta* (`patthana_fiabilidad_propuesta.json`) **no está en vigor y nada la lee**. Tal como sale del banco,
da más de 0,93 a todas las clases salvo a los pasajes enteros, también a lo que ningún camino demuestra: el banco
casi no fabrica errores del alineador, así que la tabla casi no distingue. No conviene aprobarla antes de juzgar la muestra.

*La muestra (D5).* `research/precision/muestra-oro/patthana-{Se,Ke,Ee,Ce,Ms}-2026-12-24.md`: 40 notas por edición, sorteadas con
semilla fija: 20 variantes demostradas, 12 sin demostrar y 8 abreviaturas, mezcladas y sin decir cuál es cuál. La clave
(`clave-patthana-2026-12-24.json`) guarda el grupo y su tamaño, con el que hay que pesar cada respuesta.

Límites:

- **La proporción de notas correctas en las ediciones reales no está medida**: la dará la muestra. Con 40 casos el margen es
  ancho: si las 20 demostradas de una edición fueran buenas, el límite inferior sería el 84 %.
- El banco parte de VRI y fabrica cambios sueltos. No fabrica pasajes enteros, ni otro orden de secciones, ni títulos distintos.
- Fallo conocido, sin corregir: donde VRI trae `…pe…`, el alineador puede partir una adición en dos notas («paccayo» → «paccayo
  pacchājātapaccayena paccayo āhārapaccayena paccayo» y «pacchājātapaccayena» → «indriyapaccayena»). El patrón sale en 66 pares de
  notas, entre 95.190. No todos se leyeron.
- En la parte reservada, 4 de las 6 notas falsas de Eᵉ son una abreviatura de «jhāna» tomada por omisión. No se corrigió,
  porque esa parte ya no serviría para medir.
- La distancia entre palabras del alineador se calcula ahora con `rapidfuzz`: 95.190 notas idénticas antes y después.

### Fase 6. Integración y publicación

1. Conectar el algoritmo en un solo punto: si la unidad es `Paṭṭh`, camino nuevo; si no, el de siempre. Un
   interruptor permite volver atrás.
2. Actualizar `docs/rules.md` §3, `docs/units.md`, `docs/limitations.md`, el README y las dos pruebas que hoy
   exigen que Eᵉ no entre en el Paṭṭhāna.
3. Compilar, pasar la batería completa y componer en memoria todas las unidades del Paṭṭhāna.
4. Regenerar una vez en carpeta aparte (D6) y comparar con lo publicado.
5. Medir la cobertura. Eᵉ se da con y sin Paṭṭhāna, para que siga siendo comparable con la anterior.

**Hecho cuando:** fuera del Paṭṭhāna las notas son idénticas a las publicadas; el texto de la base es idéntico;
dos ejecuciones dan el mismo resultado. Publicar, hacer commit y push se piden aparte.

**Resultado (2026-12-24).** Se generaron con el programa de siempre, en `build/pts-tres-obras`, los nueve ficheros de las
tres obras y cuatro de control (Saṃyutta I, Suttanipāta, Mahāniddesa, Dhammasaṅgaṇī). Después se regeneraron los 61 volúmenes en `build/completa-pts`.

| Comprobación | Resultado |
|---|---|
| Los 52 volúmenes de las demás obras, en los dos estilos | idénticos a los publicados, byte a byte |
| Los nueve de las tres obras | iguales a los de `build/pts-tres-obras` |
| Texto de la base en esos nueve | idéntico al publicado |
| Dos ejecuciones, la segunda sin memoria intermedia (cuatro ficheros) | idénticas |
| Notas repetidas; omisión dicha dos veces | ninguna |
| El banco entero, repetido con la versión final | las mismas cifras guardadas. Parte abierta: entre el 98,5 y el 99,0 % de los cambios dichos en su sitio, y un 0,24 % de notas falsas como mucho. Parte reservada: entre el 98,5 y el 98,9 %, y un 0,16 % |
| Batería de pruebas | 1.233 pasan, ninguna falla |
| Tiempo y memoria de cotejo y poda, 27 unidades, tres procesos | 242 s y 1,3 GB; antes, 369 s y 1,7 GB. Leer los textos, que ninguna de las dos cuenta, son otros 260 s |
| Búsquedas de ventana o de página al cotejar el Paṭṭhāna | ninguna; en Dhs I.9, que va por el motor general, el mismo contador da 19 |

*Qué se sabe de Eᵉ en cada nota.* «Se sabe qué lee» suma sus lecturas y omisiones, fiables o no, y las notas donde lee como la base:

| | Notas | Lectura u omisión fiable | No fiable | Lee como la base | Abrevia | No lo imprime, o no llega | Se sabe qué lee |
|---|---|---|---|---|---|---|---|
| Paṭṭhāna | 52.150 | 2.744 | 2.951 | 4.079 | 9.049 | 33.094 | 18,7 % |
| Yamaka | 10.874 | 3.209 | 662 | 2.358 | 3.163 | 770 | 57,3 % |
| Cūḷaniddesa | 5.885 | 121 | 10 | 86 | 1 | 5.665 | 3,7 % |
| Resto del canon | 223.675 | 102.478 | 32.030 | 78.709 | 1.986 | 3.182 | 95,3 % |
| Todo, antes | 280.833 | 102.478 | 32.030 | 78.709 | 1.986 | 60.340 | 75,9 % |
| Todo, ahora | 292.584 | 108.552 | 35.653 | 85.232 | 14.199 | 42.711 | 78,4 % |

De la suma de cada fila faltan las notas donde Eᵉ trae otro texto que no se hizo lectura. En el Paṭṭhāna, la PTS solo imprime
por extenso partes de I.1–I.3 y III.1.

*Dos fallos hallados al generar, corregidos.* Las direcciones de las palabras usaban otra numeración y llevaban a una palabra
vecina; ahora se traducen a la de la hoja, y sin correspondencia clara no se escribe dirección. Y las palabras abreviadas
salían en la nota como «Eᵉ absent», contra R3 y D4: ahora la nota calla y la tarjeta dice `Ee:abbreviated-passage`.

### Fase 7. La PTS del Yamaka y del Cūḷaniddesa

Pedido de Jorge del 2026-12-24: dar a la PTS de esas dos obras un tratamiento similar e incorporar las tres al cotejo. El
Mahāniddesa ya tenía la suya; lo que faltaba del Niddesa era el Cūḷaniddesa.

*Lectura adoptada.* Solo Eᵉ va por un camino propio; las demás ediciones siguen con el motor general y Eᵉ se une a sus notas.

*Cómo funciona.* `alignment/ee_apart_build.py` decide de antemano qué palabras de la PTS van con cada párrafo de VRI y lo
guarda en `data/units/ee-aparte.json` (29 unidades). `alignment/ee_apart.py` lo lee y coteja dentro de cada párrafo.
`alignment/own_path.py` dice qué unidad va por qué camino, y con `COLACIONADA_CAMINO_PROPIO=0` todo vuelve al de antes.

*La muestra.* 107 notas sorteadas, juzgadas **por un modelo de lenguaje, no por un filólogo**, sin leer la clave
(`muestra-oro/ee-aparte-2026-12-24.md`). Un primer sorteo se usó para buscar fallos y no cuenta.

| Notas de Eᵉ | Buenas | Ciertas, pero mal como nota | Falsas |
|---|---|---|---|
| Yamaka, demostradas (50) | 43 | 4 | 3 |
| Yamaka, sin demostrar (30) | 23 | 2 | 5 |
| Cūḷaniddesa, demostradas (20) | 18 | 2 | 0 |
| Cūḷaniddesa, sin demostrar (7) | 4 | 2 | 1 |

De los 19 casos que no son buenos, 10 desaparecieron con las correcciones que salieron de esa lectura, y no se perdió ninguno
bueno. La muestra corregida no se ha vuelto a sortear: la proporción de después no está medida.

## Criterios de éxito

| Requisito | Medida | Hoy | Meta |
|---|---|---|---|
| R1 | Cambios fuera del Paṭṭhāna | — | 0 |
| R1 | Base dentro de alguna unidad | 90,6 % | 100 % |
| R1 | Cambios dichos en su sitio, en el banco (Sᵉ, Kᵉ, Cᵉ, Mᵉ) | 88,3; 88,7; 87,9; 85,2 % | igual o más, por edición |
| R1 | Notas falsas en el banco (Sᵉ, Kᵉ, Cᵉ, Mᵉ) | 1,2; 0,9; 10,6; 1,2 % | igual o menos, por edición |
| R1 | Tiempo y memoria del cotejo (`--coste`, tres procesos) | 369 s; 1,7 GB | menos en ambos |
| R2 | Páginas canónicas de la PTS con sección asignada | 0 de 549 | 549 de 549 |
| R3 y D1 | Notas de Eᵉ apoyadas en una palabra con ° o en otra abreviatura | — | 0 |
| R4 | Ventanas o páginas calculadas durante el cotejo | todas | 0 |

La parte no fiable (48 %) se informará, pero **no es una meta**: bajarla sin medir la precisión sería solo
marcar menos.

## Riesgos

| Riesgo | Cómo se controla |
|---|---|
| Una fórmula se empareja con su gemela vecina | Fórmulas movidas en el banco; un hito repetido exige que casen sus vecinos |
| La PTS abrevia y se cuenta como omisión | Omisión solo entre dos hitos seguros y sin marca; prueba con el caso de I.3 |
| Un ° perdido en GRETIL se toma por palabra | Comparado con el escaneo en la fase 4; Tikap III, sin escaneo |
| Una ventana errónea queda fijada en el archivo | Palabras de control, huella y revisión de las dudosas |
| Las casillas de Cᵉ quedan grandes donde corta la fórmula | Medido en la fase 2: la mayor tiene 566 palabras; 948 pasan de 50 |
| Los números de nota cambian en los archivos del Paṭṭhāna | Se avisa en el README; no se reutilizan referencias antiguas |

## Fuera del plan

- El Yamaka, aunque también es repetitivo. *(Ya no: véase la fase 7.)*
- Juicios filológicos: ninguna nota explica qué lectura es mejor.
- Cambios en el motor general. Si aparece un error suyo, se anota y se propone aparte.
