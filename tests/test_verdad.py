#!/usr/bin/env python3
"""Tests of the ground-truth ledger format (harness phase 1).

No apparatus judgment yet: require the truth-recording structure to express
its intended claims, especially **coordinate conversion identical to the
production pipeline**, not a parallel convention.
"""
from pathlib import Path as _WorkspacePath
from foureditions.config.runtime import workspace_root, project_path, module_file, code_files
import collections
import os

import pytest

import collate
import foureditions.verification.ground_truth as v

CORPUS = os.path.exists(project_path('vri-xml')) and os.path.exists(project_path('foureditions.tsv'))

BASE = ('evaṃ me sutaṃ ekaṃ samayaṃ bhagavā sāvatthiyaṃ viharati jetavane '
        'anāthapiṇḍikassa ārāme')


def handmade_book():
    """A manually written ledger with twelve types, without fabrication."""
    return v.Book(
        unit='fabricada',
        base=BASE,
        witnesses={'Se': BASE, 'Ee': BASE, 'Ce': BASE},
        semilla=1,
        alterations=(
            v.Alteration('Se', 'respelling', 6, 7, 'sāvatthiyā', 'entrada'),
            v.Alteration('Se', 'omision', 8, 10, '', 'entrada'),
            v.Alteration('Ee', 'abreviacion', 3, 6, '', 'abbr',
                         declare=(('peyyāla', 1),)),
            v.Alteration('Ee', 'division', 6, 7, 'sāvat thiyaṃ', 'nada',
                         declare=(('divisiones unidas', 1),)),
            v.Alteration('Ee', 'sandhi', 8, 9, 'jetavaneva', 'nada',
                         declare=(('sandhi externo', 1),)),
            v.Alteration('Ce', 'iniciales', 0, 3, 'e m s', 'nada',
                         declare=(('abreviatura', 1),)),
            v.Alteration('Ce', 'transposicion', 3, 5, 'samayaṃ ekaṃ', 'nada',
                         declare=(('transpone', 2),)),
            v.Alteration('Ce', 'insercion', 10, 11, 'ārāme aññataro', 'nada'),
            # Three PLAN-divisiones.md phase-1 types, each at a position free in its
            # OWN witness (`review` checks overlap within witnesses, not between them;
            # three distinct witnesses may therefore modify different words
            # without overlapping their existing alterations).
            v.Alteration('Se', 'division_vocal', 10, 11, 'āra āme', 'nada',
                         declare=(('divisiones unidas', 1),)),
            v.Alteration('Ee', 'division_geminada', 9, 10,
                         'anāthapiṇḍika sa', 'nada',
                         declare=(('divisiones unidas', 1),)),
            v.Alteration('Ce', 'division_variante', 6, 7,
                         'sa hāvatthiyaṃ', 'entrada'),
        ))


# ------------------------------------------------- coordinates
def test_la_posicion_es_la_que_emite_el_camino_de_produccion():
    """**Decision 2's decisive test.** Ledger spans are zero-based half-open;
    apparatus positions are one-based INCLUSIVE endpoints. Compare
    `Alteracion.position` with actual production, not another handwritten
    subtraction, the error that reduced `testimony` accuracy to 1 %.
    """
    witness = BASE.replace('sāvatthiyaṃ', 'sāvatthiyā')
    a = v.Alteration('Se', 'respelling', 6, 7, 'sāvatthiyā', 'entrada')
    vs = collate.variantes({'vri': BASE, 'se': witness}, {})
    assert len(vs) == 1
    assert vs[0].position == a.position, 'el libro y el aparato no cuentan igual'
    assert vs[0].readings['Se'] == a.lectura


def test_un_tramo_de_varias_palabras_tambien_cuadra():
    """Also test multiple words, exposing incorrectly placed subtraction."""
    witness = BASE.replace('viharati jetavane ', '')
    a = v.Alteration('Se', 'omision', 7, 9, '', 'entrada', note='dos palabras')
    vs = collate.variantes({'vri': BASE, 'se': witness}, {})
    assert [x.position for x in vs] == [a.position]
    assert a.words == 2


# ------------------------------------------------- format
def test_el_libro_expresa_todos_los_tipos_que_se_escriben_a_mano():
    """Three types are not handwritten: fabrication adds boundary `sobrante`;
    `everywhere` needs repeated words absent from eleven-word text;
    `foreign_book` creates an entire unrelated witness, not a span alteration.
    Four PLAN-collate-norma.md types use `fabricate(..., norma=True)`, tested
    by `test_la_norma_fabrica_lo_que_collate_hoy_tira`."""
    lib = handmade_book()
    assert ({a.tipo for a in lib.alterations}
            == set(v.TYPES) - {'sobrante', 'everywhere', 'ajeno', 'adicion',
                               'completa', 'partida', 'sobrante_pegado',
                               # derived by Geiger's rules from the base, not handwritten
                               'sandhi_geiger'})
    assert lib.expected_items('nada'), 'la ausencia esperada tiene que poder decirse'
    assert len(lib.de('Ce')) == 4
    assert [a.desde for a in lib.de('Ee')] == [3, 6, 8, 9], 'de() no ordena'


