"""Phase 7 of the precision study: statistics from the result files alone."""
import json
import math
import os
import shutil

import pytest

from foureditions.research.precision import stats as s

INPUTS = ('sample.tsv', 'frame.json', 'frame_by_witness.json', 'sample_q.tsv',
          'copy_results.tsv', 'copy_results_by_address.tsv',
          'copy_results_by_address_bracket.tsv', 'scan_results_ee.tsv',
          'scan_results_ee_amended.tsv')


def test_outcomes_never_turn_a_pending_into_incorrect():
    assert s.outcome_a('match') == s.OK
    assert s.outcome_a('E-CONV') == s.WRONG and s.outcome_a('no match') == s.WRONG
    assert s.outcome_a('no unique site') == s.PENDING and s.outcome_a('no address') == s.PENDING
    assert s.outcome_b('pending') == s.PENDING and s.outcome_b('no_scan') == s.PENDING


def test_clopper_pearson_and_wilson_known_values():
    lo, hi = s.clopper_pearson(50, 50)
    assert hi == 1.0 and lo == pytest.approx(0.9289, abs=1e-4)
    lo, hi = s.clopper_pearson(10, 11)
    assert (lo, hi) == pytest.approx((0.5872, 0.9977), abs=1e-4)
    lo, hi = s.wilson(5, 10)
    assert (lo, hi) == pytest.approx((0.2366, 0.7634), abs=1e-4)


def test_newcombe_difference_contains_zero_for_equal_proportions():
    d, lo, hi = s.newcombe(9, 10, 9, 10)
    assert d == 0 and lo < 0 < hi


def test_cmh_skips_tables_without_an_error_and_finds_a_real_difference():
    assert math.isnan(s.cmh([((10, 0), (10, 0))])[0])
    chi, p, odds = s.cmh([((40, 10), (10, 40)), ((35, 15), (15, 35))])
    assert p < 0.001 and odds > 1


def test_wald_is_clipped_to_the_unit_interval():
    p, lo, hi = s.wald_stratified([(1000, 49, 50), (10, 1, 2)])
    assert 0 <= lo <= p <= hi <= 1

