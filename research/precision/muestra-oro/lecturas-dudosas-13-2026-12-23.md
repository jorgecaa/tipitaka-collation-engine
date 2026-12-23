# Las 13 lecturas juzgadas falsas: segunda revisión

**Los juicios son de un modelo de lenguaje (Claude), a petición de Jorge, del 23 de diciembre de 2026.** No son de Jorge ni de ningún filólogo, y nadie independiente los ha revisado. La casilla «Jorge» de cada lectura está vacía para eso.

Son las 13 lecturas que la primera revisión (`lecturas-bajo-umbral-2026-12-23-respuestas-ia.md`) marcó como falsas. Aquí se juzgan de nuevo desde el texto de cada edición. Esta hoja corrige dos defectos de la anterior: el texto de Cᵉ venía sin títulos y a veces se mostraba otro pasaje sin avisar.

**Letras.** A: la nota es buena. B: es falsa, la edición no trae eso en ese sitio. C: es cierta, pero no como nota (título, fórmula de cierre) o el lema está mal delimitado. D: no se puede decidir. La cantidad vocálica cuenta como A.

**Dos momentos.** Las doce notas falsas se corrigieron en el XML después del sorteo, el 23 de diciembre de 2026: seis antes de esta revisión y seis a raíz de ella (commit `a3631a22`). Por eso se juzga la nota sorteada y también la que hoy está publicada.

**Con qué se comprobó.** «Página vista»: se miró la imagen de la página de la edición. «Solo texto digital»: la página no se miró; es el caso de las cuatro de Cᵉ.

## Resumen

| N.º | Sitio | Edición | Nota sorteada | Nota de hoy | Comprobación de la edición |
|---|---|---|---|---|---|
| 1 | Tha-ap 502 | Sᵉ | B | A, reparada | página vista |
| 12 | SN 47.43 | Sᵉ | B | A | página vista |
| 25 | Vibh I.17 | Eᵉ | B | A, reparada | página vista |
| 26 | AN 10.94 | Cᵉ | B | A | solo texto digital |
| 35 | Vin VI.16 | Eᵉ | B | A, reparada | página vista |
| 36 | AN 5.37 | Cᵉ | B | A | solo texto digital |
| 46 | Snp 5.2 | Sᵉ | B | C | página vista |
| 55 | Vin IV.115 | Sᵉ | B | A, reparada | página vista |
| 69 | SN 45.29 | Kᵉ | B | A | página vista |
| 70 | SN 22.123 | Cᵉ | **A** (antes B) | A | solo texto digital |
| 73 | SN 2.29 | Eᵉ | B | A, reparada | páginas vistas |
| 77 | Thag 1.70 | Cᵉ | B | C | solo texto digital |
| 79 | Vin VI.35 | Eᵉ | B | A, reparada | página vista |

- Nota sorteada: 12 falsas y 1 buena.
- Nota de hoy: ninguna falsa, 11 buenas y 2 ciertas que no merecen nota.
- Marca de fiabilidad: solo Tha-ap 502 y Vin IV.115 son hoy fiables en el XML. Las otras once siguen marcadas como no fiables, aunque digan lo correcto.

## Falsas al revisarlas, reparadas después

El juicio B se refiere a la nota sorteada, que era también la publicada al hacer esta revisión.

### 1. Tha-ap 502, nota 18 · Sᵉ, vol. 33, p. 138

- **VRI:** udakaṃ thūpakārako **⟦naḷakārī⟧** ca navamo piyālaphaladāyako
- **Nota sorteada:** Sᵉ omite la palabra
- **Sᵉ:** udakaṃ thūpakārako. **naḷāgāri** ca navamo piyālaphaladāyako
- **Juicio: B.** La página trae la palabra. Sᵉ tiene «naḷāgāri», como Kᵉ; Cᵉ y Eᵉ, «naḷāgārī». La lectura de la VRI está aislada frente a esas cuatro. El índice de vaggas de la propia VRI dice «naḷāgāraṃ».
- **Causa:** el índice en verso de Sᵉ no estaba en el texto que el programa asignaba a esta unidad ni en el de la siguiente. Las notas 15 a 19 daban omisiones de Sᵉ en ese mismo índice; se corrigieron con la misma reparación.
- **Nota de hoy:** Cᵉ Eᵉ naḷāgārī; Kᵉ Sᵉ naḷāgāri. Es la nota 17. **Juicio: A**, y fiable.

