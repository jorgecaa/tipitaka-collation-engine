# Omisiones que solo aparecen en el cotejo conjunto: 40 casos para juzgar

21 de diciembre de 2026. Commit del motor: `622c2567`.

**Pregunta:** ¿la edición omite de verdad las palabras marcadas?

Sᵉ, Kᵉ y Cᵉ se cotejaron de dos maneras: juntas, como hace el motor, y cada una sola con la base (Bᵉ).
Cada caso es un sitio donde el cotejo conjunto dice que la edición omite unas palabras y el cotejo por
separado no lo dice.

## Resultado

Veredictos dados por el sistema (Claude) el 21 de diciembre de 2026, a petición del usuario; no revisados por un filólogo.
Se juzgó el texto que usa el motor; solo el caso 29 se comprobó en el archivo original de la edición.

| Grupo | No omite | Omite | En parte | Dudoso |
|---|---|---|---|---|
| A | 18 | 1 | 1 | 0 |
| B | 15 | 4 | 0 | 1 |
| Total | 33 | 5 | 1 | 1 |

## Grupos

- **A.** Por separado, la edición lee al menos una de esas palabras igual que la base. Los dos cotejos se contradicen.
- **B.** Por separado, esas palabras quedan dentro de una sustitución más larga, o fuera de lo cotejado. Lo que
  suele cambiar es cómo se reparte el mismo texto entre las notas.

| Grupo | Sitios encontrados | De Sᵉ | De Kᵉ | De Cᵉ | Casos en esta lista |
|---|---|---|---|---|---|
| A | 47 | 0 | 1 | 46 | 20 |
| B | 170 | 58 | 56 | 56 | 20 |

El grupo A está sobrerrepresentado a propósito: para estimar un total hay que ponderar por los sitios encontrados.

## Cómo leer un caso

- Las palabras que el cotejo conjunto da por omitidas van en **negrita** en la línea de la base.
- El texto de la edición va en la notación normalizada del motor, no en la impresa. El trozo entre ⟦ ⟧ es lo que hay
  entre las dos palabras vecinas que coinciden con la base. Lo sitúa un tercer alineador, que también puede equivocarse.
- La cita es la que usa el motor: página, línea o archivo, según la edición.
- «Sí» en «¿Están ahí?» significa que todas esas palabras aparecen en ese trozo o en sus dos vecinas, salvando el sandhi.
  Es una búsqueda mecánica.

## Muestra

- 263 unidades elegidas al azar entre las 6.995 de la tabla (semilla 20261221); se saltaron 7, vacías o de más de 2.500 palabras.
- 229 sitios; 12 quedaron fuera porque no se pudo situar el texto de la edición.
- Como mucho 2 casos por unidad; 39 unidades en total. Son omisiones a la salida del cotejo: los filtros posteriores pueden retirarlas o marcarlas como no fiables.


## Grupo A

### 1. Vin IV.6 · Kᵉ · Kh 6:31

- **Base:** … sammāsaṅkappo sammāvācā sammākammanto sammāājīvo sammāvāyāmo sammāsati sammāsamādhi idaṃ dukkhaṃ ariyasaccanti **me bhikkhave pubbe ananussutesu dhammesu cakkhuṃ udapādi ñāṇaṃ udapādi paññā udapādi vijjā udapādi āloko udapādi taṃ kho panidaṃ dukkhaṃ ariyasaccaṃ pariññeyyanti** me bhikkhave pubbe ananussutesu dhammesu cakkhuṃ udapādi ñāṇaṃ udapādi paññā …
- **Kᵉ:** … maggo seyyathīdaṃ sammādiṭṭhi …pe… sammāsamādhi . idaṃ dukkhaṃ ariyasaccanti ⟦me bhikkhave pubbe ananussutesu dhammesu cakkhuṃ udapādi ñāṇaṃ udapādi paññā udapādi vijjā udapādi āloko udapādi . taṃ kho panidaṃ dukkhaṃ ariyasaccaṃ pariññeyyanti⟧ me bhikkhave …pe… pariññātanti me bhikkhave pubbe ananussutesu dhammesu …
- **¿Están ahí?** Sí
- **Juntas:** «me bhikkhave pubbe ananussutesu dhammesu cakkhuṃ udapādi ñāṇaṃ udapādi paññā udapādi vijjā» → **omite**; «udapādi āloko udapādi» → **omite**; «taṃ» → **omite**; «kho panidaṃ dukkhaṃ» → **omite**; «ariyasaccaṃ» → **omite**; «pariññeyyanti» → **omite**
- **Por separado:** «pubbe ananussutesu dhammesu cakkhuṃ udapādi ñāṇaṃ udapādi paññā udapādi vijjā udapādi āloko udapādi taṃ kho panidaṃ dukkhaṃ ariyasaccaṃ» → **omite**
- **Veredicto:** [ ] omite · [x] no omite · [ ] dudoso
- **Razón:** Las palabras están completas; lo que Kᵉ abrevia con …pe… es la repetición siguiente (… pariññātanti). El cotejo por separado también se equivoca.

### 2. AN 4.99 · Cᵉ · an-4-2:188

- **Base:** … cattārome bhikkhave puggalā santo saṃvijjamānā lokasmiṃ katame cattāro attahitāya paṭipanno **no parahitāya parahitāya paṭipanno no attahitāya nevattahitāya** paṭipanno no parahitāya attahitāya ceva paṭipanno parahitāya ca kathañca bhikkhave …
- **Cᵉ:** … bhikkhave puggalā santo saṃvijjamānā lokasmiṃ. katame cattāro? attahitāya paṭipanno ⟦no parahitāya parahitāya paṭipanno no attahitāya. nevattahitāya⟧ paṭipanno no parahitāya. attahitāya ca paṭipanno parahitāya ca. ime …
- **¿Están ahí?** Sí
- **Juntas:** «attahitāya» → *attahitāya nevattahitāya*; «paṭipanno» → *ca*; «no parahitāya» → **omite**; «parahitāya paṭipanno» → **omite**; «no attahitāya nevattahitāya» → **omite**
- **Por separado:** «nevattahitāya» → *nevattahitāya ca*
- **Veredicto:** [ ] omite · [x] no omite · [ ] dudoso
- **Razón:** La unidad de Cᵉ contiene dos suttas (48 y 49). En el 49, que es el correspondiente, está todo; solo cambia «neva attahitāya ca» por «nevattahitāya».

### 3. Paṭṭh VI.6 · Cᵉ · ap-pat-4:1493

