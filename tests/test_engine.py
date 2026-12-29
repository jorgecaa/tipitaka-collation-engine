from __future__ import annotations

import json
import os
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TEI = 'http://www.tei-c.org/ns/1.0'


def test_lock_pins_the_six_editions():
    lock = json.loads((ROOT / 'sources.lock.json').read_text(encoding='utf-8'))
    editions = {source['edition'] for source in lock['sources']}
    assert editions == {'vri', 'se', 'ke', 'pts', 'bjt', 'ms'}
    for source in lock['sources']:
        assert len(source['sha256']) == 64
        assert source.get('dest') or source.get('derived_dest')


def test_display_map_handles_peyyala_and_punctuation():
    from tipitaka_collation_engine.tei import _display_map

    display = ['evaṃ', 'me', 'sutaṃ.', 'sammādiṭṭhi…pe…', 'samādhi']
    collated = ['evaṃ', 'me', 'sutaṃ', 'sammādiṭṭhi', 'samādhi']
    assert _display_map(display, collated) == {0: 0, 1: 1, 2: 2, 3: 3, 4: 4}


def test_report_reset_removes_only_its_own_outputs(tmp_path, monkeypatch):
    from tipitaka_collation_engine import paths, report

    monkeypatch.setattr(paths, 'BUILD', tmp_path)
    (tmp_path / 'sn1').mkdir()
    (tmp_path / 'sn1' / 'units.tsv').write_text('x', encoding='utf-8')
    (tmp_path / 'sn1-full').mkdir()
    (tmp_path / 'sn1-full' / 's0301m.mul.xml').write_text('<TEI/>', encoding='utf-8')
    (tmp_path / '01-sources').mkdir()
    (tmp_path / '01-sources' / 'B-vri.txt').write_text('x', encoding='utf-8')
    (tmp_path / 'sn56.11.xml').write_text('<TEI/>', encoding='utf-8')

    for name in ('collated', 'sample-nikayas', 'my-notes'):
        (tmp_path / name).mkdir()
        (tmp_path / name / 'keep.txt').write_text('x', encoding='utf-8')
    (tmp_path / 'mine.txt').write_text('x', encoding='utf-8')

    report.reset()

    for name in ('collated', 'sample-nikayas', 'my-notes'):
        assert (tmp_path / name / 'keep.txt').is_file()
    assert (tmp_path / 'mine.txt').is_file()

    assert (tmp_path / 'sn1' / 'units.tsv').is_file()
    assert (tmp_path / 'sn1-full' / 's0301m.mul.xml').is_file()
    assert not (tmp_path / '01-sources').exists()
    assert not (tmp_path / 'sn56.11.xml').exists()


def test_pts_layer_loads_without_local_pdfs(tmp_path, monkeypatch):
    monkeypatch.setenv('FOUREDITIONS_HOME', str(ROOT))
    monkeypatch.setenv('HOME', str(tmp_path))
    from foureditions.sources import gretil, transcriptions

    gretil.corrections.cache_clear()
    gretil.reviewed.cache_clear()
    transcriptions._MEMO.clear()
    corr = gretil.corrections(None)
    rev = gretil.reviewed()
    assert sum(len(v) for v in corr.values()) > 3000
    assert any(vol == 'Dhp' for vol, _ in corr)
    assert len(rev) > 0
    assert len(transcriptions.reviewed('Nett')) == 193
    assert len(transcriptions.reviewed('Peṭ')) == 260


def test_cython_accelerators_load_when_compiled(monkeypatch):
    monkeypatch.setenv('FOUREDITIONS_HOME', str(ROOT))
    from foureditions.cli import build_cython
    from foureditions.alignment import collate, cython_aligner

    compiled = build_cython.compiled()
    if not compiled:
        pytest.skip('run `make cython` to compile Cython accelerators')
    assert len(compiled) == len(build_cython.MODULES) + len(build_cython.PURE)
    assert cython_aligner.available()
    assert type(collate.variantes).__name__ == 'cython_function_or_method'


@pytest.mark.skipif(not (ROOT / 'build' / 'sn56.11.xml').is_file(),
                    reason='run `python -m tipitaka_collation_engine build` first')
def test_xml_has_six_witnesses_and_apparatus():
    root = ET.parse(ROOT / 'build' / 'sn56.11.xml').getroot()
    witnesses = root.findall(f'.//{{{TEI}}}listWit/{{{TEI}}}witness')
    apps = root.findall(f'.//{{{TEI}}}app')
    assert {w.get('{http://www.w3.org/XML/1998/namespace}id') for w in witnesses} == {
        'Be', 'Se', 'Ke', 'Ee', 'Ce', 'Ms'}
    assert len(apps) == 64   # rebuilt 2026-12-12 with the engine of that day
    for app in apps:
        assert app.get('n')
        assert app.find(f'{{{TEI}}}lem') is not None
        assert app.find(f'{{{TEI}}}rdg') is not None


@pytest.mark.skipif(not (ROOT / 'build' / '04-variants.tsv').is_file(),
                    reason='run `python -m tipitaka_collation_engine build` first')
def test_variants_table_has_start_and_end():
    lines = (ROOT / 'build' / '04-variants.tsv').read_text(encoding='utf-8').splitlines()
    assert lines[0].split('\t')[:4] == ['n', 'start', 'end', 'lemma']
    first = lines[1].split('\t')
    assert first[1].isdigit() and first[2].isdigit()
    assert int(first[1]) <= int(first[2])


@pytest.mark.skipif(not (ROOT / 'build' / '05-engine' / '00-gate.tsv').is_file(),
                    reason='run `python -m tipitaka_collation_engine build` first')
def test_trace_has_gate_windows_and_tables():
    # the first five columns as traced since 2026-12-03; the sixth, `overlap_joined`, came
    # with the gate that reads a witness with its divisions joined (2026-12-09), and the
    # static table here was traced before it
    gate = (ROOT / 'build' / '05-engine' / '00-gate.tsv').read_text(encoding='utf-8').splitlines()
    assert gate[0].split('\t')[:5] == ['edition', 'words', 'overlap', 'threshold', 'admitted']
    assert len(gate) == 7
    windows = (ROOT / 'build' / '05-engine' / '02-windows.tsv').read_text(encoding='utf-8').splitlines()
    assert windows[0].split('\t')[:2] == ['witness', 'base_words']
    table = (ROOT / 'build' / '05-engine' / '06-alignment' / 'block-01.tsv').read_text(encoding='utf-8').splitlines()
    assert table[0].split('\t') == ['column', 'Be', 'Se', 'Ke', 'Ee', 'Ce']


def test_pipeline_document_exists():
    text = (ROOT / 'PIPELINE.md').read_text(encoding='utf-8')
    assert 'collate.variantes()' in text
    assert 'src/foureditions/alignment/collate.py' in text


@pytest.mark.skipif(
    not (ROOT / 'build' / '05-engine' / '08-decisions.jsonl').is_file(),
    reason='run `python -m tipitaka_collation_engine build` first')
def test_trace_has_decision_log():
    lines = (ROOT / 'build' / '05-engine' / '08-decisions.jsonl') \
        .read_text(encoding='utf-8').splitlines()
    records = [json.loads(line) for line in lines if line.strip()]
    assert records
    assert all('rule' in record and 'call' in record for record in records)


@pytest.mark.skipif(not (ROOT / 'build' / 'sn1' / 'units.tsv').is_file(),
                    reason='run `python -m tipitaka_collation_engine sn1` first')
def test_sn1_volume_has_all_units():
    import csv

    rows = list(csv.DictReader((ROOT / 'build' / 'sn1' / 'units.tsv')
                               .open(encoding='utf-8'), delimiter='\t'))
    assert len(rows) == 271
    assert not [r for r in rows if r['status'] == 'error']
    table = (ROOT / 'build' / 'sn1' / '04-variants.tsv').read_text(encoding='utf-8')
    assert len(table.splitlines()) - 1 == sum(int(r['variants']) for r in rows)
    assert not (ROOT / 'build' / 'sn1' / 'sn1.xml').exists()


@pytest.mark.skipif(not (ROOT / 'build' / 'sn56.11.xml').is_file(),
                    reason='run `python -m tipitaka_collation_engine build` first')
def test_unit_xml_base_matches_collation_base_word_for_word():
    # fresh process: the unit table and the engine configuration are process-wide
    import subprocess
    import sys

    code = """
import json
from tipitaka_collation_engine import collation, workspace
workspace.configure_engine('sn56')
from foureditions.alignment import collate
units = json.load(open('data/units/sn56.json', encoding='utf-8'))
texts = collate.texts(units, 0)
_, cut = collation._unit_cutoff(collate, units[0], units[0:2], texts)
print(json.dumps(texts['vri'].split()[:cut or None]))
"""
    run = subprocess.run([sys.executable, '-c', code], cwd=ROOT, capture_output=True,
                         text=True, env={**__import__('os').environ,
                                         'PYTHONPATH': str(ROOT / 'src')})
    assert run.returncode == 0, run.stderr
    expected = json.loads(run.stdout.splitlines()[-1])

    root = ET.parse(ROOT / 'build' / 'sn56.11.xml').getroot()
    paragraph = root.find(f'.//{{{TEI}}}p[@type="collation-base"]')
    words = (paragraph.text or '').split()
    for app in paragraph:
        words += (app.find(f'{{{TEI}}}lem').text or '').split()
        words += (app.tail or '').split()
    assert words == expected


def test_clean_removes_only_what_can_be_made_again(tmp_path, monkeypatch):
    from tipitaka_collation_engine import cli, paths, report, workspace

    data, build = tmp_path / 'data', tmp_path / 'build'
    monkeypatch.setattr(paths, 'ROOT', tmp_path)
    monkeypatch.setattr(paths, 'DATA', data)
    monkeypatch.setattr(paths, 'BUILD', build)
    monkeypatch.setattr(workspace, 'UNITS_FULL', data / 'units' / 'tipitaka.json')

    def put(path, text='x'):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')
        return path

    gone = [put(build / 'sn56.11.xml'), put(build / 'sn1' / 'units.tsv'),
            put(data / 'manifests' / 'provenance.json'),
            put(data / 'derived' / 'foureditions.json'),
            put(data / 'derived' / 'dop-errores.json')]
    kept = [put(build / 'collated' / 'a.xml'), put(build / 'mine' / 'notes.txt'),
            put(build / 'sn1-full' / 'a.xml'), put(data / 'raw' / 'a.txt'),
            put(data / 'cache' / 'a.zip'), put(data / 'manifests' / 'ms-sn1.sha256'),
            put(data / 'derived' / 'word-index.sqlite'),
            put(data / 'derived' / 'peyyala-fts.sqlite', 'not the packed index'),
            put(data / 'units' / 'tipitaka.json'), put(data / 'support' / 'dop-errores.json'),
            put(data / 'support' / 'peyyala-fts.sqlite.xz')]
    assert gone[0].name in report.OWN_OUTPUTS

    cli._do_clean()

    assert not [p for p in gone if p.exists()]
    assert not [p for p in kept if not p.is_file()]


def test_the_collation_works_on_three_cores_and_no_more():
    """Jorge, 2026-12-26: three cores, always."""
    import subprocess, sys
    code = ('import os; from tipitaka_collation_engine import resources as r;'
            'from foureditions.config import runtime;'
            'n = {runtime._core_of(c) for c in os.sched_getaffinity(0)}; x = r.apply();'
            'm = {runtime._core_of(c) for c in os.sched_getaffinity(0)};'
            'assert len(m) == min(3, len(n)) and m <= n;'
            'assert x["workers"] == runtime.workers() == os.cpu_count() == 3; assert os.nice(0) >= 10')
    env = dict(os.environ, PYTHONPATH='src', COLACIONADA_PROCESOS='999')
    subprocess.run([sys.executable, '-c', code], check=True, env=env)


def test_little_memory_is_said_and_does_not_change_the_workers():
    from tipitaka_collation_engine.resources import memory_short
    assert memory_short(11) and not memory_short(17) and not memory_short(None)


def test_reader_tools_can_use_this_project(tmp_path):
    """The reader imports the engine from another folder, without any setting."""
    import subprocess, sys
    root = Path(__file__).resolve().parents[1]
    code = ('import sys; sys.path.insert(0, sys.argv[1] + "/src")\n'
            'from foureditions.config import runtime\n'
            'from foureditions.sources import bjt, ke, ms, pts, se\n'
            'assert runtime.workspace_root() == sys.argv[1], runtime.workspace_root()\n'
            'assert bjt.page("sn-1", 2) and se.page(15, 1) and pts.page("SN I", 1)\n'
            'assert ke.page_text("Kh 29:2") and ms.of_unit("sn1.1")\n')
    env = {k: v for k, v in os.environ.items()
           if not k.startswith('FOUREDITIONS_') and k != 'PYTHONPATH'}
    subprocess.run([sys.executable, '-c', code, str(root)], check=True, env=env, cwd=tmp_path)
    for name in ('data/raw/Canonical', 'data/raw/khmer/canon', 'data/raw/khmer/ke-volumes.json',
                 'data/manifests/escaneos.json', 'data/units/tipitaka.json'):
        assert (root / name).exists(), name


