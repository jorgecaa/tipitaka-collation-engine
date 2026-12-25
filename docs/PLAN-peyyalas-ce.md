# Plan: pasajes que Cᵉ escribe enteros donde otras ediciones los abrevian

Estado: propuesto el 2026-12-23. Fases 0 a 3 y 5 y puntos 1 a 3 de la fase 4 hechos
entre el 23 y el 24; la fase 6, hecha y publicada el 24. Los puntos 4 y 5 de la fase 4 no se hacen: no se llega al 98 %. Se trabajó en la rama
`auditoria`, ya borrada; está en `main`. Origen: auditoría del manejo de los peyyālas en Cᵉ, del 23 de diciembre de 2026.

## Objetivo

Implementar todas las sugerencias de la auditoría (S1–S10).

## Correcciones a la auditoría

Al preparar el plan se precisaron cuatro puntos:

- **S1, los casos.** De las cinco unidades con señal de corte, solo DN 11 y DN 12 se leyeron. En AN 5.10
  y AN 10.197 el fallo puede estar en la página inicial de la tabla y no en el tope. Se leen antes de
  decidir.
- **S3, las 781 declaraciones son un máximo.** Algunas no abrevian nada: «(dhātuyamakaṃ paripuṇṇaṃ
  peyyālena)» es un cierre. Copiar sin más la forma de Sᵉ y Kᵉ crearía marcas falsas.
- **S7, la causa no está localizada.** En MN 10 se comprobó la falsa ausencia, no el paso que la crea.
- **S9, el sitio.** La VRI no tiene palabras dentro del pasaje abreviado, así que una variante interior
  no tiene lema propio en el XML. Ver D4.

## Decisiones previas

Aprobadas las recomendaciones (Jorge, 2026-12-23). D2 sigue pendiente de su juicio sobre la lista.

| | Pregunta | Recomendación | Bloquea |
|---|---|---|---|
| D1 | ¿Puede «in full» llegar a ser fiable si pasa la verificación nueva y su control? | Sí, solo con las dos cosas. Si el control falla, sigue como no fiable | Fase 4 |
| D2 | ¿Qué declaraciones con paréntesis de Cᵉ abrevian? | Jorge. El sistema prepara la lista de formas distintas, sin veredicto | Paso 1c |
| D3 | ¿Cómo se escribe un despliegue parcial en el XML? | `full="partial"`, y en el texto visible «in full in part». Es una marca mecánica, sin prosa | Paso 2b |
| D4 | ¿Dónde van las variantes de dentro del pasaje? | Primero, a un informe fuera del XML. Publicarlas sería otra decisión, con el informe a la vista | Fase 5 |
| D5 | ¿Se autoriza una regeneración completa al final, en carpeta aparte? | Sí, una sola | Fase 6 |

La fase 0 y los pasos 1a, 1b, 2a, 2c y 3a no dependen de ninguna.

## Fase 0. Línea de base y contadores (S10)

1. Guardar en `research/precision/` la lista de las 203 unidades de la auditoría y un script
   `measure_peyyala_ce.py`. Ese prefijo lo deja fuera de la huella del cotejo. Partes paralelas de un
   minuto. Se añaden DN 11, DN 12, AN 5.10, AN 10.197 y Kv I.76 si no están.
2. **S10.** En `_additions` (`alignment/collate.py`), cada descarte se cuenta también por edición. Los
   totales actuales se conservan, porque los lee la cabecera (`rendering/tex.py`).
3. Muestra aparte de 60 unidades, con otra semilla, que no se mira hasta la fase 6.

| Cᵉ, 203 unidades | Auditoría |
|---|---|
| Marcas de la VRI con texto de más en Cᵉ | 385 de 5.056 |
| Reconocidas como «in full» | 112 |
| Fragmentos no dichos | 303 (6.942 palabras) |
| — a 1–5 palabras de la marca | 123 |
| — Cᵉ también abrevia allí | 116 |
| — sitio ambiguo | 64 |

**Hecho cuando:** dos ejecuciones dan las mismas cifras, y S10 no cambia ninguna nota.

**Resultado (2026-12-23).** Cumplido. 206 unidades en unos 80 segundos, cero errores. Las
afirmaciones y los fragmentos son idénticos antes y después de S10.

| 203 unidades | Cᵉ | Sᵉ | Kᵉ | Eᵉ |
|---|---|---|---|---|
| Unidades cotejadas | 203 | 203 | 198 | 198 |
| Marcas de la VRI con texto de más | 385 | 269 | 246 | 174 |
| «In full» según el motor | 111 | 102 | 96 | 59 |
| Fragmentos no dichos | 303 | 207 | 186 | 131 |
| — sus palabras | 6.942 | 1.301 | 1.103 | 1.121 |
| — de ocho palabras o más | 51 | 55 | 47 | 28 |
| Motivo: junto a la marca | 123 | 101 | 94 | 54 |
| Motivo: la edición también abrevia | 116 | 60 | 53 | 47 |
| Motivo: sitio ambiguo | 64 | 46 | 39 | 30 |

- Los contadores nuevos están en el informe de cada unidad, bajo `texto de más por edición`.
- Los 111 «in full» de Cᵉ quedan en 105 lecturas al final del cotejo. No se ha mirado dónde se pierden
  los otros seis.
- Mᵉ tiene 32 fragmentos no dichos, todos cortos, y ningún «in full».

