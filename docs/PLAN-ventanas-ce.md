# Las ventanas de Cᵉ, alineadas con Bᵉ

Encargo (Jorge, 2026-12-25): «lograr la alineación completa y precisa entre las ventanas de Ce y Be. Usa Cython.
Puedes usar o crear datos preprocesados».

**Ventana**: el trozo de Cᵉ que se coteja con cada unidad de la base.

## Qué fallaba

La regla general busca cada ventana por separado: página de la tabla, anclas, títulos. Donde dos suttas vecinos dicen
lo mismo no tiene con qué elegir, y la ventana podía traer el sutta de al lado (SN 22.14 se cotejaba con el texto de
SN 22.12: «anattā» → «aniccaṃ»), quedarse corta (Yam II.5: 36.783 palabras de Cᵉ para 52.969 de la base) o llevar
además a los vecinos.

## Qué se hace

`alignment/ce_windows_build.py` alinea, libro a libro, todas las palabras de Bᵉ con todas las de Cᵉ
(`accelerators/books_fast.pyx`, en Cython). El orden del libro decide entre pasajes iguales. Cada frontera cae entre la
última palabra emparejada con una unidad y la primera emparejada con la siguiente; lo que Cᵉ tiene en medio y Bᵉ no
va por lo que es:

- los colofones y el uddāna cierran;
- el título abre su unidad, o la cierra en los libros que lo imprimen al final (Thag, Thig, Vv…);
- el título de una sección va con una unidad solo si la base lo pone allí con el mismo nombre; si no, con ninguna
  (`docs/PLAN-localizacion.md`, regla 5);
- la portada de un volumen abre lo que sigue.

El resultado es `data/units/ce-ventanas.json`: una línea por unidad, con la hoja y el orden de su primera y su última
palabra. El cotejo lo lee y corta ahí; no busca ni estima nada.

Lo que la regla no resuelve se leyó y está, con su motivo, en `editorial/cotejo/ce-ventanas-excepciones.json`: 24
unidades (tres vienen de las ventanas del Vinaya leídas a mano el 2026-12-23). Las más llamativas, Ja 541–547: Cᵉ imprime el Mahānipāta en otro orden.

**Salvaguardas.** Junto a cada lugar se guardan tres palabras: si una corrección de Cᵉ las mueve, esa fila no se usa,
la unidad vuelve a la regla general y el informe lo cuenta. El archivo entra en las huellas del cotejo.
`FOUREDITIONS_CE_WINDOWS=0` apaga todo y da el resultado anterior.

    python -m foureditions.alignment.ce_windows_build --write     # minuto y medio
    python -m foureditions.alignment.ce_windows_build --check

## Alcance

Las 5.982 unidades que se cotejan con Cᵉ por el camino general tienen ventana. Fuera quedan las 733 en cuarentena, el
Paṭṭhāna (tiene la suya) y el Milindapañha (Cᵉ no lo trae).

Desde el 2026-12-29 salen de la cuarentena 399 unidades (`docs/units.md`), y las ventanas son 6.381. Las 5.982 de antes no cambian.

## Resultado, medido en memoria sobre las 5.982 unidades

| | Antes | Ahora |
|---|---|---|
| Unidades con los mismos límites | | 5.222 |
| Palabras de Cᵉ en ninguna ventana (sin contar la cuarentena) | 25.245 | 4.806 |
| Palabras de Cᵉ en dos ventanas a la vez | 29.156 | 1.467 |
| Palabras en que Cᵉ consta igual que la base | 2.029.141 | 2.044.580 |
| Lecturas de Cᵉ antes de los filtros | 103.560 | 103.837 (salen 654, entran 931) |
| Lecturas de las otras ediciones | 219.719 | 219.656 (salen 247, entran 184) |
| Unidades en que Cᵉ no pasa la puerta | 0 | 0 |

- De las fronteras, 10.999 no se mueven, en 456 solo cambian títulos y en 509 cambia texto.
- De las 4.806 palabras sin ventana, 4.361 son texto que la tabla de unidades no asigna a ninguna, tampoco en la base: el
  comienzo del Cūḷaniddesa, el del Parivāra y la «nidānagāthā» del Theragāthā (32 palabras). Las otras 445 son los
  nombramientos que Cᵉ imprime enteros antes de Vin VII.26 y la base abrevia: la ventana leída a mano toma solo el último.
- Las repetidas son unidades que se solapan en la propia tabla: Thig 3.8/3.9, 8.2/9.1, 12.2/13.2 y AN 10.199/10.199-210.

**Comprobaciones.** Las fronteras que cambiaban de texto sin que un título impreso lo confirmara se leyeron una a una.
Aparte, sin usar el alineador, se compararon las primeras y las últimas palabras de cada ventana con las de su unidad: de
11.964 extremos, 8 daban sospecha; leídos, los 8 están bien. El programa en Cython y su referencia en Python dan lo mismo
en 400 casos al azar. Apagado el interruptor, 100 unidades de muestra dan los límites de antes.

## Lo que se vio de paso

- La excepción manual de SN 38.2 en Cᵉ (`WINDOW_EXCEPTIONS`) cuenta las palabras de la hoja sin los títulos y, desde que
  los títulos entran, empieza 8 palabras antes del sutta y acaba 10 antes de su final. La ventana preparada la sustituye.
- El texto de la base de AN 1.600-611 tiene solo los dos primeros suttas (16 palabras); la ventana de Cᵉ, también.
- SN 48.64: la ventana anterior tapaba una omisión real de Cᵉ (el segundo párrafo del sutta).

## Pruebas

Batería completa del 2026-12-25 sobre `3c7f5b39`: 1.421 pasan, 6 se omiten, 1 falla como se espera y 6 fallan. Las seis
eran de la tabla: títulos de sección que no son de la unidad (3) y ventanas del Vinaya ya leídas a mano (3). Al
corregirlo salió otro fallo que ninguna prueba vigilaba: 7 jātakas cuyo título de cierre quedaba con el siguiente (Ja 23,
129, 266, 267, 285, 321, 457). Corregido todo, pasan enteros los cuatro archivos que miran los bordes y las ventanas
(`test_bounds`, `test_bounds_settle`, `test_ce_windows`, `test_engine`). La batería no se ha repetido.

La comprobación de los 11.964 extremos se hizo antes de esta corrección y no se ha repetido.

## Sin hacer

- La regeneración completa con su comparación nota a nota y la publicación.