- **Base:** … dhammaṃ paṭicca nasaraṇaṃ nahetuṃ naahetukaṃ dhammaṃ paṭicca saraṇadukacūḷantaradukāni nasaraṇaṃ naappaccayaṃ **dhammaṃ paṭicca nasaraṇaṃ naasaṅkhataṃ** dhammaṃ paṭicca nasaraṇaṃ nasanidassanaṃ dhammaṃ paṭicca nasaraṇaṃ nasappaṭighaṃ dhammaṃ paṭicca …
- **Cᵉ:** … paṭicca…pe…. na saraṇaṃ na hetuṃ na ahetukaṃ dhammaṃ paṭicca…pe…. ⟦na saraṇaṃ na appaccayaṃ dhammaṃ paṭicca…pe…. na saraṇaṃ na sanidassanaṃ⟧ dhammaṃ paṭicca…pe…. na saraṇaṃ na sappaṭighaṃ dhammaṃ paṭicca…pe…. na …
- **¿Están ahí?** No todas
- **Juntas:** «dhammaṃ paṭicca nasaraṇaṃ» → **omite**; «naasaṅkhataṃ» → **omite**
- **Por separado:** «naasaṅkhataṃ» → *nasanidassanaṃ*
- **Veredicto:** [x] omite · [ ] no omite · [ ] dudoso
- **Razón:** Cᵉ pasa de «na appaccayaṃ» a «na sanidassanaṃ»: falta el miembro «na asaṅkhataṃ», que sí tiene en otras series de la misma unidad. Por separado sale una sustitución falsa.

### 4. Ps 2.9 · Cᵉ · kn-ps-2:132

- **Base:** … na vedhatīti samathabalaṃ idaṃ samathabalaṃ katamaṃ vipassanābalaṃ aniccānupassanā vipassanābalaṃ dukkhānupassanā **vipassanābalaṃ** paṭinissaggānupassanā vipassanābalaṃ rūpe aniccānupassanā vipassanābalaṃ rūpe dukkhānupassanā vipassanābalaṃ rūpe paṭinassaggānupassanā …
- **Cᵉ:** … calati na vedhatīti samathabalaṃ, idaṃ samathabalaṃ. katamaṃ vipassanābalaṃ: aniccānupassanā ⟦vipassanābalaṃ -…pe…-⟧ paṭinissaggānupassanā vipassanābalaṃ, rūpe aniccānupassanā vipassanābalaṃ, rūpe dukkhānupassanā vipassanābalaṃ -…pe…- …
- **¿Están ahí?** Sí
- **Juntas:** «dukkhānupassanā» → **omite**; «vipassanābalaṃ» → **omite**
- **Por separado:** «vipassanābalaṃ dukkhānupassanā» → **omite**
- **Veredicto:** [ ] omite · [x] no omite · [ ] dudoso
- **Razón:** El …pe… de Cᵉ cubre el miembro «dukkhānupassanā vipassanābalaṃ». Es abreviación.

### 5. SN 15.19 · Cᵉ · sn-2-2:292

- **Base:** … dhītusuttaṃ **sāvatthiyaṃ** viharati anamataggoyaṃ bhikkhave saṃsāro pubbā koṭi na paññāyati avijjānīvaraṇānaṃ sattānaṃ …
- **Cᵉ:** … yāvañcidaṃ bhikkhave -…pe…- alaṃ vimuccitunti. 3. 2. 9. dhītusuttaṃ ⟦282. sāvatthiyaṃ⟧ anamataggoyaṃ bhikkhave, saṃsāro. pubbākoṭi na paññāyati avijjānīvaraṇānaṃ sattānaṃ taṇhāsaṃyojanānaṃ …
- **¿Están ahí?** Sí
- **Juntas:** «sāvatthiyaṃ viharati» → **omite**
- **Por separado:** «viharati» → **omite**
- **Veredicto:** [ ] omite · [x] no omite · [ ] dudoso
- **Razón:** «sāvatthiyaṃ» está; solo falta «viharati».

### 6. SN 15.20 · Cᵉ · sn-2-2:294

- **Base:** … so ca bhagavā parinibbuto evaṃ aniccā bhikkhave saṅkhārā evaṃ addhuvā **bhikkhave saṅkhārā** alaṃ vimuccituṃ etarahi kho pana bhikkhave imassa vepullassa pabbatassa vepullotveva …
- **Cᵉ:** … kālakatā. so ca bhagavā parinibbuto. evaṃ aniccā bhikkhave, saṅkhārā ⟦-…pe…-⟧ alaṃ vimuccituṃ. etarahi kho pana bhikkhave, imassa vepullassa pabbatassa …
- **¿Están ahí?** No todas
- **Juntas:** «evaṃ» → **omite**; «addhuvā» → **omite**; «bhikkhave saṅkhārā» → **omite**
- **Por separado:** «bhikkhave saṅkhārā evaṃ addhuvā» → **omite**
- **Veredicto:** [ ] omite · [x] no omite · [ ] dudoso
- **Razón:** El …pe… de Cᵉ cubre «evaṃ addhuvā bhikkhave saṅkhārā». Es abreviación.

### 7. SN 19.19 · Cᵉ · sn-2-5:402

- **Base:** … pāpasikkhamānasuttaṃ **addasaṃ sikkhamānaṃ vehāsaṃ gacchantiṃ tassā saṅghāṭipi ādittā** pāpasikkhamānā ahosi navamaṃ …
- **Cᵉ:** … 7. ⟦2. 9. sikkhamānāsuttaṃ 380. idhāhaṃ āvuso, gijjhakūṭā pabbatā orohanto addasaṃ sikkhamānaṃ vehāsaṃ gacchantiṃ. tassā saṅghāṭipi ādittā -…pe…- atha kho bhagavā -…pe…- esā bhikkhave, sikkhamānā kassapassa sammāsambuddhassa pāvacane⟧ pāpasikkhamānā ahosi -…pe…- evarūpaṃ attabhāva paṭilābhaṃ paṭisaṃvedayatīti. 7. 2. …
- **¿Están ahí?** Sí
- **Juntas:** «addasaṃ sikkhamānaṃ vehāsaṃ gacchantiṃ tassā saṅghāṭipi ādittā» → **omite**
- **Por separado:** sin diferencia con la base
- **Veredicto:** [ ] omite · [x] no omite · [ ] dudoso
- **Razón:** La frase está completa; Cᵉ desarrolla además el principio, que la base abrevia.

### 8. SN 21.8 · Cᵉ · sn-2-5:432

- **Base:** … nandasuttaṃ **sāvatthiyaṃ** viharati atha kho āyasmā nando bhagavato mātucchāputto ākoṭitapaccākoṭitāni cīvarāni pārupitvā …
- **Cᵉ:** … isayo dhammo hi isinaṃ dhajoti. 9. 1. 8. nandasuttaṃ ⟦402. sāvatthiyaṃ⟧ atha kho āyasmā nando bhagavato mātucchāputto ākoṭitapaccākoṭitāni cīvarāni pārupitvā …
- **¿Están ahí?** Sí
- **Juntas:** «sāvatthiyaṃ viharati» → **omite**
- **Por separado:** «viharati» → **omite**
- **Veredicto:** [ ] omite · [x] no omite · [ ] dudoso
- **Razón:** «sāvatthiyaṃ» está; solo falta «viharati».

