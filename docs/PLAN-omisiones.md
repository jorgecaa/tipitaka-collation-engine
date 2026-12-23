# Plan: detección de omisiones

Estado: fases 0–5 hechas (fase 5, el 2026-12-23); el XML publicado se sustituyó ese día. Un commit por fase. Rama: **`auditoria`**; nada pasa a `main` sin
orden expresa. Origen: auditoría de la detección de omisiones del 22 de diciembre de 2026.

## Objetivo

Implementar todas las sugerencias de la auditoría (S1–S10), en la rama `auditoria`.

## Correcciones a la auditoría

Al preparar el plan se encontraron dos sugerencias que no pueden aplicarse como estaban escritas:

- **S5, abreviación y omisión con el mismo `absent`.** No es un error: es una decisión de Jorge del
  12 de diciembre («absent solo debe decir una cosa: la lectura no está»; `unknown._as_printed`).
  El plan no la cambia salvo que se decida en D1.
- **S3, mínimo de cinco letras.** Rompería un caso correcto ya probado: SN 4.8, Cᵉ «evaṃ», de cuatro
  letras. Basta con exigir que las palabras sean contiguas, y corregir la descripción de la regla.

## Decisiones previas

| | Pregunta | Recomendación |
|---|---|---|
| D1 | ¿La abreviación lleva un valor propio en el XML? | No. Mantener `absent` y documentar cómo se distingue: la nota de marca dice «inserts …pe…» y lleva `after` en vez de `lemma` |
| D2 | ¿Quién juzga la muestra de ausencias dudosas (S9)? | Jorge. El sistema prepara los casos sin veredicto |
| D3 | ¿Se autoriza una regeneración completa al final (fase 5)? | Sí, una sola, en carpeta aparte |

Las fases 0–3 no dependen de D1–D3.

## Fase 0. Línea de base

1. Fijar una lista de unidades: las 12 donde actúa la regla de lecturas largas y unas 100 al azar,
   con DN y Abhidhamma. Sin Eᵉ en Yamaka, Paṭṭhāna y Cūḷaniddesa (`docs/rules.md` §3).
2. Guardar en `research/precision/` un script que cuente, por edición: omisiones, abreviaciones,
   contradicciones entre nota y registro interno, y finales no alcanzados. En partes paralelas de
   un minuto.
3. Anotar los fallos de prueba ya existentes. Son dos, ambos sobre el XML publicado:
   `test_no_edition_omits_both_a_lemma_and_the_addition_beside_it_in_the_xml` y
   `test_no_note_is_published_twice` (Kv I.76 y AN 3.97).

**Hecho cuando:** dos ejecuciones dan las mismas cifras.

**Resultado (2026-12-22).** Script `measure_omissions.py`, 114 unidades
(`research/precision/omissions_units.txt`), dos ejecuciones idénticas, unos 95 segundos. Es otra
muestra que la de la auditoría, así que sus cifras no se comparan con aquellas (652 y 205).

| | Antes |
|---|---|
| Omisiones | 1.779 |
| Abreviaciones | 1.788 |
| Silencios que el registro interno contradice | 359 |
| Finales no alcanzados de cinco palabras o más | 11 |
| Lecturas con texto | 14.269 |
| Verdad fabricada: omisiones verdaderas halladas | 936 de 966 |
| Verdad fabricada: omisiones inventadas | 11 |

## Fase 1. Documentación y pruebas (S10)

- Cambiar `reason="omitted"` por `reason="absent"` en `docs/outputs.md`, `docs/pipeline.md`,
  `docs/single-unit.md` y `PIPELINE.md`.
- Corregir las cifras antiguas en los comentarios de `omission_heat` y `REFUTED`.
- Documentar D1.
- Pruebas nuevas: búsqueda de falsas ausencias (`_Presence.find`: dos lados, un lado, pasaje
  repetido) y comprobación por semejanza (`omission_heat`: omitida, presente, palabra corta, sin
  contexto).

**Hecho cuando:** las pruebas nuevas pasan sin cambiar el motor.

## Fase 2. Motor (S1, S2, S3, S7)

Todo en `alignment/collate.py`. Cada cambio lleva su interruptor, su prueba y su medición aparte.