**Corrección a la auditoría.** El tope corta en 29 unidades, no en 32: la auditoría lo calculó solo con
la longitud de la VRI, y el motor usa la mayor entre la VRI y Sᵉ. Por lo mismo, la ventana de Kv I.76
llega a la p. 554 y la unidad siguiente empieza en la 556. Su señal de corte se midió contra una ventana
más corta que la real y no sirve; hay que medirla de nuevo en 1a.

## Fase 1. Lo que se lee de Cᵉ (S1, S2, S3)

| Paso | Cambio | Prueba |
|---|---|---|
| 1a (S1) | El tope de páginas deja de cortar una unidad cuyo cierre no se ha leído. Si el tope actúa antes de la página de la unidad siguiente, se comparan las últimas palabras de la VRI con lo leído y con las páginas que faltan. Solo se amplía si estas aportan el cierre, y nunca más allá de la unidad siguiente | DN 11 llega a la p. 538 y DN 12 a la p. 592; SN 35.86 no se extiende hasta la p. 176 |
| 1b (S2) | Aviso en el informe: unidad, última página leída y página de la siguiente, cuando el tope corta | Todas las unidades cortadas avisan, amplíen o no |
| 1c (S3) | Declarar en `alignment/peyyala.py`, solo para Cᵉ, las formas aprobadas en D2. «(saṅkhittaṃ)» se mide aparte: 563 de sus 565 casos están en el Paṭṭhāna | SN III: «yathā rūpakkhandhe vitthāro… vitthāretabbā» deja de ser lectura; un cierre con «peyyālena» no es marca |

- **1a:** AN 5.10, AN 10.197 y Kv I.76 se leen antes. Si falla la página inicial, la corrección de la
  tabla se propone aparte.
- **1c:** el índice de búsqueda guarda el texto de Cᵉ ya normalizado. Hay que comprobar si las marcas
  nuevas obligan a rehacer la parte de Cᵉ, y a qué coste, antes de tocarlo.

**Hecho cuando:**
- las unidades cuya ventana no cambia dan las mismas notas con 1a que sin él;
- ninguna edición deja de cotejarse en ninguna unidad;
- toda lectura fiable que desaparezca se lista y se explica una a una.

**Resultado de 1a y 1b (2026-12-23).** Interruptor `BJT_WINDOW_REACHES_CLOSING`, encendido. La ventana
sigue hasta la página que trae el cierre: al menos un tercio de las secuencias de tres palabras de las
últimas 40 de la VRI, no leídas antes. El cotejo y `testimony.py` comparten la función.

Sobre toda la tabla avisan 48 unidades: las 29 ya contadas y 19 más, que son las últimas de su archivo.
Se amplían cinco; las otras 43 ganaban un 14 % como máximo y no cambian de ventana.

| Unidad | Página final de Cᵉ | Efecto en las notas de Cᵉ |
|---|---|---|
| DN 11 | 522 → 538 | 63 → 117 lecturas; 4 «in full» nuevos |
| DN 12 | 578 → 592 | 32 → 36 lecturas; de 2 a 4 «in full» |
| AN 4.100 | 190 → 194 | desaparecen 52 ausencias falsas |
| AN 5.10 | 10 → 14 | 6 lecturas de otros suttas se sustituyen por las suyas |
| AN 10.197 | 508 → 512 | 5 lecturas de otro sutta desaparecen |

- Al leer entero el despliegue, DN 11 y DN 12 suman fragmentos no dichos: 14 y 12, dos de unas 680
  palabras y dos de más de 1.200. Son materia de la fase 2.
- Criterios: en las 206 unidades medidas solo cambian DN 11, DN 12, AN 5.10 y AN 10.197 (AN 4.100 se midió
  aparte), y ninguna edición deja de cotejarse. Medición: `peyyala_ce_phase1ab_*`.
- De las lecturas fiables publicadas en las cinco unidades desaparecen cuatro, todas de AN 10.197 y todas
  falsas: daban a Cᵉ «dukkhavipāko» y «sukhavipāko», del sutta de la p. 506. Si alguna otra cambia de
  fiabilidad no se ha medido, porque el puntaje se calcula al componer.
- En las demás ediciones cambia el lema de algunas notas de esas unidades, porque se reparte junto al
  de Cᵉ.

**Tabla de unidades, corregida (autorizado el 2026-12-23).** La página inicial de Cᵉ era errónea en seis
filas, leídas una a una. Llevan ahora la marca `bjt:corregida`:

| Unidad | Decía | Dice |
|---|---|---|
| AN 4.100 | `an-4-2`, p. 174 | p. 190 |
| AN 5.10 | `an-5`, p. 2 | p. 14 |
| AN 10.195, 10.196 y 10.197 | `an-10-4`, p. 502 | p. 512 |
| AN 10.198 (en cuarentena) | `an-10-4`, p. 504 | p. 514 |

Con ello desaparecen las lecturas de otros suttas que Cᵉ tenía en AN 10.194 (4), 10.195 (3) y 10.196 (3),
y una ausencia falsa en cada una de las dos últimas. AN 4.96, 4.100, 5.9, 5.10 y 10.197 cambian de
ventana y no de número de lecturas. Ninguna edición deja de cotejarse.

**Segunda tanda, también corregida y autorizada.** Eran del mismo desfase de vagga:

| Unidad | Decía | Dice |
|---|---|---|
| AN 10.185 | p. 512 | p. 504 |
| AN 10.186 y 10.187 | p. 512 | p. 506 |
| AN 10.188 | p. 514 | p. 506 |
| AN 10.193 y 10.194 | p. 500 | p. 510 |