### 9. SN 22.144 · Cᵉ · sn-3-1-3:318

- **Base:** … tatra vo rāgo pahātabbo yo bhikkhave anattā tatra vo rāgo **pahātabboti navamaṃ**  …
- **Cᵉ:** … rāgo pahātabbo. yo hi bhikkhave, anattā. tatra vo rāgo ⟦pahātabboti. 1. 3. 4. 10. tatiya anatta suttaṃ 145. sāvatthiyaṃ: yo hi bhikkhave, anattā tatra vo chandarāgo pahātabbo. ko ca bhikkhave, anattā: rūpaṃ bhikkhave, anattā tatra vo chandarāgo pahātabbo. vedanā anattā -…pe…- saññā -…pe…- saṅkhārā -…pe…- viññāṇaṃ anattā. tatra vo chandarāgo pahātabbo. yo hi bhikkhave, anattā tatra vo chandarāgo⟧ pahātabboti. …
- **¿Están ahí?** No todas
- **Juntas:** «pahātabboti» → **omite**; «navamaṃ» → **omite**
- **Por separado:** sin diferencia con la base
- **Veredicto:** [x] omite (navamaṃ) · [x] no omite (pahātabboti) · [ ] dudoso
- **Razón:** «pahātabboti» está. «navamaṃ» falta de verdad: es el ordinal del colofón, y Cᵉ numera en el encabezado. El trozo ⟦ ⟧ se alarga por error hasta el sutta siguiente.

### 10. SN 22.68 · Cᵉ · sn-3-1-2:134

- **Base:** … anattasuttaṃ sāvatthinidānaṃ atha **kho** aññataro bhikkhu ekamantaṃ nisinno kho so bhikkhu bhagavantaṃ etadavoca sādhu …
- **Cᵉ:** … sādhu ⟦—⟧ sādhu sādhu bhikkhu, sādhu kho tvaṃ bhikkhu, mayā saṅkhittena …
- **¿Están ahí?** No todas
- **Juntas:** «kho» → **omite**
- **Por separado:** «sāvatthinidānaṃ» → *sāvatthiyaṃ*
- **Veredicto:** [ ] omite · [x] no omite · [ ] dudoso
- **Razón:** Cᵉ lee «atha kho aññataro bhikkhu -…pe…- ekamantaṃ nisinno». El trozo ⟦ ⟧ está mal situado: es del final del sutta anterior.

### 11. SN 33.6-10 · Cᵉ · sn-3-7:534

- **Base:** … maraṇāti vāti rūpe kho vaccha adassanā rūpanirodhagāminiyā paṭipadāya adassanā vedanāya **saññāya** saṅkhāresu kho vaccha adassanā viññāṇe kho vaccha adassanā viññāṇanirodhagāminiyā paṭipadāya …
- **Cᵉ:** … neva hoti na na hoti tathāgato parammaraṇāti vāti. vedanāya ⟦—⟧ kho vaccha, apaccakkhakammā -…pe…-. 12. 1. 53. saññā apaccakkhakamma …
- **¿Están ahí?** No todas
- **Juntas:** «adassanā» → **omite**; «saññāya» → **omite**
- **Por separado:** sin diferencia con la base
- **Veredicto:** [ ] omite · [x] no omite · [ ] dudoso
- **Razón:** Cᵉ imprime un sutta por agregado y lee «saññāya kho vaccha, adassanā» en el 614. El trozo ⟦ ⟧ está mal situado: es de la serie «apaccakkhakammā».

### 12. SN 34.41-45 · Cᵉ · sn-3-7:564

- **Base:** … samādhismiṃ gocarakusalo hoti na samādhismiṃ ārammaṇakusalo neva samādhismiṃ ārammaṇakusalo hoti **na** ca samādhismiṃ gocarakusalo samādhismiṃ ārammaṇakusalo ca hoti samādhismiṃ gocarakusalo ca …
- **Cᵉ:** … ārammaṇakusalo. idha pana bhikkhave, ekacco jhāyī neva samādhismiṃ ārammaṇakusalo ⟦na⟧ samādhismiṃ gocarakusalo. idha pana bhikkhave, ekacco jhāyī samādhismiṃ ārammaṇakusalo …
- **¿Están ahí?** Sí
- **Juntas:** «ārammaṇakusalo hoti na» → **omite**
- **Por separado:** «hoti» → **omite**
- **Veredicto:** [ ] omite · [x] no omite · [ ] dudoso
- **Razón:** El «na» está; faltan «hoti» y «ca».

### 13. SN 35.48 · Cᵉ · sn-4:86

- **Base:** … mārapaññatti vā atthi jivhā atthi rasā atthi jivhāviññāṇaṃ atthi jivhāviññāṇaviññātabbā **dhammā atthi tattha māro vā mārapaññatti vā** atthi kāyo atthi phoṭṭhabbā atthi kāyaviññāṇaṃ atthi kāyaviññāṇaviññātabbā dhammā atthi …
- **Cᵉ:** … -…pe…- atthi jivhā, atthi rasā, atthi jivhāviññāṇaṃ, atthi jivhāviññāṇaviññātabbā ⟦dhammā, atthi tattha māro vā mārapaññatti vā. -…pe…-⟧ atthi mano, atthi dhammā, atthi manoviññāṇaṃ, atthi manoviññāṇaviññātabbā dhammā, …
- **¿Están ahí?** Sí
- **Juntas:** «dhammā atthi tattha māro vā» → **omite**; «mārapaññatti» → **omite**; «vā atthi kāyo» → **omite**; «atthi phoṭṭhabbā atthi kāyaviññāṇaṃ atthi kāyaviññāṇaviññātabbā» → **omite**
- **Por separado:** «atthi kāyo atthi phoṭṭhabbā atthi kāyaviññāṇaṃ atthi kāyaviññāṇaviññātabbā» → **omite**
- **Veredicto:** [ ] omite · [x] no omite · [ ] dudoso
- **Razón:** La frase está; el …pe… de Cᵉ cubre la serie siguiente, la de «kāyo».

### 14. SN 45.12 · Cᵉ · sn-5:22

- **Base:** … vūpasanto hoti vitakko ca vūpasanto hoti saññā ca vūpasantā hoti **tappaccayāpi vedayitaṃ** appattassa pattiyā atthi āyāmaṃ tasmimpi ṭhāne anuppatte tappaccayāpi vedayitanti dutiyaṃ …
- **Cᵉ:** … tappaccayāpi vedayitaṃ. chando ca vūpasanto hoti, vitakkā ca vūpasantā ⟦honti, saññā ca vūpasantā honti, tappaccayāpi vedayitaṃ.⟧ appattassa pattiyā atthi vāyāmaṃ, tasmimpi ṭhāne anuppatte tappaccayāpi vedayitanti. …
- **¿Están ahí?** Sí
- **Juntas:** «vūpasantā hoti» → *avupasantā honti*; «tappaccayāpi vedayitaṃ» → **omite**
- **Por separado:** «hoti» → *honti*
- **Veredicto:** [ ] omite · [x] no omite · [ ] dudoso
- **Razón:** «tappaccayāpi vedayitaṃ» está; Cᵉ intercala antes otras combinaciones de la serie.