@pytest.mark.skipif(not (ROOT / 'data' / 'derived' / 'foureditions.json').is_file(),
                    reason='needs the derived units table')
def test_snan_unit_without_pts_citation_starts_at_vri_mark():
    """SN/AN rows without `pts_ref` take the PTS start page from the VRI P mark."""
    from foureditions.alignment import collate
    from foureditions.sources import pts
    if not pts.source_available():
        pytest.skip('PTS source not available')
    data = json.loads((ROOT / 'data' / 'derived' / 'foureditions.json').read_text())
    units = data if isinstance(data, list) else (
        data.get('units') or data.get('unidades') or list(data.values())[0])
    by_id = {u['id']: u for u in units}
    for uid, ref in (('SN 22.148', 'S iii 179'), ('AN 10.199', 'A v 281')):
        u = by_id[uid]
        assert not (u.get('pts') or {}).get('ref')
        x = pts.parse_ref(ref)
        assert collate._pts_page(u) == (x.book_no, x.page_no)


@pytest.mark.skipif(not (ROOT / 'data' / 'derived' / 'foureditions.json').is_file(),
                    reason='needs the derived units table')
def test_pts_window_skips_uncited_row_with_the_same_start():
    """«AN 2.1-10» begins where AN 2.1 does and is paged by the VRI mark only: it does not end
    AN 2.1's PTS window, which reaches the next cited unit (AN 2.2, A i 49)."""
    from foureditions.alignment import collate
    units = collate._units()
    i = collate.locate(units, 'AN 2.1')
    end = collate._until_the_next(units, i, collate._pts_page, collate.limit('pts', 313),
                                  same_start_bounds=False)
    assert end == 49
    assert collate._until_the_next(units, i, collate._pts_page, collate.limit('pts', 313)) == 47


def test_trim_takes_the_units_own_crossing_chain():
    """A neighbour's formula at the window's head (unique words, anchored first) must not
    carry the trim when the unit's own text forms a crossing chain after it."""
    from foureditions.alignment import collate
    own = ['ca'] * 25 + 'tena samayena caṇḍakālī bhikkhunī kupitā vadeti'.split()
    formula = ('dhammakamme dhammakammasaññā paṭinissajjati āpatti saṅghādisesassa adhammakamme '
               'vematikā dukkaṭassa anāpatti ummattikāya').split()
    base = own + formula
    neighbour = ['pada%d' % k for k in range(60)] + formula
    window = neighbour + own + ['tail%d' % k for k in range(5)]
    old = collate.TRIM_CROSSED_CHAIN
    try:
        collate.TRIM_CROSSED_CHAIN = True          # off by default: the cases are exceptions
        trimmed = collate.trim_window(' '.join(base), ' '.join(window)).split()
        assert 'pada0' not in trimmed and 'vadeti' in trimmed    # starts in the neighbour's tail
        collate.TRIM_CROSSED_CHAIN = False
        assert 'vadeti' not in collate.trim_window(' '.join(base), ' '.join(window)).split()
    finally:
        collate.TRIM_CROSSED_CHAIN = old


def test_vin_index_and_addresses():
    """The PTS Khandhaka volumes number as printed; instructions name chapters and sections."""
    from foureditions.alignment import collate
    from foureditions.sources import pts
    if not pts.source_available():
        pytest.skip('needs the PTS source')
    import collections
    for abbr, counts in (('Vin I', [79, 36, 14, 18, 13, 40, 13, 32, 7, 6]),
                         ('Vin II', [35, 9, 36, 14, 37, 21, 5, 14, 5, 27, 1, 2])):
        _, _, chapters = collate._vin_index(pts.book(abbr).book_no)
        per = collections.Counter(k for k, _ in chapters)
        assert [per[k] for k in sorted(per)] == counts, abbr
    assert collate._vin_address('I.25.8-24; instead of upajjhāyo', (1, 32)) == [(1, 25, 8, 24)]
    assert collate._vin_address('ch 6. 2-7. Instead of', (1, 11)) == [(1, 6, 2, 7)]
    assert collate._vin_address('ch.x 25-30. Instead', (1, 31))[-1] == (1, 30, None, None)
    assert collate._vin_address('II.34.1-35,5. Read', (4, 12)) == [(2, 34, 1, None), (2, 35, 1, 5)]
    assert ('upajjhāyaṃ', 'ācariyaṃ') in collate._vin_substitutions(
        'I.25.8-24; instead of upajjhāyo, upajjhāyaṃ, etc., read ācariyo, ācariyaṃ, etc.')


@pytest.mark.skipif(not (ROOT / 'data' / 'derived' / 'foureditions.json').is_file(),
                    reason='needs the derived units table')
def test_vin_referral_admits_and_marks():
    """Vin IV.20 (Vin I 61, «= I.25.8-24») and VI.37 (Vin II 25, «=ch.x 25-30», which refers
    on to «=ch. 2-5») are admitted by the passages referred to, and mark notes in them."""
    from foureditions.alignment import collate
    from foureditions.sources import pts
    if not pts.source_available():
        pytest.skip('needs the PTS source')
    units = collate._units()
    for uid in ('Vin IV.20', 'Vin VI.37'):
        sheets, report, r2 = {}, {}, {}
        t = collate.texts(units, collate.locate(units, uid), report, sheets)
        assert report.get('pts: pasajes del Vinaya remitidos por capítulo'), uid
        v = collate.variantes(t, r2, sheets)
        assert 'Ee' not in (r2.get('testigos descartados') or {}), uid


def test_vin_printed_opening_then_abbreviation():
    """Vin VII.52 (Cv VIII.13, Vin II 231): the PTS prints the opening sentence and «. . .».
    Eᵉ is collated on those words only, borrows no neighbour's instruction, and abbreviates
    the rest: no Eᵉ reading, every note says `abbr.` of it."""
    from foureditions.alignment import collate
    from foureditions.sources import pts
    if not pts.source_available():
        pytest.skip('needs the PTS source')
    units = collate._units()
    sheets, report, r2 = {}, {}, {}
    t = collate.texts(units, collate.locate(units, 'Vin VII.52'), report, sheets)
    assert 'pts: pasajes del Vinaya remitidos por capítulo' not in report
    v = collate.variantes(t, r2, sheets)
    assert v and not any(x.readings.get('Ee') for x in v)
    # the VRI title is in the unit since 2026-12-12 (docs/PLAN-titulos.md, 2b); the PTS prints
    # no title in the Vinaya, and its text starts after it: there Eᵉ is out of reach
    title, rest = v[0], v[1:]
    assert (title.position, title.base) == (1, 'ācariyavattakathā')
    assert (title.quiet or {}).get('Ee') in (None, collate.BEYOND) and 'Ee' not in title.readings
    assert all((x.quiet or {}).get('Ee') == 'abbr.' for x in rest)


@pytest.mark.skipif(not (ROOT / 'data' / 'derived' / 'foureditions.json').is_file(),
                    reason='needs the derived units table')
def test_pts_whole_unit_abbreviated_from_the_corrected_page():
    """AN 2.231-246 cites A I 101 (the Tikanipāta); its text is on A I 100, where the PTS
    compresses the peyyāla into lists. The start moves to p. 100, Eᵉ passes the gate, and
    every note says Eᵉ abbreviates, with no Eᵉ reading."""
    from foureditions.alignment import collate
    from foureditions.sources import pts
    if not pts.source_available():
        pytest.skip('needs the PTS source')
    units = collate._units()
    sheets, report, r2 = {}, {}, {}
    t = collate.texts(units, collate.locate(units, 'AN 2.231-246'), report, sheets)
    assert report.get('pts: página de inicio por excepción') == [101, 100]
    v = collate.variantes(t, r2, sheets)
    assert 'pts: la PTS abrevia toda la unidad' in r2
    assert v and not any('Ee' in x.readings for x in v)
    assert all((x.quiet or {}).get('Ee') == 'abbr.' for x in v)


@pytest.mark.skipif(not (ROOT / 'data' / 'derived' / 'foureditions.json').is_file(),
                    reason='needs the derived units table')
def test_ja_not_repeated_by_the_pts_is_referred():
    """Ja 170 is not repeated by the PTS (it refers to the Mahāummagga): Eᵉ is not collated,
    every entry names it referred, and `unknown` says abbreviated-passage, not unavailable."""
    from foureditions.alignment import collate
    from foureditions.apparatus import unknown
    units = collate._units()
    sheets, report = {}, {}
    t = collate.texts(units, collate.locate(units, 'Ja 170'), report, sheets)
    assert 'pts' not in t and report.get('pts: jātaka que la PTS no repite (remite)')
    v = collate.variantes(t, {}, sheets)
    assert v and all('Ee' in x.referred for x in v)
    assert 'Ee:abbreviated-passage' in unknown.with_unavailable(
        '', {}, set(), {'cotejados': ['Be'], 'pasaje_remitido': ['Ee']})


@pytest.mark.skipif(not (ROOT / 'data' / 'derived' / 'foureditions.json').is_file(),
                    reason='needs the derived units table')
def test_apadana_not_repeated_by_the_pts_is_referred():
    """Tha-ap 335 repeats Tha-ap 161; the PTS prints it only there (Ap i 180) and names it in
    the uddāna of Ap i 276: Eᵉ is not collated and every entry names it referred."""
    from foureditions.alignment import collate
    from foureditions.sources import pts
    if not pts.source_available():
        pytest.skip('needs the PTS source')
    units = collate._units()
    sheets, report = {}, {}
    t = collate.texts(units, collate.locate(units, 'Tha-ap 335'), report, sheets)
    assert 'pts' not in t
    assert report.get('pts: apadāna que la PTS no repite (remite)') == 'Tha-ap 161'
    v = collate.variantes(t, {}, sheets)
    assert v and all('Ee' in x.referred for x in v)


GATE_BASE = ('nakusalaṃ dhammaṃ paṭicca nakusalo dhammo uppajjati hetupaccayā nakammā '
             'naabyākataṃ nahetuṃ nakāmaṃ narūpaṃ nasaññā naviññāṇaṃ nasankhāraṃ nakilesā '
             'namaddā nasaddhā nayogā nadhātuā')
#: the same text as the Paccanīya sections of the Paṭṭhāna print it: the negative apart
GATE_DIVIDED = ('na kusalaṃ dhammaṃ paṭicca na kusalo dhammo uppajjati hetupaccayā na kammā '
                'na abyākataṃ na hetuṃ na kāmaṃ na rūpaṃ na saññā na viññāṇaṃ na sankhāraṃ '
                'na kilesā na maddā na saddhā na yogā na dhātuā')
GATE_OTHER = 'tena samayena buddho bhagavā sāvatthiyaṃ viharati jetavane anāthapiṇḍikassa ārāme'


def test_the_gate_reads_a_witness_with_its_divisions_joined(monkeypatch):
    """A witness that prints apart what the base writes as one word is measured again with
    the divisions joined (`GATE_AFTER_DIVISIONS`, Jorge, 2026-12-09: «Todas las ediciones»):
    as printed it shares 0.25 of the base's vocabulary and stays out; joined, 1.0, and it
    enters. Only the admission changes: what is collated is what the preparation yields,
    so here nothing differs."""
    from foureditions.alignment import collate
    assert collate.GATE_AFTER_DIVISIONS
    score, joined = collate.gate_score(GATE_BASE, GATE_DIVIDED)
    assert score < collate.WITNESS_THRESHOLD <= joined
    monkeypatch.setattr(collate, 'GATE_AFTER_DIVISIONS', False)
    off = {}
    collate.variantes({'vri': GATE_BASE, 'bjt': GATE_DIVIDED}, off)
    assert (off.get('testigos descartados') or {}) == {'Ce': 0.25}
    monkeypatch.setattr(collate, 'GATE_AFTER_DIVISIONS', True)
    on = {}
    assert not collate.variantes({'vri': GATE_BASE, 'bjt': GATE_DIVIDED}, on)
    assert not on.get('testigos descartados')
    assert on['Ce: admitida con sus divisiones unidas'] == [0.25, 1.0]