Cᵉ pierde así, en AN 10.185–188 y 10.193, las lecturas que eran de otros suttas («bhāvetabbo» por
«tapanīyo»).

**Filas comprobadas de AN 10.177–184.** Correctas: 177, 178 y 180. Erróneas, y corregidas después
con autorización:

| Unidad | Decía | Dice |
|---|---|---|
| AN 10.184 | p. 510 | p. 504 |
| AN 10.179 (en cuarentena) | p. 508 | p. 500 |
| AN 10.181 y 10.182 (en cuarentena) | p. 508 y p. 510 | p. 502 |
| AN 10.183 (en cuarentena) | p. 510 | p. 504 |

Solo AN 10.184 se coteja y publica: ya no toma sus lecturas de otro sutta. AN 10.189–192 también son correctas.

**Lista para D2.** `research/precision/peyyala_ce_declarations.tsv`, hecha con
`measure_peyyala_declarations.py`: una fila por forma, con sus veces, su primer lugar, el texto de
alrededor y la columna `abbreviates` vacía. Corrige a la auditoría, que contó 781: buscó «gaṇitabba», y
Cᵉ escribe «gaṇetabba».

| Entre paréntesis en Cᵉ | Formas | Casos | La VRI no trae esas palabras | La VRI también las trae |
|---|---|---|---|---|
| «vitthāretabba» | 321 | 816 | 556 casos | 260 casos |
| «gaṇetabba» | 75 | 333 | 134 casos | 199 casos |
| «peyyāla» | 7 | 7 | 4 casos | 3 casos |
| «saṅkhitta» | 33 | 652 | 17 casos | 635 casos |

La última columna dice que la VRI trae las mismas palabras en algún lugar, no que las traiga en ese
sitio. Donde las dos ediciones las imprimen, marcarlas solo en Cᵉ crearía una diferencia falsa. Sin
paréntesis hay 156 formas y 188 casos más, muchos en títulos; van al final de la lista.

**Mismo sitio (2026-12-23, medido aparte para «vitthāretabba» y «gaṇetabba»).** En Paṭṭh V.1 la VRI trae
su propia declaración en el mismo sitio en 280 de las 301 de Cᵉ, a menudo con otras palabras. En 22
unidades más, casi todas del Saṃyutta, en 19 de 72. Que la VRI no traiga esas palabras no basta, pues, para
marcar una forma solo en Cᵉ. Simulado en memoria: SN 22.81 y Vin VI.83 pierden una lectura falsa; en DN 4,
donde la VRI declara con otras palabras, la lectura «sāmaññaphale evaṃ» pasa a «abbr.» y se pierde. Una
sola unidad del Paṭṭhāna medida; el resto, no.

**D2, decidida (Jorge, 2026-12-23):** 1c se aplica solo donde la VRI no declara en el mismo sitio, sin
«saṅkhitta» y sin el Paṭṭhāna. Las siete formas de «peyyāla» sin «vitthār…» no se han decidido y quedan
como texto.

**Resultado de 1c (2026-12-24).** Interruptor `BJT_DECLARATIONS`, en `collate.texts`. No va en
`alignment/peyyala.py`, porque depende de lo que la VRI trae en cada sitio; por eso el índice de búsqueda
no se rehace. El sitio se reconoce por tres palabras seguidas comunes, a la misma distancia de las dos
declaraciones; en la duda, las palabras quedan como texto.

- En las 135 unidades con declaración (`peyyala_ce_declared.txt`), 101 tienen alguna marca nueva. Entre
  desaparecidas y nuevas: Cᵉ 19 y 31 afirmaciones, Eᵉ 1 y 1, Sᵉ y Kᵉ ninguna.
- Desaparecen las lecturas falsas de SN 22.81, SN 45.12, Vin VI.83 y otras; DN 4 no cambia.
- Ningún «abbr.» nuevo cae sobre palabras que antes constaban como iguales a la VRI.
- En las 206 unidades de la muestra solo cambia una nota: la de Vin VI.83.
- En SN 46.89-98 aparecen dos «om.» nuevos, correctos: Cᵉ no trae la segunda instrucción de la VRI,
  «(appamādavaggo bojjhaṅgasaṃyuttassa bojjhaṅgavasena vitthāretabbā)», tras los versos del índice.

**Riesgo de 1a:** más texto puede mover la alineación y meter texto vecino. Interruptor propio, y
medición separada de 1c.

## Fase 2. Reconocer el despliegue (S6, S7)

El código es común a todas las ediciones: Sᵉ, Kᵉ y Eᵉ también cambian y se miden igual. Eᵉ sigue fuera de
Yamaka, Paṭṭhāna y Cūḷaniddesa (`docs/rules.md`, §3).

| Paso | Cambio | Prueba |
|---|---|---|
| 2a (S7) | Localizar el paso que crea la falsa ausencia de MN 10. Después, antes de afirmar que falta una palabra junto a una marca, buscarla con otra grafía al comienzo del texto sobrante contiguo | MN 10, posición 712: Cᵉ lee «nahārusambandhaṃ» y despliega; no «absent» |
| 2b (S6) | Clase nueva, «despliega en parte»: el pasaje empieza en la marca de la VRI, y Cᵉ pone una marca propia dentro o al final | DN 3: el pasaje de 1.073 palabras deja de descartarse |
| 2c (S6) | Texto a 1–5 palabras de la marca: se lleva a la marca solo si las palabras intermedias son las mismas en las dos ediciones y el sitio es único | DN 5: el pasaje de 1.122 palabras. Con dos sitios posibles, sigue sin afirmarse |

