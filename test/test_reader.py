"""Only generated Markdown and directories created by the test may be opened."""
import json
import threading

import pytest
from werkzeug.serving import make_server

from local.rview import ReaderAPI
from remote.server import reader_app
from rview_reader import Book


@pytest.fixture
def folder(tmp_path):
    root = tmp_path / '合成の本'
    root.mkdir()
    (root / '第10章.md').write_text('終わり', encoding='utf-8')
    (root / '第2章.MD').write_text(
        '# 雨上がりの駅\n\n' + '　ホームの時計が、六時を指した。\n\n' * 2000 +
        '## 終点\n\n' + '　小さな駅に、電車が着いた。\n\n' * 50, encoding='utf-8')
    (root / '第1章.md').write_text(
        '# はじまり\n\n**太字** と [文字](https://invalid.example/)\n次の行\n\n'
        '![挿絵](https://invalid.example/img.png)\n<script>alert(1)</script>\n'
        '<img src=x onerror=alert(2)>', encoding='utf-8-sig')
    (root / 'folder.md').mkdir()
    (root / 'extra.txt').write_text('ignored')
    return root


def test_reader_is_scoped_and_read_only(folder, tmp_path):
    reader = ReaderAPI(folder, tmp_path / 'state')
    client = reader_app(folder).test_client()
    assert reader.contents() == client.get('/book').json
    assert [c['name'] for c in reader.contents()['chapters']] == ['第1章.md', '第2章.MD', '第10章.md']
    assert client.get('/book/0').json == reader.chapter(0)
    assert reader.chapter(0).startswith('# はじまり')
    assert client.get('/book/0').cache_control.no_store
    assert client.get('/book', headers={'Host': 'foreign.example'}).status_code == 403
    assert client.get('/api/images').status_code == 404
    for i in (-1, 3, '../extra.txt', True, None):
        with pytest.raises(ValueError):
            reader.chapter(i)
    value = json.dumps({'last': reader.contents()['chapters'][0]['key']})
    reader.save_marks(value)
    assert ReaderAPI(folder, tmp_path / 'state').load_marks() == value
    assert ReaderAPI(tmp_path, tmp_path / 'state').load_marks() == '{}'
    assert len(list(folder.iterdir())) == 5
    (folder / '第1章.md').unlink()
    (folder / '第1章.md').symlink_to(folder / 'extra.txt')
    assert client.get('/book/0').status_code == 404
    assert len(Book(folder).names) == 2


def test_reading_controls_and_resume(folder):
    playwright = pytest.importorskip('playwright.sync_api')
    http = make_server('127.0.0.1', 0, reader_app(folder), threaded=True)
    thread = threading.Thread(target=http.serve_forever, daemon=True)
    thread.start()
    try:
        with playwright.sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page()
            requests, errors = [], []
            page.on('request', lambda req: requests.append(req.url))
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.goto(f'http://127.0.0.1:{http.server_port}/')
            assert page.locator('article strong').inner_text(timeout=4000) == '太字'
            assert not page.locator('article :is(img,script,a)').count()
            assert not any('invalid.example' in url or '/api/' in url or '/book/1' in url for url in requests)
            page.keyboard.press('ArrowRight')
            page.wait_for_selector('article h2')
            page.locator('#settings').click()
            page.locator('#paper').select_option('dark')
            page.locator('#size').press('ArrowRight')
            page.locator('#width').press('ArrowLeft')
            page.locator('#line').press('ArrowRight')
            page.keyboard.press('Escape')
            assert page.evaluate("getComputedStyle(article).fontSize") == '31px'
            assert page.evaluate("getComputedStyle(article).lineHeight") == '62px'
            assert page.evaluate("getComputedStyle(article).width") == '961px'
            page.evaluate('main.scrollTop = 12345')
            page.reload()
            page.wait_for_selector('article h2')
            assert abs(page.evaluate('main.scrollTop') - 12345) < 3
            assert page.evaluate("getComputedStyle(article).fontSize") == '31px'
            assert page.evaluate("getComputedStyle(document.documentElement).colorScheme") == 'dark'
            page.keyboard.press('t')
            page.get_by_role('button', name='終点').click()
            page.wait_for_selector('article h2')
            assert page.evaluate('main.scrollTop > 50000')
            page.keyboard.press(']')
            page.get_by_text('終わり').wait_for()
            assert page.locator('#next').is_disabled()
            page.keyboard.press('ArrowLeft')
            page.wait_for_selector('article h2')
            assert page.evaluate('main.scrollTop > 50000')
            page.locator('#full').click()
            page.locator('html:fullscreen').wait_for()
            page.locator('#full').click()
            page.locator('html:fullscreen').wait_for(state='hidden')
            page.set_viewport_size({'width': 380, 'height': 650})
            assert page.evaluate('document.body.scrollWidth <= innerWidth && main.scrollWidth <= main.clientWidth')
            assert errors == []
            browser.close()
    finally:
        http.shutdown()
        thread.join(timeout=5)


