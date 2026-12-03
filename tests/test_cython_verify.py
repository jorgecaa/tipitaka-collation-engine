"""Phase 8 of `PLAN-cython-colacion.md`: the verification's letter string in C (`verify_fast`)
gives what the Python gives, and the verification modules run compiled when sealed."""
import random

import pytest

from foureditions.verification import verify as V

verify_fast = pytest.importorskip('foureditions.accelerators.verify_fast')

# Pāli letters, upper case, the abbreviation marks, spaces of several kinds, digits of other
# scripts, the two letters whose full lowercase is not the simple one (İ, Σ), ligatures and
# astral characters
ALPHABET = list('aāiīuūeokgcjṭḍtdpbmnñṅṇṃṁyrlḷvshMNṂAZaz@[`{') + [
    '…', ' ', 'pe', 'PE', '\n', '.', ',', '1', '²', '_', 'İ', '’', '-', 'Ā', '…pe…', '… pe …',
    ' ', '٣', 'Σ', 'ΑΣ ', 'ß', 'ǅ', '\U0001D400', 'ﬃ', 'Ⅳ', 'Ⓐ']


def test_las_letras_como_en_python():
    rnd = random.Random(8)
    for _ in range(100000):
        t = ''.join(rnd.choice(ALPHABET) for _ in range(rnd.randint(0, 30)))
        assert verify_fast.letters(t) == V._letters_py(t), t


def test_un_texto_largo_como_en_python():
    t = open(V.__file__, encoding='utf-8').read()
    assert verify_fast.letters(t) == V._letters_py(t)


def test_los_modulos_de_la_verificacion_corren_compilados_si_estan_sellados():
    from foureditions.accelerators import pure
    from foureditions.apparatus import revision
    from foureditions.verification import ground_truth
    for m in (V, revision, ground_truth):
        so, _ = pure.paths(m.__file__)
        if so is None:
            pytest.skip('sin compilar')
        assert m.__file__.endswith('.py')
        assert type(m._run_as_main).__name__ != 'function', m.__name__