El sitio ambiguo no se toca: sigue sin afirmarse nada.

**Causa de la falsa ausencia, localizada en 2a.** No es la que suponía el plan. Tras la marca de la VRI,
Cᵉ repite la frase entera («puna caparaṃ… aṭṭhikasaṅkhalikaṃ»), y el alineador empareja la de la VRI con
la segunda copia. La primera, con «samaṃsalohitaṃ nahārusambandhaṃ», quedaba 35 palabras antes como falsa
lectura de otras. **Es rara:** en las 206 unidades y las cinco ediciones, MN 10 (Cᵉ) y AN 3.34 (Eᵉ).

**Resultado de 2a (2026-12-23).** Interruptor `REPEATED_AFTER_MARK`, encendido. Hace tres cosas:

- alinea de nuevo la zona donde la frase se repite, si así encuentran pareja más palabras y todas las
  calladas hasta la marca;
- separa el pasaje de la palabra marcada cuando esta va en otra grafía. Si el pasaje no llega a «in
  full», la celda vuelve a como estaba;
- admite esa otra grafía al decir «in full».

Cambian 12 de las 206 unidades (medición `peyyala_ce_phase2a_*`):

- MN 10: Cᵉ deja de figurar como ausente en 711–712 y lee «nahārusambandhaṃ», también en 715 y 718.
  La lista de animales queda emparejada («sunakhehi», Cᵉ «supāṇehi»), con cinco ausencias nuevas de Cᵉ,
  que tiene una lista más corta.
- AN 3.34: desaparecen tres ausencias falsas de Eᵉ y una lectura falsa larga, que pasa a «abrevia».
- 12 «in full» nuevos: Sᵉ 6, Kᵉ 3, Eᵉ 2 y Cᵉ 1. No se han leído contra la página.

**Parte de la prueba que pasa a 2b.** En MN 10 no se dice que Cᵉ despliega. Los tres pasajes llevan
dentro «-pe-» (p. 140), así que son despliegues parciales y no «in full».

**Resultado de 2b y 2c (2026-12-23).** Interruptores `WRITTEN_IN_PART` y `MOVED_TO_MARK`, encendidos.
En las 206 unidades (medición `peyyala_ce_phase2bc_*`) cambian 58:

| Edición | «En parte», nuevos | «In full», nuevos | Pasajes de 8 palabras o más sin decir |
|---|---|---|---|
| Cᵉ | 90 | 4 | 80 → 45 |
| Sᵉ | 43 | 1 | 58 → 42 |
| Kᵉ | 41 | 0 | 50 → 37 |
| Eᵉ | 32 | 2 | 28 → 17 |

- MN 10: los tres pasajes se dicen «in full in part», de 32 palabras cada uno.
- 14 parciales de Cᵉ, uno por unidad y sacados al azar, se han leído en el texto con marcas: en los 14 está
  el pasaje, y detrás la marca propia. Los demás no se han leído.
- La mitad de los parciales son de una o dos palabras («viharatīti iriyati viharati…pe…»): la edición
  pone su marca algo después. Se dicen igual, porque empiezan en la marca misma.
- Desaparece una omisión falsa de Cᵉ en Nidd I 2 (imprime «ñātivyasanena dukkhena bhogavyasanena»).

**DN 3 (1.073 palabras) y DN 5 (1.122) siguen sin decirse, porque tienen dos sitios posibles.** 2c los lleva
a la marca, pero lo que la VRI trae antes de ella, «ñāṇadassanāya cittaṃ abhinīharati abhininnāmeti», está
dos veces en Cᵉ, a 96 palabras una de otra. En DN 3 siguen siendo dos con seis palabras de contexto. Es el
caso que la tabla manda no afirmar; la prueba de 2b en DN 3 queda sin cumplir por eso. DN 5 sí dice otro
pasaje, de 677 palabras (posición 3791).

**Hecho cuando:**
- los fragmentos no dichos de ocho palabras o más bajan de 51, y cada uno que quede tiene su motivo;
- en la verdad fabricada no aparece ningún sitio equivocado nuevo;
- los fragmentos de 1 a 3 palabras (181 de 303) no se convierten en «in full» solo por estar cerca.

## Fase 3. Decir la extensión (S8)

- **3a.** El registro de cada nota guarda el número de palabras del pasaje, sus páginas inicial y final
  y, si es parcial, cuántas marcas propias contiene.
- **3b.** El XML lo lleva como atributos: `full-words`, `full-from` y `full-to`. El texto visible sigue
  mostrando solo el comienzo, y añade el número de palabras.
- **3c.** Documentar los atributos en `docs/outputs.md` y en `outputs/tipitaka-collated/plantilla.xml`.

**Hecho cuando:** la nota de DN 5 (posición 3781) dice unas 1.150 palabras y sus páginas, y el estilo
nuevo no cambia.

**Resultado (2026-12-23): cumplido.** La nota se ha compuesto en memoria: «Cᵉ sammāsambuddho
vijjācaraṇasampanno sugato lokavidū in full (1150 words)», páginas `dn-1-3:282` a `dn-1-3:294`. El estilo
nuevo de esa nota y de las de DN 5 (3791) y MN 10 (712) sale igual con los atributos y sin ellos. Las lecturas de las 206
unidades son las mismas que antes de la fase.