@pytest.fixture
def illustrated_pdf(tmp_path):
    # A real text object and a one-pixel RGB image scaled to a square.
    path = tmp_path / '合成の本.pdf'
    commands = b'BT /F 18 Tf 10 70 Td (Book) Tj ET q 40 0 0 40 30 10 cm /Pic Do Q'
    objects = [
        b'<< /Type /Catalog /Pages 2 0 R >>',
        b'<< /Type /Pages /Kids [3 0 R 7 0 R] /Count 2 >>',
        b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 100 100] /Contents 4 0 R '
        b'/Resources << /Font << /F 5 0 R >> /XObject << /Pic 6 0 R >> >> >>',
        b'<< /Length %d >>\nstream\n%s\nendstream' % (len(commands), commands),
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
        b'<< /Type /XObject /Subtype /Image /Width 1 /Height 1 /ColorSpace /DeviceRGB '
        b'/BitsPerComponent 8 /Length 3 >>\nstream\n\xf9\x0e\x44\nendstream',
    ]
    objects.append(objects[2])
    doc = bytearray(b'%PDF-1.4\n')
    xref = bytearray(b'xref\n0 8\n0000000000 65535 f \n')
    for index, obj in enumerate(objects, 1):
        xref.extend(b'%010d 00000 n \n' % len(doc))
        doc.extend(b'%d 0 obj\n%s\nendobj\n' % (index, obj))
    path.write_bytes(doc + xref + b'trailer\n<< /Size 8 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF' % len(doc))
    return path


def test_pdf_preserves_picture_on_dark_paper(illustrated_pdf, tmp_path):
    import base64
    import io
    from PIL import Image

    reader = ReaderAPI(illustrated_pdf, tmp_path / 'state')
    client = reader_app(illustrated_pdf).test_client()
    assert reader.contents()['pdf']
    assert len(client.get('/book').json['chapters']) == 2
    assert client.get('/book/2').status_code == 404
    assert client.get('/book/0?ink=invalid').status_code == 404
    for ink, paper in [('original', (255, 255, 255)), ('efebe2', (16, 17, 18))]:
        url = client.get('/book/0?ink=' + ink).json
        assert url == reader.chapter(0, ink)
        with Image.open(io.BytesIO(base64.b64decode(url.split(',')[1]))) as image:
            assert image.getpixel((10, 10)) == paper
            assert image.getpixel((image.width // 2, image.height * 7 // 10)) == (249, 14, 68)
            assert image.crop((0, 0, image.width, image.height // 2)).getextrema()[0][1] > 220


def test_browser_pdf_zoom_page_and_resume(illustrated_pdf):
    playwright = pytest.importorskip('playwright.sync_api')
    http = make_server('127.0.0.1', 0, reader_app(illustrated_pdf), threaded=True)
    thread = threading.Thread(target=http.serve_forever, daemon=True)
    thread.start()
    try:
        with playwright.sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(f'http://127.0.0.1:{http.server_port}/')
            page.locator('article img[alt="1 ページ"]').wait_for()
            assert page.locator('#paper').input_value() == 'dark'
            page.keyboard.press('ArrowRight')
            page.locator('article img[alt="2 ページ"]').wait_for()
            page.locator('#settings').click()
            page.locator('#zoom').press('ArrowRight')
            page.keyboard.press('Escape')
            page.reload()
            page.locator('article img[alt="2 ページ"]').wait_for()
            assert page.locator('#zoom').input_value() == '110'
            assert page.locator('article img').count() == 1
            browser.close()
    finally:
        http.shutdown()
        thread.join(timeout=5)
