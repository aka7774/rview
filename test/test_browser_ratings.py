"""Real browser check of the rating selection screen, with synthetic images only."""
import json
import threading

import pytest
from PIL import Image
from werkzeug.serving import make_server

from remote import server


def folder(path, count, ratings=None):
    path.mkdir()
    for index in range(count):
        Image.new('RGB', (40, 30), 'teal').save(path / f'{index:02d}.png')
    if ratings is not None:
        with (path / 'rview-ratings.jsonl').open('w', encoding='utf-8') as stream:
            for name, rating in ratings:
                stream.write(json.dumps({'file': name, 'rating': rating}) + '\n')
    return path


def last_ratings(path):
    rows = [json.loads(line) for line in (path / 'rview-ratings.jsonl').read_text().splitlines()]
    return {row['file']: row['rating'] for row in rows}


def counts(page):
    return page.evaluate('''Object.fromEntries([...document.querySelectorAll('#rating-choices button')]
        .map(b => [b.dataset.view, [b.querySelector('.count').textContent, b.disabled]]))''')


def test_rating_selection_screen_views_and_ordinary_key(tmp_path, monkeypatch):
    playwright = pytest.importorskip('playwright.sync_api')
    rated = folder(tmp_path / 'a_rated', 10, [
        ('00.png', 2), ('02.png', 2), ('05.png', 2), ('07.png', 1), ('07.png', 2),
        ('03.png', -2), ('04.png', 1), ('04.png', 0), ('missing.png', 2)])
    folder(tmp_path / 'b_plain', 3)
    folder(tmp_path / 'c_rated', 2, [('01.png', -1)])
    monkeypatch.setattr(server, 'api', server.RViewRemoteAPI(str(rated)))
    http = make_server('127.0.0.1', 0, server.app, threaded=True)
    thread = threading.Thread(target=http.serve_forever, daemon=True)
    thread.start()
    try:
        with playwright.sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page(viewport={'width': 1280, 'height': 800})
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(f'http://127.0.0.1:{http.server_port}/?mode=remote')
            # A folder with a ratings file opens on the selection screen, not the viewer.
            page.wait_for_function('state.isRatingSelect')
            assert not page.evaluate('state.isViewerMode || state.hasListing')
            assert counts(page) == {'2': ['4 枚', False], '1': ['0 枚', True], '0': ['5 枚', False],
                                    '-1': ['0 枚', True], '-2': ['1 枚', False], 'all': ['10 枚', False]}
            assert page.evaluate('document.activeElement.dataset.view') == '2'
            assert '評価で選ぶ' in page.title() and 'a_rated' in page.title()
            # Keyboard: Down skips the empty +1 group, Up returns; Enter opens +2 in the viewer.
            page.keyboard.press('ArrowDown')
            assert page.evaluate('document.activeElement.dataset.view') == '0'
            page.keyboard.press('ArrowUp')
            page.keyboard.press('Enter')
            page.wait_for_function('state.isViewerMode && !state.isLoading && state.images.length === 4')
            assert page.evaluate('state.images.map(i => i.name)') == ['00.png', '02.png', '05.png', '07.png']
            assert '1/4 [+2 良い]' in page.title()
            # Previous/next and the slider stay inside the group.
            page.keyboard.press('a')
            assert page.evaluate('state.currentIndex') == 0
            for _ in range(5):
                page.keyboard.press('d')
            assert page.evaluate('state.images[state.currentIndex].name') == '07.png'
            assert page.evaluate('elements.imageSlider.max') == '3'
            # 0 returns the image to ordinary and keeps it in the open group.
            page.evaluate('showImage(1)')
            page.keyboard.press('0')
            page.wait_for_function('!state.ratingInFlight')
            assert last_ratings(rated)['02.png'] == 0
            assert page.evaluate('state.currentIndex') == 2
            assert page.evaluate('state.images.length') == 4
            # Input without a key code (Windows SendKeys) still records 0, but Numpad 0
            # with Num Lock on (key "0", code "Numpad0") does not.
            page.evaluate('showImage(1)')
            page.evaluate('''() => {
                for (const code of ['Numpad0', '']) document.body.dispatchEvent(
                    new KeyboardEvent('keydown', {key: '0', code, bubbles: true}));
            }''')
            page.wait_for_function('!state.ratingInFlight')
            assert len((rated / 'rview-ratings.jsonl').read_text().splitlines()) == 11
            assert page.evaluate('state.currentIndex') == 2
            # Numpad 0 with Num Lock off is Insert: it still moves to favorites, never rates.
            assert page.evaluate('state.images[state.currentIndex].name') == '05.png'
            page.keyboard.press('Numpad0')
            page.wait_for_function('!state.favoriteInFlight && state.images.length === 3')
            assert (tmp_path / 'a_ratedf' / '05.png').exists()
            assert page.evaluate('state.images.map(i => i.name)') == ['00.png', '02.png', '07.png']
            assert page.evaluate('state.images[state.currentIndex].name') == '07.png'
            assert len((rated / 'rview-ratings.jsonl').read_text().splitlines()) == 11
            # Esc twice reaches the selection screen; it has been recounted.
            page.keyboard.press('Escape')
            assert page.evaluate('!state.isViewerMode && !state.isRatingSelect')
            assert page.locator('#view-label').text_content() == '表示: +2 良い'
            assert page.locator('#all-view-btn').is_visible()
            page.keyboard.press('Escape')
            page.wait_for_function('state.isRatingSelect')
            assert counts(page)['2'] == ['2 枚', False] and counts(page)['0'] == ['6 枚', False]
            assert counts(page)['all'] == ['9 枚', False]
            assert page.locator('#rating-choices button[data-view="2"] .current').count() == 1
            # Esc on the screen returns to the same list without recounting it.
            page.keyboard.press('Escape')
            assert page.evaluate('!state.isRatingSelect && state.images.length === 3')
            # The thumbnail "all" button returns to the full listing.
            page.locator('#all-view-btn').click()
            page.wait_for_function('state.viewRating === null && !state.isLoading && state.images.length === 9')
            assert not page.locator('#all-view-btn').is_visible()
            # Choose "ordinary" from the screen and step to its end.
            page.locator('#rating-select-btn').click()
            page.wait_for_function('state.isRatingSelect')
            page.locator('#rating-choices button[data-view="0"]').click()
            page.wait_for_function('state.isViewerMode && !state.isLoading && state.images.length === 6')
            assert page.evaluate('state.images.map(i => i.name)') == [
                '01.png', '02.png', '04.png', '06.png', '08.png', '09.png']
            # ] opens plain folders in the viewer (the new favorites folder a_ratedf first),
            # then a rated folder on the selection screen.
            page.keyboard.press(']')
            page.wait_for_function('state.directory.endsWith("a_ratedf") && state.isViewerMode && !state.isLoading')
            assert page.evaluate('state.viewRating === null && state.images.length === 1')
            page.keyboard.press(']')
            page.wait_for_function('state.directory.endsWith("b_plain") && state.isViewerMode && !state.isLoading')
            assert page.evaluate('state.viewRating === null && state.images.length === 3')
            page.keyboard.press(']')
            page.wait_for_function('state.directory.endsWith("c_rated") && state.isRatingSelect')
            assert page.evaluate('state.images.length') == 0
            assert counts(page)['-1'] == ['1 枚', False] and counts(page)['0'] == ['1 枚', False]
            assert 'c_rated' in page.title()
            page.keyboard.press('Escape')   # nothing chosen here yet: stay on the screen
            assert page.evaluate('state.isRatingSelect')
            # [ from the selection screen goes back to the plain folder like a fresh start.
            page.keyboard.press('[')
            page.wait_for_function('state.directory.endsWith("b_plain") && state.isViewerMode && !state.isLoading')
            assert not page.evaluate('state.isRatingSelect')
            assert not errors
            browser.close()
    finally:
        http.shutdown()
        thread.join(timeout=5)