- Las páginas van en la notación de `at`, no en la de los atributos `Ce=` o `Se=` de la nota.
- El número de marcas propias queda en el registro (`extension`), no en el XML.
- Una página cuya palabra no tiene origen conocido no se escribe.

## Fase 4. Verificación y puntaje (S4, S5)

Va después de la fase 2, porque debe medir el motor corregido.

1. **S4, tres caminos en la página de Cᵉ.** Se exigen los tres (Jorge, 2026-12-23; el plan pedía dos):
   - las palabras anteriores a la marca van seguidas del comienzo del pasaje;
   - por orden de palabras, la marca de la VRI cae donde Cᵉ sigue con texto;
   - tras el pasaje, Cᵉ reanuda con las palabras que la VRI pone detrás de su marca.
2. **Control obligatorio.** Se desplaza cada nota tres palabras y se vuelve a verificar. El intento
   anterior daba por buenas el 44 %; el listón es el de «inserts …pe…», 2,5 %.
3. **S5, casos fabricados nuevos:** pasajes de 4 a más de 1.000 palabras, con las longitudes de la
   muestra; una sola edición que despliega; y despliegues parciales. Unas unidades ajustan la tabla y
   otras la evalúan.
4. Rehacer solo las celdas de «in full», con el resultado de la comprobación separado: si la edición
   trae el texto de la base, no puede puntuar como si trajera el pasaje. El umbral sigue en 0,93.
5. La tabla nueva se escribe como propuesta. Ponerla en vigor es decisión de Jorge.

**Hecho cuando:** el control no pasa del 2,5 % y, fuera de muestra, al menos el 98 % de los «in full» que
cruzan el umbral son ciertos. **Si no se cumple,** la clase sigue sin ser fiable, se informa y el plan
continúa con la fase 5.

**Resultado de los puntos 1 y 2 (2026-12-23).** `verification/in_full.py`, sin conectar a nada: `verify`
sigue respondiendo NO a todo «in full». Se mide con `measure_in_full`; tablas `in_full_ce*.tsv`. Los tres
caminos se exigen en el mismo sitio de la página.

| Muestra | Notas que pasan, 2 de 3 | Movidas que pasan, 2 de 3 | Notas, los 3 | Movidas, los 3 |
|---|---|---|---|---|
| Primera (208 pasajes, 78 unidades) | 81,2 % | 18 de 416 = 4,3 % | 61,5 % | 0 de 416 |
| Nueva (152 pasajes, 82 unidades) | 87,5 % | 2 de 304 = 0,7 % | 72,4 % | 0 de 304 |
| Las dos | 83,9 % | 20 de 720 = 2,8 % | 66,1 % | 0 de 720 |

- El método se corrigió mirando la primera muestra: una errata del guion y dos defectos (sitio único y
  comparación por letras). La nueva se sorteó antes de mirarla (`peyyala_ce_control.txt`).
- Con dos de tres, el listón del 2,5 % se cumple en la muestra nueva y no en la primera ni en el
  conjunto. Las 20 están en 8 unidades de fórmulas muy repetidas; en 4, el cotejo da el mismo comienzo
  en el sitio movido.
- El control mide si la comprobación reconoce el sitio. No mide cuántos «in full» son ciertos: eso es
  el punto 3. Las notas que no pasan no se han leído contra la página.

**Resultado del punto 3 (2026-12-23).** Se exigen los tres caminos. Casos fabricados con
`measure_in_full_truth`: tablas `in_full_truth_{setting,judging}*`. No se han tocado `ground_truth.py`,
`fiabilidad.json` ni la fiabilidad de ninguna nota.

| «In full» de Cᵉ, fabricados | Para ajustar (48 unidades, 96 libros) | Para evaluar (34 unidades, 170 libros) |
|---|---|---|
| Ciertos, entre todos los que dice el motor | 194 de 204 = 95,1 % | 306 de 318 = 96,2 % |
| Ciertos, entre los que pasan los tres caminos | 152 de 154 = 98,7 % | 251 de 257 = **97,7 %** |
| — «entero» | 97 de 99 = 98,0 % | 178 de 184 = 96,7 % |
| — «en parte» | 55 de 55 | 73 de 73 |
| — ciertos y con la extensión exacta | 149 de 154 = 96,8 % | 241 de 257 = 93,8 % |
| Ciertos que los tres caminos no dejan pasar | 42 de 194 = 21,6 % | 55 de 306 = 18,0 % |
| Pasajes escritos que el motor dice bien | 194 de 273 = 71,1 % | 306 de 433 = 70,7 % |

- **El criterio del 98 % no se cumple** fuera de muestra: faltan tres décimas. La clase sigue sin ser fiable.
- Los seis falsos que pasan son todos «entero»: en tres, la edición solo escribe una parte; en tres, el
  pasaje empieza de otro modo.
- Entre los 144 «entero» reales que pasan los tres caminos no hay ninguno con marca propia dentro.
- «Cierto» no incluye la extensión. En los pasajes de más de 150 palabras, que son 6, es exacta en 4.
- Las proporciones de entero, parte y abreviado son un supuesto del guion, no una medida.

**Decisión (Jorge, 2026-12-24): la fiabilidad se decide por clases, «en parte» y «entero» aparte.** Sin
aplicar todavía. El 98 % no se ha rebajado; se pide a cada clase.