def test_the_trace_gate_table_measures_as_the_gate_does():
    """`00-gate.tsv` measures each witness as the gate does (`collate.gate_score`): the overlap
    as printed and, where it falls short, with the divisions joined. A passage that is not
    the unit stays out both ways."""
    from tipitaka_collation_engine import trace
    from foureditions.alignment import collate
    rows = {r['edition']: r for r in trace.Tracer(
        collate, {'vri': GATE_BASE, 'bjt': GATE_DIVIDED, 'se': GATE_OTHER}).gate_rows()}
    assert (rows['bjt']['overlap'], rows['bjt']['overlap_joined'],
            rows['bjt']['admitted']) == (0.25, 1.0, True)
    assert rows['se']['overlap'] < collate.WITNESS_THRESHOLD and not rows['se']['admitted']
    assert rows['vri'] == {**rows['vri'], 'overlap': 1.0, 'admitted': True, 'overlap_joined': None}


def test_the_bjt_index_numbers_the_patthana_pages_by_ones():
    """The seven files of the Paṭṭhāna number every page; the others, every other page (leaves).
    `tree()` turns the index's position into a page with the step of its own file
    (`bjt.step`): «7. Paccanīya tika paṭṭhāna», entry 5 of `ap-pat-4`, is on p. 1429, not 1449.
    `following` gives the files of a book after one, in reading order."""
    from foureditions.sources import bjt
    assert bjt.step('ap-pat-4') == 1 and bjt.step('an-2') == 2
    assert bjt.following('ap-pat-2') == ('ap-pat-2-47', 'ap-pat-2-83', 'ap-pat-3', 'ap-pat-4')
    assert bjt.following('vp-prj-4') == ()
    _name, _level, fich, page, entry = bjt.tree()['ap-pat-7']
    assert (fich, page) == ('ap-pat-4', 1429)
    assert bjt.page(fich, page).entries[entry].text.startswith('7. Paccanīya')
    assert bjt.tree()['an-2-1-1'][3] == 96


@pytest.mark.skipif(not (ROOT / 'data' / 'derived' / 'foureditions.json').is_file(),
                    reason='needs the derived units table')
@pytest.mark.lento
def test_the_ce_window_crosses_into_the_following_files_of_its_book(monkeypatch):
    """Vin VIII.56 opens at `vp-pv-2:264` and ends in `vp-pv-14` (`BJT_WINDOW_CROSSES_FILES`,
    2026-12-09): its window of Cᵉ follows on through `vp-pv-5`, every page under its own
    citation, and `testimony` walks the same pages. Vin II.30, last of `vp-prj-4`, does not
    cross: the row after it is in another book, which bounds nothing."""
    from foureditions.alignment import collate, testimony
    assert collate.BJT_WINDOW_CROSSES_FILES
    monkeypatch.setattr(collate, 'CE_WINDOWS', False)       # the rule where no window is prepared
    units = collate._units()
    i = collate.locate(units, 'Vin VIII.56')
    assert collate._bjt_page(units[i]) == ('vp-pv-2', 264)
    sheets = {}
    collate.texts(units, i, {}, sheets=sheets)
    pages = [r for r, _x in sheets['bjt']]
    assert sorted({r.split(':')[0] for r in pages}) == ['vp-pv-14', 'vp-pv-2', 'vp-pv-5']
    assert [c for c, _t, _n in testimony._pieces(units, i, 'bjt')] == pages
    j = collate.locate(units, 'Vin II.30')
    assert collate._bjt_page(units[j])[0] == 'vp-prj-4'
    assert collate._bjt_page(units[j + 1])[:2] == ('vp-pct', 2)      # the Pācittiya, another book
    sheets = {}
    collate.texts(units, j, {}, sheets=sheets)
    assert {r.split(':')[0] for r, _x in sheets['bjt']} == {'vp-prj-4'}


@pytest.mark.skipif(not (ROOT / 'data' / 'derived' / 'foureditions.json').is_file(),
                    reason='needs the derived units table')
@pytest.mark.lento
@pytest.mark.parametrize('unit, cap, closing', [
    ('DN 11', 'dn-1-11:522', 'dn-1-11:538'),        # Cᵉ writes out what the VRI abbreviates
    ('DN 12', 'dn-1-11:578', 'dn-1-11:592'),
    ('SN 35.86', 'sn-4:132', None),                 # the next unit's page is far, p. 176
    ('DN 13', None, None)])                         # not cut by the cap
def test_the_ce_window_goes_on_to_the_closing_of_the_unit(monkeypatch, unit, cap, closing):
    """`BJT_WINDOW_REACHES_CLOSING` (docs/PLAN-peyyalas-ce.md, S1 and S2): past the cap only
    where the pages left out bring the closing, and the report says when the cap cuts."""
    from foureditions.alignment import collate, testimony
    monkeypatch.setattr(collate, 'CE_WINDOWS', False)       # the rule where no window is prepared
    units = collate._units()
    i = collate.locate(units, unit)

    def read(report):
        sheets = {}
        collate.texts(units, i, report, sheets=sheets)
        return [r for r, _x in sheets['bjt']]
    report = {}
    pages = read(report)
    notice = report.get(collate.BJT_CAP_NOTICE)
    if cap is None:
        assert notice is None
        return
    assert notice['tope'] == cap and notice['cierre'] == (closing or 'no encontrado')
    assert pages[-1] == (closing or cap)
    assert [c for c, _t, _n in testimony._pieces(units, i, 'bjt')] == pages
    monkeypatch.setattr(collate, 'BJT_WINDOW_REACHES_CLOSING', False)
    assert read({})[-1] == cap


@pytest.mark.skipif(not (ROOT / 'data' / 'derived' / 'foureditions.json').is_file(),
                    reason='needs the derived units table')
@pytest.mark.lento
@pytest.mark.parametrize('unit, siglum, words, spelled', [
    ('MN 10', 'Ce', range(711, 714), {712: 'nahārusambandhaṃ', 715: 'nahārusambandhaṃ',
                                      718: 'nahārusambandhaṃ'}),
    ('AN 3.34', 'Ee', range(171, 174), {166: 'uppajje'})])
def test_the_words_before_a_mark_are_not_absent_where_the_phrase_is_repeated(
        unit, siglum, words, spelled):
    """`REPEATED_AFTER_MARK` (docs/PLAN-peyyalas-ce.md, S7), read in the editions: Cᵉ p. 140."""
    from foureditions.alignment import collate
    units = collate._units()
    sheets, report = {}, {}
    text = collate.texts(units, collate.locate(units, unit), report, sheets=sheets)
    mine = {v.position: v for v in collate.variantes(text, report, sheets, agree={}, quiet={},
                                                     collated=[]) if siglum in v.readings}
    assert not any(p in mine and not mine[p].readings[siglum] for p in words)
    # the marked word in the edition's spelling, a reading of its own (`HEAD_WORD_APART`), and after
    # it in MN 10 the passage, which has a mark of its own («-pe-»): written out in part (2b)
    assert {p: mine[p].readings[siglum] for p in spelled} == spelled
    passages = {p: collate.written_out(mine[p])[siglum] for p in spelled
                if siglum in collate.written_out(mine[p])}
    assert set(passages) == (set(spelled) if unit == 'MN 10' else set())
    assert all(partial and len(reading.split()) == 33 and reading.split()[0] == spelled[p]
               for p, (reading, partial, _) in passages.items())


def test_the_base_spelling_of_a_canonical_form_does_not_depend_on_the_hash_seed(monkeypatch):
    """DN 27 (2026-12-09): the base prints `tesaṃyeva` six times and `tesaññeva` twice, and
    Eᵉ `tesaṃ ñeva`. The word the set iteration met last won, and a set is walked in an
    order that changes with `PYTHONHASHSEED`: the unit came out with 516 or 519 entries from
    one run to the next. The most frequent spelling wins, the first read between equals, in
    the Python and the compiled preparation alike."""
    from foureditions.alignment import collate as C
    assert C.FORMS_S_MOST_FREQUENT
    forma = C.canonical_sandhi('taṇhā')
    assert C.canonical_sandhi('tamhā') == forma                     # two words, one form
    assert C._forms_by_canonical(['tamhā', 'taṇhā', 'taṇhā']) == {forma: 'taṇhā'}
    assert C._forms_by_canonical(['taṇhā', 'tamhā']) == {forma: 'taṇhā'}   # equals: the first read
    assert C._forms_by_canonical(['tamhā', 'taṇhā']) == {forma: 'tamhā'}
    base = ' '.join(['ahosi', 'tesaññeva', 'sattānaṃ'] + ['ahosi', 'tesaṃyeva', 'sattānaṃ'] * 3)
    wit = C._for_collation_words(C._with_origins(
        ' '.join(['ahosi', 'tesaṃ', 'ñeva', 'sattānaṃ'] * 4), []))
    for compilado in (True, False):
        monkeypatch.setattr(C, 'PREP_IN_C', compilado)
        out = str(C._join_divisions(base, wit, {})).split()
        assert [w for w in out if w.startswith('tesa')] == ['tesaṃyeva'] * 4


@pytest.mark.skipif(not (ROOT / 'data' / 'derived' / 'foureditions.json').is_file(),
                    reason='needs the derived units table')
def test_unknown_says_absent_where_the_pts_lacks_the_unit():
    """Tha-ap 555 is not in the PTS Therāpadāna (it ends at Ap ii 511): `unknown` says
    Ee:absent, not Ee:unavailable; Tha-ap 552, which the PTS has, is untouched."""
    from foureditions.apparatus import unknown
    entry = {'cotejados': ['Ce', 'Se']}
    assert 'Ee:absent' in unknown.with_unavailable('', {}, set(), entry, 'Tha-ap 555')
    assert 'Ee:unavailable' in unknown.with_unavailable('', {}, set(), entry, 'Tha-ap 552')


def test_unknown_says_absent_where_the_bjt_lacks_the_unit(monkeypatch):
    """`bjt:ausente` names Cᵉ as `pts:ausente` names Eᵉ (Jorge, 2026-12-09: «Sí, es lo
    correcto»): the unit is absent, not unavailable; one of the same book that is not
    flagged stays as it was, and the two flags together name both editions."""
    from foureditions.apparatus import unknown
    monkeypatch.setattr(unknown, '_absent_table',
                        lambda: {'Mil 1': {'Ce'}, 'Tha-ap 562': {'Ce', 'Ee'}})
    entry = {'cotejados': ['Ee', 'Se']}
    assert 'Ce:absent' in unknown.with_unavailable('', {}, set(), entry, 'Mil 1')
    assert 'Ce:unavailable' not in unknown.with_unavailable('', {}, set(), entry, 'Mil 1')
    assert 'Ce:unavailable' in unknown.with_unavailable('', {}, set(), entry, 'Mil 2')
    # neither edition collated there: the two flags name both, in the order of `ORDER`
    assert unknown.with_unavailable('', {}, set(), {'cotejados': ['Se']},
                                    'Tha-ap 562').split()[:2] == ['Ce:absent', 'Ee:absent']


def test_unknown_says_absent_where_the_table_marks_ke_and_se(monkeypatch):
    """`ke:ausente` and `se:ausente` name their editions as `pts:ausente` names Eᵉ (Jorge,
    2026-12-09: «Sí, con comprobación previa»; the check is the test below). An edition the
    row does not mark stays as it was."""
    from foureditions.apparatus import unknown
    monkeypatch.setattr(unknown, '_absent_table',
                        lambda: {'Mil 1': {'Ce', 'Ke', 'Se'}, 'AN 4.1': {'Ke'}, 'Tha-ap 558': {'Ee', 'Se'}})
    entry = {'cotejados': ['Ee']}
    assert unknown.with_unavailable('', {}, set(), entry, 'Mil 1').split()[:3] \
        == ['Ce:absent', 'Ke:absent', 'Se:absent']
    ke = unknown.with_unavailable('', {}, set(), entry, 'AN 4.1').split()
    assert 'Ke:absent' in ke and 'Ke:unavailable' not in ke and 'Se:unavailable' in ke
    # neither edition collated there: the two flags name both
    se = unknown.with_unavailable('', {}, set(), {'cotejados': ['Ce']}, 'Tha-ap 558').split()
    assert 'Ee:absent' in se and 'Se:absent' in se and 'Se:unavailable' not in se


@pytest.mark.skipif(not (ROOT / 'data' / 'units' / 'tipitaka.json').is_file(),
                    reason='needs the units table')