Jorge, nota de hoy: [ ] A   [ ] B   [ ] C   [ ] D

### 25. Vibh I.17, nota 13 · Eᵉ, p. 345

- **VRI:** arati tandī **⟦vijambhitā⟧** bhattasammado
- **Nota sorteada:** Eᵉ omite la palabra
- **Eᵉ, columna derecha:** arati / tandī / **vijambhikā** / bhattasammado
- **Juicio: B.** La página imprime la lista en dos columnas y el texto digital las mezcla línea a línea. La palabra está, y la nota 6 al pie de la PTS registra «B: °bhitā». La variante real es «vijambhikā», la misma de Cᵉ, Kᵉ y Sᵉ.
- **Nota de hoy:** Eᵉ vijambhikā. **Juicio: A**, marcada como no fiable.

Jorge, nota de hoy: [ ] A   [ ] B   [ ] C   [ ] D

### 35. Vin VI.16, nota 25 · Eᵉ, Vin II, p. 13

- **VRI:** āpattiṃ anāropetvā kataṃ hoti **⟦adhammena kataṃ hoti vaggena kataṃ⟧** hoti
- **Nota sorteada:** Eᵉ kāyikavācasikena micchājīvena samannāgato
- **Eᵉ:** tīhi bhikkhave aṅgehi … (= ch. 2-4. 1) … saṃghassa avaṇṇaṃ bhāsati
- **Juicio: B.** La PTS no imprime esta docena: remite a los capítulos 2 a 4. Lo citado está al final de la página y pertenece a otra lista, la de las faltas de cuerpo y palabra. Con el criterio del proyecto correspondía «absent». Las notas 22 a 24 dan a Eᵉ frases de esa misma lista y siguen así en el XML publicado.
- **Nota de hoy:** Eᵉ absent. **Juicio: A**, marcada como no fiable. El código de `a3631a22` ya no coteja Eᵉ en esta unidad, porque la PTS no imprime el pasaje; cuando se publique, la nota desaparecerá.

Jorge, nota de hoy: [ ] A   [ ] B   [ ] C   [ ] D

### 55. Vin IV.115, nota 2 · Sᵉ, vol. 4, p. 298

- **VRI:** **⟦… tena kho pana samayena bhikkhū rukkhasusire vassaṃ upagacchanti⟧** manussā ujjhāyanti
- **Nota sorteada:** Sᵉ upagacchati
- **Sᵉ, texto digital:** tena kho pana samayena aññataro bhikkhu rukkhasusire vassaṃ upagacchati
- **Sᵉ, página:** tena kho pana samayena **aññataro bhikkhu** rukkhasusire vassaṃ **upagacchanti**
- **Juicio: B.** Sᵉ trae la frase entera. La unidad de Sᵉ empezaba en su última palabra y el resto quedaba en la anterior; por eso la nota la reducía a un verbo. La variante segura es «aññataro bhikkhu» por «bhikkhū», igual que Kᵉ.
- **Discrepancia:** el texto digital da el verbo en singular y la página, en plural, que no concuerda con el sujeto. No se ha establecido la causa. Se dejó «upagacchati», por la sintaxis y porque es también lo de Kᵉ; la nota no avisa de lo que imprime la página.
- **Nota de hoy:** Kᵉ Sᵉ aññataro bhikkhu (nota 2) y Kᵉ Sᵉ upagacchati (nota 3). **Juicio: A**, y fiables, con la reserva de la discrepancia.

Jorge, nota de hoy: [ ] A   [ ] B   [ ] C   [ ] D

### 73. SN 2.29, nota 38 · Eᵉ, SN I, p. 64

