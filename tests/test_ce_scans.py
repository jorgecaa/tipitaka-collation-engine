"""The scans of Cᵉ: which image a page is, and that it is fetched once. No network."""
import io
import urllib.error

import pytest

from foureditions.rendering import ce_scans, facsimile
from foureditions.sources import bjt

JPEG = b'\xff\xd8\xff\xe0 page'


@pytest.fixture
def web(monkeypatch, tmp_path):
    """pitaka.lk replaced by `answer`; the addresses asked for are in `asked`."""
    class Web:
        asked, answer = [], JPEG
    site = Web()
    site.asked = []

    def urlopen(request, timeout):
        site.asked.append(request.full_url)
        if isinstance(site.answer, Exception):
            raise site.answer
        return io.BytesIO(site.answer)
    monkeypatch.setattr(ce_scans.urllib.request, 'urlopen', urlopen)
    monkeypatch.setattr(ce_scans, 'cache_dir', lambda: tmp_path / 'cache')
    monkeypatch.setattr(facsimile, '_ROOTS', {'repo': str(tmp_path)})
    return site


def test_a_page_is_fetched_once_and_kept(web, tmp_path):
    first = ce_scans.page('an-3:264')
    assert web.asked == ['https://pitaka.lk/bjt/newbooks/22/AN1_Page_299.jpg']     # 264 + 35
    assert first == tmp_path / 'cache' / '22' / 'AN1_Page_299.jpg'
    assert first.read_bytes() == JPEG
    assert ce_scans.page('bjt:an-3:264', offline=True) == first
    assert len(web.asked) == 1
    assert [p.name for p in first.parent.iterdir()] == ['AN1_Page_299.jpg']        # no `.part` left


def test_the_folder_of_this_machine_goes_first(web, monkeypatch, tmp_path):
    own = tmp_path / 'my scans' / '22' / 'AN1_Page_299.jpg'
    own.parent.mkdir(parents=True)
    own.write_bytes(JPEG)
    monkeypatch.setattr(facsimile, '_ROOTS', {'bjt': str(tmp_path / 'my scans')})
    assert ce_scans.page('an-3:264') == own
    assert web.asked == []


@pytest.mark.parametrize('answer', [
    b'<html>not here</html>',
    urllib.error.HTTPError('u', 404, 'Not Found', {}, None),
    urllib.error.URLError('no network'),
    TimeoutError('slow'),
])
def test_what_is_no_page_is_not_kept(web, tmp_path, answer):
    web.answer = answer
    with pytest.raises(ce_scans.ScanError):
        ce_scans.page('an-3:264')
    assert not (tmp_path / 'cache').exists()


def test_a_page_without_rule_or_a_bad_key(web):
    with pytest.raises(ce_scans.ScanError):
        ce_scans.page('zz-9:4')
    with pytest.raises(ce_scans.ScanError):
        ce_scans.page('an-3:4', offline=True)
    for bad in ('an-3', 'an-3:x', 'pts:DN:I:30'):
        with pytest.raises(facsimile.FacsimileKeyError):
            ce_scans.page(bad)
    assert web.asked == []


def test_every_book_of_the_corpus_has_its_rule():
    rules = facsimile.load_manifest()['bjt']
    assert not [b.name for b in bjt.books() if b.name not in rules]
