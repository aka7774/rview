'use strict';

const $ = selector => document.querySelector(selector);
const main = $('main');
const article = $('article');
const controls = [...document.querySelectorAll('#options input, #options select')];
const defaults = Object.fromEntries(controls.map(c => [c.id, c.value]));
const parser = window.markdownit({html: false, breaks: true});
// Even a local draft must not navigate the native window or fetch external media.
parser.renderer.rules.link_open = parser.renderer.rules.link_close = () => '';
parser.renderer.rules.image = (tokens, index) => parser.utils.escapeHtml(tokens[index].content);

let desktop, book, marks, storageKey;
let active = -1;
let target = -1;
let generation = 0;
let persist = Promise.resolve();
let timer, repaint;
let ink = 'efece2';

function warn(message) {
    $('#warning').textContent = message;
    $('#warning').hidden = false;
}

async function fetchJSON(path) {
    const response = await fetch(path, {cache: 'no-store'});
    if (!response.ok) throw new Error('Unavailable');
    return response.json();
}

// Save an anchor in the first visible block. Long single paragraphs use
// fractional progress inside that block, so larger type does not lose the line.
function anchor() {
    const blocks = article.children;
    const y = main.scrollTop;
    if (!blocks.length || !y) return [0, 0];
    const top = i => blocks[i].offsetTop - blocks[0].offsetTop;
    let lo = 0, hi = blocks.length;
    while (hi - lo > 1) {
        const mid = (lo + hi) >> 1;
        if (top(mid) <= y) lo = mid;
        else hi = mid;
    }
    return [lo, (y - top(lo)) / Math.max(1, blocks[lo].offsetHeight)];
}

function restore(position) {
    const blocks = article.children;
    const block = blocks[position?.[0]];
    main.scrollTop = block ? block.offsetTop - blocks[0].offsetTop + position[1] * block.offsetHeight : 0;
}

function save() {
    clearTimeout(timer);
    if (active < 0) return;
    const key = book.chapters[active].key;
    marks.last = key;
    marks.positions[key] = anchor();
    marks.options = Object.fromEntries(controls.map(c => [c.id, c.value]));
    const value = JSON.stringify(marks);
    const failed = () => warn('読んだ位置を保存できません。');
    if (desktop) {
        persist = persist.then(() => desktop.save_marks(value)).catch(failed);
    } else {
        try { localStorage.setItem(storageKey, value); } catch { failed(); }
    }
}

function applyOptions() {
    const position = anchor();
    const style = document.documentElement.style;
    for (const input of controls) {
        if (input.type === 'range') {
            input.previousElementSibling.value = input.value + input.dataset.unit;
        }
    }
    const dark = $('#paper').value === 'dark';
    const brightness = Number($('#light').value) / 100;
    const tone = Number($('#tone').value);
    const bright = [255 + Math.min(0, tone), 255 - Math.abs(tone) / 2, 255 - Math.max(0, tone) * 1.5];
    const rgb = bright.map(c => Math.round(c * brightness));
    const color = 'rgb(' + rgb.join(' ') + ')';
    const previousInk = ink;
    ink = dark ? rgb.map(c => c.toString(16).padStart(2, '0')).join('') : 'original';
    style.colorScheme = dark ? 'dark' : 'light';
    style.setProperty('--paper', dark ? '#101112' : color);
    style.setProperty('--ink', dark ? color : '#202124');
    style.setProperty('--size', $('#size').value + 'px');
    style.setProperty('--line', $('#line').value);
    style.setProperty('--width', $('#width').value + 'em');
    if (book.pdf) {
        article.style.width = $('#zoom').value + '%';
        $('#light').disabled = $('#tone').disabled = !dark;
        if (previousInk !== ink && target >= 0) {
            clearTimeout(repaint);
            repaint = setTimeout(() => openChapter(target), 180);
        }
    }
    restore(position);
    clearTimeout(timer);
    timer = setTimeout(save, 150);
}

function setOptions(values) {
    for (const c of controls) c.value = values?.[c.id] ?? defaults[c.id];
    applyOptions();
}

function renderContents() {
    const list = $('nav');
    list.replaceChildren();
    function add(label, action) {
        const button = document.createElement('button');
        button.textContent = label;
        button.onclick = () => {
            $('#contents').close();
            action();
        };
        list.append(button);
        return button;
    }
    book.chapters.forEach(({name}, i) => {
        const current = i === active;
        const button = add(name, () => {
            if (!current) return openChapter(i);
            main.scrollTop = 0;
            main.focus();
        });
        if (!current) return;
        button.setAttribute('aria-current', 'page');
        if (book.pdf) return;
        for (const heading of article.querySelectorAll('h1,h2,h3,h4,h5,h6')) {
            add(heading.textContent, () => {
                main.focus();
                heading.scrollIntoView();
            }).className = 'heading';
        }
    });
}