- **VRI:** asaṃsaṭṭho ānanda **⟦sāriputto āraddhavīriyo⟧** ānanda sāriputto vattā
- **Nota sorteada:** Eᵉ sāriputto asaṃsattho
- **Eᵉ:** pavivitto Ānanda Sāriputto || asaṃsattho Ānanda Sāriputto || vattā Ānanda Sāriputto
- **Juicio: B.** «asaṃsattho» corresponde al elogio anterior de la lista. Lo que falta en Eᵉ es «āraddhaviriyo Ānanda Sāriputto». La página 63 sí lo trae cuando habla Ānanda; falta cuando el Buda repite la lista, y el aparato de la PTS no lo comenta. La omisión es real, pero la nota 38 la presentaba como otra lectura y la 37 la daba un lugar antes.
- **Nota de hoy:** nota 37, Eᵉ asaṃsattho; nota 38, Eᵉ absent. **Juicio: A**, marcadas como no fiables.

Jorge, nota de hoy: [ ] A   [ ] B   [ ] C   [ ] D

### 79. Vin VI.35, nota 14 · Eᵉ, Vin II, p. 24

- **VRI:** aparehipi **⟦bhikkhave pañcahaṅgehi samannāgatassa bhikkhuno āpattiyā adassane ukkhepanīyakammaṃ⟧** paṭippassambhetabbaṃ
- **Nota sorteada:** Eᵉ na
- **Eᵉ:** paṭippassambhetabbaṃ: na upasampādeti, na nissayaṃ deti, … na bhikkhūhi sampayojeti
- **Juicio: B.** La PTS abrevia toda esta parte con puntos. El «na» que tomaba la nota no ocupa el lugar de esas palabras. Con el criterio del proyecto correspondía «absent».
- **Aviso:** la hoja anterior mostraba la lista contraria («na paṭippassambhetabbaṃ»), que está más arriba en la misma página.
- **Nota de hoy:** Eᵉ absent. **Juicio: A**, marcada como no fiable. El código de `a3631a22` coteja ya solo el capítulo propio de la PTS; al publicarlo cambiarán las demás notas de Eᵉ de la unidad.

Jorge, nota de hoy: [ ] A   [ ] B   [ ] C   [ ] D

## Cambia el juicio

### 70. SN 22.123, nota 6 · Cᵉ, SN 3, p. 296

- **VRI:** bārāṇasiyaṃ **⟦viharanti isipatane migadāye atha⟧** kho āyasmā mahākoṭṭhiko
- **Nota (sorteada y de hoy):** Cᵉ ekamantaṃ nisinno
- **Cᵉ, con título:** Sutavanta suttaṃ 123. bārāṇasiyaṃ: **ekamantaṃ nisinno** kho āyasmā mahākoṭṭhito āyasmantaṃ sāriputtaṃ etadavoca
- **Juicio: A.** La nota es exacta: Cᵉ abre este sutta con una introducción breve y esas palabras ocupan ese lugar.
- **Error de la primera revisión:** la hoja mostraba el sutta 122, que sí trae «viharanti isipatane migadāye. Atha», y el juicio se apoyó en él.

Jorge: [ ] A   [ ] B   [ ] C   [ ] D

## Falsas al sortearlas, corregidas antes de esta revisión

En las seis, la nota sorteada atribuía a la edición palabras de la VRI que no trae.

### 12. SN 47.43, nota 2 · Sᵉ, vol. 19, p. 246

- **VRI:** **⟦maggasuttaṃ sāvatthinidānaṃ⟧**
- **Nota sorteada:** Sᵉ maggasuttaṃ sāvatthīnidānaṃ. **Hoy:** Sᵉ sāvatthīnidānaṃ (por sāvatthinidānaṃ)
- **Sᵉ:** [820] sāvatthīnidānaṃ. ekamidāhaṃ bhikkhave samayaṃ
- **Juicio: B; hoy A.** El título no está en la página. Queda la ī, que es cierta.

Jorge, nota de hoy: [ ] A   [ ] B   [ ] C   [ ] D

### 26. AN 10.94, nota 64 · Cᵉ, AN 6, p. 346

- **VRI:** gahapatinā **⟦niggahitāti catutthaṃ⟧**
- **Nota sorteada:** Cᵉ niggahītāti catutthaṃ. **Hoy:** Cᵉ niggahītāti (por niggahitāti)
- **Cᵉ, con título:** gahapatinā niggahītāti. 10. 2. 5. 5. Uttiya suttaṃ
- **Juicio: B; hoy A.** Cᵉ no trae el número de cierre. Queda la ī, que Eᵉ comparte.

Jorge, nota de hoy: [ ] A   [ ] B   [ ] C   [ ] D