| Pasan los tres caminos y son ciertos | Unidades nuevas | Segundo conjunto |
|---|---|---|
| «En parte» | 95 de 95 | 75 de 75 |
| «Entero» | 179 de 185 = 96,8 % | 178 de 182 = 97,8 % |

- «En parte» cumple y puede darse por fiable donde pasen los tres caminos. «Entero» sigue sin ser fiable.
- **Solo está medido en Cᵉ:** los tres caminos leen su página y los casos fabricados son suyos. En Eᵉ, Sᵉ, Kᵉ
  y Mᵉ no hay medida, y nada cambia en ellas.
- De los «en parte» reales de Cᵉ de las dos muestras pasan 94 de 126 (75 %).
- **Conectado (2026-12-24, `verify.IN_PART`), sin regenerar.** De los 689 «en parte» de Cᵉ de la segunda
  regeneración pasan 528 (76,6 %); de las 1.378 notas movidas, ninguna. Otros 23 acompañan a una palabra
  que es lectura aparte: siguen sin ser fiables, porque la verificación no los recibe.
- La casilla propia queda propuesta en `research/precision/fiabilidad_en_parte_propuesta.json` y no hace falta
  para aplicar la regla: el puntaje vigente de los 689 ya supera 0,93.

**Corrección «con marca propia no es entero» (Jorge, 2026-12-24).** Interruptor `MARKED_IS_NOT_WHOLE`,
encendido. Medida en 80 unidades nuevas (`in_full_truth_fresh.txt`, 240 libros), sorteadas antes de medir y
fuera de la muestra reservada.

| Pasan los tres caminos y son ciertos | Sin la corrección | Con ella |
|---|---|---|
| Unidades nuevas | 274 de 280 = 97,9 % | 274 de 280 = **97,9 %** |
| Unidades de donde salió la idea | 251 de 257 = 97,7 % | 253 de 257 = 98,4 % |

- **El criterio del 98 % sigue sin cumplirse** en unidades no miradas; harían falta 275 de 280. Los puntos 4
  y 5 no se hacen, y «in full» sigue sin ser fiable.
- En las nuevas no aparece ningún caso como los que corrige. Los seis falsos son «entero»: en tres la
  edición solo escribe una parte (MN 16, MN 130, AN 10.114) y en tres el pasaje empieza de otro modo
  (Ps 2.1, AN 2.11-20, AN 6.14).
- «En parte»: 95 de 95 ciertos aquí y 75 de 75 en el otro conjunto de evaluación.
- En las 206 unidades reales cambia una nota: DN 12, posición 1460, Eᵉ pasa de «entero» a «en parte».

**«En parte» en Sᵉ, Kᵉ y Eᵉ (2026-12-25).** Medido con el mismo banco (`measure_in_full_truth --edition`),
548 libros por edición; tabla en `in_full_truth_other_editions.json`.

| Pasan los tres caminos y son ciertos | Sᵉ | Kᵉ | Eᵉ |
|---|---|---|---|
| «En parte» | 245 de 246 = 99,6 % | 228 de 228 | 244 de 245 = 99,6 % |
| «Entero» | 441 de 449 = 98,2 % | 448 de 461 = 97,2 % | 436 de 444 = 98,2 % |

- En páginas reales, de 456 notas movidas tres palabras no pasa ninguna.
- «En parte» se conecta en las tres (`verify.IN_PART`). «Entero» sigue sin ser fiable en ninguna: la decisión
  del 24 de diciembre no cambia. Mᵉ no está medida.
- Las longitudes de los pasajes fabricados son las de Cᵉ; las de las otras tres no se han medido.

## Fase 5. Cotejar el contenido desplegado (S9)

1. **Entre ediciones.** Donde dos o más escriben entero el mismo pasaje, se cotejan entre sí. En la
   muestra, Cᵉ coincide así con Eᵉ en 32 de sus 105 casos, con Kᵉ en 26 y con Sᵉ en 25.
2. **Contra la VRI.** Donde Cᵉ despliega sola, se busca el pasaje completo de la VRI en otro lugar, con
   `alignment/expansion.py`. Ese texto va siempre marcado como prestado, con su cita. Si no se encuentra
   un único pasaje, no se coteja.
3. Resultado: un informe con unidad, marca, pasaje, edición, lectura y página. Fuera del XML (D4).

**Hecho cuando:** cada fila lleva la página de las dos partes, y una muestra de 40, sin veredicto, queda
lista para que Jorge la juzgue.

**Resultado (2026-12-24).** `measure_in_full_content`; tablas `in_full_content_{units,control}*`. En 446
unidades, 235 filas, todas con las dos páginas (41 con más de una posible).

| | Entre ediciones | Cᵉ sola, con la VRI de otro lugar |
|---|---|---|
| Pasajes | 492 | 208 |
| Comparados | 457 | 54 |
| Iguales de principio a fin | 340 | 25 |
| Lecturas distintas | 160 | 13 |
| Palabras que faltan a una | 27 | 0 |
| Faltan, pero la edición escribe solo una parte | 15 | 13 |
| Faltan en el borde del pasaje | 0 | 7 |

- **Con la VRI se compara uno de cada cuatro.** De los otros 154, la VRI no escribe el pasaje entero en 89,
  lo escribe con más de un texto en 33, el hallado es otro pasaje en 27 y hay demasiados lugares en 5.
- El texto de la VRI puede ser el de otro miembro de una lista: AN 8.29, Cᵉ «tatiyo», la VRI «paṭhamo».
- Las diferencias de grafía («viriya», «vīriya») salen como filas.
- **Muestra para juzgar:** `in_full_content_sample.tsv`, 40 filas, 13 con la VRI (no hay más) y 27 entre
  ediciones; la columna `judgement` está vacía.