def test_rows_marked_absent_do_not_locate_the_edition():
    """A row cannot say of an edition both that it lacks the unit and where it prints it: the
    card would print `absent` over a reading. Checked before Kᵉ and Sᵉ entered `ABSENT_FLAGS`
    (2026-12-09): `ke:ausente` has no Cambodian locator in any of its 998 rows; `se:ausente`
    names a Siamese page in nine —the Therāpadāna's (Se) Khu IX 290…— and no lines: nothing
    of Sᵉ is read there."""
    table = json.loads((ROOT / 'data' / 'units' / 'tipitaka.json').read_text(encoding='utf-8'))
    for flag, edition, locator in (('ke:ausente', 'ke', ('file', 'lines')),
                                   ('se:ausente', 'se', ('file', 'lines')),
                                   ('bjt:ausente', 'bjt', ('page',)),
                                   ('pts:ausente', 'pts', ('ref',))):
        both = [u['id'] for u in table if flag in (u.get('flags') or ())
                and any(k in (u.get(edition) or {}) for k in locator)]
        assert not both, (flag, both[:5])


@pytest.mark.skipif(not (ROOT / 'data' / 'units' / 'tipitaka.json').is_file(),
                    reason='needs the units table')
def test_milinda_rows_say_the_bjt_lacks_them():
    """The Sinhalese edition has no Milinda: its 248 rows carry `bjt:ausente`, and no row with
    the flag has a BJT page. The Nettippakaraṇa and the Peṭakopadesa are not marked: the BJT
    has them."""
    table = json.loads((ROOT / 'data' / 'units' / 'tipitaka.json').read_text(encoding='utf-8'))
    mil = [u for u in table if u.get('book') == 'Mil']
    assert len(mil) == 248
    assert all('bjt:ausente' in u['flags'] and not u.get('bjt') for u in mil)
    assert not [u['id'] for u in table if 'bjt:ausente' in (u.get('flags') or ())
                and (u.get('bjt') or {}).get('page') is not None]


@pytest.mark.skipif(not (ROOT / 'data' / 'units' / 'tipitaka.json').is_file(),
                    reason='needs the units table')
def test_rows_of_the_books_the_siamese_canon_lacks_say_so():
    """Jorge, 2026-12-09: «Primero aplica el motivo 1», and on the Milindapañha, which that
    edition prints outside its canon: «Non-Canonical no entra en este proyecto, porque
    pertenece a la lectura comentarial y no al canon pali. Milindapanha en Se queda fuera».
    The Siamese canon, the 45 volumes the engine reads, has no Milindapañha, Nettippakaraṇa
    or Peṭakopadesa. Their 294 rows carry `se:ausente` and no Siamese locator, so the card
    says `Se:absent` there, not `Se:unavailable`; and no row out of quarantine is left
    without a Siamese locator and without the flag."""
    table = json.loads((ROOT / 'data' / 'units' / 'tipitaka.json').read_text(encoding='utf-8'))
    for book, many in (('Mil', 248), ('Nett', 37), ('Peṭ', 9)):
        rows = [u for u in table if u.get('book') == book]
        assert len(rows) == many
        assert all('se:ausente' in u['flags'] and not u.get('se') for u in rows), book
    left = [u['id'] for u in table if not u.get('se') and 'se:ausente' not in (u.get('flags') or ())
            and 'quarantine' not in (u.get('flags') or ())]
    assert not left, left[:5]


@pytest.mark.skipif(not (ROOT / 'data' / 'units' / 'tipitaka.json').is_file(),
                    reason='needs the units table')
def test_an_3_156_is_the_pubbanhasutta_and_its_own_unit():
    """Jorge, 2026-12-09: «aborda las primeras 2». The row `AN 3.156` held two suttas: the VRI
    paragraph, the Sinhalese page, the PTS reference and the SuttaCentral id of the
    Paṭipadāsutta (VRI §157, SuttaCentral an3.156), and the Siamese and Cambodian spans and
    the commentary of the Pubbaṇhasutta (VRI §156). It was in quarantine, so the base of
    AN 3.155 ran through §156 while Sᵉ and Kᵉ held the Vandanāsutta alone, and the gate set
    both aside (0.133; 8 notes said `Se:unavailable`). The row is now the Pubbaṇhasutta,
    collated, and the Paṭipadā's locators are in `AN 3.157`, which stays in quarantine and
    bounds it. Collated alone, AN 3.155 has no notes and AN 3.156 has 15, every edition in."""
    from foureditions.alignment import collate, pali_norm
    from foureditions.sources import ke, se
    table = json.loads((ROOT / 'data' / 'units' / 'tipitaka.json').read_text(encoding='utf-8'))
    row = {u['id']: u for u in table}
    a, b, c = row['AN 3.155'], row['AN 3.156'], row['AN 3.157']
    assert (a['cst']['paragraph'], a['se']['lines'], a['ke']['lines']) == ('155', '9814-9815', '9266-9268')
    assert (b['title'], b['cst']['paragraph'], b['se']['lines'], b['ke']['lines']) == \
        ('Pubbaṇhasuttaṃ', '156', '9817-9841', '9269-9307')
    assert (b['sc']['id'], b['bjt']['file'], b['bjt']['page'], b['pts']['ref']) == ('an3.155', 'an-3-3', 532, 'A i 294')
    assert 'quarantine' not in b['flags']
    assert (c['cst']['paragraph'], c['bjt']['page'], c['pts']['ref']) == ('157', 532, 'A i 295,2')
    assert 'quarantine' in c['flags']
    units = collate._units()
    base = collate.texts(units, collate.locate(units, 'AN 3.155'))[collate.BASE]
    # the unit opens with its own title since 2026-12-12 (docs/PLAN-titulos.md, 2b)
    assert base.startswith('9. vandanāsuttaṃ tisso imā') and 'pubbaṇhasamaya' not in base
    txt = collate.texts(units, collate.locate(units, 'AN 3.156'))
    assert txt[collate.BASE].endswith('paṇṇāsako samatto.') and 'paṭipadā' not in txt[collate.BASE]
    for edition, reader in (('se', se), ('ke', ke)):
        loc = b[edition]
        text = reader._body_of(f"{loc['file']}:{loc['lines']}")
        assert 'pubbaṇhasamaya' in text and 'paṇṇāsako samatto' in text, edition
        score, _ = collate.gate_score(txt[collate.BASE], pali_norm.normalize(text, edition))
        assert score >= collate.WITNESS_THRESHOLD, (edition, score)
    for edition in ('pts', 'bjt', 'ms'):
        score, _ = collate.gate_score(txt[collate.BASE], txt[edition])
        assert score >= collate.WITNESS_THRESHOLD, (edition, score)


@pytest.mark.skipif(not (ROOT / 'data' / 'units' / 'tipitaka.json').is_file(),
                    reason='needs the units table')
def test_the_three_petavatthu_stories_refer_se_and_ke_elsewhere():
    """Jorge, 2026-12-09: «aborda las primeras 2». Sᵉ and Kᵉ print the first verse, «.pe.» and
    the address of the vimāna in the Vimānavatthu (Pv 17 → Vv 83, Pv 37 → Vv 84, Pv 39 → Vv 52).
    They are not collated there, as Eᵉ is not, and every entry names them `referred`, so the
    card says `Se:abbreviated-passage` and `Ke:abbreviated-passage` where 106 notes said
    `unavailable` of each. The address, the vimāna's text and the gate's measure are the
    evidence: without any of them the edition stays out as before. Kᵉ prints the Serissaka
    vimāna (Vv 84) at `55-vv1.txt` 3818–4118: the table used to mark it absent."""
    from foureditions.alignment import collate, pali_norm
    from foureditions.apparatus import unknown
    from foureditions.sources import ke, se
    units = collate._units()
    table = {u['id']: u for u in units}
    assert table['Vv 84']['ke']['lines'] == '3818-4118' and 'ke:ausente' not in table['Vv 84']['flags']
    address = {'se': 'alaṅkato maṭṭhakuṇḍalī .pe. (vimānavatthusmi\u1e41 sattamassa '
                     'sunikkhittavaggassa navamavatthusmi\u1e41 da\u1e6d\u1e6dhabba\u1e41) '
                     'ma\u1e6d\u1e6dhaku\u1e47\u1e0dalipetavatthu pañcama\u1e41.',
               'ke': 'suṇotha yakkhassa ca vāṇijāna ca .pa. (vimānavatthusmi\u1e41 sattamassa '
                     'sunikkhittavaggassa dasamavatthusmi\u1e41 da\u1e6d\u1e6dhabba\u1e41)'}
    own = {'se': 'alaṅkato maṭṭhakuṇḍalī', 'ke': 'suṇotha yakkhassa ca vāṇijāna ca'}
    other = 'kusalā dhammā akusalā dhammā abyākatā dhammā vedanākkhandho saññākkhandho ' \
            'saṅkhārakkhandho viññāṇakkhandho'            # Dhs I.1: shares no word with the vimānas

    def referred(unit: str, edition: str, base: str, printed: str) -> bool:
        report = {}
        collate._LINE_WHOLE_REFERRAL.clear()
        collate._line_referral(units, table[unit], {edition: printed},
                               {collate.BASE: base, edition: own[edition]}, report)
        return bool(report)

    # Sᵉ of Pv 17 with the vimāna's text as the base: referred; without the address, or for
    # another text: not. The Siamese text uses U+1E41 for the dot over m, the regex admits three.
    for unit, edition in (('Pv 17', 'se'), ('Pv 37', 'ke'), ('Pv 39', 'se')):
        loc = table[collate.PTS_VV_REFERRAL[unit]][edition]
        vimana = (ke if edition == 'ke' else se)._body_of(f"{loc['file']}:{loc['lines']}")
        assert referred(unit, edition, vimana, address[edition]), (unit, edition)
        assert not referred(unit, edition, vimana, own[edition]), (unit, edition)
        assert pali_norm.vocabulary_overlap(other, vimana) < collate.WITNESS_THRESHOLD, (unit, edition)
        assert not referred(unit, edition, other, address[edition]), (unit, edition)
    # the collation of Pv 17: neither edition enters, and every entry names both
    report, sheets, collated = {}, {}, []
    txt = collate.texts(units, collate.locate(units, 'Pv 17'), report, sheets)
    out = collate.variantes(txt, report, sheets, collated=collated)
    assert 'Se' not in collated and 'Ke' not in collated and 'Ee' in collated
    assert out and all({'Se', 'Ke', 'Ee'} <= set(v.referred or ()) for v in out)
    assert report['se: peta remitido al Vimānavatthu'] == 'Vv 83'
    assert report['ke: peta remitido al Vimānavatthu'] == 'Vv 83'
    card = unknown.with_unavailable('', {}, set(), {'cotejados': collated,
                                                    'pasaje_remitido': ['Se', 'Ke']}, 'Pv 17')
    assert 'Se:abbreviated-passage' in card.split() and 'Ke:abbreviated-passage' in card.split()


@pytest.mark.skipif(not (ROOT / 'data' / 'derived' / 'foureditions.json').is_file(),
                    reason='needs the derived units table')
def test_pts_window_passes_over_quarantine_rows():
    """«AN 3.37-38» (quarantine, A i 142,14) does not end AN 3.37's PTS window."""
    from foureditions.alignment import collate
    units = collate._units()
    i = collate.locate(units, 'AN 3.37')
    assert 'quarantine' in units[i + 1].get('flags', ())
    assert collate._until_the_next(units, i, collate._pts_page, collate.limit('pts', 287),
                                   same_start_bounds=False) > 142
    assert collate._until_the_next(units, i, collate._pts_page, collate.limit('pts', 287)) == 142


@pytest.mark.skipif(not (ROOT / 'data' / 'derived' / 'foureditions.json').is_file(),
                    reason='needs the derived units table')
def test_pts_implicit_referral_and_short_units():
    """SN 22.123 is printed only by its title (S iii 169): referred whole to SN 22.122.
    SN 52.19 is printed with «satiº bhāº bahu-»: with Feer's abbreviations developed
    (`FEER_EXPANSION`) it is admitted by its words; without them, by letter fragments
    (window against control pages)."""
    from foureditions.alignment import collate
    from foureditions.sources import pts
    if not pts.source_available():
        pytest.skip('needs the PTS source')
    units = collate._units()
    sheets, report = {}, {}
    t = collate.texts(units, collate.locate(units, 'SN 22.123'), report, sheets)
    assert report['pts: sutta impreso solo por título o número'] == 'SN 22.123'
    v = collate.variantes(t, {}, sheets)
    assert v and all(x.referred == ('Ee',) for x in v)
    sheets, report, r2 = {}, {}, {}
    t = collate.texts(units, collate.locate(units, 'SN 52.19'), report, sheets)
    if collate.FEER_EXPANSION:
        assert report['pts: abreviaturas de Feer desarrolladas'] > 0
    else:
        window, control = report['pts: unidad corta, fragmentos en la ventana y en el control']
        assert window >= collate.PTS_SHORT_SHARE and window >= collate.PTS_SHORT_RATIO * control
    collate.variantes(t, r2, sheets)
    if not collate.FEER_EXPANSION:
        assert 'pts: admitida por fragmentos de letras (unidad corta)' in r2
    assert 'Eᵉ' not in (r2.get('testigos descartados') or {}) and 'Ee' not in (r2.get('testigos descartados') or {})