### 15. SN 45.91 · Cᵉ · sn-5:74

- **Base:** … bahulīkaronto nibbānaninno hoti nibbānapoṇo nibbānapabbhāro idha bhikkhave bhikkhu sammādiṭṭhiṃ bhāveti **vivekanissitaṃ virāganissitaṃ nirodhanissitaṃ vossaggapariṇāmiṃ** sammāsamādhiṃ bhāveti vivekanissitaṃ virāganissitaṃ nirodhanissitaṃ vossaggapariṇāmiṃ evaṃ kho bhikkhave bhikkhu …
- **Cᵉ:** … nibbānaninno hoti nibbānapoṇo nibbānapabbhāro: idha bhikkhave, bhikkhu sammādiṭṭhiṃ bhāveti, ⟦vivekanissitaṃ virāganissitaṃ nirodhanissitaṃ vossaggapariṇāmiṃ -…pe…-⟧ sammāsamādhiṃ bhāveti vivekanissitaṃ virāganissitaṃ nirodhanissitaṃ vossaggapariṇāmiṃ. evaṃ kho bhikkhave, …
- **¿Están ahí?** Sí
- **Juntas:** «vivekanissitaṃ virāganissitaṃ nirodhanissitaṃ vossaggapariṇāmiṃ» → **omite**
- **Por separado:** sin diferencia con la base
- **Veredicto:** [ ] omite · [x] no omite · [ ] dudoso
- **Razón:** Las cuatro palabras están, seguidas de …pe….

### 16. Vin IV.103 · Cᵉ · vp-mv-2:338

- **Base:** … sabhikkhuko anāvāso gantabbo yatthassu bhikkhū nānāsaṃvāsakā aññatra saṅghena aññatra antarāyā **na** bhikkhave tadahuposathe sabhikkhukā āvāsā vā anāvāsā vā sabhikkhuko āvāso vā …
- **Cᵉ:** … anāvāso gantabbo yatthassu bhikkhū nānāsaṃvāsakā aññatra saṅghena aññatra antarāyā. ⟦31. na⟧ bhikkhave, tadahuposathe sabhikkhukā āvāsā vā anāvāsā vā sabhikkhuko āvāso …
- **¿Están ahí?** Sí
- **Juntas:** «na» → **omite**; «bhikkhave tadahuposathe sabhikkhukā āvāsā vā anāvāsā vā» → *bhikkhave tadahuposathe sabhikkhukā āvāsā vā anāvāsā vā sabhikkhuko āvāso sabhikkhuko anāvāso*
- **Por separado:** sin diferencia con la base
- **Veredicto:** [ ] omite · [x] no omite · [ ] dudoso
- **Razón:** «na bhikkhave tadahuposathe …» está, con su número de párrafo (31).

### 17. Vin IV.136 · Cᵉ · vp-mv-4:444

- **Base:** … bhikkhave tadahu pavāraṇāya sabhikkhukā āvāsā vā anāvāsā vā sabhikkhuko āvāso **sabhikkhuko** anāvāso sabhikkhuko āvāso vā anāvāso vā yatthassu bhikkhū samānasaṃvāsakā yaṃ …
- **Cᵉ:** … tadahu pavāraṇāya sabhikkhukā āvāsā vā anāvāsā vā sabhikkhuko āvāso ⟦-…pe…- sabhikkhuko⟧ anāvāso -…pe…- sabhikkhuko āvāso vā anāvāso vā yatthassu bhikkhū …
- **¿Están ahí?** Sí
- **Juntas:** «tadahu pavāraṇāya sabhikkhukā āvāsā vā anāvāsā vā sabhikkhuko āvāso» → *bhikkhuniyā nisinnaparisāya pavāretabbaṃ yo pavāreyya āpatti dukkaṭassa na*; «sabhikkhuko» → **omite**; «sabhikkhuko» → *sāmaṇerāya*; «āvāso vā anāvāso vā yatthassu bhikkhū samānasaṃvāsakā yaṃ jaññā sakkomi ajjeva gantunti» → *na sikkhaṃ paccakkhātakassa na antimavatthuṃ ajjhāpannakassa*
- **Por separado:** sin diferencia con la base
- **Veredicto:** [ ] omite · [x] no omite · [ ] dudoso
- **Razón:** «sabhikkhuko anāvāso» está. El cotejo conjunto alinea aquí un pasaje ajeno (bhikkhuniyā nisinnaparisāya …).

### 18. Vin VI.10 · Cᵉ · vp-cv:30

- **Base:** … kataṃ hoti samaggena kataṃ hoti imehi kho bhikkhave aparehipi bhikkhave **codetvā kataṃ** hoti dhammena kataṃ hoti samaggena kataṃ hoti imehi kho bhikkhave …
- **Cᵉ:** … hoti, dhammena kataṃ hoti, samaggena kataṃ hoti. 10. aparehipi ⟦-…pe…- codetvā kataṃ⟧ hoti, dhammena kataṃ hoti, samaggena kataṃ hoti. 11. aparehipi …
- **¿Están ahí?** Sí
- **Juntas:** «aparehipi» → **omite**; «codetvā» → **omite**; «kataṃ» → **omite**
- **Por separado:** «bhikkhave» → **omite**
- **Veredicto:** [ ] omite · [x] no omite · [ ] dudoso
- **Razón:** «codetvā kataṃ» está; el …pe… solo cubre «bhikkhave» y lo que sigue.

### 19. Vin VI.9 · Cᵉ · vp-cv:28

- **Base:** … kho bhikkhave tīhaṅgehi samannāgataṃ niyassakammaṃ adhammakammañca hoti avinayakammañca duvūpasantañca aparehipi **bhikkhave tīhaṅgehi samannāgataṃ niyassakammaṃ adhammakammañca hoti avinayakammañca duvūpasantañca** acodetvā kataṃ hoti asāretvā kataṃ hoti āpattiṃ anāropetvā kataṃ hoti …
- **Cᵉ:** … āpattiyā kataṃ hoti, desitāya āpattiyā kataṃ hoti... 3. aparehipi ⟦-…pe…-⟧ acodetvā kataṃ hoti, asāretvā kataṃ hoti, āpattiṃ anāropetvā kataṃ …
- **¿Están ahí?** No todas
- **Juntas:** «avinayakammañca duvūpasantañca» → **omite**; «bhikkhave tīhaṅgehi samannāgataṃ niyassakammaṃ» → **omite**; «adhammakammañca» → **omite**; «hoti avinayakammañca duvūpasantañca» → **omite**
- **Por separado:** sin diferencia con la base
- **Veredicto:** [ ] omite · [x] no omite · [ ] dudoso
- **Razón:** «aparehipi -…pe…- acodetvā»: el …pe… cubre la fórmula completa.