| Paso | Cambio | Prueba |
|---|---|---|
| 2a (S1) | `_join_apart`: el resto de una lectura larga deja de afirmarse como omisión. El registro ya dice «otro texto»; la tarjeta lo dirá así | Vin II.133: Eᵉ no «omite» «na», «pādukāruḷhassa» ni «agilānassa dhammo…» |
| 2b (S3) | `_coherence`, regla b: exigir `w.position == v.position + 1` (al final, hasta dos palabras: ver el resultado) | «vā ca» no borra una omisión de «ca» 50 palabras después; SN 4.8 sigue igual |
| 2c (S2) | Una sola regla para mezclas de omisión y abreviación, la de `hushed`, también en `_join_apart` | Un silencio mixto da el mismo código en la nota y en el registro |
| 2d (S2) | Control final: si la nota dice «omite» y el registro «otro texto», no se afirma la omisión y se cuenta en el informe | Ninguna contradicción en la muestra |
| 2e (S7) | Aviso en el informe: finales no alcanzados de cinco palabras o más, por edición. No crea notas | SN 45.140, Eᵉ: 41 palabras |

2d va después de 2a: si se hace antes, oculta el defecto en vez de corregirlo.

**Hecho cuando:**
- las omisiones de la muestra de la auditoría bajan de 652 a unas 445, y las contradicciones de 205 a 0;
- en la verdad fabricada no se pierde ninguna omisión verdadera que antes se encontrara;
- no cambia ninguna lectura con texto, salvo las que se listen y expliquen una a una.

**Riesgo de 2c:** las abreviaciones puntúan 0,99 y casi siempre cruzan el umbral. Si la medición
muestra ausencias falsas nuevas, los silencios mixtos se separan en dos notas.

**Resultado (2026-12-22).** `measure_omissions --compare before after`, sobre la muestra fija de la
fase 0 (no la de la auditoría):

| | Antes | Después |
|---|---|---|
| Omisiones | 1.779 | 1.424 |
| Abreviaciones | 1.788 | 1.787 |
| Silencios que el registro interno contradice | 359 | 0 |
| Lecturas con texto | 14.269 | 14.266 |
| Omisiones verdaderas halladas, verdad fabricada | 936 de 966 | 936 de 966 |
| Omisiones inventadas, verdad fabricada | 11 | 11 |

- 2a resuelve 354 de las 359 contradicciones. De las otras 5, tres eran silencios fijados a mano y
  dos abreviaciones: la nota era la correcta y ahora el registro dice lo mismo. Con los cuatro
  interruptores en su valor antiguo, el resultado es el de partida.
- **Añadido al plan: las notas fijadas a mano.** Catorce unidades tienen lecturas puestas a mano
  (`NOTE_EXCEPTIONS`), que necesitan una nota de esa edición en su sitio. La primera versión de 2a
  quitó ese apoyo en AN 9.26, y 2d retiró tres silencios puestos a mano en SN 55.19. Lo detectó
  `test_bounds_settle`. Esas ediciones conservan en esas unidades la disposición anterior, y 2d
  retira allí las omisiones contradichas que no se pusieron a mano (23 en cinco unidades).
- **Cambio sobre el plan, 2b.** Se admite también una palabra en medio (`ABSORBED_REACH = 2`). La
  palabra contigua del plan creaba una omisión falsa en DN 27: Bᵉ «kho te vāseṭṭha», Sᵉ y Kᵉ «kho
  vāseṭṭhā te».
- **2c no actúa en la muestra**: ningún silencio mixto. Lo cubre su prueba.
- Lecturas con texto que desaparecen, las tres del mismo tipo: el lema sin las palabras que la
  omisión falsa quitaba, sin palabra propia de la edición. Son Dhs I.5 Sᵉ (posición 102) y MN 134 Kᵉ
  (474 y 535).

## Fase 3. Veredictos de página (S6)

1. Clave nueva: unidad, posición en la base, lema y edición, en vez del número de nota. Cambian
   `verification/silence.py`, que escribe, y `apparatus/unknown.py`, que lee.
2. Migrar las 318 omisiones comprobadas solo si el lema aparece en una única nota de la unidad. Las
   demás van a una lista de pendientes; no se borra ninguna.
3. Los 1.706 veredictos automáticos, todos del SN, se rehacen en la fase 6 con las notas nuevas.
4. Guardar en el registro el resultado de la comprobación («la trae», «la salta»). Hoy
   `refuted_reason` lo deduce de los dos decimales del puntaje, y la fase 4 rompería esa deducción.

**Hecho cuando:** renumerar las notas de una unidad en una prueba no cambia los veredictos aplicados.

**Resultado (2026-12-22).** Cada veredicto lleva ahora `posicion`: el lugar de la última palabra del
lema en la base cotejada. Se aplica por unidad, posición y edición, y solo si el lema sigue siendo el
mismo.

