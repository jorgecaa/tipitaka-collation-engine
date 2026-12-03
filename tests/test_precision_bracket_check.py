"""Dated amendment: claims with no word address, read in their neighbours' bracket."""
import pathlib

from foureditions.research.precision import bracket_check as bc, matching


def test_only_rows_without_an_address_are_rejudged():
    assert bc.needs_bracket({'verdict': matching.NO_ADDRESS})
    for v in (matching.MATCH, matching.NO_MATCH, matching.NO_SITE, matching.CONVENTION):
        assert not bc.needs_bracket({'verdict': v})


def test_other_rows_pass_through_unchanged():
    row = {'key': 'MN 1|3|Ee', 'verdict': matching.MATCH, 'reason': ''}
    assert bc.run([row]) == [dict(row, amended='', bracket='')]


def test_the_rule_in_a_bracket_is_phase_2s():
    # an omission: the claim's hypothesis is left + right with nothing between
    window = 'eko dve tīṇi cattāri pañca'
    assert matching.verdict(matching.OMISSION, 'eko dve', 'satta', '', 'tīṇi cattāri', window)[0] \
        == matching.MATCH
    assert matching.verdict(matching.OMISSION, 'eko dve', 'satta', '', 'tīṇi cattāri',
                            'eko dve satta tīṇi cattāri')[0] == matching.NO_MATCH


def test_it_does_not_import_the_verification_or_the_collation():
    src = pathlib.Path(bc.__file__).read_text(encoding='utf-8')
    for name in ('verify', 'collate', 'colony', 'expansion', 'from foureditions.apparatus import tex'):
        assert f'import {name}' not in src and f'{name} import' not in src, name