### 20. Vin VIII.16 · Cᵉ · vp-pv:100

- **Base:** … na vācato anādariyaṃ paṭicca tahaṃ tahaṃ omasitvā piṇḍapātaṃ bhuñjantassa dukkaṭaṃ **ekā paññatti ekena samuṭṭhānena samuṭṭhāti kāyato ca cittato ca samuṭṭhāti na vācato** anādariyaṃ paṭicca sūpaññeva bahuṃ bhuñjantassa dukkaṭaṃ ekā paññatti ekena samuṭṭhānena …
- **Cᵉ:** … 3. anādariyaṃ paṭicca tahaṃ tahaṃ omasitvā piṇḍapātaṃ bhuñjantassa dukkaṭaṃ ⟦-…pe…- 4.⟧ anādariyaṃ paṭicca sūpaññeva bahuṃ bhuñjantassa dukkaṭaṃ -…pe…- 5. anādariyaṃ …
- **¿Están ahí?** No todas
- **Juntas:** «ekā paññatti ekena samuṭṭhānena» → **omite**; «samuṭṭhāti kāyato ca cittato ca» → **omite**; «samuṭṭhāti» → **omite**; «na vācato» → **omite**
- **Por separado:** «bhuñjantassa dukkaṭaṃ» → *bhuñjiṃsu tasmiṃ vatthusmiṃ*
- **Veredicto:** [ ] omite · [x] no omite · [ ] dudoso
- **Razón:** El …pe… cubre la fórmula «ekā paññatti … na vācato». Por separado no sale omisión, pero sí una lectura falsa (bhuñjiṃsu tasmiṃ vatthusmiṃ).


## Grupo B

### 21. AN 3.71 · Sᵉ · 20:264

- **Base:** … evaṃ vadehi nāhaṃ kvacani kassaci kiñcanatasmiṃ na ca mama kvacani **katthaci kiñcanatatthīti** jānanti kho panassa mātāpitaro ayaṃ amhākaṃ puttoti sopi jānāti ime …
- **Sᵉ:** … vadehi nāhaṃ kvacini kassaci kiñcanaṃ tasmiṃ na ca mama ⟦kvacini kismiñci kiñcanatthīti⟧ jānanti kho panassa mātāpitaro ayaṃ amhākaṃ puttoti sopi jānāti …
- **¿Están ahí?** No todas
- **Juntas:** «katthaci» → **omite**; «kiñcanatatthīti» → **omite**
- **Por separado:** «kvacani katthaci kiñcanatatthīti» → *kvacini kismiñci kiñcanatthīti*
- **Veredicto:** [ ] omite · [x] no omite · [ ] dudoso
- **Razón:** «kismiñci» está en el lugar de «katthaci», y «kiñcanatthīti» en el de «kiñcanatatthīti».

### 22. AN 7.70 · Sᵉ · 23:126

- **Base:** … sagāravo dhamme agāravo bhavissatīti netaṃ ṭhānaṃ vijjati yo so sāriputta **bhikkhu** satthari sagāravo dhammepi so sagāravo so vata sāriputta bhikkhu satthari …
- **Sᵉ:** … sagāravo dhamme agāravo bhavissatīti netaṃ ṭhānaṃ vijjati yo so ⟦sārīputta⟧ satthari sagāravo dhammepi so sagāravo …pe… so vata sārīputta …
- **¿Están ahí?** No todas
- **Juntas:** «sāriputta» → *sārīputta*; «bhikkhu» → **omite**
- **Por separado:** «sāriputta bhikkhu» → *sārīputta*
- **Veredicto:** [x] omite · [ ] no omite · [ ] dudoso
- **Razón:** En este miembro Sᵉ lee «yo so sārīputta satthari»; en los otros tres de la unidad sí pone «bhikkhu». Por separado la omisión queda dentro de una sustitución.

### 23. Bv 22 · Sᵉ · 33:523

- **Base:** … pabhāvatī nāma janikā sikhissāpi mahesino sattavassasahassāni agāraṃ ajjha so vasi **sucandako** giri vasabho tayo pāsādamuttamā catuvīsasahassāni nāriyo samalaṅkatā sabbakāmā nāma nārī …
- **Sᵉ:** … nāma janikā sikhissa ca mahesino. sattavassasahassāni agāraṃ ajjhāvasi so ⟦suvaḍḍhako⟧ giri nārīvāhano tayo pasādamuttamā. catuvīsatisahassāni nāriyo samalaṅkatā sabbakāmā nāma …
- **¿Están ahí?** No todas
- **Juntas:** «vasi» → *suvaḍḍhako*; «sucandako» → **omite**; «vasabho» → *nārīvāhano*
- **Por separado:** «vasi sucandako» → *suvaḍḍhako*; «vasabho» → *nārīvāhano*
- **Veredicto:** [ ] omite · [x] no omite · [ ] dudoso
- **Razón:** «suvaḍḍhako» está en el lugar de «sucandako»: otro nombre del palacio. «ajjha so vasi / ajjhāvasi so» es cambio de orden.

### 24. Iti 97 · Sᵉ · 25:304

- **Base:** … dukkaṭaṃ taṃ ve kalyāṇasīloti āhu bhikkhuṃ hirīmanaṃ yassa dhammā subhāvitā **satta** sambodhigāmino taṃ ve kalyāṇadhammoti āhu bhikkhuṃ anussadaṃ yo dukkhassa pajānāti …
- **Sᵉ:** … taṃ ve kalyāṇasīloti āhu bhikkhuṃ hirīmataṃ. yassa dhammā subhāvitā ⟦pattasambodhigāmino⟧ taṃ ve kalyāṇadhammoti āhu bhikkhuṃ anussadaṃ. yo dukkhassa pajānāti …
- **¿Están ahí?** No todas
- **Juntas:** «satta» → **omite**; «sambodhigāmino» → *pattasambodhigāmino*
- **Por separado:** «satta sambodhigāmino» → *pattasambodhigāmino*
- **Veredicto:** [ ] omite · [x] no omite · [ ] dudoso
- **Razón:** «pattasambodhigāmino» por «satta sambodhigāmino»: variante patta-/satta, no falta de palabra. Kᵉ y Eᵉ leen como Sᵉ.

### 25. SN 36.19 · Sᵉ · 18:280