| Archivo | Filas | Situadas | Pendientes |
|---|---|---|---|
| `omisiones-comprobadas.json` | 318 | 206 | 112 |
| `silencio-veredictos.json` | 1.706 | 1.556 | 150 |
| `silencio-revisado.json` (a mano) | 275 | 250 | 25 |

- Sobre el XML del 22 de diciembre se aplicarían 297 veredictos; por número de nota, 10.
- **Cambio sobre el plan.** Se sitúa cada fila por su nota en el XML guardado del 9 de diciembre,
  comprobando el lema; si eso falla, por el lema cuando aparece una sola vez en la unidad. La regla del
  plan, sola, dejaba fuera más filas. Script: `research/precision/place_verdicts.py`.
- Las filas pendientes siguen en su archivo, no se aplican y el informe las cuenta. Ningún veredicto
  se cambió ni se borró.
- El registro guarda lo que halló la comprobación (`como`). Los registros anteriores, que no lo
  tienen, se leen como hasta ahora.
- **Límite.** Si la base de una unidad gana o pierde palabras, sus posiciones dejan de valer: la
  comprobación del lema impide aplicarlas mal, y hay que volver a situarlas.

## Fase 4. Puntaje y calibración (S4, S8)

Va después de la fase 2, porque la tabla debe medir el motor corregido.

1. **Analizar antes de diseñar.** `research/informes/fiabilidad.jsonl` ya guarda la longitud del
   lema y las repeticiones del contexto. Comprobar si separan omisiones válidas de falsas. La
   calidad de la alineación vecina no se guarda: hay que añadirla.
2. **Ampliar la muestra** de `verification/calibration.py` con Vinaya, Khuddaka (sin Cūḷaniddesa) y
   Abhidhamma (Dhs, Vibh, Kv; sin Yamaka ni Paṭṭhāna).
3. **Dividir la clase «omisión»** solo por las señales que separen, con 30 casos o más por grupo.
4. **Medir fuera de muestra:** unas unidades ajustan la tabla y otras la evalúan.
5. Rehacer `data/manifests/fiabilidad.json`. El umbral sigue en 0,93.

**Hecho cuando:** fuera de muestra, la precisión de las omisiones fiables no baja y las lecturas
con texto conservan su precisión (98,60 % en la tabla del 13 de diciembre). Si ninguna señal
separa, S8 se cierra con ese resultado y solo se aplica S4.

**Resultado (2026-12-22).** Se rehicieron solo las celdas de omisión, con 48 unidades de todo el canon
(3.325 omisiones fabricadas), y se evaluaron en otras 34, con otra semilla (936 omisiones).

| Lo que halla la comprobación | Puntaje antes | Puntaje ahora | Válidas fuera de muestra | Ciertas fuera de muestra |
|---|---|---|---|---|
| La edición salta el lema | 0,96 | 0,96 | 97,4 % | 99,3 % |
| La edición lo trae | 0,59 | 0,72 | 82,3 % | 98,4 % |
| Ni una cosa ni otra | 0,37 | 0,49 | 77,2 % | 91,2 % |

«Válida» es la vara de la tabla. «Cierta» solo pregunta si la edición carece de esas palabras.

- **Entran las mismas omisiones que antes** (760 de 936). El error medio del puntaje baja de 0,075 a
  0,063.
- **Las lecturas no cambian**: conservan sus celdas del 13 de diciembre.
- **S8 se cierra sin dividir la clase.** La longitud del lema y la nota contigua de la misma edición
  separan, pero ningún grupo con 30 casos sube al umbral. La semejanza del texto vecino sí bajaría un
  grupo: apartaría 74 omisiones, todas ciertas fuera de muestra.
- **Que «la edición lo trae» salga casi siempre cierta en lo fabricado no autoriza a publicarla.** En
  el corpus, el 10 de diciembre, solo 9 de 1.229 eran omisiones.
- En 40 unidades reales entran las mismas afirmaciones con las dos tablas: 6.681 puntajes
  calculados, ninguna cambia. (Medido el 23 de diciembre. La medición del commit `cc772093` no
  valía: se hizo sin el revisor, y sin él no se calcula el puntaje.)
- **Límite.** Un registro anterior al 22 de diciembre no guarda lo que halló la comprobación, y se
  deduce del puntaje, que era 0,59 y ahora es 0,72. Volver a componer la ficha sobre un XML anterior
  no reconocería esas omisiones; una regeneración completa, sí.