@pytest.mark.skipif(not (ROOT / 'data' / 'derived' / 'foureditions.json').is_file(),
                    reason='needs the derived units table')
def test_pts_sutta_nipata_referral_is_whole():
    """MN 92 and MN 98 are not printed in the PTS MN, which refers to the Sutta Nipāta: every
    entry names Eᵉ as referred, none keeps a reading of the neighbouring suttas."""
    from foureditions.alignment import collate
    from foureditions.sources import pts
    if not pts.source_available():
        pytest.skip('needs the PTS source')
    units = collate._units()
    for uid in ('MN 92', 'MN 98'):
        sheets, report = {}, {}
        t = collate.texts(units, collate.locate(units, uid), report, sheets)
        assert report['pts: sutta remitido al Sutta Nipāta'] == collate.PTS_SN_REFERRAL[uid]
        v = collate.variantes(t, {}, sheets)
        assert v and all(x.referred == ('Ee',) and not x.readings.get('Ee') for x in v), uid


@pytest.mark.skipif(not (ROOT / 'data' / 'derived' / 'foureditions.json').is_file(),
                    reason='needs the derived units table')
def test_pts_petavatthu_referral_to_vimanavatthu():
    """Pv 39 is not printed in the PTS Pv, which refers to Vimānavatthu no. 52: Eᵉ passes the
    gate on the referred text and every entry names it referred, with no reading of its own.
    Since 2026-12-09 Sᵉ and Kᵉ, which print the same reference, are named with it."""
    from foureditions.alignment import collate
    from foureditions.sources import pts
    if not pts.source_available():
        pytest.skip('needs the PTS source')
    units = collate._units()
    sheets, report, r2 = {}, {}, {}
    t = collate.texts(units, collate.locate(units, 'Pv 39'), report, sheets)
    assert report['pts: peta remitido al Vimānavatthu'] == 'Vv 52'
    v = collate.variantes(t, r2, sheets)
    assert 'Ee' not in (r2.get('testigos descartados') or {})
    assert v and all(x.referred == ('Ee', 'Se', 'Ke') and not x.readings.get('Ee') for x in v)


@pytest.mark.skipif(not (ROOT / 'data' / 'derived' / 'foureditions.json').is_file(),
                    reason='needs the derived units table')
def test_pts_start_moves_when_the_page_shows_the_opening():
    """SN 35.103 is cited 21 pages late (S iv 103; it opens on 83): the VRI page holds the
    opening, so the window starts there and keeps the table's length. AN 3.112 is one page
    late and the next sutta repeats its words 2–6: the opening's share decides."""
    from foureditions.alignment import collate
    from foureditions.sources import pts
    if not pts.source_available():
        pytest.skip('needs the PTS source')
    units = collate._units()
    for uid, first, last in (('SN 35.103', 'SN IV 82', 'SN IV 85'), ('AN 3.112', 'AN I 263', 'AN I 265')):
        sheets = {}
        collate.texts(units, collate.locate(units, uid), {}, sheets)
        pages = [r for r, _ in collate._walk_sheets(sheets)['pts']]
        assert (pages[0], pages[-1]) == (first, last), uid


@pytest.mark.skipif(not (ROOT / 'data' / 'derived' / 'foureditions.json').is_file(),
                    reason='needs the derived units table')
def test_patthana_pts_page_from_thai_marks():
    """Paṭṭhāna units start at the Thai's PTS mark; Tikapaṭṭhāna commentary pages are listed."""
    from foureditions.alignment import collate
    from foureditions.sources import pts
    if not pts.source_available():
        pytest.skip('PTS source not available')
    data = json.loads((ROOT / 'data' / 'derived' / 'foureditions.json').read_text())
    units = data if isinstance(data, list) else (
        data.get('units') or data.get('unidades') or list(data.values())[0])
    by_id = {u['id']: u for u in units}
    assert collate._pts_page(by_id['Paṭṭh I.3']) == (51, 7)
    assert collate._pts_page(by_id['Paṭṭh III.1']) == (50, 1)
    assert collate._pts_page(by_id['Paṭṭh II.1']) is None
    skipped = collate._tikap_not_text()
    assert len(skipped) == 148 and {8, 68, 230, 315, 316} <= skipped
    assert collate._tikap_page(70).abbr == 'Tikap II'


@pytest.mark.skipif(not (ROOT / 'data' / 'derived' / 'foureditions.json').is_file(),
                    reason='needs the derived units table')
def test_pts_gate_reads_abbreviations_opened():
    """MN 85 and DN 10: Eᵉ passes the gate on its expanded text and PTS's own repeats."""
    from foureditions.alignment import collate
    from foureditions.alignment import pali_norm as pn
    from foureditions.sources import pts
    if not pts.source_available():
        pytest.skip('PTS source not available')
    repeats = collate._explicit_repeats(pts.book('MN II').book_no, list(range(91, 98)))
    # three: MN I 163–167, MN I 240–249 («p.2406»: p. 240 with footnote call 6) and
    # MN I 167–173; the vocative substituted, «Aggivesana» standing for «Aggivessana»
    assert len(repeats) == 3 and all('rājakumāra' in r for r in repeats)
    assert 'Aggivessana' not in repeats[1] and 'tisso upamā' in repeats[1]
    # within one page: «p. 182 l. 19 to l. 33» (MN II 226–227)
    assert len(collate._explicit_repeats(pts.book('MN II').book_no, [226, 227])) == 4
    # several substitutions paired in order, «…, respectively» (MN I 291)
    assert collate._substitutions('; for adhammacariyā-visamacariyā hoti, for\n'
                                  'dhammacariyā-samacariyā hoti, and for Sāleyyakā substitute\n'
                                  'adhammacārī visamacārī hoti, dhammacārī samacārī hoti,\n'
                                  'and Verañjakā, respectively') == [
        ('adhammacariyā-visamacariyā hoti', 'adhammacārī visamacārī hoti'),
        ('dhammacariyā-samacariyā hoti', 'dhammacārī samacārī hoti'),
        ('Sāleyyakā', 'Verañjakā')]
    # the MN's other form, «&c. as …», with its page forms (MN II 162, 164, 212; MN III 259)
    def found(book, page):
        raw = pts.page(pts.book(book).book_no, page, raw=True).text
        return [(v and v.upper(), a, b) for v, a, b, _, _ in collate._instructions(raw)]
    assert ('I', 343, 349) in found('MN II', 162)
    assert (None, 54, 55) in found('MN II', 164) and (None, 55, 55) in found('MN II', 164)
    assert found('MN II', 212) == [('I', 163, 167), ('I', 240, 247), ('I', 248, 249)]
    assert ('II', 193, 193) in found('MN III', 259)
    assert found('MN II', 79) == []                       # «&c. as above»: no page named
    bhāradvāja = collate._explicit_repeats(pts.book('MN II').book_no, [212])
    assert all('Aggivess' not in r and 'Bhāradvāja' in r for r in bhāradvāja)
    verañjaka = collate._explicit_repeats(pts.book('MN I').book_no, [291])[0]
    assert 'visamacariyā hoti' not in verañjaka.replace('-\n', '').replace('- ', '')
    assert verañjaka.count('Verañjakā') >= 3
    units = collate._units()
    for uid in ('MN 85', 'DN 10'):
        i = collate.locate(units, uid)
        report, sheets = {}, {}
        txt = collate.texts(units, i, report, sheets)
        assert pn.vocabulary_overlap(txt[collate.BASE], txt['pts']) < collate.WITNESS_THRESHOLD
        assert collate._expanded_overlap(txt[collate.BASE], txt['pts'], sheets) \
            >= collate.WITNESS_THRESHOLD
    # the window ends on the page where the next unit begins: MN 94's reaches MN II 164,
    # whose instructions are MN 95's (the words before them are not MN 94's)
    i = collate.locate(units, 'MN 94')
    report, sheets = {}, {}
    txt = collate.texts(units, i, report, sheets)
    assert report.get('pts: pasajes remitidos por la PTS') == 1


def test_referred_span_is_the_densest_stretch():
    """The span a borrowed passage covers in the base leaves out formulas shared elsewhere."""
    from foureditions.alignment import collate
    formula = 'evaṃ me sutaṃ ekaṃ samayaṃ'.split()
    passage = 'so kho ahaṃ aparena samayena daharova samāno susukāḷakeso bhadrena yobbanena'.split()
    base = formula + ['x'] * 100 + ['y'] * 3 + passage + ['z'] * 60 + formula
    spans = collate._referred_spans(base, [' '.join(formula + passage)])
    assert spans == [(103 + len(formula), 103 + len(formula) + len(passage) - 1)]


@pytest.mark.skipif(not (ROOT / 'data' / 'derived' / 'foureditions.json').is_file(),
                    reason='needs the derived units table')
def test_vv_expansion_and_thag_implicit_referral():
    """Vv 55 (expanded as Vv 54 by the instruction of Vv p. 86) and Thag 3.15 (printed only by
    its first words; the verses are Paccaya's, Th 29): Eᵉ passes the gate and marks notes as
    referred; Thag 3.15 wholly."""
    from foureditions.alignment import collate
    from foureditions.sources import pts
    if not pts.source_available():
        pytest.skip('needs the PTS source')
    units = collate._units()
    for uid, whole in (('Vv 55', False), ('Thag 3.15', True)):
        sheets, report, r2 = {}, {}, {}
        t = collate.texts(units, collate.locate(units, uid), report, sheets)
        v = collate.variantes(t, r2, sheets)
        assert 'Ee' not in (r2.get('testigos descartados') or {}), uid
        refd = [x for x in v if 'Ee' in (x.referred or ())]
        assert refd and (len(refd) == len(v)) == whole, uid


def test_an_approved_parallel_edition_raises_the_score_of_the_same_reading():
    """Each edition with the same reading in the same note that entered divides by
    `ATTESTED_BY` the doubt left; a silence never gains (Jorge, 2026-12-13)."""
    from foureditions.apparatus import collated
    low = lambda q, como='ni una ni otra', form='otro número de palabras (±1)': (
        f'puntaje {q:.2f}, bajo el umbral 0.93', como, q, form)
    notes = [
        {'_k': 0, 'lema': 'paraṃ maraṇā', 'testigos': {
            'Ee': {'lectura': 'param maraṇā'}, 'Se': {'lectura': 'parammaraṇā'},
            'Ke': {'lectura': 'parammaraṇā'}, 'Ce': {'lectura': 'parama'}}},
        # silences: not raised, whoever else is silent there
        {'_k': 1, 'lema': 'kho', 'testigos': {
            'Ee': {'silencio': 'om.'}, 'Se': {'silencio': 'om.'}, 'Ke': {'silencio': 'abbr.'}}},
        # nobody approved: nothing attests
        {'_k': 2, 'lema': 'kho', 'testigos': {'Se': {'lectura': 'ca'}, 'Ke': {'lectura': 'ca'}}},
        # a piece of the lemma; a set-aside that is not for the score
        {'_k': 3, 'lema': 'cāti', 'testigos': {
            'Ee': {'lectura': 'ti'}, 'Ce': {'lectura': 'ti'}, 'Se': {'lectura': 'ti'}}},
        # too low for one edition, enough for two
        {'_k': 4, 'lema': 'a b', 'testigos': {
            'Ee': {'lectura': 'c'}, 'Se': {'lectura': 'c'}, 'Ce': {'lectura': 'c'}}}]
    excluded = {(0, 'Se'): low(.74), (0, 'Ke'): low(.74), (0, 'Ce'): low(.74),
                (1, 'Se'): low(.37), (1, 'Ke'): low(.92, 'contradicha', 'silencio'),
                (2, 'Se'): low(.37), (2, 'Ke'): low(.37),
                (3, 'Ce'): low(.3, form='la lectura es un trozo del lema'),
                (3, 'Se'): ('grafía', '', .99, ''),
                (4, 'Se'): low(.29), (4, 'Ce'): low(.5)}
    counts = {}
    collated._attest(notes, excluded, counts)
    assert set(excluded) == {(0, 'Ce'), (1, 'Se'), (1, 'Ke'), (2, 'Se'), (2, 'Ke'), (3, 'Ce'), (3, 'Se'),
                             (4, 'Se')}
    assert notes[0]['puntajes'] == {'Se': .974, 'Ke': .974}
    assert 'puntajes' not in notes[1]
    assert sum(counts.values()) == 3
    collated._attest(notes, excluded, counts)       # next round: `Ce` entered, so `Se` has two
    assert (4, 'Se') not in excluded and notes[4]['puntajes']['Se'] == .993
    assert set(excluded) == {(0, 'Ce'), (1, 'Se'), (1, 'Ke'), (2, 'Se'), (2, 'Ke'), (3, 'Ce'), (3, 'Se')}