def test_ida_y_vuelta_por_json():
    """Exact round trip, like `gaia`: persistence and restoration are required
    to compare code versions."""
    lib = handmade_book()
    otro = v.of_json(v.to_json(lib))
    assert otro == lib
    assert v.to_json(otro) == v.to_json(lib)


# ------------------------------------------------- effective validation
def test_un_libro_bien_formado_no_tiene_reproches():
    assert v.review(handmade_book()) == ()


def test_la_validacion_caza_lo_que_produciria_un_veredicto_sin_sentido():
    """Malformed ledgers yield plausible verdicts, not errors; validate before
    fabricating any text."""
    def con(alt):
        return v.review(v.Book('x', BASE, {'Se': BASE}, (alt,)))

    assert con(v.Alteration('Se', 'respelling', 6, 99, 'x')), 'tramo fuera de la base'
    assert con(v.Alteration('Se', 'inventado', 0, 1, 'x')), 'tipo desconocido'
    assert con(v.Alteration('Se', 'respelling', 0, 1, 'x', 'quizá')), 'espera desconocida'
    assert con(v.Alteration('Se', 'respelling', 0, 1, '', 'entrada')), 'entrada sin lectura'
    # empty omission IS data and must pass
    assert not con(v.Alteration('Se', 'omision', 0, 1, '', 'entrada'))
    assert con(v.Alteration('Ee', 'respelling', 0, 1, 'x')), 'testigo que no está'
    assert con(v.Alteration('Se', 'respelling', 3, 3, 'x')), 'tramo vacío'
    # two overlapping alterations
    lib = v.Book('x', BASE, {'Se': BASE},
                  (v.Alteration('Se', 'respelling', 2, 5, 'x'),
                   v.Alteration('Se', 'omision', 4, 6, '', 'entrada')))
    assert any('pisan' in f for f in v.review(lib))


# ------------------------------------------------- acceptance criterion
@pytest.mark.skipif(not CORPUS, reason='hace falta el corpus')
@pytest.mark.lento
def test_lo_fabricado_se_parece_a_lo_real(unidades, base_de, fabrica):
    """**Phase 2 acceptance criterion**, the test capable of meaningful failure.
    Fabricated witnesses must resemble corpus behavior; otherwise the harness
    certifies an imaginary world rather than exposing defects.

    Two premeasured figures: **7–15 % base words with variant locations**
    (`CLAUDE.md`, five suttas), and **1.61 witnesses per location** (1,103
    locations, 10,729 words). Independent fabrication initially yielded
    1.1 witnesses/location and 16.8 % locations; base planning without the
    distribution factor then yielded 5.8 %. This measure caught both.

    Deliberately broad margins: two units cannot establish a median.
    Detect real fabrication drift, not sampling noise.
    """
    # Session cache (`conftest.py`) supplies collation and fabricated witnesses;
    # heavy tests share units formerly independently
    # collated and fabricated per test.
    idx = [x['id'] for x in unidades
           if x.get('book') == 'MN' and 'quarantine' not in (x.get('flags') or [])][:12]
    rows = []
    for unit_id in idx:
        base = base_de(unit_id)
        if len(base.split()) < 400:
            continue
        lib = fabrica(unit_id, seed=3)
        assert v.review(lib) == (), f'libro mal formado en {unit_id}'
        vs = collate.variantes({'vri': base, 'se': lib.witnesses['Se'],
                                'pts': lib.witnesses['Ee'],
                                'bjt': lib.witnesses['Ce']}, {})
        readings = sum(len(x.readings) for x in vs)
        rows.append((len(base.split()), len(vs), readings))
        if len(rows) == 2:
            break

    if not rows:
        pytest.skip('ninguna unidad con base suficiente')
    points = sum(p for _, p, _ in rows) / sum(n for n, _, _ in rows)
    split = sum(l for _, _, l in rows) / sum(p for _, p, _ in rows)
    assert 0.06 < points < 0.17, f'puntos de variante {points:.1%}, lo real es 7-15 %'
    assert 1.35 < split < 1.90, f'{split:.2f} testigos por punto, lo real es 1,61'