- Scripts: `calibration --tabla --clase omisión` y `research/precision/measure_omission_score.py`.

**D4, la vara de validez (autorizada el 2026-12-23).** Desde el 21 de diciembre las notas de varias
ediciones que comparten palabras se unen, y las omisiones se cortan donde empieza la nota de otra. La
vara contaba ambas cosas como error. Ahora acepta:

- la palabra del lema que no varía en una edición, si varía en otra de la misma nota;
- la omisión cortada, si otras notas de la misma edición dicen el resto.

| Válidas en lo fabricado (48 unidades) | Vara anterior | Vara adaptada |
|---|---|---|
| Lecturas | 89,8 % | 98,4 % |
| Omisiones | 88,0 % | 90,0 % |

**Corrección.** Se atribuyeron al corte 312 de las 3.325 omisiones. Con la vara adaptada son 67. La
mayoría de las demás son ambiguas de sitio: la edición omite unas palabras junto a su repetición, y el
texto que queda es el mismo se señale donde se señale.

**La tabla completa se rehizo, pero no se puso en vigor.** Está en
`research/precision/fiabilidad-propuesta.json`. Comparación en 34 unidades fabricadas aparte y en 40
reales:

| Tabla | Entran, de 7.560 | Ciertas entre las que entran | Reales que dejan de ser fiables, de 6.681 |
|---|---|---|---|
| En vigor | 7.314 | 99,62 % | — |
| Propuesta (vara adaptada) | 6.999 | 99,63 % | 551 |
| Propuesta, y aceptar la palabra vecina ya anotada | 7.279 | 99,62 % | 242 |

- Bajan dos grupos que con más casos quedan justo bajo el umbral: dos o tres palabras, cada una con su
  variante (91,9 % válidas), y una palabra más o menos que el lema (89,7 %).
- En el primero, 70 de los 78 fallos son notas ciertas: una de las palabras ya se había anotado antes
  con la misma variante.
- Ningún grupo de omisiones cruza el umbral, tampoco si se aceptan las ambiguas de sitio.
- Un grupo que ahora tiene menos de 30 casos conserva los que tenía. Sin eso subían lecturas que la
  propia edición desmiente, porque el motor casi ya no las produce en lo fabricado.

**D5, decidida (Jorge, 2026-12-23).** Se mantiene la tabla en vigor.

## Fase 5. Regeneración única (requiere D3)

1. Compilar con `python3 -m foureditions.cli.build_cython` y comprobar los sellos.
2. Componer en memoria las unidades mayores (todo Paṭṭhāna y Yamaka). Seguir solo con cero errores.
3. Batería completa de pruebas, en partes paralelas.
4. `regenerate --all --output build/regeneracion-omisiones`. La del 22 de diciembre duró 68 minutos.
5. Comparar con el XML del 22 de diciembre, por edición: omisiones fiables (21.329) y no fiables
   (58.562), abreviaciones y lecturas perdidas o nuevas.

**Hecho cuando:** 61 archivos, cero errores, texto base idéntico y diferencias explicadas por fase.
Sustituir `build/collated` es una decisión aparte (autorizada y hecha el 2026-12-23; el anterior, en
`build/anterior-2026-12-22`).

**Resultado (2026-12-23).** 61 archivos en 56 minutos, cero errores, texto base idéntico. Antes: 80
unidades mayores sin errores y batería completa sin fallos nuevos.

| Afirmaciones | 22 de diciembre | 23 de diciembre | Diferencia |
|---|---|---|---|
| Omisiones no fiables | 58.502 | 52.497 | −6.005 |
| Omisiones fiables | 21.329 | 21.353 | +24 |
| Lecturas fiables | 375.822 | 375.884 | +62 |
| Lecturas no fiables | 63.726 | 64.138 | +412 |
| Abreviaciones | 16.037 | 16.038 | +1 |

Las repetidas en un mismo sitio se cuentan una vez; por eso son 58.502 y no 58.562.

- 5.539 omisiones no fiables desaparecen y 525 omisiones pasan a ser lecturas (35 de ellas, fiables).
- 13 afirmaciones fiables desaparecen o dejan de serlo. No se han juzgado una por una.
- Veredictos de página que llegan al XML: 263 (antes, 11). Otros 262 no se aplican, por falta de sitio.
- Ninguna nota se publica ya dos veces. La prueba de la omisión del lema y de su añadido sigue
  fallando: 157 casos, antes 156.