## Fase 6. Regeneración única (requiere D5)

1. Medir la muestra reservada en la fase 0 con el motor final.
2. Compilar con `python3 -m foureditions.cli.build_cython` y comprobar los sellos. No se regenera en
   Python puro.
3. Componer en memoria las unidades mayores: todo Paṭṭhāna y Yamaka. Seguir solo con cero errores.
4. Batería completa de pruebas, en partes paralelas.
5. `regenerate --all --output build/regeneracion-peyyalas`. La última duró 56 minutos.
6. Comparar por edición con el XML vigente: «in full» fiables (hoy 0) y no fiables (6.412; de Cᵉ,
   2.033), lecturas y ausencias perdidas o nuevas, y DN 11 y DN 12 enteros.

**Hecho cuando:** 61 archivos, cero errores, texto base idéntico y diferencias explicadas por fase. Para
ello, cada interruptor se mide por separado antes de regenerar. Sustituir `build/collated` es una
decisión aparte.

**Punto 1, muestra reservada (2026-12-24).** 60 unidades, cero errores, con todos los cambios apagados y
encendidos (`peyyala_ce_reserved_before*` y `peyyala_ce_reserved_final*`).

| Trozos junto a una marca que ninguna nota dice | Antes | Ahora | Palabras antes | Palabras ahora |
|---|---|---|---|---|
| Cᵉ | 67 | 47 | 687 | 599 |
| Eᵉ | 42 | 28 | 1.337 | 1.291 |
| Sᵉ | 56 | 29 | 317 | 133 |
| Kᵉ | 50 | 26 | 290 | 125 |

Notas nuevas: 11 «in full» y 80 «in full in part». Cuatro «abbr.» de Eᵉ en Vin I.33 no se pierden: salen
partidos en dos notas, porque otra edición tiene ahora nota en medio.

**Puntos 2 a 6 (2026-12-24).** Módulos compilados; 80 unidades mayores sin errores; batería completa, 1.010
pruebas pasadas y ningún fallo. Regeneración en `build/regeneracion-peyyalas`: 61 archivos en 56 minutos,
cero errores, texto base idéntico. `build/collated` no se ha tocado.

El XML vigente es del 23 a las 16:28 y **no lleva los commits b4a85067, a3631a22 y 0c442482** (este, todo el
Vinaya). La comparación mezcla esos commits con este plan.

| Afirmaciones, todas las ediciones | Vigente | Nuevo | Diferencia |
|---|---|---|---|
| «In full», no fiables | 6.113 | 6.544 | +431 |
| «In full in part», no fiables | 0 | 2.085 | +2.085 |
| Lecturas fiables | 376.075 | 376.081 | +6 |
| Lecturas no fiables | 60.200 | 58.648 | −1.552 |
| Ausencias fiables | 35.825 | 35.986 | +161 |
| Ausencias no fiables | 50.140 | 50.401 | +261 |

De 6.805 unidades cambian 905. Origen de las 8.118 afirmaciones perdidas o nuevas, según el cotejo de esas
unidades con los cambios apagados y sumados uno a uno:

| Origen | Afirmaciones |
|---|---|
| 2b y 2c, escrito en parte y nota llevada a la marca | 2.343 |
| 2a, texto propio de la edición junto a la marca | 375 |
| Paṭṭhāna y Yamaka, sin separar por fase | 352 |
| Tablas de Cᵉ corregidas | 173 |
| 1a, ventana de Cᵉ (DN 11 y DN 12) | 134 |
| 1c, declaraciones de Cᵉ | 43 |
| Fase 4, con marca propia no es «entero» | 36 |
| Commits anteriores sin regenerar | 3.600 |
| Sin atribuir: 854 del Vinaya y 208 de otras | 1.062 |

- **DN 11 y DN 12 salen corregidos:** Cᵉ pierde 23 y 3 lecturas no fiables y gana sus variantes propias.
- **Efecto adverso: 80 lecturas fiables, en 38 unidades, pasan a ser el comienzo de un «in full» no fiable**
  (59 fuera del Vinaya). En las que la primera palabra es la variante del lema, esa variante deja de ser
  fiable: AN 7.49 patilīyati, Eᵉ Sᵉ Kᵉ «paṭilīyati»; AN 5.2 hirībalena, Cᵉ Eᵉ «hiribalena».
- No comprobado: las ausencias que ganan o pierden fiabilidad, una por una.

**Arreglo del efecto adverso (Jorge, 2026-12-24).** Interruptor `HEAD_WORD_APART`, encendido. Si la palabra
marcada va en otra forma, es una lectura corriente y el pasaje se dice aparte, tras «‖». Medido en memoria,
**sin regenerar**: el XML de `build/regeneracion-peyyalas` no lo lleva.

- 38 unidades afectadas, compuestas con el arreglo y sin él: 70 de las 80 lecturas vuelven a pasar el umbral.
  Las otras 10 quedan en 0,77 con la regla de siempre; no se fuerzan. Falta la verificación final, que solo
  corre al regenerar.
- En esas unidades se dicen los mismos 853 «in full», y las otras 38.191 afirmaciones no cambian.
- Muestra de 206 unidades (`peyyala_ce_head_word_apart*`): 23 lecturas nuevas y ninguna afirmación perdida.
- Verdad fabricada, unidades nuevas: tabla idéntica a la anterior.
- El PDF muestra solo la palabra: el «in full» de estos casos se añade al escribir el XML.