def test_nidana_abbreviated_forms_enter_by_form():
    """«Sāvatthinidānaṃ»: Eᵉ «sāvatthi», Sᵉ «sāvatthī», Cᵉ «sāvatthiyaṃ» are the editions' own
    short forms; a reading with a neighbour's word attached is not."""
    from foureditions.apparatus import collated
    note = {'lema': 'Sāvatthinidānaṃ', 'testigos': {
        'Ee': {'lectura': 'sāvatthi'}, 'Se': {'lectura': 'sāvatthī'},
        'Ce': {'lectura': 'sāvatthiyaṃ'}, 'Ke': {'lectura': 'rūpa sāvatthi'}}}
    assert [collated._nidana_form(note, s) for s in ('Ee', 'Se', 'Ce', 'Ke')] == [True, True, True, False]


def test_nidana_forms_are_declared_on_the_note(monkeypatch):
    """The editions whose reading entered by its form are named in the note's `declared`, so a
    reader knows why they stand without `agree2`/`agree3`; another reading is not."""
    from foureditions.apparatus import collated
    monkeypatch.setattr(collated, 'NIDANA_FORMS', True)     # off since 2026-12-13
    note = {'lema': 'sāvatthinidānaṃ', 'posicion': 1, 'testigos': {
        'Ee': {'lectura': 'sāvatthi'}, 'Ke': {'lectura': 'sāvatthiyaṃ'},
        'Se': {'lectura': 'rūpa sāvatthi'}}}
    xml = collated.entry_note(1, note, ' Eᵉ sāvatthi; Kᵉ sāvatthiyaṃ; Sᵉ rūpa sāvatthi', {})
    assert ' declared="Ee Ke"' in xml
    other = {**note, 'lema': 'rājagahe'}
    assert ' declared=' not in collated.entry_note(1, other, ' Eᵉ sāvatthi', {})


def test_feer_abbreviations_developed_on_the_page():
    """Feer's `°` groups are read as the table develops them, a word split at the line end
    included («sammāsambud- / dhassa°»); the page with no table entry stays as printed."""
    from foureditions.alignment import collate as C
    C._FEER.clear()
    C._FEER.update({'SN X 1': [([(1, 3), (1, 6)], 'a1 ariyaṃ aṭṭhaṅgikaṃ'),
                               ([(3, 0)], 'sammāsambuddhassa pubbeva')]})
    try:
        page = 'Ev a° a° maggaṃ\narahato sammāsambud-\ndhassa° pe'
        assert C._feer_expanded('SN X 1', page) == \
            'Ev a1 ariyaṃ aṭṭhaṅgikaṃ maggaṃ\narahato sammāsambuddhassa pubbeva pe'
        assert C._feer_expanded('SN X 2', page) == page
    finally:
        C._FEER.clear()


def test_feer_developed_words_are_marked():
    """The developed words are those the printed text lacks in sequence; they carry the
    `FEER_REF` origin, by which an Eᵉ reading made of them is given as `abbr.`."""
    from foureditions.alignment import collate as C
    dev = C._feer_developed('ev ariyaṃ aṭṭhaṅgikaṃ maggaṃ', 'ev qnullq qnullq maggaṃ')
    assert dev == frozenset({1, 2})
    t = C._feer_marked(C.Text(['ev', 'ariyaṃ', 'aṭṭhaṅgikaṃ', 'maggaṃ']), dev)
    assert [C.origin_of(w)[:1] for w in t.split()] == [(), ((C.FEER_REF, 2),), ((C.FEER_REF, 3),), ()]


def test_nidana_opening_found_on_its_line():
    """SN III 19: Feer prints «1 Sāvatthi ║ ║ Tatra ║ voca ║ ║» after the sutta's title; the
    line is the unit's introduction, written «Sāvatthinidānaṃ» and without «tatra voca». A line
    where the form is narrative («Sāvatthiyaṃ piṇḍāya caritvā») is not an introduction."""
    from foureditions.alignment import collate
    base = 'Sāvatthinidānaṃ. Rūpaṃ, bhikkhave, aniccaṃ atītānāgataṃ'
    pages = [('SN III 19', 'hotīti ║ ║\n\n Atītānāgatapaccuppanna \n1 Sāvatthi ║ ║ Tatra ║ voca ║ ║\n'
                           '2 Rūpam bhikkhave aniccam atītānāgataṃ')]
    got = collate._nidana_rewrite(pages, base, 'SN III 19')
    assert got is not None
    (ref, text), = got[0]
    assert '1 Sāvatthinidānaṃ ║' in text and 'voca' not in text
    assert got[1][0] == 'Sāvatthi'
    narrative = [('SN I 77', 'x\nSāvatthiyaṃ piṇḍāya caritvā pacchābhattaṃ\nRūpam bhikkhave')]
    assert collate._nidana_rewrite(narrative, base, 'SN I 77') is None


def test_a_number_range_is_numbering_not_an_abbreviation():
    """«1-3» on a PTS page numbers several suttas (editorial), it is not an abbreviation mark
    (`silence.RANGE_IS_MARK`); «…pe…», «la» and «°» still are."""
    from foureditions.verification import silence
    assert not silence.is_mark('1-3') and not silence.is_mark('1–6')
    assert silence.is_mark('…pe…') and silence.is_mark('la') and silence.is_mark('yāva°')


def test_ee_validator_locates_a_reading_between_its_neighbours():
    """`ee_validators.locate`: the reading between the VRI's neighbours on word boundaries,
    spelling-blind; two copies give two places, a broken neighbour none."""
    from foureditions.verification import ee_validators as V
    from foureditions.verification import silence as S
    page = [c for _, c in S.tokens('evaṃ me sutaṃ ekaṃ samayaṃ bhagavā sāvatthiyaṃ viharati jetavane')]
    c = lambda t: [S.canon(w) for w in t.split()]
    assert V.locate(page, c('samayaṃ bhagavā'), c('sāvatthiyam'), c('viharati jetavane')) == [6]
    assert V.locate(page + page, c('samayaṃ bhagavā'), c('sāvatthiyaṃ'), c('viharati jetavane')) == [6, 15]
    assert V.locate(page, c('samayaṃ bhagavā'), c('sāvatthiyaṃ'), c('vasati jetavane')) == []


def test_ee_validator_scope_leaves_out_yamaka_cullaniddesa_and_patthana():
    from foureditions.verification import ee_validators as V
    assert V.out_of_scope('Yam I.1', ' n="1"') and V.out_of_scope('Nidd II 5', ' n="1"')
    # all the Paṭṭhāna, whatever the note says: with `Ee="absent"` it was let in (2026-12-21)
    for a in (' n="1"', ' Ee="absent"', ' Ee="1.2"'):
        assert V.out_of_scope('Paṭṭh V.1', a) and V.out_of_scope('Paṭṭh I.3', a)
    assert not V.out_of_scope('SN 12.38', ' n="1"') and not V.out_of_scope('Nidd I 1', ' n="1"')


@pytest.mark.skipif(not (ROOT / 'data' / 'derived' / 'foureditions.json').is_file(),
                    reason='needs the derived units table')
def test_the_engine_reads_no_pts_text_where_ee_is_out_of_scope(monkeypatch):
    """`docs/rules.md`, «Where Eᵉ is out of scope». Eᵉ entered in Yam I.4, Paṭṭh I.1, I.2 and
    III.1, and once in Paṭṭh I.3 with some 10,000 false omissions (2026-12-21). Since 2026-12-24 the
    Paṭṭhāna's own path gives its texts; the general engine still reads none there."""
    from foureditions.alignment import collate, own_path
    units = collate._units()
    out = [i for i, u in enumerate(units) if u['id'].split()[0] in ('Yam', 'Paṭṭh')
           or u['id'].startswith('Nidd II ')]
    if not out:
        pytest.skip('needs the whole units table')
    assert all(collate.ee_out_of_scope(units[i]['id']) for i in out)
    assert sum(collate.ee_out_of_scope(u['id']) for u in units) == len(out)
    by_id = {u['id']: i for i, u in enumerate(units)}
    for unit in ('Yam I.1', 'Yam I.4', 'Paṭṭh I.1', 'Paṭṭh I.2', 'Nidd II 5', 'Nidd II 23'):
        for on in (True, False):
            monkeypatch.setattr(own_path, 'ON', on)
            sheets = {}
            got = collate.texts(units, by_id[unit], {}, sheets=sheets)
            own = on and unit.startswith('Paṭṭh')
            assert got.get('vri') and ('pts' in got) == ('pts' in sheets) == own, unit
    assert collate.texts(units, by_id['Nidd I 1'], {}).get('pts')


def test_card_carries_the_form_of_spelling_vowel_and_title():
    """Jorge, 2026-12-08 («B»): spelling, long/short vowel and title leave the set-aside readings;
    the edition stays out of the note and the card shows the form it prints (`unknown-reading`)."""
    from foureditions.apparatus import unknown as U
    entry = {'cotejados': ['Ce', 'Ee', 'Se', 'Ke'], 'apartan': {
        'Ee': {'que': {'lectura': 'avyākatā'}, 'por': 'grafía: vya/bya'},
        'Ce': {'que': {'lectura': 'sariputtaṃ'}, 'por': 'variante de vocal larga/breve o retrofleja sin atestiguar en su edición'},
        'Se': {'que': {'silencio': 'om.'}, 'por': 'título o colofón de la VRI: solo se anota un título contra otro título'},
        'Ke': {'que': {'lectura': 'paṭhamo vaggo'}, 'por': 'título o colofón de la VRI: solo se anota un título contra otro título'}}}
    readings = {}
    value, nothing = U.value_of({}, set(), entry, {}, 'abyākatā', readings)
    assert value == 'Ce:vowel Ee:spelling Ke:heading Se:absent-heading' and not nothing
    assert readings == {'Ee': 'avyākatā', 'Ce': 'sariputtaṃ', 'Ke': 'paṭhamo vaggo'}
    assert U.reading_value(readings) == 'Ce:sariputtaṃ|Ee:avyākatā|Ke:paṭhamo vaggo'


def test_card_form_is_the_whole_word_where_the_record_keeps_a_part():
    """`unknown.full_form`: the part that differs put in its place in the lemma, where one place
    is nearest; else the part as it is."""
    from foureditions.apparatus.unknown import full_form as F
    assert F('surāmerayamajjapamādaṭṭhānā', 'sūrā-') == 'sūrāmerayamajjapamādaṭṭhānā'
    assert F('abhijjhābyāpādo', '-vyāpādo') == 'abhijjhāvyāpādo'
    assert F('kusalābyākatā', '-āvy-') == 'kusalāvyākatā'
    assert F('addhānamaggappaṭippanno', '-ppaṭipanno') == 'addhānamaggappaṭipanno'
    assert F('taṃpayogappaṭippassaddhattā', '-pa-') == '-pa-'
    assert F('evaṃ', 'evam') == 'evam'


def test_printed_page_is_one_more_route(monkeypatch):
    """`verify.PRINTED_PAGE`: a reading the page confirmed counts one route more; with one other it
    passes, alone it is «solo … un camino: página»; another reading or a v.l. does not count."""
    from foureditions.verification import verify as ve
    monkeypatch.setattr(ve, 'PRINTED_PAGE', True)     # off since 2026-12-13
    monkeypatch.setattr(ve, 'confirmed_by_page', lambda: {('SN 1.1', 41, 'Ee'): ve.letters('sāvatthiyaṃ')})
    monkeypatch.setattr(ve, '_place', lambda p: {('SN 1.1', 3): 41}.get((p['unidad'], p['nota'])))
    p = {'unidad': 'SN 1.1', 'nota': 3, 'edicion': 'Ee', 'clase': 'lectura', 'aparato': False,
         'lectura': 'sāvatthiyaṃ'}
    one = {'letras': False, 'orden': True, 'general': False}
    none = {c: False for c in ve.ROUTES}
    assert ve._of_the_routes(p, one) == (True, '', 2)
    assert ve._of_the_routes(p, none)[1] == 'solo la reconstruye un camino: página'
    assert ve._of_the_routes({**p, 'lectura': 'sāvatthi'}, one)[0] is False
    assert ve._of_the_routes({**p, 'aparato': True}, one)[0] is False


