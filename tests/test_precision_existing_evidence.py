"""Phase 5 of the precision study: evidence already at hand for Cᵉ and Sᵉ."""
import ast
import inspect

from foureditions.research.precision import existing_evidence as ev


def test_a_throughout_answer_counts_for_the_note_written_at_its_site():
    assert ev.same_note('Cᵉ nūppajjeyyuṃ throughout', 'Cᵉ nūppajjeyyuṃ')
    assert ev.same_note('Cᵉ x similarly throughout, except as noted', 'Cᵉ x')
    assert not ev.same_note('Cᵉ nūppajjeyya', 'Cᵉ nūppajjeyyuṃ')


def test_a_layer_touches_the_claim_only_if_its_entry_carries_the_word():
    assert ev.carries('Yato ca kho so vapakassateva satthārā', ['vapakassateva'])
    assert not ev.carries('Yato ca kho so', ['vapakassateva'])
    assert not ev.carries('anything', [])          # an omission has no word


def test_the_page_runs_from_its_marker_to_the_next(tmp_path):
    f = tmp_path / 'x.txt'
    f.write_text('﻿\npage number: 001\n\na b\npage number: 002\n\nc d\n', encoding='utf-8')
    assert ev.page_lines(str(f), 2) == ['page number: 002', '', 'c d', '']
    assert ev.page_lines(str(f), 3) is None


def test_a_call_marker_is_notation_and_a_letter_is_not():
    same = ['a [2]- cattagedho', 'x ekaṁ. pe.']
    raw = ['a 2- cattagedho', 'x ekaṁ.pe.']
    st, kind, touch, _ = ev.compare_pages(same, raw, ['cattagedho'])
    assert (st, kind, touch) == (ev.DIFFERENT, ev.NOTATION, 'sí')
    st, kind, touch, _ = ev.compare_pages(['⏓no loko'], ['ūno loko'], [])
    assert (st, kind, touch) == (ev.DIFFERENT, ev.LETTERS, '—')
    assert ev.compare_pages(['a'], ['a'], [])[0] == ev.SAME


def test_it_shares_no_decision_of_the_collation():
    tree = ast.parse(inspect.getsource(ev))
    names = {a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))
             for a in n.names}
    assert not names & {'verify', 'collate', 'colony', 'expansion', 'tex'}
