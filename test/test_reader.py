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