### 36. AN 5.37, nota 11 · Cᵉ, AN 3, p. 64

- **VRI:** yasavā hoti yattha **⟦yatthūpapajjatīti sattamaṃ⟧**
- **Nota sorteada:** Cᵉ yatthupapajjatīti sattamaṃ. **Hoy:** Cᵉ yatthupapajjatīti (por yatthūpapajjatīti)
- **Cᵉ, con título:** yasavā hoti yattha yatthupapajjatīti. 5. 1. 4. 8. saddhasuttaṃ
- **Juicio: B; hoy A.** Cᵉ no trae el número. Queda la u breve, que Eᵉ comparte. El metro no decide: la cadencia del verso es la misma con ū y con u.

Jorge, nota de hoy: [ ] A   [ ] B   [ ] C   [ ] D

### 46. Snp 5.2, nota 10 · Sᵉ, vol. 25, p. 531

- **VRI:** **⟦ajitamāṇavapucchā paṭhamā niṭṭhitā⟧**
- **Nota sorteada:** Sᵉ ajitamāṇavakapañhā paṭhamā niṭṭhitā. **Hoy:** Sᵉ ajitamāṇavakapañhā paṭhamā (por ajitamāṇavapucchā paṭhamā)
- **Sᵉ:** sato bhikkhu paribbajeti. ajitamāṇavakapañhā paṭhamā.
- **Juicio: B; hoy C.** «niṭṭhitā» no está en la página. La nota de hoy es cierta, pero recoge un título.

Jorge, nota de hoy: [ ] A   [ ] B   [ ] C   [ ] D

### 69. SN 45.29, nota 2 · Kᵉ, vol. 37, p. 45

- **VRI:** **⟦vedanāsuttaṃ sāvatthinidānaṃ⟧**
- **Nota sorteada:** Kᵉ vedanāsuttaṃ sāvatthīnidānaṃ. **Hoy:** Kᵉ sāvatthīnidānaṃ (por sāvatthinidānaṃ)
- **Kᵉ:** [84] sāvatthīnidānaṃ. tisso imā bhikkhave vedanā
- **Juicio: B; hoy A.** Igual que la 12.

Jorge, nota de hoy: [ ] A   [ ] B   [ ] C   [ ] D

### 77. Thag 1.70, nota 4 · Cᵉ, Thag, p. 30

- **VRI:** puṇṇo thero **⟦vaggo sattamo niṭṭhito tassuddānaṃ⟧** vappo ca vajjiputto ca
- **Nota sorteada:** Cᵉ vaggo sattamo vaggo tassuddānaṃ. **Hoy:** Cᵉ sattamo vaggo tassuddānaṃ (por sattamo niṭṭhito tassuddānaṃ)
- **Cᵉ, con título:** Puṇṇattheragāthā. Sattamo vaggo. tassuddānaṃ: Vappo ca vajjiputto ca
- **Juicio: B; hoy C.** Las palabras citadas hoy son exactas, pero es una fórmula de cierre y el lema empieza una palabra tarde. Debería incluir «vaggo»: tal como está, quien reconstruya Cᵉ obtiene «vaggo sattamo vaggo».

Jorge, nota de hoy: [ ] A   [ ] B   [ ] C   [ ] D

## Efecto en la muestra de 84

Con la nota sorteada, la 70 pasa de falsa a buena. El total queda en 39 A, 33 C y 12 B; antes era 38, 33 y 13.

| Tipo de afirmación | Lecturas | Falsas al sortear | De ellas, falsas hoy |
|---|---|---|---|
| Omisión que la comprobación no confirma | 12 | 2 | 0 |
| Lema con palabras que la edición no cambia | 24 | 7 | 0 |
| Lectura dos o más palabras más corta que el lema | 24 | 3 (antes 4) | 0 |
| Otro número de palabras, con diferencia de una | 12 | 0 | 0 |
| Palabra por palabra | 12 | 0 | 0 |

Que hoy no quede ninguna falsa se debe a que estas se repararon una por una. No dice nada de las notas que no entraron en la muestra.

Las muestras son pequeñas: sirven para ver qué falla, no para fijar un porcentaje por tipo. Las otras 71 lecturas no se volvieron a juzgar contra las páginas.