# ------------------------------------------------- phase 3 · runner
def test_el_pasador_encuentra_la_entrada_donde_el_libro_la_apunto():
    """End-to-end coordinate boundary: record a ledger span and require its
    emitted entry at `Alteracion.position`, with no external subtraction."""
    witness = BASE.replace('sāvatthiyaṃ', 'sāvatthiyā')
    a = v.Alteration('Se', 'respelling', 6, 7, 'sāvatthiyā', 'entrada')
    s = v.passes(v.Book('x', BASE, {'Se': witness}, alterations=(a,)))
    assert len(s.en(a.position)) == 1
    assert s.en(a.position)[0].readings['Se'] == a.lectura


def test_la_abreviacion_llega_al_pie_como_abreviacion():
    """**N16 (`NORMA-aparato.md`, 2026-10-09): collate abbreviation** as in
    the model, printing `abridges`. From 2026-08-13 to 2026-10-09 this test
    instead required no output, distinguishing pruning from nondetection.
    Printing omission remains serious, enforced by
    `test_la_abreviacion_impresa_es_una_omision_inventada`.
    """
    w = BASE.split()
    ee = ' '.join(w[:3] + ['…pe…'] + w[6:])
    a = v.Alteration('Ee', 'abreviacion', 3, 6, '', 'abbr',
                     declare=(('peyyāla', 1),))
    lib = v.Book('x', BASE, {'Ee': ee}, alterations=(a,))
    s = v.passes(lib)
    impresas = s.en(a.position)
    assert impresas, 'la abreviación tiene que llegar al pie'
    assert impresas[0].readings['Ee'] == '' and impresas[0].silent('Ee') == 'abbr.', \
        'y como abreviación, no como omisión'
    crudas = s.en(a.position, crudas=True)
    assert crudas and 'Ee' in crudas[0].abbreviate, 'y el cotejo TIENE que haberla visto'
    assert s.declared['abreviación'] == {'Ee': 1}, 'y la nota preliminar, contarla'
    assert a in v.judge(lib, s).is_ok, 'y el juez la da por buena'


def test_el_pasador_no_se_inventa_testigos():
    """A one-witness ledger cannot produce readings from the other two:
    otherwise the harness measures default missing text rather than
    the ledger's claims."""
    s = v.passes(v.Book('x', BASE, {'Se': BASE.replace('ārāme', 'ārāmo')},
                       alterations=(v.Alteration('Se', 'respelling', 10, 11,
                                                  'ārāmo', 'entrada'),)))
    assert {sig for x in s.raw_items for sig in x.readings} == {'Se'}


# ------------------------------------------------- phase 4 · judge
def test_el_juez_da_por_bueno_lo_que_esta_bien():
    w = BASE.split()
    lib = v.Book('x', BASE,
                  {'Se': BASE.replace('sāvatthiyaṃ', 'sāvatthiyā'),
                   'Ee': ' '.join(w[:3] + ['…pe…'] + w[6:])},
                  alterations=(
                      v.Alteration('Se', 'respelling', 6, 7, 'sāvatthiyā', 'entrada'),
                      v.Alteration('Ee', 'abreviacion', 3, 6, '', 'abbr',
                                   declare=(('peyyāla', 1),))))
    r = v.judge(lib)
    assert r.wrong == () and r.surplus == ()
    assert r.by_wait() == {'entrada': (1, 0), 'abbr': (1, 0)}
    assert r.declarations['peyyāla'] == (1, 1)


def test_el_juez_ve_la_entrada_que_falta():
    """If the witness lacks a recorded alteration, the apparatus must not
    print it; require failure rather than approving the span."""
    lib = v.Book('x', BASE, {'Se': BASE},
                  alterations=(v.Alteration('Se', 'respelling', 6, 7,
                                             'sāvatthiyā', 'entrada'),))
    r = v.judge(lib)
    assert r.hits == 0 and r.motivos() == {'no sale entrada': 1}


def test_el_juez_ve_la_entrada_que_sobra_aunque_este_apuntada():
    """`espera='nada'` is an expectation, not missing information. A printed
    actual reading in that span must count as failure."""
    lib = v.Book('x', BASE, {'Se': BASE.replace('jetavane', 'jetavano')},
                  alterations=(v.Alteration('Se', 'division', 8, 9,
                                             'jetavano', 'nada'),))
    r = v.judge(lib)
    assert r.motivos() == {'sale entrada donde no debía': 1}


