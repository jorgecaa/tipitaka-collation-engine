"""The last look at the edges (`alignment/bounds_settle.py`, docs/PLAN-localizacion.md phase 3b)."""
import pytest

from foureditions.alignment import bounds_settle as st
from test_bounds import _kept


def test_a_title_fits_the_unit_s_by_its_letters_and_its_number():
    assert st.fit(['samāpatti', 'sakkaccakārī', 'suttaṃ'], 'Samāpattimūlakasakkaccasuttaṃ') >= st.FIT
    assert st.fit(['dutiya', 'pācīnaninnasuttaṃ'], 'Tatiyapācīnaninnasuttaṃ') == 0.0
    assert st.fit(['upekkhā'], 'Pītisuttaṃ') < st.FIT


def test_pairs_count_only_words_running():
    assert st.pairs(['a', 'b', 'c', 'x'], ['a', 'b', 'c', 'y', 'x']) == 3


@pytest.mark.parametrize('uid, e, first, last', [
    # text of the unit's own that the cut left out (review of 2026-12-22)
    ('SN 48.55', 'pts', 'sāre seyyathāpi', 'yadidaṃ bodhāyāti'),
    ('SN 17.10', 'bjt', 'sagāthasuttaṃ sāvatthiyaṃ', 'verambena sagāthakanti'),
    ('SN 51.28', 'pts', 'ānando ekamantaṃ', 'iddhipādabhāvanāgāminī paṭipadāti'),
    ('SN 45.42-47', 'pts', 'saṃyojanam sace vo', 'brahmacariyam vussatīti'),
    # the neighbour's text, title or colophon that stayed in
    ('SN 34.15', 'pts', 'samāpattigocara sāvatthi', 'pavaro cāti'),
    ('SN 1.6', 'pts', 'jāgaram ekamantaṃ', 'pañcahi rajamādeti pañcahi parisujjhatīti'),
    ('AN 10.146', 'bjt', 'sukkamagga suttaṃ', None),
    ('AN 9.46', 'pts', 'sandiṭṭhiko dhammo', 'dhammoti āvuso vuccati'),
    ('Tha-ap 203', 'bjt', 'kaṇikārapupphiyattherāpadānaṃ kaṇikāraṃ', None),
    ('Tha-ap 393', 'pts', 'pilindavaccha nagare', 'pilindavacchattherassāpadānaṃ samattaṃ'),
    # and what the rules must not take: the unit's own opening
    ('AN 3.149', 'pts', 'tīhi bhikkhave dhammehi samannāgato', None),
    ('SN 48.28', 'pts', 'arahatā or buddho chayimāni', None),
    ('SN 25.2', 'bjt', None, 'niyato sambodhiparāyanoti'),
    # nor take another sutta's title for the unit's: its own words stay
    ('SN 56.89', 'pts', 'kukkuṭasūkara evameva', 'kukkuṭasūkarapaṭiggahaṇā appaṭiviratā'),
    ('SN 56.76', 'pts', 'musāvāda evameva', None),              # «pharusam» is further on, and stays
])
def test_the_edges_the_review_asked_for(uid, e, first, last):
    t = ' '.join(_kept(uid, e))
    assert first is None or t.startswith(first + ' ')
    assert last is None or t.endswith(' ' + last)
