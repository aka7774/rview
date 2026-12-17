"""Read-only Markdown input for one explicitly selected directory."""
import hashlib
import os
import re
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