def test_el_juez_cuenta_lo_que_nadie_pidio():
    """**Falsifiable control.** Printing an entry at every word gives perfect
    accuracy alone. Supply TWO witness differences but record one:
    the second must count as excess even when all recorded alterations pass.
    """
    witness = BASE.replace('sāvatthiyaṃ', 'sāvatthiyā').replace('ārāme', 'ārāmo')
    lib = v.Book('x', BASE, {'Se': witness},
                  alterations=(v.Alteration('Se', 'respelling', 6, 7,
                                             'sāvatthiyā', 'entrada'),))
    r = v.judge(lib)
    assert r.hits == 1.0, 'lo apuntado se cumple…'
    assert [x[3] for x in r.surplus] == ['ārāmo'], '…y aun así hay exceso'


def test_la_abreviacion_impresa_es_una_omision_inventada():
    """Printing abbreviation as `om.` is substantive: shared omission is a
    classic genealogical argument. Give this failure its own reason."""
    w = BASE.split()
    # witness lacks the block WITHOUT a mark: never label `abbr.`
    lib = v.Book('x', BASE, {'Ee': ' '.join(w[:3] + w[6:])},
                  alterations=(v.Alteration('Ee', 'abreviacion', 3, 6, '',
                                             'abbr'),))
    r = v.judge(lib)
    assert r.wrong and 'omisión inventada' in r.wrong[0][1]


def test_lo_que_el_camino_resuelve_antes_de_cotejar_no_es_ceguera():
    """**The judge's own defect exposed here.** Initial "pruned 0 · blind 285"
    falsely implied no pruning: `_join_divisions` and `sandhi_only` resolve
    cases BEFORE collation, leaving no raw entry. Headnote counts, not
    entries, prove detection."""
    a = v.Alteration('Se', 'sandhi', 3, 5, v._sandhi(['ekaṃ', 'samayaṃ']) or '',
                     'nada', declare=(('sandhi externo', 1),))
    # `ekaṃ samayaṃ` cannot form sandhi (no nasal assimilation before sibilants);
    # choose a valid pair, as `_sandhi` determines.
    w = BASE.split()
    pair = next(i for i in range(len(w) - 1) if v._sandhi(w[i:i + 2]))
    joined = v._sandhi(w[pair:pair + 2])
    a = v.Alteration('Se', 'sandhi', pair, pair + 2, joined, 'nada',
                     declare=(('sandhi externo', 1),))
    witness = ' '.join(w[:pair] + [joined] + w[pair + 2:])
    r = v.judge(v.Book('x', BASE, {'Se': witness}, alterations=(a,)))
    assert r.wrong == (), 'el sandhi externo no debe imprimirse'
    assert (r.pruned, r.declared_items, r.blind) == (0, 1, 0)


def test_juntar_dos_palabras_no_es_sandhi_externo():
    """Fabricator `''.join(tramo)` produced word division, not external
    sandhi, which additionally assimilates nasals. Misnaming the phenomenon
    yielded declaration counts 55 expected versus 5 actual."""
    assert v._sandhi(['evaṃ', 'cāhaṃ']) == 'evañcāhaṃ'
    assert v._sandhi(['taṃ', 'kho']) == 'taṅkho'
    assert v._sandhi(['me', 'sutaṃ']) is None, 'sin nasal final no hay sandhi'
    assert v._sandhi(['ekaṃ', 'samayaṃ']) is None, 'ni ante sibilante'
    assert collate.sandhi_only('evaṃ cāhaṃ', 'evañcāhaṃ'), 'y el camino lo ve'


# --------------------------------------- phase 8 · stage attribution
def test_el_fallo_se_cuelga_del_eslabon_donde_se_perdio():
    """One figure measures a chain but is read as measuring the final stage
    (Jorge, 2026-08-16). Apparatus gaps may originate in missed alignment
    or correct alignment removed by pruning, requiring different repairs.
    Verdicts must distinguish them.

    Judge a manually constructed `Output` without collation: test attribution,
    not apparatus output.
    """
    book = v.Book(unit='fabricada', base=BASE,
                    witnesses={'Se': BASE}, semilla=1,
                    alterations=(
                        v.Alteration('Se', 'respelling', 1, 2, 'meva', 'entrada'),
                        v.Alteration('Se', 'respelling', 3, 4, 'ekaṃva', 'entrada')))
    # collation detected the SECOND correct reading, not the first
    cruda = collate.Variant(4, 'ekaṃ', {'Se': 'ekaṃva'}, {}, ())
    output = v.Output('fabricada', (), (cruda,), {})
    por = v.judge(book, output).by_link()
    assert por.get(v.BLIND_COLLATION) == 1, 'la que nadie vio es del cotejo'
    assert por.get(v.PRUNE_REMOVE) == 1, 'la que se vio bien y no sale es de la poda'
    assert v.ONE_EYED_COLLATION not in por