**Sin cumplir:** las diferencias no están explicadas por fase. Incluyen además el arreglo `a2299bef`,
posterior a la regeneración del 22 de diciembre.

**Defecto encontrado, corregido después (abajo).** Cuando una nota vale para todas las apariciones de una palabra, su
lectura se copia en cada una, aunque sea un pasaje largo que la edición imprime una vez. En DN 11, un
pasaje de Cᵉ sale así en 28 sitios y otro en 18. Ya ocurría (Yam I.7, 49 sitios). Las lecturas de
ocho palabras o más repetidas tres veces o más en una unidad pasan de 371 sitios a 457; las añadidas
son no fiables y no llegan al estilo nuevo. No se ha localizado el paso exacto que las copia.

**Corrección del 2026-12-23: lecturas tomadas de otro sitio.** El defecto anterior no estaba en el cotejo
ni en las notas «para todas las apariciones», sino en `unknown.py`, que añade a cada nota lo que dicen las
ediciones no citadas. Buscaba el caso en `REVISION-MANUAL.tsv` por unidad, edición, lema y palabra
anterior, y si ninguna coincidía tomaba el de otro lugar. Ahora usa solo lo que el registro de la nota
guarda de ese sitio (`aside_of`). La regla que quita la segunda omisión junto a un lema omitido cuenta
también las abreviaciones, que se escriben `absent` después de ella.

Aplicado a una copia (`build/marcado-2026-12-23`), sin regenerar, en 190 segundos:

| Afirmaciones no fiables | Publicado | Copia |
|---|---|---|
| Omisiones | 52.497 | 49.075 |
| Lecturas | 64.138 | 65.741 |
| Abreviaciones | 1.392 | 1.260 |

- Las fiables no cambian, ni el estilo nuevo salvo sus fichas.
- DN 11: el pasaje de Cᵉ pasa de 28 sitios a 1. Las dos omisiones seguidas pasan de 157 a 0.
- Las lecturas no bajan porque unas 5.500 notas que solo decían que la edición «escribe por entero»
  muestran ahora el texto (`full="true"`).

**Lecturas apartadas cuyo lema se acortó (2026-12-23).** Cuando se aparta una edición, la nota se acorta
a las palabras en que difieren las demás (`TRIM_LEMMA`), pero la lectura apartada seguía entera junto al
lema corto: Dhātuk I.23, Kᵉ «sāhuppaññākusalesu» sobre «sādhu». Eran 3.661 lecturas no fiables. Ahora
dicen a qué palabras corresponden: `for="sādhu paññā kusalesu"`, y lo mismo en el texto visible
(`docs/outputs.md`). No se recortan: en 1.716 ningún corte único deja una lectura.

El registro de la nota guarda el lema del cotejo (`lema_cotejo`). Aplicado a una copia
(`build/marcado-lema-entero`), sin regenerar: solo cambia esa indicación, y regenerar el SN I da el mismo
archivo byte por byte.

## Fase 6. Después de regenerar (S6, S9)

1. Rehacer los veredictos de página del SN y volver a marcar las tarjetas. Falta comprobar si el
   marcado puede ejecutarse solo; si no, exige otra regeneración y se consulta antes.
2. Recontar las ausencias con indicios en un solo lado (1.667 el 13 de diciembre).
3. Preparar una muestra de 80, repartida por edición y longitud, con el texto de la base y el de la
   edición. Sin veredicto (D2).
4. Con los veredictos, proponer si «un lado» basta para no publicar la ausencia. Aplicarlo sería un
   cambio nuevo, con su aprobación.

## Correspondencia

| Sugerencia | Fase |
|---|---|
| S1 lecturas largas | 2a |
| S2 contradicciones | 2c, 2d |
| S3 reparación no contigua | 2b |
| S4 recalibrar | 4 |
| S5 valor propio para la abreviación | D1, 1 |
| S6 veredictos por posición | 3, 6 |
| S7 finales no alcanzados | 2e |
| S8 puntaje más fino | 4 |
| S9 ausencias dudosas | 6 |
| S10 documentación y pruebas | 1 |

## Reglas de ejecución

- Antes de cada fase, comprobar que la rama activa es `auditoria`.
- Un commit por fase, solo con autorización. Sin `push` ni fusión.
- `corpus.db` y las fuentes no se escriben.
- Si una fase no cumple su criterio, se detiene y se informa antes de seguir.

## Fuera del plan

Los dos fallos de prueba anotados en la fase 0 no estaban entre las sugerencias. Se vigilan, pero
corregirlos requiere autorización aparte.
