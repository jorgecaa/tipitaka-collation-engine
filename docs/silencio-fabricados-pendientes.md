# Banco fabricado: errores del clasificador revisados a mano, pendientes

Fecha: 2026-12-08. Módulo: `src/foureditions/verification/silence.py`.

## 1. Resumen

- En el banco fabricado (`measure_truth`: 12 unidades × 2 semillas) hay **48 omisiones verdaderas mal clasificadas** que se revisaron una por una:
  - **24 salen como `HAS`** («la trae»): sección 3.
  - **11 salen como `OTHER`** («otra lectura»): sección 4.
  - **13 salen como `NOT_FOUND`** («no se encontró»): sección 5.
- En las 48 el testigo fabricado omite de verdad el lema; **ninguna es un defecto de la fabricación**.
- **Causa principal (40 de 48):** el pasaje del lema se repite en la página, o tiene un paralelo. En el sitio, el lema falta. El clasificador sitúa el sitio en otra repetición o en el paralelo, o no consigue situarlo:
  - si allí está el lema, da «la trae»;
  - si hay otras palabras, da «otra lectura»;
  - si no encuentra anclas, o las repeticiones discrepan, da «no se encontró».
- **Causa secundaria (7 de 48):** en el propio sitio, una alteración de la frontera del hueco rompe el ancla. Puede ser un sandhi que une las dos vecinas, una palabra partida o una palabra del sutta vecino.
- **El caso restante (1 de 48):** una regla que se abstiene a propósito cuando junto al tramo que falta hay otra copia del lema (caso 48).
- Aparte, en los controles (sitios donde el testigo trae el texto) hay **2 omisiones falsas**: el clasificador dice «omite» y no falta nada. Están en la sección 6. Su causa es distinta: las dos palabras que siguen al lema repiten las dos con que empieza.
- **Se dejan así.** No pueden ir a la lista revisada a mano (`data/support/silencio-revisado.json`): la lista es para notas reales del SN, y estos testigos son fabricados. Resolverlas pide reglas, que quedan para más adelante.

## 2. Cómo falla

El clasificador elige la repetición por la *pista* (`hint_of`), es decir, por la alineación del contexto de la VRI con la página. Las repeticiones solo se aceptan si su ancla izquierda queda a 12 palabras de esa pista o menos (`ANCHOR_NEAR`). En la repetición del sitio el lema falta, y a menudo hay además otra alteración fabricada al lado. Por eso una copia completa del pasaje se parece más al contexto de la VRI, y la pista cae en ella.

Hay dos grupos:

| Grupo | Casos | Qué ocurre |
|---|---|---|
| A | 15 | El recorte de página que hace el banco (`measure_truth.page`, con la alineación del libro entero) ya está centrado en otra repetición, que tiene el lema, a unas 30–250 palabras del hueco. La pista cae allí también. |
| B | 9 | El recorte está centrado en el hueco, pero la pista se desplaza 81–183 palabras hasta otra repetición. |

En 13 de los 24 casos hay otra alteración fabricada a 3 palabras o menos del lema: grafía, palabra partida, sandhi, transposición, abreviación u otra omisión.

## 3. Los 24 casos que salen como «la trae»

Identificación: unidad, semilla de `ground_truth.fabricate`, testigo y posición `a` del lema en las palabras de la base fabricada.

