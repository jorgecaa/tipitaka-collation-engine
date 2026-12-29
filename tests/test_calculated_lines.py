"""The printed line of the readings of Cᵉ, by calculation (`apparatus/calculated_lines.py`)."""
from types import SimpleNamespace as Entry

from foureditions.apparatus import calculated_lines as cl


def entry(text, type='paragraph', body=True):
    return Entry(text=text, type=type, is_body=body)


def test_lines_from_the_widths():
    word = 'ka' * 5                                                     # 115 thousandths, and 15 of the space
    page = [entry('Heading', 'heading', False), entry(' '.join([word] * 9)), entry('eko\ndve', 'gatha')]
    first, *verses = cl.lines_of(page, str.strip)
    assert first == [2] * 7 + [3] * 2                                   # the heading is line 1; indent 61, 7 × 130, and 29 are left
    assert verses == [[4], [5]]


def test_a_mark_without_letters_is_no_word():
    assert cl.lines_of([entry('1. evaṃ – me')], str.strip) == [[1, 1]]


def test_the_attribute(monkeypatch):
    pages = {'mn-1:1': [[1, 1, 2], [3]], 'mn-1:2': [[1, 1]]}
    monkeypatch.setattr(cl, '_page', lambda address: pages.get(address, []))

    def line(address, place):
        return cl.line_of(f'<rdg wit="Ce" {address} paragraph="{place}"/>')
    assert line('at="mn-1:1#2"', '1:2') == '1'
    assert line('at="mn-1:1#1-2"', '1:1-2') == '1'
    assert line('at="mn-1:1#2-4"', '1:2-2:1') == '1-3'
    assert line('gap="mn-1:1#2^3"', '1:2^3') == '1^2'
    assert line('gap="mn-1:1#1^2"', '1:1^2') == '1'
    assert line('at="mn-1:1#4..mn-1:2#1"', '2:1-1:1') == '3-1'          # it ends on the next page
    assert line('at="mn-1:1#9"', '4:1') == ''                           # never a guess of the place


def test_the_files_get_nothing_else(tmp_path, monkeypatch):
    monkeypatch.setattr(cl, '_page', lambda address: [[1, 2]])
    raw = '<x><rdg wit="Ce" at="mn-1:1#2" paragraph="1:2" unreliable="true"/><rdg wit="Ee" at="MN I 1#2" line="1:2"/></x>'
    for style in cl.STYLES:
        (tmp_path / style).mkdir()
        (tmp_path / style / 'a.xml').write_text(raw, encoding='utf-16')
    for _ in range(2):                                                  # again, and it is the same
        cl.write(str(tmp_path))
        new = (tmp_path / cl.STYLES[0] / 'a.xml').read_text(encoding='utf-16')
        assert new == raw.replace('paragraph="1:2"', 'paragraph="1:2" calculated-line="2"')