- **Base:** … kāyena paṭisaṃvedeti yaṃ taṃ ariyā ācikkhanti upekkhako satimā sukhavihārīti tatiyaṃ **jhānaṃ** upasampajja viharati idaṃ kho ānanda etamhā sukhā aññaṃ sukhaṃ abhikkantatarañca …
- **Sᵉ:** … sukhañca kāyena paṭisaṃvedeti yantaṃ ariyā ācikkhanti upekkhako satimā sukhavihārīti ⟦tatiyajjhānaṃ⟧ upasampajja viharati. idaṃ kho ānanda etamhā sukhā aññaṃ sukhaṃ …
- **¿Están ahí?** No todas
- **Juntas:** «jhānaṃ» → **omite**
- **Por separado:** «tatiyaṃ jhānaṃ» → *tatiyajjhānaṃ*
- **Veredicto:** [ ] omite · [x] no omite · [ ] dudoso
- **Razón:** «tatiyajjhānaṃ» es el compuesto de «tatiyaṃ jhānaṃ».

### 26. Snp 4.16 · Sᵉ · 25:523

- **Base:** … so sammā dhammaṃ parivīmaṃsamāno ekodibhūto vihane tamaṃ soti sāriputtasuttaṃ soḷasamaṃ **niṭṭhitaṃ** niṭṭhito tassuddānaṃ kāmaṃ guhañca duṭṭhā ca suddhañca paramā jarā metteyyo …
- **Sᵉ:** … sammādhammaṃ parivīmaṃsamāno ekodibhūto vihane tamaṃ soti bhagavāti. sārīputtasuttaṃ soḷasamaṃ. ⟦aṭṭhakavaggo catuttho.⟧ tassuddānaṃ kāmaguhañca duṭṭhā ca suddhañca paramaṃ jarā metteyyo ca …
- **¿Están ahí?** No todas
- **Juntas:** «sāriputtasuttaṃ soḷasamaṃ» → *bhagavāti sārīputtasuttaṃ soḷasamaṃ*; «niṭṭhitaṃ» → **omite**; «niṭṭhito» → *aṭṭhakavaggo catuttho*; «kāmaṃ guhañca» → *kāmaguhañca*
- **Por separado:** «sāriputtasuttaṃ» → *bhagavāti sārīputtasuttaṃ*; «niṭṭhitaṃ niṭṭhito» → *aṭṭhakavaggo catuttho*; «kāmaṃ guhañca» → *kāmaguhañca*
- **Veredicto:** [x] omite · [ ] no omite · [ ] dudoso
- **Razón:** Colofón: Sᵉ termina el título en «soḷasamaṃ» y no lleva «niṭṭhitaṃ»; «aṭṭhakavaggo catuttho» es el colofón del vagga, no su sustituto.

### 27. Tha-ap 431 · Sᵉ · 33:40

- **Base:** … tamhi samaye tārayanto mahājanaṃ balañca vata me khīṇaṃ byādhinā paramena **taṃ** buddhaseṭṭhaṃ saritvāna puline thūpamuttamaṃ karitvā haṭṭhacittohaṃ sahatthena samokiriṃ soṇṇakiṅkaṇipupphāni udaggamanaso …
- **Sᵉ:** … tamhi samaye tārayanto mahājanaṃ. balañca vata me khīṇaṃ byādhinā ⟦paramenahaṃ⟧ buddhaseṭṭhaṃ saritvāna puḷine thūpamuttamaṃ. karitvā haṭṭhacittohaṃ sahasena samokiriṃ soṇṇakiṅkaṇipupphāni …
- **¿Están ahí?** No todas
- **Juntas:** «paramena» → *paramenahaṃ*; «taṃ» → **omite**; «puline» → *puḷine*
- **Por separado:** «paramena taṃ» → *paramenahaṃ*; «puline» → *puḷine*
- **Veredicto:** [ ] omite · [x] no omite · [ ] dudoso
- **Razón:** «paramenahaṃ» = paramena + ahaṃ: «ahaṃ» en el lugar de «taṃ».

### 28. Ja 284 · Kᵉ · Kh 58:169

- **Base:** … sirijātakaṃ yaṃ ussukā saṅgharanti alakkhikā bahuṃ dhanaṃ sippavanto asippā ca **lakkhivā** tāni bhuñjati sabbattha katapuññassa aticcaññeva pāṇino uppajjanti bahū bhogā appanāyatanesupi …
- **Kᵉ:** … yaṃ ussukkā saṅgharanti alakkhikā bahuṃ dhanaṃ sippavanto asippā ⟦vā lakkhikā⟧ tāni bhuñjare . sabbattha katapuññassa aticcaññeva pāṇino uppajjanti bahu …
- **¿Están ahí?** No todas
- **Juntas:** «ca» → *vā lakkhikā*; «lakkhivā» → **omite**; «bhuñjati» → *bhuñjare*
- **Por separado:** «ca lakkhivā» → *vā lakkhikā*; «bhuñjati» → *bhuñjare*
- **Veredicto:** [ ] omite · [x] no omite · [ ] dudoso
- **Razón:** «vā lakkhikā» por «ca lakkhivā», palabra por palabra.

### 29. SN 9.8 · Kᵉ · Kh 30:195

- **Base:** … kulagharaṇīsuttaṃ **ekaṃ samayaṃ aññataro bhikkhu kosalesu viharati aññatarasmiṃ vanasaṇḍe tena kho pana samayena so bhikkhu aññatarasmiṃ kule ativelaṃ ajjhogāḷhappatto viharati** atha kho yā tasmiṃ vanasaṇḍe adhivatthā devatā tassa bhikkhuno anukampikā …
- **Kᵉ:** … vanasaṃyuttassa ⟦kulagharaṇīsutte aññatarabhikkhubhāsanaṃ athakho⟧ yā tasmiṃ vanasaṇḍe adhivatthā devatā tassa bhikkhuno anukampikā atthakāmā …
- **¿Están ahí?** No todas
- **Juntas:** «ekaṃ» → **omite**; «samayaṃ» → **omite**; «aññataro bhikkhu kosalesu viharati aññatarasmiṃ vanasaṇḍe tena kho pana samayena so bhikkhu aññatarasmiṃ kule» → **omite**; «ativelaṃ» → **omite**; «ajjhogāḷhappatto viharati» → **omite**
- **Por separado:** «kulagharaṇīsuttaṃ ekaṃ samayaṃ aññataro bhikkhu kosalesu viharati aññatarasmiṃ vanasaṇḍe tena kho pana samayena so bhikkhu aññatarasmiṃ kule ativelaṃ […]» → *vanasaṃyuttassa kulagharaṇīsutte aññatarabhikkhubhāsanaṃ*
- **Veredicto:** [ ] omite · [x] no omite · [ ] dudoso
- **Razón:** El pasaje está impreso en Kᵉ, vol. 30, p. 194. La unidad de Kᵉ empieza por error en la p. 195, y el encabezado de esa página (vanasaṃyuttassa kulagharaṇīsutte aññatarabhikkhubhāsanaṃ) entró como lectura.

### 30. Tha-ap 415 · Kᵉ · Kh 75:18

