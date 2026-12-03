"""Criterion (b) tests: dictionary pairs and semantic divergence."""
from pathlib import Path as _WorkspacePath
from foureditions.config.runtime import workspace_root, project_path, module_file, code_files
import prueba_criterio_b as cb


def test_lectura_de_quita_sigla_y_cola():
    assert cb.reading_of('Cᵉ vāhaṃ') == 'vāhaṃ'
    assert cb.reading_of('Cᵉ vāhaṃ throughout') == 'vāhaṃ'
    assert cb.reading_of('Ms panidaṃ throughout') == 'panidaṃ'
    assert cb.reading_of('Eᵉ x') == 'x'
    assert cb.reading_of('') == ''


class _Rows(list):
    def fetchone(self):
        return self[0] if self else None


class _Con:
    """Minimal DPD data used by `definitions` and `casos`, without sqlite3."""

    lookup = {
        'disāya': ('[1]', '', '[["disā", "noun", "fem dat sg"]]'),
        'diyāya': ('[2]', '["diyā + ya"]', ''),
    }
    heads = {1: ('disā', 'fem', 'direction; cardinal point', None),
             2: ('diyā', 'fem', 'gift; offering', None)}

    def execute(self, sql, params=()):
        if sql.startswith('select headwords, deconstructor, grammar'):
            row = self.lookup.get(params[0])
            return _Rows([row] if row else [])
        if sql.startswith('select lemma_1, pos, meaning_1, meaning_2'):
            return _Rows([self.heads[i] for i in params if i in self.heads])
        return _Rows()


def _connection(tmp_path=None):
    return _Con()


def test_definiciones(tmp_path):
    con = _connection(tmp_path)
    d = cb.definitions(con, 'disāya')
    assert 'disā' in d and 'direction' in d
    assert cb.definitions(con, 'nope') is None


def test_casos_solo_si_ambas_estan(tmp_path):
    con = _connection(tmp_path)
    rows = [
        ['DN 1', 's0101m', '1.1', 'cingalesa (BJT)', 'lectura', 'Cᵉ diyāya', '',
         'disāya', '', '', 'confusión visual: x'],
        ['DN 1', 's0101m', '1.1', 'cingalesa (BJT)', 'lectura', 'Cᵉ nope', '',
         'disāya', '', '', 'confusión visual: x'],
    ]
    cs = cb.casos(con, rows)
    assert len(cs) == 1
    assert cs[0]['lema'] == 'disāya' and cs[0]['lectura'] == 'diyāya'


def test_mide_umbral_y_divergencia():
    cs = [{'lema': 'a', 'lectura': 'b',
           'definicion_lema': 'x', 'definicion_lectura': 'y'}]

    def fake(texts):
        return [[1.0, 0.0] if t == 'x' else [0.0, 1.0] for t in texts]

    out = cb.measure(cs, embed_fn=fake, threshold=0.5)
    assert out[0]['coseno'] == 0.0 and out[0]['divergente']

    def iguales(texts):
        return [[1.0, 0.0] for _ in texts]

    out = cb.measure(cs, embed_fn=iguales, threshold=0.5)
    assert out[0]['coseno'] == 1.0 and not out[0]['divergente']