| # | Unidad | Semilla | Testigo | a | Lema | Grupo | Copia que lee el clasificador | Otras alteraciones cerca |
|---|---|---|---|---|---|---|---|---|
| 1 | DN 9 | 1 | Eᵉ | 970 | ca | B | 87 palabras antes | grafía «añña» justo antes |
| 2 | DN 9 | 1 | Kᵉ | 1584 | bhagavā | A | ~194 después | grafía «ābbhanumodati» (−2); abreviación (+4) |
| 3 | DN 9 | 1 | Sᵉ | 1598 | sassato lokoti vā asassato | B | 171 después | «ek aṃsikaṃ», «dhāmmaṃ» (−4, −3) |
| 4 | DN 9 | 1 | Sᵉ | 1609 | vā taṃ | B | 177 después | — |
| 5 | DN 9 | 1 | Cᵉ | 1609 | vā taṃ | B | 183 después | «jī vaṃ» justo después |
| 6 | DN 9 | 1 | Eᵉ | 1637 | paraṃ maraṇāti vā | A | ~232 después | — |
| 7 | DN 9 | 1 | Kᵉ | 2349 | puṭṭho noti vadeyya tamenaṃ | A | ~247 después (otro símil) | otra omisión (+5) |
| 8 | DN 9 | 1 | Kᵉ | 2354 | vadeyyuṃ ambho | A | ~251 después (otro símil) | otra omisión (−5…−1) |
| 9 | DN 9 | 1 | Kᵉ | 2863 | poṭṭhapāda | A | ~190 después | — |
| 10 | DN 9 | 2 | Eᵉ | 813 | bhikkhu idha sakasaññī hoti | B | 89 después | — |
| 11 | DN 9 | 2 | Eᵉ | 2876 | na | B | 81 después | — |
| 12 | DN 9 | 2 | Sᵉ | 3026 | te poṭṭhapāda evamassa saṅkilesikā | B | 87 antes | «vo dāniyā» (+2 tras el lema) |
| 13 | MN 10 | 1 | Cᵉ | 1545 | dhammesu | B | 112 antes | grafía «samudayavayadhammānupassi» (+1) |
| 14 | MN 10 | 2 | Sᵉ | 246 | vā panassa sati paccupaṭṭhitā | A | ~85 después | «ho ti» justo después |
| 15 | MN 10 | 2 | Eᵉ | 246 | vā panassa sati paccupaṭṭhitā | A | ~132 después | «ho ti» justo después |
| 16 | MN 10 | 2 | Eᵉ | 1425 | vā panassa sati paccupaṭṭhitā | B | 111 después | — |
| 17 | MN 82 | 1 | Cᵉ | 557 | bhuñja | A | ~140 después | grafía «cā» (+2); sandhi (−5) |
| 18 | MN 82 | 1 | Cᵉ | 588 | jīvantaṃ anujānissāma agārasmā anagāriyaṃ | A | ~142 después | — |
| 19 | SN 56.11 | 1 | Kᵉ | 463 | anuttaraṃ | A | ~30 después | — |
| 20 | MN 82 | 2 | Eᵉ | 372 | dukkhassa jānāsi maraṇenapi | A | ~120 después | — |
| 21 | MN 82 | 2 | Sᵉ | 735 | uṭṭhehi | A | ~89 después | «pa bbajjāya» justo antes; grafía «bhūñja» (+2) |
| 22 | AN 3.65 | 1 | Eᵉ | 347 | so | A | ~164 después | — |
| 23 | AN 3.65 | 1 | Sᵉ | 373 | pātukarissati tuṇhībhūto maṅkubhūto | A | ~55 después | — |
| 24 | AN 3.65 | 1 | Eᵉ | 373 | pātukarissati tuṇhībhūto maṅkubhūto | A | ~165 después | transposiciones (−1, +4) |

Las distancias del grupo A, marcadas con «~», se midieron hasta una estimación del hueco que no corrige las abreviaciones fabricadas anteriores. Pueden desviarse unas decenas de palabras.

## 4. Los 11 casos que salen como «otra lectura»

Revisados el 2026-12-08, en la medición completa de ese día. Hay tres causas.

### 4.1. Lee otro sitio de un pasaje repetido o paralelo (8)

Es la misma familia que los 24 de la sección 3. La diferencia es que el lugar que lee tiene otras palabras, así que las da como lectura.

