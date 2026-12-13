# Pendientes

## Sandhi (`src/foureditions/alignment/sandhi.py`, `research/sandhi/`)

Criterio vigente (2026-12-13): es convención solo lo que una regla de Geiger (§§ 66–74) o una
equivalencia aprobada deriva exactamente; todo lo demás es variante y entra al aparato
(compuesto frente a frase, grafía, partículas).

- **Dos sandhi distintos de una misma frase.** «sādiyissanti nāgate» / «sādiyissantyanāgate»:
  las dos salen de «sādiyissanti anāgate». El módulo no lo reconoce porque espera que un lado
  tenga las palabras sin unir. Se haría reconstruyendo la vocal elidida cuando la palabra
  resultante está en la DPD («nāgate» → «anāgate») y comprobando con las reglas que los dos lados
  salen de las mismas palabras. Descartado por ahora (2026-12-13): caro para lo que resuelve
  (estimado 2 de cada 30 casos de una muestra de los 1.257 sin decidir).
- **Consonante doblada tras elisión, fuera de pa- y su** (§ 74.1 solo da esos):
  «dussehi chādayeyyahaṃ» / «dussehacchādayeyyahaṃ», «nevadassanena nabhāvanāya» /
  «nevadassanennabhāvanāya». Necesita criterio de Jorge.
- **Formas paralelas (§ 66.1)**: eva/yeva/va/ñeva, iva/viya/va, api/pi, idāni/dāni. Hecho y
  apagado (`'sideforms'` fuera de `RULES`); resuelve 6 casos. Necesita aprobación.
- **n de enlace (§ 73.6)**: apagada; en 18 casos mezcla desinencias distintas (suttake /
  suttakena ahaṃ) con disvā / disvāna. Necesita criterio sobre las formas en -tvāna.
- **Convención por distancia 0 tras normalizar** (vocal de juntura acortada, ṃ → m, ṃ final
  caída, nasal asimilada, forma de tema, vocales repetidas): unos 1.970 casos, solo medido
  (scripts de la sesión, no en el motor). Antes de llevarlo al motor: revisar una muestra; hay
  al menos un falso positivo («adhipatipaccaye» / «adhipatipaccayaṃ», flexiones distintas).
- **El separador de sandhi** (`/home/jorge/Code/sandhisplitter`) podría proponer divisiones de
  formas unidas largas, a verificar con las reglas; su fiabilidad en estos casos no está medida.
- **`phrase_sandhi` sin DPD falla en silencio**: si falta `data/dpd/dpd.db`, todo compuesto pasa
  por convención. Debería detenerse con un error.