- **Base:** … asaṅkhiyaṃ tassa kammanissandena pupphānaṃ pūjanāya ca sīsaṃnhāto cayaṃ poso pupphamākaṅkhate **yadi** puññakammena saṃyuttaṃ purato pātubhavissati yaṃ yaṃ icchati kāmehi taṃ taṃ …
- **Kᵉ:** … nissando pupphānaṃ pūjanāya so . sāyaṃ pāto cayaṃ poso ⟦pupphehi maṃ achādayi⟧ puññakammena saṃyutto purato pātubhavissati . yaṃ yaṃ icchati kāmehi …
- **¿Están ahí?** No todas
- **Juntas:** «yadi» → **omite**; «saṃyuttaṃ» → *saṃyutto*
- **Por separado:** «pupphamākaṅkhate yadi» → *pupphehi maṃ achādayi*; «saṃyuttaṃ» → *saṃyutto*
- **Veredicto:** [ ] omite · [x] no omite · [ ] dudoso
- **Razón:** Otro texto para el mismo final de verso: «pupphehi maṃ achādayi» por «pupphamākaṅkhate yadi».

### 31. Tha-ap 42 · Kᵉ · Kh 72:205

- **Base:** … mama dvāraṃ kapparukkho patiṭṭhati ahañca parisā ceva ye keci mama **vassitā** tamhā dussaṃ gahetvāna nivāsema mayaṃ sadā catunnavutito kappe yaṃ rukkhaṃ …
- **Kᵉ:** … dvāre kapparukkho patiṭṭhati . ahañca parisā ceva ye keci ⟦samavassikā⟧ tamhā dussaṃ gahetvāna nivāsema mayaṃ tadā . catunnavute ito …
- **¿Están ahí?** No todas
- **Juntas:** «mama» → *samavassikā*; «vassitā» → **omite**
- **Por separado:** «mama vassitā» → *samavassikā*
- **Veredicto:** [ ] omite · [x] no omite · [ ] dudoso
- **Razón:** «samavassikā» ocupa el lugar de «mama vassitā».

### 32. Vin VI.105 · Kᵉ · Kh 10:89

- **Base:** … vinaye kho pana ṭhito hoti asaṃhīro paṭibalo hoti ubho atthapaccatthike **assāsetuṃ** saññāpetuṃ nijjhāpetuṃ pekkhetuṃ pasādetuṃ adhikaraṇasamuppādavūpasamanakusalo hoti adhikaraṇaṃ jānāti adhikaraṇasamudayaṃ jānāti …
- **Kᵉ:** … vinaye kho pana ṭhito hoti asaṃhiro paṭibalo hoti ubho ⟦atthappaccatthike⟧ saññāpetuṃ nijjhāpetuṃ pekkhetuṃ passituṃ pasādetuṃ adhikaraṇasamuppādaṃ vūpasametuṃ kusalo hoti …
- **¿Están ahí?** No todas
- **Juntas:** «atthapaccatthike» → *atthappaccatthike*; «assāsetuṃ» → **omite**; «pekkhetuṃ» → *pekkhetuṃ passituṃ*
- **Por separado:** «atthapaccatthike assāsetuṃ» → *atthappaccatthike*; «pekkhetuṃ» → *pekkhetuṃ passituṃ*
- **Veredicto:** [x] omite · [ ] no omite · [ ] dudoso
- **Razón:** La serie de Kᵉ empieza en «saññāpetuṃ»; falta «assāsetuṃ». Por separado la omisión queda dentro de una sustitución.

### 33. Vin VI.25 · Kᵉ · Kh 9:104

- **Base:** … ākaṅkhamānacatukkaṃ **pañcahi** bhikkhave aṅgehi samannāgatassa bhikkhuno ākaṅkhamāno saṅgho paṭisāraṇīyakammaṃ kareyya gihīnaṃ alābhāya …
- **Kᵉ:** … pañcahaṅgehi ⟦—⟧ bhikkhave samannāgatassa bhikkhuno ākaṅkhamāno saṅgho paṭisāraṇīyakammaṃ kareyya gihīnaṃ alābhāya …
- **¿Están ahí?** No todas
- **Juntas:** «ākaṅkhamānacatukkaṃ» → *pañcahaṅgehi*; «pañcahi» → **omite**; «aṅgehi» → **omite**
- **Por separado:** «ākaṅkhamānacatukkaṃ pañcahi» → *pañcahaṅgehi*; «aṅgehi» → **omite**
- **Veredicto:** [ ] omite · [x] no omite · [ ] dudoso
- **Razón:** «pañcahaṅgehi» = pañcahi + aṅgehi, con «bhikkhave» detrás. Lo que falta en Kᵉ es el título «ākaṅkhamānacatukkaṃ». Por separado sigue dando «aṅgehi» por omitido.

### 34. Vin VII.35 · Kᵉ · Kh 11:45

- **Base:** … pana gihīnaṃ āroceyyāma nāssassa manāpaṃ yaṃ kho panassa amanāpaṃ kathaṃ **naṃ** mayaṃ tena samudācareyyāma sammannati kho pana cīvarapiṇḍapātasenāsanagilānappaccayabhesajjaparikkhārena yaṃ tumo karissati …
- **Kᵉ:** … pana gihīnaṃ āroceyyāma nāssassa manāpaṃ yaṃ kho panassa amanāpaṃ ⟦kathantaṃ mayantena⟧ samudācareyyāma sammannati kho pana cīvarapiṇḍapātasenāsanagilānappaccayabhesajjaparikkhārena yaṃ tumo karissati tumo …
- **¿Están ahí?** No todas
- **Juntas:** «kathaṃ» → *kathantaṃ*; «naṃ» → **omite**
- **Por separado:** «kathaṃ naṃ» → *kathantaṃ*
- **Veredicto:** [ ] omite · [x] no omite · [ ] dudoso
- **Razón:** «kathantaṃ» = kathaṃ + taṃ: «taṃ» en el lugar de «naṃ».

### 35. AN 5.87 · Cᵉ · an-5-2:182

- **Base:** … hoti sutadharo sutasannicayo ye te dhammā ādikalyāṇā majjhekalyāṇā pariyosānakalyāṇā sātthaṃ **sabyañjanaṃ** kevalaparipuṇṇaṃ parisuddhaṃ brahmacariyaṃ abhivadanti tathārūpāssa dhammā bahussutā honti dhātā vacasā …
- **Cᵉ:** … hoti sutadharo sutasannicayo, ye te dhammā ādikalyāṇā majjhekalyāṇā pariyosānakalyāṇā ⟦sātthā savyañjanā⟧ kevalaparipuṇṇaṃ parisuddhaṃ brahmacariyaṃ abhivadanti, tathārūpāssa dhammā bahussutā honti dhatā …
- **¿Están ahí?** No todas
- **Juntas:** «sātthaṃ» → *sātthā savyañjanā*; «sabyañjanaṃ» → **omite**
- **Por separado:** «sātthaṃ sabyañjanaṃ» → *sātthā savyañjanā*
- **Veredicto:** [ ] omite · [x] no omite · [ ] dudoso
- **Razón:** «sātthā savyañjanā» por «sātthaṃ sabyañjanaṃ»: las mismas dos palabras, en otra forma.