| # | Unidad | Semilla | Testigo | a | Lema | Lo que lee | Dónde |
|---|---|---|---|---|---|---|---|
| 25 | DN 9 | 1 | Kᵉ | 1598 | sassato lokoti vā asassato | «sassato» | la segunda narración (la que repite Poṭṭhapāda), a ~190 palabras |
| 26 | DN 9 | 2 | Eᵉ | 1821 | vāti evaṃ vuttāhaṃ | «vāti evaṃ vutte potṭhapādo paribbājako» | la narración paralela, a ~187 palabras |
| 27 | DN 9 | 2 | Eᵉ | 2230 | ekantasukhassa lokassa | «jānātha» | la frase paralela «jānātha ayaṃ maggo … ekantasukhassa lokassa», unas 30 palabras antes; el clasificador no obtuvo pista |
| 28 | DN 9 | 2 | Sᵉ | 2558 | karosi jānāsi taṃ pāsādaṃ | palabras del símil de la janapadakalyāṇī | el símil paralelo, a ~242 palabras; además, «da kkhiṇāya» partida (+7) |
| 29 | DN 9 | 2 | Kᵉ | 2929 | vepullattañca diṭṭheva dhamme | «vepullattañca» | otra copia de la fórmula, que el testigo fabricado abrevia allí con «…pe…»; además, grafías «bodāniyā», «dhamma» (−4, −3) |
| 30 | MN 10 | 1 | Cᵉ | 1795 | yañca tadubhayaṃ paṭicca uppajjati | «an» | el final del párrafo paralelo siguiente, a ~89 palabras |
| 31 | MN 26 | 2 | Kᵉ | 2110 | kho udako | «bahukārā kho me pañcavaggiyā bhikkhū …» | el paralelo de los cinco monjes, a ~88 palabras |
| 32 | MN 10 | 2 | Sᵉ | 283 | ṭhitomhīti pajānāti | «abhikkante paṭikkante sampajānakārī» | la sección siguiente (sampajāna), a ~88 palabras |

### 4.2. Una palabra partida rompe el ancla derecha (1)

| # | Unidad | Semilla | Testigo | a | Lema | Página | Qué pasa |
|---|---|---|---|---|---|---|---|
| 33 | MN 10 | 2 | Cᵉ | 3283 | ñāṇaṃ dukkhasamudaye | «dukkhe ñā ṇaṃ dukkhanirodhe» | El testigo omite dos palabras y además parte el «ñāṇaṃ» que queda. El ancla derecha («ñāṇaṃ dukkhanirodhe») no coincide, y el clasificador toma «ñā ṇaṃ» como lectura del sitio. Lo correcto: «omite». |

### 4.3. Texto del sutta vecino junto al hueco (2)

| # | Unidad | Semilla | Testigo | a | Lema | Página |
|---|---|---|---|---|---|---|
| 34 | MN 10 | 1 | Cᵉ | 1 | me sutaṃ | «…Mahāsatipaṭṭhānasuttaṃ evaṃ evaṃ ekaṃ samayaṃ» |
| 35 | MN 26 | 1 | Eᵉ | 1 | me sutaṃ | «…Pāsarāsisuttaṃ evaṃ evaṃ ekaṃ samayaṃ» |

- La fabricación omite «me sutaṃ» al comienzo de la unidad.
- Además, la alteración `sobrante_pegado` imita que el recorte de la página arrastra el final del sutta vecino, y que ese texto acaba en la palabra con la que empieza la unidad («evaṃ»). Viene del caso real de MN 147.
- El clasificador lee ese «evaṃ» como lectura del sitio y da «otra lectura».
- Ese «evaṃ» es texto del sutta vecino; el aparato no debe registrarlo («NOTHING» en `ground_truth`). La etiqueta del banco es la correcta: el testigo omite «me sutaṃ». **Es error del clasificador.**

## 5. Los 13 casos que salen como «no se encontró»

Revisados el 2026-12-08. Para separar las causas, cada caso se volvió a correr en dos condiciones:
- con la pista del clasificador puesta en el hueco verdadero;
- con la página recortada a 60 palabras alrededor del hueco.

### 5.1. Busca en otro lugar (8)