**Segunda regeneración, con el arreglo (2026-12-24, `build/regeneracion-peyyalas-2`).** 61 archivos, cero
errores, texto base idéntico. **El arreglo no consigue su fin: de las 80 lecturas, 5 quedan fiables**, 69 están
en la nota sin serlo y 6 no tienen palabra aparte. El 70 de antes era la cuenta anterior a la verificación final.

- Palabras separadas de su pasaje: 207 en las fichas. 18 fiables; 170 las rechaza la verificación (en 124 solo
  la reconstruye el camino del orden, en 33 ninguno, en 13 otro solo); 19 no llegan al umbral.
- Causa: los otros caminos buscan, detrás de la palabra, lo que la VRI pone tras su marca, y la edición sigue
  ahí con el pasaje. **Arreglado (`verify.PASSAGE_CONTEXT`), sin regenerar:** el camino de las letras vale
  también con el comienzo del pasaje detrás, si el del orden sitúa la palabra.

| Las 207 palabras (`measure_passages_verified`) | Antes | Con el pasaje de contexto |
|---|---|---|
| Pasan la verificación | 18 | 140 |
| Movidas tres palabras que pasan | 10 de 414 | 10 de 414 |
| En otra repetición, donde la edición lee como la VRI | 4 de 49 | 5 de 49 |

  Sin exigir el orden pasaban 184, pero también 15 de 413 movidas (3,6 %, sobre el listón). De las 80 lecturas,
  50 pasan ya la verificación y el umbral, 20 no pasan la verificación y 10 no llegan al umbral.
- Recorrido completo en carpeta temporal, 12 unidades: 14 «en parte» de Cᵉ y 29 palabras pasan a fiables; ninguna
  lectura fiable se pierde, salvo «tayo» de AN 10.27, por la actualización de Cᵉ. Las 14 salen en el estilo nuevo.
- Frente a la primera regeneración: 18 lecturas fiables más y ninguna afirmación fiable perdida.

**Tercera regeneración, con las dos reglas y la Cᵉ del 16 de diciembre (2026-12-24, `build/regeneracion-peyyalas-3`).**
Batería: 1.018 pruebas, ningún fallo. Prueba previa: 80 unidades, ningún error. 61 archivos, cero errores,
texto base idéntico, los publicados sin cambios.

- «En parte» de Cᵉ: 535 fiables y 177 no. Ningún otro «in full» es fiable.
- Palabras aparte de su pasaje: 143 fiables de 210. De las 80 lecturas, 53 fiables y 27 no.
- Frente a la segunda, la única lectura fiable que desaparece es «tayo» (AN 10.27), por la Cᵉ nueva.
- **Defecto, 7 notas:** AN 4.273, SN 51.13, SN 56.11, Thī-ap 3, Vin I.15, Vin II.22 y Vin VI.53. La nota se parte en
  «inserts …pe…» y la del lema, y la primera mitad repite el pasaje de Cᵉ como lectura fiable sin `full`
  (`collated.entry_note`, el bucle de las lecturas que el texto no muestra). La otra mitad está bien. Arreglado en la cuarta.

**Cuarta regeneración, con ese arreglo (2026-12-24, `build/regeneracion-peyyalas-4`).** Batería: 1.019 pruebas,
ningún fallo. Prueba previa: 80 unidades, ningún error. 61 archivos, cero errores, texto base idéntico, los
publicados sin cambios. Frente a la tercera cambian esas 7 notas, en 5 archivos, y nada más; el estilo nuevo es
idéntico byte a byte. Ningún pasaje queda citado sin su marca. **Publicada en `build/collated` (Jorge, 2026-12-24)**;
los anteriores, en `build/anterior-2026-12-24`.
Cobertura, con la muestra del 23 de diciembre: estilo nuevo 85,1 → 85,4 %; notas publicadas 90,4 → 90,7 %. La
diferencia incluye los tres commits anteriores a este plan.

**Cᵉ, actualizada a tipitaka.lk `0e53332d` (16 de diciembre; antes `ff1c05c4`, del 8).** Cambia una palabra:
AN 10.27, p. 94, «tayo» → «tīṇi veyyākaraṇānīti»; desaparece una variante de Cᵉ. Es posterior a las dos
regeneraciones, que no la llevan.

## Correspondencia

| Sugerencia | Fase |
|---|---|
| S1 ventana de Cᵉ | 1a |
| S2 aviso de corte | 1b |
| S3 declaraciones con palabras | 1c |
| S4 verificación de «in full» | 4 |
| S5 recalibrar | 4 |
| S6 despliegue parcial | 2b, 2c |
| S7 falsa ausencia junto a la marca | 2a |
| S8 extensión del pasaje | 3 |
| S9 contenido del pasaje | 5 |
| S10 contadores por edición | 0 |

## Reglas de ejecución

- Antes de cada fase, comprobar que la rama activa es `auditoria`.
- Cada cambio del motor lleva su interruptor, su prueba y su medición aparte.
- Un commit por fase, solo con autorización. Sin `push` ni fusión.
- Las fuentes y `corpus.db` no se escriben.
- Ninguna nota filológica la redacta el sistema, y ninguna lectura pali la juzga un subagente.
- Si una fase no cumple su criterio, se detiene y se informa antes de seguir. La única excepción es la
  fase 4, que prevé su propio resultado negativo.
