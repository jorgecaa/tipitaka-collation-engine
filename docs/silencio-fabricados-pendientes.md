# Omisiones fabricadas que el clasificador lee como «la trae»: pendiente

Fecha: 2026-12-08. Módulo: `src/foureditions/verification/silence.py`.

## 1. Resumen

- En el banco fabricado (`measure_truth`: 12 unidades × 2 semillas), **24 omisiones verdaderas salen como `HAS`** («la trae»).
- Se revisaron una por una. En las 24 el testigo fabricado omite de verdad el lema; **ninguna es un defecto de la fabricación**.
- **Causa común:** el pasaje del lema se repite en la página. En la repetición que corresponde al sitio, el lema falta. El clasificador sitúa el sitio en otra repetición, completa, y lee allí el lema.
- **Se dejan así.** No pueden ir a la lista revisada a mano (`data/support/silencio-revisado.json`): la lista es para notas reales del SN, y estos testigos son fabricados. Resolverlas pide una regla, que queda para más adelante.

## 2. Cómo falla

El clasificador elige la repetición por la *pista* (`hint_of`), es decir, por la alineación del contexto de la VRI con la página. Las repeticiones solo se aceptan si su ancla izquierda queda a 12 palabras de esa pista o menos (`ANCHOR_NEAR`). En la repetición del sitio el lema falta, y a menudo hay además otra alteración fabricada al lado. Por eso una copia completa del pasaje se parece más al contexto de la VRI, y la pista cae en ella.

Hay dos grupos:

| Grupo | Casos | Qué ocurre |
|---|---|---|
| A | 15 | El recorte de página que hace el banco (`measure_truth.page`, con la alineación del libro entero) ya está centrado en otra repetición, que tiene el lema, a unas 30–250 palabras del hueco. La pista cae allí también. |
| B | 9 | El recorte está centrado en el hueco, pero la pista se desplaza 81–183 palabras hasta otra repetición. |

En 13 de los 24 casos hay otra alteración fabricada a 3 palabras o menos del lema: grafía, palabra partida, sandhi, transposición, abreviación u otra omisión.

## 3. Los 24 casos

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

## 4. Lo que ya se probó

- **Recuento de copias** (plan 2a, interruptor `COPY_COUNT`, medido el 2026-12-08). La regla era: si entre las dos palabras que el motor alinea a cada lado la página tiene una copia del lema menos que la VRI, y no hay marca de abreviación, el testigo omite. **Resultado:** no resolvió ninguno de 15 casos de este tipo y añadió 78 omisiones falsas en los controles. Está apagada.
- **Ampliar los límites** (2b) y **pista en el centro del lema** (2g): no superaron la aceptación. Están apagadas.

## 5. Cómo reproducirlos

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
print(si.classify(bw[a - 40:a], bw[a:a + n], bw[a + n:a + n + 40], page, 'Ke',
                  si.hint_of(sl, ia, ia + n, page), si.bounds_of(sl, ia, ia + n, page)))
```

Requiere `FOUREDITIONS_ALINEADOR=c FOUREDITIONS_COLMENA=c`. Al resolverlos, la aceptación es la de siempre:
- no perder aciertos en el banco real;
- no añadir omisiones falsas en los controles del banco fabricado.