Con la pista puesta en el hueco, los 8 dan «omite»: el error está en dónde busca, no en cómo lee el sitio.

| # | Unidad | Semilla | Testigo | a | Lema | Qué ocurre |
|---|---|---|---|---|---|---|
| 36 | DN 9 | 1 | Eᵉ | 2354 | vadeyyuṃ ambho | No obtiene pista. Las repeticiones del pasaje discrepan (unas «la trae», otra «omite») y no puede elegir. |
| 37 | DN 9 | 2 | Eᵉ | 2195 | tumhe | No obtiene pista. La fórmula «api pana tumhe āyasmanto» se repite unas diez veces. |
| 38 | DN 11 | 2 | Cᵉ | 1299 | abhibhū anabhibhūto aññadatthudaso | La pista se va a la repetición del pasaje, a 42 palabras. |
| 39 | DN 9 | 1 | Sᵉ | 3337 | pāsādaṃ puratthimāya | La pista se va a 161 palabras. |
| 40 | DN 9 | 2 | Sᵉ | 2546 | pāsādassa ārohaṇāya | La pista se va a 249 palabras antes. Hay grafías alteradas cerca («pūriso» −4, «evāṃ» +3). |
| 41 | DN 9 | 2 | Eᵉ | 2546 | pāsādassa ārohaṇāya | El recorte de página del banco está centrado a ~222 palabras del hueco. |
| 42 | DN 9 | 2 | Eᵉ | 2558 | karosi jānāsi taṃ pāsādaṃ | El recorte está centrado a ~224 palabras del hueco. |
| 43 | MN 82 | 2 | Eᵉ | 515 | kho raṭṭhapālassa | El recorte está centrado a ~94 palabras, en otra frase «atha kho raṭṭhapālassa …». |

### 5.2. En el propio sitio no puede leer (5)

Aun con la pista y la página puestas en el hueco, no da «omite».

| # | Unidad | Semilla | Testigo | a | Lema | Página en el hueco | Qué ocurre |
|---|---|---|---|---|---|---|---|
| 44 | DN 9 | 2 | Sᵉ | 3760 | tvaṃ citta kinti byākareyyāsīti | «anāgatoti evampuṭṭho ▮ sace pana» | El sandhi une «evaṃ puṭṭho», que es el ancla izquierda. |
| 45 | SN 22.59 | 1 | Kᵉ | 247 | aniccaṃ bhante yaṃ panāniccaṃ | «niccaṃ vā aniccamvāti ▮ dukkhaṃ vā» | El sandhi une «aniccaṃ vāti». Además, el recorte de página está centrado 32 palabras después del hueco. |
| 46 | SN 22.59 | 1 | Cᵉ | 247 | aniccaṃ bhante yaṃ panāniccaṃ | «ni ccaṃ vā aniccamvāti ▮ dukkhaṃ vā» | El sandhi une «aniccaṃ vāti». Con la pista en el hueco da «otra lectura». |
| 47 | MN 26 | 1 | Eᵉ | 2615 | upasampajja | «tathāgato bāhulliko ▮ vi harissathāti» | «viharissathāti» está partida y rompe el ancla derecha. |
| 48 | DN 11 | 2 | Cᵉ | 445 | ādisantaṃ | «parasattānaṃ ▮ vitakkitampi ādisantaṃ» | Falta un tramo de cinco palabras («parapuggalānaṃ cittampi ādisantaṃ cetasikampi ādisantaṃ»), y la página sigue con otro «ādisantaṃ». La regla «falta un tramo con otra copia del lema al lado» se abstiene a propósito. Aquí sí se podía decidir: el «ādisantaṃ» que queda va con «vitakkitampi». |

## 6. Los 2 controles que salen como «omite»

Revisados el 2026-12-08. En estos sitios el testigo fabricado trae el lema sin alteraciones, pero el clasificador dice «omite». Para la ficha es el error más grave: ese veredicto se imprimiría como «omite, comprobado en la página».