def test_el_eslabon_no_culpa_al_cotejo_de_lo_que_cerro_la_puerta():
    """Falsifiable attribution control: gate-excluded witnesses never reached
    alignment, so blaming collation would prescribe repairs at the wrong
    stage. Outside-in checks prevent this."""
    book = v.Book(unit='fabricada', base=BASE,
                    witnesses={'Se': BASE}, semilla=1,
                    alterations=(
                        v.Alteration('Se', 'respelling', 1, 2, 'meva', 'entrada'),))
    apartada = v.Output('fabricada', (), (), {'testigos descartados': {'Se': 0.1}})
    assert v.judge(book, apartada).by_link() == {v.GATE: 1}
    # without gate exclusion, the same failure DOES belong to collation;
    # unchanged attribution would make the preceding test vacuous
    assert v.judge(book, v.Output('fabricada', (), (), {})).by_link() == \
        {v.BLIND_COLLATION: 1}


def test_el_sobrante_sale_de_las_unidades_vecinas_y_dice_de_dónde():
    """Eᵉ/Cᵉ page windows include adjacent-unit text. Repeating base openings
    instead fabricates excess the base itself contains, changing what the
    aligner can match.

    Keep that fallback for callers without neighbors, but **declare which
    conditions were fabricated**; hiding easier conditions falsely certifies.
    """
    base = ' '.join(f'p{i}' for i in range(60))
    lib = v.fabricate('x', base, seed=1,
                    vecinos=('antes1 antes2 antes3', 'despues1 despues2'))
    sob = [a for a in lib.alterations if a.tipo == 'sobrante']
    assert sob, 'sin sobrante no hay nada que medir'
    assert all('vecinas' in a.note for a in sob)
    for a in sob:
        text = lib.witnesses[a.witness]
        assert text.startswith('antes1 antes2 antes3 ')
        assert text.endswith(' despues1 despues2')
        assert a.expected_ok == 'nada', 'el sobrante no puede producir entrada'

    # without neighbors, use the explicitly declared fallback
    only = v.fabricate('x', base, seed=1)
    assert all('propia base' in a.note
               for a in only.alterations if a.tipo == 'sobrante')


@pytest.mark.skipif(not CORPUS, reason='hace falta el corpus')
@pytest.mark.lento
def test_la_puerta_aparta_al_testigo_que_es_otra_unidad(unidades, base_de):
    """Previously unexercised stage (phase 10): base-derived witnesses resemble
    the base too much for gate exclusion, leaving scoring without real runs.

    **Two endpoints, not a scale**: fully unrelated witnesses MUST be
    excluded; identical-unit witnesses MUST NOT. Intermediate threshold
    0.30 is measured calibration, not fact, so assert nothing in between.
    """
    u = unidades
    base = base_de('MN 1')
    j = collate.locate(u, 'MN 10')
    ajeno = collate._for_collation(collate.complete_vri_text(u, j) or '')
    assert base.split() and ajeno.split(), 'sin texto no hay nada que medir'

    lib = v.foreign_book('MN 1', base, ajeno, 'Ce', 1.0)
    report = {}
    collate.variantes({'vri': base, 'bjt': lib.witnesses['Ce']}, report)
    assert 'Ce' in (report.get('testigos descartados') or {}), \
        'la puerta deja entrar una unidad que no es esta'

    # …the opposite, falsifiable endpoint: losing a valid witness loses readings,
    # a documented cost. Use the base itself: rejecting THIS
    # proves the gate broken.
    clean = {}
    collate.variantes({'vri': base, 'bjt': base}, clean)
    assert not (clean.get('testigos descartados') or {}), \
        'la puerta aparta a un testigo que sí es esta unidad'


def test_al_testigo_ajeno_que_se_cuela_lo_paga_la_puerta_y_no_la_poda():
    """Both false rejection and false acceptance belong to the gate. Blaming
    unrelated-witness admission on pruning prescribes the wrong repair,
    as the old rule did before distinguishing types."""
    book = v.foreign_book('x', BASE, 'aaaa bbbb cccc dddd', 'Ce', 1.0)
    entry = collate.Variant(2, 'me', {'Ce': 'aaaa'}, {}, ())
    # gate did NOT exclude it (empty report), yet it prints: gate failure
    colado = v.judge(book, v.Output('x', (entry,), (entry,), {}))
    assert colado.by_link() == {v.GATE: 1}
    # exclusion would prevent output and count as success
    is_ok = v.judge(book, v.Output('x', (), (), {'testigos descartados': {'Ce': 0.1}}))
    assert not is_ok.wrong and is_ok.by_link() == {}


