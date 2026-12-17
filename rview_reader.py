"""Read-only Markdown input for one explicitly selected directory."""
import hashlib
import os
import re
from threading import Lock
from pathlib import Path


def _sort_key(name):
    return [int(part) if part.isdecimal() else part for part in re.split(r'(\d+)', name.casefold())], name


def _digest(value):
    return hashlib.sha256(os.fsencode(value)).hexdigest()


class Book:
    def __init__(self, directory):
        self.root = Path(directory).resolve(strict=True)
        self.key = _digest(os.path.normcase(self.root))
        with os.scandir(self.root) as entries:
            self.names = sorted((e.name for e in entries
                                 if e.name.lower().endswith('.md') and e.is_file(follow_symlinks=False)),
                                key=_sort_key)

    def contents(self):
        return {'key': self.key, 'title': self.root.name,
                'chapters': [{'name': name, 'key': _digest(name)} for name in self.names]}

    def chapter(self, index):
        # Callers cannot pass a path. Recheck in case a link replaced the file.
        if type(index) is not int or not 0 <= index < len(self.names):
            raise ValueError('Unknown chapter')
        path = self.root / self.names[index]
        if path.is_symlink() or path.resolve(strict=True).parent != self.root or not path.is_file():
            raise ValueError('Chapter unavailable')
        return path.read_text(encoding='utf-8-sig')


def open_book(path):
    path = Path(path)
    if path.suffix.lower() == '.pdf' and path.is_file():
        return PdfBook(path)
    return Book(path)


class PdfBook:
    """Render a single PDF page at a time. PDFium must run serially."""
    _lock = Lock()

    def __init__(self, path):
        import pypdfium2 as pdf
        self.path = path.resolve(strict=True)
        self.key = _digest(os.path.normcase(self.path))
        self.pages = []
        self.error = None
        try:
            with self._lock, pdf.PdfDocument(self.path) as doc:
                self.pages = [{'key': str(i), 'name': f'{i + 1} ページ'} for i in range(len(doc))]
                for bm in doc.get_toc():
                    dest = bm.get_dest()
                    index = dest.get_index() if dest else None
                    if index is not None and 0 <= index < len(self.pages):
                        self.pages[index]['name'] += '　' + bm.get_title()
        except (pdf.PdfiumError, OSError, ValueError):
            if not self.pages:
                self.error = 'PDF を開けません。破損やパスワード保護を確認してください。'

    def contents(self):
        return {'key': self.key, 'title': self.path.name, 'pdf': True,
                'chapters': self.pages, 'error': self.error}

    def chapter(self, index, ink='efece2'):
        import base64
        import io
        import math
        import pypdfium2 as pdf

        if type(index) is not int or not 0 <= index < len(self.pages):
            raise ValueError('Unknown page')
        scheme = None
        background = (255, 255, 255, 255)
        if ink != 'original':
            if not isinstance(ink, str) or not re.fullmatch('[0-9a-f]{6}', ink):
                raise ValueError('Invalid text color')
            background = (16, 17, 18, 255)
            text = (*bytes.fromhex(ink), 255)
            # Change text and vector paint operations, never invert bitmap pixels.
            scheme = pdf.PdfColorScheme(background, text, text, text)
        with self._lock, pdf.PdfDocument(self.path) as doc:
            page = doc[index]
            w, h = page.get_size()
            if not (0 < w and 0 < h and math.isfinite(w + h)):
                raise ValueError('Invalid page dimensions')
            scale = min(2048 / w, 4096 / h, math.sqrt(7_000_000 / (w * h)))
            bitmap = page.render(scale=scale, color_scheme=scheme, fill_color=background)
            try:
                with io.BytesIO() as output:
                    bitmap.to_pil().save(output, 'PNG', compress_level=1)
                    return 'data:image/png;base64,' + base64.b64encode(output.getbuffer()).decode('ascii')
            finally:
                bitmap.close()