| # | Unidad | Semilla | Testigo | a | Lema | Sigue en la VRI | Página en el sitio |
|---|---|---|---|---|---|---|---|
| 49 | DN 11 | 2 | Cᵉ | 1490 | vā bāhaṃ pasāreyya pasāritaṃ | vā bāhaṃ samiñjeyya | «samiñjitaṃ vā bāhaṃ pasāreyya pasāritaṃ vā bā haṃ samiñjeyya» |
| 50 | MN 10 | 2 | Kᵉ | 234 | kāyasmiṃ viharati vayadhammānupassī vā | kāyasmiṃ viharati samudayavayadhammānupassī vā | igual a la VRI |

**Causa.** Las dos palabras que siguen al lema son las mismas con que el lema empieza. El clasificador encuentra el ancla derecha (`K = 2` palabras) en el comienzo del propio lema, justo detrás del ancla izquierda. Entre las anclas no queda nada, y concluye «omite».
- **Caso 49:** el ancla derecha verdadera está rota por una palabra partida fabricada («bā haṃ»). Solo queda el candidato vacío, y todas las repeticiones «coinciden» en «omite».
- **Caso 50:** hay dos candidatos con la misma ancla izquierda, el vacío y el completo. El desempate por cercanía a la pista (`abs(c[1] - hint)`) mide solo el ancla izquierda, así que no los distingue y toma el primero, que es el vacío.

**Comprobación.** Con la pista puesta en el sitio, los dos siguen dando «omite». Con las dos primeras palabras de la continuación cambiadas por otras ajenas, ninguno da «omite». El efecto viene, por tanto, del ancla derecha.

**Riesgo en notas reales.** El patrón existe en fórmulas encadenadas («… vā kāyasmiṃ viharati … vā kāyasmiṃ viharati …»). En el banco real no ha producido ningún «omite» falso (190 de 190 correctos), pero no se ha contado cuántas notas reales lo tienen.

**Regla posible, sin probar.** Descartar el candidato vacío cuando su ancla derecha es el comienzo del propio lema (las dos primeras palabras de la continuación iguales a las dos primeras del lema). Su aceptación es la misma de siempre.

## 7. Lo que ya se probó

- **Recuento de copias** (plan 2a, interruptor `COPY_COUNT`, medido el 2026-12-08). La regla era: si entre las dos palabras que el motor alinea a cada lado la página tiene una copia del lema menos que la VRI, y no hay marca de abreviación, el testigo omite. **Resultado:** no resolvió ninguno de 15 casos de este tipo y añadió 78 omisiones falsas en los controles. Está apagada.
- **Ampliar los límites** (2b) y **pista en el centro del lema** (2g): no superaron la aceptación. Están apagadas.

## 8. Cómo reproducirlos

El banco fabricado está en `measure_truth` y `ground_truth`. Para un caso:

```python
from foureditions.alignment import collate as co
from foureditions.verification import ground_truth as gt, silence as si
from foureditions.research.precision import measure_truth as mt
U = co._units(); k = co.locate(U, 'DN 9')
base = co._for_collation(co.aparato(U, k)[0] or '')
lb = gt.fabricate('DN 9', base, seed=1, vecinos=gt._neighboring(U, k), norm=True)
bw, tw = lb.base.split(), lb.witnesses['Ke'].split()
a, n = 1584, 1
T = mt.page(bw, tw, a, a + n)[3]; page = ' '.join(T)
sl, ia = bw[max(0, a - 120):a + n + 120], min(a, 120)
print(si.classify(bw[max(0, a - 40):a], bw[a:a + n], bw[a + n:a + n + 40], page, 'Ke',
                  si.hint_of(sl, ia, ia + n, page), si.bounds_of(sl, ia, ia + n, page)))
```

Requiere `FOUREDITIONS_ALINEADOR=c FOUREDITIONS_COLMENA=c`. Al resolverlos, la aceptación es la de siempre:
- no perder aciertos en el banco real;
- no añadir omisiones falsas en los controles del banco fabricado.