# --------------------------------- phase 11 · span extent
def test_el_tramo_que_alcanza_de_mas_borra_omisiones_y_se_mide():
    """Abbreviation coverage alone **cannot fail**: a whole-unit span covers
    everything. Measure how much labeled text was never abbreviated;
    this changes real `om.` into `abbr.`, removed by `tex.poda`.

    Both control spans cover identically; excess alone distinguishes
    precise from overbroad spans.
    """
    book = v.Book('x', BASE, {'Ce': BASE}, semilla=1, alterations=(
        v.Alteration('Ce', 'abreviacion', 2, 5, '', 'abbr'),
        v.Alteration('Ce', 'abreviacion', 8, 10, '', 'abbr')))

    # precise span: exactly abbreviated text (inclusive endpoint)
    justo = v.judge(book, v.Output('x', (), (), {}, {'Ce': [(2, 4), (8, 9)]}))
    assert justo.coverage() == 1.0
    assert justo.excess_scope() == 0.0

    # overbroad span: entire unit, identical coverage plus excess
    width = v.judge(book, v.Output('x', (), (), {}, {'Ce': [(0, 10)]}))
    assert width.coverage() == 1.0, 'cubrir todo cubre también lo que hay que cubrir'
    assert width.excess_scope() > 0.5, 'sin esta cifra los dos empatan'

    # no spans: assert neither coverage nor excess
    empty = v.judge(book, v.Output('x', (), (), {}, {}))
    assert empty.coverage() == 0.0 and empty.excess_scope() == 0.0


# ------------------------------------------------- phase 5 · baselines
@pytest.mark.skipif(not CORPUS, reason='hace falta el corpus')
@pytest.mark.lento
def test_el_aparato_no_baja_de_su_suelo_medido(base_de, fabrica):
    """**Phase 5 baselines**, sensitive to regression rather than sampling noise.

    MN 1, five seeds, **phase-6 fabricator**: accuracy **0.851–0.915**,
    entries **0.793–0.900**, excess **0–0.014**. Wider than phase 5's
    0.901–0.938 because harder `everywhere` groups and permutations add
    alterations. Set floors five points below observed minima and excess
    ceiling above three times the maximum.

    Include **`pruned` and `blind`**: phase 4 left pruning unexercised and
    six alterations without detection evidence; these guards prevent recurrence.

    **Not 92 % apparatus accuracy**: measured behavior for this fabricator,
    unit and date, useful for detecting degradation.
    """
    base = base_de('MN 1')
    lib = fabrica('MN 1', seed=3)
    s = v.passes(lib)
    r = v.judge(lib, s)
    impresas = sum(len(x.readings) for x in s.printed_items)
    is_ok, wrong = r.by_wait()['entrada']

    assert r.hits > 0.80, f'aciertos {r.hits:.3f}, medido 0,851-0,915'
    assert is_ok / (is_ok + wrong) > 0.74, 'las entradas bajaron de su suelo'
    assert len(r.surplus) / impresas < 0.05, 'el aparato imprime lo que nadie pidió'
    assert r.pruned >= 1, 'ninguna alteración llega viva a `tex.poda`'
    assert r.blind == 0, 'hay aciertos sin prueba de que el camino los viera'

    # control without recollation: empty apparatus must fail baselines;
    # a baseline that cannot fail certifies nothing
    vacia = v.Output(s.unit, (), s.raw_items, s.declared)
    roto = v.judge(lib, vacia)
    assert roto.hits < 0.80, 'el suelo no se cae ni con el pie vacío'


@pytest.mark.skipif(not CORPUS, reason='hace falta el corpus')
@pytest.mark.lento
def test_una_variante_con_vecina_falla_cuatro_veces_mas(base_de, fabrica):
    """**Phase 5 finding, not fabrication artifact.** Same-witness alterations
    within three words fail 16 % versus 4 % isolated: eight MN/SN/AN units,
    324 entries.

    Do not remove them to improve scores: real editions have neighboring
    variants. Preserve this measured distinction to evaluate aligner changes.
    """
    base = base_de('MN 1')
    lib = fabrica('MN 1', seed=3)
    r = v.judge(lib)
    porT = collections.defaultdict(list)
    for a in lib.alterations:
        porT[a.witness].append(a)
    failure = {id(a) for a, _ in r.wrong}
    con, sin = [0, 0], [0, 0]
    for a in lib.alterations:
        if a.expected_ok != 'entrada':
            continue
        vecina = any(b is not a and (0 <= b.desde - a.hasta <= 3
                                     or 0 <= a.desde - b.hasta <= 3)
                     for b in porT[a.witness])
        (con if vecina else sin)[id(a) in failure] += 1
    assert sum(con) and sum(sin), 'la muestra no separa los dos casos'
    assert con[1] / sum(con) > sin[1] / sum(sin), 'la vecindad ya no penaliza'


