"""Synthetic WSL benchmark. Run with test dependencies and a disposable TMPDIR."""
import gc
import json
import logging
import os
import resource
import statistics
import sys
import tempfile
import threading
from pathlib import Path
from time import perf_counter

import psutil
from PIL import Image
from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from local.rview import RViewAPI
from remote import server

process = psutil.Process()
MIB = 1024**2


def rss():
    return round(process.memory_info().rss / MIB, 1)


def browser_rss():
    # Aggregate RSS includes shared mappings, but excludes the Playwright driver.
    return round(sum(p.memory_info().rss for p in process.children(recursive=True)
                     if p.is_running() and 'chrome' in p.name()) / MIB, 1)


def report(**data):
    print(json.dumps(data), flush=True)


def median_ms(operation):
    samples = []
    for _ in range(5):
        start = perf_counter()
        operation()
        samples.append((perf_counter() - start) * 1000)
    return round(statistics.median(samples), 1)


def measure(folder, jumps):
    original = folder / '0000.bmp'
    Image.new('RGB', (4096, 2048), 'teal').save(original)
    for i in range(1, 5000):
        os.link(original, folder / f'{i:04}.bmp')
    local = RViewAPI(str(folder))
    report(scan_ms=median_ms(local.get_image_count),
           summary_ms=median_ms(local.get_rating_summary),
           headers_ms=median_ms(lambda: local.get_images_batch(0, 5000)),
           preview_ms=median_ms(lambda: local.get_image_source(str(original), True)),
           desktop_url_ms=median_ms(lambda: local.get_image_source(str(original))),
           url_bytes=len(local.get_image_source(str(original))),
           python_peak_mib=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1))
    del local
    gc.collect()
    logging.getLogger('werkzeug').setLevel(logging.ERROR)
    server.api = server.RViewRemoteAPI(str(folder))
    http = make_server('127.0.0.1', 0, server.app, threaded=True)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, args=['--disable-gpu'])
        for attempt in range(3):
            page = browser.new_page(viewport={'width': 1280, 'height': 900})
            page.on('pageerror', lambda e: report(error=str(e)))
            page.goto(f'http://127.0.0.1:{http.server_port}/')
            page.wait_for_function('elements.mainImage.naturalWidth === 4096')
            first = page.evaluate('performance.now()')
            page.wait_for_function('!state.isLoading && state.images.length === 5000 && !cacheWorker')
            report(first_ms=round(first), listed_ms=round(page.evaluate('performance.now()')),
                   chromium_mib=browser_rss(), python_mib=rss(),
                   reserved_mib=page.evaluate('cacheBytes / 1048576'))
            if attempt < 2:
                page.close()
        samples = []
        memory = []
        started = perf_counter()
        for i in range(1, jumps + 1):
            start = perf_counter()
            page.evaluate('(i) => showImage(i)', (i * 37) % 5000)
            page.wait_for_function('!cacheWorker && displayedPath === state.images[state.currentIndex].file_path')
            samples.append((perf_counter() - start) * 1000)
            memory.append(browser_rss())
            if i % 50 == 0 or i == jumps:
                report(jumps=i, seconds=round(perf_counter() - started, 1),
                       median_ms=round(statistics.median(samples)), chromium_mib=memory[-1],
                       chromium_peak_mib=max(memory), python_mib=rss(),
                       reserved_mib=page.evaluate('cacheBytes / 1048576'))
            page.wait_for_timeout(250)
        browser.close()
    http.shutdown()


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as root:
        measure(Path(root), int(sys.argv[1]) if len(sys.argv) > 1 else 500)
