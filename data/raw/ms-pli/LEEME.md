# El Mahāsaṅgīti (SuttaCentral), los cuatro nikāyas, el Sutta Nipāta y el Thag/Thig

Copia del texto raíz pāli del **Mahāsaṅgīti** de SuttaCentral (`root/pli/ms/sutta/{dn,mn,sn,an}`)
y de su maqueta (`html/pli/ms/sutta/…`), sacada el 2026-10-15 de la copia local de
`bilara-data` en `~/Code/Software/suttacentral/server/sc-data/sc_bilara_data`
(commit `632772577cb7e13abd078f59a94b5f7eec1b24f6`, 2026-05-04 10:40:08 +0000). Solo se copia; no se edita.

**Licencia: CC0 (dominio público)** — dicho por Jorge el 2026-10-15; el `LICENSE.md` de
SuttaCentral va al lado (`LICENSE-suttacentral.md`).

Se lee solo por `ms.py`. Para qué se usa: quinto testigo del cotejo (Jorge, 2026-10-15:
«integrarlo como testigo sería óptimo, y creo que es necesario»). Las notas de variantes
de SuttaCentral (`variant/pli/ms`) NO se copian: son en su mayoría el aparato de la VRI
recodificado, y usarlas sería triangulación.

## El Theragāthā y la Therīgāthā (2026-10-18)

`root/kn/thag` y `root/kn/thig` son `root/pli/ms/sutta/kn/thag` y `…/thig` de la misma
copia de `bilara-data` y el mismo commit (`632772577cb7e13abd078f59a94b5f7eec1b24f6`):
**264 archivos de texto y 264 de maqueta** para el Thag, **73 y 73** para el Thig, con
sus `html/kn/thag` y `html/kn/thig`. Jorge (2026-10-18): «Si Mahasangiti debe ir» — el
quinto testigo entra en el cotejo de los dos libros. La copia pasa de 6.826 a **7.500
archivos**; `ms.archivos()` ve 3.823 unidades (antes 3.486). No se copian las notas de
variantes (`variant/pli/ms`), por la misma razón que en los cuatro nikāyas.

## El Sutta Nipāta (2026-10-16)

`root/snp` y `html/snp` son `root/pli/ms/sutta/kn/snp` y `html/pli/ms/sutta/kn/snp` de la
misma copia de `bilara-data` y el mismo commit (`632772577cb7e13abd078f59a94b5f7eec1b24f6`):
73 archivos de texto y 73 de maqueta, `snp1.1`–`snp5.19`. Jorge: «habilita el sutta
nipata de otras ediciones», solo para lectura de momento; del Khuddaka, solo este libro.

## El Dhammapada (2026-10-23)

`root/kn/dhp` y `html/kn/dhp` son `root/pli/ms/sutta/kn/dhp` y `html/pli/ms/sutta/kn/dhp` de la
misma copia de `bilara-data` y el mismo commit (`632772577cb7e13abd078f59a94b5f7eec1b24f6`):
**26 archivos de texto y 26 de maqueta**, uno por vagga (`dhp1-20`, `dhp21-32`, …, `dhp383-423`).
Jorge (2026-10-23): «añade Dhammapada a la colación y a la generación de xml». Aquí los segmentos
se llaman `dhp<verso>:<línea>` (una línea por pāda: `dhp1:1`…`dhp1:6`), y `dhp<verso>:0` es el título
de la historia de cada verso (`Maṭṭhakuṇḍalīvatthu`). No se copian las notas de variantes
(`variant/pli/ms`), por la misma razón que en los otros libros.

## El Khuddakapāṭha (2026-10-24)

`root/kn/kp` y `html/kn/kp` son `root/pli/ms/sutta/kn/kp` y `html/pli/ms/sutta/kn/kp` de la
misma copia de `bilara-data` y el mismo commit (`632772577cb7e13abd078f59a94b5f7eec1b24f6`,
comprobado ese día): **9 archivos de texto y 9 de maqueta**, `kp1`–`kp9`, copiados byte a
byte (`diff -r` sin diferencias). Jorge (2026-10-24): «Primero descarga lo que falta de
mahasangiti», para cotejar el Khuddakapāṭha con cinco testigos. `ms.archivos()` pasa de
3.849 a 3.858 unidades. No se copian las notas de variantes (`variant/pli/ms`), por la
misma razón que en los otros libros. Del Khuddaka quedan sin copiar Bv, Cnd, Cp, Iti, Ja,
Mnd, Ps, Pv, Tha-ap, Thī-ap, Ud y Vv (y Mil, Ne, Pe, que SuttaCentral pone en `kn`).

## El Vinaya (2026-10-31)

`root/vin` y `html/vin` son `root/pli/ms/vinaya` y `html/pli/ms/vinaya` de la misma copia de
`bilara-data` y el mismo commit (`632772577cb7e13abd078f59a94b5f7eec1b24f6`, comprobado ese día),
copiados byte a byte (`diff -r` sin diferencias): **422 archivos de texto y 420 de maqueta** —
Bhikkhuvibhaṅga (`pli-tv-bu-vb-…`, 221), Bhikkhunīvibhaṅga (`pli-tv-bi-vb-…`, 126), Khandhaka
(`pli-tv-kd1`–`kd22`), Parivāra (`pli-tv-pvr…`, 51) y los dos Pātimokkha (`pli-tv-bu-pm`,
`pli-tv-bi-pm`, que no son de los cinco libros de la VRI). Jorge (2026-10-31): «Sí, traerlo»,
como quinto testigo del Vinaya. `ms.archivos()` pasa a 6.186 unidades. No se copian las notas de
variantes (`variant/pli/ms`), por la misma razón que en los otros libros.

## El Abhidhamma (2026-11-01)

`root/abh` y `html/abh` son `root/pli/ms/abhidhamma` y `html/pli/ms/abhidhamma` de la misma copia
de `bilara-data` y el mismo commit (`632772577cb7e13abd078f59a94b5f7eec1b24f6`), copiados byte a
byte: los siete libros (`ds`, `vb`, `dt`, `pp`, `kv`, `ya`, `patthana`), **1.102 archivos** entre
texto y maqueta. Traídos en el trabajo autónomo del Abhidhamma (Jorge, 2026-11-01: «realiza la
misma labor autónoma que hiciste con el vinaya, pero con el Abhidhamma»), como quinto testigo,
igual que el Vinaya. No se copian las notas de variantes (`variant/pli/ms`), por la misma razón
que en los otros libros.

## Las referencias del Abhidhamma y el Vinaya (2026-12-10)

`reference/abh` y `reference/vin` son `reference/pli/ms/abhidhamma` y `reference/pli/ms/vinaya` de
la misma copia de `bilara-data` y el mismo commit (`632772577cb7e13abd078f59a94b5f7eec1b24f6`),
copiados byte a byte (`diff -r` sin diferencias, comprobado el 2026-12-11): **1.102 archivos** del
Abhidhamma y **419** del Vinaya. Cada archivo da, por segmento, las referencias de otras ediciones
impresas; de ellas se lee solo `syaV.P`, la página P del volumen V de la edición tailandesa de 1927,
que es nuestro Sᵉ. Jorge (2026-12-10): «sugiero alinear usando el número de página alterado»;
`ms.by_pages` toma el Mᵉ de las 25 unidades de `MS_BY_PAGES` (en `alignment/collate.py`) desde la
página de Sᵉ donde empieza la unidad hasta aquella donde empieza la siguiente. Las referencias del
Sutta (`reference/pli/ms/sutta`) no se copiaron.