# ─────────────────────────── PLAN-divisiones.md, phases 1 and 2
@pytest.mark.skipif(not CORPUS, reason='hace falta el corpus')
@pytest.mark.lento
def test_la_fusion_y_la_geminacion_ya_se_resuelven_sin_poda(base_de, fabrica):
    """**PLAN-divisiones.md phase 2**: `_join_divisions` handles vowel fusion
    and gemination; formerly failing cases (`ARNES.md`, phase 13) must now
    resolve **before collation**, not disappear accidentally through pruning.

    MN 22, seed 1 selects `division_vocal` at "tumhākaṃ" and
    `division_geminada` at "dukkhaṃ". `division_variante` belongs to phase 3
    with its own test.

    **Inspect `s.raw_items` before pruning, not merely `r.is_ok`.** Previously
    the judge already approved `division_geminada` because `tex.poda` hid
    a false aligner entry. Approval alone cannot distinguish phases;
    require NO raw entry in the span.
    """
    base = base_de('MN 22')
    lib = fabrica('MN 22', seed=1)
    nuevas = ('division_vocal', 'division_geminada')
    present_types = {a.tipo for a in lib.alterations if a.tipo in nuevas}
    assert present_types == set(nuevas), \
        f'faltan tipos en esta base/semilla: {set(nuevas) - present_types}'
    assert not v.review(lib), 'el libro fabricado no está bien formado'

    s = v.passes(lib)
    r = v.judge(lib, s)
    for tipo in nuevas:
        alt = next(a for a in lib.alterations if a.tipo == tipo)
        assert alt in r.is_ok, f'{tipo} vuelve a fallar en el juez'
        # derive each `Variant` span through `_span_of`, not repeated
        # subtraction: conversion belongs in one place (harness decision 2,
        # "two subtractions in two places reintroduce
        # the first trap").
        crudas_aqui = [x for x in s.raw_items
                       if v._overlap(alt, v._span_of(x))
                       and alt.witness in x.readings and x.readings[alt.witness]]
        assert not crudas_aqui, (
            f'{tipo}: el alineador SIGUE produciendo una entrada en bruto '
            f'({crudas_aqui}) — la poda puede estar escondiéndola otra vez, '
            'que no es lo mismo que resolverla')


@pytest.mark.skipif(not CORPUS, reason='hace falta el corpus')
@pytest.mark.lento
def test_la_variante_dividida_ya_sale_bien(base_de, fabrica):
    """`division_variante` —split WITH a real variant in one half, as Eᵉ
    MN 22 §234— underwent two repairs, neither the expected one.

    MN 22 seed 1 (`antarāyikā` in `Ce`) already had correct content BEFORE
    phase 3, verified by disabling `_merge_orphans` (PLAN-divisiones.md
    phase 3). Phase-2 Sᵉ repair let CollateX align the whole block better.
    The remaining obstacle was incidental `_cell()` double whitespace
    (`'antara  hāyikā'`), not a witness character, failing strict `judge`.
    Repairing `_cell()` yields one space and a passing test.

    Retain as combined phase-2/`_cell()` regression, not certification of
    `_merge_orphans`; DN 21 supplies that in PLAN-divisiones.md phase 3.
    """
    lib = fabrica('MN 22', seed=1)
    alt = next(a for a in lib.alterations if a.tipo == 'division_variante')
    r = v.judge(lib)
    assert alt in r.is_ok, (
        f'{alt} vuelve a fallar: {next((m for a, m in r.wrong if a is alt), None)}')


# ------------------------------------- PLAN-collate-norma.md · phase 2
# Fabricate material lost from CollateX base-free columns BEFORE changing
# `collate.py`, preparing the judge ahead of implementation.

def _base_with_formula():
    """Synthetic base with a six-word formula repeated twice, required by
    `_formulas` for base abbreviation."""
    import random
    rng = random.Random(7)
    vocab = ('bhikkhu dhammaṃ deseti ādikalyāṇaṃ majjhekalyāṇaṃ pariyosānakalyāṇaṃ '
             'sātthaṃ sabyañjanaṃ kevalaparipuṇṇaṃ parisuddhaṃ brahmacariyaṃ '
             'pakāseti taṃ dhammaṃ suṇāti gahapati vā gahapatiputto vā aññatarasmiṃ '
             'kule paccājāto saddhaṃ paṭilabhati so tena saddhāpaṭilābhena '
             'samannāgato iti paṭisañcikkhati sambādho gharāvāso rajāpatho').split()
    formula = 'tathāgato loke uppajjati arahaṃ sammāsambuddho vijjācaraṇasampanno'
    pal = [rng.choice(vocab) for _ in range(300)]
    pal[40:40] = formula.split()
    pal[200:200] = formula.split()
    return ' '.join(pal)


