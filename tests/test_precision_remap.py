"""The precision sample, mapped by content onto a regenerated XML."""
from foureditions.research.precision import remap as rm


class _C:
    def __init__(self, note, wit='Ee', clause='Eᵉ x', ctx=('a', 'b')):
        self.signature = ('U 1', wit, 'lectura', clause)
        self.note = note
        self._ctx = ctx

    def context(self):
        return self._ctx


def test_a_claim_renumbered_is_found_by_content_and_context():
    old = [_C(3, clause='Eᵉ y'), _C(4)]
    new = [_C(2, clause='Eᵉ z'), _C(3, clause='Eᵉ y'), _C(5)]
    assert rm.match(old, new, 4, 'Ee') == (5, rm.CONTENT + rm.RENUMBERED)


def test_the_same_number_with_other_content_is_not_taken():
    old = [_C(4)]
    new = [_C(4, clause='Eᵉ other')]
    assert rm.match(old, new, 4, 'Ee') == (None, rm.REMOVED)


def test_same_content_in_another_place_is_reported_not_guessed():
    old = [_C(4)]
    new = [_C(4, ctx=('c', 'd'))]
    assert rm.match(old, new, 4, 'Ee') == (None, rm.CONTEXT_DIFFERS)


def test_twins_are_told_apart_by_their_order():
    old = [_C(4), _C(9)]
    new = [_C(5), _C(11)]
    assert rm.match(old, new, 9, 'Ee') == (11, rm.BY_ORDER + rm.RENUMBERED)
    assert rm.match(old, new, 4, 'Ee') == (5, rm.BY_ORDER + rm.RENUMBERED)


def test_a_twin_that_lost_its_pair_is_ambiguous():
    old = [_C(4), _C(9)]
    new = [_C(5)]
    assert rm.match(old, new, 9, 'Ee') == (None, rm.AMBIGUOUS)


def test_another_witness_on_the_same_note_does_not_count():
    old = [_C(4, wit='Ce', clause='Cᵉ x')]
    assert rm.match(old, [_C(4)], 4, 'Ee') == (None, 'C0 claim found 0 times')


def test_only_matched_rows_go_to_the_copy_check():
    rows = [{'remap': rm.CONTENT}, {'remap': rm.BY_ORDER + rm.RENUMBERED},
            {'remap': rm.REMOVED}, {'remap': rm.CONTEXT_DIFFERS}]
    assert len(rm.matched(rows)) == 2


def test_one_twin_left_of_two_is_ambiguous_too():
    old = [_C(4), _C(9)]
    assert rm.match(old, [_C(4)], 4, 'Ee') == (None, rm.AMBIGUOUS)