async function openChapter(i) {
    if (i < 0 || i >= book.chapters.length) return;
    clearTimeout(repaint);
    const request = ++generation;
    target = i;
    const chapter = book.chapters[i];
    $('#prev').disabled = i === 0;
    $('#next').disabled = i === book.chapters.length - 1;
    $('#current').textContent = '読み込み中…';
    try {
        let page, html;
        if (book.pdf) {
            page = new Image();
            page.alt = chapter.name;
            const source = await (desktop ? desktop.chapter(i, ink) : fetchJSON('/book/' + i + '?ink=' + ink));
            if (request !== generation) return;
            page.src = source;
            await page.decode();
        } else {
            const text = await (desktop ? desktop.chapter(i, null) : fetchJSON('/book/' + i));
            if (request !== generation) return;
            html = parser.render(text);
        }
        if (request !== generation) return;
        save();
        active = i;
        if (page) article.replaceChildren(page);
        else if (html) article.innerHTML = html;
        else article.textContent = 'この章は空です。';
        restore(marks.positions[chapter.key]);
        save();
    } catch {
        if (request !== generation) return;
        save();
        active = -1;
        article.textContent = book.pdf ? 'このページを開けません。' : 'この章を読めません。ファイルの有無と文字コード（UTF-8）を確認してください。';
        main.scrollTop = 0;
    }
    $('#current').textContent = (i + 1) + ' / ' + book.chapters.length + '　' + chapter.name;
    document.title = chapter.name + ' — ' + book.title + ' — RView 読書';
    if (desktop) desktop.set_window_title(document.title);
    main.focus({preventScroll: true});
}

async function fullscreen() {
    try {
        if (desktop) await desktop.toggle_fullscreen();
        else if (document.fullscreenElement) await document.exitFullscreen();
        else await document.documentElement.requestFullscreen();
    } catch { warn('全画面に切り替えられませんでした。'); }
}

async function start() {
    // The Flask reader serves /, the native window opens reader.html.
    if (location.pathname !== '/') {
        if (!window.pywebview?.api) {
            await new Promise(resolve => window.addEventListener('pywebviewready', resolve, {once: true}));
        }
        desktop = window.pywebview.api;
    }
    book = await (desktop ? desktop.contents() : fetchJSON('/book'));
    storageKey = 'rview.reader.' + book.key;
    try {
        marks = JSON.parse((desktop ? await desktop.load_marks() : localStorage.getItem(storageKey)) || '{}');
    } catch { warn('前回の読書位置を読み込めません。'); }
    if (!marks || typeof marks !== 'object') marks = {};
    if (!marks.positions || typeof marks.positions !== 'object') marks.positions = {};
    if (book.pdf) {
        article.className = 'pdf';
        $('#prev').textContent = '← 前頁';
        $('#prev').title = '前のページ（←）';
        $('#next').textContent = '次頁 →';
        $('#next').title = '次のページ（→）';
        $('#settings').textContent = '拡大・色';
        $('#options h2').textContent = '拡大と色';
        $('#paper').options[1].textContent = '原色で表示';
        for (const id of ['size', 'line', 'width']) $('#' + id).parentElement.hidden = true;
        $('#zoom').parentElement.hidden = false;
    }
    setOptions(marks.options);
    $('#book').textContent = book.title + ' の目次';
    $('#toc').onclick = () => {
        renderContents();
        $('#contents').showModal();
        $('nav [aria-current]')?.scrollIntoView({block: 'center'});
    };
    $('#settings').onclick = () => $('#options').showModal();
    for (const dialog of document.querySelectorAll('dialog')) {
        dialog.querySelector('button').onclick = () => dialog.close();
        dialog.onclose = () => main.focus({preventScroll: true});
    }
    for (const c of controls) c.oninput = applyOptions;
    $('#reset').onclick = () => setOptions(defaults);
    $('#prev').onclick = () => openChapter(target - 1);
    $('#next').onclick = () => openChapter(target + 1);
    $('#full').onclick = fullscreen;
    document.addEventListener('keydown', event => {
        if (event.altKey || event.ctrlKey || event.metaKey || event.isComposing || $('dialog[open]')) return;
        const size = book.pdf ? $('#zoom') : $('#size');
        const action = {
            ArrowLeft: () => openChapter(target - 1), ArrowRight: () => openChapter(target + 1),
            '[': () => openChapter(target - 1), ']': () => openChapter(target + 1),
            t: () => $('#toc').click(), F11: fullscreen,
            '+': () => { size.stepUp(book.pdf ? 1 : 2); applyOptions(); },
            '-': () => { size.stepDown(book.pdf ? 1 : 2); applyOptions(); }
        }[event.key];
        if (action) {
            event.preventDefault();
            action();
        }
    });
    main.onscroll = () => {
        clearTimeout(timer);
        timer = setTimeout(save, 150);
    };
    window.addEventListener('resize', () => {
        if (active >= 0) restore(marks.positions[book.chapters[active].key]);
    });
    window.addEventListener('pagehide', save);
    window.addEventListener('blur', save);
    if (!book.chapters.length) {
        $('#current').textContent = book.title;
        article.textContent = book.error || (book.pdf ? 'ページがありません。' : 'このフォルダには .md ファイルがありません。');
        return;
    }
    await openChapter(Math.max(0, book.chapters.findIndex(c => c.key === marks.last)));
}

start().catch(() => warn('目次を読み込めません。フォルダを確認してください。'));