def test_printed_page_lets_a_set_aside_reading_in(monkeypatch):
    from foureditions.apparatus import collated
    monkeypatch.setattr(collated, 'confirmed_by_page', lambda: {('SN 1.1', 7, 'Ee'): 'sāvatthiyaṃ'})
    note = {'_k': 2, 'posicion': 7, 'testigos': {'Ee': {'lectura': 'Sāvatthiyaṃ'}, 'Ce': {'lectura': 'sāvatthiyaṃ'}}}
    assert collated._by_page('SN 1.1', note, 'Ee')
    assert not collated._by_page('SN 1.1', note, 'Ce')
    assert not collated._by_page('SN 1.2', note, 'Ee')
    assert collated._by_page('SN 1.1', {**note, '_k': 90}, 'Ee')          # renumbered: the same place
    assert not collated._by_page('SN 1.1', {**note, 'posicion': 8}, 'Ee')


def test_an_omission_the_collations_check_contradicts_is_not_published():
    """Jorge, 2026-12-10 (option A): an omission set aside by the score of the cell «el testigo la
    trae» goes on the card as `absent-refuted`, not into the note as an unreliable absence; other
    set-aside absences stay `absent`."""
    import collections
    from foureditions.apparatus import unknown as U
    told = collections.Counter()
    mark = U.refuted_reason()
    # the score of the cell «el testigo la trae», whatever the reliability table in force says
    from foureditions.apparatus import collated
    assert mark == f"puntaje {collated.puntaje('omisión', 'silencio', collated.REFUTED_OMISSION):.2f},"
    entry = {'apartan': {'Ce': {'que': {'silencio': 'om.'}, 'por': mark + ' bajo el umbral 0.93'},
                         'Ke': {'que': {'silencio': 'om.'}, 'por': 'puntaje 0.44, bajo el umbral 0.93'}}}
    set_aside = {'Se': (mark + ' bajo el umbral 0.93', 'omisión', '')}
    value = U.with_refuted('Ce:absent Ke:absent Se:absent Ee:base', entry, set_aside, told)
    assert value == 'Ce:absent-refuted Ke:absent Se:absent-refuted Ee:base'
    assert told['omisiones que la comprobación del cotejo contradice'] == 2
    # since 2026-12-11 (Jorge: «todas deben ir») it goes into the note too, as an unreliable omission
    assert U.unreliable_of('Ce', 'absent-refuted', entry, '') == {'silence': 'absent'}
    assert 'absent-refuted' in U.CAUSES and 'absent-refuted' in U.MEANS


def test_set_aside_readings_enter_the_note_as_unreliable():
    """Jorge, 2026-12-09: Eᵉ's set-aside reading or omission goes into the note, `unreliable="true"`;
    the card no longer names Eᵉ there; without a text, what the record says it does there. `Ms`
    stands here for an edition whose set-aside reading stays on the card: Cᵉ shares Eᵉ's procedure
    since the same day, Sᵉ and Kᵉ since 2026-12-10, and none of them can stand for it."""
    from foureditions.apparatus import unknown as U
    entry = {'apartan': {'Ee': {'que': {'silencio': 'abbr.'}, 'por': 'puntaje 0.91'}}}
    readings, texts = {'Ms': 'x'}, {'Ee': 'bhikkhunī-'}
    a = {'n': '3', 'Ee': '1.2'}
    value, rdgs = U.with_unreliable('Ms:variant Ee:variant Se:base', readings, texts, entry, a, 'SN 1.1',
                                    'bhikkhunisaṅghe')
    # since 2026-12-11 (Jorge: «todas deben ir») Mᵉ's goes into the note too
    assert value == 'Se:base'
    assert rdgs == ('<rdg wit="Ms" reading="x" unreliable="true"/>'
                    '<rdg wit="Ee" reading="bhikkhunīsaṅghe" unreliable="true"/>')
    value, rdgs = U.with_unreliable('Ee:variant', {}, {}, entry, a, 'SN 1.1')
    assert rdgs == '<rdg wit="Ee" silence="abbreviates" unreliable="true"/>' and value == ''
    assert U.with_unreliable('Ee:absent', {}, {}, {}, a, 'SN 1.1')[1] == '<rdg wit="Ee" silence="absent" unreliable="true"/>'
    # where Eᵉ is not measured, since 2026-12-11 its omission goes into the note too
    assert U.with_unreliable('Ee:absent', {}, {}, {}, {'n': '3'}, 'Yam I.1') == \
        ('', '<rdg wit="Ee" silence="absent" unreliable="true"/>')
    assert U.with_unreliable('Ee:variant', {}, {}, {}, a, 'SN 1.1') == ('Ee:variant', '')
    assert U.cited_of('<app lemma="x"><rdg wit="Ee" reading="y" unreliable="true"/></app>') == {}


def test_unreliable_reading_carries_its_pts_page():
    """Jorge, 2026-12-09: the scan of an unreliable reading was "not available": the note cites no
    page of Eᵉ. The reading carries the page of the P mark at its place, as cited notes do."""
    from foureditions.apparatus import unknown as U
    from foureditions.rendering import facsimile
    key = U.page_of_unreliable('<app lemma="x" page-P="1.0012">', 'MN')
    assert key == facsimile.citation_pts_key('MN', '1.12') or key == ''
    assert U.page_of_unreliable('<app lemma="x" page-P="4.0123">', 'Ja') == ''
    assert U.page_of_unreliable('<app lemma="x">', 'MN') == ''
    _, rdgs = U.with_unreliable('Ee:absent', {}, {}, {}, {'n': '3'}, 'SN 1.1', facs='pts:SN:I:2')
    assert rdgs == '<rdg wit="Ee" silence="absent" facs="pts:SN:I:2" unreliable="true"/>'


def test_the_set_aside_readings_of_ce_enter_the_note_as_unreliable(monkeypatch):
    """Jorge, 2026-12-09: «lo que muestre Ee, debe mostrar Ce»; «es copiar lógica y procedimiento
    según sea posible». Cᵉ's set-aside reading and omission go into the note as Eᵉ's do, and the
    card no longer names Cᵉ there. Its reading carries the word address the collation checked on
    its page (Dhs I.2: «avyāpādo» at `ap-dhs:26#101`), never the page of a P mark; nothing where
    the collation checked none, nor for an omission. In the books where Eᵉ is not measured, Eᵉ
    stays on the card and Cᵉ goes on."""
    from foureditions.apparatus import unknown as U
    from foureditions.sources import raw_map
    assert U.UNRELIABLE == ('Ee', 'Ce', 'Se', 'Ke', 'Ms')     # Mᵉ since 2026-12-11
    monkeypatch.setattr(raw_map, 'raw_span', lambda siglum, start, end: None)
    where = {'start': ['ap-dhs:26', 101], 'end': ['ap-dhs:26', 101], 'check': 'literal'}
    entry = {'apartan': {'Ce': {'que': {'lectura': 'avyāpādo'}, 'por': 'grafía: vya/bya',
                                 'direccion': where}}}
    assert U.address_of(entry, 'Ce') == {'at': 'ap-dhs:26#101', 'at-check': 'literal'}
    assert U.address_of({'apartan': {'Ce': {'direccion': {**where, 'check': 'transformed'}}}}, 'Ce') == {}
    assert U.address_of({'apartan': {'Ce': {}}}, 'Ce') == {}
    texts = {'Ce': 'avyāpādo', 'Ee': 'avyāpādo'}
    value, rdgs = U.with_unreliable('Ce:variant Ee:variant', {}, texts, entry, {'n': '3'}, 'Dhs I.2',
                                    'abyāpādo', facs='pts:Dhs:0:26')
    assert value == ''
    # no `set-aside` since 2026-12-11 («el atributo set-aside está en contra de la política de
    # transparencia»): a rule's reading is a reading again (`collated.CRITERION_AS_READINGS`), so
    # what reaches this module is unreliable
    assert rdgs == ('<rdg wit="Ce" reading="avyāpādo" at="ap-dhs:26#101" at-check="literal" '
                    'unreliable="true"/>'
                    '<rdg wit="Ee" reading="avyāpādo" facs="pts:Dhs:0:26" unreliable="true"/>')
    entry = {'apartan': {'Ce': {'que': {'silencio': 'om.'}, 'por': 'puntaje 0.40, bajo el umbral 0.93'}}}
    assert U.with_unreliable('Ce:absent', {}, {}, entry, {'n': '3'}, 'Dhs I.2', 'abyāpādo',
                             facs='pts:Dhs:0:26') == ('', '<rdg wit="Ce" silence="absent" unreliable="true"/>')
    entry = {'apartan': {'Ce': {'que': {'lectura': 'avyāpādo'}, 'por': 'puntaje 0.40, bajo el umbral 0.93'}}}
    value, rdgs = U.with_unreliable('Ce:variant Ee:variant', {}, texts, entry, {'n': '1'}, 'Yam I.1',
                                    'abyāpādo')
    # where Eᵉ is not measured, since 2026-12-11 Eᵉ goes into the note too
    assert value == '' and rdgs == ('<rdg wit="Ce" reading="avyāpādo" unreliable="true"/>'
                                    '<rdg wit="Ee" reading="avyāpādo" unreliable="true"/>')


def test_the_page_of_ce_is_read_in_the_file_the_collation_cites():
    """`xml_notes.bjt_page` with the file: one volume of the BJT holds several files, and two
    files of MN I share a page number (`mn-1` and `mn-1-2`, p. 154). The validator of Cᵉ reads the
    page in the file the collation cites (`file:page`); with no file, in the first that has it."""
    from foureditions.apparatus import xml_notes
    if not (ROOT / 'data' / 'raw' / 'bjt-roman').is_dir():
        pytest.skip('BJT source not available')
    assert xml_notes.bjt_page('mn', '1.154', 'mn-1-2')['cita'].endswith('(mn-1-2:154)')
    assert xml_notes.bjt_page('mn', '1.154')['cita'].endswith('(mn-1:154)')
    assert xml_notes.bjt_page('mn', '1.154', 'mn-1-3')['falta']


@pytest.mark.skipif(not (ROOT / 'data' / 'derived' / 'foureditions.json').is_file(),
                    reason='needs the derived units table')
def test_the_page_of_ce_bears_out_a_set_aside_reading(tmp_path, monkeypatch):
    """Jorge, 2026-12-09 («Hazlo»): the printed page is one more route for Cᵉ as it is for Eᵉ. The
    record keeps the page of the note beside each set-aside reading of Cᵉ, and the validator of Cᵉ
    reads that page there. Dhs I.2: «viriyaṃ virindriyaṃ viriyabalaṃ», set aside with 0.69, is once
    on `ap-dhs:30` between its neighbours, where the engine put it — `validada`, and a row of the
    confirmations. Another origin than the score or one route alone makes no row."""
    from foureditions.apparatus import collated, xml_notes
    from foureditions.verification import silence as S, verify_ce as V
    data = json.loads((ROOT / 'data' / 'derived' / 'foureditions.json').read_text(encoding='utf-8'))
    units = data if isinstance(data, list) else (data.get('units') or data.get('unidades')
                                                 or list(data.values())[0])
    if 'Dhs I.2' not in {u['id'] for u in units}:
        pytest.skip('needs the whole units table')
    xml_dir, sidecar = ROOT / 'build' / 'collated' / 'tipitaka-collated', ROOT / 'build' / 'collated'
    if not (xml_dir / 'abh01m.mul.xml').is_file() or not (sidecar / 'informes' / 'notas-del-xml.json').is_file():
        pytest.skip('needs the published XML (run `regenerate`)')
    monkeypatch.setenv('COLACIONADA_CACHE', str(tmp_path))
    monkeypatch.setattr(xml_notes, 'XML', str(xml_dir))
    S._raw.cache_clear()

    # composed as the collation published it: with the reviewer, which alone sets scores aside. With
    # a threshold no score reaches: since the table of 2026-12-13 no reading of Cᵉ falls here
    monkeypatch.setattr(collated, 'THRESHOLD', 1.01)
    notas = collated.aparato('Dhs I.2')['acta']['notas']
    apartadas = [nt['apartan']['Ce'] for nt in notas if (nt.get('apartan') or {}).get('Ce')]
    assert apartadas and all(x['pagina'] == x['direccion']['start'][0] for x in apartadas
                             if (x.get('direccion') or {}).get('check') == 'literal')

    def ce(nt):
        return ((nt.get('testigos') or {}).get('Ce')
                or (nt.get('apartan') or {}).get('Ce', {}).get('que') or {}).get('lectura')

    lema, lectura = 'vīriyaṃ vīriyindriyaṃ vīriyabalaṃ', 'viriyaṃ virindriyaṃ viriyabalaṃ'
    nota = next(nt for nt in notas if nt.get('lema') == lema and ce(nt) == lectura)
    assert nota['paginas']['Ce'] == 'ap-dhs:30'
    # the published note of that lemma at that place: its key is of the collation that published it
    raw = (xml_dir / 'abh01m.mul.xml').read_text(encoding='utf-16')
    raw = raw[raw.index(' unit="Dhs I.2"'):]
    n = int(re.search(r'<note type="collation" n="(\d+)"(?:(?!</note>).)*?<app lemma="%s" base-position="%d"'
                      % (lema, nota['posicion']), raw, re.S).group(1))
    row = {'archivo': 'abh01m', 'unidad': 'Dhs I.2', 'n': n, 'k': nota['_k'],
           'posicion': nota['posicion'], 'lema': lema,
           'apartada': lectura, 'origen': 'apartada: puntaje 0.69, bajo el umbral 0.93',
           'pagina': nota['paginas']['Ce']}
    out = V.validate_variant(row)
    assert (out['veredicto'], out['comprobacion'], out['ref'], out['pagina_lee']) == (
        'validada', '', 'ap-dhs:30', lectura)
    assert abs(out['lugar'] - out['motor']) <= V.NEAR
    assert [x['posicion'] for x in V.confirmed([out])] == [nota['posicion']]
    assert V.confirmed([{**out, 'origen': 'apartada: escribe en extenso lo que la VRI abrevia'}]) == []
    S._raw.cache_clear()