### 36. AN 7.10 · Cᵉ · an-7:284

- **Base:** … diṭṭhisaṃyojanaṃ vicikicchāsaṃyojanaṃ mānasaṃyojanaṃ issāsaṃyojanaṃ macchariyasaṃyojanaṃ imāni kho bhikkhave satta saṃyojanānīti **dasamaṃ tassuddānaṃ dve piyāni** balaṃ dhanaṃ saṅkhittañceva vitthataṃ uggaṃ saṃyojanañceva pahānaṃ macchariyena cāti …
- **Cᵉ:** … hiridhanaṃ, ottappadhanaṃ, sutadhanaṃ, cāgadhanaṃ, paññādhanaṃ. imāni kho bhikkhave, satta ⟦dhanānīti. 5. saddhādhanaṃ sīladhanaṃ hiri ottappiyaṃ⟧ dhanaṃ sutadhanaṃ ca cāgo ca paññā ve sattamaṃ dhanaṃ. …
- **¿Están ahí?** No todas
- **Juntas:** «dasamaṃ» → **omite**; «tassuddānaṃ» → **omite**; «dve» → **omite**; «piyāni» → **omite**
- **Por separado:** sin diferencia con la base
- **Veredicto:** [ ] omite · [ ] no omite · [x] dudoso
- **Razón:** La unidad de Cᵉ contiene los suttas 1 a 6 del vagga, el último incompleto, y no llega al sutta correspondiente. Sin ese texto no se puede afirmar una omisión.

### 37. SN 48.41 · Cᵉ · sn-5-4:384

- **Base:** … jarādhammasuttaṃ evaṃ **me sutaṃ** ekaṃ samayaṃ bhagavā sāvatthiyaṃ viharati pubbārāme migāramātupāsāde tena kho pana …
- **Cᵉ:** … 5. ⟦jarāvaggo 4. 5. 1. jarāsuttaṃ 1725.⟧ ekaṃ samayaṃ bhagavā sāvatthiyaṃ viharati pubbārāme migāramātupāsāde. tena kho …
- **¿Están ahí?** No todas
- **Juntas:** «evaṃ» → *jarāsuttaṃ*; «me sutaṃ» → **omite**
- **Por separado:** «jarādhammasuttaṃ evaṃ me sutaṃ» → *jarāvaggo jarāsuttaṃ*
- **Veredicto:** [x] omite · [ ] no omite · [ ] dudoso
- **Razón:** Cᵉ empieza en «ekaṃ samayaṃ». Falta la fórmula entera, también «evaṃ», que el cotejo conjunto empareja mal con «jarāsuttaṃ».

### 38. Vin II.62 · Cᵉ · vp-pct:208

- **Base:** … upanetha piṇḍāya carissāmāti te evamāhaṃsu idheva bhante bhuñjathāti bhikkhū kukkuccāyantā **na** paṭiggaṇhanti paṭikkhittaṃ bhagavatā gaṇabhojananti bhagavato etamatthaṃ ārocesuṃ anujānāmi bhikkhave nāvābhiruhanasamaye …
- **Cᵉ:** … piṇḍāya carissāmāti. te evamāhaṃsu idheva bhante bhuñjathāti. bhikkhū kukkuccāyantā ⟦napatigaṇhanti,⟧ paṭikkhittaṃ bhagavatā gaṇabhojananti bhagavato etamatthaṃ ārocesuṃ. -…pe…- anujānāmi bhikkhave …
- **¿Están ahí?** No todas
- **Juntas:** «na» → **omite**; «paṭiggaṇhanti» → *napatigaṇhanti*
- **Por separado:** «na paṭiggaṇhanti» → *napatigaṇhanti*
- **Veredicto:** [ ] omite · [x] no omite · [ ] dudoso
- **Razón:** «napatigaṇhanti» = na + paṭiggaṇhanti, escrito junto.

### 39. Vin IV.6 · Cᵉ · vp-mv:22

- **Base:** … udapādi vijjā udapādi āloko udapādi taṃ kho panidaṃ dukkhasamudayaṃ ariyasaccaṃ **pahīnanti** me bhikkhave pubbe ananussutesu dhammesu cakkhuṃ udapādi ñāṇaṃ udapādi paññā …
- **Cᵉ:** … udapādi. ñāṇaṃ udapādi. paññā udapādi. vijjā udapādi. āloko udapādi. ⟦18.⟧ idaṃ dukkhanirodhaṃ ariyasaccanti me bhikkhave pubbe ananussutesu dhammesu cakkhuṃ …
- **¿Están ahí?** No todas
- **Juntas:** «pubbe ananussutesu dhammesu cakkhuṃ udapādi ñāṇaṃ udapādi paññā udapādi vijjā udapādi āloko udapādi taṃ kho panidaṃ dukkhasamudayaṃ ariyasaccaṃ» → *pahīṇanti*; «pahīnanti» → **omite**
- **Por separado:** «pubbe ananussutesu dhammesu cakkhuṃ udapādi ñāṇaṃ udapādi paññā udapādi vijjā udapādi āloko udapādi taṃ kho panidaṃ dukkhasamudayaṃ ariyasaccaṃ […]» → *pahīṇanti*
- **Veredicto:** [ ] omite · [x] no omite · [ ] dudoso
- **Razón:** «pahīṇanti» está, con ṇ; lo anterior va cubierto por …pe…. Los dos cotejos lo emparejan mal.

### 40. Vin VII.72 · Cᵉ · vp-cv-8:566

- **Base:** … kappati āvāsakappo kappati anumatikappo kappati āciṇṇakappo kappati amathitakappo kappati jaḷogiṃ **pātuṃ** kappati adasakaṃ nisīdanaṃ kappati jātarūparajatanti tena kho pana samayena āyasmā …
- **Cᵉ:** … kappati āvāsakappo. kappati anumatikappo. kappati āciṇṇakappo. kappati amathitakappo. kappati ⟦jalogipātuṃ,⟧ kappati adasakaṃ nisīdanaṃ. kappati jātarūparajatanti. 2. tena kho pana …
- **¿Están ahí?** No todas
- **Juntas:** «jaḷogiṃ» → *jalogipātuṃ*; «pātuṃ» → **omite**
- **Por separado:** «jaḷogiṃ pātuṃ» → *jalogipātuṃ*
- **Veredicto:** [ ] omite · [x] no omite · [ ] dudoso
- **Razón:** «jalogipātuṃ» es «jaḷogiṃ pātuṃ» escrito como compuesto.