def test_la_norma_fabrica_lo_que_collate_hoy_tira():
    base = _base_with_formula()
    lib = v.fabricate('x', base, seed=1, norm=True, vecinos=('a b c', 'd e f'))
    assert v.review(lib) == ()
    types = collections.Counter(a.tipo for a in lib.alterations)
    for t in ('adicion', 'completa', 'partida', 'sobrante_pegado'):
        assert types[t], f'no se fabricó ningún {t}'
    for a in lib.alterations:
        if a.tipo == 'completa':
            # base mark attaches to this word; witness supplies the passage
            assert lib.words[a.desde].endswith('…pe…')
            assert a.lectura in lib.witnesses[a.witness]
        elif a.tipo == 'adicion':
            assert a.lectura in lib.witnesses[a.witness]
        elif a.tipo == 'sobrante_pegado':
            assert lib.witnesses[a.witness].startswith(f'a b c {lib.words[0]} ')
    # without `norma`, preserve existing ledger and measured baselines
    assert v.to_json(v.fabricate('x', base, seed=1)) == \
        v.to_json(v.fabricate('x', base, seed=1, norm=False))


def test_una_adicion_no_impresa_hace_caer_al_juez():
    """Phase 2 control: judge must fail if the addition is not printed."""
    lib = v.fabricate('x', _base_with_formula(), seed=1, norm=True)
    additions = [a for a in lib.alterations if a.tipo == 'adicion']
    impresas = tuple(collate.Variant(a.position, lib.words[a.desde],
                                      {a.witness: a.lectura}) for a in additions)
    con = v.judge(lib, v.Output('x', impresas, impresas, {}, {}))
    sin = v.judge(lib, v.Output('x', (), (), {}, {}))
    assert all(a in con.is_ok for a in additions)
    assert not any(a in sin.is_ok for a in additions)
    assert all(m == 'no sale entrada' for a, m in sin.wrong if a.tipo == 'adicion')


@pytest.fixture(scope='module')
def norma_mn1(unidades, base_de):
    """MN 1 with apparatus-standard alterations, run and judged ONCE."""
    k = collate.locate(unidades, 'MN 1')
    lib = v.fabricate('MN 1', base_de('MN 1'), seed=3, norm=True,
                    vecinos=v._neighboring(unidades, k))
    return lib, v.judge(lib)


def _seeded_all_good(norm_mn1, tipo):
    lib, r = norm_mn1
    seeded = [a for a in lib.alterations if a.tipo == tipo]
    assert seeded, f'MN 1 no lleva ningún {tipo}'
    return all(a in r.is_ok for a in seeded)


@pytest.mark.skipif(not CORPUS, reason='hace falta el corpus')
@pytest.mark.lento
def test_las_adiciones_fabricadas_salen(norma_mn1):
    """N18, PLAN-collate-norma.md phase 3: witness additions produce entries
    on the preceding word, `Y X`."""
    assert _seeded_all_good(norma_mn1, 'adicion')


@pytest.mark.skipif(not CORPUS, reason='hace falta el corpus')
@pytest.mark.lento
def test_lo_que_la_base_abrevia_y_el_testigo_escribe_sale(norma_mn1):
    """N16, PLAN-collate-norma.md phase 4: a witness's full passage appears
    on the base mark's word, `Y passage` (printed `in full`)."""
    assert _seeded_all_good(norma_mn1, 'completa')


@pytest.mark.skipif(not CORPUS, reason='hace falta el corpus')
@pytest.mark.lento
@pytest.mark.xfail(strict=True, reason='clase b: solo se mide (fase 5, pregunta P2)')
def test_la_sustitucion_que_collatex_parte_sale_como_lectura(norma_mn1):
    assert _seeded_all_good(norma_mn1, 'partida')


@pytest.mark.skipif(not CORPUS, reason='hace falta el corpus')
@pytest.mark.lento
def test_el_borde_pegado_no_se_imprime_en_mn1(norma_mn1):
    """Currently passes MN 1; phase 3 must preserve it. **DN 9 already fails**
    (Eᵉ "dhamme" for `evaṃ`, neighboring-unit text), documented but unrepaired
    in PLAN-collate-norma.md phase 2."""
    assert _seeded_all_good(norma_mn1, 'sobrante_pegado')