def test_the_confirmations_keep_the_rows_of_the_other_editions(tmp_path, monkeypatch):
    """`verify_ce.write_confirmed` rewrites the rows of Cᵉ only: those of Eᵉ stay, and so do those
    of Cᵉ whose note is no longer set aside (a reading that entered by its row: without it the next
    collation would set it aside again). The collation then lets the reading of Cᵉ in, matched on
    the unit, the place and its siglum, as it does Eᵉ's."""
    from foureditions.config import runtime
    from foureditions.apparatus import collated
    from foureditions.verification import verify_ce as V
    (tmp_path / 'editorial' / 'cotejo').mkdir(parents=True)
    target = tmp_path / 'editorial' / 'cotejo' / 'pagina-confirmada.json'
    ee = {'unidad': 'SN 1.1', 'n': 3, 'posicion': 41, 'testigo': 'Ee', 'lectura': 'sāvatthiyaṃ'}
    entro = {'unidad': 'Dhs I.2', 'n': 5, 'posicion': 8, 'testigo': 'Ce', 'lectura': 'saddhā'}
    todavia = {'unidad': 'Dhs I.2', 'n': 9, 'posicion': 9, 'testigo': 'Ce', 'lectura': 'otra'}
    antes = {'unidad': 'Dhs I.2', 'n': 17, 'posicion': 21, 'testigo': 'Ce', 'lectura': 'viriyaṃ'}
    target.write_text(json.dumps({'descripcion': 'antes', 'lecturas': [ee, entro, todavia, antes]}),
                      encoding='utf-8')
    monkeypatch.setattr(runtime, 'project_path', lambda *parts: str(tmp_path.joinpath(*parts)))
    monkeypatch.setattr(V, 'workspace_root', lambda: str(tmp_path))
    lectura = 'viriyaṃ virindriyaṃ viriyabalaṃ'
    hoy = [{'unidad': 'Dhs I.2', 'n': 30, 'k': 2, 'posicion': 21, 'testigo': 'Ce', 'lema': 'vīriyaṃ vīriyindriyaṃ vīriyabalaṃ',
            'apartada': lectura, 'origen': 'apartada: puntaje 0.69, bajo el umbral 0.93',
            'veredicto': 'validada', 'pagina_lee': lectura, 'ref': 'ap-dhs:30'},
           {'unidad': 'Dhs I.2', 'n': 9, 'k': 1, 'posicion': 9, 'testigo': 'Ce', 'lema': 'x', 'apartada': 'otra',
            'origen': 'apartada: puntaje 0.50, bajo el umbral 0.93', 'veredicto': 'otra',
            'pagina_lee': '', 'ref': ''}]
    path, rows, kept = V.write_confirmed(hoy)
    assert path == target and kept == [ee, entro]
    with open(target, encoding='utf-8') as fh:
        assert json.load(fh)['lecturas'] == [ee, entro, rows[0]]
    assert (rows[0]['testigo'], rows[0]['posicion'], rows[0]['lectura'], rows[0]['por']) == (
        'Ce', 21, lectura, 'puntaje 0.69, bajo el umbral 0.93')
    monkeypatch.setattr(collated, 'CONFIRMED_BY_PAGE', str(target))
    collated.confirmed_by_page.cache_clear()
    note = {'posicion': 21, 'testigos': {'Ce': {'lectura': lectura}}}
    assert collated._by_page('Dhs I.2', note, 'Ce')
    assert collated._by_page('Dhs I.2', {'posicion': 8, 'testigos': {'Ce': {'lectura': 'saddhā'}}}, 'Ce')
    assert not collated._by_page('Dhs I.2', {**note, 'posicion': 9}, 'Ce')      # the page did not bear it out
    assert not collated._by_page('Dhs I.2', {**note, 'testigos': {'Ce': {'lectura': 'otra'}}}, 'Ce')
    collated.confirmed_by_page.cache_clear()


def test_readings_not_cited_are_shown_after_the_mark():
    """Jorge, 2026-12-11: «de qué sirve mostrar todo si escondes su contenido?». The readings
    `unknown` puts in the note are also in its visible text, after `‖`, bare («la lectura va a
    secas, sin ningún comentario»); `xml_notes` reads only the text before the mark, so they are not claims."""
    from foureditions.apparatus import unknown as U
    rdgs = ('<rdg wit="Se" reading="apaharite" set-aside="spelling"/>'
            '<rdg wit="Ce" silence="absent" unreliable="true"/>'
            '<rdg wit="Ee" silence="absent" facs="pts:MN:I:4" unreliable="true"/>')
    assert U.visible_of(rdgs) == 'Sᵉ apaharite; Cᵉ Eᵉ absent'
    rest = 'Kᵉ apaharite<app lemma="appaharite">' + rdgs + '</app></note>'
    once = U.with_visible(rest, rdgs)
    assert once.startswith('Kᵉ apaharite ‖ Sᵉ apaharite; Cᵉ Eᵉ absent<app')
    assert U.with_visible(once, rdgs) == once
    assert U.with_visible('<app lemma="x">' + rdgs + '</app>', rdgs).startswith('‖ Sᵉ')
    assert U._bare(once) == U._bare(rest)


@pytest.mark.skipif(not (ROOT / 'data' / 'derived' / 'foureditions.json').is_file(),
                    reason='requires the unit table')
def test_the_pts_window_starts_at_the_unit_own_page(monkeypatch):
    """The start page with `PTS_START_SWITCHES` on, each read on the PTS page. By the paragraph
    before, whose title piece the unit takes: Vin IV.17 (46), VII.41 (208). By another edition's
    marks: Dhp 129-145 (34). Against the text: SN 47.1 (138; its opening is on 141). Off, those are
    the pages. `right`: the backward corrections that stay in both; the text opens on 263, 46, 37,
    232 and 287, and the window starts there or one page before."""
    from foureditions.alignment import collate as co

    units = co._units()

    def start(uid):
        i = co.locate(units, uid)
        return co._pts_start(units[i], co._vri_span(units, i), co._pts_page(units[i]), {})[0][1]

    right = {'AN 3.112': 263, 'SN 35.74': 45, 'SN 45.84': 36, 'AN 3.88': 232, 'AN 3.141': 287,
             'Vin VII.52': 227, 'Vin VII.38': 196}       # the last two, windows set by hand
    was = {uid: start(uid) for uid in right}
    monkeypatch.setattr(co, 'PTS_START_FOREIGN_OUT', True)
    monkeypatch.setattr(co, 'PTS_START_OWN_MARK', True)
    monkeypatch.setattr(co, 'PTS_START_EVIDENCE', True)
    assert {uid: start(uid) for uid in right} == was == right
    moved = {'Vin IV.17': 50, 'Vin VII.41': 210, 'Dhp 129-145': 37,
             'SN 47.1': 141}
    assert {uid: start(uid) for uid in moved} == moved


@pytest.mark.skipif(not (ROOT / 'data' / 'derived' / 'foureditions.json').is_file(),
                    reason='requires the unit table')
def test_no_book_paged_otherwise_takes_the_vri_mark(monkeypatch):
    """Cp, Bv, Dhp, Vv, Pv and Khp: the VRI's P marks follow another edition's pages, so the
    window starts where the table says."""
    from foureditions.alignment import collate as co

    monkeypatch.setattr(co, 'PTS_START_FOREIGN_OUT', True)
    units, books = co._units(), set(co.PTS_OTHER_PAGINATION + co.PTS_FOREIGN_MARKS)
    assert books == {'Cp', 'Bv', 'Dhp', 'Vv', 'Pv', 'Khp'}
    for i, u in enumerate(units):
        if u.get('book') in books and not co.in_quarantine(u) and co._pts_page(u):
            page = co._pts_page(u)
            assert co._pts_start(u, co._vri_span(units, i), page, {}) == (page, 0), u['id']


@pytest.mark.skipif(not (ROOT / 'data' / 'derived' / 'foureditions.json').is_file(),
                    reason='requires the unit table')
def test_a_window_with_few_anchors_is_cut_only_beside_a_neighbour(monkeypatch):
    """`TRIM_UNANCHORED`, each edge read on the page. Cut: Vin V.41 (Eᵉ), after the chapter before;
    SN 1.8 (Eᵉ), before «mānakāma». Not cut: what follows in SN 22.147 (Cᵉ), whose close the BJT words
    otherwise. Vin VI.88 (Cᵉ), whose own navaka came after one that opens the same, is no longer
    such a window: its page in the table is the navaka's own since 2026-12-23."""
    from foureditions.alignment import collate as co
    from foureditions.research.precision.measure_unanchored import windows

    assert co.TRIM_UNANCHORED is False
    monkeypatch.setattr(co, 'CE_WINDOWS', False)            # the rule where no window is prepared
    units = co._units()

    def cuts(uid, siglum):
        row = next(r for r in windows(co.locate(units, uid)) if r['edition'] == siglum)
        return row['cut before'], row['cut after']

    assert cuts('Vin V.41', 'Ee')[0] == 128
    assert cuts('SN 1.8', 'Ee') == (0, 3)
    assert not [r for r in windows(co.locate(units, 'Vin VI.88')) if r['edition'] == 'Ce']
    assert cuts('SN 22.147', 'Ce')[1] == 0


def test_the_cut_window_keeps_the_edition_s_own_last_word():
    """`UNANCHORED_MARGIN`: with 20 words Eᵉ's «sammādukkhakkhagāmī ti» (SN 46.18) left the notes,
    read in one row with too few of the next sutta's words to be taken as surplus."""
    from foureditions.alignment import collate as co
    from foureditions.research.precision.measure_gate_divisions import composed

    for uid, reading in (('SN 46.18', 'sammādukkhakkhagāmī ti'), ('AN 3.19', 'phātikātun ti')):
        claims = composed(co, uid, 'TRIM_UNANCHORED', True, set())
        assert any(w == 'Ee' and reading in r for _, _, w, r in claims), uid


def test_an_overlong_kept_text_is_named_in_the_report():
    """More than twice the base and 40 words: a notice, with the words kept and the base's."""
    from foureditions.alignment import collate as co

    report = {}
    co._overlong('a b c', ' '.join('x' * 46), 'Ce', report)
    assert report == {}
    co._overlong('a b c', ' '.join('x' * 47), 'Ee', report)
    assert report == {'texto retenido muy mayor que la base': {'Ee': [47, 3]}}


def test_a_unit_does_not_take_the_referral_of_another_with_the_same_text():
    """S v 41: SN 45.127 shares its Eᵉ text with SN 45.128-132, which is referred elsewhere; collated
    after it, it lost two notes (2026-12-23)."""
    from foureditions.alignment import collate as co
    units = co._units()
    alone, neighbour = (co.locate(units, u) for u in ('SN 45.127', 'SN 45.128-132'))
    referred = co.texts(units, neighbour)['pts']
    assert referred in co._WHOLE_REFERRAL and referred in co._BORROWED
    assert co.texts(units, alone)['pts'] == referred
    assert referred not in co._WHOLE_REFERRAL and referred not in co._BORROWED
